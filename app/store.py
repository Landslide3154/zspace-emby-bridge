"""进度存储：SQLite（WAL），按 token 哈希 + ItemId 隔离。"""
from __future__ import annotations

import hashlib
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .proxy import ProgressEvent

MAX_EVENTS = 2000
EVENT_RETENTION_DAYS = 30
RUNTIME_RETENTION_DAYS = 90

_SCHEMA = """
CREATE TABLE IF NOT EXISTS progress (
    token_hash     TEXT    NOT NULL,
    item_id        TEXT    NOT NULL,
    user_id        TEXT,
    position_ticks INTEGER NOT NULL,
    played         INTEGER NOT NULL DEFAULT 0,
    updated_at     REAL    NOT NULL,
    last_path      TEXT,
    play_session_id TEXT,
    body_format    TEXT,
    body_summary   TEXT,
    native_ok      INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (token_hash, item_id)
);
CREATE INDEX IF NOT EXISTS idx_progress_updated_at ON progress(updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_progress_item ON progress(item_id);
CREATE TABLE IF NOT EXISTS item_runtime (
    item_id       TEXT PRIMARY KEY,
    runtime_ticks INTEGER NOT NULL,
    updated_at    REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS app_settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      REAL NOT NULL,
    kind    TEXT NOT NULL,
    item_id TEXT,
    title   TEXT,
    detail  TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts DESC);
"""


def token_hash(token: str) -> str:
    """只存哈希：库里和日志里都不出现原始 token。"""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:32]


@dataclass(frozen=True)
class StoredProgress:
    token_hash: str
    item_id: str
    user_id: str | None
    position_ticks: int
    played: bool
    updated_at: float
    native_ok: bool = False


class ProgressStore:
    """短事务写入；连接被多个协程复用，用锁串行化。"""

    def __init__(self, path: str) -> None:
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.execute("PRAGMA busy_timeout=5000")
        self._conn.executescript(_SCHEMA)
        self._migrate()

    def _migrate(self) -> None:
        """老库补列：进度表新增 native_ok。"""
        columns = {row["name"] for row in self._conn.execute("PRAGMA table_info(progress)")}
        if "native_ok" not in columns:
            self._conn.execute("ALTER TABLE progress ADD COLUMN native_ok INTEGER NOT NULL DEFAULT 0")

    def journal_mode(self) -> str:
        with self._lock:
            return str(self._conn.execute("PRAGMA journal_mode").fetchone()[0])

    def record(self, event: "ProgressEvent", token_id: str, user_id: str | None) -> None:
        """落一条上报；缺 PositionTicks 或“立刻退出报 0”的情况不写。

        新播放会话（PlaySessionId 变化，或从 0 重新开始的 /Sessions/Playing）会把
        played 复位，从而支持“已看后重看”再次触发已看回写。
        """
        ticks = event.position_ticks
        if ticks is None or not event.item_id:
            return
        if ticks == 0 and event.path.rstrip("/").lower().endswith("/stopped"):
            return
        with self._lock:
            old = self._conn.execute(
                "SELECT play_session_id, position_ticks, played FROM progress WHERE token_hash = ? AND item_id = ?",
                (token_id, event.item_id),
            ).fetchone()
            self._conn.execute(
                """
                INSERT INTO progress (token_hash, item_id, user_id, position_ticks, played, updated_at,
                                      last_path, play_session_id, body_format, body_summary, native_ok)
                VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?, ?, 0)
                ON CONFLICT(token_hash, item_id) DO UPDATE SET
                    position_ticks = excluded.position_ticks,
                    user_id = COALESCE(excluded.user_id, progress.user_id),
                    updated_at = excluded.updated_at,
                    last_path = excluded.last_path,
                    play_session_id = excluded.play_session_id,
                    body_format = excluded.body_format,
                    body_summary = excluded.body_summary
                """,
                (
                    token_id,
                    event.item_id,
                    user_id,
                    ticks,
                    event.received_at,
                    event.path,
                    event.play_session_id,
                    event.body_format,
                    event.body_summary,
                ),
            )
            new_session = (
                bool(event.play_session_id)
                and old is not None
                and bool(old["play_session_id"])
                and event.play_session_id != old["play_session_id"]
            )
            restarted = (
                event.path.rstrip("/").lower().endswith("/sessions/playing")
                and ticks == 0
                and old is not None
                and int(old["position_ticks"]) > 0
            )
            # 没有 PlaySessionId 的客户端：已看后从头重看（进度大幅回退）也视为新会话
            rewound = (
                old is not None
                and (not event.play_session_id or not old["play_session_id"])
                and bool(old["played"])
                and ticks < int(old["position_ticks"]) - 300 * 10_000_000
            )
            if new_session or restarted or rewound:
                self._conn.execute(
                    "UPDATE progress SET played = 0 WHERE token_hash = ? AND item_id = ?",
                    (token_id, event.item_id),
                )

    def get(self, token_id: str, item_id: str) -> StoredProgress | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM progress WHERE token_hash = ? AND item_id = ?", (token_id, item_id)
            ).fetchone()
        return _to_record(row) if row is not None else None

    def save_runtimes(self, runtimes: dict[str, int]) -> None:
        """缓存条目时长：进度上报时用来算百分比，进而决定是否回写“已看”。"""
        if not runtimes:
            return
        now = time.time()
        rows = [(item_id, int(ticks), now) for item_id, ticks in runtimes.items()]
        with self._lock:
            self._conn.executemany(
                """
                INSERT INTO item_runtime (item_id, runtime_ticks, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(item_id) DO UPDATE SET
                    runtime_ticks = excluded.runtime_ticks,
                    updated_at = excluded.updated_at
                """,
                rows,
            )

    def get_runtime(self, item_id: str) -> int | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT runtime_ticks FROM item_runtime WHERE item_id = ?", (item_id,)
            ).fetchone()
        return int(row["runtime_ticks"]) if row is not None else None

    def add_event(self, kind: str, item_id: str | None = None, title: str | None = None, detail: str = "") -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO events (ts, kind, item_id, title, detail) VALUES (?, ?, ?, ?, ?)",
                (time.time(), kind, item_id, title, detail),
            )
            count = int(self._conn.execute("SELECT COUNT(*) FROM events").fetchone()[0])
            if count > MAX_EVENTS:
                self._conn.execute(
                    "DELETE FROM events WHERE id NOT IN (SELECT id FROM events ORDER BY id DESC LIMIT ?)",
                    (MAX_EVENTS,),
                )

    def recent_events(self, limit: int = 20) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT ts, kind, item_id, title, detail FROM events ORDER BY ts DESC LIMIT ?", (limit,)
            ).fetchall()
        return [
            {
                "ts": float(row["ts"]),
                "kind": row["kind"],
                "item_id": row["item_id"],
                "title": row["title"],
                "detail": row["detail"],
            }
            for row in rows
        ]

    def delete(self, token_id: str, item_id: str) -> None:
        """极影视那边删了记录时，本地也跟着清，避免把旧进度又塞回客户端。"""
        with self._lock:
            self._conn.execute(
                "DELETE FROM progress WHERE token_hash = ? AND item_id = ?", (token_id, item_id)
            )

    def delete_item(self, item_id: str) -> int:
        """按条目删除所有 token 的本地记录（面板操作）。"""
        with self._lock:
            cursor = self._conn.execute("DELETE FROM progress WHERE item_id = ?", (item_id,))
            return int(cursor.rowcount)

    def mark_native(self, token_id: str, item_id: str, ok: bool) -> None:
        """记录该条最近一次原生写入是否成功；失败时保护本地兜底不被误清。"""
        if not token_id:
            return
        with self._lock:
            self._conn.execute(
                "UPDATE progress SET native_ok = ? WHERE token_hash = ? AND item_id = ?",
                (1 if ok else 0, token_id, item_id),
            )

    def claim_played(self, token_id: str, item_id: str) -> bool:
        """把“已看回写”做成一次性：只有第一次返回 True。"""
        with self._lock:
            row = self._conn.execute(
                "SELECT played FROM progress WHERE token_hash = ? AND item_id = ?", (token_id, item_id)
            ).fetchone()
            if row is None or row["played"]:
                return False
            self._conn.execute(
                "UPDATE progress SET played = 1 WHERE token_hash = ? AND item_id = ?", (token_id, item_id)
            )
            return True

    def set_played(self, token_id: str, item_id: str, played: bool) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE progress SET played = ? WHERE token_hash = ? AND item_id = ?",
                (1 if played else 0, token_id, item_id),
            )

    def set_played_item(self, item_id: str, played: bool) -> int:
        """把某个条目的所有本地记录标为已看/未看（客户端或面板的已看操作）。"""
        with self._lock:
            cursor = self._conn.execute(
                "UPDATE progress SET played = ?, updated_at = ? WHERE item_id = ?",
                (1 if played else 0, time.time(), item_id),
            )
            return int(cursor.rowcount)

    def set_position(
        self, token_id: str, item_id: str, ticks: int, user_id: str | None = None, *, played: bool | None = None
    ) -> None:
        """直接写入/更新一条进度（UserData 写接口、面板修正进度时用）。"""
        if not token_id or not item_id or ticks < 0:
            return
        now = time.time()
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO progress (token_hash, item_id, user_id, position_ticks, played, updated_at,
                                      last_path, native_ok)
                VALUES (?, ?, ?, ?, ?, ?, ?, 0)
                ON CONFLICT(token_hash, item_id) DO UPDATE SET
                    position_ticks = excluded.position_ticks,
                    user_id = COALESCE(excluded.user_id, progress.user_id),
                    updated_at = excluded.updated_at,
                    played = COALESCE(?, progress.played)
                """,
                (
                    token_id,
                    item_id,
                    user_id,
                    int(ticks),
                    1 if played else 0,
                    now,
                    None,
                    None if played is None else (1 if played else 0),
                ),
            )

    # ---- 面板设置 ----
    def get_settings(self) -> dict[str, str]:
        with self._lock:
            rows = self._conn.execute("SELECT key, value FROM app_settings").fetchall()
        return {row["key"]: row["value"] for row in rows}

    def delete_settings(self, keys: list[str]) -> None:
        if not keys:
            return
        with self._lock:
            self._conn.executemany("DELETE FROM app_settings WHERE key = ?", [(key,) for key in keys])

    def put_settings(self, values: dict[str, str]) -> None:
        if not values:
            return
        with self._lock:
            self._conn.executemany(
                "INSERT INTO app_settings (key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                list(values.items()),
            )

    def recent(self, limit: int = 20) -> list[dict]:
        if limit <= 0:
            return []
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM progress ORDER BY updated_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [_to_dict(row) for row in rows]

    def count(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM progress").fetchone()[0])

    # ---- 维护 ----
    def maintenance(self, now: float | None = None) -> dict[str, int]:
        """清理过期事件与时长缓存，返回删除条数。"""
        current = time.time() if now is None else now
        with self._lock:
            events = self._conn.execute(
                "DELETE FROM events WHERE ts < ?", (current - EVENT_RETENTION_DAYS * 86400,)
            ).rowcount
            extra = int(self._conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]) - MAX_EVENTS
            if extra > 0:
                self._conn.execute(
                    "DELETE FROM events WHERE id IN (SELECT id FROM events ORDER BY id ASC LIMIT ?)", (extra,)
                )
                events += extra
            runtime = self._conn.execute(
                "DELETE FROM item_runtime WHERE updated_at < ?",
                (current - RUNTIME_RETENTION_DAYS * 86400,),
            ).rowcount
        return {"events": int(events), "runtime": int(runtime)}

    def backup_to(self, dest: str) -> None:
        """用 SQLite 在线备份 API 导出，WAL 里的内容也包含。"""
        with self._lock:
            target = sqlite3.connect(dest)
            try:
                self._conn.backup(target)
            finally:
                target.close()

    def close(self) -> None:
        with self._lock:
            self._conn.close()


def _to_record(row: sqlite3.Row) -> StoredProgress:
    return StoredProgress(
        token_hash=row["token_hash"],
        item_id=row["item_id"],
        user_id=row["user_id"],
        position_ticks=int(row["position_ticks"]),
        played=bool(row["played"]),
        updated_at=float(row["updated_at"]),
        native_ok=bool(row["native_ok"]),
    )


def _to_dict(row: sqlite3.Row) -> dict:
    return {
        "token_hash": row["token_hash"],
        "item_id": row["item_id"],
        "user_id": row["user_id"],
        "position_ticks": int(row["position_ticks"]),
        "has_position_ticks": True,
        "played": bool(row["played"]),
        "native_ok": bool(row["native_ok"]),
        "path": row["last_path"],
        "play_session_id": row["play_session_id"],
        "body_format": row["body_format"],
        "body_summary": row["body_summary"],
        "received_at": datetime.fromtimestamp(float(row["updated_at"]), UTC).isoformat(),
    }
