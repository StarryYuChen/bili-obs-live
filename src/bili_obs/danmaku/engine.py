from __future__ import annotations

import asyncio
import json
import logging
import random
import ssl
import threading
import time
from contextlib import suppress
from typing import Any

import certifi
from PySide6.QtCore import QObject, Signal
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from ..bilibili.client import BiliClient
from .api import fetch_danmu_info
from .errors import DanmakuAuthError, DanmakuError, DanmakuPacketError
from .models import DanmakuConfig, DanmakuMessage
from .packet import BiliPacket, decode_packets, encode_packet
from .parser import parse_message, parse_online_rank_count, parse_online_rank_v2

logger = logging.getLogger(__name__)

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


class DanmakuEngine(QObject):
    """Owns one background asyncio loop and one websocket connection."""

    message_received = Signal(object)
    status_changed = Signal(str)
    connected_changed = Signal(bool)
    error_occurred = Signal(str)
    online_count_changed = Signal(int)
    online_rank_changed = Signal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._task: asyncio.Task[None] | None = None
        self._running = False
        self._config: DanmakuConfig | None = None

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self, config: DanmakuConfig) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._config = config
        self._running = True
        self._thread = threading.Thread(
            target=self._thread_main,
            args=(config,),
            name="bili-danmaku",
            daemon=True,
        )
        self._thread.start()

    def stop(self, wait: bool = True) -> None:
        self._running = False
        loop = self._loop
        if loop is not None:
            with suppress(RuntimeError):
                loop.call_soon_threadsafe(self._cancel_current)
        if wait and self._thread is not None:
            self._thread.join(timeout=5)
            if not self._thread.is_alive():
                self._thread = None

    def _cancel_current(self) -> None:
        task = self._task
        if task is not None and not task.done():
            task.cancel()

    def _thread_main(self, config: DanmakuConfig) -> None:
        loop = asyncio.new_event_loop()
        self._loop = loop
        asyncio.set_event_loop(loop)
        try:
            self._task = loop.create_task(self._main(config))
            loop.run_until_complete(self._task)
        except asyncio.CancelledError:
            pass
        except Exception:
            logger.exception("弹幕线程异常退出")
        finally:
            self._running = False
            self._task = None
            with suppress(Exception):
                loop.run_until_complete(loop.shutdown_asyncgens())
            loop.close()
            self._loop = None
            self.connected_changed.emit(False)
            self.status_changed.emit("弹幕已断开")

    async def _main(self, config: DanmakuConfig) -> None:
        attempt = 0
        while self._running:
            started = time.monotonic()
            try:
                self.status_changed.emit("正在连接弹幕服务器…")
                await self._connect_once(config)
                if not self._running:
                    break
                if time.monotonic() - started > 60:
                    attempt = 0
                self.status_changed.emit("弹幕连接已断开")
            except asyncio.CancelledError:
                break
            except DanmakuAuthError as exc:
                logger.warning("弹幕鉴权失败")
                self.error_occurred.emit(str(exc))
                self.status_changed.emit("弹幕鉴权失败，请重新登录")
                break
            except DanmakuError as exc:
                logger.warning("弹幕连接失败：%s", exc)
                self.status_changed.emit(f"弹幕连接失败：{exc}")
            except Exception as exc:
                logger.warning("弹幕连接异常：%s", type(exc).__name__)
                self.status_changed.emit("弹幕连接异常，准备重连…")

            if not self._running:
                break
            attempt += 1
            delay = min(5 * (2 ** (attempt - 1)), 60) + random.uniform(0, 1.5)
            self.status_changed.emit(f"弹幕连接断开，{int(delay)} 秒后尝试重连…")
            try:
                await asyncio.sleep(delay)
            except asyncio.CancelledError:
                break

    async def _connect_once(self, config: DanmakuConfig) -> None:
        info = await asyncio.to_thread(self._fetch_info, config)
        if not self._running:
            return
        host = info.hosts[0]
        uri = f"wss://{host.host}:{host.wss_port}/sub"
        ssl_context = ssl.create_default_context(cafile=certifi.where())
        logger.info("正在连接弹幕节点 %s:%s", host.host, host.wss_port)

        try:
            async with connect(
                uri,
                origin="https://live.bilibili.com",
                additional_headers={
                    "User-Agent": DEFAULT_UA,
                    "Referer": "https://live.bilibili.com/",
                },
                ssl=ssl_context,
                compression=None,
                ping_interval=None,
                close_timeout=5,
                max_size=None,
            ) as ws:
                auth = {
                    "uid": int(config.uid),
                    "roomid": int(config.room_id),
                    "protover": 3,
                    "platform": "web",
                    "type": 2,
                    "key": info.token,
                }
                await ws.send(
                    encode_packet(7, json.dumps(auth, ensure_ascii=False, separators=(",", ":")))
                )
                self.status_changed.emit("正在认证弹幕连接…")
                heartbeat = asyncio.create_task(self._heartbeat(ws))
                authenticated = False
                try:
                    async for raw in ws:
                        if not self._running:
                            break
                        if isinstance(raw, str):
                            continue
                        try:
                            packets = decode_packets(raw)
                            for packet in packets:
                                if self._handle_packet(packet):
                                    authenticated = True
                        except DanmakuPacketError as exc:
                            logger.warning("弹幕数据包解析失败：%s", exc)
                except ConnectionClosed:
                    if self._running:
                        logger.info("弹幕 WebSocket 连接关闭")
                finally:
                    heartbeat.cancel()
                    with suppress(asyncio.CancelledError):
                        await heartbeat
                    if authenticated:
                        self.connected_changed.emit(False)
        except asyncio.CancelledError:
            raise
        except Exception:
            if self._running:
                raise

    @staticmethod
    def _fetch_info(config: DanmakuConfig):
        client = BiliClient()
        try:
            client.set_cookies(config.cookies)
            return fetch_danmu_info(client, config.room_id)
        finally:
            client.close()

    def _handle_packet(self, packet: BiliPacket) -> bool:
        if packet.operation == 8:
            try:
                payload = json.loads(packet.body.decode("utf-8"))
            except (ValueError, UnicodeDecodeError) as exc:
                raise DanmakuError("弹幕认证响应格式错误。") from exc
            code = int(payload.get("code", -1)) if isinstance(payload, dict) else -1
            if code != 0:
                raise DanmakuAuthError("弹幕认证失败，登录状态可能已过期，请重新登录后再试。")
            self.connected_changed.emit(True)
            self.status_changed.emit("弹幕已连接")
            logger.info("弹幕认证成功")
            return True

        if packet.operation == 5:
            try:
                command = json.loads(packet.body.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                logger.warning("弹幕业务数据不是有效 JSON")
                return False
            cmd = str(command.get("cmd") or "") if isinstance(command, dict) else ""
            if cmd == "ONLINE_RANK_COUNT":
                count = parse_online_rank_count(command)
                if count is not None:
                    self.online_count_changed.emit(count)
                return False
            if cmd == "ONLINE_RANK_V2":
                entries = parse_online_rank_v2(command)
                if entries is not None:
                    self.online_rank_changed.emit(entries)
                return False
            message: DanmakuMessage | None = parse_message(command)
            if message is not None:
                self.message_received.emit(message)
        return False

    async def _heartbeat(self, ws: Any) -> None:
        sequence = 2
        try:
            while self._running:
                await asyncio.sleep(30)
                if not self._running:
                    return
                await ws.send(encode_packet(2, b"", sequence=sequence))
                sequence = (sequence + 1) & 0xFFFFFFFF
        except asyncio.CancelledError:
            return
        except Exception as exc:
            logger.warning("弹幕心跳发送失败：%s", type(exc).__name__)
