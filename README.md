# Desktop Assistant SCAI

Desktop Assistant SCAI is a voice-controlled Windows desktop assistant written in Python. It combines speech recognition, text-to-speech synthesis, browser control, and GUI automation to execute everyday tasks through spoken commands.

## Features

- **Voice Recognition & Speech Feedback**: Captures English voice commands using Google Speech Recognition and responds via Windows SAPI5 text-to-speech (`David` and `Zira` voices) with WAV audio cues.
- **Web Search & Lookups**: Searches Google and YouTube, looks up locations on Google Maps, checks current weather reports, and reads Wikipedia summaries.
- **Application & Website Launching**: Opens desktop applications (VS Code, WhatsApp, Discord, Spotify, Chrome, Brave, Calculator, System Settings) and websites (YouTube, Gmail, Google Drive, Amazon, Instagram, Netflix, Amazon Prime Video).
- **Email Automation**: Composes and sends emails through Gmail using configured contacts and automated browser input.
- **Media Control**: Launches Spotify and opens configured playlists or resumes playback.
- **System Maintenance**: Clears Windows temporary directories (`%temp%` and `Temp`) and empties the Recycle Bin.
- **Session Controls**: Supports timed sleep intervals, runtime voice switching, and voice-triggered exit.

## Project Structure

```text
Desktop-Assistant-SCAI/
├── da-SCAI.py        # Main assistant script and command dispatcher
├── SFX/              # WAV sound effects for assistant state cues
│   ├── exit.wav
│   ├── listening.wav
│   ├── recognizing.wav
│   ├── say_again.wav
│   ├── system_ready.wav
│   └── wishme.wav
├── README.md         # Project overview and usage guide
└── REQUIREMENTS.md   # Dependencies and system requirements
```

## Installation

1. Clone the repository:

   ```bash
   git clone https://github.com/pingakshgaur/Desktop-Assistant-SCAI.git
   cd Desktop-Assistant-SCAI
   ```

2. Install the required Python packages (see [REQUIREMENTS.md](REQUIREMENTS.md) for details):

   ```bash
   pip install pyttsx3 SpeechRecognition PyAutoGUI wikipedia PyAudio
   ```

3. Ensure microphone permissions are enabled in Windows settings.

## Configuration

Update the configuration constants near the top of `da-SCAI.py` to match your system before running the assistant:

- **Voice settings**: Adjust `VOICE_INDEX` (`0` for David, `1` for Zira), `SPEECH_RATE` (`100`–`200`), and `SPEECH_VOLUME` (`0.0`–`1.0`).
- **Application paths**: Set local paths in `APP_PATHS` for `browser`, `discord`, `brave`, `chrome`, `spotify`, and `movies_folder`.
- **Taskbar shortcuts**: Set `VSCODE_TASKBAR_KEY` and `WHATSAPP_TASKBAR_KEY` to match their pinned positions on the Windows taskbar.
- **Email automation**: Configure `USER_EMAIL`, `EMAIL_CONTACTS`, and `GMAIL_COMPOSE_COORDS` (default `(185, 261)` for 1920x1080 displays). Gmail must already be signed in within your browser.
- **Media shortcuts**: Customize `YOUTUBE_CHANNELS` and `SPOTIFY_PLAYLISTS` with your preferred URLs and trigger phrases.

## Usage

Run the assistant from the repository root:

```bash
python da-SCAI.py
```

### Example Voice Commands

| Command | Action |
| --- | --- |
| "What can you do?" | Lists assistant capabilities |
| "What is the time?" | Announces the current time |
| "Weather report" | Opens current weather results in the browser |
| "Search online" | Prompts for Google or YouTube and runs a search |
| "Where is New Delhi?" | Opens the location in Google Maps |
| "Tell me about Albert Einstein" | Prompts for a topic and reads a Wikipedia summary |
| "Send email" | Prompts for recipient, subject, and body, then sends via Gmail |
| "Open YouTube" / "Open VS Code" | Launches the requested website or application |
| "Open Spotify" | Launches Spotify and optionally plays a configured playlist |
| "Watch a movie" | Prompts for Amazon Prime Video, Netflix, or local movies folder |
| "Change voice" | Switches between Microsoft David and Microsoft Zira |
| "Clear temporary files" | Cleans Windows `%temp%` and `Temp` folders |
| "Empty recycle bin" | Empties the Windows Recycle Bin |
| "Sleep" | Prompts for a duration in seconds and pauses listening |
| "Exit" | Terminates the assistant |

## Platform Notes

- Designed for **Windows** due to its use of `sapi5`, `winsound`, `os.startfile`, and Windows keyboard shortcuts (`Win+R`, `Win+S`, `Win+I`, `Win+D`).
- GUI-automated actions (Gmail compose, temporary file cleanup, Recycle Bin cleanup) rely on active window focus and screen coordinates calibrated to your display.
