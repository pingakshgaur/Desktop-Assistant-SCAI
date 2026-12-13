"""Unified SCAI v2.1 Runtime Hub.

Bridges the core `da-SCAI.py` assistant engine with all interlinked surfaces
(Windows Taskbar Tray, Standalone Native Desktop Window, Local Browser, and
Paired Mobile Phone over LAN):

- Adaptive PyAudio VAD (Voice Activity Detection) with dynamic noise floor:
  zero triggers on silence, fan noise, or short clicks; 0.5s pre-roll buffer
- Smart Intent & Bystander Chatter Filter: distinguishes direct commands and
  wake-addressed speech ("Hey SCAI" / "Hey Sky") from background conversations
- Single COM-safe SAPI5 TTS worker thread
- Real-time thread-safe SSE event bus with 4-surface tracking
- Pure Win32 ctypes telemetry sampler (<0.5 ms per sample)
- LAN pairing session PIN & token security manager
"""

from __future__ import annotations

import collections
import ctypes
import datetime
import importlib.util
import math
import os
import platform
import queue
import re
import secrets
import shutil
import socket
import string
import struct
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import pyaudio
import speech_recognition as sr

BASE_DIR = Path(__file__).resolve().parent


def load_core_module() -> Any:
    """Return the single shared `da-SCAI.py` module instance."""
    main_mod = sys.modules.get("__main__")
    if main_mod is not None and getattr(main_mod, "ASSISTANT_NAME", None) == "SCAI":
        return main_mod

    cached = sys.modules.get("da_scai_core")
    if cached is not None:
        return cached

    script_path = BASE_DIR / "da-SCAI.py"
    spec = importlib.util.spec_from_file_location("da_scai_core", script_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load core script at {script_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["da_scai_core"] = module
    spec.loader.exec_module(module)
    return module


# ---------------------------------------------------------------------------
# Smart Intent & Bystander Conversation Filter
# ---------------------------------------------------------------------------

# Wake prefixes: SCAI is pronounced "Sky" (handles Google STT variants & spelled "S C A I")
_WAKE_NAME_PATTERN = (
    r"(?:s[\s.\-]*c[\s.\-]*a[\s.\-]*i|ascii|aci|skai|scai|skye|skyy|skype|sky|ski|sci|esky|assistant|computer)"
)
_WAKE_PREFIX_RE = re.compile(
    r"^\s*(?:(?:hey|ok|okay|yo|hello|hi|wake\s+up|listen|excuse\s+me|hey\s+there|hello\s+there)\s+)*"
    + _WAKE_NAME_PATTERN
    + r"\b(?:\s*[,.:!?-]?\s*(.*))?$",
    re.IGNORECASE,
)
_WAKE_ANYWHERE_RE = re.compile(
    r"\b(?:hey\s+|ok\s+|okay\s+|hello\s+|hi\s+|wake\s+up\s+)?"
    + _WAKE_NAME_PATTERN
    + r"\b",
    re.IGNORECASE,
)

# Polite conversational starters allowed before an unprefixed command
_POLITE_PREFIX_RE = re.compile(
    r"^\s*(?:please|can you|could you|would you|will you|go ahead and|kindly)\s+",
    re.IGNORECASE,
)

# Strong command verb / action stems at the beginning of an utterance
_DIRECT_ACTION_PREFIXES: tuple[str, ...] = (
    "open ",
    "launch ",
    "start ",
    "close ",
    "quit ",
    "exit",
    "stop ",
    "pause ",
    "resume ",
    "play ",
    "next track",
    "previous track",
    "volume ",
    "mute",
    "unmute",
    "increase ",
    "decrease ",
    "raise ",
    "lower ",
    "turn up",
    "turn down",
    "set a timer",
    "set timer",
    "timer for",
    "remind me",
    "set a reminder",
    "set reminder",
    "pomodoro",
    "stopwatch",
    "take a note",
    "write a note",
    "save a note",
    "note down",
    "make a note",
    "read my notes",
    "read notes",
    "clear notes",
    "clear all notes",
    "add task",
    "new task",
    "add to do",
    "add to my to do",
    "show my tasks",
    "list tasks",
    "complete task",
    "clear tasks",
    "clear all tasks",
    "calculate ",
    "compute ",
    "solve ",
    "evaluate ",
    "square root",
    "cube root",
    "factorial",
    "convert ",
    "how much is ",
    "what is ",
    "what's ",
    "whats ",
    "who is ",
    "where is ",
    "tell me ",
    "give me ",
    "show me ",
    "search ",
    "google ",
    "youtube ",
    "wikipedia ",
    "define ",
    "meaning of ",
    "translate ",
    "directions to ",
    "navigate to ",
    "route to ",
    "find file ",
    "locate file ",
    "take a screenshot",
    "screenshot",
    "snip ",
    "minimize ",
    "maximize ",
    "snap window",
    "snap popup",
    "snap display",
    "close popup",
    "close pop up",
    "close display",
    "dismiss popup",
    "destroy popup",
    "hide popup",
    "center popup",
    "float popup",
    "maximize popup",
    "pin popup",
    "unpin popup",
    "switch window",
    "close window",
    "task view",
    "new virtual desktop",
    "next desktop",
    "previous desktop",
    "new tab",
    "close tab",
    "reopen ",
    "incognito",
    "refresh page",
    "reload page",
    "zoom in",
    "zoom out",
    "reset zoom",
    "scroll up",
    "scroll down",
    "read clipboard",
    "show clipboard",
    "clear clipboard",
    "empty clipboard",
    "copy ",
    "generate ",
    "type ",
    "battery",
    "cpu ",
    "ram ",
    "memory usage",
    "disk space",
    "storage",
    "system info",
    "daily briefing",
    "morning briefing",
    "check internet",
    "speed test",
    "ping ",
    "check git",
    "git status",
    "send email",
    "send an email",
    "send whatsapp",
    "work mode",
    "study mode",
    "focus mode",
    "entertainment mode",
    "chill mode",
    "change voice",
    "switch voice",
    "speak faster",
    "speak slower",
    "reset speech",
    "standby",
    "sleep for",
    "lock screen",
    "lock my computer",
    "put computer to sleep",
    "restart computer",
    "shut down",
    "shutdown",
    "cancel shutdown",
    "empty recycle bin",
    "clear temporary",
    "flip a coin",
    "toss a coin",
    "roll ",
    "random number",
    "rock paper scissors",
    "motivate me",
    "help me",
    "list commands",
    "show commands",
    "repeat that",
    "say that again",
    "time in ",
    "weather",
    "stock ",
    "price of ",
    "news",
)

# Short exact conversational phrases that are ONLY valid as standalone short commands
# (never inside a long bystander conversation like "hey man thanks for coming over")
_SHORT_EXACT_COMMANDS: set[str] = {
    "help",
    "help me",
    "commands",
    "time",
    "date",
    "briefing",
    "daily briefing",
    "screenshot",
    "mute",
    "unmute",
    "play pause",
    "next track",
    "previous track",
    "pause",
    "pomodoro",
    "work mode",
    "study mode",
    "entertainment mode",
    "standby",
    "wake up",
    "lock screen",
    "repeat that",
    "thank you",
    "thanks",
}


class VoiceIntentFilter:
    """Separates genuine SCAI commands from ambient room chatter & bystander speech."""

    def __init__(self, core: Any) -> None:
        self.core = core
        self._known_exact_triggers: set[str] = set(_SHORT_EXACT_COMMANDS)
        self._build_trigger_index()

    def _build_trigger_index(self) -> None:
        for mapping_name in ("WINDOWS_TOOLS", "USER_FOLDERS", "WEBSITES"):
            mapping = getattr(self.core, mapping_name, {})
            for entry in mapping.values():
                for phrase in entry[0]:
                    self._known_exact_triggers.add(phrase.lower().strip())

        for attr in (
            "DAILY_BRIEFING_PHRASES",
            "CAPABILITIES_PHRASES",
            "IDENTITY_PHRASES",
            "TIME_PHRASES",
            "DATE_PHRASES",
            "WEATHER_PHRASES",
            "JOKE_PHRASES",
            "QUOTE_PHRASES",
            "FACT_PHRASES",
            "COIN_FLIP_PHRASES",
            "DICE_ROLL_PHRASES",
            "RPS_PHRASES",
            "CHANGE_VOICE_PHRASES",
            "TEMP_FILES_PHRASES",
            "RECYCLE_BIN_PHRASES",
            "STANDBY_PHRASES",
            "WAKE_UP_PHRASES",
            "REPEAT_PHRASES",
            "SEND_EMAIL_PHRASES",
            "SEND_WHATSAPP_PHRASES",
        ):
            for phrase in getattr(self.core, attr, ()):
                self._known_exact_triggers.add(str(phrase).lower().strip())

    def classify(
        self,
        transcript: str,
        guard_mode: str = "smart",
        session_awake: bool = False,
    ) -> dict[str, Any]:
        """Classify a transcript into accept/reject with reason and cleaned command.

        Returns:
            {
                "accept": bool,
                "kind": "wake_only" | "wake_addressed" | "session_followup" | "direct_command" | "open" | "rejected",
                "command": str,
                "reason": str,
            }
        """
        raw = " ".join(transcript.strip().split())
        low = raw.lower()
        if not low:
            return {"accept": False, "kind": "rejected", "command": "", "reason": "empty"}

        # 1. Check explicit wake-word addressing ("Sky", "Hey Sky", "SCAI", "S C A I", etc.)
        wake_match = _WAKE_PREFIX_RE.match(low)
        if wake_match:
            remainder = (wake_match.group(1) or "").strip(" ,.!?-")
            if not remainder:
                return {
                    "accept": True,
                    "kind": "wake_only",
                    "command": "",
                    "reason": "Wake word detected — opening active listen window",
                }
            remainder = _POLITE_PREFIX_RE.sub("", remainder).strip()
            return {
                "accept": True,
                "kind": "wake_addressed",
                "command": remainder,
                "reason": "Addressed directly by wake word",
            }

        # 1b. Catch short wake calls where "sky" / "scai" is at the end (e.g. "are you there sky", "good afternoon sky")
        if len(low.split()) <= 5 and _WAKE_ANYWHERE_RE.search(low):
            stripped = _WAKE_ANYWHERE_RE.sub("", low).strip(" ,.!?-")
            if stripped in ("", "are you there", "you there", "good morning", "good afternoon", "good evening", "please", "wake up"):
                return {
                    "accept": True,
                    "kind": "wake_only",
                    "command": "",
                    "reason": "Wake call detected",
                }

        # 2. If bare wake-up phrases like "wake up" are spoken
        if low in ("wake up", "wake up scai", "wake up sky"):
            return {
                "accept": True,
                "kind": "wake_only",
                "command": "",
                "reason": "Wake phrase detected",
            }

        # 3. If user just woke SCAI in the last 10 seconds, accept direct follow-up command
        if session_awake:
            cleaned = _POLITE_PREFIX_RE.sub("", low).strip()
            return {
                "accept": True,
                "kind": "session_followup",
                "command": cleaned or low,
                "reason": "Within active post-wake window",
            }

        # 4. Strict Wake-Word mode rejects everything else
        if guard_mode == "wake_only":
            return {
                "accept": False,
                "kind": "rejected",
                "command": "",
                "reason": "Strict Wake-Word mode requires saying 'Hey SCAI' first",
            }

        # 5. Open mode accepts everything
        if guard_mode == "open":
            return {
                "accept": True,
                "kind": "open",
                "command": low,
                "reason": "Open continuous mode",
            }

        # 6. Smart Intent Mode: distinguish genuine commands from casual conversation!
        words = low.split()
        # Casual chatter is frequently long/rambling without addressing SCAI
        if len(words) > 13:
            return {
                "accept": False,
                "kind": "rejected",
                "command": "",
                "reason": "Ignored long conversational sentence without wake word",
            }

        # Strip optional leading polite phrase ("please open notepad" -> "open notepad")
        candidate = _POLITE_PREFIX_RE.sub("", low).strip()
        cand_words = candidate.split()

        # Reject casual filler/backchannel single-word utterances ("yeah", "okay", "right", "bro", "hi")
        if len(cand_words) == 1 and candidate not in {
            "screenshot",
            "mute",
            "unmute",
            "pause",
            "pomodoro",
            "help",
            "standby",
            "exit",
        }:
            return {
                "accept": False,
                "kind": "rejected",
                "command": "",
                "reason": "Ignored single ambient word",
            }

        # Exact known command trigger match (e.g., "what is the time", "daily briefing", "open github")
        if candidate in self._known_exact_triggers:
            return {
                "accept": True,
                "kind": "direct_command",
                "command": candidate,
                "reason": "Matched exact SCAI command trigger",
            }

        # Imperative / structured command prefix check
        for prefix in _DIRECT_ACTION_PREFIXES:
            if candidate.startswith(prefix):
                # Guard "what is / who is / where is / tell me" against casual chatter
                if prefix in ("what is ", "what's ", "whats ", "who is ", "where is ", "tell me "):
                    # Require meaningful query structure (2-8 words, not "what is he talking about bro")
                    if len(cand_words) > 9:
                        return {
                            "accept": False,
                            "kind": "rejected",
                            "command": "",
                            "reason": "Ignored conversational question",
                        }
                    if any(
                        casual in candidate
                        for casual in (
                            "he ",
                            "she ",
                            "they ",
                            "bro",
                            "dude",
                            "man",
                            "guy ",
                            "talking about",
                            "doing later",
                            "for dinner",
                        )
                    ):
                        return {
                            "accept": False,
                            "kind": "rejected",
                            "command": "",
                            "reason": "Detected bystander conversation",
                        }
                return {
                    "accept": True,
                    "kind": "direct_command",
                    "command": candidate,
                    "reason": f"Matched direct command pattern ({prefix.strip()})",
                }

        # Check offline math expressions like "25 times 14" or "15 percent of 200"
        if re.search(r"\d", candidate) and any(
            op in candidate
            for op in ("plus", "minus", "times", "multiplied", "divided", "percent", "+", "-", "*", "/")
        ):
            if self.core.evaluate_spoken_math(candidate) is not None:
                return {
                    "accept": True,
                    "kind": "direct_command",
                    "command": candidate,
                    "reason": "Matched spoken math expression",
                }

        return {
            "accept": False,
            "kind": "rejected",
            "command": "",
            "reason": "Ambient speech did not match a SCAI command",
        }


# ---------------------------------------------------------------------------
# Lightweight Win32 Telemetry Sampler (pure ctypes — ~0% CPU overhead)
# ---------------------------------------------------------------------------


class _FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_uint32),
        ("dwMemoryLoad", ctypes.c_uint32),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", ctypes.c_uint32),
        ("BatteryFullLifeTime", ctypes.c_uint32),
    ]


def _filetime_to_int(ft: _FILETIME) -> int:
    return (ft.dwHighDateTime << 32) | ft.dwLowDateTime


class TelemetrySampler:
    """Fast, zero-dependency Windows system telemetry sampler."""

    def __init__(self) -> None:
        self._prev_idle = 0
        self._prev_kernel = 0
        self._prev_user = 0
        self.cpu_history: collections.deque[float] = collections.deque(maxlen=60)
        self.ram_history: collections.deque[float] = collections.deque(maxlen=60)
        self._local_ip = self.detect_local_ip()
        self._hostname = socket.gethostname()
        self._os_label = f"{platform.system()} {platform.release()}"
        self._sample_cpu()

    @staticmethod
    def detect_local_ip() -> str:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect(("8.8.8.8", 80))
                return sock.getsockname()[0]
        except OSError:
            return "127.0.0.1"

    def _sample_cpu(self) -> float:
        if not hasattr(ctypes, "windll"):
            return 0.0
        idle, kernel, user = _FILETIME(), _FILETIME(), _FILETIME()
        if not ctypes.windll.kernel32.GetSystemTimes(
            ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)
        ):
            return 0.0
        idle_i = _filetime_to_int(idle)
        kernel_i = _filetime_to_int(kernel)
        user_i = _filetime_to_int(user)

        d_idle = idle_i - self._prev_idle
        d_total = (kernel_i - self._prev_kernel) + (user_i - self._prev_user)
        self._prev_idle, self._prev_kernel, self._prev_user = idle_i, kernel_i, user_i
        if d_total <= 0:
            return 0.0
        busy = max(0.0, min(100.0, (1.0 - d_idle / d_total) * 100.0))
        return round(busy, 1)

    @staticmethod
    def _sample_memory() -> tuple[float, float, float]:
        if not hasattr(ctypes, "windll"):
            return (0.0, 0.0, 0.0)
        stat = _MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
            return (0.0, 0.0, 0.0)
        total_gb = stat.ullTotalPhys / (1024**3)
        used_gb = (stat.ullTotalPhys - stat.ullAvailPhys) / (1024**3)
        return (round(used_gb, 1), round(total_gb, 1), float(stat.dwMemoryLoad))

    @staticmethod
    def _sample_battery() -> dict[str, Any]:
        if not hasattr(ctypes, "windll"):
            return {"present": False, "percent": None, "plugged": False}
        ps = _SYSTEM_POWER_STATUS()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(ps)):
            return {"present": False, "percent": None, "plugged": False}
        no_battery = (ps.BatteryFlag & 128) != 0 or ps.BatteryLifePercent == 255
        return {
            "present": not no_battery,
            "percent": None if no_battery else int(ps.BatteryLifePercent),
            "plugged": ps.ACLineStatus == 1,
        }

    def sample(self) -> dict[str, Any]:
        cpu = self._sample_cpu()
        ram_used, ram_total, ram_pct = self._sample_memory()
        battery = self._sample_battery()
        disk = shutil.disk_usage(Path.home().anchor or "/")
        disk_free = round(disk.free / (1024**3), 1)
        disk_total = round(disk.total / (1024**3), 1)
        disk_pct = round((disk.used / disk.total) * 100.0, 1) if disk.total else 0.0

        self.cpu_history.append(cpu)
        self.ram_history.append(ram_pct)

        return {
            "cpu_percent": cpu,
            "cpu_history": list(self.cpu_history),
            "ram_used_gb": ram_used,
            "ram_total_gb": ram_total,
            "ram_percent": ram_pct,
            "ram_history": list(self.ram_history),
            "disk_free_gb": disk_free,
            "disk_total_gb": disk_total,
            "disk_used_percent": disk_pct,
            "battery": battery,
            "local_ip": self._local_ip,
            "hostname": self._hostname,
            "os": self._os_label,
            "timestamp": time.time(),
        }


# ---------------------------------------------------------------------------
# Command Reference Catalog
# ---------------------------------------------------------------------------

COMMAND_CATALOG: list[dict[str, Any]] = [
    {
        "category": "Briefing & Time",
        "commands": [
            {"cmd": "daily briefing", "desc": "Full time, tasks & system status report"},
            {"cmd": "what is the time", "desc": "Current local time"},
            {"cmd": "what is the date", "desc": "Current day and date"},
            {"cmd": "time in Tokyo", "desc": "World clock across 40+ cities"},
            {"cmd": "weather in London", "desc": "Open local or city weather forecast"},
        ],
    },
    {
        "category": "Timers & Focus",
        "commands": [
            {"cmd": "set a timer for 5 minutes", "desc": "Start a background countdown timer"},
            {"cmd": "remind me in 10 minutes to take a break", "desc": "Schedule a spoken reminder"},
            {"cmd": "start pomodoro", "desc": "25-minute Pomodoro focus session"},
            {"cmd": "start stopwatch", "desc": "Start elapsed time tracking"},
            {"cmd": "stop stopwatch", "desc": "Stop and report elapsed duration"},
        ],
    },
    {
        "category": "Notes & Tasks",
        "commands": [
            {"cmd": "add task review architecture", "desc": "Add to persistent to-do list"},
            {"cmd": "show my tasks", "desc": "List pending tasks"},
            {"cmd": "complete task 1", "desc": "Complete and remove task by index"},
            {"cmd": "take a note ship version 2", "desc": "Save a timestamped note"},
            {"cmd": "read my notes", "desc": "Read recent notes aloud"},
        ],
    },
    {
        "category": "Math & Utilities",
        "commands": [
            {"cmd": "calculate 25 times 14", "desc": "Offline safe math evaluator"},
            {"cmd": "15 percent of 200", "desc": "Quick percentage calculation"},
            {"cmd": "square root of 256", "desc": "Roots, powers & factorials"},
            {"cmd": "convert 100 celsius to fahrenheit", "desc": "Temp, length, weight, data & speed"},
            {"cmd": "generate a 20 character password", "desc": "Cryptographic password to clipboard"},
            {"cmd": "read clipboard", "desc": "Inspect current Windows clipboard"},
        ],
    },
    {
        "category": "System & Diagnostics",
        "commands": [
            {"cmd": "system info", "desc": "OS, disk, battery & CPU summary"},
            {"cmd": "battery status", "desc": "Battery level and AC status"},
            {"cmd": "CPU usage", "desc": "Live processor utilization"},
            {"cmd": "RAM usage", "desc": "Memory used and capacity"},
            {"cmd": "disk space", "desc": "Primary drive capacity"},
            {"cmd": "what is my IP", "desc": "Local and public IP addresses"},
            {"cmd": "check internet", "desc": "Connectivity & latency check"},
            {"cmd": "ping google.com", "desc": "Ping host response time"},
        ],
    },
    {
        "category": "Audio, Media & Screen",
        "commands": [
            {"cmd": "volume up", "desc": "Increase system volume"},
            {"cmd": "volume down", "desc": "Decrease system volume"},
            {"cmd": "mute volume", "desc": "Toggle system mute"},
            {"cmd": "increase brightness", "desc": "Raise display brightness"},
            {"cmd": "play pause", "desc": "Toggle media playback"},
            {"cmd": "next track", "desc": "Skip to next track"},
            {"cmd": "take a screenshot", "desc": "Capture full screen"},
        ],
    },
    {
        "category": "Window & Browser",
        "commands": [
            {"cmd": "minimize window", "desc": "Minimize active window"},
            {"cmd": "maximize window", "desc": "Maximize active window"},
            {"cmd": "snap window left", "desc": "Snap window left"},
            {"cmd": "snap window right", "desc": "Snap window right"},
            {"cmd": "new virtual desktop", "desc": "Create Windows virtual desktop"},
            {"cmd": "new tab", "desc": "Open browser tab"},
            {"cmd": "close tab", "desc": "Close current tab"},
            {"cmd": "zoom in", "desc": "Zoom in"},
        ],
    },
    {
        "category": "Apps, Web & Search",
        "commands": [
            {"cmd": "open Notepad", "desc": "Launch Notepad"},
            {"cmd": "open Task Manager", "desc": "Open Task Manager"},
            {"cmd": "open Downloads", "desc": "Open Downloads folder"},
            {"cmd": "open GitHub", "desc": "Open GitHub"},
            {"cmd": "search GitHub for FastAPI", "desc": "Direct platform search"},
            {"cmd": "play lo fi beats on YouTube", "desc": "Search YouTube"},
            {"cmd": "define resilience", "desc": "Dictionary lookup"},
            {"cmd": "translate hello to Spanish", "desc": "Google Translate"},
            {"cmd": "who is Alan Turing", "desc": "Wikipedia summary"},
            {"cmd": "open localhost 8080", "desc": "Launch local dev port"},
        ],
    },
    {
        "category": "Modes, Power & Fun",
        "commands": [
            {"cmd": "work mode", "desc": "VS Code + GitHub developer workspace"},
            {"cmd": "study mode", "desc": "Google Docs + 25m Pomodoro"},
            {"cmd": "entertainment mode", "desc": "YouTube + Spotify"},
            {"cmd": "change voice", "desc": "Switch David / Zira voice"},
            {"cmd": "speak faster", "desc": "Increase speech speed"},
            {"cmd": "tell me a joke", "desc": "Offline developer joke"},
            {"cmd": "motivate me", "desc": "Inspirational quote"},
            {"cmd": "flip a coin", "desc": "Heads or tails"},
            {"cmd": "roll two dice", "desc": "Roll two dice"},
            {"cmd": "lock screen", "desc": "Lock Windows workstation"},
            {"cmd": "empty recycle bin", "desc": "Empty Recycle Bin"},
        ],
    },
]


# ---------------------------------------------------------------------------
# Dedicated COM-Safe SAPI5 TTS Worker
# ---------------------------------------------------------------------------


class TTSWorker:
    """Single-threaded COM-safe SAPI5 speech worker."""

    def __init__(self, core: Any, on_state: Any) -> None:
        self.core = core
        self._on_state = on_state
        self._queue: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._ready = threading.Event()
        self._stop = threading.Event()
        self.is_speaking = False
        self.voices_info: list[dict[str, Any]] = []
        self._thread = threading.Thread(target=self._run, name="scai-tts", daemon=True)

    def start(self) -> None:
        self._thread.start()
        self._ready.wait(timeout=5.0)

    def _run(self) -> None:
        com_init = False
        try:
            import pythoncom  # type: ignore[import-not-found]

            pythoncom.CoInitialize()
            com_init = True
        except Exception:
            pass

        engine = None
        try:
            import pyttsx3

            engine = pyttsx3.init("sapi5")
            voices = engine.getProperty("voices") or []
            self.core.voices = voices
            self.voices_info = [
                {
                    "index": idx,
                    "id": v.id,
                    "name": v.name,
                    "short_name": "David"
                    if "david" in v.name.lower()
                    else ("Zira" if "zira" in v.name.lower() else v.name.split()[0]),
                }
                for idx, v in enumerate(voices)
            ]
            self._apply_engine_props(engine)
            self.core.engine = engine
        except Exception as exc:
            print(f"[SCAI TTS] Warning: unable to init SAPI5 ({exc})")
        finally:
            self._ready.set()

        while not self._stop.is_set():
            try:
                action, payload = self._queue.get(timeout=0.25)
            except queue.Empty:
                continue

            if action == "stop_worker":
                break
            if engine is None:
                if action == "speak" and isinstance(payload, tuple):
                    payload[1].set()
                continue

            if action == "apply_props":
                self._apply_engine_props(engine)
            elif action == "speak":
                text, done_event = payload
                if not self.core.tts_muted and text:
                    # Always pronounce "SCAI" naturally as "Sky"
                    spoken_clean = re.sub(r"\bSCAI\b", "Sky", str(text), flags=re.IGNORECASE)
                    self.is_speaking = True
                    self._on_state(True, spoken_clean)
                    try:
                        self._apply_engine_props(engine)
                        engine.say(spoken_clean)
                        engine.runAndWait()
                    except Exception:
                        pass
                    finally:
                        self.is_speaking = False
                        self._on_state(False, "")
                done_event.set()

        if com_init:
            try:
                import pythoncom

                pythoncom.CoUninitialize()
            except Exception:
                pass

    def _apply_engine_props(self, engine: Any) -> None:
        try:
            voices = self.core.voices or []
            idx = self.core.current_voice_index
            if voices and 0 <= idx < len(voices):
                engine.setProperty("voice", voices[idx].id)
            engine.setProperty("rate", self.core.current_speech_rate)
            engine.setProperty("volume", self.core.current_speech_volume)
        except Exception:
            pass

    def speak_sync(self, text: str) -> None:
        if self._stop.is_set() or self.core.tts_muted or not text:
            return
        done = threading.Event()
        self._queue.put(("speak", (text, done)))
        done.wait(timeout=45.0)

    def speak_async(self, text: str) -> None:
        if self._stop.is_set() or self.core.tts_muted or not text:
            return
        # Drain stale queued utterances so rapid commands never lag behind old speech
        while True:
            try:
                old_act, old_payload = self._queue.get_nowait()
                if old_act == "speak" and isinstance(old_payload, tuple):
                    old_payload[1].set()
            except queue.Empty:
                break
        done = threading.Event()
        self._queue.put(("speak", (text, done)))

    def refresh_properties(self) -> None:
        self._queue.put(("apply_props", None))

    def shutdown(self) -> None:
        self._stop.set()
        self._queue.put(("stop_worker", None))


# ---------------------------------------------------------------------------
# Unified SCAI Runtime Hub
# ---------------------------------------------------------------------------


class SCAIRuntime:
    """Central brain coordinating core commands, smart VAD voice, LAN gate & all UI surfaces."""

    SAMPLE_RATE = 16000
    CHUNK_SAMPLES = 1024  # 64 ms per frame

    def __init__(self, port: int = 8765, lan_enabled: bool = False) -> None:
        self.core = load_core_module()
        self.core.apply_persisted_settings()

        self.port = port
        self.url = f"http://127.0.0.1:{port}"
        self.started_at = time.time()

        self._lock = threading.RLock()
        self._stop_event = threading.Event()

        # Assistant state
        self.state = "ready"
        self.status_detail = "Ready — say 'Hey SCAI' or click the Core"
        self.voice_mode = self._load_ui_pref("voice_mode", "standby")  # manual | standby | continuous
        self.voice_guard = self._load_ui_pref("voice_guard", "smart")  # smart | wake_only | open
        self.vad_sensitivity = float(self._load_ui_pref("vad_sensitivity", 2.4))  # multiplier over noise floor
        self.vad_min_rms = int(self._load_ui_pref("vad_min_rms", 340))
        self.auto_greet = self._load_ui_pref("auto_greet", True)

        # Live VAD / Acoustic Gate metrics
        self.audio_level = 0.0
        self.noise_floor_rms = 180.0
        self.current_rms = 0.0
        self.current_threshold = float(self.vad_min_rms)
        self._recalibrate_requested = threading.Event()
        self._session_awake_until = 0.0
        self._filtered_history: collections.deque[dict[str, Any]] = collections.deque(maxlen=25)

        # LAN Sync + Security Gate
        self.lan_enabled = bool(lan_enabled or self._load_ui_pref("lan_enabled", False))
        self.lan_pin = self._generate_pin()
        self.lan_token = secrets.token_urlsafe(24)
        self._lan_rebind_callback: Any = None

        # Intent classifier
        self.intent_filter = VoiceIntentFilter(self.core)

        # Stopwatch laps
        self.stopwatch_laps: list[float] = []
        self.stopwatch_last_elapsed: float = 0.0

        # Conversation timeline & event logs
        self.messages: collections.deque[dict[str, Any]] = collections.deque(maxlen=200)
        self.event_log: collections.deque[dict[str, Any]] = collections.deque(maxlen=150)

        # Connected SSE clients & tray/window hooks
        self._subscribers: dict[str, dict[str, Any]] = {}
        self._tray_callbacks: list[Any] = []
        self._shutdown_callbacks: list[Any] = []
        self._window_actions: dict[str, Any] = {}

        # Command queue
        self._cmd_queue: queue.Queue[tuple[str, str]] = queue.Queue()
        self._executing_command = False
        self._current_source = "system"

        # Confirmation & Follow-up bridge
        self._pending_confirm: dict[str, Any] | None = None
        self._confirm_event = threading.Event()
        self._confirm_result = False

        self._pending_followup: dict[str, Any] | None = None
        self._followup_event = threading.Event()
        self._followup_result = ""

        # Manual voice trigger
        self._voice_trigger = threading.Event()
        self._voice_busy = threading.Event()
        self._standby_stop = threading.Event()

        # Telemetry
        self.telemetry_sampler = TelemetrySampler()
        self.latest_telemetry: dict[str, Any] = self.telemetry_sampler.sample()

        # TTS Worker
        self.tts = TTSWorker(self.core, self._on_tts_state)

        # Autonomous Display Window state
        self.latest_display_payload: dict[str, Any] | None = None

        # Attach hooks into da-SCAI.py (non-blocking async TTS so commands execute immediately!)
        self.core._event_hook = self._on_core_event
        self.core._tts_hook = self.tts.speak_async
        self.core._confirm_hook = self._confirm_bridge
        self.core._input_hook = self._input_bridge
        self.core._url_hook = self.display_open_url
        self.core._display_hook = self.display_show_card
        self.core._standby_stop_event = self._standby_stop

        self._threads: list[threading.Thread] = []

    @staticmethod
    def _generate_pin() -> str:
        return f"{secrets.randbelow(900000) + 100000}"

    def _load_ui_pref(self, key: str, default: Any) -> Any:
        data = self.core.load_data()
        return data.get("settings", {}).get(key, default)

    def _save_ui_prefs(self, updates: dict[str, Any]) -> None:
        data = self.core.load_data()
        settings = data.setdefault("settings", {})
        settings.update(updates)
        self.core.save_data(data)

    # ------------------------------------------------------------------
    # LAN Sync + Security Gate Controls
    # ------------------------------------------------------------------

    def register_lan_rebind_callback(self, callback: Any) -> None:
        self._lan_rebind_callback = callback

    def get_lan_info(self) -> dict[str, Any]:
        ip = self.telemetry_sampler.detect_local_ip()
        self.telemetry_sampler._local_ip = ip
        lan_url = f"http://{ip}:{self.port}"
        pair_url = f"{lan_url}/?pair={self.lan_token}&surface=mobile"
        return {
            "enabled": self.lan_enabled,
            "local_ip": ip,
            "port": self.port,
            "lan_url": lan_url,
            "pair_url": pair_url,
            "pin": self.lan_pin,
            "firewall_cmd": (
                f'netsh advfirewall firewall add rule name="SCAI v2 LAN ({self.port})" '
                f"dir=in action=allow protocol=TCP localport={self.port} profile=private"
            ),
        }

    def set_lan_enabled(self, enabled: bool) -> dict[str, Any]:
        enabled = bool(enabled)
        if enabled == self.lan_enabled:
            return {"ok": True, "lan": self.get_lan_info()}
        self.lan_enabled = enabled
        self._save_ui_prefs({"lan_enabled": enabled})
        if callable(self._lan_rebind_callback):
            try:
                self._lan_rebind_callback(enabled)
            except Exception as exc:
                self._log_event("error", f"LAN toggle error: {exc}")
                return {"ok": False, "error": str(exc), "lan": self.get_lan_info()}
        self._log_event("network", f"LAN Mobile Sync {'ENABLED' if enabled else 'DISABLED'}")
        info = self.get_lan_info()
        self.broadcast("lan", info)
        self._notify_tray()
        return {"ok": True, "lan": info}

    def regenerate_lan_credentials(self) -> dict[str, Any]:
        self.lan_pin = self._generate_pin()
        self.lan_token = secrets.token_urlsafe(24)
        self._log_event("security", "Regenerated LAN pairing PIN and token")
        info = self.get_lan_info()
        self.broadcast("lan", info)
        return {"ok": True, "lan": info}

    def verify_lan_pin(self, pin: str) -> str | None:
        if secrets.compare_digest(str(pin).strip(), self.lan_pin):
            return self.lan_token
        return None

    def verify_lan_token(self, token: str) -> bool:
        if not token:
            return False
        return secrets.compare_digest(str(token).strip(), self.lan_token)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self) -> None:
        self.tts.start()
        workers = [
            threading.Thread(target=self._telemetry_loop, name="scai-telemetry", daemon=True),
            threading.Thread(target=self._command_loop, name="scai-commands", daemon=True),
            threading.Thread(target=self._voice_engine_loop, name="scai-vad-voice", daemon=True),
        ]
        for t in workers:
            t.start()
            self._threads.append(t)

        self._log_event("system", f"SCAI v2.1 Runtime Hub initialized on {self.url}")
        if self.auto_greet:
            threading.Thread(target=self._startup_greet, name="scai-greet", daemon=True).start()

    def _startup_greet(self) -> None:
        time.sleep(0.45)
        if self._stop_event.is_set():
            return
        self.core.play_sfx("system_ready")
        time.sleep(0.35)
        self.core.play_sfx("wish_me")
        time.sleep(0.35)
        self.core.wish_user()

    def register_tray_callback(self, callback: Any) -> None:
        self._tray_callbacks.append(callback)

    def register_shutdown_callback(self, callback: Any) -> None:
        self._shutdown_callbacks.append(callback)

    def register_window_actions(self, actions: dict[str, Any]) -> None:
        self._window_actions.update(actions)

    def invoke_window_action(self, action: str, *args: Any) -> Any:
        fn = self._window_actions.get(action)
        if callable(fn):
            return fn(*args)
        return None

    def display_open_url(self, url: str, title: str = "", layout: str = "snap_right") -> bool:
        """Open a live website inside SCAI's autonomous snapped Display Window."""
        self._log_event("display", f"Display URL: {title or url}")
        res = self.invoke_window_action("display_url", url, title, layout)
        return bool(res)

    def display_show_card(self, payload: dict[str, Any], layout: str = "snap_right") -> bool:
        """Present a rich structured display card inside SCAI's autonomous Display Window."""
        enriched = dict(payload)
        enriched["time_str"] = datetime.datetime.now().strftime("%H:%M:%S")
        self.latest_display_payload = enriched
        self.broadcast("display_content", enriched)
        self._log_event("display", f"Display Card: {enriched.get('title', 'View')}")
        res = self.invoke_window_action("display_card", enriched, layout)
        return bool(res)

    def control_display_window(self, action: str, payload: Any = None) -> dict[str, Any]:
        """Manipulate or destroy SCAI's autonomous Display Window."""
        res = self.invoke_window_action("display_control", action, payload)
        if isinstance(res, dict):
            return res
        return {"ok": False, "error": "Display window controller unavailable"}

    def shutdown(self) -> None:
        if self._stop_event.is_set():
            return
        self._stop_event.set()
        self._standby_stop.set()
        self._confirm_result = False
        self._confirm_event.set()
        self._followup_result = ""
        self._followup_event.set()
        self._voice_trigger.set()
        self.broadcast("shutdown", {"reason": "User requested shutdown"})
        self.core.cancel_all_timers()
        self.tts.shutdown()
        for cb in list(self._shutdown_callbacks):
            try:
                cb()
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Event Bus & 4-Surface Client Sync
    # ------------------------------------------------------------------

    def subscribe(self, surface: str = "browser") -> tuple[str, queue.Queue[dict[str, Any]]]:
        client_id = secrets.token_hex(6)
        q: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=120)
        with self._lock:
            self._subscribers[client_id] = {
                "id": client_id,
                "surface": surface,
                "queue": q,
                "connected_at": time.time(),
            }
        self._broadcast_surfaces()
        return client_id, q

    def unsubscribe(self, client_id: str) -> None:
        with self._lock:
            self._subscribers.pop(client_id, None)
        self._broadcast_surfaces()

    def get_connected_surfaces(self) -> dict[str, Any]:
        with self._lock:
            counts = {
                "desktop": 0,
                "browser": 0,
                "mobile": 0,
                "tray": 1 if self._tray_callbacks else 0,
            }
            for info in self._subscribers.values():
                s = info["surface"]
                if s in counts:
                    counts[s] += 1
                else:
                    counts["browser"] += 1
            return {
                "desktop": counts["desktop"],
                "browser": counts["browser"],
                "mobile": counts["mobile"],
                "tray": counts["tray"],
                "total_clients": len(self._subscribers),
            }

    def _broadcast_surfaces(self) -> None:
        self.broadcast("surfaces", self.get_connected_surfaces())

    def broadcast(self, event_type: str, data: dict[str, Any]) -> None:
        packet = {"type": event_type, "data": data, "ts": time.time()}
        with self._lock:
            subs = list(self._subscribers.values())
        for info in subs:
            q: queue.Queue[dict[str, Any]] = info["queue"]
            try:
                q.put_nowait(packet)
            except queue.Full:
                try:
                    q.get_nowait()
                    q.put_nowait(packet)
                except Exception:
                    pass

    def _notify_tray(self) -> None:
        for cb in list(self._tray_callbacks):
            try:
                cb(self.state)
            except Exception:
                pass

    def _set_state(self, new_state: str, detail: str = "") -> None:
        with self._lock:
            self.state = new_state
            if detail:
                self.status_detail = detail
            elif new_state == "ready":
                if self.voice_mode == "continuous":
                    guard_txt = (
                        "Smart Intent Guard active"
                        if self.voice_guard == "smart"
                        else ("Wake-Word Guard active" if self.voice_guard == "wake_only" else "Open mic active")
                    )
                    self.status_detail = f"Ambient Monitoring • {guard_txt}"
                else:
                    self.status_detail = "Ready — click Core, press Ctrl+Space, or type below"
            elif new_state == "listening":
                self.status_detail = "Hearing speech..."
            elif new_state == "recognizing":
                self.status_detail = "Analyzing voice & intent..."
            elif new_state == "processing":
                self.status_detail = "Executing command..."
            elif new_state == "speaking":
                self.status_detail = "Speaking response..."
            elif new_state == "standby":
                self.status_detail = "Standby — say 'Hey SCAI' to wake"
            elif new_state == "awaiting_confirmation":
                self.status_detail = "Confirmation required"
            elif new_state == "awaiting_reply":
                self.status_detail = "Waiting for your reply"
        self.broadcast(
            "state",
            {
                "state": self.state,
                "detail": self.status_detail,
                "session_awake": time.time() < self._session_awake_until,
            },
        )
        self._notify_tray()

    def _add_message(
        self,
        role: str,
        text: str,
        source: str = "system",
        kind: str = "chat",
    ) -> dict[str, Any]:
        msg = {
            "id": secrets.token_hex(4),
            "role": role,
            "text": text,
            "source": source,
            "kind": kind,
            "ts": time.time(),
            "time_str": datetime.datetime.now().strftime("%H:%M:%S"),
        }
        with self._lock:
            self.messages.append(msg)
        self.broadcast("message", msg)
        return msg

    def _log_event(self, category: str, detail: str) -> None:
        entry = {
            "id": secrets.token_hex(3),
            "category": category,
            "detail": detail,
            "time_str": datetime.datetime.now().strftime("%H:%M:%S"),
            "ts": time.time(),
        }
        with self._lock:
            self.event_log.append(entry)
        self.broadcast("log", entry)

    # ------------------------------------------------------------------
    # Hooks from da-SCAI.py & TTS Worker
    # ------------------------------------------------------------------

    def _on_tts_state(self, active: bool, text: str) -> None:
        if active:
            self._set_state("speaking", "Speaking response...")
        else:
            if self._pending_confirm is not None:
                self._set_state("awaiting_confirmation")
            elif self._pending_followup is not None:
                self._set_state("awaiting_reply")
            elif self._executing_command:
                self._set_state("processing")
            elif self.voice_mode == "standby":
                self._set_state("standby")
            else:
                self._set_state("ready")

    def _on_core_event(self, event_type: str, payload: dict[str, Any]) -> None:
        if event_type == "assistant_message":
            text = str(payload.get("text", "")).strip()
            if text:
                kind = "alert" if text.startswith("[Alert]") else "chat"
                self._add_message("assistant", text, source="assistant", kind=kind)
        elif event_type == "timers_updated":
            self.broadcast("timers", {"timers": self.get_timers()})
        elif event_type == "tasks_updated":
            self.broadcast("tasks", {"tasks": self.get_tasks()})
        elif event_type == "notes_updated":
            self.broadcast("notes", {"notes": self.get_notes()})
        elif event_type == "stopwatch_updated":
            if not payload.get("running", False) and "last_elapsed" in payload:
                self.stopwatch_last_elapsed = float(payload["last_elapsed"])
            self.broadcast("stopwatch", self.get_stopwatch_state())
        elif event_type == "voice_updated":
            self.tts.refresh_properties()
            self._save_ui_prefs(
                {
                    "voice_index": self.core.current_voice_index,
                    "speech_rate": self.core.current_speech_rate,
                    "speech_volume": self.core.current_speech_volume,
                }
            )
            self.broadcast("settings", self.get_settings())
        elif event_type == "alert":
            self.broadcast("alert", payload)
            self._log_event("alert", str(payload.get("message", "Alert triggered")))
        elif event_type == "state":
            st = payload.get("state")
            if isinstance(st, str):
                self._set_state(st)

    # ------------------------------------------------------------------
    # Interactive Confirmation & Multi-Turn Follow-up Bridge
    # ------------------------------------------------------------------

    def _confirm_bridge(self, prompt_text: str) -> bool:
        cid = secrets.token_hex(4)
        self._confirm_event.clear()
        self._confirm_result = False
        self._pending_confirm = {
            "id": cid,
            "prompt": prompt_text,
            "created_at": time.time(),
        }
        self._set_state("awaiting_confirmation", prompt_text)
        self.broadcast("confirmation", self._pending_confirm)
        self._add_message(
            "assistant",
            f"{prompt_text} (Confirm or Cancel)",
            source="assistant",
            kind="confirm",
        )
        self.tts.speak_async(f"{prompt_text} Confirm in the interface or say yes.")

        if self._current_source == "voice":
            threading.Thread(
                target=self._listen_voice_confirmation, args=(cid,), daemon=True
            ).start()

        self._confirm_event.wait(timeout=35.0)
        result = self._confirm_result
        self._pending_confirm = None
        self.broadcast("confirmation", {"cleared": True, "id": cid, "accepted": result})
        self._set_state("processing")
        return result

    def _listen_voice_confirmation(self, cid: str) -> None:
        heard = self._capture_one_shot(silent=True, max_wait=6.0)
        if not heard:
            return
        if self._pending_confirm is None or self._pending_confirm["id"] != cid:
            return
        low = heard.lower()
        if self.core.matches_any(low, ("yes", "confirm", "sure", "proceed", "do it")):
            self.resolve_confirmation(cid, True, source="voice")
        elif self.core.matches_any(low, ("no", "cancel", "nope", "abort", "stop")):
            self.resolve_confirmation(cid, False, source="voice")

    def resolve_confirmation(self, confirm_id: str, accepted: bool, source: str = "ui") -> bool:
        if self._pending_confirm is None:
            return False
        if confirm_id and self._pending_confirm["id"] != confirm_id:
            return False
        self._confirm_result = bool(accepted)
        self._log_event("confirm", f"{'Confirmed' if accepted else 'Cancelled'} via {source}")
        self._confirm_event.set()
        return True

    def _input_bridge(self, silent: bool = False) -> str:
        if silent:
            return self._capture_one_shot(silent=True, max_wait=3.0)

        fid = secrets.token_hex(4)
        self._followup_event.clear()
        self._followup_result = ""
        self._pending_followup = {
            "id": fid,
            "prompt": self.core.last_spoken_response or "Reply to SCAI...",
            "created_at": time.time(),
        }
        self._set_state("awaiting_reply", "Waiting for your reply...")
        self.broadcast("followup", self._pending_followup)

        if self._current_source == "voice":
            threading.Thread(
                target=self._listen_voice_followup, args=(fid,), daemon=True
            ).start()

        self._followup_event.wait(timeout=30.0)
        reply = self._followup_result
        self._pending_followup = None
        self.broadcast("followup", {"cleared": True, "id": fid})
        self._set_state("processing")
        return reply

    def _listen_voice_followup(self, fid: str) -> None:
        heard = self._capture_one_shot(silent=False, max_wait=7.0)
        if heard and self._pending_followup and self._pending_followup["id"] == fid:
            self.resolve_followup(fid, heard, source="voice")

    def resolve_followup(self, followup_id: str, text: str, source: str = "ui") -> bool:
        if self._pending_followup is None:
            return False
        if followup_id and self._pending_followup["id"] != followup_id:
            return False
        self._followup_result = text.strip()
        if self._followup_result:
            self._add_message("user", self._followup_result, source=source)
        self._followup_event.set()
        return True

    # ------------------------------------------------------------------
    # Command Execution Queue
    # ------------------------------------------------------------------

    def submit_command(self, query: str, source: str = "desktop") -> dict[str, Any]:
        cleaned = query.strip()
        if not cleaned:
            return {"ok": False, "error": "Empty command"}

        if self._pending_followup is not None:
            self.resolve_followup(self._pending_followup["id"], cleaned, source=source)
            return {"ok": True, "routed": "followup"}

        if self._pending_confirm is not None:
            low = cleaned.lower()
            if self.core.matches_any(low, ("yes", "confirm", "sure", "proceed")):
                self.resolve_confirmation(self._pending_confirm["id"], True, source=source)
                return {"ok": True, "routed": "confirmation"}
            if self.core.matches_any(low, ("no", "cancel", "nope", "abort")):
                self.resolve_confirmation(self._pending_confirm["id"], False, source=source)
                return {"ok": True, "routed": "confirmation"}

        self._add_message("user", cleaned, source=source)
        self._log_event("command", f"[{source}] {cleaned}")
        self._cmd_queue.put((cleaned, source))
        return {"ok": True, "queued": cleaned}

    def _command_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                query, source = self._cmd_queue.get(timeout=0.25)
            except queue.Empty:
                continue

            self._executing_command = True
            self._current_source = source
            self._set_state("processing", f"Executing: {query}")
            try:
                low = query.lower()
                # Autonomous Display Window voice/text manipulation commands
                if self.core.matches_any(
                    low,
                    (
                        "close popup",
                        "close pop up",
                        "close display",
                        "dismiss popup",
                        "destroy popup",
                        "hide popup",
                        "close the popup",
                        "close that window",
                    ),
                ):
                    self.control_display_window("close")
                    self.core.respond("Closed display window.")
                elif self.core.matches_any(low, ("snap popup left", "snap display left", "move popup left", "popup left")):
                    self.control_display_window("snap_left")
                    self.core.respond("Snapped display window to the left.")
                elif self.core.matches_any(low, ("snap popup right", "snap display right", "move popup right", "popup right")):
                    self.control_display_window("snap_right")
                    self.core.respond("Snapped display window to the right.")
                elif self.core.matches_any(low, ("center popup", "float popup", "center display", "pop up mode")):
                    self.control_display_window("center")
                    self.core.respond("Centered display window as a floating pop-up.")
                elif self.core.matches_any(low, ("maximize popup", "fullscreen popup", "expand popup", "maximize display")):
                    self.control_display_window("maximize")
                    self.core.respond("Maximized display window.")
                elif self.core.matches_any(low, ("pin popup", "unpin popup", "keep popup on top", "pin display")):
                    res = self.control_display_window("pin")
                    self.core.respond("Pinned display window on top." if res.get("pinned") else "Unpinned display window.")
                elif self.core.matches_any(low, ("open in external browser", "open in brave", "open in browser")):
                    self.control_display_window("external")
                    self.core.respond("Opened in your default browser.")
                elif self.core.matches_any(low, self.core.STANDBY_PHRASES):
                    self.set_voice_mode("standby")
                    self.core.respond(
                        "Entering standby mode. Say 'Hey SCAI' when you need me."
                    )
                elif self.core.matches_any(low, self.core.WAKE_UP_PHRASES) and self.voice_mode == "standby":
                    self.set_voice_mode("continuous")
                    self.core.play_sfx("system_ready")
                    self.core.respond("I am online and ready.")
                else:
                    keep_alive = self.core.handle_command(low)
                    if not keep_alive:
                        self.shutdown()
                        return
            except Exception as exc:
                self._add_message("system", f"Error executing command: {exc}", source="system")
                self._log_event("error", str(exc))
            finally:
                self._executing_command = False
                if not self._stop_event.is_set():
                    if self.voice_mode == "standby":
                        self._set_state("standby")
                    else:
                        self._set_state("ready")

    # ------------------------------------------------------------------
    # Rebuilt Smart VAD Voice Engine (Zero Silence Triggers + Intent Filter)
    # ------------------------------------------------------------------

    def set_voice_mode(self, mode: str) -> dict[str, Any]:
        if mode not in ("manual", "standby", "continuous"):
            return {"ok": False, "error": "Invalid voice mode"}
        self.voice_mode = mode
        self._save_ui_prefs({"voice_mode": mode})
        self._log_event("voice", f"Voice mode -> {mode}")
        if mode == "standby":
            self._set_state("standby")
        else:
            self._standby_stop.set()
            if not self._executing_command:
                self._set_state("ready")
        self.broadcast("settings", self.get_settings())
        self._notify_tray()
        return {"ok": True, "voice_mode": mode}

    def set_voice_guard(self, guard: str) -> dict[str, Any]:
        if guard not in ("smart", "wake_only", "open"):
            return {"ok": False, "error": "Invalid guard mode"}
        self.voice_guard = guard
        self._save_ui_prefs({"voice_guard": guard})
        self._log_event("voice", f"Voice intent guard -> {guard}")
        if not self._executing_command and self.voice_mode != "standby":
            self._set_state("ready")
        self.broadcast("settings", self.get_settings())
        self._notify_tray()
        return {"ok": True, "voice_guard": guard}

    def request_noise_calibration(self) -> dict[str, Any]:
        self._recalibrate_requested.set()
        self._log_event("voice", "Recalibrating room ambient noise floor...")
        return {"ok": True}

    def trigger_listen_once(self, source: str = "ui") -> dict[str, Any]:
        if self._voice_busy.is_set():
            return {"ok": True, "already_listening": True}
        self._log_event("voice", f"Push-to-talk triggered via {source}")
        self._voice_trigger.set()
        return {"ok": True}

    @staticmethod
    def _frame_metrics(pcm: bytes) -> tuple[float, float]:
        """Return (rms_amplitude, zero_crossing_rate) for 16-bit mono PCM chunk."""
        count = len(pcm) // 2
        if count <= 1:
            return (0.0, 0.0)
        samples = struct.unpack(f"<{count}h", pcm[: count * 2])
        sq_sum = 0.0
        crossings = 0
        prev = samples[0]
        sq_sum += prev * prev
        for s in samples[1:]:
            sq_sum += s * s
            if (prev < 0 <= s) or (prev >= 0 > s):
                crossings += 1
            prev = s
        rms = math.sqrt(sq_sum / count)
        zcr = crossings / float(count)
        return (rms, zcr)

    def _transcribe_pcm(self, pcm_bytes: bytes) -> str:
        recognizer = sr.Recognizer()
        audio_data = sr.AudioData(pcm_bytes, self.SAMPLE_RATE, 2)
        try:
            text = recognizer.recognize_google(
                audio_data, language=self.core.recognition_language
            )
            return str(text).strip()
        except sr.UnknownValueError:
            return ""
        except sr.RequestError:
            self._log_event("voice", "Speech recognition API unreachable")
            return ""

    def _capture_one_shot(self, silent: bool = False, max_wait: float = 7.0) -> str:
        """One-shot push-to-talk capture using local VAD so silence never triggers errors."""
        if self._stop_event.is_set():
            return ""
        self._voice_busy.set()
        pa = None
        stream = None
        try:
            pa = pyaudio.PyAudio()
            stream = pa.open(
                format=pyaudio.paInt16,
                channels=1,
                rate=self.SAMPLE_RATE,
                input=True,
                frames_per_buffer=self.CHUNK_SAMPLES,
            )
            if not silent:
                self._set_state("listening", "Listening — speak your command...")
                self.core.play_sfx("listening")

            # Brief 0.25s ambient calibration
            cal_rms: list[float] = []
            for _ in range(4):
                chunk = stream.read(self.CHUNK_SAMPLES, exception_on_overflow=False)
                r, _ = self._frame_metrics(chunk)
                cal_rms.append(r)
            floor = max(90.0, sum(cal_rms) / max(1, len(cal_rms)))
            threshold = max(float(self.vad_min_rms) * 0.8, floor * 1.9)

            pre_roll: collections.deque[bytes] = collections.deque(maxlen=6)
            speech_frames: list[bytes] = []
            started = False
            consecutive_voiced = 0
            silent_frames = 0
            start_ts = time.monotonic()
            last_emit = 0.0

            while not self._stop_event.is_set():
                now = time.monotonic()
                if not started and (now - start_ts) > max_wait:
                    break
                if started and len(speech_frames) > 155:  # ~10s max
                    break

                chunk = stream.read(self.CHUNK_SAMPLES, exception_on_overflow=False)
                rms, zcr = self._frame_metrics(chunk)
                self.current_rms = round(rms, 1)
                self.current_threshold = round(threshold, 1)
                level = min(1.0, rms / 3600.0)
                self.audio_level = round(level, 3)

                if now - last_emit >= 0.07:
                    last_emit = now
                    self.broadcast(
                        "audio_level",
                        {
                            "level": self.audio_level,
                            "rms": self.current_rms,
                            "threshold": self.current_threshold,
                            "noise_floor": round(floor, 1),
                            "speech_detected": started,
                        },
                    )

                is_voiced = rms >= threshold and 0.008 <= zcr <= 0.45
                if not started:
                    pre_roll.append(chunk)
                    if is_voiced:
                        consecutive_voiced += 1
                        if consecutive_voiced >= 2:
                            started = True
                            speech_frames.extend(pre_roll)
                            silent_frames = 0
                    else:
                        consecutive_voiced = 0
                else:
                    speech_frames.append(chunk)
                    if is_voiced:
                        silent_frames = 0
                    else:
                        silent_frames += 1
                        if silent_frames >= 13:  # ~0.83s trailing silence
                            break

            if not started or len(speech_frames) < 6:
                return ""

            if not silent:
                self._set_state("recognizing", "Transcribing voice...")
                self.core.play_sfx("recognizing")
            return self._transcribe_pcm(b"".join(speech_frames))
        except Exception as exc:
            if not silent:
                self._log_event("voice", f"Mic capture error: {exc}")
            return ""
        finally:
            self.audio_level = 0.0
            self.broadcast(
                "audio_level",
                {
                    "level": 0.0,
                    "rms": 0.0,
                    "threshold": round(self.current_threshold, 1),
                    "noise_floor": round(self.noise_floor_rms, 1),
                    "speech_detected": False,
                },
            )
            if stream is not None:
                try:
                    stream.stop_stream()
                    stream.close()
                except Exception:
                    pass
            if pa is not None:
                try:
                    pa.terminate()
                except Exception:
                    pass
            self._voice_busy.clear()
            if not self._executing_command and not self._pending_confirm and not self._pending_followup:
                self._set_state("standby" if self.voice_mode == "standby" else "ready")

    def _voice_engine_loop(self) -> None:
        """Continuous adaptive VAD loop — completely silent during room silence!"""
        while not self._stop_event.is_set():
            # Pause capture while executing commands, speaking TTS, or waiting on confirmation
            if (
                self._executing_command
                or self._pending_confirm
                or self._pending_followup
                or self.tts.is_speaking
            ):
                time.sleep(0.15)
                continue

            # Explicit Push-to-Talk trigger always takes priority
            if self._voice_trigger.is_set():
                self._voice_trigger.clear()
                heard = self._capture_one_shot(silent=False, max_wait=7.0)
                if heard:
                    # Strip optional wake word cleanly if user said "Hey SCAI ..." in push-to-talk
                    wake_m = _WAKE_PREFIX_RE.match(heard.lower())
                    final_cmd = (
                        (wake_m.group(1) or "").strip() if wake_m and wake_m.group(1) else heard
                    )
                    if final_cmd:
                        self.submit_command(final_cmd, source="voice")
                continue

            # In Manual mode, stay completely idle until user clicks Core or presses hotkey
            if self.voice_mode == "manual":
                self._voice_trigger.wait(timeout=0.3)
                continue

            # Continuous or Standby mode: run zero-overhead continuous PyAudio VAD stream!
            self._run_ambient_vad_session()

    def _run_ambient_vad_session(self) -> None:
        """Keep a single low-CPU PyAudio stream open while in Continuous or Standby mode.

        - Adapts dynamically to room noise floor when silent
        - Emits live dB / threshold telemetry without firing SFX or state flickers
        - Only transcribes when genuine human speech exceeds gate for >= 3 consecutive frames
        - Passes transcript through VoiceIntentFilter to drop bystander chatter silently
        """
        pa = None
        stream = None
        try:
            pa = pyaudio.PyAudio()
            stream = pa.open(
                format=pyaudio.paInt16,
                channels=1,
                rate=self.SAMPLE_RATE,
                input=True,
                frames_per_buffer=self.CHUNK_SAMPLES,
            )

            # Calibrate initial ambient noise floor (~0.8s)
            def _calibrate() -> float:
                vals: list[float] = []
                for _ in range(12):
                    if self._stop_event.is_set():
                        break
                    chunk = stream.read(self.CHUNK_SAMPLES, exception_on_overflow=False)
                    r, _ = self._frame_metrics(chunk)
                    vals.append(r)
                vals.sort()
                # Median avoids spikes during calibration
                med = vals[len(vals) // 2] if vals else 160.0
                return max(80.0, min(med, 2200.0))

            self.noise_floor_rms = _calibrate()
            self._recalibrate_requested.clear()

            pre_roll: collections.deque[bytes] = collections.deque(maxlen=8)  # ~512ms pre-roll
            speech_frames: list[bytes] = []
            in_speech = False
            voiced_streak = 0
            voiced_frames_count = 0
            silence_streak = 0
            peak_rms = 0.0
            last_emit = 0.0

            while (
                not self._stop_event.is_set()
                and self.voice_mode in ("continuous", "standby")
                and not self._voice_trigger.is_set()
            ):
                # Pause reading/evaluating while SCAI itself is speaking or running a command
                # (prevents SCAI from ever hearing its own SAPI5 voice!)
                if (
                    self.tts.is_speaking
                    or self._executing_command
                    or self._pending_confirm
                    or self._pending_followup
                ):
                    in_speech = False
                    speech_frames.clear()
                    voiced_streak = 0
                    silence_streak = 0
                    pre_roll.clear()
                    # Drain buffer so stale audio isn't processed after TTS ends
                    try:
                        avail = stream.get_read_available()
                        if avail >= self.CHUNK_SAMPLES:
                            stream.read(self.CHUNK_SAMPLES, exception_on_overflow=False)
                    except Exception:
                        pass
                    time.sleep(0.08)
                    continue

                if self._recalibrate_requested.is_set():
                    self._recalibrate_requested.clear()
                    self.noise_floor_rms = _calibrate()
                    self._log_event(
                        "voice",
                        f"Ambient floor calibrated to {round(self.noise_floor_rms)} RMS",
                    )
                    continue

                chunk = stream.read(self.CHUNK_SAMPLES, exception_on_overflow=False)
                rms, zcr = self._frame_metrics(chunk)

                # Dynamic threshold: strictly above both noise floor * sensitivity AND min_rms
                threshold = max(
                    float(self.vad_min_rms),
                    self.noise_floor_rms * float(self.vad_sensitivity),
                )
                self.current_rms = round(rms, 1)
                self.current_threshold = round(threshold, 1)
                self.audio_level = round(min(1.0, rms / 3600.0), 3)

                # Human speech envelope: energy above gate + natural speech zero-crossing rate
                is_speech_frame = rms >= threshold and 0.01 <= zcr <= 0.42

                now = time.monotonic()
                if now - last_emit >= 0.09:
                    last_emit = now
                    self.broadcast(
                        "audio_level",
                        {
                            "level": self.audio_level,
                            "rms": self.current_rms,
                            "threshold": self.current_threshold,
                            "noise_floor": round(self.noise_floor_rms, 1),
                            "speech_detected": in_speech,
                            "session_awake": time.time() < self._session_awake_until,
                        },
                    )

                if not in_speech:
                    pre_roll.append(chunk)
                    if is_speech_frame:
                        voiced_streak += 1
                        peak_rms = max(peak_rms, rms)
                        # Require 2 consecutive speech frames (~128ms): drops 1-frame clicks, catches short "Sky"!
                        if voiced_streak >= 2:
                            in_speech = True
                            speech_frames = list(pre_roll)
                            voiced_frames_count = voiced_streak
                            silence_streak = 0
                            if self.voice_mode == "continuous":
                                self._set_state("listening", "Speech detected...")
                    else:
                        voiced_streak = 0
                        peak_rms = 0.0
                        if rms < threshold * 0.85:
                            self.noise_floor_rms = self.noise_floor_rms * 0.96 + rms * 0.04
                else:
                    speech_frames.append(chunk)
                    peak_rms = max(peak_rms, rms)
                    if is_speech_frame:
                        voiced_frames_count += 1
                        silence_streak = 0
                    else:
                        silence_streak += 1

                    # Utterance ends after ~0.64s (10 frames) of trailing silence OR ~9s max
                    if silence_streak >= 10 or len(speech_frames) >= 140:
                        raw_pcm = b"".join(speech_frames)
                        actual_voiced = voiced_frames_count
                        in_speech = False
                        speech_frames = []
                        voiced_streak = 0
                        voiced_frames_count = 0
                        silence_streak = 0

                        # Need at least 2 voiced frames (~128ms) — catches crisp "Sky" while rejecting clicks
                        if actual_voiced < 2 or peak_rms < threshold * 1.02:
                            if not self._executing_command:
                                self._set_state(
                                    "standby" if self.voice_mode == "standby" else "ready"
                                )
                            continue

                        # Transcribe & classify intent!
                        if self.voice_mode == "continuous":
                            self._set_state("recognizing", "Checking command intent...")

                        transcript = self._transcribe_pcm(raw_pcm)
                        if not transcript:
                            # Silent recovery — NEVER spam "didn't catch that" on ambient noise!
                            self._set_state(
                                "standby" if self.voice_mode == "standby" else "ready"
                            )
                            continue

                        effective_guard = (
                            "wake_only" if self.voice_mode == "standby" else self.voice_guard
                        )
                        awake = time.time() < self._session_awake_until
                        verdict = self.intent_filter.classify(
                            transcript,
                            guard_mode=effective_guard,
                            session_awake=awake,
                        )

                        if verdict["accept"]:
                            if verdict["kind"] == "wake_only":
                                # Open 12-second active listening window!
                                self._session_awake_until = time.time() + 12.0
                                self.core.play_sfx("listening")
                                self._log_event("voice", f"Wake detected: '{transcript}'")
                                self._set_state(
                                    "listening",
                                    "Yes? I'm listening...",
                                )
                            else:
                                self._session_awake_until = time.time() + 8.0
                                self._log_event(
                                    "voice",
                                    f"Accepted ({verdict['kind']}): '{verdict['command']}'",
                                )
                                self.submit_command(verdict["command"], source="voice")
                        else:
                            # Quietly filtered bystander speech! Zero TTS/SFX interruption!
                            evt = {
                                "transcript": transcript,
                                "reason": verdict["reason"],
                                "time_str": datetime.datetime.now().strftime("%H:%M:%S"),
                                "ts": time.time(),
                            }
                            self._filtered_history.append(evt)
                            self.broadcast("voice_filtered", evt)
                            self._log_event(
                                "filtered",
                                f"Ignored ambient speech: \"{transcript}\" ({verdict['reason']})",
                            )
                            self._set_state(
                                "standby" if self.voice_mode == "standby" else "ready"
                            )
        except Exception as exc:
            self._log_event("voice", f"Ambient VAD unavailable: {exc}")
            time.sleep(2.0)
        finally:
            self.audio_level = 0.0
            if stream is not None:
                try:
                    stream.stop_stream()
                    stream.close()
                except Exception:
                    pass
            if pa is not None:
                try:
                    pa.terminate()
                except Exception:
                    pass

    # ------------------------------------------------------------------
    # Telemetry Loop
    # ------------------------------------------------------------------

    def _telemetry_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                snap = self.telemetry_sampler.sample()
                self.latest_telemetry = snap
                self.broadcast("telemetry", snap)
            except Exception:
                pass
            self._stop_event.wait(2.0)

    # ------------------------------------------------------------------
    # Structured State & CRUD APIs
    # ------------------------------------------------------------------

    def get_timers(self) -> list[dict[str, Any]]:
        now = time.time()
        items: list[dict[str, Any]] = []
        with self.core.timers_lock:
            for t in self.core.tracked_timers:
                remaining = max(0.0, t["ends_at"] - now)
                items.append(
                    {
                        "id": t["id"],
                        "kind": t["kind"],
                        "label": t["label"],
                        "message": t["message"],
                        "duration_sec": t["duration_sec"],
                        "started_at": t["started_at"],
                        "ends_at": t["ends_at"],
                        "remaining_sec": round(remaining, 1),
                    }
                )
        return items

    def create_timer(self, seconds: int, label: str = "", kind: str = "timer") -> dict[str, Any]:
        seconds = max(1, min(seconds, 86400))
        readable = self.core.format_duration(seconds)
        if kind == "reminder":
            clean_label = label.strip() or "Reminder"
            msg = f"Reminder: {clean_label}."
        elif kind == "pomodoro":
            clean_label = label.strip() or f"Pomodoro Focus ({readable})"
            msg = f"Pomodoro session complete. Take a {self.core.POMODORO_BREAK_MINUTES}-minute break."
        else:
            clean_label = label.strip() or f"{readable} Timer"
            msg = f"Your {clean_label} is up."
        tid = self.core.schedule_background_alert(seconds, msg, kind=kind, label=clean_label)
        self._add_message("assistant", f"Started {clean_label} ({readable}).", source="assistant")
        return {"ok": True, "id": tid, "timers": self.get_timers()}

    def cancel_timer(self, timer_id: str) -> dict[str, Any]:
        ok = self.core.cancel_timer(timer_id)
        return {"ok": ok, "timers": self.get_timers()}

    def get_stopwatch_state(self) -> dict[str, Any]:
        running = self.core.stopwatch_start is not None
        elapsed = (
            round(time.monotonic() - self.core.stopwatch_start, 2)
            if running and self.core.stopwatch_start is not None
            else round(self.stopwatch_last_elapsed, 2)
        )
        return {
            "running": running,
            "elapsed_sec": elapsed,
            "started_epoch": (time.time() - elapsed) if running else None,
            "laps": list(self.stopwatch_laps),
        }

    def control_stopwatch(self, action: str) -> dict[str, Any]:
        if action == "start":
            if self.core.stopwatch_start is None:
                self.core.stopwatch_start = time.monotonic() - self.stopwatch_last_elapsed
                self._log_event("stopwatch", "Stopwatch started")
        elif action == "stop":
            if self.core.stopwatch_start is not None:
                self.stopwatch_last_elapsed = time.monotonic() - self.core.stopwatch_start
                self.core.stopwatch_start = None
                self._log_event("stopwatch", f"Stopwatch paused at {self.stopwatch_last_elapsed:.2f}s")
        elif action == "lap":
            if self.core.stopwatch_start is not None:
                lap_val = round(time.monotonic() - self.core.stopwatch_start, 2)
                self.stopwatch_laps.append(lap_val)
        elif action == "reset":
            self.core.stopwatch_start = None
            self.stopwatch_last_elapsed = 0.0
            self.stopwatch_laps.clear()
        state = self.get_stopwatch_state()
        self.broadcast("stopwatch", state)
        return state

    def get_tasks(self) -> list[str]:
        return list(self.core.load_data().get("tasks", []))

    def add_task(self, text: str) -> dict[str, Any]:
        cleaned = text.strip()
        if not cleaned:
            return {"ok": False, "error": "Task text required"}
        data = self.core.load_data()
        tasks: list[str] = data.setdefault("tasks", [])
        tasks.append(cleaned)
        self.core.save_data(data)
        self._log_event("tasks", f"Added task: {cleaned}")
        return {"ok": True, "tasks": tasks}

    def remove_task(self, index: int) -> dict[str, Any]:
        data = self.core.load_data()
        tasks: list[str] = data.get("tasks", [])
        if 0 <= index < len(tasks):
            removed = tasks.pop(index)
            self.core.save_data(data)
            self._log_event("tasks", f"Completed task: {removed}")
            return {"ok": True, "removed": removed, "tasks": tasks}
        return {"ok": False, "error": "Task index out of range"}

    def clear_tasks(self) -> dict[str, Any]:
        data = self.core.load_data()
        data["tasks"] = []
        self.core.save_data(data)
        self._log_event("tasks", "Cleared all tasks")
        return {"ok": True, "tasks": []}

    def get_notes(self) -> list[dict[str, Any]]:
        notes_file: Path = self.core.NOTES_FILE
        if not notes_file.is_file():
            return []
        lines = [ln for ln in notes_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
        parsed: list[dict[str, Any]] = []
        for idx, line in enumerate(lines):
            ts = ""
            body = line
            if line.startswith("[") and "]" in line:
                end = line.index("]")
                ts = line[1:end]
                body = line[end + 1 :].strip()
            parsed.append({"index": idx, "timestamp": ts, "text": body, "raw": line})
        return parsed

    def add_note(self, text: str) -> dict[str, Any]:
        cleaned = text.strip()
        if not cleaned:
            return {"ok": False, "error": "Note text required"}
        timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        with self.core.NOTES_FILE.open("a", encoding="utf-8") as f:
            f.write(f"[{timestamp}] {cleaned}\n")
        notes = self.get_notes()
        self.broadcast("notes", {"notes": notes})
        self._log_event("notes", f"Saved note: {cleaned[:40]}")
        return {"ok": True, "notes": notes}

    def delete_note(self, index: int) -> dict[str, Any]:
        notes_file: Path = self.core.NOTES_FILE
        if not notes_file.is_file():
            return {"ok": False, "error": "No notes"}
        lines = [ln for ln in notes_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if 0 <= index < len(lines):
            lines.pop(index)
            notes_file.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
            notes = self.get_notes()
            self.broadcast("notes", {"notes": notes})
            return {"ok": True, "notes": notes}
        return {"ok": False, "error": "Note index out of range"}

    def clear_notes(self) -> dict[str, Any]:
        if self.core.NOTES_FILE.is_file():
            self.core.NOTES_FILE.write_text("", encoding="utf-8")
        self.broadcast("notes", {"notes": []})
        self._log_event("notes", "Cleared all notes")
        return {"ok": True, "notes": []}

    def evaluate_math(self, expr: str) -> dict[str, Any]:
        res = self.core.evaluate_spoken_math(expr.lower())
        if res is None:
            return {"ok": False, "error": "Could not evaluate expression"}
        formatted = str(int(res)) if float(res).is_integer() else f"{res:.6g}"
        return {"ok": True, "result": formatted, "raw": res}

    def convert_units(self, value: float, from_unit: str, to_unit: str) -> dict[str, Any]:
        res = self.core.convert_units(value, from_unit.lower().strip(), to_unit.lower().strip())
        if res is None:
            return {"ok": False, "error": f"Cannot convert {from_unit} to {to_unit}"}
        formatted = f"{res:.4f}".rstrip("0").rstrip(".")
        return {"ok": True, "result": formatted, "raw": res}

    def generate_password(self, length: int = 20, copy_clipboard: bool = True) -> dict[str, Any]:
        length = max(8, min(64, int(length)))
        alphabet = string.ascii_letters + string.digits + "!@#$%^&*()-_=+"
        pwd = "".join(secrets.choice(alphabet) for _ in range(length))
        if copy_clipboard:
            safe = pwd.replace("'", "''")
            self.core.run_powershell(f"Set-Clipboard -Value '{safe}'")
        return {"ok": True, "password": pwd, "copied": copy_clipboard}

    def clipboard_action(self, action: str, text: str = "") -> dict[str, Any]:
        if action == "read":
            content = self.core.run_powershell("Get-Clipboard")
            return {"ok": True, "content": content}
        if action == "write":
            safe = text.replace("'", "''")
            self.core.run_powershell(f"Set-Clipboard -Value '{safe}'")
            return {"ok": True, "content": text}
        if action == "clear":
            self.core.run_powershell("Set-Clipboard -Value $null")
            return {"ok": True, "content": ""}
        return {"ok": False, "error": "Unknown clipboard action"}

    def network_diagnostics(self, host: str = "") -> dict[str, Any]:
        if host:
            clean = "".join(c for c in host if c.isalnum() or c in ".-")
            out = self.core.run_powershell(f"ping -n 1 -w 2500 {clean}", timeout=6)
            return {"ok": True, "host": clean, "output": out}
        start = time.monotonic()
        online = False
        latency_ms = None
        try:
            with socket.create_connection(("1.1.1.1", 443), timeout=3):
                latency_ms = round((time.monotonic() - start) * 1000)
                online = True
        except OSError:
            pass

        public_ip = "unavailable"
        if online:
            try:
                req = urllib.request.Request(
                    "https://api.ipify.org", headers={"User-Agent": "SCAI-Assistant/2.1"}
                )
                with urllib.request.urlopen(req, timeout=3) as resp:
                    public_ip = resp.read().decode("utf-8").strip()
            except Exception:
                pass
        return {
            "ok": True,
            "online": online,
            "latency_ms": latency_ms,
            "local_ip": self.telemetry_sampler._local_ip,
            "public_ip": public_ip,
        }

    # ------------------------------------------------------------------
    # Settings, Launchpad Catalog & Full Initial State Snapshot
    # ------------------------------------------------------------------

    def get_settings(self) -> dict[str, Any]:
        return {
            "voice_index": self.core.current_voice_index,
            "voices": self.tts.voices_info,
            "speech_rate": self.core.current_speech_rate,
            "min_speech_rate": self.core.MIN_SPEECH_RATE,
            "max_speech_rate": self.core.MAX_SPEECH_RATE,
            "speech_volume": round(float(self.core.current_speech_volume), 2),
            "recognition_language": self.core.recognition_language,
            "sfx_enabled": self.core.sfx_enabled,
            "tts_muted": self.core.tts_muted,
            "voice_mode": self.voice_mode,
            "voice_guard": self.voice_guard,
            "vad_sensitivity": round(self.vad_sensitivity, 2),
            "vad_min_rms": int(self.vad_min_rms),
            "noise_floor_rms": round(self.noise_floor_rms, 1),
            "auto_greet": self.auto_greet,
            "pomodoro_focus_minutes": self.core.POMODORO_FOCUS_MINUTES,
            "pomodoro_break_minutes": self.core.POMODORO_BREAK_MINUTES,
            "user_email": self.core.USER_EMAIL,
            "app_paths": {
                k: {"path": v, "exists": bool(v and os.path.exists(v))}
                for k, v in self.core.APP_PATHS.items()
            },
            "email_contacts": dict(self.core.EMAIL_CONTACTS),
            "whatsapp_contacts": dict(self.core.WHATSAPP_CONTACTS),
        }

    def update_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        persist: dict[str, Any] = {}
        if "voice_index" in payload and isinstance(payload["voice_index"], int):
            self.core.current_voice_index = payload["voice_index"]
            persist["voice_index"] = payload["voice_index"]
        if "speech_rate" in payload:
            rate = max(
                self.core.MIN_SPEECH_RATE,
                min(self.core.MAX_SPEECH_RATE, int(payload["speech_rate"])),
            )
            self.core.current_speech_rate = rate
            persist["speech_rate"] = rate
        if "speech_volume" in payload:
            vol = max(0.0, min(1.0, float(payload["speech_volume"])))
            self.core.current_speech_volume = vol
            persist["speech_volume"] = vol
        if "recognition_language" in payload and isinstance(payload["recognition_language"], str):
            self.core.recognition_language = payload["recognition_language"]
            persist["recognition_language"] = payload["recognition_language"]
        if "sfx_enabled" in payload:
            self.core.sfx_enabled = bool(payload["sfx_enabled"])
            persist["sfx_enabled"] = self.core.sfx_enabled
        if "tts_muted" in payload:
            self.core.tts_muted = bool(payload["tts_muted"])
            persist["tts_muted"] = self.core.tts_muted
        if "auto_greet" in payload:
            self.auto_greet = bool(payload["auto_greet"])
            persist["auto_greet"] = self.auto_greet
        if "vad_sensitivity" in payload:
            val = max(1.4, min(4.5, float(payload["vad_sensitivity"])))
            self.vad_sensitivity = val
            persist["vad_sensitivity"] = val
        if "vad_min_rms" in payload:
            val = max(150, min(1800, int(payload["vad_min_rms"])))
            self.vad_min_rms = val
            persist["vad_min_rms"] = val
        if "pomodoro_focus_minutes" in payload:
            val = max(1, min(180, int(payload["pomodoro_focus_minutes"])))
            self.core.POMODORO_FOCUS_MINUTES = val
            persist["pomodoro_focus_minutes"] = val
        if "pomodoro_break_minutes" in payload:
            val = max(1, min(60, int(payload["pomodoro_break_minutes"])))
            self.core.POMODORO_BREAK_MINUTES = val
            persist["pomodoro_break_minutes"] = val
        if "user_email" in payload and isinstance(payload["user_email"], str):
            self.core.USER_EMAIL = payload["user_email"].strip()
            self.core.EMAIL_CONTACTS["myself"] = self.core.USER_EMAIL
            persist["user_email"] = self.core.USER_EMAIL
        if "voice_mode" in payload and payload["voice_mode"] in ("manual", "standby", "continuous"):
            self.set_voice_mode(payload["voice_mode"])
        if "voice_guard" in payload and payload["voice_guard"] in ("smart", "wake_only", "open"):
            self.set_voice_guard(payload["voice_guard"])

        data = self.core.load_data()
        if persist:
            data.setdefault("settings", {}).update(persist)
        if isinstance(payload.get("app_paths"), dict):
            app_ov = data.setdefault("app_paths", {})
            for k, v in payload["app_paths"].items():
                if isinstance(k, str) and isinstance(v, str):
                    self.core.APP_PATHS[k] = v.strip()
                    app_ov[k] = v.strip()

        self.core.save_data(data)
        self.tts.refresh_properties()
        settings = self.get_settings()
        self.broadcast("settings", settings)
        self._notify_tray()
        return {"ok": True, "settings": settings}

    def get_launchpad_catalog(self) -> dict[str, Any]:
        seen_cities: set[str] = set()
        cities: list[dict[str, Any]] = []
        for key, (display, hrs, mins) in self.core.WORLD_CLOCK_CITIES.items():
            if display not in seen_cities:
                seen_cities.add(display)
                cities.append(
                    {
                        "key": key,
                        "name": display,
                        "offset_min": hrs * 60 + (mins if hrs >= 0 else -mins),
                    }
                )

        return {
            "windows_tools": [
                {"name": name, "trigger": entry[0][0], "target": entry[1]}
                for name, entry in self.core.WINDOWS_TOOLS.items()
            ],
            "user_folders": [
                {"name": name, "trigger": entry[0][0], "path": str(entry[1])}
                for name, entry in self.core.USER_FOLDERS.items()
            ],
            "websites": [
                {"name": name, "trigger": entry[0][0], "url": entry[1]}
                for name, entry in self.core.WEBSITES.items()
            ],
            "desktop_apps": [
                {
                    "key": key,
                    "name": key.replace("_", " ").title(),
                    "path": path,
                    "exists": bool(path and os.path.exists(path)),
                }
                for key, path in self.core.APP_PATHS.items()
            ],
            "closeable_apps": sorted(set(self.core.CLOSEABLE_APPS.keys())),
            "translate_languages": sorted(self.core.TRANSLATE_LANGUAGES.keys()),
            "world_cities": cities,
            "command_catalog": COMMAND_CATALOG,
        }

    def get_full_snapshot(self) -> dict[str, Any]:
        return {
            "assistant": {
                "name": self.core.ASSISTANT_NAME,
                "version": "2.1",
                "state": self.state,
                "detail": self.status_detail,
                "url": self.url,
                "port": self.port,
                "uptime_sec": round(time.time() - self.started_at, 1),
                "python_version": platform.python_version(),
                "platform": f"{platform.system()} {platform.release()}",
            },
            "surfaces": self.get_connected_surfaces(),
            "telemetry": self.latest_telemetry,
            "messages": list(self.messages),
            "logs": list(self.event_log),
            "filtered_history": list(self._filtered_history),
            "timers": self.get_timers(),
            "stopwatch": self.get_stopwatch_state(),
            "tasks": self.get_tasks(),
            "notes": self.get_notes(),
            "settings": self.get_settings(),
            "lan": self.get_lan_info(),
            "pending_confirmation": self._pending_confirm,
            "pending_followup": self._pending_followup,
            "catalog": self.get_launchpad_catalog(),
        }
