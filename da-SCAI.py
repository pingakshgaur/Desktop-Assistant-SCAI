"""Desktop Assistant SCAI.

A comprehensive Windows voice-controlled desktop assistant powered by speech
recognition, text-to-speech synthesis, browser control, native Windows APIs,
and GUI automation.
"""

from __future__ import annotations

import ast
import ctypes
import datetime
import json
import math
import operator
import os
import platform
import random
import re
import secrets
import shutil
import socket
import string
import subprocess
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

try:
    from winsound import SND_ASYNC, PlaySound
except ImportError:  # Non-Windows fallback for import/testing compatibility
    SND_ASYNC = 0
    PlaySound = None  # type: ignore[assignment]

import pyautogui
import pyttsx3
import speech_recognition as sr
import wikipedia

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Speech synthesis settings (Windows SAPI5 voices: 0 = David, 1 = Zira)
VOICE_INDEX = 1
DEFAULT_SPEECH_RATE = 135  # Words per minute (recommended range: 100-220)
MIN_SPEECH_RATE = 80
MAX_SPEECH_RATE = 240
SPEECH_RATE_STEP = 20
DEFAULT_SPEECH_VOLUME = 1.0  # Range: 0.0-1.0
RECOGNITION_LANGUAGE = "en-in"
ASSISTANT_NAME = "SCAI"
ASSISTANT_SPOKEN_NAME = "SKY"  # Windows SAPI5 pronounces "SKY" more clearly

# Paths for SFX assets, persisted data, notes, and screenshots
BASE_DIR = Path(__file__).resolve().parent
SFX_DIR = BASE_DIR / "SFX"
DATA_FILE = BASE_DIR / "scai_data.json"
NOTES_FILE = BASE_DIR / "scai_notes.txt"
SCREENSHOT_DIR = Path.home() / "Pictures" / "SCAI_Screenshots"

SFX_FILES: dict[str, Path] = {
    "system_ready": SFX_DIR / "system_ready.wav",
    "listening": SFX_DIR / "listening.wav",
    "recognizing": SFX_DIR / "recognizing.wav",
    "say_again": SFX_DIR / "say_again.wav",
    "wish_me": SFX_DIR / "wishme.wav",
    "exit": SFX_DIR / "exit.wav",
}

# Local application and directory paths (update these to match your system)
APP_PATHS: dict[str, str] = {
    "browser": r"C:\Path\To\Browser\browser.exe",
    "discord": r"C:\Path\To\Discord\Discord.exe",
    "brave": r"C:\Path\To\Brave\brave.exe",
    "chrome": r"C:\Path\To\Chrome\chrome.exe",
    "firefox": r"C:\Path\To\Mozilla Firefox\firefox.exe",
    "edge": r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "spotify": r"C:\Path\To\Spotify\Spotify.exe",
    "vscode": r"C:\Path\To\Microsoft VS Code\Code.exe",
    "vlc": r"C:\Program Files\VideoLAN\VLC\vlc.exe",
    "steam": r"C:\Program Files (x86)\Steam\steam.exe",
    "obs": r"C:\Program Files\obs-studio\bin\64bit\obs64.exe",
    "notion": r"C:\Path\To\Notion\Notion.exe",
    "slack": r"C:\Path\To\Slack\slack.exe",
    "zoom": r"C:\Path\To\Zoom\bin\Zoom.exe",
    "teams": r"C:\Path\To\Microsoft Teams\Teams.exe",
    "postman": r"C:\Path\To\Postman\Postman.exe",
    "movies_folder": r"C:\Path\To\Movies",
}

# Taskbar pinned shortcut positions (Win + <key>)
VSCODE_TASKBAR_KEY = "9"
WHATSAPP_TASKBAR_KEY = "2"

# Email automation settings (update coordinates for your screen resolution)
GMAIL_COMPOSE_COORDS = (185, 261)  # Calibrated for 1920x1080
USER_EMAIL = "me@gmail.com"
EMAIL_CONTACTS: dict[str, str] = {
    "dad": "dad@example.com",
    "mom": "mom@example.com",
    "myself": USER_EMAIL,
}

# WhatsApp Web contacts (include country code without '+' or spaces)
WHATSAPP_CONTACTS: dict[str, str] = {
    "dad": "910000000001",
    "mom": "910000000002",
    "myself": "910000000000",
}

# Number of sentences to read from Wikipedia summaries
WIKIPEDIA_SENTENCES = 3

# Default Pomodoro durations (in minutes)
POMODORO_FOCUS_MINUTES = 25
POMODORO_BREAK_MINUTES = 5

# Process names allowed to be closed via voice command
CLOSEABLE_APPS: dict[str, str] = {
    "chrome": "chrome.exe",
    "google chrome": "chrome.exe",
    "brave": "brave.exe",
    "edge": "msedge.exe",
    "firefox": "firefox.exe",
    "notepad": "notepad.exe",
    "calculator": "CalculatorApp.exe",
    "spotify": "Spotify.exe",
    "discord": "Discord.exe",
    "vs code": "Code.exe",
    "visual studio code": "Code.exe",
    "vlc": "vlc.exe",
    "paint": "mspaint.exe",
    "steam": "steam.exe",
    "slack": "slack.exe",
    "zoom": "Zoom.exe",
    "teams": "ms-teams.exe",
    "word": "WINWORD.EXE",
    "excel": "EXCEL.EXE",
    "powerpoint": "POWERPNT.EXE",
    "outlook": "OUTLOOK.EXE",
    "task manager": "Taskmgr.exe",
}

# Built-in Windows tools that launch without manual path configuration
WINDOWS_TOOLS: dict[str, tuple[tuple[str, ...], str, str]] = {
    "Notepad": (
        ("open notepad", "launch notepad", "start notepad"),
        "notepad.exe",
        "exe",
    ),
    "Command Prompt": (
        ("open command prompt", "open cmd", "launch cmd", "start command prompt"),
        "cmd.exe",
        "exe",
    ),
    "PowerShell": (
        ("open powershell", "launch powershell", "start powershell"),
        "powershell.exe",
        "exe",
    ),
    "Windows Terminal": (
        ("open terminal", "open windows terminal", "launch terminal"),
        "wt.exe",
        "exe",
    ),
    "File Explorer": (
        ("open file explorer", "open explorer", "open my computer", "open this pc"),
        "explorer.exe",
        "exe",
    ),
    "Task Manager": (
        ("open task manager", "launch task manager", "show task manager"),
        "taskmgr.exe",
        "exe",
    ),
    "Control Panel": (
        ("open control panel", "launch control panel"),
        "control.exe",
        "exe",
    ),
    "Paint": (("open paint", "open ms paint", "launch paint"), "mspaint.exe", "exe"),
    "Snipping Tool": (
        ("open snipping tool", "launch snipping tool"),
        "snippingtool.exe",
        "exe",
    ),
    "Device Manager": (
        ("open device manager", "launch device manager"),
        "devmgmt.msc",
        "shell",
    ),
    "Resource Monitor": (
        ("open resource monitor", "launch resource monitor"),
        "resmon.exe",
        "exe",
    ),
    "System Information": (
        ("open system information", "open msinfo"),
        "msinfo32.exe",
        "exe",
    ),
    "Services": (("open services", "open windows services"), "services.msc", "shell"),
    "Microsoft Store": (
        ("open microsoft store", "open windows store", "open app store"),
        "ms-windows-store:",
        "shell",
    ),
    "Word": (("open word", "open microsoft word", "launch word"), "winword", "shell"),
    "Excel": (
        ("open excel", "open microsoft excel", "launch excel"),
        "excel",
        "shell",
    ),
    "PowerPoint": (
        ("open powerpoint", "open microsoft powerpoint", "launch powerpoint"),
        "powerpnt",
        "shell",
    ),
    "Outlook": (
        ("open outlook", "open microsoft outlook", "launch outlook"),
        "outlook",
        "shell",
    ),
    "Network Settings": (
        ("open network settings", "open wifi settings", "open wi-fi settings"),
        "ms-settings:network-wifi",
        "shell",
    ),
    "Bluetooth Settings": (
        ("open bluetooth settings", "open bluetooth"),
        "ms-settings:bluetooth",
        "shell",
    ),
    "Display Settings": (
        ("open display settings", "open screen settings"),
        "ms-settings:display",
        "shell",
    ),
    "Sound Settings": (
        ("open sound settings", "open audio settings"),
        "ms-settings:sound",
        "shell",
    ),
    "Windows Update": (
        ("open windows update", "check for windows updates"),
        "ms-settings:windowsupdate",
        "shell",
    ),
    "Privacy Settings": (
        ("open privacy settings", "open microphone settings"),
        "ms-settings:privacy-microphone",
        "shell",
    ),
    "Storage Settings": (
        ("open storage settings",),
        "ms-settings:storagesense",
        "shell",
    ),
}

# Standard user directories resolved dynamically from the home folder
USER_FOLDERS: dict[str, tuple[tuple[str, ...], Path]] = {
    "Downloads": (
        ("open downloads", "open downloads folder"),
        Path.home() / "Downloads",
    ),
    "Documents": (
        ("open documents", "open documents folder"),
        Path.home() / "Documents",
    ),
    "Desktop": (("open desktop folder",), Path.home() / "Desktop"),
    "Pictures": (
        ("open pictures", "open pictures folder", "open photos folder"),
        Path.home() / "Pictures",
    ),
    "Music": (("open music folder",), Path.home() / "Music"),
    "Videos": (("open videos", "open videos folder"), Path.home() / "Videos"),
    "Screenshots": (
        ("open screenshots", "open screenshots folder"),
        SCREENSHOT_DIR,
    ),
}

# Direct website shortcuts: display name -> (trigger phrases, URL)
WEBSITES: dict[str, tuple[tuple[str, ...], str]] = {
    "YouTube": (
        ("open youtube", "open youtube.com", "open youtube dot com"),
        "https://www.youtube.com",
    ),
    "Google": (("open google", "open google.com"), "https://www.google.com"),
    "Gmail": (
        ("open gmail", "open google mail", "open g mail"),
        "https://mail.google.com",
    ),
    "Google Drive": (
        ("open drive", "open google drive"),
        "https://drive.google.com",
    ),
    "Google Docs": (
        ("open docs", "open google docs", "new google doc"),
        "https://docs.google.com",
    ),
    "Google Sheets": (
        ("open sheets", "open google sheets"),
        "https://sheets.google.com",
    ),
    "Google Slides": (
        ("open slides", "open google slides"),
        "https://slides.google.com",
    ),
    "Google Calendar": (
        ("open calendar", "open google calendar"),
        "https://calendar.google.com",
    ),
    "Google Meet": (("open meet", "open google meet"), "https://meet.google.com"),
    "Google Maps": (("open maps", "open google maps"), "https://maps.google.com"),
    "Google Photos": (
        ("open google photos", "open photos"),
        "https://photos.google.com",
    ),
    "Google Translate": (
        ("open translate", "open google translate"),
        "https://translate.google.com",
    ),
    "GitHub": (("open github", "open git hub"), "https://github.com"),
    "Stack Overflow": (
        ("open stack overflow", "open stackoverflow"),
        "https://stackoverflow.com",
    ),
    "ChatGPT": (("open chatgpt", "open chat gpt"), "https://chatgpt.com"),
    "Gemini": (("open gemini", "open google gemini"), "https://gemini.google.com"),
    "Claude": (("open claude",), "https://claude.ai"),
    "LeetCode": (("open leetcode", "open leet code"), "https://leetcode.com"),
    "Kaggle": (("open kaggle",), "https://www.kaggle.com"),
    "Hugging Face": (("open hugging face",), "https://huggingface.co"),
    "MDN Web Docs": (("open mdn", "open mdn docs"), "https://developer.mozilla.org"),
    "PyPI": (("open pypi",), "https://pypi.org"),
    "LinkedIn": (("open linkedin", "open linked in"), "https://www.linkedin.com"),
    "X": (("open twitter", "open x"), "https://x.com"),
    "Reddit": (("open reddit",), "https://www.reddit.com"),
    "Instagram": (("open instagram",), "https://www.instagram.com"),
    "Facebook": (("open facebook",), "https://www.facebook.com"),
    "Twitch": (("open twitch",), "https://www.twitch.tv"),
    "Pinterest": (("open pinterest",), "https://www.pinterest.com"),
    "Amazon": (
        ("open amazon", "amazon.in", "amazon dot in"),
        "https://www.amazon.in",
    ),
    "Flipkart": (("open flipkart",), "https://www.flipkart.com"),
    "Netflix": (("open netflix",), "https://www.netflix.com"),
    "Amazon Prime Video": (
        ("open prime video", "open amazon prime"),
        "https://www.primevideo.com",
    ),
    "Hotstar": (
        ("open hotstar", "open disney plus", "open jiohotstar"),
        "https://www.hotstar.com",
    ),
    "Crunchyroll": (("open crunchyroll",), "https://www.crunchyroll.com"),
    "Spotify Web": (("open spotify web",), "https://open.spotify.com"),
    "Wikipedia": (("open wikipedia",), "https://www.wikipedia.org"),
    "Hacker News": (("open hacker news",), "https://news.ycombinator.com"),
    "Google News": (("open google news",), "https://news.google.com"),
    "BBC News": (("open bbc", "open bbc news"), "https://www.bbc.com/news"),
    "Canva": (("open canva",), "https://www.canva.com"),
    "Figma": (("open figma",), "https://www.figma.com"),
    "Notion Web": (("open notion web",), "https://www.notion.so"),
    "Trello": (("open trello",), "https://trello.com"),
    "Excalidraw": (("open excalidraw",), "https://excalidraw.com"),
    "WhatsApp Web": (("open whatsapp web",), "https://web.whatsapp.com"),
    "Speedtest": (
        ("speed test", "internet speed test", "check internet speed", "test my speed"),
        "https://fast.com",
    ),
}

# YouTube channel shortcuts: display name -> (trigger phrases, URL)
YOUTUBE_CHANNELS: dict[str, tuple[tuple[str, ...], str]] = {
    "MrBeast": (
        ("mister beast", "mr beast"),
        "https://www.youtube.com/user/MrBeast6000",
    ),
    "CarryMinati": (
        ("carryminati", "minati"),
        "https://www.youtube.com/c/CarryMinati",
    ),
    "Ashish Chanchlani": (
        ("ashish chanchlani", "chanchlani"),
        "https://www.youtube.com/c/AshishChanchlaniVines",
    ),
}

# Spotify playlist shortcuts: trigger phrase -> (display name, URL)
SPOTIFY_PLAYLISTS: dict[str, tuple[str, str]] = {
    "playlist 1": (
        "Playlist 1",
        "https://open.spotify.com/playlist/LINK-TO-PLAYLIST-1",
    ),
    "playlist 2": (
        "Playlist 2",
        "https://open.spotify.com/playlist/LINK-TO-PLAYLIST-2",
    ),
    "playlist 3": (
        "Playlist 3",
        "https://open.spotify.com/playlist/LINK-TO-PLAYLIST-3",
    ),
}

# World clock city UTC offsets (hours, minutes) for reliable offline lookups
WORLD_CLOCK_CITIES: dict[str, tuple[str, int, int]] = {
    "utc": ("UTC", 0, 0),
    "gmt": ("GMT", 0, 0),
    "london": ("London", 0, 0),
    "paris": ("Paris", 1, 0),
    "berlin": ("Berlin", 1, 0),
    "amsterdam": ("Amsterdam", 1, 0),
    "madrid": ("Madrid", 1, 0),
    "rome": ("Rome", 1, 0),
    "cairo": ("Cairo", 2, 0),
    "moscow": ("Moscow", 3, 0),
    "riyadh": ("Riyadh", 3, 0),
    "dubai": ("Dubai", 4, 0),
    "karachi": ("Karachi", 5, 0),
    "delhi": ("New Delhi", 5, 30),
    "new delhi": ("New Delhi", 5, 30),
    "mumbai": ("Mumbai", 5, 30),
    "bangalore": ("Bengaluru", 5, 30),
    "bengaluru": ("Bengaluru", 5, 30),
    "india": ("India", 5, 30),
    "kolkata": ("Kolkata", 5, 30),
    "bangkok": ("Bangkok", 7, 0),
    "singapore": ("Singapore", 8, 0),
    "hong kong": ("Hong Kong", 8, 0),
    "beijing": ("Beijing", 8, 0),
    "shanghai": ("Shanghai", 8, 0),
    "tokyo": ("Tokyo", 9, 0),
    "seoul": ("Seoul", 9, 0),
    "sydney": ("Sydney", 10, 0),
    "melbourne": ("Melbourne", 10, 0),
    "auckland": ("Auckland", 12, 0),
    "new york": ("New York", -5, 0),
    "toronto": ("Toronto", -5, 0),
    "washington": ("Washington D.C.", -5, 0),
    "miami": ("Miami", -5, 0),
    "chicago": ("Chicago", -6, 0),
    "dallas": ("Dallas", -6, 0),
    "denver": ("Denver", -7, 0),
    "los angeles": ("Los Angeles", -8, 0),
    "san francisco": ("San Francisco", -8, 0),
    "seattle": ("Seattle", -8, 0),
    "vancouver": ("Vancouver", -8, 0),
    "sao paulo": ("Sao Paulo", -3, 0),
}

# Language codes for Google Translate quick links
TRANSLATE_LANGUAGES: dict[str, str] = {
    "hindi": "hi",
    "spanish": "es",
    "french": "fr",
    "german": "de",
    "japanese": "ja",
    "korean": "ko",
    "chinese": "zh-CN",
    "italian": "it",
    "portuguese": "pt",
    "russian": "ru",
    "arabic": "ar",
    "english": "en",
    "tamil": "ta",
    "telugu": "te",
    "bengali": "bn",
    "marathi": "mr",
    "gujarati": "gu",
    "punjabi": "pa",
    "dutch": "nl",
    "turkish": "tr",
}

# Curated offline entertainment content
JOKES: tuple[str, ...] = (
    "Why do programmers prefer dark mode? Because light attracts bugs.",
    "Why did the developer go broke? Because they used up all their cache.",
    "A SQL query walks into a bar, walks up to two tables, and asks: Can I join you?",
    "There are 10 types of people in the world: those who understand binary, and those who do not.",
    "Why do Java developers wear glasses? Because they cannot C sharp.",
    "How many programmers does it take to change a light bulb? None, that is a hardware problem.",
    "Why was the computer cold? It left its Windows open.",
    "What is a programmer's favorite hangout place? Foo Bar.",
    "Why did the Python programmer fail to cross the road? Indentation error.",
    "Debugging: being the detective in a crime movie where you are also the culprit.",
)

QUOTES: tuple[str, ...] = (
    "Simplicity is the soul of efficiency. — Austin Freeman",
    "First, solve the problem. Then, write the code. — John Johnson",
    "The best way to predict the future is to invent it. — Alan Kay",
    "Discipline is choosing between what you want now and what you want most. — Abraham Lincoln",
    "Small daily improvements over time lead to remarkable results.",
    "Action is the foundational key to all success. — Pablo Picasso",
    "Focus on being productive instead of busy. — Tim Ferriss",
    "Quality is not an act, it is a habit. — Aristotle",
    "Do something today that your future self will thank you for.",
    "Well done is better than well said. — Benjamin Franklin",
)

FUN_FACTS: tuple[str, ...] = (
    "Honey never spoils. Archaeologists have found edible honey in ancient Egyptian tombs over 3,000 years old.",
    "The first computer bug was an actual moth found stuck in a Harvard Mark II relay in 1947.",
    "A day on Venus is longer than a year on Venus.",
    "Octopuses have three hearts, nine brains, and blue blood.",
    "Python is named after the British comedy group Monty Python, not the snake.",
    "The Apollo 11 guidance computer had less processing power than a modern USB-C charger.",
    "Bananas are botanically berries, while strawberries are not.",
    "Sound travels roughly four times faster through water than through air.",
    "The Eiffel Tower grows up to 15 centimeters taller during hot summer days due to thermal expansion.",
    "Over 90 percent of the world's data has been generated in the last few years.",
)

# ---------------------------------------------------------------------------
# Voice Command Trigger Phrases
# ---------------------------------------------------------------------------

HOW_ARE_YOU_PHRASES = (
    "hey how are you",
    "how are you",
    "hello",
    "hi",
    "hey scai",
    "hey sky",
    "how's it going",
    "how is it going",
    "what's up",
    "whats up",
    "how do you do",
    "how have you been",
    "how are you doing",
    "how are you feeling",
    "how are you today",
    "how are you doing today",
)

YOUR_DAY_PHRASES = (
    "how is your day",
    "how is your day going",
    "how is your day been",
    "how has your day been",
    "how has your day gone",
    "how has your day been going",
    "how is your day so far",
    "how has your day been so far",
)

IDENTITY_PHRASES = (
    "who are you",
    "what is your name",
    "what's your name",
    "introduce yourself",
    "tell me about yourself",
)

CAPABILITIES_PHRASES = (
    "what can you do",
    "what are your capabilities",
    "what are your functions",
    "what are your features",
    "what stuff can you do",
    "what stuff can you help me with",
    "what stuff can you assist me with",
    "what stuff can you do for me",
    "what all can you do",
    "what all can you help me with",
    "what all can you assist me with",
    "what all can you do for me",
    "help me",
    "i need help",
    "list commands",
    "show commands",
    "command list",
)

THANK_YOU_PHRASES = (
    "thank you",
    "thanks",
    "thankyou",
    "thanks a lot",
    "thank you so much",
    "thanks a lot for your help",
    "thank you so much for your help",
    "thanks a lot for helping me",
    "thank you so much for helping me",
    "thank you very much",
    "thanks very much",
    "good job",
    "well done",
)

REPEAT_PHRASES = (
    "repeat that",
    "say that again",
    "what did you say",
    "repeat last response",
)

JOKE_PHRASES = (
    "tell me a joke",
    "tell a joke",
    "say a joke",
    "make me laugh",
    "another joke",
)

QUOTE_PHRASES = (
    "motivate me",
    "give me a quote",
    "tell me a quote",
    "quote of the day",
    "motivational quote",
    "inspire me",
)

FACT_PHRASES = (
    "tell me a fact",
    "random fact",
    "fun fact",
    "did you know",
    "interesting fact",
)

COIN_FLIP_PHRASES = ("flip a coin", "toss a coin", "heads or tails")

DICE_ROLL_PHRASES = ("roll a dice", "roll a die", "roll dice", "roll two dice")

RANDOM_NUMBER_PHRASES = (
    "random number",
    "pick a number",
    "generate a number",
    "choose a number",
)

RPS_PHRASES = ("rock paper scissors", "play rock paper scissors")

DAILY_BRIEFING_PHRASES = (
    "daily briefing",
    "morning briefing",
    "give me a briefing",
    "status report",
    "jarvis report",
    "system briefing",
)

SEND_EMAIL_PHRASES = (
    "send email",
    "send an email",
    "send me an email",
    "email to",
    "email me",
    "can you send an email",
    "could you send an email",
    "can you send me an email",
    "could you send me an email",
    "send an email to someone",
)

SEND_WHATSAPP_PHRASES = (
    "send whatsapp",
    "send a whatsapp",
    "whatsapp message",
    "message on whatsapp",
)

MOVIE_PHRASES = (
    "watch movie",
    "watch a movie",
    "i want to watch a movie",
    "i want to watch movie",
    "can we watch a movie",
    "could we watch a movie",
    "let's watch a movie",
    "let's watch movie",
    "play a movie",
)

WEATHER_PHRASES = (
    "weather",
    "weather report",
    "weather reports",
    "weather forecast",
    "tell me the weather",
    "what is the weather",
    "how is the weather",
)

TIME_PHRASES = (
    "the time",
    "current time",
    "tell me the time",
    "what is the time",
    "what's the time",
    "can you tell me the time",
    "could you tell me the time",
    "do you know the time",
    "do you have the time",
)

DATE_PHRASES = (
    "what is the date",
    "what's the date",
    "today's date",
    "todays date",
    "tell me the date",
    "what day is it",
    "what day is today",
    "which day is today",
    "what month is it",
    "what year is it",
)

CALCULATOR_APP_PHRASES = (
    "open calculator",
    "start calculator",
    "launch calculator",
    "can you open calculator",
    "could you open calculator",
)

SEARCH_PHRASES = (
    "search online",
    "search for",
    "search something",
    "google",
    "look up",
    "look for",
    "look something",
    "can you search",
    "could you please search",
    "can you google",
    "could you google",
    "please search for",
)

LOCATION_PHRASES = (
    "where is",
    "location of",
    "locate",
    "find location of",
    "find the location of",
    "find where is",
    "find where's",
    "where's",
    "can you locate",
    "could you please locate",
)

DIRECTIONS_PHRASES = (
    "directions to",
    "how to get to",
    "route to",
    "navigate to",
    "take me to",
)

WIKIPEDIA_PHRASES = (
    "wikipedia",
    "tell me about",
    "who is",
    "information on",
    "info on",
    "details on",
    "what is",
    "could you tell me about",
    "can you tell me about",
    "could you please tell me about",
    "can you please tell me about",
)

CHANGE_VOICE_PHRASES = (
    "change your voice",
    "change voice",
    "switch voice",
    "change to another voice",
    "switch to another voice",
    "change your tone",
    "change tone",
    "switch tone",
    "male voice",
    "female voice",
)

VSCODE_PHRASES = (
    "open vs code",
    "open visual studio code",
    "start vs code",
    "start visual studio code",
    "launch vs code",
    "launch visual studio code",
    "run vs code",
    "run visual studio code",
)

TEMP_FILES_PHRASES = (
    "delete temporary files",
    "delete temp files",
    "clear temporary files",
    "clear temp files",
    "remove temporary files",
    "remove temp files",
    "delete all temporary files",
    "delete all temp files",
    "clear all temporary files",
    "clear all temp files",
    "clean temporary files",
    "clean temp files",
)

RECYCLE_BIN_PHRASES = (
    "empty recycle bin",
    "clear recycle bin",
    "delete recycle bin",
    "empty the recycle bin",
    "clear the recycle bin",
    "delete the recycle bin",
    "empty my recycle bin",
    "clear my recycle bin",
    "delete my recycle bin",
)

STANDBY_PHRASES = (
    "standby mode",
    "go on standby",
    "enter standby",
    "wait for wake word",
    "mute yourself",
)

WAKE_UP_PHRASES = (
    "wake up",
    "hey scai",
    "hey sky",
    "scai",
    "sky",
    "come back",
    "i am back",
    "i'm back",
)

SLEEP_PHRASES = (
    "sleep",
    "go away",
    "don't disturb",
    "rest",
    "nap",
    "pause listening",
    "wait for sometime",
    "wait for some time",
    "wait for a while",
    "keep quiet",
    "be quiet",
    "hold on",
    "just wait",
)

EXIT_PHRASES = (
    "exit",
    "quit",
    "terminate",
    "close assistant",
    "close scai",
    "close sky",
    "close yourself",
    "stop assistant",
    "stop scai",
    "stop sky",
    "stop listening",
    "shut down assistant",
    "shutdown assistant",
    "discontinue",
    "abort",
    "hang up",
    "goodbye",
    "bye",
    "see you later",
    "see ya later",
    "see you",
    "see ya",
    "good night scai",
    "good night sky",
)

# Filler phrases stripped before issuing web, location, or Wikipedia queries
GOOGLE_FILLER_PHRASES = (
    "could you please",
    "please look for",
    "search google for",
    "search on google for",
    "search for",
    "search that",
    "search on",
    "on google",
    "location of",
    "look for",
    "could you",
    "would you",
    "can you",
    "will you",
    "google",
    "for",
)

YOUTUBE_FILLER_PHRASES = (
    "could you please",
    "please look for",
    "search youtube for",
    "search on youtube for",
    "search for",
    "search that",
    "search on",
    "on youtube",
    "look for",
    "could you",
    "would you",
    "can you",
    "will you",
    "youtube",
    "play",
    "for",
)

LOCATION_FILLER_PHRASES = (
    "could you find the location of",
    "can you find the location of",
    "could you find location of",
    "can you find location of",
    "could you please locate",
    "find the location of",
    "find location of",
    "can you locate",
    "find where is",
    "find where's",
    "location of",
    "where is",
    "where's",
    "locate",
)

WIKIPEDIA_FILLER_PHRASES = (
    "could you please tell me about",
    "can you please tell me about",
    "could you tell me about",
    "can you tell me about",
    "could you look please",
    "search wikipedia for",
    "search wikipedia",
    "could you please",
    "please look for",
    "wikipedia about",
    "information on",
    "tell me about",
    "search that",
    "search for",
    "details on",
    "search on",
    "wikipedia",
    "look for",
    "where is",
    "what is",
    "info on",
    "who is",
)

# ---------------------------------------------------------------------------
# Runtime State & Voice Engine Initialization
# ---------------------------------------------------------------------------

tts_lock = threading.Lock()
active_timers: list[threading.Timer] = []
command_history: list[str] = []
last_spoken_response = ""
stopwatch_start: float | None = None

engine: Any = None
voices: list[Any] = []
current_voice_index = VOICE_INDEX
current_speech_rate = DEFAULT_SPEECH_RATE
current_speech_volume = DEFAULT_SPEECH_VOLUME


def init_tts_engine() -> None:
    """Initialize and configure the Windows SAPI5 text-to-speech engine."""
    global engine, voices, current_voice_index

    engine = pyttsx3.init("sapi5")
    voices = engine.getProperty("voices") or []
    current_voice_index = VOICE_INDEX
    if voices and 0 <= current_voice_index < len(voices):
        engine.setProperty("voice", voices[current_voice_index].id)
    engine.setProperty("rate", current_speech_rate)
    engine.setProperty("volume", current_speech_volume)


# ---------------------------------------------------------------------------
# Core Utility Functions
# ---------------------------------------------------------------------------


def play_sfx(name: str) -> None:
    """Play a configured sound effect asynchronously if available."""
    if PlaySound is None:
        return
    sfx_path = SFX_FILES.get(name)
    if sfx_path and sfx_path.is_file():
        PlaySound(str(sfx_path), SND_ASYNC)


def speak(text: str) -> None:
    """Convert text to speech thread-safely and play it synchronously."""
    global last_spoken_response

    last_spoken_response = text
    if engine is None:
        return
    with tts_lock:
        engine.say(text)
        engine.runAndWait()


def respond(message: str, spoken_text: str | None = None) -> None:
    """Print a response to the console and speak it aloud."""
    print(message)
    speak(spoken_text if spoken_text is not None else message)


def matches_any(query: str, phrases: tuple[str, ...]) -> bool:
    """Return True if any trigger phrase matches on word boundaries in query."""
    return any(re.search(rf"\b{re.escape(phrase)}\b", query) for phrase in phrases)


def find_longest_match(
    query: str, mapping: dict[str, tuple[tuple[str, ...], ...]]
) -> tuple[str, tuple[Any, ...]] | None:
    """Return the entry whose matching trigger phrase is longest."""
    best_len = -1
    best_match: tuple[str, tuple[Any, ...]] | None = None
    for name, entry in mapping.items():
        triggers = entry[0]
        for phrase in triggers:
            if len(phrase) > best_len and re.search(rf"\b{re.escape(phrase)}\b", query):
                best_len = len(phrase)
                best_match = (name, entry)
    return best_match


def clean_query(query: str, filler_phrases: tuple[str, ...]) -> str:
    """Remove filler phrases from a voice query and normalize whitespace."""
    cleaned = query
    for phrase in sorted(filler_phrases, key=len, reverse=True):
        cleaned = re.sub(rf"\b{re.escape(phrase)}\b", " ", cleaned)
    return " ".join(cleaned.split())


def confirm_action(prompt_text: str) -> bool:
    """Ask the user for explicit voice confirmation before a sensitive action."""
    respond(f"{prompt_text} Say yes to confirm.")
    reply = take_command().lower()
    return matches_any(reply, ("yes", "confirm", "sure", "proceed", "do it"))


def launch_path(path_key: str, display_name: str) -> None:
    """Open a configured local executable or folder if it exists."""
    target_path = APP_PATHS.get(path_key, "")
    if not target_path or not os.path.exists(target_path):
        respond(
            f"Unable to open {display_name}. Please configure its path in APP_PATHS."
        )
        return
    os.startfile(target_path)
    respond(f"Opening {display_name}...")


def run_powershell(command: str, timeout: int = 8) -> str:
    """Execute a short PowerShell command on Windows and return stdout."""
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return completed.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def load_data() -> dict[str, Any]:
    """Load persistent assistant state (tasks, preferences) from JSON."""
    if not DATA_FILE.is_file():
        return {"tasks": []}
    try:
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"tasks": []}


def save_data(data: dict[str, Any]) -> None:
    """Persist assistant state to JSON."""
    try:
        DATA_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError:
        respond("Unable to save assistant data to disk.")


def parse_duration_seconds(text: str) -> int | None:
    """Parse a spoken duration such as '2 minutes 30 seconds' into seconds."""
    total_seconds = 0
    matched = False

    for amount_str, unit in re.findall(
        r"(\d+)\s*(hours?|hrs?|minutes?|mins?|seconds?|secs?)", text
    ):
        amount = int(amount_str)
        matched = True
        if unit.startswith(("hour", "hr")):
            total_seconds += amount * 3600
        elif unit.startswith("min"):
            total_seconds += amount * 60
        else:
            total_seconds += amount

    if matched and total_seconds > 0:
        return total_seconds

    bare_number = re.search(r"\b(\d+)\b", text)
    if bare_number:
        value = int(bare_number.group(1))
        return value if value > 0 else None
    return None


def format_duration(seconds: int) -> str:
    """Format a duration in seconds into a readable spoken string."""
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    parts: list[str] = []
    if hours:
        parts.append(f"{hours} {'hour' if hours == 1 else 'hours'}")
    if minutes:
        parts.append(f"{minutes} {'minute' if minutes == 1 else 'minutes'}")
    if secs or not parts:
        parts.append(f"{secs} {'second' if secs == 1 else 'seconds'}")
    return " and ".join(parts)


def schedule_background_alert(delay_seconds: int, message: str) -> None:
    """Schedule a non-blocking spoken notification after delay_seconds."""

    def _notify() -> None:
        play_sfx("wish_me")
        respond(f"\n[Alert] {message}", message)

    timer = threading.Timer(delay_seconds, _notify)
    timer.daemon = True
    timer.start()
    active_timers.append(timer)


def cancel_all_timers() -> None:
    """Cancel any pending background timers on shutdown."""
    for timer in active_timers:
        timer.cancel()
    active_timers.clear()


# ---------------------------------------------------------------------------
# Speech Input & Greeting
# ---------------------------------------------------------------------------


def wish_user() -> None:
    """Greet the user based on the current time of day."""
    hour = datetime.datetime.now().hour
    if hour < 12:
        greeting = "Good morning"
    elif hour <= 16:
        greeting = "Good afternoon"
    else:
        greeting = "Good evening"

    print(f"\n{greeting}.")
    print(f"I am {ASSISTANT_NAME}, your desktop assistant. How may I assist you?")
    speak(
        f"{greeting}. I am {ASSISTANT_SPOKEN_NAME}, your desktop assistant. "
        "How may I assist you?"
    )


def take_command(silent: bool = False) -> str:
    """Capture microphone audio and return the recognized speech as text."""
    recognizer = sr.Recognizer()

    with sr.Microphone() as source:
        if not silent:
            print("\nListening...")
            speak("Listening")
            play_sfx("listening")

        recognizer.pause_threshold = 0.8
        recognizer.energy_threshold = 290
        recognizer.phrase_threshold = 0.3
        recognizer.adjust_for_ambient_noise(source)
        audio = recognizer.listen(source)

    try:
        if not silent:
            print("Recognizing...\n")
            speak("Recognizing")
            play_sfx("recognizing")
        query = recognizer.recognize_google(audio, language=RECOGNITION_LANGUAGE)
        if not silent:
            print(f"User: {query}\n")
        return query
    except sr.UnknownValueError:
        if not silent:
            print("I did not catch that. Please say it again.")
            speak("I did not catch that. Please say it again.")
            play_sfx("say_again")
        return ""
    except sr.RequestError:
        if not silent:
            respond(
                "Speech recognition service is unavailable. "
                "Check your internet connection."
            )
            play_sfx("say_again")
        return ""


# ---------------------------------------------------------------------------
# Offline Math & Unit Conversion Engines
# ---------------------------------------------------------------------------

_SAFE_BINARY_OPS: dict[type[ast.operator], Any] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_SAFE_UNARY_OPS: dict[type[ast.unaryop], Any] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_SAFE_MATH_FUNCS: dict[str, Any] = {
    "sqrt": math.sqrt,
    "abs": abs,
    "round": round,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log10,
    "ln": math.log,
}

_SAFE_MATH_CONSTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
}


def _eval_ast_node(node: ast.AST) -> float:
    """Safely evaluate a parsed mathematical AST node."""
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name) and node.id in _SAFE_MATH_CONSTS:
        return _SAFE_MATH_CONSTS[node.id]
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARY_OPS:
        return _SAFE_UNARY_OPS[type(node.op)](_eval_ast_node(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BINARY_OPS:
        left = _eval_ast_node(node.left)
        right = _eval_ast_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("Exponent too large.")
        return _SAFE_BINARY_OPS[type(node.op)](left, right)
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in _SAFE_MATH_FUNCS
        and len(node.args) == 1
    ):
        arg_val = _eval_ast_node(node.args[0])
        return float(_SAFE_MATH_FUNCS[node.func.id](arg_val))
    raise ValueError("Unsupported mathematical expression.")


def evaluate_spoken_math(query: str) -> float | None:
    """Parse and safely evaluate a spoken arithmetic expression."""
    expr = query.lower()
    for prefix in (
        "calculate",
        "compute",
        "evaluate",
        "solve",
        "what is",
        "what's",
        "how much is",
    ):
        expr = re.sub(rf"\b{re.escape(prefix)}\b", " ", expr)

    # Convert common spoken mathematical phrases into symbols
    expr = re.sub(
        r"(\d+(?:\.\d+)?)\s*percent\s+of\s+(\d+(?:\.\d+)?)",
        r"(\1 / 100) * \2",
        expr,
    )
    expr = re.sub(r"square root of\s+([0-9.]+)", r"sqrt(\1)", expr)
    expr = re.sub(r"(\d+(?:\.\d+)?)\s+squared\b", r"(\1 ** 2)", expr)
    expr = re.sub(r"(\d+(?:\.\d+)?)\s+cubed\b", r"(\1 ** 3)", expr)

    replacements = (
        ("multiplied by", "*"),
        ("divided by", "/"),
        ("to the power of", "**"),
        ("raised to", "**"),
        ("power of", "**"),
        ("plus", "+"),
        ("minus", "-"),
        ("times", "*"),
        ("into", "*"),
        ("over", "/"),
        ("modulo", "%"),
        ("mod", "%"),
        ("x", "*"),
        ("^", "**"),
    )
    for phrase, symbol in replacements:
        if phrase.isalpha() or " " in phrase:
            expr = re.sub(rf"\b{re.escape(phrase)}\b", f" {symbol} ", expr)
        else:
            expr = expr.replace(phrase, f" {symbol} ")

    expr = " ".join(expr.split())
    if not expr or not re.search(r"\d", expr):
        return None
    if not re.fullmatch(r"[0-9a-zA-Z_+\-*/%().\s]+", expr):
        return None

    try:
        parsed = ast.parse(expr, mode="eval")
        return _eval_ast_node(parsed)
    except (SyntaxError, ValueError, ZeroDivisionError, OverflowError):
        return None


_UNIT_GROUPS: dict[str, dict[str, float]] = {
    "length": {
        "mm": 0.001,
        "millimeter": 0.001,
        "millimeters": 0.001,
        "cm": 0.01,
        "centimeter": 0.01,
        "centimeters": 0.01,
        "m": 1.0,
        "meter": 1.0,
        "meters": 1.0,
        "km": 1000.0,
        "kilometer": 1000.0,
        "kilometers": 1000.0,
        "in": 0.0254,
        "inch": 0.0254,
        "inches": 0.0254,
        "ft": 0.3048,
        "foot": 0.3048,
        "feet": 0.3048,
        "yd": 0.9144,
        "yard": 0.9144,
        "yards": 0.9144,
        "mi": 1609.344,
        "mile": 1609.344,
        "miles": 1609.344,
    },
    "weight": {
        "mg": 0.001,
        "milligram": 0.001,
        "milligrams": 0.001,
        "g": 1.0,
        "gram": 1.0,
        "grams": 1.0,
        "kg": 1000.0,
        "kilogram": 1000.0,
        "kilograms": 1000.0,
        "oz": 28.349523125,
        "ounce": 28.349523125,
        "ounces": 28.349523125,
        "lb": 453.59237,
        "lbs": 453.59237,
        "pound": 453.59237,
        "pounds": 453.59237,
        "ton": 1_000_000.0,
        "tons": 1_000_000.0,
    },
    "data": {
        "b": 1.0,
        "byte": 1.0,
        "bytes": 1.0,
        "kb": 1024.0,
        "kilobyte": 1024.0,
        "kilobytes": 1024.0,
        "mb": 1024.0**2,
        "megabyte": 1024.0**2,
        "megabytes": 1024.0**2,
        "gb": 1024.0**3,
        "gigabyte": 1024.0**3,
        "gigabytes": 1024.0**3,
        "tb": 1024.0**4,
        "terabyte": 1024.0**4,
        "terabytes": 1024.0**4,
    },
    "speed": {
        "mps": 1.0,
        "kph": 1000.0 / 3600.0,
        "kmph": 1000.0 / 3600.0,
        "mph": 1609.344 / 3600.0,
        "knot": 0.514444,
        "knots": 0.514444,
    },
}

_TEMP_ALIASES: dict[str, str] = {
    "c": "celsius",
    "celsius": "celsius",
    "centigrade": "celsius",
    "f": "fahrenheit",
    "fahrenheit": "fahrenheit",
    "k": "kelvin",
    "kelvin": "kelvin",
}


def convert_units(value: float, from_unit: str, to_unit: str) -> float | None:
    """Convert a numeric value between compatible temperature or metric/imperial units."""
    src = from_unit.lower().strip()
    dst = to_unit.lower().strip()

    if src in _TEMP_ALIASES and dst in _TEMP_ALIASES:
        src_t = _TEMP_ALIASES[src]
        dst_t = _TEMP_ALIASES[dst]
        if src_t == dst_t:
            return value
        # Normalize to Celsius first
        if src_t == "fahrenheit":
            celsius = (value - 32.0) * 5.0 / 9.0
        elif src_t == "kelvin":
            celsius = value - 273.15
        else:
            celsius = value
        # Convert from Celsius to target
        if dst_t == "fahrenheit":
            return (celsius * 9.0 / 5.0) + 32.0
        if dst_t == "kelvin":
            return celsius + 273.15
        return celsius

    for group in _UNIT_GROUPS.values():
        if src in group and dst in group:
            base_value = value * group[src]
            return base_value / group[dst]

    return None


def handle_unit_conversion(query: str) -> bool:
    """Parse and respond to a spoken unit conversion query. Returns True if handled."""
    match = re.search(
        r"convert\s+(-?\d+(?:\.\d+)?)\s+([a-zA-Z]+)\s+(?:to|into|in)\s+([a-zA-Z]+)",
        query,
    )
    if not match:
        return False

    value = float(match.group(1))
    from_unit = match.group(2)
    to_unit = match.group(3)
    result = convert_units(value, from_unit, to_unit)
    if result is None:
        respond(f"I cannot convert from {from_unit} to {to_unit}.")
        return True

    formatted_val = f"{value:g}"
    formatted_res = f"{result:.2f}".rstrip("0").rstrip(".")
    respond(f"{formatted_val} {from_unit} is equal to {formatted_res} {to_unit}.")
    return True


# ---------------------------------------------------------------------------
# Time, Date, Timers, Stopwatch & Reminders
# ---------------------------------------------------------------------------


def handle_world_clock(query: str) -> bool:
    """Check if query asks for the time in a known world city and announce it."""
    if "time in" not in query:
        return False

    for city_key, (display_name, offset_h, offset_m) in sorted(
        WORLD_CLOCK_CITIES.items(), key=lambda item: len(item[0]), reverse=True
    ):
        if re.search(rf"\b{re.escape(city_key)}\b", query):
            offset = datetime.timedelta(hours=offset_h, minutes=offset_m)
            tz = datetime.timezone(offset)
            utc_tz = getattr(datetime, "UTC", datetime.timezone(datetime.timedelta(0)))
            city_now = datetime.datetime.now(utc_tz).astimezone(tz)
            respond(
                f"The current time in {display_name} is {city_now:%I:%M %p} "
                f"(UTC{offset_h:+d}:{abs(offset_m):02d}).",
                f"The current time in {display_name} is {city_now:%I:%M %p}.",
            )
            return True

    respond("That city is not in my world clock directory.")
    return True


def handle_timer(query: str) -> None:
    """Start a background countdown timer for a spoken duration."""
    seconds = parse_duration_seconds(query)
    if seconds is None:
        respond("How long should I set the timer for?")
        follow_up = take_command().lower()
        seconds = parse_duration_seconds(follow_up)

    if seconds is None:
        respond("Could not determine the timer duration.")
        return

    readable = format_duration(seconds)
    respond(f"Timer set for {readable}.")
    schedule_background_alert(seconds, f"Your {readable} timer is up.")


def handle_reminder(query: str) -> None:
    """Schedule a background voice reminder after a specified delay."""
    delay_seconds = parse_duration_seconds(query)
    if delay_seconds is None:
        respond("In how many minutes or seconds should I remind you?")
        delay_seconds = parse_duration_seconds(take_command().lower())

    if delay_seconds is None:
        respond("Could not determine the reminder time.")
        return

    task_match = re.search(r"\bto\s+(.+)$", query)
    reminder_text = task_match.group(1).strip() if task_match else ""
    if not reminder_text:
        respond("What should I remind you about?")
        reminder_text = take_command().strip()
    if not reminder_text:
        return

    readable = format_duration(delay_seconds)
    respond(f"Reminder set: I will remind you to {reminder_text} in {readable}.")
    schedule_background_alert(delay_seconds, f"Reminder: {reminder_text}.")


def handle_stopwatch(query: str) -> None:
    """Start, check, or stop the built-in stopwatch."""
    global stopwatch_start

    if matches_any(query, ("start stopwatch", "begin stopwatch")):
        stopwatch_start = time.monotonic()
        respond("Stopwatch started.")
    elif matches_any(query, ("stop stopwatch", "end stopwatch", "reset stopwatch")):
        if stopwatch_start is None:
            respond("The stopwatch is not currently running.")
            return
        elapsed = time.monotonic() - stopwatch_start
        stopwatch_start = None
        respond(f"Stopwatch stopped at {elapsed:.2f} seconds.")
    else:
        if stopwatch_start is None:
            respond("The stopwatch is not currently running.")
            return
        elapsed = time.monotonic() - stopwatch_start
        respond(f"Elapsed time is {elapsed:.2f} seconds.")


# ---------------------------------------------------------------------------
# Notes, To-Do List, Clipboard & Password Generator
# ---------------------------------------------------------------------------


def handle_take_note(query: str) -> None:
    """Append a timestamped voice note to NOTES_FILE."""
    note_text = re.sub(
        r"^.*?\b(?:take a note|write a note|save a note|note down|make a note)\b",
        "",
        query,
    ).strip()
    if not note_text:
        respond("What would you like me to note down?")
        note_text = take_command().strip()
    if not note_text:
        return

    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    try:
        with NOTES_FILE.open("a", encoding="utf-8") as file:
            file.write(f"[{timestamp}] {note_text}\n")
        respond("Note saved.")
    except OSError:
        respond("Unable to write to the notes file.")


def handle_read_notes() -> None:
    """Read saved notes aloud from NOTES_FILE."""
    if not NOTES_FILE.is_file():
        respond("You do not have any saved notes yet.")
        return

    content = NOTES_FILE.read_text(encoding="utf-8").strip()
    if not content:
        respond("Your notes file is empty.")
        return

    lines = content.splitlines()
    respond(f"You have {len(lines)} saved notes.")
    for line in lines[-5:]:
        respond(line)


def handle_clear_notes() -> None:
    """Clear all saved notes after user confirmation."""
    if not NOTES_FILE.is_file():
        respond("There are no notes to clear.")
        return
    if confirm_action("Are you sure you want to clear all saved notes?"):
        NOTES_FILE.write_text("", encoding="utf-8")
        respond("All notes have been cleared.")
    else:
        respond("Action cancelled.")


def handle_add_task(query: str) -> None:
    """Add a task to the persistent to-do list."""
    task_text = re.sub(
        r"^.*?\b(?:add task|add to my to do list|add to do|new task)\b",
        "",
        query,
    ).strip()
    if not task_text:
        respond("What task would you like to add?")
        task_text = take_command().strip()
    if not task_text:
        return

    data = load_data()
    tasks: list[str] = data.setdefault("tasks", [])
    tasks.append(task_text)
    save_data(data)
    respond(f"Added task: {task_text}.")


def handle_list_tasks() -> None:
    """List all pending tasks in the persistent to-do list."""
    tasks: list[str] = load_data().get("tasks", [])
    if not tasks:
        respond("Your to-do list is currently empty.")
        return

    respond(f"You have {len(tasks)} pending tasks.")
    for index, task in enumerate(tasks, start=1):
        respond(f"Task {index}: {task}")


def handle_complete_task(query: str) -> None:
    """Remove a completed task by number or keyword."""
    data = load_data()
    tasks: list[str] = data.get("tasks", [])
    if not tasks:
        respond("Your to-do list is empty.")
        return

    num_match = re.search(r"\b(\d+)\b", query)
    if num_match:
        idx = int(num_match.group(1)) - 1
        if 0 <= idx < len(tasks):
            removed = tasks.pop(idx)
            save_data(data)
            respond(f"Completed and removed task: {removed}.")
            return
        respond(f"Task number {idx + 1} does not exist.")
        return

    respond("Which task number should I mark as completed?")
    reply = take_command().lower()
    num_match = re.search(r"\b(\d+)\b", reply)
    if num_match:
        idx = int(num_match.group(1)) - 1
        if 0 <= idx < len(tasks):
            removed = tasks.pop(idx)
            save_data(data)
            respond(f"Completed and removed task: {removed}.")
            return
    respond("Could not find the specified task.")


def handle_clear_tasks() -> None:
    """Clear the entire to-do list after confirmation."""
    if confirm_action("Are you sure you want to clear all tasks?"):
        data = load_data()
        data["tasks"] = []
        save_data(data)
        respond("All tasks have been cleared.")
    else:
        respond("Action cancelled.")


def handle_clipboard(query: str) -> None:
    """Read, set, or clear the Windows clipboard using PowerShell."""
    if matches_any(query, ("clear clipboard", "empty clipboard")):
        run_powershell("Set-Clipboard -Value $null")
        respond("Clipboard cleared.")
        return

    if matches_any(
        query, ("read clipboard", "what is in my clipboard", "show clipboard")
    ):
        text = run_powershell("Get-Clipboard")
        if not text:
            respond("Your clipboard is empty.")
        else:
            preview = text[:300]
            respond(f"Clipboard contents: {preview}")
        return

    copy_match = re.search(r"copy\s+(.+?)\s+to clipboard", query)
    if copy_match:
        text_to_copy = copy_match.group(1).strip().replace("'", "''")
        run_powershell(f"Set-Clipboard -Value '{text_to_copy}'")
        respond("Text copied to clipboard.")


def handle_generate_password(query: str) -> None:
    """Generate a cryptographically strong password and copy it to the clipboard."""
    num_match = re.search(r"\b(\d+)\b", query)
    length = int(num_match.group(1)) if num_match else 16
    length = max(8, min(length, 64))

    alphabet = string.ascii_letters + string.digits + "!@#$%^&*()-_=+"
    password = "".join(secrets.choice(alphabet) for _ in range(length))
    escaped = password.replace("'", "''")
    run_powershell(f"Set-Clipboard -Value '{escaped}'")
    print(f"Generated password ({length} chars): {password}")
    speak(
        f"Generated a strong {length}-character password and copied it to your clipboard."
    )


def handle_dictation(query: str) -> None:
    """Type spoken text directly into the currently focused window."""
    inline_match = re.search(r"\btype\s+(.+)$", query)
    text_to_type = inline_match.group(1).strip() if inline_match else ""
    if not text_to_type:
        respond("What would you like me to type?")
        text_to_type = take_command().strip()
    if not text_to_type:
        return

    pyautogui.write(text_to_type, interval=0.04)
    respond("Text typed.")


# ---------------------------------------------------------------------------
# System Diagnostics, Hardware Controls & Power Management
# ---------------------------------------------------------------------------


def get_system_summary() -> str:
    """Collect local OS, disk, battery, and memory diagnostics."""
    system_name = f"{platform.system()} {platform.release()}"
    disk = shutil.disk_usage(Path.home().anchor or "/")
    free_gb = disk.free / (1024**3)
    total_gb = disk.total / (1024**3)

    parts = [
        f"Operating system: {system_name}.",
        f"Free disk space: {free_gb:.1f} gigabytes out of {total_gb:.1f} gigabytes.",
    ]

    battery = run_powershell(
        "(Get-CimInstance Win32_Battery | Select-Object -First 1).EstimatedChargeRemaining"
    )
    if battery.isdigit():
        parts.append(f"Battery level is at {battery} percent.")

    cpu_load = run_powershell(
        "(Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average"
    )
    if cpu_load:
        parts.append(f"CPU load is approximately {cpu_load} percent.")

    return " ".join(parts)


def handle_battery_status() -> None:
    """Report current battery percentage and charging status on Windows."""
    charge = run_powershell(
        "(Get-CimInstance Win32_Battery | Select-Object -First 1).EstimatedChargeRemaining"
    )
    status_code = run_powershell(
        "(Get-CimInstance Win32_Battery | Select-Object -First 1).BatteryStatus"
    )
    if not charge.isdigit():
        respond("No battery was detected on this system.")
        return

    charging_text = "and currently plugged in" if status_code == "2" else "on battery"
    respond(f"Battery is at {charge} percent, {charging_text}.")


def handle_cpu_usage() -> None:
    """Report current CPU utilization percentage."""
    cpu_load = run_powershell(
        "(Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average"
    )
    if cpu_load:
        respond(f"Current CPU usage is {cpu_load} percent.")
    else:
        respond("Unable to read CPU usage.")


def handle_ram_usage() -> None:
    """Report available and total system memory."""
    mem_info = run_powershell(
        "$os = Get-CimInstance Win32_OperatingSystem; "
        "$total = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1); "
        "$free = [math]::Round($os.FreePhysicalMemory / 1MB, 1); "
        "$used = [math]::Round($total - $free, 1); "
        '"$used|$total"'
    )
    if "|" in mem_info:
        used, total = mem_info.split("|", maxsplit=1)
        respond(f"Memory usage is {used} gigabytes out of {total} gigabytes.")
    else:
        respond("Unable to read memory usage.")


def handle_disk_space() -> None:
    """Report free and total space on the primary drive."""
    disk = shutil.disk_usage(Path.home().anchor or "/")
    free_gb = disk.free / (1024**3)
    total_gb = disk.total / (1024**3)
    used_pct = (disk.used / disk.total) * 100
    respond(
        f"Primary drive has {free_gb:.1f} gigabytes free out of {total_gb:.1f} "
        f"gigabytes ({used_pct:.0f} percent used)."
    )


def handle_ip_address() -> None:
    """Report local and public IP addresses."""
    local_ip = "unavailable"
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            local_ip = sock.getsockname()[0]
    except OSError:
        pass

    public_ip = "unavailable"
    try:
        req = urllib.request.Request(
            "https://api.ipify.org", headers={"User-Agent": "SCAI-Assistant/1.0"}
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            public_ip = resp.read().decode("utf-8").strip()
    except (urllib.error.URLError, OSError):
        pass

    respond(
        f"Local IP address: {local_ip}. Public IP address: {public_ip}.",
        f"Your local IP address is {local_ip}.",
    )


def handle_internet_check() -> None:
    """Verify internet connectivity and report round-trip latency."""
    start = time.monotonic()
    try:
        with socket.create_connection(("1.1.1.1", 443), timeout=4):
            latency_ms = (time.monotonic() - start) * 1000
            respond(f"Internet connection is active. Latency is {latency_ms:.0f} ms.")
    except OSError:
        respond("No active internet connection detected.")


def handle_ping(query: str) -> None:
    """Ping a host mentioned in the query and report reachability."""
    host_match = re.search(r"\bping\s+([a-zA-Z0-9.-]+)", query)
    host = host_match.group(1) if host_match else "google.com"
    try:
        result = subprocess.run(
            ["ping", "-n", "1", host],
            capture_output=True,
            text=True,
            timeout=6,
            check=False,
        )
        if result.returncode == 0:
            time_match = re.search(r"time[=<]\s*(\d+ms)", result.stdout, re.IGNORECASE)
            latency = time_match.group(1) if time_match else "reachable"
            respond(f"{host} is reachable ({latency}).")
        else:
            respond(f"{host} did not respond to ping.")
    except (OSError, subprocess.SubprocessError):
        respond(f"Unable to ping {host}.")


def handle_volume(query: str) -> None:
    """Adjust system audio volume via Windows media keys."""
    if matches_any(query, ("mute volume", "mute audio", "mute sound", "unmute")):
        pyautogui.press("volumemute")
        respond("Toggled system mute.")
        return

    steps = 5
    num_match = re.search(r"\b(\d+)\b", query)
    if num_match:
        steps = max(1, min(int(num_match.group(1)) // 2, 25))

    if matches_any(query, ("volume up", "increase volume", "louder", "turn up volume")):
        for _ in range(steps):
            pyautogui.press("volumeup")
        respond("Increased system volume.")
    else:
        for _ in range(steps):
            pyautogui.press("volumedown")
        respond("Decreased system volume.")


def handle_brightness(query: str) -> None:
    """Adjust display brightness on Windows laptops via WMI."""
    num_match = re.search(r"\b(\d+)\b", query)
    if num_match:
        level = max(0, min(int(num_match.group(1)), 100))
    else:
        current_str = run_powershell(
            "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness"
        )
        current = int(current_str) if current_str.isdigit() else 50
        if matches_any(query, ("increase brightness", "brightness up", "brighter")):
            level = min(100, current + 20)
        else:
            level = max(10, current - 20)

    run_powershell(
        "(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods)"
        f".WmiSetBrightness(1, {level})"
    )
    respond(f"Display brightness set to {level} percent.")


def handle_screenshot() -> None:
    """Capture a full-screen screenshot and save it to SCREENSHOT_DIR."""
    try:
        SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
        filename = datetime.datetime.now().strftime("screenshot_%Y%m%d_%H%M%S.png")
        filepath = SCREENSHOT_DIR / filename
        screenshot = pyautogui.screenshot()
        screenshot.save(filepath)
        respond(f"Screenshot saved to {filepath}.", "Screenshot captured and saved.")
    except OSError:
        respond("Unable to save the screenshot.")


def handle_close_app(query: str) -> bool:
    """Close a known desktop application by process name. Returns True if matched."""
    for app_label, exe_name in sorted(
        CLOSEABLE_APPS.items(), key=lambda item: len(item[0]), reverse=True
    ):
        if re.search(rf"\b(?:close|kill|quit)\s+{re.escape(app_label)}\b", query):
            if confirm_action(f"Close {app_label.title()}?"):
                subprocess.run(
                    ["taskkill", "/im", exe_name, "/f"],
                    capture_output=True,
                    check=False,
                )
                respond(f"Closed {app_label.title()}.")
            else:
                respond("Action cancelled.")
            return True
    return False


def handle_power_command(query: str) -> bool:
    """Handle Windows power and session actions with safety confirmations."""
    if matches_any(query, ("lock screen", "lock computer", "lock pc", "lock my pc")):
        respond("Locking your workstation.")
        if hasattr(ctypes, "windll"):
            ctypes.windll.user32.LockWorkStation()
        return True

    if matches_any(query, ("cancel shutdown", "abort shutdown", "stop shutdown")):
        subprocess.run(["shutdown", "/a"], capture_output=True, check=False)
        respond("Scheduled shutdown cancelled.")
        return True

    if matches_any(
        query, ("restart computer", "restart pc", "reboot computer", "reboot pc")
    ):
        if confirm_action("Are you sure you want to restart your computer?"):
            respond("Restarting the computer in 5 seconds.")
            subprocess.run(
                ["shutdown", "/r", "/t", "5"], capture_output=True, check=False
            )
        else:
            respond("Restart cancelled.")
        return True

    if matches_any(
        query,
        (
            "shut down computer",
            "shutdown computer",
            "shut down pc",
            "shutdown pc",
            "turn off computer",
            "turn off pc",
        ),
    ):
        if confirm_action("Are you sure you want to shut down your computer?"):
            respond("Shutting down the computer in 5 seconds.")
            subprocess.run(
                ["shutdown", "/s", "/t", "5"], capture_output=True, check=False
            )
        else:
            respond("Shutdown cancelled.")
        return True

    if matches_any(
        query,
        ("put computer to sleep", "sleep computer", "suspend computer", "suspend pc"),
    ):
        if confirm_action("Are you sure you want to put the computer to sleep?"):
            respond("Putting the computer to sleep.")
            subprocess.run(
                ["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"],
                capture_output=True,
                check=False,
            )
        else:
            respond("Sleep cancelled.")
        return True

    return False


# ---------------------------------------------------------------------------
# Email, WhatsApp, Movies, Spotify & Web Lookups
# ---------------------------------------------------------------------------


def send_email(recipient: str, content: str, subject: str) -> None:
    """Automate composing and sending an email via Gmail in the browser.

    Requires an active Gmail session in the default browser and accurate
    `GMAIL_COMPOSE_COORDS` for the current display resolution.
    """
    browser_path = APP_PATHS.get("browser", "")
    if browser_path and os.path.exists(browser_path):
        os.startfile(browser_path)
        pyautogui.sleep(3)

    webbrowser.open("https://mail.google.com")
    pyautogui.sleep(6)

    x_coord, y_coord = GMAIL_COMPOSE_COORDS
    pyautogui.moveTo(x_coord, y_coord, duration=0.5)
    pyautogui.click()
    pyautogui.sleep(1.5)

    pyautogui.write(recipient, interval=0.1)
    pyautogui.press("enter")
    pyautogui.write(USER_EMAIL, interval=0.1)
    pyautogui.press("enter")

    pyautogui.press("tab")
    pyautogui.write(subject, interval=0.1)

    pyautogui.press("tab")
    pyautogui.write(content, interval=0.1)
    pyautogui.press("enter")
    pyautogui.press("enter")
    pyautogui.write("Regards,\nSCAI-D.", interval=0.1)
    pyautogui.press("enter")

    pyautogui.write(
        "\nPS: This email was composed by Desktop Assistant SCAI.\n"
        "Please disregard any minor transcription errors.\n"
        "Thank you.",
        interval=0.1,
    )
    pyautogui.hotkey("ctrl", "shift", "up")
    pyautogui.hotkey("ctrl", "shift", "up")
    pyautogui.hotkey("shift", "home")
    pyautogui.hotkey("ctrl", "i")
    pyautogui.hotkey("right")
    pyautogui.hotkey("enter")
    pyautogui.hotkey("ctrl", "i")
    pyautogui.hotkey("ctrl", "enter")

    pyautogui.sleep(3)
    pyautogui.hotkey("ctrl", "w")
    respond("Email sent successfully.")


def handle_email_command() -> None:
    """Prompt the user for recipient, subject, and body, then send the email."""
    respond("Whom should I send the email to?")
    recipient_query = take_command().lower()

    matched_email = None
    for contact_name, email_address in EMAIL_CONTACTS.items():
        if contact_name in recipient_query:
            matched_email = email_address
            break

    if not matched_email:
        respond("Recipient not found in configured contacts.")
        return

    respond("What should the subject of the email be?")
    subject = take_command().title()
    if not subject:
        return

    respond("What would you like me to write in the email?")
    content = take_command()
    if not content:
        return

    send_email(matched_email, content, subject)


def handle_whatsapp_message() -> None:
    """Open a pre-filled WhatsApp Web chat for a configured contact."""
    respond("Whom should I message on WhatsApp?")
    contact_query = take_command().lower()

    phone = None
    matched_name = ""
    for name, number in WHATSAPP_CONTACTS.items():
        if name in contact_query:
            phone = number
            matched_name = name.title()
            break

    if not phone:
        respond("Contact not found in WHATSAPP_CONTACTS.")
        return

    respond(f"What message should I send to {matched_name}?")
    message_text = take_command().strip()
    if not message_text:
        return

    url = f"https://web.whatsapp.com/send?phone={phone}&text={quote_plus(message_text)}"
    webbrowser.open(url)
    respond(f"Opening WhatsApp Web with your message for {matched_name}.")


def play_movie() -> None:
    """Prompt for a streaming platform or local folder and open it."""
    respond("Which platform would you like to use to watch a movie?")
    platform_query = take_command().lower()
    if not platform_query:
        return

    prime_triggers = (
        "prime",
        "amazon prime",
        "amazon prime video",
        "prime video",
        "primevideo",
    )
    netflix_triggers = (
        "netflix",
        "netflix.com",
        "netflix dot com",
        "series on netflix",
        "movies on netflix",
        "netflix movies",
        "netflix series",
    )
    local_triggers = (
        "laptop",
        "downloaded",
        "my laptop",
        "my computer",
        "offline",
    )

    if matches_any(platform_query, prime_triggers):
        respond("Opening Amazon Prime Video...")
        webbrowser.open("https://primevideo.com")
    elif matches_any(platform_query, netflix_triggers):
        respond("Opening Netflix...")
        webbrowser.open("https://netflix.com")
    elif matches_any(platform_query, local_triggers):
        launch_path("movies_folder", "Movies folder")
    else:
        respond(
            "Platform not recognized. Please try Amazon Prime, Netflix, or offline."
        )


def search_online() -> None:
    """Prompt for a search engine (Google or YouTube) and open search results."""
    respond("Where would you like me to search, Google or YouTube?")
    search_site = take_command().lower()
    if not search_site:
        return

    google_triggers = (
        "on google",
        "google",
        "search on google",
        "google.com",
        "google dot com",
    )
    youtube_triggers = (
        "on youtube",
        "youtube",
        "search on youtube",
        "youtube.com",
        "youtube dot com",
    )

    if matches_any(search_site, google_triggers):
        respond("What would you like me to search for on Google?")
        raw_query = take_command().lower()
        search_term = clean_query(raw_query, GOOGLE_FILLER_PHRASES)
        if not search_term:
            return
        respond(f"Searching Google for {search_term.title()}...")
        webbrowser.open(f"https://www.google.com/search?q={quote_plus(search_term)}")

    elif matches_any(search_site, youtube_triggers):
        respond("What would you like me to search for on YouTube?")
        raw_query = take_command().lower()
        search_term = clean_query(raw_query, YOUTUBE_FILLER_PHRASES)
        if not search_term:
            return
        respond(f"Searching YouTube for {search_term.title()}...")
        webbrowser.open(
            f"https://www.youtube.com/results?search_query={quote_plus(search_term)}"
        )

    else:
        respond("Please specify either Google or YouTube.")


def handle_direct_platform_search(query: str) -> bool:
    """Handle single-utterance searches such as 'search github for python'."""
    patterns: tuple[tuple[str, str, str], ...] = (
        (
            r"(?:search\s+)?github\s+(?:for\s+)?(.+)",
            "GitHub",
            "https://github.com/search?q={q}",
        ),
        (
            r"(?:search\s+)?stack\s*overflow\s+(?:for\s+)?(.+)",
            "Stack Overflow",
            "https://stackoverflow.com/search?q={q}",
        ),
        (
            r"(?:search\s+)?amazon\s+(?:for\s+)?(.+)",
            "Amazon",
            "https://www.amazon.in/s?k={q}",
        ),
        (
            r"(?:search\s+)?reddit\s+(?:for\s+)?(.+)",
            "Reddit",
            "https://www.reddit.com/search/?q={q}",
        ),
        (
            r"(?:search\s+)?google images\s+(?:for\s+)?(.+)",
            "Google Images",
            "https://www.google.com/search?tbm=isch&q={q}",
        ),
        (
            r"(?:search\s+)?google scholar\s+(?:for\s+)?(.+)",
            "Google Scholar",
            "https://scholar.google.com/scholar?q={q}",
        ),
        (
            r"(?:search\s+)?youtube\s+(?:for\s+)?(.+)",
            "YouTube",
            "https://www.youtube.com/results?search_query={q}",
        ),
        (
            r"play\s+(.+?)\s+on youtube",
            "YouTube",
            "https://www.youtube.com/results?search_query={q}",
        ),
        (
            r"(?:search\s+)?google\s+(?:for\s+)?(.+)",
            "Google",
            "https://www.google.com/search?q={q}",
        ),
    )

    for pattern, platform_name, url_template in patterns:
        match = re.search(pattern, query)
        if match:
            term = match.group(1).strip()
            if term and term not in ("for", "something", "online"):
                respond(f"Searching {platform_name} for {term.title()}...")
                webbrowser.open(url_template.format(q=quote_plus(term)))
                return True
    return False


def handle_dictionary(query: str) -> bool:
    """Look up the definition of a word using the free Dictionary API."""
    match = re.search(
        r"\b(?:define|definition of|meaning of)\s+([a-zA-Z-]+)",
        query,
    )
    if not match:
        return False

    word = match.group(1).lower()
    api_url = f"https://api.dictionaryapi.dev/api/v2/entries/en/{quote_plus(word)}"
    try:
        req = urllib.request.Request(
            api_url, headers={"User-Agent": "SCAI-Assistant/1.0"}
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        definition = payload[0]["meanings"][0]["definitions"][0]["definition"]
        respond(f"{word.title()}: {definition}")
    except (urllib.error.URLError, OSError, KeyError, IndexError, json.JSONDecodeError):
        respond(f"Opening definition for {word} in your browser...")
        webbrowser.open(f"https://www.google.com/search?q=define+{quote_plus(word)}")
    return True


def handle_translate(query: str) -> bool:
    """Open Google Translate pre-filled with the requested text and target language."""
    match = re.search(r"translate\s+(.+?)\s+(?:to|into|in)\s+([a-zA-Z]+)", query)
    if not match:
        return False

    phrase = match.group(1).strip()
    target_lang = match.group(2).lower()
    lang_code = TRANSLATE_LANGUAGES.get(target_lang, "en")
    respond(f"Opening Google Translate for '{phrase}' in {target_lang.title()}...")
    webbrowser.open(
        f"https://translate.google.com/?sl=auto&tl={lang_code}&text={quote_plus(phrase)}"
    )
    return True


def handle_directions(query: str) -> None:
    """Open Google Maps directions for the requested destination."""
    destination = clean_query(query, DIRECTIONS_PHRASES)
    if not destination:
        respond("Where would you like directions to?")
        destination = take_command().strip()
    if not destination:
        return

    webbrowser.open(
        f"https://www.google.com/maps/dir/?api=1&destination={quote_plus(destination)}"
    )
    respond(f"Opening Google Maps directions to {destination.title()}...")


def search_location(query: str) -> None:
    """Open Google Maps for the location mentioned in the voice query."""
    location = clean_query(query, LOCATION_FILLER_PHRASES)
    if not location:
        respond("Please specify a location to search for.")
        return

    try:
        webbrowser.open(f"https://www.google.com/maps/place/{quote_plus(location)}")
        respond(f"Opening Google Maps for {location.title()}...")
    except (webbrowser.Error, OSError):
        respond(f"Unable to search for the location {location}.")


def search_wikipedia(query: str = "") -> None:
    """Fetch and read a concise summary from Wikipedia."""
    topic = clean_query(query, WIKIPEDIA_FILLER_PHRASES) if query else ""
    if not topic:
        respond("What topic should I search on Wikipedia?")
        raw_query = take_command().lower()
        topic = clean_query(raw_query, WIKIPEDIA_FILLER_PHRASES)
    if not topic:
        return

    respond(f"Searching Wikipedia for {topic.title()}...")
    try:
        summary = wikipedia.summary(topic, sentences=WIKIPEDIA_SENTENCES)
        respond(
            f"According to Wikipedia:\n{summary}",
            f"According to Wikipedia, {summary}",
        )
    except wikipedia.exceptions.DisambiguationError:
        respond(
            f"Multiple Wikipedia articles match '{topic}'. Please be more specific."
        )
    except wikipedia.exceptions.PageError:
        respond(f"No Wikipedia article was found for '{topic}'.")
    except (wikipedia.exceptions.WikipediaException, OSError):
        respond("Unable to retrieve information from Wikipedia at this time.")


def handle_file_search(query: str) -> None:
    """Search common user folders for a file matching the spoken name."""
    term = re.sub(
        r"^.*?\b(?:find file|search file|search files for|locate file)\b", "", query
    ).strip()
    if not term:
        respond("What filename should I search for?")
        term = take_command().lower().strip()
    if not term:
        return

    search_roots = (
        Path.home() / "Desktop",
        Path.home() / "Documents",
        Path.home() / "Downloads",
    )
    matches: list[Path] = []
    for root in search_roots:
        if not root.is_dir():
            continue
        try:
            for item in root.rglob("*"):
                if term in item.name.lower():
                    matches.append(item)
                    if len(matches) >= 5:
                        break
        except OSError:
            continue
        if len(matches) >= 5:
            break

    if not matches:
        respond(
            f"No files matching '{term}' were found in Desktop, Documents, or Downloads."
        )
        return

    respond(
        f"Found {len(matches)} matching file(s). Opening the top match: {matches[0].name}."
    )
    for path in matches:
        print(f"  - {path}")
    if hasattr(os, "startfile"):
        os.startfile(str(matches[0]))


# ---------------------------------------------------------------------------
# Voice Settings, Entertainment, Modes & Maintenance
# ---------------------------------------------------------------------------


def toggle_voice(query: str = "") -> None:
    """Switch between available Windows SAPI5 voices (David and Zira)."""
    global current_voice_index

    if len(voices) < 2:
        respond("Only one system voice is available.")
        return

    respond("Changing voice...")
    if "male" in query or "david" in query:
        current_voice_index = 0
    elif "female" in query or "zira" in query:
        current_voice_index = 1
    else:
        current_voice_index = 0 if current_voice_index == 1 else 1

    voice_name = "David" if current_voice_index == 0 else "Zira"
    engine.setProperty("voice", voices[current_voice_index].id)
    respond(f"Voice changed to {voice_name}.")


def adjust_speech_rate(query: str) -> None:
    """Increase, decrease, or reset the assistant's speaking speed."""
    global current_speech_rate

    if matches_any(
        query, ("reset speech speed", "normal speech speed", "default speed")
    ):
        current_speech_rate = DEFAULT_SPEECH_RATE
    elif matches_any(query, ("speak faster", "faster", "increase speech speed")):
        current_speech_rate = min(
            MAX_SPEECH_RATE, current_speech_rate + SPEECH_RATE_STEP
        )
    else:
        current_speech_rate = max(
            MIN_SPEECH_RATE, current_speech_rate - SPEECH_RATE_STEP
        )

    if engine is not None:
        engine.setProperty("rate", current_speech_rate)
    respond(f"Speech rate set to {current_speech_rate} words per minute.")


def handle_random_number(query: str) -> None:
    """Pick a random integer within a spoken range (defaults to 1-100)."""
    numbers = [int(n) for n in re.findall(r"\b\d+\b", query)]
    if len(numbers) >= 2:
        low, high = min(numbers[0], numbers[1]), max(numbers[0], numbers[1])
    elif len(numbers) == 1 and numbers[0] > 1:
        low, high = 1, numbers[0]
    else:
        low, high = 1, 100

    chosen = random.randint(low, high)
    respond(f"Your random number between {low} and {high} is {chosen}.")


def handle_rock_paper_scissors() -> None:
    """Play a single round of Rock-Paper-Scissors with the user."""
    choices = ("rock", "paper", "scissors")
    respond("Let's play Rock, Paper, Scissors. Say your choice now.")
    user_reply = take_command().lower()

    user_choice = next((c for c in choices if c in user_reply), None)
    if not user_choice:
        respond("I did not hear rock, paper, or scissors. Game cancelled.")
        return

    bot_choice = random.choice(choices)
    if user_choice == bot_choice:
        outcome = "It is a tie."
    elif (
        (user_choice == "rock" and bot_choice == "scissors")
        or (user_choice == "paper" and bot_choice == "rock")
        or (user_choice == "scissors" and bot_choice == "paper")
    ):
        outcome = "You win!"
    else:
        outcome = "I win this round."

    respond(f"You chose {user_choice} and I chose {bot_choice}. {outcome}")


def handle_daily_briefing() -> None:
    """Deliver a concise JARVIS-style briefing covering date, time, tasks, and system."""
    now = datetime.datetime.now()
    tasks: list[str] = load_data().get("tasks", [])
    task_summary = (
        f"You have {len(tasks)} pending task(s)."
        if tasks
        else "Your to-do list is clear."
    )
    sys_summary = get_system_summary()

    respond(
        f"Daily briefing for {now:%A, %B %d, %Y}. "
        f"The time is {now:%I:%M %p}. "
        f"{task_summary} {sys_summary}"
    )


def handle_spotify() -> bool:
    """Launch Spotify and optionally start a configured playlist.

    Returns True if the assistant should terminate after starting playback.
    """
    launch_path("spotify", "Spotify")
    respond("Would you like me to play one of your playlists?")
    decision = take_command().lower()

    if matches_any(decision, ("yes", "sure", "yeah")):
        respond("Which playlist would you like me to play?")
        playlist_query = take_command().lower()

        for trigger, (display_name, url) in SPOTIFY_PLAYLISTS.items():
            if trigger in playlist_query:
                respond(f"Playing {display_name}...")
                webbrowser.open(url)
                respond("Terminating now. Goodbye.")
                play_sfx("exit")
                return True

        respond("Playlist not recognized.")
        return False

    if matches_any(decision, ("no", "nope")):
        respond("Continuing with the previous track.")
        respond("Should I terminate now?")
        confirm = take_command().lower()
        if matches_any(confirm, ("yes", "sure")):
            respond("Terminating now. Goodbye.")
            pyautogui.press("space")
            play_sfx("exit")
            return True
        if matches_any(confirm, ("no", "nope")):
            respond("Understood. Standing by.")

    return False


def handle_workspace_mode(query: str) -> bool:
    """Launch preset multi-app environments for work, study, or entertainment."""
    if matches_any(query, ("work mode", "coding mode", "developer mode")):
        respond("Activating developer work mode.")
        pyautogui.hotkey("win", VSCODE_TASKBAR_KEY)
        webbrowser.open("https://github.com")
        return True

    if matches_any(query, ("study mode", "focus mode")):
        respond(
            f"Activating study mode and starting a {POMODORO_FOCUS_MINUTES}-minute "
            "Pomodoro focus session."
        )
        webbrowser.open("https://docs.google.com")
        schedule_background_alert(
            POMODORO_FOCUS_MINUTES * 60,
            f"Focus session complete. Take a {POMODORO_BREAK_MINUTES}-minute break.",
        )
        return True

    if matches_any(query, ("entertainment mode", "chill mode", "relax mode")):
        respond("Activating entertainment mode.")
        webbrowser.open("https://www.youtube.com")
        launch_path("spotify", "Spotify")
        return True

    if matches_any(query, ("start pomodoro", "pomodoro timer", "pomodoro")):
        respond(f"Starting a {POMODORO_FOCUS_MINUTES}-minute Pomodoro focus timer.")
        schedule_background_alert(
            POMODORO_FOCUS_MINUTES * 60,
            f"Pomodoro session finished. Take a {POMODORO_BREAK_MINUTES}-minute break.",
        )
        return True

    return False


def clear_temp_directory(directory_alias: str) -> None:
    """Open a Windows temporary folder via Run dialog and delete its contents."""
    pyautogui.hotkey("win", "r")
    pyautogui.write(directory_alias, interval=0.1)
    pyautogui.sleep(2)
    pyautogui.press("enter")
    pyautogui.sleep(3)
    pyautogui.hotkey("ctrl", "a")
    pyautogui.press("delete")
    pyautogui.sleep(3)
    pyautogui.press("up")
    pyautogui.press("enter")
    pyautogui.press("down")
    pyautogui.press("right")
    pyautogui.press("enter")
    pyautogui.sleep(2)
    pyautogui.hotkey("ctrl", "w")


def clear_temp_files() -> None:
    """Delete files from both user (%temp%) and system (Temp) directories."""
    respond("Deleting temporary files...")
    pyautogui.sleep(2)
    clear_temp_directory("%temp%")
    pyautogui.sleep(2)
    clear_temp_directory("Temp")


def empty_recycle_bin() -> None:
    """Empty the Windows Recycle Bin via Shell API with GUI fallback."""
    respond("Emptying the Recycle Bin...")
    if hasattr(ctypes, "windll"):
        # Flags: SHERB_NOCONFIRMATION (1) | SHERB_NOPROGRESSUI (2) | SHERB_NOSOUND (4)
        result = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 0x07)
        if result == 0:
            respond("Recycle Bin emptied.")
            return

    pyautogui.hotkey("win", "d")
    pyautogui.sleep(1)
    pyautogui.write("recy", interval=0.1)
    pyautogui.press("enter")
    pyautogui.sleep(2)
    pyautogui.hotkey("ctrl", "a")
    pyautogui.press("delete")
    pyautogui.press("enter")
    pyautogui.sleep(3)
    pyautogui.hotkey("ctrl", "w")
    pyautogui.hotkey("alt", "tab")


def handle_sleep(query: str) -> None:
    """Pause the assistant for a user-specified duration."""
    seconds = parse_duration_seconds(query)
    if seconds is None:
        respond("How many seconds or minutes should I sleep for?")
        seconds = parse_duration_seconds(take_command().lower())

    if seconds is None:
        respond("Could not determine the duration. Please repeat the command.")
        return

    respond(f"Sleeping for {format_duration(seconds)}.")
    pyautogui.sleep(seconds)
    respond("I am back online.")


def enter_standby_mode() -> None:
    """Listen silently until a wake phrase is spoken."""
    respond("Entering standby mode. Say 'wake up' or 'hey SCAI' when you need me.")
    while True:
        heard = take_command(silent=True).lower()
        if heard and matches_any(heard, WAKE_UP_PHRASES):
            play_sfx("system_ready")
            respond("I am online and ready. How may I assist you?")
            return


def print_help_guide() -> None:
    """Print a structured overview of available voice command categories."""
    guide = """
SCAI Voice Command Guide:
  - Briefing & Info    : daily briefing, time, date, time in <city>, weather [in <city>]
  - Math & Conversion  : calculate <expr>, convert <val> <unit> to <unit>, open calculator
  - Timers & Tasks     : set a timer, remind me in <time> to <task>, stopwatch, pomodoro
  - Notes & Clipboard  : take a note, read notes, add/show/complete task, read/clear clipboard
  - Productivity       : generate password, type <text>, copy/paste/undo/redo/save
  - System & Hardware  : volume up/down/mute, brightness up/down, screenshot, battery, CPU, RAM, disk
  - Network & Dev      : what is my IP, check internet, speed test, ping <host>, open localhost <port>
  - Window & Browser   : minimize/maximize/close window, switch window, new/close/next tab, scroll, zoom
  - Media & Apps       : play/pause/next/previous track, open <app/folder/website>, close <app>
  - Search & Knowledge : search Google/YouTube/GitHub/Amazon/Reddit, define <word>, translate, Wikipedia, Maps
  - Communication      : send email, send WhatsApp message
  - Modes & Lifecycle  : work/study/entertainment mode, change voice, speak faster/slower, standby, sleep, exit
"""
    print(guide)
    speak(
        "I have printed the full command guide to your console. "
        "I can manage timers, reminders, tasks, notes, calculations, unit conversions, "
        "system diagnostics, window and browser controls, media playback, emails, "
        "application launching, and web searches."
    )


# ---------------------------------------------------------------------------
# Command Dispatcher
# ---------------------------------------------------------------------------


def handle_command(query: str) -> bool:
    """Process a single voice command. Returns False to exit the main loop."""
    command_history.append(query)

    # 1. Power & Windows workstation controls (before generic sleep/exit)
    if handle_power_command(query) or handle_workspace_mode(query):
        return True

    # 3. Daily briefing & help
    elif matches_any(query, DAILY_BRIEFING_PHRASES):
        handle_daily_briefing()

    elif matches_any(query, CAPABILITIES_PHRASES):
        print_help_guide()

    elif matches_any(query, IDENTITY_PHRASES):
        respond(
            f"I am {ASSISTANT_NAME}, your native Windows voice-controlled desktop assistant.",
            f"I am {ASSISTANT_SPOKEN_NAME}, your native Windows voice-controlled desktop assistant.",
        )

    # 4. Timers, reminders & stopwatch
    elif matches_any(query, ("set a timer", "set timer", "start timer", "timer for")):
        handle_timer(query)

    elif matches_any(query, ("remind me", "set a reminder", "set reminder")):
        handle_reminder(query)

    elif matches_any(
        query,
        (
            "start stopwatch",
            "begin stopwatch",
            "stop stopwatch",
            "end stopwatch",
            "reset stopwatch",
            "check stopwatch",
            "stopwatch",
        ),
    ):
        handle_stopwatch(query)

    # 5. Notes & persistent to-do list
    elif matches_any(
        query,
        ("take a note", "write a note", "save a note", "note down", "make a note"),
    ):
        handle_take_note(query)

    elif matches_any(
        query, ("read my notes", "read notes", "show my notes", "show notes")
    ):
        handle_read_notes()

    elif matches_any(
        query, ("clear my notes", "clear notes", "delete my notes", "delete notes")
    ):
        handle_clear_notes()

    elif matches_any(
        query, ("add task", "add to my to do list", "add to do", "new task")
    ):
        handle_add_task(query)

    elif matches_any(
        query,
        ("show my tasks", "list tasks", "my tasks", "to do list", "what are my tasks"),
    ):
        handle_list_tasks()

    elif matches_any(
        query, ("complete task", "finish task", "remove task", "delete task")
    ):
        handle_complete_task(query)

    elif matches_any(query, ("clear all tasks", "clear tasks", "clear to do list")):
        handle_clear_tasks()

    # 6. Clipboard, password generator & voice dictation
    elif matches_any(
        query,
        (
            "read clipboard",
            "what is in my clipboard",
            "show clipboard",
            "clear clipboard",
            "empty clipboard",
            "to clipboard",
        ),
    ):
        handle_clipboard(query)

    elif matches_any(
        query,
        (
            "generate password",
            "generate a password",
            "strong password",
            "create password",
        ),
    ):
        handle_generate_password(query)

    elif matches_any(query, ("start typing", "dictate")) or query.startswith("type "):
        handle_dictation(query)

    # 7. Quick text editing shortcuts
    elif matches_any(query, ("copy that", "copy this", "copy selection")):
        pyautogui.hotkey("ctrl", "c")
        respond("Copied.")

    elif matches_any(query, ("paste that", "paste here", "paste it")):
        pyautogui.hotkey("ctrl", "v")
        respond("Pasted.")

    elif matches_any(query, ("cut that", "cut selection")):
        pyautogui.hotkey("ctrl", "x")
        respond("Cut.")

    elif matches_any(query, ("select all",)):
        pyautogui.hotkey("ctrl", "a")
        respond("Selected all.")

    elif matches_any(query, ("undo that", "undo last action")):
        pyautogui.hotkey("ctrl", "z")
        respond("Undone.")

    elif matches_any(query, ("redo that", "redo last action")):
        pyautogui.hotkey("ctrl", "y")
        respond("Redone.")

    elif matches_any(query, ("save file", "save this", "save document")):
        pyautogui.hotkey("ctrl", "s")
        respond("Saved.")

    elif matches_any(query, ("find on page", "search on page")):
        pyautogui.hotkey("ctrl", "f")
        respond("Opened find bar.")

    # 8. System hardware, audio, brightness, media keys & screenshots
    elif matches_any(
        query,
        (
            "volume up",
            "volume down",
            "increase volume",
            "decrease volume",
            "turn up volume",
            "turn down volume",
            "louder",
            "quieter",
            "mute volume",
            "mute audio",
            "mute sound",
            "unmute",
        ),
    ):
        handle_volume(query)

    elif matches_any(
        query,
        (
            "increase brightness",
            "decrease brightness",
            "brightness up",
            "brightness down",
            "set brightness",
            "brighter",
            "dimmer",
        ),
    ):
        handle_brightness(query)

    elif matches_any(
        query,
        ("play pause", "pause music", "resume music", "pause media", "play media"),
    ):
        pyautogui.press("playpause")
        respond("Toggled media playback.")

    elif matches_any(query, ("next track", "next song", "skip song", "skip track")):
        pyautogui.press("nexttrack")
        respond("Skipped to the next track.")

    elif matches_any(query, ("previous track", "previous song", "last song")):
        pyautogui.press("prevtrack")
        respond("Returned to the previous track.")

    elif matches_any(query, ("stop media", "stop music")):
        pyautogui.press("stop")
        respond("Stopped media playback.")

    elif matches_any(query, ("take a screenshot", "take screenshot", "capture screen")):
        handle_screenshot()

    elif matches_any(query, ("snip screen", "screen snip")):
        pyautogui.hotkey("win", "shift", "s")
        respond("Opened screen snipping overlay.")

    # 9. System diagnostics & network utilities
    elif matches_any(
        query, ("system info", "system status", "pc status", "computer status")
    ):
        respond(get_system_summary())

    elif matches_any(
        query,
        ("battery status", "check battery", "battery level", "battery percentage"),
    ):
        handle_battery_status()

    elif matches_any(query, ("cpu usage", "check cpu", "processor usage")):
        handle_cpu_usage()

    elif matches_any(query, ("ram usage", "memory usage", "check ram", "check memory")):
        handle_ram_usage()

    elif matches_any(
        query, ("disk space", "storage space", "check storage", "free space")
    ):
        handle_disk_space()

    elif matches_any(
        query, ("what is my ip", "my ip address", "check ip", "ip address")
    ):
        handle_ip_address()

    elif matches_any(
        query,
        ("check internet", "internet connection", "am i online", "network status"),
    ):
        handle_internet_check()

    elif query.startswith("ping ") or " ping " in query:
        handle_ping(query)

    elif matches_any(query, ("open localhost", "open local host", "open port")):
        port_match = re.search(r"\b(\d{2,5})\b", query)
        port = port_match.group(1) if port_match else "3000"
        webbrowser.open(f"http://localhost:{port}")
        respond(f"Opening localhost on port {port}...")

    elif matches_any(query, ("git status", "check git status")):
        try:
            output = subprocess.run(
                ["git", "status", "-s"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if output.returncode == 0:
                summary = output.stdout.strip() or "Working tree is clean."
                respond(
                    f"Git status:\n{summary}", "Displayed git status in the console."
                )
            else:
                respond("Not inside a Git repository.")
        except OSError:
            respond("Git is not installed or unavailable.")

    # 10. Window management & virtual desktops
    elif matches_any(query, ("minimize window", "minimise window")):
        pyautogui.hotkey("win", "down")
        respond("Minimized window.")

    elif matches_any(query, ("maximize window", "maximise window")):
        pyautogui.hotkey("win", "up")
        respond("Maximized window.")

    elif matches_any(
        query, ("close window", "close this window", "close current window")
    ):
        pyautogui.hotkey("alt", "f4")
        respond("Closed current window.")

    elif matches_any(query, ("switch window", "next window", "alt tab")):
        pyautogui.hotkey("alt", "tab")
        respond("Switched window.")

    elif matches_any(query, ("show all windows", "task view")):
        pyautogui.hotkey("win", "tab")
        respond("Opened Task View.")

    elif matches_any(
        query, ("show desktop", "minimize all windows", "minimise all windows")
    ):
        pyautogui.hotkey("win", "d")
        respond("Showing desktop.")

    elif matches_any(query, ("snap window left", "move window left")):
        pyautogui.hotkey("win", "left")
        respond("Snapped window to the left.")

    elif matches_any(query, ("snap window right", "move window right")):
        pyautogui.hotkey("win", "right")
        respond("Snapped window to the right.")

    elif matches_any(query, ("new virtual desktop", "create virtual desktop")):
        pyautogui.hotkey("win", "ctrl", "d")
        respond("Created a new virtual desktop.")

    elif matches_any(query, ("next desktop", "next virtual desktop")):
        pyautogui.hotkey("win", "ctrl", "right")
        respond("Switched to next virtual desktop.")

    elif matches_any(query, ("previous desktop", "previous virtual desktop")):
        pyautogui.hotkey("win", "ctrl", "left")
        respond("Switched to previous virtual desktop.")

    elif matches_any(query, ("close virtual desktop",)):
        pyautogui.hotkey("win", "ctrl", "f4")
        respond("Closed current virtual desktop.")

    # 11. Browser tab, scrolling & zoom controls
    elif matches_any(query, ("new tab", "open new tab")):
        pyautogui.hotkey("ctrl", "t")
        respond("Opened a new tab.")

    elif matches_any(query, ("close tab", "close this tab")):
        pyautogui.hotkey("ctrl", "w")
        respond("Closed current tab.")

    elif matches_any(query, ("reopen closed tab", "reopen tab", "restore tab")):
        pyautogui.hotkey("ctrl", "shift", "t")
        respond("Reopened last closed tab.")

    elif matches_any(query, ("next tab", "switch tab")):
        pyautogui.hotkey("ctrl", "tab")
        respond("Switched to next tab.")

    elif matches_any(query, ("previous tab",)):
        pyautogui.hotkey("ctrl", "shift", "tab")
        respond("Switched to previous tab.")

    elif matches_any(query, ("refresh page", "reload page")):
        pyautogui.hotkey("ctrl", "r")
        respond("Refreshed page.")

    elif matches_any(query, ("go back", "previous page")):
        pyautogui.hotkey("alt", "left")
        respond("Navigated back.")

    elif matches_any(query, ("go forward", "next page")):
        pyautogui.hotkey("alt", "right")
        respond("Navigated forward.")

    elif matches_any(query, ("incognito window", "open incognito", "private window")):
        pyautogui.hotkey("ctrl", "shift", "n")
        respond("Opened incognito window.")

    elif matches_any(query, ("browser history", "show history")):
        pyautogui.hotkey("ctrl", "h")
        respond("Opened browser history.")

    elif matches_any(query, ("browser downloads", "show browser downloads")):
        pyautogui.hotkey("ctrl", "j")
        respond("Opened browser downloads.")

    elif matches_any(query, ("scroll down", "page down")):
        pyautogui.scroll(-500)

    elif matches_any(query, ("scroll up", "page up")):
        pyautogui.scroll(500)

    elif matches_any(query, ("scroll to top", "go to top")):
        pyautogui.press("home")

    elif matches_any(query, ("scroll to bottom", "go to bottom")):
        pyautogui.press("end")

    elif matches_any(query, ("zoom in",)):
        pyautogui.hotkey("ctrl", "+")

    elif matches_any(query, ("zoom out",)):
        pyautogui.hotkey("ctrl", "-")

    elif matches_any(query, ("reset zoom",)):
        pyautogui.hotkey("ctrl", "0")

    elif matches_any(query, ("full screen", "fullscreen", "toggle fullscreen")):
        pyautogui.press("f11")

    # 12. Closing desktop applications by name
    elif handle_close_app(query):
        return True

    # 13. Email, WhatsApp & Movies
    elif matches_any(query, SEND_EMAIL_PHRASES):
        handle_email_command()

    elif matches_any(query, SEND_WHATSAPP_PHRASES):
        handle_whatsapp_message()

    elif matches_any(query, MOVIE_PHRASES):
        play_movie()

    # 14. Time, World Clock, Date & Weather (checked before generic Wikipedia)
    elif handle_world_clock(query):
        return True

    elif matches_any(query, TIME_PHRASES):
        now = datetime.datetime.now()
        respond(
            f"The current time is {now:%H:%M}.",
            f"The current time is {now.hour} {now.minute:02d}.",
        )

    elif matches_any(query, DATE_PHRASES):
        now = datetime.datetime.now()
        respond(f"Today is {now:%A, %B %d, %Y}.")

    elif matches_any(query, WEATHER_PHRASES):
        city_match = re.search(r"weather\s+(?:in|for|at)\s+(.+)$", query)
        if city_match:
            city = city_match.group(1).strip()
            respond(f"Opening weather report for {city.title()}...")
            webbrowser.open_new_tab(
                f"https://www.google.com/search?q=weather+{quote_plus(city)}"
            )
        else:
            respond("Opening current weather reports...")
            webbrowser.open_new_tab(
                "https://www.google.com/search?q=weather+reports+now"
            )

    # 15. Unit conversion, offline math & Calculator app
    elif handle_unit_conversion(query):
        return True

    elif matches_any(query, CALCULATOR_APP_PHRASES):
        respond("Opening Calculator...")
        try:
            subprocess.Popen(["calc.exe"])
        except OSError:
            pyautogui.hotkey("win", "s")
            pyautogui.write("calculator")
            pyautogui.press("enter")

    elif matches_any(
        query,
        (
            "calculate",
            "compute",
            "evaluate",
            "square root",
            "percent of",
            "plus",
            "minus",
            "times",
            "multiplied by",
            "divided by",
            "squared",
            "cubed",
            "power of",
        ),
    ) and re.search(r"\d", query):
        math_result = evaluate_spoken_math(query)
        if math_result is not None:
            formatted = (
                str(int(math_result))
                if math_result.is_integer()
                else f"{math_result:.4f}".rstrip("0").rstrip(".")
            )
            respond(f"The answer is {formatted}.")
        else:
            respond("I could not evaluate that mathematical expression.")

    # 16. Dictionary, Translate, News, Finance & Directions
    elif handle_dictionary(query) or handle_translate(query):
        return True

    elif matches_any(query, DIRECTIONS_PHRASES):
        handle_directions(query)

    elif matches_any(
        query, ("latest news", "top news", "world news", "tech news", "news about")
    ):
        topic_match = re.search(r"news\s+(?:about|on)\s+(.+)$", query)
        if topic_match:
            topic = topic_match.group(1).strip()
            respond(f"Opening latest news about {topic.title()}...")
            webbrowser.open(f"https://news.google.com/search?q={quote_plus(topic)}")
        elif "tech" in query:
            respond("Opening technology news...")
            webbrowser.open("https://news.ycombinator.com")
        else:
            respond("Opening top news headlines...")
            webbrowser.open("https://news.google.com")

    elif matches_any(query, ("stock price", "share price")):
        ticker_match = re.search(r"(?:stock|share)\s+price\s+(?:of\s+)?(.+)$", query)
        target = ticker_match.group(1).strip() if ticker_match else "market"
        respond(f"Checking stock price for {target.title()}...")
        webbrowser.open(
            f"https://www.google.com/search?q={quote_plus(target + ' stock price')}"
        )

    elif matches_any(query, ("crypto price", "bitcoin price", "ethereum price")):
        respond("Opening cryptocurrency prices...")
        webbrowser.open(f"https://www.google.com/search?q={quote_plus(query)}")

    # 17. Voice switching & speech speed
    elif matches_any(query, CHANGE_VOICE_PHRASES):
        toggle_voice(query)

    elif matches_any(
        query,
        (
            "speak faster",
            "speak slower",
            "increase speech speed",
            "decrease speech speed",
            "reset speech speed",
            "default speed",
        ),
    ):
        adjust_speech_rate(query)

    # 18. Built-in Windows tools & Settings
    elif (tool_match := find_longest_match(query, WINDOWS_TOOLS)) is not None:
        tool_name, (_, target, mode) = tool_match
        respond(f"Opening {tool_name}...")
        try:
            if mode == "exe":
                subprocess.Popen([target])
            elif hasattr(os, "startfile"):
                os.startfile(target)
        except OSError:
            respond(f"Unable to open {tool_name}.")

    elif matches_any(query, ("open settings", "open setting")):
        pyautogui.hotkey("win", "i")
        respond("Opening System Settings...")

    # 19. User folders & file search
    elif (folder_match := find_longest_match(query, USER_FOLDERS)) is not None:
        folder_name, (_, folder_path) = folder_match
        folder_path.mkdir(parents=True, exist_ok=True)
        if hasattr(os, "startfile"):
            os.startfile(str(folder_path))
        respond(f"Opening {folder_name} folder...")

    elif matches_any(
        query, ("find file", "search file", "search files for", "locate file")
    ):
        handle_file_search(query)

    # 20. Explicit web-app variants (before desktop app shortcuts)
    elif matches_any(query, ("open whatsapp web",)):
        respond("Opening WhatsApp Web...")
        webbrowser.open("https://web.whatsapp.com")

    elif matches_any(query, ("open spotify web",)):
        respond("Opening Spotify Web...")
        webbrowser.open("https://open.spotify.com")

    elif matches_any(query, ("open notion web",)):
        respond("Opening Notion Web...")
        webbrowser.open("https://www.notion.so")

    # 21. Desktop applications (taskbar shortcuts & configured paths)
    elif matches_any(query, VSCODE_PHRASES):
        vscode_path = APP_PATHS.get("vscode", "")
        if vscode_path and os.path.exists(vscode_path):
            os.startfile(vscode_path)
        else:
            pyautogui.hotkey("win", VSCODE_TASKBAR_KEY)
        respond("Opening Visual Studio Code...")

    elif matches_any(query, ("open whatsapp", "open whats app", "open what's app")):
        pyautogui.hotkey("win", WHATSAPP_TASKBAR_KEY)
        respond("Opening WhatsApp...")

    elif matches_any(query, ("open spotify",)):
        if handle_spotify():
            return False

    elif matches_any(query, ("open discord",)):
        launch_path("discord", "Discord")

    elif matches_any(query, ("open brave browser", "open brave")):
        launch_path("brave", "Brave Browser")

    elif matches_any(query, ("open chrome", "open google chrome")):
        launch_path("chrome", "Google Chrome")

    elif matches_any(query, ("open firefox",)):
        launch_path("firefox", "Mozilla Firefox")

    elif matches_any(query, ("open edge", "open microsoft edge")):
        launch_path("edge", "Microsoft Edge")

    elif matches_any(query, ("open vlc",)):
        launch_path("vlc", "VLC Media Player")

    elif matches_any(query, ("open steam",)):
        launch_path("steam", "Steam")

    elif matches_any(query, ("open obs", "open obs studio")):
        launch_path("obs", "OBS Studio")

    elif matches_any(query, ("open notion",)):
        launch_path("notion", "Notion")

    elif matches_any(query, ("open slack",)):
        launch_path("slack", "Slack")

    elif matches_any(query, ("open zoom",)):
        launch_path("zoom", "Zoom")

    elif matches_any(query, ("open teams", "open microsoft teams")):
        launch_path("teams", "Microsoft Teams")

    elif matches_any(query, ("open postman",)):
        launch_path("postman", "Postman")

    # 22. Website shortcuts & generic domain launcher (longest trigger wins)
    elif (site_match := find_longest_match(query, WEBSITES)) is not None:
        site_name, (_, url) = site_match
        respond(f"Opening {site_name}...")
        webbrowser.open(url)

    elif (
        domain_match := re.search(
            r"\b(?:open|go to|visit)\s+([a-zA-Z0-9-]+\.(?:com|org|net|io|in|ai|dev|edu|gov))\b",
            query,
        )
    ) is not None:
        domain = domain_match.group(1)
        respond(f"Opening {domain}...")
        webbrowser.open(f"https://{domain}")

    # 23. YouTube channel shortcuts
    elif (channel_match := find_longest_match(query, YOUTUBE_CHANNELS)) is not None:
        channel_name, (_, url) = channel_match
        respond(f"Opening {channel_name}'s YouTube channel...")
        webbrowser.open(url)

    # 23. Direct platform searches, Maps, Wikipedia & interactive search
    elif handle_direct_platform_search(query):
        return True

    elif matches_any(query, LOCATION_PHRASES):
        search_location(query)

    elif matches_any(query, WIKIPEDIA_PHRASES):
        search_wikipedia(query)

    elif matches_any(query, SEARCH_PHRASES):
        search_online()

    # 24. Windows maintenance
    elif matches_any(query, TEMP_FILES_PHRASES):
        clear_temp_files()

    elif matches_any(query, RECYCLE_BIN_PHRASES):
        empty_recycle_bin()

    # 25. Conversational, entertainment & utilities
    elif matches_any(query, HOW_ARE_YOU_PHRASES):
        respond(
            "I am doing well and all systems are operational. How may I assist you?"
        )

    elif matches_any(query, YOUR_DAY_PHRASES):
        respond("It has been a productive day so far. Thank you for asking.")

    elif matches_any(query, THANK_YOU_PHRASES):
        respond("You are welcome. It is my pleasure to assist you.")

    elif matches_any(query, REPEAT_PHRASES):
        if last_spoken_response:
            respond(last_spoken_response)
        else:
            respond("There is no previous response to repeat.")

    elif matches_any(query, JOKE_PHRASES):
        respond(random.choice(JOKES))

    elif matches_any(query, QUOTE_PHRASES):
        respond(random.choice(QUOTES))

    elif matches_any(query, FACT_PHRASES):
        respond(random.choice(FUN_FACTS))

    elif matches_any(query, COIN_FLIP_PHRASES):
        respond(f"It landed on {random.choice(('Heads', 'Tails'))}.")

    elif matches_any(query, DICE_ROLL_PHRASES):
        if "two" in query:
            d1, d2 = random.randint(1, 6), random.randint(1, 6)
            respond(f"You rolled a {d1} and a {d2}, for a total of {d1 + d2}.")
        else:
            respond(f"You rolled a {random.randint(1, 6)}.")

    elif matches_any(query, RANDOM_NUMBER_PHRASES):
        handle_random_number(query)

    elif matches_any(query, RPS_PHRASES):
        handle_rock_paper_scissors()

    elif matches_any(query, ("command history", "recent commands", "what did i ask")):
        recent = command_history[-6:-1]
        if not recent:
            respond("No previous commands recorded in this session.")
        else:
            respond("Your recent commands have been printed to the console.")
            for idx, cmd in enumerate(recent, start=1):
                print(f"  {idx}. {cmd}")

    # 26. Assistant lifecycle: standby, sleep & exit
    elif matches_any(query, STANDBY_PHRASES):
        enter_standby_mode()

    elif matches_any(query, SLEEP_PHRASES):
        handle_sleep(query)

    elif matches_any(query, EXIT_PHRASES):
        respond(
            "Terminating now. Run the script again whenever you need assistance. Goodbye."
        )
        play_sfx("exit")
        return False

    else:
        respond(
            "I did not recognize that command. Say 'help me' to view available commands."
        )

    return True


def main() -> None:
    """Initialize voice synthesis, play startup audio cues, and run the command loop."""
    init_tts_engine()
    play_sfx("system_ready")
    pyautogui.sleep(0.5)
    play_sfx("wish_me")
    pyautogui.sleep(1)
    wish_user()

    try:
        while True:
            query = take_command().lower()
            if not query:
                continue
            if not handle_command(query):
                break
    except KeyboardInterrupt:
        print("\nAssistant stopped by user.")
        play_sfx("exit")
    finally:
        cancel_all_timers()


if __name__ == "__main__":
    main()
