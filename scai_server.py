"""Local HTTP + SSE Sync Server with LAN Security Gate & Mobile PWA Support.

- Binds strictly to `127.0.0.1` by default (localhost-only).
- When LAN Mobile Sync is enabled (`--lan` or toggled live in UI/Tray), rebinds
  cleanly to `0.0.0.0` and protects every non-localhost API/SSE request behind a
  cryptographic session token + 6-digit PIN + scannable QR pairing code.
"""

from __future__ import annotations

import io
import json
import mimetypes
import queue
import socket
import sys
import threading
import webbrowser
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from scai_runtime import SCAIRuntime

UI_DIR = Path(__file__).resolve().parent / "ui"

FAVICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <defs>
    <radialGradient id="core" cx="42%" cy="38%" r="58%">
      <stop offset="0%" stop-color="#f8fafc"/>
      <stop offset="45%" stop-color="#38bdf8"/>
      <stop offset="100%" stop-color="#1d4ed8"/>
    </radialGradient>
  </defs>
  <rect width="64" height="64" rx="16" fill="#050608"/>
  <polygon points="32,7 53,19.5 53,44.5 32,57 11,44.5 11,19.5" fill="none" stroke="#93c5fd" stroke-width="2" stroke-opacity="0.75"/>
  <circle cx="32" cy="32" r="14" fill="url(#core)"/>
</svg>"""

MANIFEST_JSON = json.dumps(
    {
        "name": "SCAI — Spatial Desktop Assistant",
        "short_name": "SCAI",
        "description": "Real-time interlinked mobile remote & voice companion for SCAI",
        "start_url": "/?surface=mobile",
        "display": "standalone",
        "background_color": "#040507",
        "theme_color": "#040507",
        "icons": [
            {
                "src": "/favicon.svg",
                "sizes": "any",
                "type": "image/svg+xml",
                "purpose": "any maskable",
            }
        ],
    }
)


def find_available_port(preferred: int = 8765) -> int:
    """Return preferred port if free, else pick a nearby open port."""
    for port in [preferred, *range(preferred + 1, preferred + 30)]:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("0.0.0.0", port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _render_qr_svg(data: str) -> bytes:
    """Generate a high-contrast SVG QR code for phone camera pairing."""
    try:
        import segno

        qr = segno.make(data, error="m")
        buf = io.BytesIO()
        qr.save(buf, kind="svg", scale=6, border=2, dark="#f8fafc", light="#0a0d14")
        return buf.getvalue()
    except Exception:
        fallback = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">'
            '<rect width="200" height="200" fill="#0a0d14"/>'
            '<text x="100" y="105" text-anchor="middle" fill="#94a3b8" font-size="13">'
            "Use PIN + URL"
            "</text></svg>"
        )
        return fallback.encode("utf-8")


class _SCAIHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], runtime: SCAIRuntime) -> None:
        self.runtime = runtime
        super().__init__(server_address, _SCAIRequestHandler)

    def handle_error(self, request: Any, client_address: Any) -> None:
        exc_type = sys.exc_info()[0]
        if exc_type in (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            return
        super().handle_error(request, client_address)


class _SCAIRequestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    @property
    def runtime(self) -> SCAIRuntime:
        return self.server.runtime  # type: ignore[attr-defined]

    def _is_localhost(self) -> bool:
        ip = self.client_address[0] if self.client_address else ""
        return ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1")

    def _extract_token(self, query_params: dict[str, list[str]] | None = None) -> str:
        auth = self.headers.get("Authorization", "")
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        cookie_hdr = self.headers.get("Cookie", "")
        if cookie_hdr:
            c = SimpleCookie()
            try:
                c.load(cookie_hdr)
                if "scai_auth" in c:
                    return c["scai_auth"].value
            except Exception:
                pass
        if query_params and "token" in query_params:
            return query_params["token"][0]
        return ""

    def _is_authorized(self, query_params: dict[str, list[str]] | None = None) -> bool:
        if self._is_localhost():
            return True
        if not self.runtime.lan_enabled:
            return False
        return self.runtime.verify_lan_token(self._extract_token(query_params))

    def _send_json(
        self,
        data: Any,
        status: int = HTTPStatus.OK,
        extra_headers: list[tuple[str, str]] | None = None,
    ) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in extra_headers or []:
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(
        self,
        body: bytes,
        content_type: str,
        status: int = HTTPStatus.OK,
        cache: str = "no-cache",
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(min(length, 1024 * 1024))
        try:
            parsed = json.loads(raw.decode("utf-8"))
            return parsed if isinstance(parsed, dict) else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return {}

    # ------------------------------------------------------------------
    # GET Routes
    # ------------------------------------------------------------------

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        # Reject remote clients outright if LAN sync is disabled
        if not self._is_localhost() and not self.runtime.lan_enabled:
            self._send_json({"ok": False, "error": "LAN access disabled"}, HTTPStatus.FORBIDDEN)
            return

        # QR Auto-Pairing Redirect: /?pair=<token>&surface=mobile
        if path in ("/", "") and "pair" in qs:
            pair_tok = qs["pair"][0]
            if self.runtime.verify_lan_token(pair_tok):
                surface = qs.get("surface", ["mobile"])[0]
                self.send_response(HTTPStatus.FOUND)
                self.send_header(
                    "Set-Cookie",
                    f"scai_auth={pair_tok}; Path=/; HttpOnly; SameSite=Lax; Max-Age=86400",
                )
                self.send_header("Location", f"/?surface={surface}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return

        if path == "/api/auth/status":
            self._send_json(
                {
                    "ok": True,
                    "localhost": self._is_localhost(),
                    "authorized": self._is_authorized(qs),
                    "lan_enabled": self.runtime.lan_enabled,
                }
            )
            return

        if path == "/api/ping":
            self._send_json(
                {
                    "ok": True,
                    "app": "SCAI",
                    "version": "2.1",
                    "state": self.runtime.state,
                    "url": self.runtime.url,
                }
            )
            return

        if path == "/favicon.svg" or path == "/favicon.ico":
            self._send_bytes(FAVICON_SVG.encode("utf-8"), "image/svg+xml; charset=utf-8")
            return

        if path == "/manifest.json":
            self._send_bytes(MANIFEST_JSON.encode("utf-8"), "application/manifest+json; charset=utf-8")
            return

        # QR SVG is localhost-only so unauthorized LAN scanners cannot scrape the token
        if path == "/api/lan/qr.svg":
            if not self._is_localhost():
                self._send_json({"ok": False, "error": "Localhost only"}, HTTPStatus.FORBIDDEN)
                return
            info = self.runtime.get_lan_info()
            svg = _render_qr_svg(info["pair_url"])
            self._send_bytes(svg, "image/svg+xml; charset=utf-8", cache="no-store")
            return

        # Protected API routes
        if path == "/api/state":
            if not self._is_authorized(qs):
                self._send_json(
                    {"ok": False, "auth_required": True, "error": "PIN authentication required"},
                    HTTPStatus.UNAUTHORIZED,
                )
                return
            snap = self.runtime.get_full_snapshot()
            # Never leak PIN/token details to non-localhost clients
            if not self._is_localhost():
                snap["lan"] = {
                    "enabled": self.runtime.lan_enabled,
                    "local_ip": snap["lan"]["local_ip"],
                    "port": self.runtime.port,
                    "lan_url": snap["lan"]["lan_url"],
                }
            self._send_json(snap)
            return

        if path == "/api/display/state":
            if not self._is_authorized(qs):
                self._send_json({"ok": False, "auth_required": True}, HTTPStatus.UNAUTHORIZED)
                return
            self._send_json({"ok": True, "payload": self.runtime.latest_display_payload})
            return

        if path == "/api/events":
            if not self._is_authorized(qs):
                self._send_json({"ok": False, "auth_required": True}, HTTPStatus.UNAUTHORIZED)
                return
            surface = qs.get("surface", ["mobile" if not self._is_localhost() else "browser"])[0]
            self._serve_sse(surface)
            return

        # Static UI assets
        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        target = (UI_DIR / rel).resolve()
        if not str(target).startswith(str(UI_DIR.resolve())) or not target.is_file():
            self._send_json({"ok": False, "error": "Not found"}, HTTPStatus.NOT_FOUND)
            return

        ctype, _ = mimetypes.guess_type(str(target))
        if target.suffix == ".js":
            ctype = "application/javascript; charset=utf-8"
        elif target.suffix == ".css":
            ctype = "text/css; charset=utf-8"
        elif target.suffix == ".html":
            ctype = "text/html; charset=utf-8"
        elif not ctype:
            ctype = "application/octet-stream"

        self._send_bytes(target.read_bytes(), ctype, cache="no-store")

    def _serve_sse(self, surface: str) -> None:
        client_id, q = self.runtime.subscribe(surface=surface)
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()

        try:
            hello = json.dumps({"client_id": client_id, "surface": surface})
            self.wfile.write(f"event: connected\ndata: {hello}\n\n".encode("utf-8"))
            self.wfile.flush()

            while not self.runtime._stop_event.is_set():
                try:
                    packet = q.get(timeout=15.0)
                    payload = json.dumps(packet["data"], ensure_ascii=False)
                    chunk = f"event: {packet['type']}\ndata: {payload}\n\n".encode("utf-8")
                    self.wfile.write(chunk)
                    self.wfile.flush()
                except queue.Empty:
                    self.wfile.write(b": heartbeat\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass
        finally:
            self.runtime.unsubscribe(client_id)

    # ------------------------------------------------------------------
    # POST Routes
    # ------------------------------------------------------------------

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        body = self._read_json()

        if not self._is_localhost() and not self.runtime.lan_enabled:
            self._send_json({"ok": False, "error": "LAN access disabled"}, HTTPStatus.FORBIDDEN)
            return

        # PIN Login Endpoint (accessible before auth)
        if path == "/api/auth/pin":
            pin = str(body.get("pin", "")).strip()
            token = self.runtime.verify_lan_pin(pin)
            if token:
                self._send_json(
                    {"ok": True, "authorized": True},
                    extra_headers=[
                        (
                            "Set-Cookie",
                            f"scai_auth={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=86400",
                        )
                    ],
                )
            else:
                self._send_json({"ok": False, "error": "Invalid 6-digit PIN"}, HTTPStatus.UNAUTHORIZED)
            return

        if not self._is_authorized():
            self._send_json({"ok": False, "auth_required": True}, HTTPStatus.UNAUTHORIZED)
            return

        if path == "/api/command":
            cmd = str(body.get("command", ""))
            source = str(body.get("source", "mobile" if not self._is_localhost() else "browser"))
            self._send_json(self.runtime.submit_command(cmd, source=source))
            return

        if path == "/api/voice/listen":
            source = str(body.get("source", "ui"))
            self._send_json(self.runtime.trigger_listen_once(source=source))
            return

        if path == "/api/voice/mode":
            self._send_json(self.runtime.set_voice_mode(str(body.get("mode", "manual"))))
            return

        if path == "/api/voice/guard":
            self._send_json(self.runtime.set_voice_guard(str(body.get("guard", "smart"))))
            return

        if path == "/api/voice/calibrate":
            self._send_json(self.runtime.request_noise_calibration())
            return

        if path == "/api/voice/test":
            phrase = str(
                body.get(
                    "text",
                    "Voice calibration check complete. SCAI systems are online.",
                )
            )
            self.runtime.tts.speak_async(phrase)
            self._send_json({"ok": True})
            return

        if path == "/api/lan/toggle":
            if not self._is_localhost():
                self._send_json({"ok": False, "error": "Localhost only"}, HTTPStatus.FORBIDDEN)
                return
            self._send_json(self.runtime.set_lan_enabled(bool(body.get("enabled", False))))
            return

        if path == "/api/lan/regenerate":
            if not self._is_localhost():
                self._send_json({"ok": False, "error": "Localhost only"}, HTTPStatus.FORBIDDEN)
                return
            self._send_json(self.runtime.regenerate_lan_credentials())
            return

        if path == "/api/confirm":
            ok = self.runtime.resolve_confirmation(
                str(body.get("id", "")),
                bool(body.get("accepted", False)),
                source=str(body.get("source", "ui")),
            )
            self._send_json({"ok": ok})
            return

        if path == "/api/followup":
            ok = self.runtime.resolve_followup(
                str(body.get("id", "")),
                str(body.get("text", "")),
                source=str(body.get("source", "ui")),
            )
            self._send_json({"ok": ok})
            return

        if path == "/api/timers":
            self._send_json(
                self.runtime.create_timer(
                    int(body.get("seconds", 60)),
                    label=str(body.get("label", "")),
                    kind=str(body.get("kind", "timer")),
                )
            )
            return

        if path == "/api/timers/cancel":
            if body.get("all"):
                self.runtime.core.cancel_all_timers()
                self._send_json({"ok": True, "timers": self.runtime.get_timers()})
            else:
                self._send_json(self.runtime.cancel_timer(str(body.get("id", ""))))
            return

        if path == "/api/stopwatch":
            self._send_json(
                {"ok": True, "stopwatch": self.runtime.control_stopwatch(str(body.get("action", "start")))}
            )
            return

        if path == "/api/tasks":
            action = str(body.get("action", "add"))
            if action == "add":
                self._send_json(self.runtime.add_task(str(body.get("text", ""))))
            elif action == "remove":
                self._send_json(self.runtime.remove_task(int(body.get("index", -1))))
            elif action == "clear":
                self._send_json(self.runtime.clear_tasks())
            else:
                self._send_json({"ok": False, "error": "Invalid task action"}, HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/notes":
            action = str(body.get("action", "add"))
            if action == "add":
                self._send_json(self.runtime.add_note(str(body.get("text", ""))))
            elif action == "delete":
                self._send_json(self.runtime.delete_note(int(body.get("index", -1))))
            elif action == "clear":
                self._send_json(self.runtime.clear_notes())
            else:
                self._send_json({"ok": False, "error": "Invalid note action"}, HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/tools/math":
            self._send_json(self.runtime.evaluate_math(str(body.get("expr", ""))))
            return

        if path == "/api/tools/convert":
            try:
                val = float(body.get("value", 0))
            except (TypeError, ValueError):
                self._send_json({"ok": False, "error": "Invalid numeric value"}, HTTPStatus.BAD_REQUEST)
                return
            self._send_json(
                self.runtime.convert_units(
                    val, str(body.get("from_unit", "")), str(body.get("to_unit", ""))
                )
            )
            return

        if path == "/api/tools/password":
            self._send_json(
                self.runtime.generate_password(
                    length=int(body.get("length", 20)),
                    copy_clipboard=bool(body.get("copy", True)),
                )
            )
            return

        if path == "/api/tools/clipboard":
            self._send_json(
                self.runtime.clipboard_action(
                    str(body.get("action", "read")),
                    str(body.get("text", "")),
                )
            )
            return

        if path == "/api/tools/network":
            self._send_json(self.runtime.network_diagnostics(str(body.get("host", ""))))
            return

        if path == "/api/settings":
            self._send_json(self.runtime.update_settings(body))
            return

        if path == "/api/messages/clear":
            self.runtime.messages.clear()
            self.runtime.broadcast("messages_cleared", {})
            self._send_json({"ok": True})
            return

        if path == "/api/display":
            action = str(body.get("action", ""))
            res = self.runtime.control_display_window(action, body)
            self._send_json(res)
            return

        if path == "/api/window":
            action = str(body.get("action", ""))
            if action == "open_browser":
                webbrowser.open(self.runtime.url)
                self._send_json({"ok": True, "url": self.runtime.url})
            elif action == "quit":
                if not self._is_localhost():
                    self._send_json({"ok": False, "error": "Localhost only"}, HTTPStatus.FORBIDDEN)
                    return
                self._send_json({"ok": True})
                threading.Thread(target=self.runtime.shutdown, daemon=True).start()
            else:
                res = self.runtime.invoke_window_action(action, body)
                self._send_json({"ok": True, "result": res})
            return

        self._send_json({"ok": False, "error": "Unknown endpoint"}, HTTPStatus.NOT_FOUND)


class SCAIServer:
    """Lifecycle wrapper supporting live localhost <-> LAN (`0.0.0.0`) rebinding."""

    def __init__(self, runtime: SCAIRuntime, port: int = 8765) -> None:
        self.runtime = runtime
        self.port = port
        self._lock = threading.Lock()
        self._httpd: _SCAIHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.runtime.register_lan_rebind_callback(self.rebind_for_lan)

    def _bind_and_serve(self, host: str) -> str:
        httpd = _SCAIHTTPServer((host, self.port), self.runtime)
        self.port = int(httpd.server_address[1])
        self.runtime.port = self.port
        self.runtime.url = f"http://127.0.0.1:{self.port}"
        thread = threading.Thread(
            target=httpd.serve_forever,
            kwargs={"poll_interval": 0.25},
            name="scai-http",
            daemon=True,
        )
        thread.start()
        self._httpd = httpd
        self._thread = thread
        return self.runtime.url

    def start(self) -> str:
        with self._lock:
            host = "0.0.0.0" if self.runtime.lan_enabled else "127.0.0.1"
            return self._bind_and_serve(host)

    def rebind_for_lan(self, lan_enabled: bool) -> None:
        """Hot-rebind the server socket between 127.0.0.1 and 0.0.0.0 cleanly."""
        with self._lock:
            old = self._httpd
            if old is not None:
                try:
                    old.shutdown()
                    old.server_close()
                except Exception:
                    pass
                self._httpd = None
            host = "0.0.0.0" if lan_enabled else "127.0.0.1"
            self._bind_and_serve(host)

    def stop(self) -> None:
        with self._lock:
            if self._httpd is not None:
                try:
                    self._httpd.shutdown()
                    self._httpd.server_close()
                except Exception:
                    pass
                self._httpd = None
