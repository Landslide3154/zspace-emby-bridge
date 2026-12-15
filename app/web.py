"""控制台：首次设置密码、登录、设置、搜索、事件、维护与指标。"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import ipaddress
import os
import secrets
import tempfile
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
from starlette.background import BackgroundTask

from .config import Settings
from .logbuffer import BUFFER
from .runtime import RuntimeConfig
from .store import ProgressStore
from .web_ui import ADMIN_HTML

ASSETS = Path(__file__).parent / "assets"
# 图标 URL 带内容哈希：换图标后浏览器不会再拿旧缓存
ICON_V = hashlib.sha256((ASSETS / "icon-256.png").read_bytes()).hexdigest()[:10]
ADMIN_PAGE = ADMIN_HTML.replace("__ICON_V__", ICON_V)
NO_CACHE = {"Cache-Control": "no-cache, must-revalidate"}
COOKIE_NAME = "bridge_admin"
SESSION_TTL = 7 * 24 * 3600
PASSWORD_KEY = "admin_password"
SECRET_KEY = "admin_secret"
MIN_PASSWORD = 6
MAX_FAILURES = 5
FAILURE_WINDOW = 600


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 200_000).hex()
    return f"{salt}${digest}"


def verify_password(stored: str, password: str) -> bool:
    try:
        salt, digest = stored.split("$", 1)
        expected_salt = bytes.fromhex(salt)
    except ValueError:
        return False
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), expected_salt, 200_000).hex()
    return hmac.compare_digest(digest, candidate)


def ip_allowed(ip: str, raw: str) -> bool:
    """白名单支持具体 IP 与 CIDR；空表示不限制。"""
    entries = [item.strip() for item in raw.replace(";", ",").split(",") if item.strip()]
    if not entries:
        return True
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return ip in entries
    for entry in entries:
        try:
            if "/" in entry:
                if address in ipaddress.ip_network(entry, strict=False):
                    return True
            elif address == ipaddress.ip_address(entry):
                return True
        except ValueError:
            if ip == entry:
                return True
    return False


class AdminAuth:
    """单管理员密码：首次由面板设置，也可以用 ADMIN_PASSWORD 预置。"""

    def __init__(self, store: ProgressStore, settings: Settings) -> None:
        self._store = store
        stored = store.get_settings()
        if PASSWORD_KEY not in stored and settings.admin_password:
            store.put_settings(
                {PASSWORD_KEY: hash_password(settings.admin_password), SECRET_KEY: secrets.token_hex(32)}
            )
        self._password = ""
        self._secret = ""
        self._load()

    def _load(self) -> None:
        stored = self._store.get_settings()
        self._password = stored.get(PASSWORD_KEY, "")
        self._secret = stored.get(SECRET_KEY, "")

    @property
    def needs_setup(self) -> bool:
        return not self._password

    def setup(self, password: str) -> None:
        if len(password) < MIN_PASSWORD:
            raise ValueError(f"密码至少 {MIN_PASSWORD} 位")
        self._store.put_settings(
            {PASSWORD_KEY: hash_password(password), SECRET_KEY: secrets.token_hex(32)}
        )
        self._load()

    def change_password(self, old: str, new: str) -> None:
        if not verify_password(self._password, old):
            raise ValueError("原密码不对")
        self.setup(new)

    def login(self, password: str) -> str | None:
        if not self._password or not verify_password(self._password, password):
            return None
        issued = str(int(time.time()))
        signature = hmac.new(self._secret.encode("utf-8"), issued.encode("utf-8"), hashlib.sha256).hexdigest()
        return f"{issued}.{signature}"

    def check(self, token: str | None) -> bool:
        if not token or "." not in token or not self._secret:
            return False
        issued, signature = token.split(".", 1)
        expected = hmac.new(self._secret.encode("utf-8"), issued.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return False
        try:
            return time.time() - int(issued) <= SESSION_TTL
        except ValueError:
            return False


def build_admin_router(
    settings: Settings,
    store: ProgressStore,
    runtime: RuntimeConfig,
    proxy: Any,
    auth: AdminAuth,
    version: str,
) -> APIRouter:
    router = APIRouter()
    failures: dict[str, list[float]] = {}

    def client_ip(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def ip_ok(request: Request) -> bool:
        return ip_allowed(client_ip(request), runtime.options.allowed_ips)

    def authenticated(request: Request) -> bool:
        return auth.check(request.cookies.get(COOKIE_NAME))

    def pre_guard(request: Request, *, csrf: bool = True) -> JSONResponse | None:
        """未登录也要过的检查：IP 白名单 + 写请求必须带 X-Requested-With。"""
        if not ip_ok(request):
            return JSONResponse({"detail": "该 IP 不在白名单里"}, status_code=403)
        if csrf and request.method not in {"GET", "HEAD"} and request.headers.get("x-requested-with") != "fetch":
            return JSONResponse({"detail": "缺少 X-Requested-With"}, status_code=400)
        return None

    def guard(request: Request) -> JSONResponse | None:
        denied = pre_guard(request)
        if denied is not None:
            return denied
        if not authenticated(request):
            return JSONResponse({"detail": "请先登录"}, status_code=401)
        return None

    async def json_body(request: Request) -> dict:
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001 - 空 body / 非法 JSON 都按空对象处理
            return {}
        return body if isinstance(body, dict) else {}

    def writer():
        return getattr(proxy, "writer", None)

    def lookup_names(item_ids: list[str]) -> dict[str, dict]:
        if hasattr(proxy, "lookup_names"):
            try:
                return proxy.lookup_names(item_ids)
            except Exception:  # noqa: BLE001
                return {}
        lookup = getattr(writer(), "lookup", None)
        if lookup is None:
            return {}
        try:
            return lookup(item_ids)
        except Exception:  # noqa: BLE001
            return {}

    def with_names(records: list[dict]) -> list[dict]:
        names: dict[str, dict] = {}
        if records:
            try:
                names = lookup_names([record.get("item_id") or "" for record in records])
            except Exception:  # noqa: BLE001 - 名字只用于展示，取不到不算错
                names = {}
        for record in records:
            info = names.get(record.get("item_id") or "") or {}
            record["title"] = info.get("title")
            record["file"] = info.get("file")
            record["runtime_ticks"] = store.get_runtime(record.get("item_id") or "")
        return records

    def collect_records(query: str, limit: int, offset: int) -> tuple[list[dict], int]:
        """同步查库（在线程池里调用）：拉最近记录，按片名/文件名/item_id/路径过滤后分页。"""
        records = with_names(store.recent(5000))
        needle = query.strip().lower()
        if needle:
            records = [
                record
                for record in records
                if needle in (record.get("title") or "").lower()
                or needle in (record.get("file") or "").lower()
                or needle in (record.get("item_id") or "").lower()
                or needle in (record.get("path") or "").lower()
            ]
        total = len(records)
        return records[offset : offset + limit], total

    @router.api_route("/icon.png", methods=["GET", "HEAD"])
    async def icon_png() -> FileResponse:
        return FileResponse(ASSETS / "icon-256.png", media_type="image/png", headers=NO_CACHE)

    @router.api_route("/icon-192.png", methods=["GET", "HEAD"])
    async def icon_192() -> FileResponse:
        return FileResponse(ASSETS / "icon-192.png", media_type="image/png", headers=NO_CACHE)

    @router.api_route("/favicon.ico", methods=["GET", "HEAD"])
    async def favicon() -> FileResponse:
        return FileResponse(ASSETS / "icon-64.png", media_type="image/png", headers=NO_CACHE)

    @router.get("/admin", response_class=HTMLResponse)
    async def admin_page() -> HTMLResponse:
        return HTMLResponse(ADMIN_PAGE, headers=NO_CACHE)

    @router.get("/admin/api/session")
    async def session(request: Request) -> dict:
        # 这个接口不要求白名单通过，页面要靠 allowed 字段展示“IP 不在白名单”
        return {
            "authenticated": authenticated(request),
            "needs_setup": auth.needs_setup,
            "version": version,
            "allowed": ip_ok(request),
        }

    @router.post("/admin/api/setup")
    async def setup(request: Request) -> JSONResponse:
        denied = pre_guard(request)
        if denied is not None:
            return denied
        if not auth.needs_setup:
            return JSONResponse({"detail": "已经设置过密码"}, status_code=400)
        body = await json_body(request)
        try:
            auth.setup(str(body.get("password", "")))
        except ValueError as exc:
            return JSONResponse({"detail": str(exc)}, status_code=400)
        token = auth.login(str(body.get("password")))
        response = JSONResponse({"ok": True})
        response.set_cookie(COOKIE_NAME, token or "", httponly=True, samesite="strict", max_age=SESSION_TTL)
        return response

    @router.post("/admin/api/login")
    async def login(request: Request) -> JSONResponse:
        denied = pre_guard(request)
        if denied is not None:
            return denied
        ip = client_ip(request)
        now = time.time()
        attempts = [stamp for stamp in failures.get(ip, []) if now - stamp < FAILURE_WINDOW]
        if len(attempts) >= MAX_FAILURES:
            return JSONResponse({"detail": "尝试次数过多，请 10 分钟后再试"}, status_code=429)
        body = await json_body(request)
        token = auth.login(str(body.get("password", "")))
        if token is None:
            failures[ip] = attempts + [now]
            return JSONResponse({"detail": "密码不对"}, status_code=401)
        failures.pop(ip, None)
        response = JSONResponse({"ok": True})
        response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="strict", max_age=SESSION_TTL)
        return response

    @router.post("/admin/api/logout")
    async def logout(request: Request) -> JSONResponse:
        denied = pre_guard(request)
        if denied is not None:
            return denied
        response = JSONResponse({"ok": True})
        response.delete_cookie(COOKIE_NAME)
        return response

    @router.post("/admin/api/password")
    async def change_password(request: Request) -> Any:
        denied = guard(request)
        if denied is not None:
            return denied
        body = await json_body(request)
        try:
            auth.change_password(str(body.get("old", "")), str(body.get("new", "")))
        except ValueError as exc:
            return JSONResponse({"detail": str(exc)}, status_code=400)
        token = auth.login(str(body.get("new", "")))
        response = JSONResponse({"ok": True})
        response.set_cookie(COOKIE_NAME, token or "", httponly=True, samesite="strict", max_age=SESSION_TTL)
        return response

    @router.get("/admin/api/status")
    async def status(request: Request) -> Any:
        denied = guard(request)
        if denied is not None:
            return denied
        writer_status = (
            await asyncio.to_thread(proxy.writer_status)
            if hasattr(proxy, "writer_status")
            else {"available": bool(writer()), "users": [], "schema": {"ok": True, "missing": []}}
        )
        recent = await asyncio.to_thread(store.recent, 12)
        recent = await asyncio.to_thread(with_names, recent)
        events = await asyncio.to_thread(store.recent_events, 8)
        sessions = await asyncio.to_thread(with_names, proxy.sessions_view())
        return {
            "version": version,
            "upstream": runtime.options.upstream_url or settings.upstream_url,
            "native_mode": settings.native_mode,
            "native_enabled": runtime.options.native_enabled,
            "writer_available": bool(writer_status.get("available")),
            "writer_users": writer_status.get("users", []),
            "schema": writer_status.get("schema", {"ok": True, "missing": []}),
            "listen_port": settings.listen_port,
            "progress_records": await asyncio.to_thread(store.count),
            "stats": proxy.stats,
            "recent": recent,
            "events": events,
            "sessions": sessions,
        }

    @router.get("/admin/api/settings")
    async def get_settings(request: Request) -> Any:
        denied = guard(request)
        if denied is not None:
            return denied
        options = runtime.options
        return {
            "native_enabled": options.native_enabled,
            "played_threshold": options.played_threshold,
            "native_min_interval": options.native_min_interval,
            "sync_grace_seconds": options.sync_grace_seconds,
            "sync_stream_prefs": options.sync_stream_prefs,
            "collection_cover": options.collection_cover,
            "log_level": options.log_level,
            "upstream_url": options.upstream_url,
            "allowed_ips": options.allowed_ips,
            "webhook_url": options.webhook_url,
        }

    @router.post("/admin/api/settings")
    async def save_settings(request: Request) -> Any:
        denied = guard(request)
        if denied is not None:
            return denied
        body = await json_body(request)
        if "allowed_ips" in body:
            raw_ips = body.get("allowed_ips")
            if not isinstance(raw_ips, str):
                return JSONResponse(
                    {"detail": "白名单必须是字符串（逗号分隔的 IP 或 CIDR）"}, status_code=400
                )
            candidate = raw_ips.strip()
            if candidate and not ip_allowed(client_ip(request), candidate):
                return JSONResponse(
                    {"detail": f"新的白名单不包含当前 IP（{client_ip(request)}），保存后将无法访问面板"},
                    status_code=400,
                )
        previous_upstream = runtime.options.upstream_url
        try:
            options = runtime.update(**body)
        except (TypeError, ValueError) as exc:
            return JSONResponse({"detail": str(exc)}, status_code=400)
        if options.upstream_url != previous_upstream:
            await proxy.set_upstream(options.upstream_url)
        return {"ok": True, "options": options.__dict__}

    @router.post("/admin/api/settings/reset")
    async def reset_settings(request: Request) -> Any:
        denied = guard(request)
        if denied is not None:
            return denied
        default_ips = runtime.defaults.allowed_ips
        if default_ips and not ip_allowed(client_ip(request), default_ips):
            return JSONResponse(
                {"detail": f"恢复默认后当前 IP（{client_ip(request)}）不在环境变量白名单内，已取消"}, status_code=400
            )
        previous = runtime.options.upstream_url
        options = runtime.reset()
        if options.upstream_url != previous:
            await proxy.set_upstream(options.upstream_url)
        return {"ok": True, "options": options.__dict__}

    @router.post("/admin/api/upstream/test")
    async def upstream_test(request: Request) -> Any:
        denied = guard(request)
        if denied is not None:
            return denied
        body = await json_body(request)
        url = str(body.get("url") or "").strip()
        if url and not url.startswith(("http://", "https://")):
            return JSONResponse({"detail": "上游地址必须以 http:// 或 https:// 开头"}, status_code=400)
        return await proxy.test_upstream(url.rstrip("/") or None)

    @router.get("/admin/api/search")
    async def search(request: Request, q: str = "") -> Any:
        denied = guard(request)
        if denied is not None:
            return denied
        finder = getattr(writer(), "search", None)
        if finder is None:
            return {"query": q, "matches": []}
        try:
            matches = await asyncio.to_thread(finder, q, 20)
        except Exception as exc:  # noqa: BLE001
            return JSONResponse({"detail": f"查询失败：{type(exc).__name__}"}, status_code=500)
        return {"query": q, "matches": matches}

    @router.get("/admin/api/skips")
    async def skips(request: Request, q: str = "") -> Any:
        denied = guard(request)
        if denied is not None:
            return denied
        finder = getattr(writer(), "search", None)
        lister = getattr(writer(), "list_skips", None)
        if finder is None or lister is None:
            return {"query": q, "matches": []}
        try:
            matches = await asyncio.to_thread(finder, q, 10)
            for match in matches:
                match["skips"] = await asyncio.to_thread(lister, match["collection_id"])
        except Exception as exc:  # noqa: BLE001
            return JSONResponse({"detail": f"查询失败：{type(exc).__name__}"}, status_code=500)
        return {"query": q, "matches": matches}

    @router.get("/admin/api/records")
    async def records(request: Request, q: str = "", limit: int = 20, offset: int = 0) -> Any:
        denied = guard(request)
        if denied is not None:
            return denied
        limit = max(1, min(int(limit), 200))
        offset = max(0, int(offset))
        items, total = await asyncio.to_thread(collect_records, q, limit, offset)
        return {"query": q, "limit": limit, "offset": offset, "total": total, "items": items}

    @router.post("/admin/api/records/delete")
    async def delete_record(request: Request) -> Any:
        denied = guard(request)
        if denied is not None:
            return denied
        body = await json_body(request)
        token = str(body.get("token_hash") or "")
        item_id = str(body.get("item_id") or "")
        if not token or not item_id:
            return JSONResponse({"detail": "缺少 token_hash 或 item_id"}, status_code=400)
        await asyncio.to_thread(store.delete, token, item_id)
        return {"ok": True}

    @router.post("/admin/api/items/{item_id}/played")
    async def mark_item_played(request: Request, item_id: str) -> Any:
        denied = guard(request)
        if denied is not None:
            return denied
        body = await json_body(request)
        played = body.get("played")
        if not isinstance(played, bool):
            return JSONResponse({"detail": "played 必须是布尔值"}, status_code=400)
        token = body.get("token_hash")
        token = str(token) if isinstance(token, str) and token else None
        result = await proxy.admin_set_played(item_id, played, token)
        if not result.get("ok"):
            return JSONResponse(
                {"detail": result.get("detail", "操作失败"), "reason": result.get("reason", "")},
                status_code=int(result.get("status", 400)),
            )
        return result

    @router.post("/admin/api/items/{item_id}/native-sync")
    async def native_sync_item(request: Request, item_id: str) -> Any:
        denied = guard(request)
        if denied is not None:
            return denied
        body = await json_body(request)
        ticks: int | None = None
        raw_ticks = body.get("position_ticks")
        if isinstance(raw_ticks, int) and not isinstance(raw_ticks, bool):
            ticks = raw_ticks
        token = body.get("token_hash")
        token = str(token) if isinstance(token, str) and token else ""
        if ticks is None:
            candidates = await asyncio.to_thread(store.recent, 200)
            for record in candidates:
                if record["item_id"] == item_id and (not token or record["token_hash"] == token):
                    ticks = int(record["position_ticks"])
                    token = record["token_hash"]
                    break
        if ticks is None or ticks < 0:
            return JSONResponse({"detail": "缺少可用的进度位置"}, status_code=400)
        result = await proxy.admin_sync_position(item_id, ticks, token or None)
        if not result.get("ok"):
            return JSONResponse(
                {"detail": result.get("detail", "操作失败"), "reason": result.get("reason", "")},
                status_code=int(result.get("status", 400)),
            )
        return result

    @router.get("/admin/api/logs")
    async def logs(request: Request, limit: int = 200) -> Any:
        denied = guard(request)
        if denied is not None:
            return denied
        limit = max(1, min(int(limit), 500))
        return {"lines": BUFFER.lines(limit)}

    @router.get("/admin/api/backup")
    async def backup(request: Request) -> Any:
        denied = guard(request)
        if denied is not None:
            return denied
        fd, path = tempfile.mkstemp(prefix="bridge-backup-", suffix=".db")
        os.close(fd)
        try:
            await asyncio.to_thread(store.backup_to, path)
        except Exception as exc:  # noqa: BLE001
            try:
                os.unlink(path)
            except OSError:
                pass
            return JSONResponse({"detail": f"备份失败：{type(exc).__name__}"}, status_code=500)
        filename = f"progress-{time.strftime('%Y%m%d-%H%M%S')}.db"
        return FileResponse(
            path,
            media_type="application/octet-stream",
            filename=filename,
            background=BackgroundTask(os.unlink, path),
        )

    @router.post("/admin/api/maintenance/prune")
    async def prune(request: Request) -> Any:
        denied = guard(request)
        if denied is not None:
            return denied
        removed = await asyncio.to_thread(store.maintenance)
        return {"ok": True, "removed": removed}

    @router.get("/admin/api/export", response_class=PlainTextResponse)
    async def export_config(request: Request) -> Any:
        denied = guard(request)
        if denied is not None:
            return denied
        options = runtime.options
        lines = [
            "# 由控制台导出，可贴进 .env",
            f"UPSTREAM_URL={options.upstream_url or settings.upstream_url}",
            f"LISTEN_PORT={settings.listen_port}",
            f"DB_PATH={settings.db_path}",
            f"LOG_LEVEL={options.log_level}",
            f"PLAYED_THRESHOLD={options.played_threshold}",
            f"NATIVE_MODE={settings.native_mode}",
            f"NATIVE_DB_PATH={settings.native_db_path}",
            f"NATIVE_USER={settings.native_user}",
            f"NATIVE_MIN_INTERVAL={options.native_min_interval}",
            f"SYNC_GRACE_SECONDS={options.sync_grace_seconds}",
            f"SYNC_STREAM_PREFS={'true' if options.sync_stream_prefs else 'false'}",
            f"COLLECTION_COVER={'true' if options.collection_cover else 'false'}",
            f"ALLOWED_IPS={options.allowed_ips}",
            f"WEBHOOK_URL={options.webhook_url}",
        ]
        return PlainTextResponse("\n".join(lines) + "\n")

    @router.get("/metrics", response_class=PlainTextResponse)
    async def metrics() -> PlainTextResponse:
        stats = proxy.stats
        writer_ok = 1 if writer() is not None else 0
        lines = [
            "# HELP bridge_progress_total 收到的进度上报数",
            "# TYPE bridge_progress_total counter",
            f"bridge_progress_total {stats.get('progress', 0)}",
            "# HELP bridge_native_written_total 写库成功次数",
            "# TYPE bridge_native_written_total counter",
            f"bridge_native_written_total {stats.get('native_written', 0)}",
            "# HELP bridge_native_failed_total 写库失败次数",
            "# TYPE bridge_native_failed_total counter",
            f"bridge_native_failed_total {stats.get('native_failed', 0)}",
            "# HELP bridge_played_total 已看回写次数",
            "# TYPE bridge_played_total counter",
            f"bridge_played_total {stats.get('played', 0)}",
            "# HELP bridge_played_failed_total 已看回写失败次数",
            "# TYPE bridge_played_failed_total counter",
            f"bridge_played_failed_total {stats.get('played_failed', 0)}",
            "# HELP bridge_progress_records 本地进度记录数",
            "# TYPE bridge_progress_records gauge",
            f"bridge_progress_records {store.count()}",
            "# HELP bridge_writer_available 原生写入是否可用",
            "# TYPE bridge_writer_available gauge",
            f"bridge_writer_available {writer_ok}",
            "# HELP bridge_native_enabled 原生写入开关",
            "# TYPE bridge_native_enabled gauge",
            f"bridge_native_enabled {1 if runtime.options.native_enabled else 0}",
            "# HELP bridge_last_progress_timestamp 最近一次进度上报时间戳",
            "# TYPE bridge_last_progress_timestamp gauge",
            f"bridge_last_progress_timestamp {stats.get('last_progress_at', 0.0)}",
            "# HELP bridge_last_native_timestamp 最近一次写库成功时间戳",
            "# TYPE bridge_last_native_timestamp gauge",
            f"bridge_last_native_timestamp {stats.get('last_native_at', 0.0)}",
        ]
        return PlainTextResponse("\n".join(lines) + "\n")

    return router
