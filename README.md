# JARVIS — Tamil-First Voice Assistant (தமிழ் முதன்மை குரல் உதவியாளர்)

A modular, Iron Man–inspired personal voice assistant for Windows (with macOS/Linux compatibility) built **100% with free, open-source tools and keyless/free-tier APIs**.

- **Tamil First**: Understands **Tamil (`ta-IN`)**, **English (`en-IN`)**, and **Tanglish** (Tamil written in English letters), and replies in natural spoken Tamil script (`ta-IN-ValluvarNeural` / `ta-IN-PallaviNeural`).
- **Offline-Resilient**: Google STT (`ta-IN`) with automatic `faster-whisper` (`medium`) offline fallback; `edge-tts` + `gTTS` with Piper/Coqui & `pyttsx3` fallback; local **Ollama** (`gemma3`) LLM brain with optional free-tier Gemini fallback.
- **Iron Man HUD**: Dark cyan/blue Arc Reactor WebSocket GUI (`Noto Sans Tamil`), live audio waveform, system telemetry, system tray icon, and Windows auto-start.

---

## 1. Installation

### Windows (Primary Target)
1. **Install Python 3.12** from [python.org](https://www.python.org/downloads/) (check *"Add Python to PATH"*).
2. **Clone / open the project folder** and create a virtual environment:
   ```powershell
   cd C:\Users\Dell\OneDrive\Desktop\Jarvis
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install --upgrade pip
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
3. **Verify Tamil Speech & Voice**:
   ```powershell
   .\.venv\Scripts\python.exe tamil_test.py
   ```

### macOS / Linux Notes
- Install PortAudio first (`brew install portaudio` on macOS, `sudo apt install portaudio19-dev python3-pyaudio espeak-ng` on Ubuntu/Debian).
- Create `.venv` with `python3 -m venv .venv` and install `requirements.txt`.
- Volume/Recycle Bin/WinReg features automatically skip or use platform tools (`osascript`, `xdg-open`, `systemctl`).

---

## 2. Ollama Local AI Setup (Free, Private)

1. Download and install **Ollama** from [ollama.com](https://ollama.com).
2. Pull the default Tamil-capable model:
   ```powershell
   ollama pull gemma3
   ```
   Optional alternatives configurable in `config.yaml` (`llm.model`):
   - `ollama pull qwen2.5:7b` (strong multilingual reasoning)
   - `ollama pull llama3.2` (lightweight)
   - `ollama pull llava` (optional vision model for `"what's on my screen"`)
3. Start Ollama (if not already running in the tray):
   ```powershell
   ollama serve
   ```

---

## 3. Optional Free API Keys (`.env` / `config.yaml`)

All core skills (weather, news, Wikipedia, DuckDuckGo, calculator, currency, translation, OCR, Ollama) work **without any API key**. Optional free-tier keys:

1. Copy `.env.example` to `.env`:
   ```powershell
   copy .env.example .env
   ```
2. **Free Gemini API Fallback (`GEMINI_API_KEY`)**:
   - Visit [Google AI Studio](https://aistudio.google.com/apikey), sign in with your Google account, and click **Create API Key** (free tier).
   - Add `GEMINI_API_KEY=your_key_here` to `.env`.
3. **Gmail SMTP Sending (`JARVIS_GMAIL_ADDRESS`, `JARVIS_GMAIL_APP_PASSWORD`)**:
   - Enable 2-Step Verification on your Google Account.
   - Open [Google App Passwords](https://myaccount.google.com/apppasswords), generate a 16-character App Password for *"Mail"*.
   - Set `JARVIS_GMAIL_ADDRESS` and `JARVIS_GMAIL_APP_PASSWORD` in `.env`.

> Never commit `.env` or put real keys inside `config.yaml` if sharing your repo.

---

## 4. Running JARVIS

| Mode | Command | Description |
| :--- | :--- | :--- |
| **HUD GUI + Tray + Voice** | `.\.venv\Scripts\python.exe main.py --gui` | Opens Stark Arc Reactor HUD at `http://127.0.0.1:5050` + System Tray |
| **HUD GUI + Text Backup** | `.\.venv\Scripts\python.exe main.py --gui --mode text` | HUD with keyboard/text input (no mic required) |
| **Wake Word (`Hey Jarvis`)** | `.\.venv\Scripts\python.exe main.py --mode wake` | Offline `openwakeword` detection |
| **Push-to-Talk (`Ctrl+Space`)** | `.\.venv\Scripts\python.exe main.py --mode ptt` | Hold/press `Ctrl+Space` to speak |
| **Always Listening** | `.\.venv\Scripts\python.exe main.py --mode always` | Continuous voice loop |
| **Console Text Mode** | `.\.venv\Scripts\python.exe main.py --mode text` | Fast terminal testing |
| **Enable Auto-Start** | `.\.venv\Scripts\python.exe main.py --install-autostart` | Starts silently to tray on login |
| **Remove Auto-Start** | `.\.venv\Scripts\python.exe main.py --remove-autostart` | Removes login startup entry |

**Interrupt Speech Anytime**: Say **"நிறுத்து"** / **"stop"**, press **`Esc`**, or click **`நிறுத்து / STOP`** in the HUD.

**Switch Language Anytime**: Say **"speak in English"** or **"தமிழில் பேசு"**.

---

## 5. Voice & Text Commands Reference

### Core & Memory
| Category | Tamil | Tanglish | English |
| :--- | :--- | :--- | :--- |
| **Time** | மணி என்ன / நேரம் என்ன | mani enna / neram enna | what time is it |
| **Date** | இன்றைய தேதி என்ன | innaiku enna naal | today's date |
| **Remember Fact** | நினைவில் வைத்துக்கொள் என் பைக் சாவி டிராயரில் உள்ளது | en bike key drawer la irukku nu nyabagam vechiko | remember that my bike key is in the drawer |
| **Recall Fact** | என் பைக் சாவி எங்கே உள்ளது | bike key enga irukku | where is my bike key |
| **User Name** | என் பெயர் அரவிந்த் / என் பெயர் என்ன | en peru Aravind / en peru enna | my name is Aravind / what is my name |
| **Forget** | பைக் சாவி நினைவை அழி | marandhudu | forget my bike key |

### Info & Web
| Category | Tamil | Tanglish | English |
| :--- | :--- | :--- | :--- |
| **Weather** | வானிலை எப்படி | vanilai eppadi | weather / weather in Madurai |
| **News** | செய்திகள் / தலைப்புச் செய்திகள் | seithi / today news | news headlines |
| **Wikipedia** | விக்கிபீடியா திருவள்ளுவர் | Tirukkural pathi sollu | wikipedia Alan Turing |
| **Dictionary** | அர்த்தம் என்ன resilience | artham enna | meaning of resilience |
| **Jokes / Quotes / Facts** | ஜோக் சொல் / பொன்மொழி / தகவல் சொல் | joke sollu / fact sollu | tell me a joke / quote / fun fact |
| **Currency / Units** | 100 டாலர் ரூபாய் மாற்று | usd to inr | convert 100 USD to INR / 10 km to miles |
| **Calculator** | 25 கூட்டல் 17 | calculate pannu 12 * 8 | calculate 12 times 5 |
| **Translate** | தமிழில் மொழிபெயர் good morning | tamil la sollu good morning | translate to Tamil how are you |
| **Cricket** | கிரிக்கெட் ஸ்கோர் | cricket score | live cricket scores |
| **Network & IP** | இணைய வேகம் / என் ஐபி | speed test / my ip | internet speed / my IP address |
| **Web Search** | தேடு தமிழ்நாடு | search pannu AI news | search for Python 3.12 |
| **Open YouTube / Play** | யூடியூப் திற / பாட்டு போடு முன்பே வா | youtube thira / pattu podu | open youtube / play song on youtube |
| **Open / Summarize Site** | கூகுள் திற / பக்கத்தை சுருக்கு `<url>` | website thira | open github / summarize webpage `<url>` |

### Productivity & Communication
| Category | Tamil | Tanglish | English |
| :--- | :--- | :--- | :--- |
| **Daily Briefing** | காலை வணக்கம் | kaalai vanakkam | good morning / daily briefing |
| **Notes & To-Do** | குறிப்பு எடு `<text>` / பட்டியலில் சேர் `<task>` | note pannu / todo add pannu | take a note / add task / todo list |
| **Timers & Alarms** | 30 வினாடி டைமர் / அலாரம் 7:30 | alarm vai / timer vai | set timer for 5 minutes / set alarm for 7 am |
| **Events** | நிகழ்வு சேர் `<title>` / நிகழ்வுகள் என்ன | event add pannu | add event / list events |
| **Clipboard / Tools** | கிளிப்போர்டு படி / கடவுச்சொல் உருவாக்கு / கியூஆர் கோடு `<url>` | clipboard padi / qr code podu | read clipboard / generate password / qr code |
| **WhatsApp** *(confirms)* | வாட்ஸ்அப் அனுப்பு +91... வணக்கம் | whatsapp anuppu | send whatsapp to +91... hello |
| **Email** *(confirms)* | மின்னஞ்சல் அனுப்பு user@mail.com ... | email anuppu | send email to user@mail.com ... |

### System, Media, Vision & Fun
| Category | Tamil | Tanglish | English |
| :--- | :--- | :--- | :--- |
| **Apps & Files** | நோட்பேட் திற / கோப்பைத் தேடு `<name>` / குப்பைத் தொட்டி காலி செய் | app open pannu / file thedu | open notepad / close chrome / empty recycle bin |
| **Hardware & Stats** | சத்தம் அதிகரி / வெளிச்சம் 70 / ஸ்கிரீன்ஷாட் / பேட்டரி / சிபியு / வைஃபை | volume kootu / screenshot edu | volume down / brightness 80 / screenshot / battery / system stats / webcam photo |
| **Power** *(confirms)* | திரையைப் பூட்டு / ஸ்லீப் / ஷட்டவுன் / ரீஸ்டார்ட் | lock pannu / shutdown pannu | lock screen / sleep mode / shutdown / restart |
| **Dictation** | டிக்டேஷன் மோட் / எழுது `<text>` | dictation mode / type pannu | dictation mode / type this hello |
| **Music & Read Aloud** | இசை போடு / அடுத்த பாட்டு / உரக்கப் படி `<text>` | local pattu podu / sathama padi | play local music / pause music / read aloud |
| **Vision (OCR / LLaVA)** | திரையில் என்ன இருக்கிறது / திரையைப் படி | screen la enna irukku | what's on my screen / ocr / read camera text |
| **Fun & Easter Eggs** | கதை சொல் / விடுகதை / நாணயம் சுண்டு / நிலை அறிக்கை / பார்ட்டி மோட் | kathai sollu / toss podu | tell me a story / riddle / flip a coin / roll dice / status report / run diagnostics / party mode |
| **Smart Reasoning** | கிளிப்போர்டை சுருக்கு / கோடை விளக்கு / மின்னஞ்சல் வரை | clipboard summarize pannu | summarize clipboard / explain code / draft email |
| **PDF & Documents** | pdf சுருக்கு `<file>` / ஆவணம் படி | pdf summarize pannu `<file>` | summarize pdf `<file>` / ask pdf `<file>` |
| **YouTube Summarizer** | இந்த யூடியூப் வீடியோவை சுருக்கு `<url>` | youtube video summarize pannu | summarize youtube video `<url>` |
| **Browser Automation** | வெப்சைட் தகவல் எடு `<url>` | auto browse `<url>` | extract from `<url>` / auto search `<topic>` |
| **Routines / Macros** | கோடிங் மோட் / படிப்பு மோட் / வேலை மோட் / இரவு மோட் | coding mode on pannu | coding mode / study mode / work mode / night mode |
| **Email Inbox & Reply** | படிக்காத மின்னஞ்சல்கள் / மின்னஞ்சலுக்கு பதில் அனுப்பு | unread email padi / email reply pannu | check my emails / reply to latest email |
| **Proactive Monitor** | கணினி ஆரோக்கியம் / எச்சரிக்கை இயக்கு / நிறுத்து | system health check | system health / enable monitor / disable monitor |
| **Offline Tamil Voice** | ஆஃப்லைன் தமிழ் குரல் | offline tamil voice | check offline voice / setup offline voice |
| **Personal Agent Ops** | போல்டர் உருவாக்கு / கோப்பு உருவாக்கு / டவுன்லோட்ஸ் ஒழுங்குபடுத்து / கட்டளையை இயக்கு | folder create pannu / open pannu | create folder / create file / organize downloads / open `<app/folder>` / close `<app/folder>` |
| **Screen-Click & Error Fix** | பட்டனை கிளிக் செய் `<text>` / பிழையை விளக்கு | click pannu `<text>` | click `<button>` / explain screen error |
| **Telegram Remote** | டெலிகிராம் தொடங்கு / நிறுத்து | telegram start pannu | start telegram bot / stop telegram bot / telegram status |
| **Clipboard History** | கிளிப்போர்டு வரலாறு / தேடு | clipboard history kaattu | clipboard history / search clipboard / paste clipboard `<N>` |
| **Focus / Pomodoro** | focus mode போடு / நிறுத்து | focus mode podu | focus mode `25` / pomodoro status / stop focus mode |
| **Expense Tracker** | இன்று டீக்கு 30 ரூபாய் செலவு / இந்த மாத செலவு | selavu evlo / month selavu | spent 250 on lunch / monthly expenses / today's expenses |
| **Meeting Recorder** | மீட்டிங் ரெக்கார்ட் செய் / ரெக்கார்டிங் நிறுத்து | meeting record pannu | record meeting / stop recording |
| **Birthdays & Auto-Briefing** | பிறந்தநாள் சேர் ரவி 05-14 / தானியங்கி காலை வணக்கம் 08:00 | birthday add pannu | add birthday Ravi 05-14 / list birthdays / schedule briefing 08:00 |
| **Duplicate Finder** | duplicate files கண்டுபிடி / நகல் கோப்புகளை அழி | duplicate files kandupidi | find duplicate files / clean duplicate files |
| **Contacts & Name Messaging** | தொடர்பு சேமி ரவி +91... / ரவிக்கு வணக்கம் வாட்ஸ்அப் அனுப்பு | contact save pannu Ravi +91... / Ravi ku vanakkam nu whatsapp anuppu | save contact Ravi +91... / send whatsapp to Ravi saying hello / list contacts |
| **Programming Assistant** | கோட் சரிசெய் / பைதான் ப்ராஜெக்ட் உருவாக்கு / கிட் ஸ்டேட்டஸ் / ரெஜெக்ஸ் | code ezhuthu / debug pannu / git status | debug code / generate code / convert code to JS / git status / commit message / run pytest / create python project MyApp / regex for email |

---

## 6. How to Add a New Skill Plugin

Create any new `.py` file inside `skills/` exposing `register()` — `skills/__init__.py` auto-loads it on startup with zero edits to `core/`:

```python
from typing import Any
from skills import SkillSpec

def handle(query: str, context: dict[str, Any]) -> str:
    lang = context.get("lang", "ta")
    try:
        return "வணக்கம் சார்!" if lang == "ta" else "Hello Sir!"
    except Exception:
        return "மன்னிக்கவும் சார், சிறிய சிக்கல்." if lang == "ta" else "Sorry Sir, an error occurred."

def register() -> SkillSpec:
    return SkillSpec(
        name="my_skill",
        description="Describe what this skill does.",
        keywords={
            "ta": ["தமிழ் கட்டளை"],
            "tanglish": ["tanglish command"],
            "en": ["english command"],
        },
        handler=handle,
        priority=2,
    )
```

---

## 7. Running Unit Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

---

## 8. Troubleshooting

- **`PyAudio` install error or missing microphone**:
  - Windows Python 3.12 has prebuilt wheels (`PyAudio==0.2.14`). If `PyAudio` still fails on your machine, JARVIS automatically falls back to `sounddevice` for mic capture.
  - Check Windows *Settings -> Privacy & security -> Microphone* and ensure desktop apps are allowed.
- **Garbled Tamil characters (`???` or boxes) in Windows Terminal / PowerShell**:
  - JARVIS forces `CP65001` UTF-8 in `core/config.py`. If your terminal font lacks Tamil glyphs, use **Windows Terminal** and install **Noto Sans Tamil** (from [fonts.google.com/noto/specimen/Noto+Sans+Tamil](https://fonts.google.com/noto/specimen/Noto+Sans+Tamil)) or select `Nirmala UI` / `Consolas` fallback.
- **`edge-tts` fails with 403 or network error**:
  - Ensure `edge-tts>=7.4.2` (`pip install -U edge-tts`). JARVIS also automatically falls back to `gTTS` (`ta`), and offline to local Piper (if configured in `config.yaml`) or `pyttsx3` (English).
- **Ollama says model not found**:
  - Run `ollama pull gemma3` and verify `ollama list` shows `gemma3`.
- **`.venv\Scripts\python.exe : The module '.venv' could not be loaded`**:
  - First `cd C:\Users\Dell\OneDrive\Desktop\Jarvis` and use `.\.venv\Scripts\python.exe`.
