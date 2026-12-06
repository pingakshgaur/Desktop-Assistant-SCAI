"""Desktop Assistant SCAI.

A Windows voice-controlled desktop assistant that uses speech recognition,
text-to-speech, and GUI automation to perform web searches, launch
applications, send emails, manage media playback, and run routine system tasks.
"""

from __future__ import annotations

import datetime
import os
import re
import webbrowser
from pathlib import Path
from urllib.parse import quote_plus
from winsound import SND_ASYNC, PlaySound

import pyautogui
import pyttsx3
import speech_recognition as sr
import wikipedia

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

# Speech synthesis settings (Windows SAPI5 voices: 0 = David, 1 = Zira)
VOICE_INDEX = 1
SPEECH_RATE = 130  # Words per minute (recommended range: 100-200)
SPEECH_VOLUME = 1.0  # Volume level (range: 0.0-1.0)
RECOGNITION_LANGUAGE = "en-in"

# Sound effect file paths
SFX_DIR = Path(__file__).resolve().parent / "SFX"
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
    "spotify": r"C:\Path\To\Spotify\Spotify.exe",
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

# Number of sentences to read from Wikipedia summaries
WIKIPEDIA_SENTENCES = 3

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

# ---------------------------------------------------------------------------
# Voice Command Trigger Phrases
# ---------------------------------------------------------------------------

HOW_ARE_YOU_PHRASES = (
    "hey how are you",
    "how are you",
    "hello",
    "hi",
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
)

SEND_EMAIL_PHRASES = (
    "send email",
    "send me an email",
    "email to",
    "email me",
    "can you send an email",
    "could you send an email",
    "can you send me an email",
    "could you send me an email",
    "send an email to someone",
)

MOVIE_PHRASES = (
    "watch movie",
    "movie",
    "watch a movie",
    "i want to watch a movie",
    "i want to watch movie",
    "can we watch a movie",
    "could we watch a movie",
    "can we watch movie",
    "could we watch movie",
    "let's watch a movie",
    "let's watch movie",
)

WEATHER_PHRASES = (
    "weather",
    "weather report",
    "weather reports",
    "tell me the weather",
    "tell me the weather report",
    "tell me the weather reports",
    "what is the weather",
    "what is the weather report",
    "what is the weather reports",
    "how is the weather",
    "how is the weather report",
    "how is the weather reports",
)

TIME_PHRASES = (
    "the time",
    "tell me the time",
    "what is the time",
    "what's the time",
    "can you tell me the time",
    "could you tell me the time",
    "do you know the time",
    "do you have the time",
    "could you please tell me the time",
    "can you please tell me the time",
)

CALCULATOR_PHRASES = (
    "open calculator",
    "calculator",
    "start calculator",
    "launch calculator",
    "can you open calculator",
    "could you open calculator",
    "can you start calculator",
    "could you start calculator",
    "can you launch calculator",
    "could you launch calculator",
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
    "can you find location of",
    "could you find location of",
    "can you find the location of",
    "could you find the location of",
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
    "change to another tone",
    "switch to another tone",
)

VSCODE_PHRASES = (
    "open vs code",
    "open visual studio code",
    "start vs code",
    "start visual studio code",
    "launch vs code",
    "launch visual studio code",
    "can you open vs code",
    "could you open vs code",
    "can you open visual studio code",
    "could you open visual studio code",
    "can you start vs code",
    "could you start vs code",
    "can you start visual studio code",
    "could you start visual studio code",
    "can you launch vs code",
    "could you launch vs code",
    "can you launch visual studio code",
    "could you launch visual studio code",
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
    "remove all temporary files",
    "remove all temp files",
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

SLEEP_PHRASES = (
    "sleep",
    "go away",
    "don't disturb",
    "rest",
    "nap",
    "wait",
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
    "leave",
    "end",
    "stop",
    "break",
    "close",
    "discontinue",
    "shutdown",
    "shut down",
    "abort",
    "hang up",
    "log off",
    "logoff",
    "sign out",
    "signout",
    "goodbye",
    "bye",
    "see you later",
    "see ya later",
    "see you",
    "see ya",
)

# Filler phrases stripped before issuing web, location, or Wikipedia queries
GOOGLE_FILLER_PHRASES = (
    "could you please",
    "please look for",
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
# Voice Engine Initialization
# ---------------------------------------------------------------------------

engine = pyttsx3.init("sapi5")
voices = engine.getProperty("voices")
current_voice_index = VOICE_INDEX

if voices and 0 <= current_voice_index < len(voices):
    engine.setProperty("voice", voices[current_voice_index].id)
engine.setProperty("rate", SPEECH_RATE)
engine.setProperty("volume", SPEECH_VOLUME)

# ---------------------------------------------------------------------------
# Core Utility Functions
# ---------------------------------------------------------------------------


def play_sfx(name: str) -> None:
    """Play a configured sound effect asynchronously if the file exists."""
    sfx_path = SFX_FILES.get(name)
    if sfx_path and sfx_path.is_file():
        PlaySound(str(sfx_path), SND_ASYNC)


def speak(text: str) -> None:
    """Convert text to speech and play it synchronously."""
    engine.say(text)
    engine.runAndWait()


def respond(message: str, spoken_text: str | None = None) -> None:
    """Print a response to the console and speak it aloud."""
    print(message)
    speak(spoken_text if spoken_text is not None else message)


def matches_any(query: str, phrases: tuple[str, ...]) -> bool:
    """Return True if any trigger phrase matches on word boundaries in query."""
    return any(re.search(rf"\b{re.escape(phrase)}\b", query) for phrase in phrases)


def clean_query(query: str, filler_phrases: tuple[str, ...]) -> str:
    """Remove filler phrases from a voice query and normalize whitespace."""
    cleaned = query
    for phrase in sorted(filler_phrases, key=len, reverse=True):
        cleaned = re.sub(rf"\b{re.escape(phrase)}\b", " ", cleaned)
    return " ".join(cleaned.split())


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


# ---------------------------------------------------------------------------
# Assistant Capabilities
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

    # Windows TTS pronounces "SCAI" more clearly when spoken as "SKY".
    print(f"\n{greeting}.")
    print("I am SCAI, your personal assistant. How may I assist you?")
    speak(f"{greeting}. I am SKY, your personal assistant. How may I assist you?")


def take_command() -> str:
    """Capture microphone audio and return the recognized speech as text."""
    recognizer = sr.Recognizer()

    with sr.Microphone() as source:
        print("\nListening...")
        speak("Listening")
        play_sfx("listening")

        recognizer.pause_threshold = 0.8
        recognizer.energy_threshold = 290
        recognizer.phrase_threshold = 0.3
        recognizer.adjust_for_ambient_noise(source)
        audio = recognizer.listen(source)

    try:
        print("Recognizing...\n")
        speak("Recognizing")
        play_sfx("recognizing")
        query = recognizer.recognize_google(audio, language=RECOGNITION_LANGUAGE)
        print(f"User: {query}\n")
        return query
    except sr.UnknownValueError:
        print("I did not catch that. Please say it again.")
        speak("I did not catch that. Please say it again.")
        play_sfx("say_again")
        return ""
    except sr.RequestError:
        respond(
            "Speech recognition service is unavailable. Check your internet connection."
        )
        play_sfx("say_again")
        return ""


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


def play_movie() -> None:
    """Prompt for a streaming platform or local folder and open it."""
    respond("Which platform would you like to use to watch a movie?")
    platform = take_command().lower()
    if not platform:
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

    if matches_any(platform, prime_triggers):
        respond("Opening Amazon Prime Video...")
        webbrowser.open("https://primevideo.com")
    elif matches_any(platform, netflix_triggers):
        respond("Opening Netflix...")
        webbrowser.open("https://netflix.com")
    elif matches_any(platform, local_triggers):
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


def search_wikipedia() -> None:
    """Prompt for a topic and read a concise summary from Wikipedia."""
    respond("What topic should I search on Wikipedia?")
    raw_query = take_command().lower()
    topic = clean_query(raw_query, WIKIPEDIA_FILLER_PHRASES)
    if not topic:
        return

    respond(f"Searching Wikipedia for {topic.title()}...")
    try:
        summary = wikipedia.summary(topic, sentences=WIKIPEDIA_SENTENCES)
        respond(
            f"According to Wikipedia:\n{summary}", f"According to Wikipedia, {summary}"
        )
    except wikipedia.exceptions.DisambiguationError:
        respond(
            f"Multiple Wikipedia articles match '{topic}'. Please be more specific."
        )
    except wikipedia.exceptions.PageError:
        respond(f"No Wikipedia article was found for '{topic}'.")
    except (wikipedia.exceptions.WikipediaException, OSError):
        respond("Unable to retrieve information from Wikipedia at this time.")


def toggle_voice() -> None:
    """Switch between available Windows SAPI5 voices (David and Zira)."""
    global current_voice_index

    if len(voices) < 2:
        respond("Only one system voice is available.")
        return

    respond("Changing voice...")
    if current_voice_index == 1:
        current_voice_index = 0
        voice_name = "David"
    else:
        current_voice_index = 1
        voice_name = "Zira"

    engine.setProperty("voice", voices[current_voice_index].id)
    respond(f"Voice changed to {voice_name}.")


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
    """Open and empty the Windows Recycle Bin via GUI automation."""
    respond("Emptying the Recycle Bin...")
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


def handle_sleep() -> None:
    """Pause the assistant for a user-specified duration in seconds."""
    respond("How many seconds should I sleep for?")
    duration_query = take_command().lower()
    match = re.search(r"\d+", duration_query)
    if not match:
        respond("Could not determine the duration. Please repeat the command.")
        return

    seconds = int(match.group())
    respond(f"Sleeping for {seconds} seconds.")
    pyautogui.sleep(seconds)


# ---------------------------------------------------------------------------
# Command Dispatcher
# ---------------------------------------------------------------------------


def handle_command(query: str) -> bool:
    """Process a single voice command. Returns False to exit the main loop."""
    # Conversational responses
    if matches_any(query, HOW_ARE_YOU_PHRASES):
        respond("I am doing well. How may I assist you?")

    elif matches_any(query, YOUR_DAY_PHRASES):
        respond("It has been a productive day so far. Thank you for asking.")

    elif matches_any(query, CAPABILITIES_PHRASES):
        respond(
            "I can open applications and websites, search Google, YouTube, "
            "Google Maps, and Wikipedia, check the time and weather, send "
            "emails, play Spotify playlists, and perform basic system cleanup."
        )

    elif matches_any(query, THANK_YOU_PHRASES):
        respond("You are welcome. It is my pleasure to assist you.")

    # Productivity and utilities
    elif matches_any(query, SEND_EMAIL_PHRASES):
        handle_email_command()

    elif matches_any(query, MOVIE_PHRASES):
        play_movie()

    elif matches_any(query, WEATHER_PHRASES):
        respond("Opening current weather reports...")
        webbrowser.open_new_tab("https://www.google.com/search?q=weather+reports+now")

    elif matches_any(query, TIME_PHRASES):
        now = datetime.datetime.now()
        respond(
            f"The current time is {now:%H:%M}.",
            f"The current time is {now.hour} {now.minute:02d}.",
        )

    elif matches_any(query, CALCULATOR_PHRASES):
        respond("Opening Calculator...")
        pyautogui.hotkey("win", "s")
        pyautogui.write("calculator")
        pyautogui.press("enter")
        respond("You may begin your calculations. I will pause for two minutes.")
        pyautogui.sleep(120)

    elif matches_any(query, CHANGE_VOICE_PHRASES):
        toggle_voice()

    # Applications and websites (checked before generic search triggers)
    elif matches_any(
        query, ("open youtube", "open youtube.com", "open youtube dot com")
    ):
        webbrowser.open("https://www.youtube.com")
        respond("Opening YouTube...")

    elif matches_any(query, ("open discord",)):
        launch_path("discord", "Discord")

    elif matches_any(query, VSCODE_PHRASES):
        pyautogui.hotkey("win", VSCODE_TASKBAR_KEY)
        respond("Opening Visual Studio Code...")

    elif matches_any(query, ("open whatsapp", "open whats app", "open what's app")):
        pyautogui.hotkey("win", WHATSAPP_TASKBAR_KEY)
        respond("Opening WhatsApp...")

    elif matches_any(query, ("open amazon", "amazon.in", "amazon dot in")):
        webbrowser.open("https://www.amazon.in")
        respond("Opening Amazon...")

    elif matches_any(query, ("open instagram",)):
        webbrowser.open("https://www.instagram.com")
        respond("Opening Instagram...")

    elif matches_any(query, ("open settings", "open setting")):
        pyautogui.hotkey("win", "i")
        respond("Opening System Settings...")

    elif matches_any(query, ("open brave browser", "open brave")):
        launch_path("brave", "Brave Browser")

    elif matches_any(query, ("open drive", "open google drive")):
        respond("Opening Google Drive...")
        webbrowser.open("https://drive.google.com")

    elif matches_any(query, ("open gmail", "open google mail", "open g mail")):
        respond("Opening Gmail...")
        webbrowser.open("https://mail.google.com")

    elif matches_any(query, ("open chrome",)):
        launch_path("chrome", "Google Chrome")

    elif matches_any(query, ("open spotify",)):
        if handle_spotify():
            return False

    # YouTube channel shortcuts
    elif any(matches_any(query, triggers) for triggers, _ in YOUTUBE_CHANNELS.values()):
        for channel_name, (triggers, url) in YOUTUBE_CHANNELS.items():
            if matches_any(query, triggers):
                respond(f"Opening {channel_name}'s YouTube channel...")
                webbrowser.open(url)
                break

    # Online search and lookups
    elif matches_any(query, LOCATION_PHRASES):
        search_location(query)

    elif matches_any(query, WIKIPEDIA_PHRASES):
        search_wikipedia()

    elif matches_any(query, SEARCH_PHRASES):
        search_online()

    # System maintenance
    elif matches_any(query, TEMP_FILES_PHRASES):
        clear_temp_files()

    elif matches_any(query, RECYCLE_BIN_PHRASES):
        empty_recycle_bin()

    # Power and lifecycle controls
    elif matches_any(query, SLEEP_PHRASES):
        handle_sleep()

    elif matches_any(query, EXIT_PHRASES):
        respond(
            "Terminating now. Run the script again whenever you need assistance. Goodbye."
        )
        play_sfx("exit")
        return False

    return True


def main() -> None:
    """Initialize startup audio cues, greet the user, and run the command loop."""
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


if __name__ == "__main__":
    main()
