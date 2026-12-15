"""本轮审查问题的回归测试：进度不丢、已看状态、原生写入范围、面板安全与新增接口。"""
from __future__ import annotations

import asyncio
import sqlite3
import time
from types import SimpleNamespace

import httpx
from fastapi import FastAPI, Request, Response

from app.config import Settings
from app.main import create_app
from app.native import LocalSqliteWriter, ParsedItem
from app.notify import Notifier
from app.proxy import ProgressEvent
from app.store import ProgressStore, token_hash
from tests.conftest import LiveServer, build_upstream, free_port

USER = "u1"
COLLECTION = "560a79a3e816b6e"
CLASSIFICATION = "484e30ab-18be-4c7a-a6dd-e7105cad7e48"
ITEM = f"collection_{COLLECTION}_{CLASSIFICATION}"

ZVIDEO_SCHEMA = """
CREATE TABLE zvideo_playlist (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_name varchar, classification_id varchar,
    collection_id varchar, video_id varchar, name varchar, path varchar, play_duration integer,
    created_at datetime, updated_at datetime, video_duration integer, audio_index text, subtitle_index text);
CREATE UNIQUE INDEX user_playlist ON zvideo_playlist (user_name, classification_id, collection_id);
CREATE TABLE zvideo_list (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_name varchar, video_id varchar, collection_id varchar,
    episode smallint, name varchar, path varchar, duration integer, state tinyint default 1, updated_at datetime);
CREATE TABLE zvideo_collection (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_name varchar, collection_id varchar, title varchar,
    updated integer default 0);
CREATE TABLE zvideo_skip (collection_id varchar, start_time integer, end_time integer);
"""


def make_zvideo_db(path, *, user: str = USER, playlist: int | None = 100, state: int = 1) -> str:
    conn = sqlite3.connect(path)
    conn.executescript(ZVIDEO_SCHEMA)
    conn.execute(
        "INSERT INTO zvideo_collection (user_name, collection_id, title, updated) VALUES (?,?,?,?)",
        (user, COLLECTION, "后室", 100),
    )
    conn.execute(
        "INSERT INTO zvideo_list (user_name, video_id, collection_id, episode, name, path, duration, state)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (user, "vid1", COLLECTION, 0, "后室.mkv", "/media/a.mkv", 6000, state),
    )
    if playlist is not None:
        conn.execute(
            "INSERT INTO zvideo_playlist (user_name, classification_id, collection_id, video_id, name, path,"
            " play_duration, created_at, updated_at, video_duration) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (user, CLASSIFICATION, COLLECTION, "vid1", "后室.mkv", "/media/a.mkv", playlist,
             "2026-10-26 12:00:00", "2026-10-26 12:00:00", 6000),
        )
    conn.commit()
    conn.close()
    return str(path)


def make_settings(tmp_path, upstream_url: str, zvideo: str | None = None, **extra) -> Settings:
    native = zvideo is not None
    options = dict(
        upstream_url=upstream_url,
        listen_port=8022,
        db_path=str(tmp_path / "bridge.db"),
        log_level="INFO",
        tz="Asia/Shanghai",
        played_threshold=0.9,
        native_mode="local" if native else "off",
        native_db_path=zvideo or "/zspace/zsrp/sqlite/zvideo/zvideo.db",
        native_user=USER if native else "",
    )
    options.update(extra)
    return Settings(**options)


def wait_for(predicate, timeout: float = 5.0, interval: float = 0.05):
    deadline = time.time() + timeout
    while time.time() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(interval)
    return None


def login(client: httpx.Client) -> None:
    response = client.post(
        "/admin/api/setup", json={"password": "secret123"}, headers={"X-Requested-With": "fetch"}
    )
    assert response.status_code == 200


def zvideo_query(db: str, sql: str, params: tuple = ()):
    conn = sqlite3.connect(db)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def progress_body(item: str, ticks: int, session: str = "s1") -> dict:
    return {"ItemId": item, "PositionTicks": ticks, "PlaySessionId": session}


# ---- 本地兜底不再被误清 ----
def test_local_only_progress_survives_grace(tmp_path, upstream) -> None:
    upstream.seen["calls"].clear()
    upstream.seen["played"] = False
    settings = make_settings(tmp_path, upstream.url, sync_grace_seconds=0.2)
    with LiveServer(create_app(settings), free_port()) as server:
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            token = "local-only-token"
            client.post(
                "/emby/Sessions/Playing/Progress?UserId=u1",
                json=progress_body("i1", 6_000_000_000),
                headers={"X-Emby-Token": token},
            )
            time.sleep(0.5)
            body = client.get("/emby/Users/u1/Items/i1", headers={"X-Emby-Token": token}).json()
            assert body["UserData"]["PlaybackPositionTicks"] == 6_000_000_000
            assert server._server.config.app.state.store.count() == 1  # type: ignore[attr-defined]


# ---- 已看后不再把进度写回 playlist，也不把状态改回观看中 ----
def test_played_then_progress_does_not_reinsert_playlist_row(tmp_path, upstream) -> None:
    upstream.seen["calls"].clear()
    upstream.seen["played"] = False
    db = make_zvideo_db(tmp_path / "zvideo.db")
    settings = make_settings(tmp_path, upstream.url, db, native_min_interval=0.0)
    app = create_app(settings)
    with LiveServer(app, free_port()) as server:
        app.state.store.save_runtimes({ITEM: 6000 * 10_000_000})
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            token = "played-then-progress"
            r = client.post(
                "/emby/Sessions/Playing/Progress?UserId=u1",
                json=progress_body(ITEM, 57_000_000_000, "s1"),
                headers={"X-Emby-Token": token},
            )
            assert r.status_code == 400  # 上游拒绝也原样回传
            assert wait_for(
                lambda: zvideo_query(db, "SELECT state FROM zvideo_list WHERE collection_id = ?", (COLLECTION,))
                == [(2,)]
            ), "应写入已看"
            assert wait_for(
                lambda: zvideo_query(db, "SELECT COUNT(*) FROM zvideo_playlist WHERE collection_id = ?", (COLLECTION,))
                == [(0,)]
            ), "已看后 playlist 行应删除"
            # 继续上报（同一播放会话，97%）不能重新插回进度行
            client.post(
                "/emby/Sessions/Playing/Progress?UserId=u1",
                json=progress_body(ITEM, 58_000_000_000, "s1"),
                headers={"X-Emby-Token": token},
            )
            time.sleep(0.4)
            assert zvideo_query(db, "SELECT play_duration FROM zvideo_playlist WHERE collection_id = ?", (COLLECTION,)) == []
            assert zvideo_query(db, "SELECT state FROM zvideo_list WHERE collection_id = ?", (COLLECTION,)) == [(2,)]


def test_rewatch_resets_played_and_reinserts_progress(tmp_path, upstream) -> None:
    upstream.seen["calls"].clear()
    upstream.seen["played"] = False
    db = make_zvideo_db(tmp_path / "zvideo.db", state=2, playlist=None)
    settings = make_settings(tmp_path, upstream.url, db, native_min_interval=0.0)
    app = create_app(settings)
    with LiveServer(app, free_port()) as server:
        app.state.store.save_runtimes({ITEM: 6000 * 10_000_000})
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            token = "rewatch-token"
            client.post(
                "/emby/Sessions/Playing/Progress?UserId=u1",
                json=progress_body(ITEM, 30_000_000_000, "new-session"),
                headers={"X-Emby-Token": token},
            )
            assert wait_for(
                lambda: zvideo_query(db, "SELECT state FROM zvideo_list WHERE collection_id = ?", (COLLECTION,))
                == [(1,)]
            ), "重看时状态应复位为观看中"
            assert wait_for(
                lambda: zvideo_query(db, "SELECT play_duration FROM zvideo_playlist WHERE collection_id = ?", (COLLECTION,))
                == [(3000,)]
            )


def test_stopped_zero_keeps_native_progress(tmp_path, upstream) -> None:
    upstream.seen["calls"].clear()
    upstream.seen["played"] = False
    db = make_zvideo_db(tmp_path / "zvideo.db", playlist=40)
    settings = make_settings(tmp_path, upstream.url, db)
    with LiveServer(create_app(settings), free_port()) as server:
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            r = client.post(
                "/emby/Sessions/Playing/Stopped?UserId=u1",
                json={"ItemId": ITEM, "PositionTicks": 0},
                headers={"X-Emby-Token": "stop-zero"},
            )
            assert r.status_code in {204, 400, 405}
            time.sleep(0.4)
            assert zvideo_query(db, "SELECT play_duration FROM zvideo_playlist WHERE collection_id = ?", (COLLECTION,)) == [(40,)]


# ---- 原生写入范围与状态 ----
def test_mark_played_does_not_delete_other_episode_playlist_row(tmp_path) -> None:
    db = tmp_path / "z.db"
    conn = sqlite3.connect(db)
    conn.executescript(ZVIDEO_SCHEMA)
    conn.execute(
        "INSERT INTO zvideo_list (user_name, video_id, collection_id, episode, name, path, duration, state)"
        " VALUES (?,?,?,?,?,?,?,1)",
        (USER, "e1", COLLECTION, 1, "E01.mkv", "/e1", 100),
    )
    conn.execute(
        "INSERT INTO zvideo_list (user_name, video_id, collection_id, episode, name, path, duration, state)"
        " VALUES (?,?,?,?,?,?,?,1)",
        (USER, "e2", COLLECTION, 2, "E02.mkv", "/e2", 100),
    )
    conn.execute(
        "INSERT INTO zvideo_playlist (user_name, classification_id, collection_id, video_id, name, path,"
        " play_duration, created_at, updated_at, video_duration) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (USER, CLASSIFICATION, COLLECTION, "e2", "E02.mkv", "/e2", 50, "2026-01-01", "2026-01-01", 100),
    )
    conn.commit()
    conn.close()
    writer = LocalSqliteWriter(str(db), USER)
    result = writer.mark_played(ParsedItem(COLLECTION, CLASSIFICATION, "e1"))
    assert result.changed == 1
    # 当前正在看的是 E02，标记 E01 已看不能删掉 E02 的进度行
    rows = sqlite3.connect(db).execute(
        "SELECT video_id, play_duration FROM zvideo_playlist WHERE collection_id = ?", (COLLECTION,)
    ).fetchall()
    assert rows == [("e2", 50)]


def test_write_position_resets_state_and_unplayed_clears(tmp_path) -> None:
    db = make_zvideo_db(tmp_path / "z.db", state=2, playlist=None)
    writer = LocalSqliteWriter(db, USER)
    writer.write_position(ParsedItem(COLLECTION, CLASSIFICATION), 42)
    assert zvideo_query(db, "SELECT state FROM zvideo_list WHERE collection_id = ?", (COLLECTION,)) == [(1,)]
    result = writer.mark_unplayed(ParsedItem(COLLECTION, CLASSIFICATION))
    assert result.changed == 1
    assert zvideo_query(db, "SELECT state FROM zvideo_list WHERE collection_id = ?", (COLLECTION,)) == [(1,)]
    assert zvideo_query(db, "SELECT COUNT(*) FROM zvideo_playlist WHERE collection_id = ?", (COLLECTION,)) == [(0,)]


def test_native_user_with_dot_and_at_is_accepted(tmp_path) -> None:
    db = make_zvideo_db(tmp_path / "z.db", user="someone@example.com")
    writer = LocalSqliteWriter(db, "someone@example.com")
    assert writer.write_position(ParsedItem(COLLECTION, CLASSIFICATION), 15).changed == 1


# ---- 客户端已看/未看与 UserData 写入 ----
def test_client_played_items_and_userdata_write_native(tmp_path, upstream) -> None:
    upstream.seen["calls"].clear()
    upstream.seen["played"] = False
    db = make_zvideo_db(tmp_path / "zvideo.db", playlist=100)
    settings = make_settings(tmp_path, upstream.url, db)
    with LiveServer(create_app(settings), free_port()) as server:
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            headers = {"X-Emby-Token": "client-write"}
            r = client.post(f"/Users/{USER}/PlayedItems/{ITEM}", headers=headers)
            assert r.status_code == 204
            assert zvideo_query(db, "SELECT state FROM zvideo_list WHERE collection_id = ?", (COLLECTION,)) == [(2,)]
            assert zvideo_query(db, "SELECT COUNT(*) FROM zvideo_playlist WHERE collection_id = ?", (COLLECTION,)) == [(0,)]

            r = client.delete(f"/Users/{USER}/PlayedItems/{ITEM}", headers=headers)
            assert r.status_code == 204
            assert zvideo_query(db, "SELECT state FROM zvideo_list WHERE collection_id = ?", (COLLECTION,)) == [(1,)]

            r = client.post(f"/emby/Users/{USER}/Items/{ITEM}/UserData", json={"Played": True}, headers=headers)
            assert r.status_code == 204
            assert zvideo_query(db, "SELECT state FROM zvideo_list WHERE collection_id = ?", (COLLECTION,)) == [(2,)]

            r = client.post(
                f"/emby/Users/{USER}/Items/{ITEM}/UserData",
                json={"PlaybackPositionTicks": 6_000_000_000},
                headers=headers,
            )
            assert r.status_code == 204
            assert zvideo_query(db, "SELECT play_duration FROM zvideo_playlist WHERE collection_id = ?", (COLLECTION,)) == [(600,)]


def test_native_user_map_routes_writes_per_user(tmp_path, upstream) -> None:
    upstream.seen["calls"].clear()
    upstream.seen["played"] = False
    db = make_zvideo_db(tmp_path / "zvideo.db", user="user-a", playlist=10)
    settings = make_settings(
        tmp_path, upstream.url, db, native_user="", native_user_map={USER: "user-a"}, native_min_interval=0.0
    )
    app = create_app(settings)
    with LiveServer(app, free_port()) as server:
        app.state.store.save_runtimes({ITEM: 6000 * 10_000_000})
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            client.post(
                "/emby/Sessions/Playing/Progress?UserId=u1",
                json=progress_body(ITEM, 30_000_000_000),
                headers={"X-Emby-Token": "map-token"},
            )
            assert wait_for(
                lambda: zvideo_query(
                    db,
                    "SELECT play_duration FROM zvideo_playlist WHERE user_name = ? AND collection_id = ?",
                    ("user-a", COLLECTION),
                )
                == [(3000,)]
            ), "应按 user_id 映射写到对应账号"


# ---- 封面兜底失败保留原始 404 ----
def test_cover_fallback_failure_returns_original_404(tmp_path) -> None:
    up = FastAPI()

    @up.get("/{path:path}")
    async def everything(path: str) -> Response:
        return Response("missing", status_code=404)

    db = str(tmp_path / "zvideo.db")
    conn = sqlite3.connect(db)
    conn.executescript(ZVIDEO_SCHEMA)
    conn.execute(
        "INSERT INTO zvideo_list (user_name, video_id, collection_id, episode, name, path, duration, state)"
        " VALUES (?,?,?,?,?,?,?,1)",
        (USER, "vid1", "cov1", 0, "a.mkv", "/a.mkv", 100),
    )
    conn.commit()
    conn.close()
    with LiveServer(up, free_port()) as upstream:
        settings = make_settings(tmp_path, upstream.url, db)
        with LiveServer(create_app(settings), free_port()) as server:
            r = httpx.get(
                f"{server.url}/emby/Items/collection_cov1_{CLASSIFICATION}/Images/Primary",
                timeout=10,
                trust_env=False,
            )
            assert r.status_code == 404
            assert r.text == "missing"


# ---- 面板安全/校验/接口 ----
def test_allowlist_blocks_setup_and_login(tmp_path, upstream) -> None:
    settings = make_settings(tmp_path, upstream.url, allowed_ips="10.9.9.9")
    with LiveServer(create_app(settings), free_port()) as server:
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            r = client.post(
                "/admin/api/setup", json={"password": "secret123"}, headers={"X-Requested-With": "fetch"}
            )
            assert r.status_code == 403
            r = client.post(
                "/admin/api/login", json={"password": "secret123"}, headers={"X-Requested-With": "fetch"}
            )
            assert r.status_code == 403
            assert client.get("/admin/api/session").json()["allowed"] is False


def test_setup_and_login_require_csrf_header(tmp_path, upstream) -> None:
    settings = make_settings(tmp_path, upstream.url)
    with LiveServer(create_app(settings), free_port()) as server:
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            assert client.post("/admin/api/setup", json={"password": "secret123"}).status_code == 400
            assert client.get("/admin/api/session").json()["needs_setup"] is True
            assert client.post(
                "/admin/api/setup", json={"password": "secret123"}, headers={"X-Requested-With": "fetch"}
            ).status_code == 200
            assert client.post("/admin/api/login", json={"password": "secret123"}).status_code == 400


def test_self_lockout_is_rejected_and_cidr_works(tmp_path, upstream) -> None:
    settings = make_settings(tmp_path, upstream.url)
    with LiveServer(create_app(settings), free_port()) as server:
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            login(client)
            headers = {"X-Requested-With": "fetch"}
            blocked = client.post("/admin/api/settings", json={"allowed_ips": "10.9.9.9"}, headers=headers)
            assert blocked.status_code == 400
            assert "当前 IP" in blocked.json()["detail"]
            assert client.get("/admin/api/status").status_code == 200
            allowed = client.post("/admin/api/settings", json={"allowed_ips": "127.0.0.0/8"}, headers=headers)
            assert allowed.status_code == 200
            assert client.get("/admin/api/status").status_code == 200


def test_debug_recent_requires_auth(tmp_path, upstream) -> None:
    settings = make_settings(tmp_path, upstream.url)
    with LiveServer(create_app(settings), free_port()) as server:
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            assert client.get("/debug/recent").status_code == 401
            login(client)
            r = client.get("/debug/recent", params={"n": 999})
            assert r.status_code == 200
            assert r.json()["count"] <= 100


def test_healthz_uses_runtime_upstream(tmp_path, upstream) -> None:
    settings = make_settings(tmp_path, upstream.url)
    with LiveServer(create_app(settings), free_port()) as server:
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            login(client)
            r = client.post(
                "/admin/api/settings",
                json={"upstream_url": "http://127.0.0.1:9"},
                headers={"X-Requested-With": "fetch"},
            )
            assert r.status_code == 200
            body = client.get("/healthz").json()
            assert body["upstream"] == "http://127.0.0.1:9"
            assert body["writer_available"] is False


def test_settings_validation_returns_chinese_errors(tmp_path, upstream) -> None:
    settings = make_settings(tmp_path, upstream.url)
    with LiveServer(create_app(settings), free_port()) as server:
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            login(client)
            headers = {"X-Requested-With": "fetch"}
            bad = client.post("/admin/api/settings", json={"played_threshold": None}, headers=headers)
            assert bad.status_code == 400
            assert bad.json()["detail"] == "已看阈值 必须是数字"
            bad = client.post("/admin/api/settings", json={"native_min_interval": -1}, headers=headers)
            assert bad.status_code == 400
            assert "不能为负" in bad.json()["detail"]
            bad = client.post("/admin/api/settings", json={"webhook_url": "ftp://x"}, headers=headers)
            assert bad.status_code == 400
            ok = client.post("/admin/api/settings", json={"native_enabled": "false"}, headers=headers)
            assert ok.status_code == 200
            assert ok.json()["options"]["native_enabled"] is False


def test_upstream_test_accepts_candidate_url(tmp_path, upstream) -> None:
    settings = make_settings(tmp_path, upstream.url)
    with LiveServer(create_app(settings), free_port()) as server:
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            login(client)
            headers = {"X-Requested-With": "fetch"}
            ok = client.post("/admin/api/upstream/test", json={"url": upstream.url}, headers=headers).json()
            assert ok["ok"] is True
            bad = client.post("/admin/api/upstream/test", json={"url": "http://127.0.0.1:1"}, headers=headers).json()
            assert bad["ok"] is False
            # 没传 url 时测已保存地址
            current = client.post("/admin/api/upstream/test", headers=headers).json()
            assert current["ok"] is True


def test_records_search_and_panel_actions(tmp_path, upstream) -> None:
    upstream.seen["calls"].clear()
    upstream.seen["played"] = False
    db = make_zvideo_db(tmp_path / "zvideo.db", playlist=100)
    settings = make_settings(tmp_path, upstream.url, db, native_min_interval=0.0)
    with LiveServer(create_app(settings), free_port()) as server:
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            client.post(
                "/emby/Sessions/Playing/Progress?UserId=u1",
                json=progress_body(ITEM, 6_000_000_000, "s1"),
                headers={"X-Emby-Token": "records-token"},
            )
            login(client)
            headers = {"X-Requested-With": "fetch"}
            assert wait_for(
                lambda: zvideo_query(db, "SELECT play_duration FROM zvideo_playlist WHERE collection_id = ?", (COLLECTION,))
                == [(600,)]
            )
            data = client.get("/admin/api/records", params={"q": "后室"}).json()
            assert data["total"] == 1
            record = data["items"][0]
            assert record["title"] == "后室"
            assert record["item_id"] == ITEM
            assert record["token_hash"]

            r = client.post(
                f"/admin/api/items/{ITEM}/native-sync",
                json={"position_ticks": 9_000_000_000, "token_hash": record["token_hash"]},
                headers=headers,
            )
            assert r.status_code == 200
            assert zvideo_query(db, "SELECT play_duration FROM zvideo_playlist WHERE collection_id = ?", (COLLECTION,)) == [(900,)]

            r = client.post(f"/admin/api/items/{ITEM}/played", json={"played": True}, headers=headers)
            assert r.status_code == 200
            assert zvideo_query(db, "SELECT state FROM zvideo_list WHERE collection_id = ?", (COLLECTION,)) == [(2,)]
            assert zvideo_query(db, "SELECT COUNT(*) FROM zvideo_playlist WHERE collection_id = ?", (COLLECTION,)) == [(0,)]

            r = client.post(
                "/admin/api/records/delete",
                json={"token_hash": record["token_hash"], "item_id": ITEM},
                headers=headers,
            )
            assert r.status_code == 200
            assert client.get("/admin/api/records").json()["total"] == 0


def test_backup_logs_prune_metrics(tmp_path, upstream) -> None:
    upstream.seen["calls"].clear()
    upstream.seen["played"] = False
    settings = make_settings(tmp_path, upstream.url)
    with LiveServer(create_app(settings), free_port()) as server:
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            login(client)
            headers = {"X-Requested-With": "fetch"}
            backup = client.get("/admin/api/backup")
            assert backup.status_code == 200
            assert backup.content.startswith(b"SQLite format 3\x00")
            logs = client.get("/admin/api/logs", params={"limit": 100}).json()
            assert isinstance(logs["lines"], list)
            pruned = client.post("/admin/api/maintenance/prune", headers=headers)
            assert pruned.status_code == 200
            assert set(pruned.json()["removed"]) == {"events", "runtime"}
            metrics = client.get("/metrics").text
            assert "bridge_writer_available" in metrics


# ---- 存储：重看复位、旧库迁移、事件上限 ----
def _event(ticks: int, *, session: str | None = "s1", path: str = "/emby/Sessions/Playing/Progress") -> ProgressEvent:
    return ProgressEvent(
        method="POST",
        path=path,
        item_id="i1",
        position_ticks=ticks,
        play_session_id=session,
        has_position_ticks=True,
        body_format="json",
        body_summary="",
        received_at=1_792_991_725.0,
    )


def test_store_rewatch_resets_played(tmp_path) -> None:
    store = ProgressStore(str(tmp_path / "p.db"))
    token = token_hash("t")
    store.record(_event(57_000_000_000), token, user_id="u1")
    assert store.claim_played(token, "i1") is True
    store.record(_event(58_000_000_000), token, user_id="u1")
    assert store.get(token, "i1").played is True
    store.record(_event(5_000_000_000, session="new"), token, user_id="u1")
    assert store.get(token, "i1").played is False
    assert store.claim_played(token, "i1") is True
    store.close()


def test_store_rewind_without_session_resets_played(tmp_path) -> None:
    store = ProgressStore(str(tmp_path / "p.db"))
    token = token_hash("t")
    store.record(_event(57_000_000_000, session=None), token, user_id="u1")
    store.claim_played(token, "i1")
    store.record(_event(5_000_000_000, session=None), token, user_id="u1")
    assert store.get(token, "i1").played is False
    store.close()


def test_store_migrates_old_db_and_bounds_events(tmp_path) -> None:
    path = str(tmp_path / "old.db")
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE progress (
            token_hash TEXT NOT NULL, item_id TEXT NOT NULL, user_id TEXT, position_ticks INTEGER NOT NULL,
            played INTEGER NOT NULL DEFAULT 0, updated_at REAL NOT NULL, last_path TEXT,
            play_session_id TEXT, body_format TEXT, body_summary TEXT, PRIMARY KEY (token_hash, item_id));
        CREATE TABLE item_runtime (item_id TEXT PRIMARY KEY, runtime_ticks INTEGER NOT NULL, updated_at REAL NOT NULL);
        CREATE TABLE app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, kind TEXT NOT NULL,
            item_id TEXT, title TEXT, detail TEXT);
        INSERT INTO progress (token_hash, item_id, position_ticks, updated_at) VALUES ('h', 'i1', 100, 1.0);
        """
    )
    conn.commit()
    conn.close()
    store = ProgressStore(path)
    record = store.get("h", "i1")
    assert record is not None and record.native_ok is False
    store.mark_native("h", "i1", True)
    assert store.get("h", "i1").native_ok is True
    for index in range(2005):
        store.add_event("override", "i1", None, str(index))
    events = store.recent_events(9999)
    assert len(events) == 2000
    store.close()


# ---- 通知 ----
def test_notifier_payloads_and_cooldown(monkeypatch) -> None:
    runtime = SimpleNamespace(options=SimpleNamespace(webhook_url="https://oapi.dingtalk.com/robot/send?x=1"))
    notifier = Notifier(runtime, cooldown=60)
    assert notifier._payload("https://oapi.dingtalk.com/robot/send", "hi")["msgtype"] == "text"
    assert notifier._payload("https://open.feishu.cn/open-apis/bot/v2/hook/x", "hi")["msg_type"] == "text"

    sent: list[str] = []

    async def fake_send(url: str, text: str) -> None:
        sent.append(text)

    monkeypatch.setattr(notifier, "_send", fake_send)

    async def run() -> None:
        notifier.alert("k", "one")
        notifier.alert("k", "two")
        notifier.alert("k2", "three")
        await asyncio.sleep(0)

    asyncio.run(run())
    assert sent == ["one", "three"]


# ---- 审查回流：UserData 组合写、token 校验、开关、类型与重试 ----
def test_userdata_played_with_position_keeps_played(tmp_path, upstream) -> None:
    upstream.seen["calls"].clear()
    upstream.seen["played"] = False
    db = make_zvideo_db(tmp_path / "zvideo.db", playlist=100)
    with LiveServer(create_app(make_settings(tmp_path, upstream.url, db)), free_port()) as server:
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            r = client.post(
                f"/emby/Users/{USER}/Items/{ITEM}/UserData",
                json={"Played": True, "PlaybackPositionTicks": 6_000_000_000},
                headers={"X-Emby-Token": "combo-token"},
            )
            assert r.status_code == 204
            assert zvideo_query(db, "SELECT state FROM zvideo_list WHERE collection_id = ?", (COLLECTION,)) == [(2,)]
            assert zvideo_query(db, "SELECT COUNT(*) FROM zvideo_playlist WHERE collection_id = ?", (COLLECTION,)) == [(0,)]


def test_userdata_position_only_keeps_local_record(tmp_path, upstream) -> None:
    upstream.seen["calls"].clear()
    upstream.seen["played"] = False
    db = make_zvideo_db(tmp_path / "zvideo.db", playlist=100)
    settings = make_settings(tmp_path, upstream.url, db, native_min_interval=0.0)
    app = create_app(settings)
    with LiveServer(app, free_port()) as server:
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            token = "position-only"
            client.post(
                "/emby/Sessions/Playing/Progress?UserId=u1",
                json=progress_body(ITEM, 3_000_000_000),
                headers={"X-Emby-Token": token},
            )
            assert wait_for(
                lambda: zvideo_query(db, "SELECT play_duration FROM zvideo_playlist WHERE collection_id = ?", (COLLECTION,))
                == [(300,)]
            )
            r = client.post(
                f"/emby/Users/{USER}/Items/{ITEM}/UserData",
                json={"PlaybackPositionTicks": 6_000_000_000},
                headers={"X-Emby-Token": token},
            )
            assert r.status_code == 204
            record = app.state.store.get(token_hash(token), ITEM)
            assert record is not None
            assert record.played is False
            assert not any(event["kind"] == "unplayed" for event in app.state.store.recent_events(20))
            assert zvideo_query(db, "SELECT play_duration FROM zvideo_playlist WHERE collection_id = ?", (COLLECTION,)) == [(600,)]


def test_client_write_rejects_invalid_token(tmp_path) -> None:
    """伪造 token 不能借客户端写接口改极影视库；应退回上游（401）。"""
    up = FastAPI()

    def authorized(request: Request) -> bool:
        return request.headers.get("x-emby-token") == "good-token"

    @up.get("/emby/Users/u1/Items/{item}")
    async def item(request: Request, item: str) -> Response:
        if not authorized(request):
            return Response(status_code=401)
        return Response(content="{}", media_type="application/json")

    @up.post("/Users/u1/PlayedItems/{item}")
    async def played(request: Request, item: str) -> Response:
        return Response(status_code=204 if authorized(request) else 401)

    @up.get("/{path:path}")
    async def rest(path: str) -> Response:
        return Response(status_code=404)

    db = make_zvideo_db(tmp_path / "zvideo.db", playlist=100)
    with LiveServer(up, free_port()) as upstream:
        settings = make_settings(tmp_path, upstream.url, db)
        with LiveServer(create_app(settings), free_port()) as server:
            with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
                bad = client.post(
                    f"/Users/{USER}/PlayedItems/{ITEM}", headers={"X-Emby-Token": "bogus-token"}
                )
                assert bad.status_code == 401
                assert zvideo_query(db, "SELECT state FROM zvideo_list WHERE collection_id = ?", (COLLECTION,)) == [(1,)]
                good = client.post(
                    f"/Users/{USER}/PlayedItems/{ITEM}", headers={"X-Emby-Token": "good-token"}
                )
                assert good.status_code == 204
                assert zvideo_query(db, "SELECT state FROM zvideo_list WHERE collection_id = ?", (COLLECTION,)) == [(2,)]


def test_native_disabled_skips_auto_and_panel_played(tmp_path, upstream) -> None:
    upstream.seen["calls"].clear()
    upstream.seen["played"] = False
    db = make_zvideo_db(tmp_path / "zvideo.db", playlist=100)
    app = create_app(make_settings(tmp_path, upstream.url, db, native_min_interval=0.0))
    app.state.runtime.update(native_enabled=False)
    with LiveServer(app, free_port()) as server:
        app.state.store.save_runtimes({ITEM: 6000 * 10_000_000})
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            client.post(
                "/emby/Sessions/Playing/Progress?UserId=u1",
                json=progress_body(ITEM, 57_000_000_000),
                headers={"X-Emby-Token": "disabled-token"},
            )
            time.sleep(0.5)
            assert zvideo_query(db, "SELECT state FROM zvideo_list WHERE collection_id = ?", (COLLECTION,)) == [(1,)]
            assert zvideo_query(db, "SELECT play_duration FROM zvideo_playlist WHERE collection_id = ?", (COLLECTION,)) == [(100,)]
            login(client)
            r = client.post(
                f"/admin/api/items/{ITEM}/played", json={"played": True}, headers={"X-Requested-With": "fetch"}
            )
            assert r.status_code == 400
            assert "关闭" in r.json()["detail"]


def test_settings_rejects_non_string_allowed_ips(tmp_path, upstream) -> None:
    with LiveServer(create_app(make_settings(tmp_path, upstream.url)), free_port()) as server:
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            login(client)
            headers = {"X-Requested-With": "fetch"}
            for bad in (None, [], {}, 123):
                r = client.post("/admin/api/settings", json={"allowed_ips": bad}, headers=headers)
                assert r.status_code == 400, bad
            assert client.get("/admin/api/status").status_code == 200


def test_settings_reset_cannot_self_lock(tmp_path, upstream) -> None:
    settings = make_settings(tmp_path, upstream.url, allowed_ips="10.9.9.9")
    app = create_app(settings)
    app.state.runtime.update(allowed_ips="127.0.0.0/8")  # 环境变量默认不含当前 IP；模拟运行时已被放宽
    with LiveServer(app, free_port()) as server:
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            login(client)
            r = client.post("/admin/api/settings/reset", headers={"X-Requested-With": "fetch"})
            assert r.status_code == 400
            assert "白名单" in r.json()["detail"]
            assert client.get("/admin/api/status").status_code == 200


def test_status_survives_missing_native_db(tmp_path, upstream) -> None:
    missing = tmp_path / "missing-dir" / "zvideo.db"
    settings = make_settings(tmp_path, upstream.url, str(missing))
    with LiveServer(create_app(settings), free_port()) as server:
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            login(client)
            r = client.get("/admin/api/status")
            assert r.status_code == 200
            body = r.json()
            assert body["writer_available"] is True
            assert body["schema"]["ok"] is False
            assert any("error:" in item for item in body["schema"]["missing"])


def test_lookup_names_merges_all_accounts(tmp_path, upstream) -> None:
    db = make_zvideo_db(tmp_path / "zvideo.db", user="user-b", playlist=10)
    settings = make_settings(
        tmp_path, upstream.url, db, native_user="", native_user_map={USER: "user-a", "u2": "user-b"}
    )
    app = create_app(settings)
    names = app.state.proxy.lookup_names([ITEM])
    assert names[ITEM]["title"] == "后室"
    assert names[ITEM]["file"] == "后室.mkv"


class _BrokenWriter:
    def resolve(self, item_id: str):
        return ParsedItem(COLLECTION, CLASSIFICATION)

    def write_position(self, *args, **kwargs):
        raise RuntimeError("db down")

    def mark_played(self, item):
        raise RuntimeError("db down")

    def mark_unplayed(self, item):
        raise RuntimeError("db down")

    def list_skips(self, collection_id):
        return []

    def check_schema(self):
        return {"ok": True, "missing": []}


def test_played_native_failure_releases_claim(tmp_path, upstream, monkeypatch) -> None:
    upstream.seen["calls"].clear()
    upstream.seen["played"] = False
    monkeypatch.setattr("app.proxy.PLAYED_RETRY_DELAYS", (0.01, 0.01))
    db = make_zvideo_db(tmp_path / "zvideo.db", playlist=100)
    app = create_app(make_settings(tmp_path, upstream.url, db, native_min_interval=0.0))
    with LiveServer(app, free_port()) as server:
        app.state.store.save_runtimes({ITEM: 6000 * 10_000_000})
        app.state.proxy._writers[USER] = _BrokenWriter()
        with httpx.Client(base_url=server.url, timeout=10, trust_env=False) as client:
            token = "broken-native"
            client.post(
                "/emby/Sessions/Playing/Progress?UserId=u1",
                json=progress_body(ITEM, 57_000_000_000),
                headers={"X-Emby-Token": token},
            )
            assert wait_for(
                lambda: (record := app.state.store.get(token_hash(token), ITEM)) is not None
                and record.played is False
                and ITEM in app.state.proxy._played_retry_at,
                timeout=5,
            ), "原生已看写入失败后应释放 claim 并进入冷却"
            # 冷却期内再次上报不应立刻重新 claim
            client.post(
                "/emby/Sessions/Playing/Progress?UserId=u1",
                json=progress_body(ITEM, 58_000_000_000),
                headers={"X-Emby-Token": token},
            )
            time.sleep(0.2)
            assert app.state.store.get(token_hash(token), ITEM).played is False


def test_store_drag_back_same_session_keeps_played(tmp_path) -> None:
    store = ProgressStore(str(tmp_path / "p.db"))
    token = token_hash("t")
    store.record(_event(57_000_000_000, session="s1"), token, user_id="u1")
    assert store.claim_played(token, "i1") is True
    store.record(_event(5_000_000_000, session="s1"), token, user_id="u1")
    assert store.get(token, "i1").played is True
    store.close()
