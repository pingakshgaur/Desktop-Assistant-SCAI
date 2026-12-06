# Desktop Assistant SCAI

Desktop Assistant SCAI is a native Windows voice-controlled desktop assistant built with Python. It combines speech recognition, SAPI5 text-to-speech, Windows APIs, PowerShell diagnostics, browser automation, and GUI shortcuts to handle everyday desktop, productivity, media, and developer workflows by voice.

## Features

- **Briefing, Time & Scheduling**: Time-of-day greetings, daily status briefings, local time and date, world clock across 40+ cities, non-blocking background countdown timers, voice reminders, stopwatch, and Pomodoro focus sessions.
- **Productivity & Utilities**: Persistent timestamped notes (`scai_notes.txt`), JSON-backed to-do list (`scai_data.json`), safe offline spoken math evaluator, unit converter (temperature, length, weight, data, speed), clipboard read/write/clear, cryptographic password generator, voice dictation, and quick text-editing shortcuts.
- **System, Hardware & Power Control**: System volume and mute, laptop display brightness, media transport controls (play/pause/next/previous/stop), full-screen screenshots and screen snipping, live diagnostics (battery, CPU, RAM, disk space, local/public IP, internet latency, ping), and confirmation-gated power actions (lock, sleep, restart, shutdown, cancel shutdown).
- **Window & Browser Automation**: Window minimize, maximize, snap left/right, switch, close, Task View, virtual desktop management, plus browser tabs, history, downloads, incognito, navigation, scrolling, zoom, and fullscreen controls.
- **Applications, Folders & File Search**: Launches 25+ built-in Windows tools and Settings pages without configuration, opens standard user directories (`Downloads`, `Documents`, `Desktop`, `Pictures`, `Music`, `Videos`, `Screenshots`), searches files across user folders, launches configured desktop apps, and closes apps by process name.
- **Web, Search & Developer Shortcuts**: Single-utterance search across Google, YouTube, GitHub, Stack Overflow, Amazon, Reddit, Google Images, and Google Scholar; direct website and domain launcher; Wikipedia summaries; Google Maps locations and directions; dictionary definitions; Google Translate; news, stock, and crypto lookups; localhost port launcher; and Git status checks.
- **Communication & Media**: Automated Gmail composition, pre-filled WhatsApp Web messaging, Spotify playlist launching, movie platform shortcuts, and YouTube channel shortcuts.
- **Modes, Voice & Maintenance**: Preset `work`, `study`, and `entertainment` workspace modes; runtime voice switching (`David`/`Zira`) and speech rate control; silent wake-word `standby` mode; timed `sleep`; Windows temporary file cleanup; Recycle Bin emptying; and offline jokes, quotes, facts, coin flip, dice roll, random numbers, and Rock-Paper-Scissors.

## Project Structure

```text
Desktop-Assistant-SCAI/
├── da-SCAI.py        # Main assistant script, handlers, and command dispatcher
├── SFX/              # WAV sound effects for assistant state cues
│   ├── exit.wav
│   ├── listening.wav
│   ├── recognizing.wav
│   ├── say_again.wav
│   ├── system_ready.wav
│   └── wishme.wav
├── README.md         # Project overview, configuration, and command reference
└── REQUIREMENTS.md   # Dependencies and system requirements
```

## Installation

1. Clone the repository:

   ```bash
   git clone https://github.com/pingakshgaur/Desktop-Assistant-SCAI.git
   cd Desktop-Assistant-SCAI
   ```

2. Install the required packages (see [REQUIREMENTS.md](REQUIREMENTS.md) for versions and details):

   ```bash
   pip install pyttsx3 SpeechRecognition PyAudio PyAutoGUI wikipedia
   ```

3. Enable microphone access in Windows privacy settings.

## Configuration

Edit the configuration constants at the top of `da-SCAI.py` to match your environment:

- **Voice & Speech**: `VOICE_INDEX` (`0` = David, `1` = Zira), `DEFAULT_SPEECH_RATE`, `DEFAULT_SPEECH_VOLUME`, and `RECOGNITION_LANGUAGE`.
- **Desktop Applications**: Update local executable and folder paths in `APP_PATHS` (`browser`, `discord`, `chrome`, `brave`, `firefox`, `edge`, `spotify`, `vscode`, `vlc`, `steam`, `obs`, `notion`, `slack`, `zoom`, `teams`, `postman`, `movies_folder`).
- **Taskbar Shortcuts**: Set `VSCODE_TASKBAR_KEY` and `WHATSAPP_TASKBAR_KEY` to their pinned positions on the Windows taskbar.
- **Email & Messaging**: Configure `USER_EMAIL`, `EMAIL_CONTACTS`, `GMAIL_COMPOSE_COORDS` (default `(185, 261)` for 1920x1080), and `WHATSAPP_CONTACTS`.
- **Media Shortcuts**: Customize `YOUTUBE_CHANNELS` and `SPOTIFY_PLAYLISTS`.

## Usage

Run the assistant from the repository root:

```bash
python da-SCAI.py
```

Say **"help me"** or **"list commands"** at any time to print the command guide in the console.

### Voice Command Reference

| Category | Example Commands |
| --- | --- |
| **Briefing & Time** | `"daily briefing"`, `"what is the time"`, `"what is the date"`, `"time in Tokyo"`, `"weather in London"` |
| **Timers & Reminders** | `"set a timer for 5 minutes"`, `"remind me in 10 minutes to take a break"`, `"start stopwatch"`, `"start pomodoro"` |
| **Notes & Tasks** | `"take a note buy groceries"`, `"read my notes"`, `"add task finish report"`, `"show my tasks"`, `"complete task 1"` |
| **Math & Conversion** | `"calculate 25 times 14"`, `"15 percent of 200"`, `"square root of 256"`, `"convert 100 celsius to fahrenheit"` |
| **Clipboard & Typing** | `"read clipboard"`, `"copy hello to clipboard"`, `"generate a 20 character password"`, `"type hello world"` |
| **System & Diagnostics** | `"battery status"`, `"CPU usage"`, `"RAM usage"`, `"disk space"`, `"system info"`, `"what is my IP"`, `"check internet"` |
| **Audio, Display & Media** | `"volume up"`, `"mute volume"`, `"increase brightness"`, `"play pause"`, `"next track"`, `"take a screenshot"` |
| **Power Controls** | `"lock screen"`, `"put computer to sleep"`, `"restart computer"`, `"shut down computer"`, `"cancel shutdown"` |
| **Windows & Browser** | `"minimize window"`, `"snap window left"`, `"new virtual desktop"`, `"new tab"`, `"close tab"`, `"zoom in"`, `"scroll down"` |
| **Apps, Folders & Files** | `"open Notepad"`, `"open Task Manager"`, `"open Downloads"`, `"find file resume"`, `"open VS Code"`, `"close Chrome"` |
| **Web & Developer** | `"open GitHub"`, `"open localhost 8080"`, `"ping google.com"`, `"check git status"`, `"open example.com"` |
| **Search & Knowledge** | `"search GitHub for FastAPI"`, `"play lo fi beats on YouTube"`, `"define resilience"`, `"translate hello to Spanish"`, `"directions to India Gate"`, `"who is Albert Einstein"` |
| **Communication** | `"send email"`, `"send WhatsApp message"` |
| **Modes & Assistant** | `"work mode"`, `"study mode"`, `"change voice"`, `"speak faster"`, `"standby mode"`, `"sleep for 30 seconds"`, `"exit"` |
| **Maintenance & Fun** | `"clear temporary files"`, `"empty recycle bin"`, `"tell me a joke"`, `"flip a coin"`, `"roll two dice"`, `"rock paper scissors"` |

## Platform Notes

- Built for **Windows** using `sapi5`, `winsound`, `os.startfile`, `ctypes.windll`, PowerShell CIM/WMI queries, and Windows keyboard shortcuts.
- Destructive or system-level actions (shutdown, restart, sleep, closing apps, clearing notes/tasks) require explicit voice confirmation before executing.
- GUI-automated actions (Gmail compose and temporary file cleanup) depend on active window focus and screen coordinates calibrated to your display.
