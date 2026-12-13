"""SCAI v2 Multi-Surface Desktop Shell.

Unifies all three interlinked local surfaces inside a single lightweight process:
1. Windows Taskbar / System Tray (`pystray` with live state-colored icon & menu)
2. Standalone Native Desktop Window (`pywebview` over built-in Edge WebView2)
3. Interlinked Browser Interface (`http://127.0.0.1:<port>`)

Running `python scai_app.py` or `python da-SCAI.py` launches the complete system.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import math
import tempfile
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from scai_runtime import SCAIRuntime
from scai_server import SCAIServer, find_available_port

# State -> RGB accent for dynamic Taskbar Tray icon
STATE_ACCENTS: dict[str, tuple[int, int, int]] = {
    "ready": (34, 211, 238),
    "listening": (16, 185, 129),
    "recognizing": (99, 102, 241),
    "processing": (99, 102, 241),
    "speaking": (245, 158, 11),
    "standby": (168, 85, 247),
    "awaiting_confirmation": (244, 63, 94),
    "awaiting_reply": (244, 63, 94),
}


def render_scai_icon(state: str = "ready", size: int = 64) -> Image.Image:
    """Programmatically draw a crisp anti-aliased SCAI hexagonal orb icon."""
    scale = 2
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    r, g, b = STATE_ACCENTS.get(state, STATE_ACCENTS["ready"])
    cx, cy = s / 2, s / 2

    # Rounded dark obsidian tile
    pad = int(s * 0.04)
    draw.rounded_rectangle(
        [pad, pad, s - pad, s - pad],
        radius=int(s * 0.24),
        fill=(7, 11, 18, 255),
        outline=(r, g, b, 150),
        width=max(2, int(s * 0.035)),
    )

    # Outer hexagon
    hex_r = s * 0.36
    hex_pts = [
        (
            cx + hex_r * math.cos(math.radians(60 * i - 90)),
            cy + hex_r * math.sin(math.radians(60 * i - 90)),
        )
        for i in range(6)
    ]
    draw.polygon(hex_pts, outline=(r, g, b, 240), width=max(2, int(s * 0.045)))

    # Soft inner glow & bright core
    glow_r = s * 0.22
    draw.ellipse(
        [cx - glow_r, cy - glow_r, cx + glow_r, cy + glow_r],
        fill=(r, g, b, 110),
    )
    core_r = s * 0.14
    draw.ellipse(
        [cx - core_r, cy - core_r, cx + core_r, cy + core_r],
        fill=(min(255, r + 70), min(255, g + 70), min(255, b + 70), 255),
    )
    dot_r = s * 0.055
    draw.ellipse(
        [cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r],
        fill=(7, 11, 18, 255),
    )

    return img.resize((size, size), Image.Resampling.LANCZOS)


def ensure_app_ico() -> Path:
    """Write a cached Windows `.ico` file for native Taskbar window branding."""
    ico_path = Path(tempfile.gettempdir()) / "scai_v2_icon.ico"
    try:
        base = render_scai_icon("ready", size=256)
        base.save(
            ico_path,
            format="ICO",
            sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )
    except Exception:
        pass
    return ico_path


def set_windows_app_id() -> None:
    """Register explicit Windows AppUserModelID so SCAI groups cleanly on the Taskbar."""
    if hasattr(ctypes, "windll"):
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "SCAI.DesktopAssistant.2"
            )
        except Exception:
            pass


def check_existing_instance(port: int, open_browser: bool = False) -> bool:
    """If SCAI is already running on `port`, summon its window instead of duplicating."""
    base = f"http://127.0.0.1:{port}"
    try:
        with urllib.request.urlopen(f"{base}/api/ping", timeout=0.6) as resp:
            info = json.loads(resp.read().decode("utf-8"))
            if info.get("app") == "SCAI":
                req = urllib.request.Request(
                    f"{base}/api/window",
                    data=json.dumps({"action": "show"}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                urllib.request.urlopen(req, timeout=1.0).close()
                if open_browser:
                    webbrowser.open(base)
                return True
    except (urllib.error.URLError, OSError, json.JSONDecodeError):
        return False
    return False


def get_windows_work_area() -> tuple[int, int, int, int]:
    """Return usable desktop work area (left, top, width, height) excluding taskbar."""
    if hasattr(ctypes, "windll"):
        try:
            class _RECT(ctypes.Structure):
                _fields_ = [
                    ("left", ctypes.c_long),
                    ("top", ctypes.c_long),
                    ("right", ctypes.c_long),
                    ("bottom", ctypes.c_long),
                ]

            rect = _RECT()
            SPI_GETWORKAREA = 0x0030
            if ctypes.windll.user32.SystemParametersInfoW(
                SPI_GETWORKAREA, 0, ctypes.byref(rect), 0
            ):
                return (
                    int(rect.left),
                    int(rect.top),
                    int(rect.right - rect.left),
                    int(rect.bottom - rect.top),
                )
        except Exception:
            pass
    return (0, 0, 1920, 1040)


class SCAIDesktopShell:
    """Coordinates Runtime Hub, HTTP/SSE Server, Taskbar Tray, Main Window & Autonomous Display Window."""

    FULL_SIZE = (1080, 720)
    COMPACT_SIZE = (420, 144)

    def __init__(
        self,
        port: int = 8765,
        open_browser: bool = False,
        tray_only: bool = False,
        lan_enabled: bool = False,
    ) -> None:
        self.preferred_port = port
        self.open_browser = open_browser
        self.tray_only = tray_only

        self.actual_port = find_available_port(port)
        self.runtime = SCAIRuntime(port=self.actual_port, lan_enabled=lan_enabled)
        self.server = SCAIServer(self.runtime, port=self.actual_port)

        self._window: Any = None
        self._display_window: Any = None
        self._display_lock = threading.RLock()
        self._display_url_current = ""
        self._display_layout = "snap_right"
        self._display_pinned = False
        self._tray: Any = None
        self._compact = False
        self._quitting = False
        self._icon_cache: dict[str, Image.Image] = {}
        self._ico_path = ensure_app_ico()

    def _get_tray_image(self, state: str) -> Image.Image:
        img = self._icon_cache.get(state)
        if img is None:
            img = render_scai_icon(state, size=64)
            self._icon_cache[state] = img
        return img

    # ------------------------------------------------------------------
    # Desktop Window Controls (invokable from Tray, Browser, or Window)
    # ------------------------------------------------------------------

    def show_window(self, *_args: Any) -> bool:
        if self._window is None:
            return False
        try:
            self._window.show()
            self._window.restore()
            return True
        except Exception:
            return False

    def hide_window(self, *_args: Any) -> bool:
        if self._window is None:
            return False
        try:
            self._window.hide()
            return True
        except Exception:
            return False

    def toggle_compact(self, payload: Any = None) -> bool:
        if isinstance(payload, dict) and "enabled" in payload:
            self._compact = bool(payload["enabled"])
        else:
            self._compact = not self._compact

        if self._window is not None:
            try:
                w, h = self.COMPACT_SIZE if self._compact else self.FULL_SIZE
                self._window.resize(w, h)
                self._window.on_top = self._compact
                self._window.evaluate_js(
                    f"window.__scaiSetCompact && window.__scaiSetCompact({str(self._compact).lower()});"
                )
            except Exception:
                pass
        return self._compact

    def toggle_top(self, payload: Any = None) -> bool:
        if self._window is None:
            return False
        try:
            if isinstance(payload, dict) and "enabled" in payload:
                self._window.on_top = bool(payload["enabled"])
            else:
                self._window.on_top = not bool(self._window.on_top)
            return bool(self._window.on_top)
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Autonomous Companion Display Window (Create / Snap / Manipulate / Destroy)
    # ------------------------------------------------------------------

    def _calc_display_rect(self, layout: str) -> tuple[int, int, int, int]:
        left, top, w, h = get_windows_work_area()
        if layout == "snap_left":
            return (left, top, w // 2, h)
        if layout == "snap_right":
            half = w // 2
            return (left + half, top, w - half, h)
        if layout == "maximize":
            return (left, top, w, h)
        # "center" / floating popup
        pw = min(980, int(w * 0.68))
        ph = min(700, int(h * 0.78))
        return (left + (w - pw) // 2, top + (h - ph) // 2, pw, ph)

    def _apply_display_geometry(self, layout: str) -> None:
        self._display_layout = layout
        win = self._display_window
        if win is None:
            return
        x, y, w, h = self._calc_display_rect(layout)
        try:
            win.restore()
            win.move(x, y)
            win.resize(w, h)
        except Exception:
            pass

    def _ensure_display_window(self, url: str, title: str = "SCAI Display", layout: str = "snap_right") -> bool:
        with self._display_lock:
            self._display_url_current = url
            self._display_layout = layout
            try:
                import webview
            except ImportError:
                webbrowser.open(url)
                return True

            if self._display_window is not None:
                try:
                    self._display_window.set_title(title)
                    self._display_window.load_url(url)
                    self._display_window.show()
                    self._apply_display_geometry(layout)
                    return True
                except Exception:
                    self._display_window = None

            x, y, w, h = self._calc_display_rect(layout)
            try:
                win = webview.create_window(
                    title,
                    url=url,
                    x=x,
                    y=y,
                    width=w,
                    height=h,
                    min_size=(420, 320),
                    background_color="#07080c",
                    text_select=True,
                    on_top=self._display_pinned,
                )

                def _on_closed() -> None:
                    with self._display_lock:
                        self._display_window = None

                win.events.closed += _on_closed
                self._display_window = win
                return True
            except Exception as exc:
                print(f"[SCAI Display] Window creation fallback ({exc})")
                webbrowser.open(url)
                return False

    def display_open_url(self, url: str, title: str = "", layout: str = "snap_right") -> bool:
        clean_title = f"SCAI — {title}" if title else "SCAI Display"
        return self._ensure_display_window(url, title=clean_title, layout=layout)

    def display_show_card(self, payload: dict[str, Any], layout: str = "snap_right") -> bool:
        title = f"SCAI — {payload.get('title', 'Display')}"
        card_url = f"{self.runtime.url}/display.html"
        with self._display_lock:
            already_card = (
                self._display_window is not None
                and self._display_url_current.startswith(card_url)
            )
        if already_card:
            try:
                self._display_window.set_title(title)
                self._display_window.show()
                self._apply_display_geometry(layout)
                return True
            except Exception:
                pass
        return self._ensure_display_window(card_url, title=title, layout=layout)

    def display_control(self, action: str, payload: Any = None) -> dict[str, Any]:
        with self._display_lock:
            if action in ("close", "destroy", "hide", "dismiss"):
                if self._display_window is not None:
                    try:
                        self._display_window.destroy()
                    except Exception:
                        pass
                    self._display_window = None
                return {"ok": True, "open": False}

            if self._display_window is None:
                if action in ("snap_left", "snap_right", "center", "maximize"):
                    # Re-open last display content if closed
                    if self._display_url_current:
                        self._ensure_display_window(self._display_url_current, layout=action)
                        return {"ok": True, "open": True, "layout": action}
                return {"ok": False, "open": False, "error": "No popup display window is currently open"}

            if action in ("snap_left", "snap_right", "center", "maximize"):
                self._apply_display_geometry(action)
                return {"ok": True, "open": True, "layout": action}

            if action == "pin":
                self._display_pinned = not self._display_pinned
                try:
                    self._display_window.on_top = self._display_pinned
                except Exception:
                    pass
                return {"ok": True, "pinned": self._display_pinned}

            if action == "external":
                if self._display_url_current:
                    webbrowser.open(self._display_url_current)
                return {"ok": True}

            return {"ok": False, "error": f"Unknown display action: {action}"}

    # ------------------------------------------------------------------
    # Windows Taskbar System Tray (`pystray`)
    # ------------------------------------------------------------------

    def _start_tray(self) -> None:
        try:
            import pystray
            from pystray import Menu, MenuItem
        except ImportError:
            print("[SCAI] pystray not installed — skipping system tray.")
            return

        def _status_text(_item: Any) -> str:
            return f"SCAI v2.0 • {self.runtime.state.replace('_', ' ').title()}"

        def _cmd(text: str) -> Any:
            return lambda _icon, _item: self.runtime.submit_command(text, source="tray")

        def _set_mode(mode: str) -> Any:
            return lambda _icon, _item: self.runtime.set_voice_mode(mode)

        def _set_guard(guard: str) -> Any:
            return lambda _icon, _item: self.runtime.set_voice_guard(guard)

        menu = Menu(
            MenuItem(_status_text, None, enabled=False),
            Menu.SEPARATOR,
            MenuItem("Open Desktop Window", lambda _i, _m: self.show_window(), default=True),
            MenuItem(
                "Compact Mini-HUD",
                lambda _i, _m: (self.show_window(), self.toggle_compact()),
                checked=lambda _m: self._compact,
            ),
            MenuItem(
                "Open in Browser",
                lambda _i, _m: webbrowser.open(self.runtime.url),
            ),
            MenuItem(
                "LAN Phone Sync (Wi-Fi)",
                lambda _i, _m: self.runtime.set_lan_enabled(not self.runtime.lan_enabled),
                checked=lambda _m: bool(self.runtime.lan_enabled),
            ),
            Menu.SEPARATOR,
            MenuItem(
                "Listen Now (Voice)",
                lambda _i, _m: self.runtime.trigger_listen_once(source="tray"),
            ),
            MenuItem(
                "Voice Mode",
                Menu(
                    MenuItem(
                        "Push-to-Talk",
                        _set_mode("manual"),
                        checked=lambda _m: self.runtime.voice_mode == "manual",
                        radio=True,
                    ),
                    MenuItem(
                        "Wake-Word Standby",
                        _set_mode("standby"),
                        checked=lambda _m: self.runtime.voice_mode == "standby",
                        radio=True,
                    ),
                    MenuItem(
                        "Continuous Hands-Free",
                        _set_mode("continuous"),
                        checked=lambda _m: self.runtime.voice_mode == "continuous",
                        radio=True,
                    ),
                ),
            ),
            MenuItem(
                "Chatter Filter Guard",
                Menu(
                    MenuItem(
                        "Smart Intent Filter",
                        _set_guard("smart"),
                        checked=lambda _m: self.runtime.voice_guard == "smart",
                        radio=True,
                    ),
                    MenuItem(
                        "Strict Wake-Word Only",
                        _set_guard("wake_only"),
                        checked=lambda _m: self.runtime.voice_guard == "wake_only",
                        radio=True,
                    ),
                    MenuItem(
                        "Open (Unfiltered)",
                        _set_guard("open"),
                        checked=lambda _m: self.runtime.voice_guard == "open",
                        radio=True,
                    ),
                ),
            ),
            MenuItem(
                "Recalibrate Room Noise",
                lambda _i, _m: self.runtime.request_noise_calibration(),
            ),
            MenuItem(
                "Mute Spoken Voice (TTS)",
                lambda _i, _m: self.runtime.update_settings(
                    {"tts_muted": not self.runtime.core.tts_muted}
                ),
                checked=lambda _m: bool(self.runtime.core.tts_muted),
            ),
            MenuItem(
                "Sound Effects (SFX)",
                lambda _i, _m: self.runtime.update_settings(
                    {"sfx_enabled": not self.runtime.core.sfx_enabled}
                ),
                checked=lambda _m: bool(self.runtime.core.sfx_enabled),
            ),
            Menu.SEPARATOR,
            MenuItem(
                "Quick Actions",
                Menu(
                    MenuItem("Daily Briefing", _cmd("daily briefing")),
                    MenuItem("Start Pomodoro (25m)", _cmd("start pomodoro")),
                    MenuItem("Take Screenshot", _cmd("take a screenshot")),
                    Menu.SEPARATOR,
                    MenuItem("Work Mode", _cmd("work mode")),
                    MenuItem("Study Mode", _cmd("study mode")),
                    MenuItem("Entertainment Mode", _cmd("entertainment mode")),
                    Menu.SEPARATOR,
                    MenuItem("Play / Pause Media", _cmd("play pause")),
                    MenuItem("Mute System Audio", _cmd("mute volume")),
                ),
            ),
            Menu.SEPARATOR,
            MenuItem("Quit SCAI", lambda _i, _m: self.quit_all()),
        )

        self._tray = pystray.Icon(
            "SCAI",
            self._get_tray_image(self.runtime.state),
            f"SCAI v2.0 — Ready ({self.runtime.url})",
            menu,
        )

        def _on_state_change(new_state: str) -> None:
            if self._tray is None:
                return
            try:
                self._tray.icon = self._get_tray_image(new_state)
                self._tray.title = f"SCAI v2.0 — {new_state.replace('_', ' ').title()} ({self.runtime.url})"
                self._tray.update_menu()
            except Exception:
                pass

        self.runtime.register_tray_callback(_on_state_change)
        threading.Thread(target=self._tray.run, name="scai-tray", daemon=True).start()

    def quit_all(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        self.runtime.shutdown()

    def _on_runtime_shutdown(self) -> None:
        self._quitting = True
        self.server.stop()
        if self._tray is not None:
            try:
                self._tray.stop()
            except Exception:
                pass
        if self._display_window is not None:
            try:
                self._display_window.destroy()
            except Exception:
                pass
            self._display_window = None
        if self._window is not None:
            try:
                self._window.destroy()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Launch Everything
    # ------------------------------------------------------------------

    def run(self) -> None:
        set_windows_app_id()

        url = self.server.start()
        self.runtime.register_shutdown_callback(self._on_runtime_shutdown)
        self.runtime.register_window_actions(
            {
                "show": self.show_window,
                "hide": self.hide_window,
                "toggle_compact": self.toggle_compact,
                "toggle_top": self.toggle_top,
                "display_url": self.display_open_url,
                "display_card": self.display_show_card,
                "display_control": self.display_control,
            }
        )
        self.runtime.start()
        self._start_tray()

        print(f"\n[SCAI v2.1] Running local hub at {url}")
        if self.runtime.lan_enabled:
            lan = self.runtime.get_lan_info()
            print(f"[SCAI v2.1] LAN Mobile Sync ENABLED at {lan['lan_url']} (PIN: {lan['pin']})")
        print("[SCAI v2.1] Surfaces: Taskbar Tray + Standalone Desktop Window + Browser + Phone\n")

        if self.open_browser:
            threading.Timer(0.6, lambda: webbrowser.open(url)).start()

        # Launch Native Standalone Desktop Window (Edge WebView2 via pywebview)
        try:
            import webview

            self._window = webview.create_window(
                "SCAI — Desktop Assistant",
                url=f"{url}/?surface=desktop",
                width=self.FULL_SIZE[0],
                height=self.FULL_SIZE[1],
                min_size=(380, 136),
                background_color="#050507",
                hidden=self.tray_only,
                text_select=True,
            )

            def _apply_native_win32_icon() -> None:
                if not hasattr(ctypes, "windll") or not self._ico_path.is_file():
                    return
                try:
                    user32 = ctypes.windll.user32
                    hwnd = user32.FindWindowW(None, "SCAI — Desktop Assistant")
                    if not hwnd:
                        return
                    IMAGE_ICON = 1
                    LR_LOADFROMFILE = 0x0010
                    WM_SETICON = 0x0080
                    h_big = user32.LoadImageW(0, str(self._ico_path), IMAGE_ICON, 48, 48, LR_LOADFROMFILE)
                    h_small = user32.LoadImageW(0, str(self._ico_path), IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
                    if h_big:
                        user32.SendMessageW(hwnd, WM_SETICON, 1, h_big)
                    if h_small:
                        user32.SendMessageW(hwnd, WM_SETICON, 0, h_small)
                except Exception:
                    pass

            def _on_closing() -> bool:
                if self._quitting:
                    return True
                # Minimize/hide cleanly to Taskbar Tray instead of terminating SCAI
                self.hide_window()
                return False

            self._window.events.shown += lambda: threading.Timer(0.25, _apply_native_win32_icon).start()
            self._window.events.closing += _on_closing
            webview.start(
                gui="edgechromium",
                icon=str(self._ico_path) if self._ico_path.is_file() else None,
            )
        except Exception as exc:
            print(f"[SCAI] Native window unavailable ({exc}); opening browser fallback.")
            webbrowser.open(url)
            try:
                while not self._quitting and not self.runtime._stop_event.is_set():
                    time.sleep(0.5)
            except KeyboardInterrupt:
                self.quit_all()
        finally:
            if not self._quitting:
                self.quit_all()


def launch_scai_app(
    port: int = 8765,
    open_browser: bool = False,
    tray_only: bool = False,
    lan_enabled: bool = False,
) -> None:
    """Entry point for launching SCAI v2.1 across all interlinked surfaces."""
    if check_existing_instance(port, open_browser=open_browser):
        print(f"[SCAI v2.1] Already running at http://127.0.0.1:{port} — focused window.")
        return

    shell = SCAIDesktopShell(
        port=port,
        open_browser=open_browser,
        tray_only=tray_only,
        lan_enabled=lan_enabled,
    )
    shell.run()


def main() -> None:
    parser = argparse.ArgumentParser(description="SCAI v2.1 Multi-Surface Desktop Shell")
    parser.add_argument("--port", type=int, default=8765, help="Local port (default: 8765)")
    parser.add_argument(
        "--browser",
        action="store_true",
        help="Also open the synced Browser interface on startup",
    )
    parser.add_argument(
        "--tray-only",
        action="store_true",
        help="Start minimized to the Windows Taskbar Tray",
    )
    parser.add_argument(
        "--lan",
        action="store_true",
        help="Enable PIN/QR-protected LAN Mobile Sync over local Wi-Fi",
    )
    args = parser.parse_args()
    launch_scai_app(
        port=args.port,
        open_browser=args.browser,
        tray_only=args.tray_only,
        lan_enabled=args.lan,
    )


if __name__ == "__main__":
    main()
