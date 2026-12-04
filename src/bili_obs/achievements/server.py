from __future__ import annotations

import json
import queue
import threading
from contextlib import suppress
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .definitions import TIER_COLOR, TIER_LABEL, AchievementDef

OVERLAY_HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>BiliOBSLive Achievement</title>
<style>
html,body{margin:0;width:100%;height:100%;overflow:hidden;background:transparent}
#stage{position:fixed;right:24px;bottom:24px;display:flex;justify-content:flex-end;pointer-events:none}
.card{min-width:300px;max-width:440px;background:rgba(15,23,42,.9);border:2px solid var(--tier);
border-radius:14px;padding:14px 18px;color:#f8fafc;font-family:"Microsoft YaHei",Segoe UI,sans-serif;
box-shadow:0 12px 40px rgba(0,0,0,.45);transform:translateX(120%);opacity:0;transition:.35s ease}
.card.show{transform:translateX(0);opacity:1}
.tier{font-size:12px;color:var(--tier);letter-spacing:1px;text-transform:uppercase}
.name{font-size:20px;font-weight:700;margin:4px 0}.desc{font-size:13px;color:#cbd5e1}
.badge{font-size:28px;margin-right:10px;vertical-align:middle}.count{font-size:12px;color:#94a3b8;margin-left:6px}
</style></head><body><div id="stage"><div class="card" id="card">
<div class="tier" id="tier"></div>
<div><span class="badge">🏆</span><span class="name" id="name"></span><span class="count" id="count"></span></div>
<div class="desc" id="desc"></div></div></div>
<script>
const card=document.getElementById('card');let hideTimer=null;
function show(data){document.documentElement.style.setProperty('--tier',data.color||'#fbbf24');
 document.getElementById('tier').textContent=data.tier||'成就解锁';
 document.getElementById('name').textContent=data.name||'';document.getElementById('desc').textContent=data.description||'';
 document.getElementById('count').textContent=data.count>1?('× '+data.count):'';
 card.classList.add('show');clearTimeout(hideTimer);hideTimer=setTimeout(()=>card.classList.remove('show'),4000);}
const source=new EventSource('/events');
source.onmessage=(event)=>{try{show(JSON.parse(event.data))}catch(e){}};
</script></body></html>"""


class AchievementOverlayServer:
    def __init__(self, port: int = 8765) -> None:
        self.port = int(port)
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._clients: set[queue.Queue[dict[str, Any]]] = set()
        self._lock = threading.Lock()
        self.last_error = ""

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/overlay/achievement"

    @property
    def running(self) -> bool:
        return self._server is not None

    def start(self) -> bool:
        if self._server is not None:
            return True
        try:
            server = ThreadingHTTPServer(("127.0.0.1", self.port), self._handler())
            server.daemon_threads = True
            self._server = server
            self._thread = threading.Thread(
                target=server.serve_forever, name="achievement-overlay", daemon=True
            )
            self._thread.start()
            self.last_error = ""
            return True
        except OSError as exc:
            self.last_error = str(exc)
            self._server = None
            return False

    def stop(self) -> None:
        server = self._server
        self._server = None
        if server is not None:
            server.shutdown()
            server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None
        with self._lock:
            self._clients.clear()

    def publish(self, definition: AchievementDef, count: int) -> None:
        payload = {
            "key": definition.key,
            "name": definition.name,
            "description": definition.description,
            "tier": TIER_LABEL.get(definition.tier, definition.tier),
            "color": TIER_COLOR.get(definition.tier, "#fbbf24"),
            "count": count,
        }
        with self._lock:
            clients = list(self._clients)
        for client in clients:
            with suppress(queue.Full):
                client.put_nowait(payload)

    def _handler(self):  # noqa: ANN202
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, _format: str, *_args: object) -> None:
                return

            def do_GET(self) -> None:  # noqa: N802
                path = self.path.split("?", 1)[0]
                if path == "/overlay/achievement":
                    body = OVERLAY_HTML.encode("utf-8")
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if path == "/events":
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Cache-Control", "no-cache")
                    self.send_header("Connection", "keep-alive")
                    self.end_headers()
                    client: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=20)
                    with owner._lock:
                        owner._clients.add(client)
                    try:
                        self.wfile.write(b": connected\n\n")
                        self.wfile.flush()
                        while owner._server is not None:
                            try:
                                payload = client.get(timeout=15)
                                data = json.dumps(payload, ensure_ascii=False)
                                self.wfile.write(f"data: {data}\n\n".encode())
                            except queue.Empty:
                                self.wfile.write(b": ping\n\n")
                            self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError, OSError):
                        pass
                    finally:
                        with owner._lock:
                            owner._clients.discard(client)
                    return
                if path == "/health":
                    body = b"ok"
                    self.send_response(HTTPStatus.OK)
                    self.send_header("Content-Type", "text/plain")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_error(HTTPStatus.NOT_FOUND)

        return Handler
