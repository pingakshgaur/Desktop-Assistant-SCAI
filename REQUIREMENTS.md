# Desktop Assistant SCAI — Requirements

## System Requirements

- **Operating System**: Windows (required for SAPI5 speech synthesis, `winsound`, `os.startfile`, and Windows shortcut automation)
- **Python**: Python 3.8 or higher
- **Hardware**: Working microphone for voice input and speakers or headphones for audio output
- **Network**: Active internet connection for Google Speech Recognition, Wikipedia lookups, and web actions

## Third-Party Dependencies

| Package | Version | Purpose |
| --- | --- | --- |
| `pyttsx3` | `2.90` | Offline text-to-speech synthesis via Windows SAPI5 |
| `SpeechRecognition` | `3.10.0` | Microphone capture and speech-to-text recognition |
| `PyAudio` | `0.2.14` | Audio stream interface required by `SpeechRecognition` |
| `PyAutoGUI` | `0.9.54` | Mouse and keyboard GUI automation |
| `wikipedia` | `1.4.0` | Wikipedia article summary retrieval |

### Installation

Install all required packages with `pip`:

```bash
pip install pyttsx3==2.90 SpeechRecognition==3.10.0 PyAudio==0.2.14 PyAutoGUI==0.9.54 wikipedia==1.4.0
```

Or install the latest compatible versions:

```bash
pip install pyttsx3 SpeechRecognition PyAudio PyAutoGUI wikipedia
```

> **Note**: On Windows, `pyttsx3` relies on `pywin32` for SAPI5 support. If `pywin32` is not installed automatically, run `pip install pywin32`.

## Python Standard Library Modules

The following modules are included with Python and do not require separate installation:

- `datetime` — Current time retrieval and formatting
- `os` — Launching local applications and checking file paths
- `pathlib` — Resolving sound effect file paths
- `re` — Voice command matching and query cleaning
- `urllib.parse` — URL encoding for search and map queries
- `webbrowser` — Opening URLs in the default browser
- `winsound` — Asynchronous WAV playback on Windows
