# Desktop Assistant SCAI — Requirements

## System Requirements

- **Operating System**: Windows 10 or Windows 11 (required for SAPI5 speech synthesis, `winsound`, `os.startfile`, `ctypes.windll`, PowerShell CIM/WMI diagnostics, and Windows shortcut automation)
- **Python**: Python 3.8 or higher
- **Hardware**: Working microphone for voice input and speakers or headphones for audio output
- **Network**: Active internet connection for Google Speech Recognition, Wikipedia lookups, dictionary definitions, public IP lookup, and web actions

## Third-Party Dependencies

All assistant and multi-surface UI capabilities rely on the following lightweight packages and Python's standard library (zero Electron / Node / Chromium build overhead — the standalone desktop window uses Windows' built-in Edge WebView2 runtime):

| Package | Version | Purpose |
| --- | --- | --- |
| `pyttsx3` | `2.90` | Offline text-to-speech synthesis via Windows SAPI5 |
| `SpeechRecognition` | `3.10.0` | Microphone capture and speech-to-text recognition |
| `PyAudio` | `0.2.14` | Audio stream interface required by `SpeechRecognition` |
| `PyAutoGUI` | `0.9.54` | Mouse, keyboard, and screenshot automation |
| `wikipedia` | `1.4.0` | Wikipedia article summary retrieval |
| `pystray` | `0.19.5` | Native Windows Taskbar / System Tray icon and dynamic menu |
| `pywebview` | `6.2.1` | Lightweight standalone desktop window via built-in Edge WebView2 |
| `Pillow` | `12.0.0` | Programmatic anti-aliased tray & taskbar icon rendering |
| `segno` | `1.6.6` | Pure-Python SVG QR code generation for instant phone pairing |

### Installation

Install pinned versions with `pip`:

```bash
pip install pyttsx3==2.90 SpeechRecognition==3.10.0 PyAudio==0.2.14 PyAutoGUI==0.9.54 wikipedia==1.4.0 pystray==0.19.5 pywebview==6.2.1 Pillow segno pywin32 setuptools
```

Or install the latest compatible versions:

```bash
pip install pyttsx3 SpeechRecognition PyAudio PyAutoGUI wikipedia pystray pywebview Pillow segno pywin32 setuptools
```

> **Note**: On Python 3.12+, `setuptools` provides `distutils` compatibility required by `SpeechRecognition==3.10.0`. On Windows 10/11, the Microsoft Edge WebView2 runtime is pre-installed and used natively by `pywebview`.

## Python Standard Library Modules Used

The following modules ship with Python and require no separate installation:

- `ast`, `math`, `operator` — Safe offline spoken math evaluation
- `ctypes`, `os`, `platform`, `shutil`, `subprocess` — Native Windows operations, diagnostics, and process management
- `datetime`, `threading`, `time` — Clocks, world timezones, stopwatch, and background timers/reminders
- `json`, `pathlib` — Persistent tasks, notes, and local asset resolution
- `random`, `secrets`, `string` — Password generation and offline interactive utilities
- `re` — Voice command matching, duration parsing, and query extraction
- `socket`, `urllib.error`, `urllib.parse`, `urllib.request`, `webbrowser` — Network checks, API lookups, URL encoding, and browser control
- `winsound` — Asynchronous WAV audio feedback on Windows
