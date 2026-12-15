"""请求转发与观测：进度落本地库，读条目时把本地进度写回响应。"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, urlencode

import httpx
from fastapi import Request
from fastapi.responses import JSONResponse, Response, StreamingResponse
from starlette.background import BackgroundTask

from .config import Settings
from .native import build_writer, parse_item_id
from .redact import redact_json, redact_url
from .rewrite import COLLECTION_COVER_TAG, LocalProgress, collect_runtimes, is_rewritable_path, rewrite_payload
from .store import ProgressStore, token_hash

logger = logging.getLogger("bridge.proxy")

# 控制面：Sessions/Playing、/Progress、/Stopped 都以此前缀开头
CONTROL_PREFIX = "/sessions/playing"

_TOKEN_IN_AUTH = re.compile(r'Token="?([^",]+)"?', re.IGNORECASE)
_USER_IN_PATH = re.compile(r"^/(?:emby/)?users/([^/]+)/", re.IGNORECASE)
# 客户端主动标记已看/未看：POST/DELETE /Users/{uid}/PlayedItems/{id}
_PLAYED_ITEMS = re.compile(
    r"^/(?:emby/)?Users/(?P<uid>[^/]+)/PlayedItems/(?P<item>[^/]+)/?$", re.IGNORECASE
)
# 客户端写 UserData：POST /Users/{uid}/Items/{id}/UserData（极影视上游是 404，由代理补齐）
_USER_DATA = re.compile(
    r"^/(?:emby/)?Users/(?P<uid>[^/]+)/Items/(?P<item>[^/]+)/UserData/?$", re.IGNORECASE
)
# 合集的封面请求：/Items/collection_<cid>_<classid>/Images/Primary
_COLLECTION_IMAGE = re.compile(
    r"^/(?:emby/)?Items/(?P<item>collection_[^/]+)/Images/(?P<kind>[^/?#]+)", re.IGNORECASE
)
COVER_CACHE_SECONDS = 300.0
# 已看回写失败后的退避等待（秒）；最后一次尝试后进入冷却再重试
PLAYED_RETRY_DELAYS: tuple[float, ...] = (2.0, 4.0)
PLAYED_RETRY_COOLDOWN = 30.0


def extract_token(request: Request) -> str | None:
    """Hills 把 token 放 query（实测），标准 Emby 客户端放 header，两种都认。"""
    token_names = ("x-emby-token", "x-mediabrowser-token", "api_key", "apikey", "x-api-key")
    for params in (request.query_params, request.headers):
        for key, value in params.items():
            if key.lower() in token_names and value:
                return value
    authorization = request.headers.get("authorization") or request.query_params.get("X-Emby-Authorization") or ""
    match = _TOKEN_IN_AUTH.search(authorization)
    return match.group(1) if match else None


def extract_user_id(path: str, query: str = "") -> str | None:
    """用户 id：优先路径里的 {uid}，否则取 query 的 UserId（Hills 的 Sessions/* 走这条）。"""
    match = _USER_IN_PATH.match(path)
    if match is not None:
        user = match.group(1)
        if user.lower() != "me":
            return user
    for key, values in parse_qs(query, keep_blank_values=True).items():
        if key.lower() == "userid" and values:
            return values[0]
    return None


# 逐跳头不能转发，否则破坏连接语义
HOP_BY_HOP = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailer",
        "transfer-encoding",
        "upgrade",
        "host",
        "content-length",
    }
)


@dataclass(frozen=True)
class ProgressEvent:
    """一次 Sessions/Playing* 上报的观测结果。"""

    method: str
    path: str
    item_id: str | None
    position_ticks: int | None
    play_session_id: str | None
    has_position_ticks: bool
    body_format: str
    body_summary: str
    received_at: float
    audio_index: int | None = None
    subtitle_index: int | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "method": self.method,
            "path": self.path,
            "item_id": self.item_id,
            "position_ticks": self.position_ticks,
            "has_position_ticks": self.has_position_ticks,
            "play_session_id": self.play_session_id,
            "body_format": self.body_format,
            "body_summary": self.body_summary,
            "audio_index": self.audio_index,
            "subtitle_index": self.subtitle_index,
            "received_at": datetime.fromtimestamp(self.received_at, UTC).isoformat(),
        }


def _as_int(value: Any) -> int | None:
    """PositionTicks 可能是 int、float 或字符串；0 是合法值，不能当成缺失。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        if text.lstrip("-").isdigit():
            return int(text)
    return None


def is_control_path(path: str) -> bool:
    """Sessions/Playing* 判定：Hills 走 /emby 前缀（实测），同时兼容无前缀。"""
    normalized = path.lower().rstrip("/")
    return any(normalized.startswith(base + CONTROL_PREFIX) for base in ("/emby", ""))


def parse_progress_event(method: str, path: str, query: str, body: bytes) -> ProgressEvent | None:
    """识别 Sessions/Playing* 上报并抽出关键字段；非控制面返回 None。"""
    if method.upper() != "POST":
        return None
    if not is_control_path(path):
        return None

    data: dict[str, Any] = {}
    body_format = "empty"
    if body:
        try:
            parsed = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            parsed = None
        if isinstance(parsed, dict):
            data, body_format = parsed, "json"

    if body_format != "json" and query:
        pairs = parse_qs(query, keep_blank_values=True)
        flat = {key: values[-1] for key, values in pairs.items() if values}
        if flat:
            data, body_format = flat, "query"

    ticks = _as_int(data.get("PositionTicks"))
    item_id = data.get("ItemId") or data.get("itemId")
    play_session_id = data.get("PlaySessionId") or data.get("playSessionId")
    audio_index = _as_int(data.get("AudioStreamIndex"))
    subtitle_index = _as_int(data.get("SubtitleStreamIndex"))
    body_summary = _summarize(data)
    return ProgressEvent(
        method=method.upper(),
        path=path,
        item_id=str(item_id) if item_id is not None else None,
        position_ticks=ticks,
        play_session_id=str(play_session_id) if play_session_id is not None else None,
        has_position_ticks=ticks is not None,
        body_format=body_format,
        body_summary=body_summary,
        received_at=time.time(),
        audio_index=audio_index,
        subtitle_index=subtitle_index,
    )


def _summarize(data: dict[str, Any]) -> str:
    """给日志留一份脱敏、截断的请求体摘要，便于事后确认字段名。"""
    if not data:
        return ""
    try:
        text = json.dumps(redact_json(data), ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError):
        text = str(sorted(data))
    return text[:400]


# 响应方向要把 Content-Length 留下：HEAD 与 Range 都靠它，客户端会校验
# date/server 由本进程重新生成，原样转发会出现重复头
RESPONSE_DROP = HOP_BY_HOP - {"content-length"} | {"date", "server"}


class UpstreamProxy:
    """把请求转给极影视：进度落本地库，读条目时把本地进度写回响应。"""

    def __init__(self, settings: Settings, store: ProgressStore, runtime: Any = None, notifier: Any = None) -> None:
        self._settings = settings
        self._store = store
        self._runtime = runtime
        self._notifier = notifier
        self.stats: dict[str, float] = {
            "progress": 0,
            "native_written": 0,
            "native_failed": 0,
            "played": 0,
            "played_failed": 0,
            "last_progress_at": 0.0,
            "last_native_at": 0.0,
        }
        self._tasks: set[asyncio.Task] = set()
        user_names = {settings.native_user, *settings.native_user_map.values()} - {""}
        self._writers: dict[str, Any] = {}
        for name in sorted(user_names):
            writer = self._make_writer(name)
            if writer is not None:
                self._writers[name] = writer
        self._last_native: dict[str, float] = {}
        self._cover_first: dict[str, tuple[float, str | None]] = {}
        self._override_seen: dict[tuple[str, str], Any] = {}
        self._sessions: dict[str, dict] = {}
        self._item_locks: dict[str, asyncio.Lock] = {}
        self._played_retry_at: dict[str, float] = {}
        self._token_auth: dict[tuple[str, str], float] = {}
        upstream = runtime.options.upstream_url if runtime is not None else settings.upstream_url
        self._client = self._build_client(upstream)
        # 换上游时不能立刻 aclose 旧 client：正在播放的视频流还挂在旧连接池上。
        self._retired_clients: list[httpx.AsyncClient] = []

    def _make_writer(self, user_name: str) -> Any:
        return build_writer(
            self._settings.native_mode,
            db_path=self._settings.native_db_path,
            user_name=user_name,
            host=self._settings.ssh_host,
            port=self._settings.ssh_port,
            ssh_user=self._settings.ssh_user,
            password=self._settings.ssh_password,
        )

    def _user_name_for(self, user_id: str | None) -> str:
        mapping = self._settings.native_user_map
        if user_id and user_id in mapping:
            return mapping[user_id]
        return self._settings.native_user

    def _writer_for(self, user_id: str | None) -> Any:
        return self._writers.get(self._user_name_for(user_id))

    @property
    def writer(self) -> Any:
        """面板/搜索/封面兜底用的默认 writer。"""
        if self._settings.native_user in self._writers:
            return self._writers[self._settings.native_user]
        if self._writers:
            return self._writers[sorted(self._writers)[0]]
        return None

    @property
    def writer_users(self) -> list[str]:
        return sorted(self._writers)

    def writer_status(self) -> dict:
        writer = self.writer
        if writer is None:
            return {"available": False, "users": [], "schema": {"ok": True, "missing": [], "skipped": True}}
        try:
            schema = writer.check_schema() if hasattr(writer, "check_schema") else {"ok": True, "missing": []}
        except Exception as exc:  # noqa: BLE001 - 结构巡检失败也要让面板能打开
            schema = {"ok": False, "missing": [f"error:{type(exc).__name__}"]}
        return {"available": True, "users": self.writer_users, "schema": schema}

    def lookup_names(self, item_ids: list[str]) -> dict[str, dict]:
        """跨所有账号合并条目名称，面板展示用。"""
        merged: dict[str, dict] = {}
        for writer in self._writers.values():
            lookup = getattr(writer, "lookup", None)
            if lookup is None:
                continue
            try:
                found = lookup(item_ids)
            except Exception:
                continue
            for item_id, info in found.items():
                current = merged.get(item_id, {})
                merged[item_id] = {
                    "title": info.get("title") or current.get("title"),
                    "file": info.get("file") or current.get("file"),
                }
        return merged

    def _build_client(self, upstream: str) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=upstream,
            # read 不设上限：暂停播放时连接会长时间空闲，超时会把视频流掐断
            timeout=httpx.Timeout(connect=10.0, read=None, write=60.0, pool=10.0),
            limits=httpx.Limits(max_connections=32, max_keepalive_connections=8),
            follow_redirects=False,
            # 纯局域网：不吃系统代理环境变量（本机 NO_PROXY 里的 [::1] 还会让 httpx 解析报错）
            trust_env=False,
        )

    async def aclose(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks.clear()
        await self._client.aclose()
        for client in self._retired_clients:
            await client.aclose()
        self._retired_clients.clear()

    async def set_upstream(self, upstream: str) -> None:
        """换上游地址：新请求走新连接池，旧连接池留给在播的视频流。"""
        old = self._client
        self._client = self._build_client(upstream)
        self._retired_clients.append(old)
        # 换上游是低频操作；保留最近几个旧连接池给在播流，超过上限才回收最旧的
        while len(self._retired_clients) > 8:
            await self._retired_clients.pop(0).aclose()

    @property
    def upstream_url(self) -> str:
        return str(self._client.base_url).rstrip("/")

    async def test_upstream(self, url: str | None = None) -> dict:
        started = time.perf_counter()
        client = self._client
        temporary = False
        if url and url.rstrip("/") != self.upstream_url:
            client = self._build_client(url)
            temporary = True
        try:
            response = await client.get("/System/Info/Public", timeout=5.0)
            elapsed = round((time.perf_counter() - started) * 1000)
            payload = response.json() if response.status_code == 200 else {}
            return {
                "ok": response.status_code == 200,
                "status": response.status_code,
                "ms": elapsed,
                "server": payload.get("ServerName") if isinstance(payload, dict) else None,
                "version": payload.get("Version") if isinstance(payload, dict) else None,
            }
        except Exception as exc:  # 网络问题直接回报给面板
            return {"ok": False, "error": type(exc).__name__, "ms": round((time.perf_counter() - started) * 1000)}
        finally:
            if temporary:
                await client.aclose()

    def sessions_view(self) -> list[dict]:
        now = time.time()
        active = [
            {
                "item_id": item_id,
                "position_ticks": info["position_ticks"],
                "user_id": info.get("user_id"),
                "active_for": round(now - info["updated_at"]),
            }
            for item_id, info in self._sessions.items()
            if now - info["updated_at"] < 180
        ]
        return sorted(active, key=lambda entry: entry["active_for"])

    @property
    def _options(self):
        return self._runtime.options if self._runtime is not None else None

    def _option(self, name: str, default):
        options = self._options
        return getattr(options, name, default) if options is not None else default

    def _alert(self, key: str, text: str) -> None:
        if self._notifier is not None:
            self._notifier.alert(key, text)

    async def handle(self, request: Request) -> Response:
        started = time.perf_counter()
        body = await request.body()
        target = request.url.path + (f"?{request.url.query}" if request.url.query else "")

        token = extract_token(request)
        token_id = token_hash(token) if token else ""
        user_id = extract_user_id(request.url.path, request.url.query)

        event = parse_progress_event(request.method, request.url.path, request.url.query, body)
        if event is not None:
            self._record(event, token_id, user_id)
            self._track_session(event, user_id)
            self._maybe_write_back(event, token_id, user_id, token)
            self._sync_native(event, token_id, user_id)
        else:
            handled = await self._handle_client_write(request, body, token_id, user_id, token)
            if handled is not None:
                return handled

        client = self._client
        headers = {key: value for key, value in request.headers.items() if key.lower() not in HOP_BY_HOP}
        outgoing = client.build_request(request.method, target, headers=headers, content=body)
        try:
            upstream = await client.send(outgoing, stream=True)
        except httpx.TimeoutException:
            logger.warning("上游超时 %s %s", request.method, redact_url(request.url.path))
            return JSONResponse({"error": "upstream timeout"}, status_code=504)
        except httpx.ConnectError:
            logger.error("上游连不上 %s %s", request.method, redact_url(request.url.path))
            return JSONResponse({"error": "upstream unreachable"}, status_code=502)
        except httpx.HTTPError as exc:
            logger.error("上游请求失败 %s %s: %s", request.method, redact_url(request.url.path), type(exc).__name__)
            return JSONResponse({"error": f"upstream error: {type(exc).__name__}"}, status_code=502)

        logger.debug(
            "%s %s -> %s %.1fms",
            request.method,
            redact_url(target),
            upstream.status_code,
            (time.perf_counter() - started) * 1000,
        )
        cover = await self._collection_cover(request, upstream, client)
        if cover is not None:
            return cover
        if self._should_rewrite(request, upstream, token_id):
            return await self._rewritten(upstream, token_id)
        response_headers = {key: value for key, value in upstream.headers.items() if key.lower() not in RESPONSE_DROP}
        return StreamingResponse(
            upstream.aiter_raw(),
            status_code=upstream.status_code,
            headers=response_headers,
            background=BackgroundTask(upstream.aclose),
        )

    async def _handle_client_write(
        self, request: Request, body: bytes, token_id: str, user_id: str | None, token: str | None
    ) -> Response | None:
        """补齐客户端主动写：PlayedItems（已看/未看）与 UserData。返回 None 表示照旧透传。"""
        method = request.method.upper()
        if method not in {"POST", "DELETE"}:
            return None
        if not token:
            # 没有凭据的写请求照旧交给上游（会被 401），不让匿名客户端改极影视库
            return None
        if not self._option("native_enabled", True):
            return None
        played_match = _PLAYED_ITEMS.match(request.url.path)
        data_match = _USER_DATA.match(request.url.path)
        if played_match is None and data_match is None:
            return None
        match = played_match or data_match
        assert match is not None
        uid = match.group("uid")
        item_id = match.group("item")
        writer = self._writer_for(uid)
        if writer is None:
            return None
        if not await self._authorize_client_write(uid, token, item_id):
            # 无效 token 不绕过上游鉴权：照旧透传，让上游返回 401
            return None
        try:
            item = await asyncio.to_thread(writer.resolve, item_id)
        except Exception as exc:
            logger.warning("客户端写入解析条目失败 item=%s: %s", item_id, type(exc).__name__)
            return None
        if item is None:
            return None

        async with self._item_lock(item_id):
            return await self._apply_client_write(
                played_match is not None, method, item, item_id, token_id, user_id, body, writer
            )

    def _item_lock(self, item_id: str) -> asyncio.Lock:
        """同一 item 的原生写入串行化：避免旧的进度写入与已看/未看竞态。"""
        lock = self._item_locks.get(item_id)
        if lock is None:
            if len(self._item_locks) > 512:
                self._item_locks = {key: value for key, value in self._item_locks.items() if value.locked()}
            lock = asyncio.Lock()
            self._item_locks[item_id] = lock
        return lock

    async def _authorize_client_write(self, uid: str, token: str, item_id: str) -> bool:
        """客户端主动写之前，用上游读一次条目确认 token 有效（短缓存）。

        极影视的 Emby 层对未授权的读请求返回 401；只有确认这把 token 能读该用户
        的条目，才允许代理替它写原生库，避免伪造 token 越权改库。
        """
        key = (uid, token_hash(token))
        now = time.monotonic()
        if self._token_auth.get(key, 0.0) > now:
            return True
        try:
            response = await self._client.get(
                f"/emby/Users/{uid}/Items/{item_id}",
                headers={"X-Emby-Token": token},
                timeout=5.0,
            )
            ok = response.status_code == 200
        except httpx.HTTPError:
            ok = False
        if ok:
            if len(self._token_auth) > 512:
                self._token_auth = {item: stamp for item, stamp in self._token_auth.items() if stamp > now}
            self._token_auth[key] = now + 60.0
        return ok

    async def _apply_client_write(
        self,
        is_played_items: bool,
        method: str,
        item: Any,
        item_id: str,
        token_id: str,
        user_id: str | None,
        body: bytes,
        writer: Any,
    ) -> Response | None:
        if is_played_items:
            played = method == "POST"
            action = "已看" if played else "未看"
            try:
                result = await asyncio.to_thread(writer.mark_played if played else writer.mark_unplayed, item)
            except Exception as exc:
                self._write_failed(item_id, exc)
                return JSONResponse({"detail": "写入极影视失败"}, status_code=502)
            if not result.changed:
                return None
            self._after_client_played(token_id, item_id, played, f"客户端标记{action}")
            logger.info("客户端%s已写入 collection=%s video=%s", action, item.collection_id, item.video_id or "-")
            return Response(status_code=204)

        # UserData：极影视上游是 404，这里补齐 Played / PlaybackPositionTicks 两种写入
        try:
            payload = json.loads(body) if body else {}
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None
        if not isinstance(payload, dict):
            return None
        played = payload.get("Played") if isinstance(payload.get("Played"), bool) else None
        ticks = _as_int(payload.get("PlaybackPositionTicks"))
        if played is None and ticks is None:
            return None
        actions: list[str] = []
        try:
            if played is not None:
                # 已看/未看与位置不能同时写：先 mark 再 write_position 会把 state 复位成观看中
                result = await asyncio.to_thread(writer.mark_played if played else writer.mark_unplayed, item)
                if not result.changed:
                    return None
                actions.append("已看" if played else "未看")
            elif ticks is not None and ticks >= 0:
                seconds = ticks // 10_000_000
                result = await asyncio.to_thread(writer.write_position, item, seconds)
                if not result.changed:
                    return None
                actions.append(f"位置 {seconds}s")
        except Exception as exc:
            self._write_failed(item_id, exc)
            return JSONResponse({"detail": "写入极影视失败"}, status_code=502)
        if played is True:
            self._after_client_played(token_id, item_id, True, "客户端 UserData 写入：" + "、".join(actions))
        elif played is False:
            self._after_client_played(token_id, item_id, False, "客户端 UserData 写入：" + "、".join(actions))
        elif ticks is not None and ticks >= 0:
            # 只写位置：不动已看标记，也不记“未看”
            if token_id:
                self._store.set_position(token_id, item_id, ticks, user_id)
                self._store.mark_native(token_id, item_id, True)
            self._store.add_event("client_write", item_id, None, f"客户端 UserData 写入：位置 {ticks // 10_000_000}s")
        logger.info("客户端 UserData 已写入 item=%s actions=%s", item_id, "、".join(actions))
        return Response(status_code=204)

    def _after_client_played(self, token_id: str, item_id: str, played: bool, detail: str) -> None:
        if played:
            if token_id:
                self._store.set_played(token_id, item_id, True)
            else:
                self._store.set_played_item(item_id, True)
            self._store.add_event("played", item_id, None, detail)
        else:
            if token_id:
                self._store.delete(token_id, item_id)
            else:
                self._store.delete_item(item_id)
            self._store.add_event("unplayed", item_id, None, detail)

    def _write_failed(self, item_id: str, exc: Exception) -> None:
        self.stats["native_failed"] += 1
        logger.warning("写入极影视失败 item=%s: %s: %s", item_id, type(exc).__name__, str(exc)[:200])
        self._alert(f"native-fail:{item_id}", f"极影视进度桥：写入失败\nitem={item_id}\n{type(exc).__name__}: {str(exc)[:200]}")

    def writer_for_user(self, user_id: str | None) -> Any:
        return self._writer_for(user_id)

    async def admin_set_played(self, item_id: str, played: bool, token_id: str | None = None) -> dict:
        """面板「标记已看/未看」：与进度写入共用 item 锁，按记录所属账号写原生库。"""
        if not self._option("native_enabled", True):
            return {"ok": False, "status": 400, "detail": "原生进度写入已在设置中关闭，请先开启"}
        record = self._store.get(token_id, item_id) if token_id else None
        writer = self._writer_for(record.user_id if record is not None else None)
        if writer is None:
            return {"ok": False, "status": 400, "detail": "原生写入未配置，无法标记极影视已看状态"}
        async with self._item_lock(item_id):
            try:
                item = await asyncio.to_thread(writer.resolve, item_id)
            except Exception as exc:
                self._write_failed(item_id, exc)
                return {"ok": False, "status": 500, "detail": "解析条目失败"}
            if item is None:
                return {"ok": False, "status": 400, "detail": "无法识别这个条目 id"}
            try:
                action = writer.mark_played if played else writer.mark_unplayed
                result = await asyncio.to_thread(action, item)
            except Exception as exc:
                self._write_failed(item_id, exc)
                return {"ok": False, "status": 500, "detail": "写极影视失败"}
            if not result.changed:
                return {
                    "ok": False,
                    "status": 400,
                    "detail": "极影视里没有可更新的记录",
                    "reason": getattr(result, "reason", ""),
                }
            if played:
                if token_id:
                    self._store.set_played(token_id, item_id, True)
                else:
                    self._store.set_played_item(item_id, True)
                self._store.add_event("played", item_id, None, "面板标记已看")
            else:
                if token_id:
                    self._store.delete(token_id, item_id)
                else:
                    self._store.delete_item(item_id)
                self._store.add_event("unplayed", item_id, None, "面板标记未看")
        return {"ok": True, "changed": result.changed}

    async def admin_sync_position(self, item_id: str, ticks: int, token_id: str | None = None) -> dict:
        """面板「写回原生进度」：只写位置，不改已看状态。"""
        if not self._option("native_enabled", True):
            return {"ok": False, "status": 400, "detail": "原生进度写入已在设置中关闭，请先开启"}
        if ticks < 0:
            return {"ok": False, "status": 400, "detail": "缺少可用的进度位置"}
        record = self._store.get(token_id, item_id) if token_id else None
        writer = self._writer_for(record.user_id if record is not None else None)
        if writer is None:
            return {"ok": False, "status": 400, "detail": "原生写入未配置，无法写回"}
        async with self._item_lock(item_id):
            try:
                item = await asyncio.to_thread(writer.resolve, item_id)
            except Exception as exc:
                self._write_failed(item_id, exc)
                return {"ok": False, "status": 500, "detail": "解析条目失败"}
            if item is None:
                return {"ok": False, "status": 400, "detail": "无法识别这个条目 id"}
            try:
                result = await asyncio.to_thread(
                    writer.write_position, item, ticks // 10_000_000, reset_state=False
                )
            except Exception as exc:
                self._write_failed(item_id, exc)
                return {"ok": False, "status": 500, "detail": "写极影视失败"}
            if not result.changed:
                return {
                    "ok": False,
                    "status": 400,
                    "detail": "极影视里没有可更新的记录",
                    "reason": getattr(result, "reason", ""),
                }
            if token_id:
                self._store.mark_native(token_id, item_id, True)
            self._store.add_event("native_sync", item_id, None, "面板手动写回原生进度")
        return {"ok": True, "changed": result.changed}

    async def _collection_cover(
        self, request: Request, upstream: httpx.Response, client: httpx.AsyncClient
    ) -> Response | None:
        """合集没有封面时，用合集里第一条的封面兜底。

        极影视的 Emby 层对手动合集（没设封面）返回 404，客户端只显示空白；
        这里把请求换成第一条的 `video_<vid>_<cid>_<classid>` 封面，字节原样返回。
        兜底失败时保留原始 404 响应（不能提前关掉它，否则会读已关闭的流）。
        """
        if upstream.status_code != 404 or request.method.upper() != "GET":
            return None
        if not self._option("collection_cover", True) or self.writer is None:
            return None
        match = _COLLECTION_IMAGE.match(request.url.path)
        if match is None:
            return None
        parsed = parse_item_id(match.group("item"))
        if parsed is None:
            return None
        video_id = self._first_video(parsed.collection_id)
        if not video_id:
            return None
        child = f"video_{video_id}_{parsed.collection_id}_{parsed.classification_id}"
        path = request.url.path[: match.start("item")] + child + request.url.path[match.end("item") :]
        query = [(key, value) for key, value in request.query_params.multi_items() if key.lower() != "tag"]
        target = path + (f"?{urlencode(query)}" if query else "")
        headers = {key: value for key, value in request.headers.items() if key.lower() not in HOP_BY_HOP}
        try:
            fallback = await client.send(client.build_request("GET", target, headers=headers), stream=True)
        except httpx.HTTPError as exc:
            logger.warning("合集封面兜底失败 item=%s: %s", match.group("item"), type(exc).__name__)
            return None
        if fallback.status_code != 200:
            await fallback.aclose()
            return None
        await upstream.aclose()
        logger.info("合集封面兜底 %s -> %s", match.group("item"), child)
        response_headers = {
            key: value for key, value in fallback.headers.items() if key.lower() not in RESPONSE_DROP
        }
        return StreamingResponse(
            fallback.aiter_raw(),
            status_code=200,
            headers=response_headers,
            background=BackgroundTask(fallback.aclose),
        )

    def _first_video(self, collection_id: str) -> str | None:
        """合集里第一条的 video_id；缓存 5 分钟。"""
        now = time.time()
        cached = self._cover_first.get(collection_id)
        if cached is not None and cached[0] > now:
            return cached[1]
        lookup = getattr(self.writer, "first_video_id", None)
        video_id: str | None = None
        if lookup is not None:
            video_id = lookup(collection_id) or None
        if len(self._cover_first) > 512:
            self._cover_first.clear()
        self._cover_first[collection_id] = (now + COVER_CACHE_SECONDS, video_id)
        return video_id

    def _should_rewrite(self, request: Request, upstream: httpx.Response, token_id: str) -> bool:
        """只改写 JSON 控制面响应；视频流永远走流式透传。"""
        return (
            request.method.upper() == "GET"
            and token_id != ""
            and upstream.status_code == 200
            and is_rewritable_path(request.url.path)
            and "json" in upstream.headers.get("content-type", "").lower()
        )

    async def _rewritten(self, upstream: httpx.Response, token_id: str) -> Response:
        """读完整 JSON 后按本地进度重写；体积只涉及控制面，不碰媒体流。"""
        raw = await upstream.aread()
        await upstream.aclose()
        headers = {
            key: value
            for key, value in upstream.headers.items()
            if key.lower() not in RESPONSE_DROP and key.lower() not in {"content-length", "content-encoding"}
        }
        try:
            payload = json.loads(raw)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return Response(content=raw, status_code=upstream.status_code, headers=headers)
        can_clear = bool(self._writers) and bool(self._option("native_enabled", True))
        rewritten = rewrite_payload(
            payload,
            lambda item_id: self._local_progress(token_id, item_id),
            grace=self._option("sync_grace_seconds", 15.0),
            on_clear=lambda item_id: self._clear_local(token_id, item_id),
            on_override=lambda item_id, upstream_position: self._record_override(
                token_id, item_id, upstream_position
            ),
            cover_tag=COLLECTION_COVER_TAG if self._option("collection_cover", True) else None,
            can_clear=can_clear,
        )
        runtimes = collect_runtimes(rewritten)
        if runtimes:
            self._store.save_runtimes(runtimes)
            logger.debug("缓存时长 %s", {key: round(value / 1e7, 1) for key, value in runtimes.items()})
        data = json.dumps(rewritten, ensure_ascii=False).encode("utf-8")
        headers["content-type"] = "application/json; charset=utf-8"
        return Response(content=data, status_code=upstream.status_code, headers=headers)

    def _clear_local(self, token_id: str, item_id: str) -> None:
        record = self._store.get(token_id, item_id)
        if record is None:
            return
        self._store.delete(token_id, item_id)
        self._store.add_event("cleared", item_id, None, "极影视记录已清空，本地同步删除")
        self._override_seen.pop((token_id, item_id), None)
        logger.info("本地记录随极影视一起清空 item=%s (was %s)", item_id, record.position_ticks)

    def _record_override(self, token_id: str, item_id: str, upstream_position: Any) -> None:
        """只在“极影视的进度变了”时记一次事件，避免每次读条目都刷屏。"""
        key = (token_id, item_id)
        if key in self._override_seen and self._override_seen[key] == upstream_position:
            return
        if len(self._override_seen) > 1024:
            self._override_seen.clear()
        self._override_seen[key] = upstream_position
        record = self._store.get(token_id, item_id)
        local_position = record.position_ticks if record else 0
        detail = f"极影视进度（{upstream_position or 0} ticks）覆盖本地（{local_position} ticks）"
        self._store.add_event("override", item_id, None, detail)
        logger.info("极影视进度覆盖本地 item=%s upstream=%s local=%s", item_id, upstream_position, local_position)

    def _local_progress(self, token_id: str, item_id: str) -> LocalProgress | None:
        record = self._store.get(token_id, item_id)
        if record is None:
            return None
        logger.debug("本地进度命中 item=%s ticks=%s updated_at=%s", item_id, record.position_ticks, record.updated_at)
        return LocalProgress(
            position_ticks=record.position_ticks,
            updated_at=record.updated_at,
            played=record.played,
            native_ok=record.native_ok,
        )

    def _record(self, event: ProgressEvent, token_id: str, user_id: str | None) -> None:
        """落库 + 留一条脱敏日志；没有 token 时不落库，避免多用户串号。"""
        self.stats["progress"] += 1
        self.stats["last_progress_at"] = time.time()
        if token_id:
            self._store.record(event, token_id, user_id)
        logger.info(
            "progress 上报 %s %s item=%s ticks=%s has_position_ticks=%s format=%s session=%s user=%s body=%s",
            event.method,
            event.path,
            event.item_id,
            event.position_ticks,
            event.has_position_ticks,
            event.body_format,
            event.play_session_id,
            user_id,
            event.body_summary,
        )

    def _track_session(self, event: ProgressEvent, user_id: str | None) -> None:
        if not event.item_id:
            return
        if event.path.rstrip("/").lower().endswith("/stopped"):
            self._sessions.pop(event.item_id, None)
            return
        now = time.time()
        if len(self._sessions) > 256:
            self._sessions = {
                key: value for key, value in self._sessions.items() if now - value["updated_at"] < 180
            }
        self._sessions[event.item_id] = {
            "position_ticks": event.position_ticks or 0,
            "user_id": user_id,
            "updated_at": now,
        }

    def _maybe_write_back(
        self, event: ProgressEvent, token_id: str, user_id: str | None, token: str | None
    ) -> None:
        if not token or not user_id or not event.item_id or event.position_ticks is None:
            return
        if not token_id:
            return
        runtime = self._store.get_runtime(event.item_id)
        if runtime is None or runtime <= 0:
            return
        if event.position_ticks / runtime < self._option("played_threshold", 0.9):
            return
        now = time.monotonic()
        if now < self._played_retry_at.get(event.item_id, 0.0):
            return
        if not self._store.claim_played(token_id, event.item_id):
            return
        self.stats["played"] += 1
        writer = self._writer_for(user_id)
        if writer is not None and self._option("native_enabled", True):
            mark_task = asyncio.create_task(
                self._mark_native_played(token_id, event.item_id, writer)
            )
            self._tasks.add(mark_task)
            mark_task.add_done_callback(self._tasks.discard)
        task = asyncio.create_task(self._post_played(token_id, user_id, event.item_id, token))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _sync_native(self, event: ProgressEvent, token_id: str, user_id: str | None) -> None:
        """把位置写进极影视自己的库：节流写，Stopped 必写。"""
        writer = self._writer_for(user_id)
        if writer is None or not event.item_id or event.position_ticks is None:
            return
        if not self._option("native_enabled", True):
            return
        stopped = event.path.rstrip("/").lower().endswith("/stopped")
        # 与本地库一致：立刻退出报 0 不能覆盖已有进度
        if stopped and event.position_ticks == 0:
            logger.debug("Stopped 报 0，保留已有进度 item=%s", event.item_id)
            return
        # 已看（或正在回写已看）的条目不再写进度，否则会把已删的 playlist 行插回来
        if token_id:
            record = self._store.get(token_id, event.item_id)
            if record is not None and record.played:
                logger.debug("条目已看，跳过进度写入 item=%s", event.item_id)
                return
        seconds = event.position_ticks // 10_000_000
        now = time.monotonic()
        if not stopped and now - self._last_native.get(event.item_id, 0.0) < self._option(
            "native_min_interval", 10.0
        ):
            return
        if len(self._last_native) > 1024:
            self._last_native = {
                key: value for key, value in self._last_native.items() if now - value < 60.0
            }
        self._last_native[event.item_id] = now
        task = asyncio.create_task(self._write_native(event, seconds, writer, token_id))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _write_native(self, event: ProgressEvent, seconds: int, writer: Any, token_id: str) -> None:
        item_id = event.item_id or ""
        async with self._item_lock(item_id):
            # 排到锁时可能已被标记已看（同一 item 的写入串行化后才判断）
            if token_id:
                record = self._store.get(token_id, item_id)
                if record is None or record.played:
                    logger.debug("条目已看或本地记录已删除，跳过迟到的进度写入 item=%s", item_id)
                    return
            await self._write_native_impl(event, seconds, writer, token_id)

    async def _write_native_impl(self, event: ProgressEvent, seconds: int, writer: Any, token_id: str) -> None:
        item_id = event.item_id or ""
        try:
            item = await asyncio.to_thread(writer.resolve, item_id)
        except Exception as exc:  # 原生库不可用等
            self.stats["native_failed"] += 1
            self._store.mark_native(token_id, item_id, False)
            logger.warning("原生进度解析失败 item=%s: %s: %s", item_id, type(exc).__name__, str(exc)[:200])
            self._alert(
                f"native-fail:{item_id}",
                f"极影视进度桥：原生库读取失败\nitem={item_id}\n{type(exc).__name__}: {str(exc)[:200]}",
            )
            return
        if item is None:
            self._store.mark_native(token_id, item_id, False)
            logger.warning("原生进度未写 item=%s reason=unresolved_id", item_id)
            return
        prefs = self._option("sync_stream_prefs", True)
        audio_index = event.audio_index if prefs else None
        subtitle_index = event.subtitle_index if prefs else None
        try:
            result = await asyncio.to_thread(
                writer.write_position,
                item,
                seconds,
                audio_index=audio_index,
                subtitle_index=subtitle_index,
            )
        except Exception as exc:  # 原生写入失败不能影响播放
            self.stats["native_failed"] += 1
            self._store.mark_native(token_id, item_id, False)
            logger.warning(
                "原生进度写入失败 collection=%s: %s: %s", item.collection_id, type(exc).__name__, str(exc)[:200]
            )
            self._alert(
                f"native-fail:{item.collection_id}",
                f"极影视进度桥：原生进度写入失败\ncollection={item.collection_id}\n{type(exc).__name__}: {str(exc)[:200]}",
            )
            return
        if result.changed:
            self.stats["native_written"] += 1
            self.stats["last_native_at"] = time.time()
            self._store.mark_native(token_id, item_id, True)
            logger.info(
                "原生进度已写 collection=%s video=%s pos=%ss", item.collection_id, item.video_id or "-", seconds
            )
        else:
            self._store.mark_native(token_id, item_id, False)
            logger.debug("原生进度未写 collection=%s reason=%s", item.collection_id, result.reason)

    async def _mark_native_played(self, token_id: str, item_id: str, writer: Any) -> None:
        async with self._item_lock(item_id):
            await self._mark_native_played_impl(token_id, item_id, writer)

    def _release_played(self, token_id: str, item_id: str) -> None:
        """已看回写失败：释放本地 played，让后续上报在冷却后重试。"""
        if token_id:
            self._store.set_played(token_id, item_id, False)
        self._played_retry_at[item_id] = time.monotonic() + PLAYED_RETRY_COOLDOWN
        if len(self._played_retry_at) > 512:
            cutoff = time.monotonic()
            self._played_retry_at = {key: stamp for key, stamp in self._played_retry_at.items() if stamp > cutoff}

    async def _mark_native_played_impl(self, token_id: str, item_id: str, writer: Any) -> None:
        for attempt in range(len(PLAYED_RETRY_DELAYS) + 1):
            try:
                item = await asyncio.to_thread(writer.resolve, item_id)
                if item is None:
                    logger.warning("原生已看未写 item=%s reason=unresolved_id", item_id)
                    self._release_played(token_id, item_id)
                    return
                result = await asyncio.to_thread(writer.mark_played, item)
            except Exception as exc:
                self.stats["native_failed"] += 1
                logger.warning("原生已看写入失败 collection=%s: %s", item_id, type(exc).__name__)
                if attempt < len(PLAYED_RETRY_DELAYS):
                    await asyncio.sleep(PLAYED_RETRY_DELAYS[attempt])
                    continue
                self._release_played(token_id, item_id)
                self._alert(
                    f"native-played:{item_id}",
                    f"极影视进度桥：已看写入失败\nitem={item_id}\n{type(exc).__name__}: {str(exc)[:200]}",
                )
                return
            if result.changed:
                logger.info("原生已看已写 collection=%s video=%s", item.collection_id, item.video_id or "-")
            else:
                logger.warning("原生已看未写 collection=%s reason=%s", item.collection_id, result.reason)
                self._release_played(token_id, item_id)
            return

    async def _post_played(self, token_id: str, user_id: str, item_id: str, token: str) -> None:
        """后台回写“已看”：写完必须回读确认，200 不等于生效（极影视实测）。"""
        headers = {"X-Emby-Token": token}
        candidates = (
            f"/emby/Users/{user_id}/PlayedItems/{item_id}",
            f"/Users/{user_id}/PlayedItems/{item_id}",
        )
        transient_error = False
        for attempt in range(2):
            transient_error = False
            for path in candidates:
                try:
                    response = await self._client.post(path, headers=headers, timeout=5.0)
                except httpx.HTTPError as exc:
                    transient_error = True
                    logger.warning("已看回写请求失败 %s: %s", path, type(exc).__name__)
                    continue
                confirmed = await self._upstream_played(user_id, item_id, headers)
                logger.info("已看回写 %s -> %s，上游确认=%s", path, response.status_code, confirmed)
                if confirmed:
                    return
            if attempt == 0 and transient_error:
                await asyncio.sleep(2)
                continue
            break
        self.stats["played_failed"] += 1
        logger.warning("已看回写未生效 item=%s：上游状态没有变化", item_id)
        # 没有原生写入通道时，上游回写是唯一通道：释放 played 让后续上报重试；
        # 原生写入成功时不释放，避免把原生库里的已看状态又改回观看中。
        if self._writer_for(user_id) is None or not self._option("native_enabled", True):
            self._release_played(token_id, item_id)
        self._alert(
            f"played-fail:{item_id}",
            f"极影视进度桥：已看回写未生效\nitem={item_id}\n上游 PlayedItems 两种写法都没改变状态",
        )

    async def _upstream_played(self, user_id: str, item_id: str, headers: dict[str, str]) -> bool | None:
        """回读上游条目的 UserData：确认真写了进去，而不是只看 200。"""
        try:
            response = await self._client.get(f"/emby/Users/{user_id}/Items/{item_id}", headers=headers, timeout=5.0)
            payload = response.json()
        except (httpx.HTTPError, ValueError):
            return None
        if not isinstance(payload, dict) or not isinstance(payload.get("UserData"), dict):
            return None
        user_data = payload["UserData"]
        logger.debug(
            "上游状态 item=%s played=%s pos=%s last=%s",
            item_id,
            user_data.get("Played"),
            user_data.get("PlaybackPositionTicks"),
            user_data.get("LastPlayedDate"),
        )
        return bool(user_data.get("Played"))
