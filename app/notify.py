"""可选 Webhook 告警：原生写入/已看回写失败时推送，按 key 冷却避免刷屏。"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx

logger = logging.getLogger("bridge.notify")

COOLDOWN_SECONDS = 300.0


class Notifier:
    """从运行时配置读 WEBHOOK_URL；未配置时什么都不做。"""

    def __init__(self, runtime: Any = None, *, cooldown: float = COOLDOWN_SECONDS) -> None:
        self._runtime = runtime
        self._cooldown = cooldown
        self._last: dict[str, float] = {}
        self._tasks: set[asyncio.Task] = set()

    @property
    def configured(self) -> bool:
        url = getattr(getattr(self._runtime, "options", None), "webhook_url", "") or ""
        return bool(url.strip())

    def alert(self, key: str, text: str) -> None:
        url = (getattr(getattr(self._runtime, "options", None), "webhook_url", "") or "").strip()
        if not url:
            return
        now = time.monotonic()
        if now - self._last.get(key, 0.0) < self._cooldown:
            return
        try:
            task = asyncio.create_task(self._send(url, text))
        except RuntimeError:
            return
        self._last[key] = now
        if len(self._last) > 512:
            cutoff = now - self._cooldown
            self._last = {item: stamp for item, stamp in self._last.items() if stamp >= cutoff}
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    @staticmethod
    def _payload(url: str, text: str) -> dict:
        host = url.lower()
        if "open.feishu.cn" in host or "larksuite.com" in host:
            return {"msg_type": "text", "content": {"text": text}}
        # 钉钉 / 企业微信机器人都认 msgtype=text
        return {"msgtype": "text", "text": {"content": text}}

    async def _send(self, url: str, text: str) -> None:
        try:
            async with httpx.AsyncClient(timeout=5.0, trust_env=False) as client:
                response = await client.post(url, json=self._payload(url, text))
            if response.status_code >= 400:
                logger.warning("Webhook 返回 %s", response.status_code)
        except Exception as exc:  # noqa: BLE001 - 告警失败不影响主流程
            logger.warning("Webhook 发送失败: %s", type(exc).__name__)

    async def aclose(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        self._tasks.clear()
