# HOROWA AI
A sci-fi voice assistant for Windows with Gemini, ChatGPT, Claude, and local Ollama support.

## 🌟 Features

### 🎤 Voice & Speech
- **Hotword Detection:** "Hey Horowa" wake-word activation with offline Vosk recognition or Google Speech Recognition fallback
- **Wake Word Calibration:** Multi-sample training to personalize voice recognition for your voice
- **Text-to-Speech:** Real-time speech synthesis using pyttsx3/SAPI5 (David/Zira voices)
- **Streaming Responses:** Token-by-token typewriter effect for smooth, natural-feeling output reveal
- **Voice Mode:** Immersive full-screen panel with animated AI orb showing state (Idle, Listening, Thinking, Speaking)
- **Live Waveform:** Visual amplitude feedback during voice input
- **Voice Transcription:** Automatic conversion of speech to text

### 🧠 Multi-Model AI
- **Online Providers:** Google Gemini, OpenAI (ChatGPT), Anthropic (Claude)
- **Offline Mode:** Local Ollama integration for private, internet-free inference
- **Model Switching:** Toggle between online and offline with a single click
- **Model Management:** Pull, register from HuggingFace GGUF, delete, and manage models directly in the GUI
- **Per-Model Configuration:** Each model carries its own complete settings:
  - System prompt (offline inference only)
  - Temperature, top-p, top-k, repeat penalty for output quality
  - Context length (up to 32k tokens)
  - GPU layer allocation and CPU thread count
  - Keep-alive duration and seed control
  - Max output tokens and batch size

### 💬 Chat & Conversation
- **Message Bubbles:** Role-specific visual styles (user, assistant, system) with distinct colors
- **Message Actions:** Copy, edit, regenerate, delete, or speak any message with hover-reveal controls
- **Persistent Chat History:** All conversations saved as JSON; auto-titled from first user message
- **Recent Chats Panel:** Quick access to past conversations with one-click restore
- **Welcome Screen:** Time-of-day greeting, quick-action cards (Brainstorm, Write code, Summarize, Explain)
- **Thinking Indicator:** Animated status when AI is processing (online mode with Claude)
- **Chat Management:** Create, delete, and switch between multiple concurrent conversations

### ⚙️ Automation & Tools
**App & Web Control:**
- App Launcher: Open any Windows application by name
- URL Handler: Open websites and URLs
- Web Search: Search Google and open results
- Browser Control: New tab/window, close tab, refresh page

**File & Folder Operations:**
- Read files with preview
- Write/create files with user approval
- List folder contents
- Create folders with user approval

**System Information:**
- Battery status and charge level
- CPU usage (real-time %)
- RAM usage and available memory
- Disk space and free space

**Input & Output:**
- Type text into any active window
- Read system clipboard
- Write to system clipboard

**Media & Audio:**
- Play/pause media
- Next/previous track
- Volume up/down/mute
- Adjust system volume (0–100%)
- Set reminders with spoken alerts

**Advanced Tools:**
- Vision: Screenshot capture and AI scene description
- Shell Commands: Execute safe Windows shell commands (read-only)
- Tool Approval Gate: User confirmation required for write/command operations

### 🎨 User Interface
- **Responsive Design:** Adapts layout to window size (compact icon-rail sidebar on narrow screens)
- **Dark Theme:** Modern cyan-accented palette inspired by sci-fi terminals
- **Animated Orb:** Breathing, pulsing AI sphere with state-based colors (toggleable)
- **Status Badges:** Live mode indicator (Online/Offline) with color feedback
- **Toast Notifications:** Non-intrusive alerts for downloads, errors, and completions
- **Expandable Sidebar:** Chat history with active indicator and delete buttons
- **Icon Navigation:** Chat, Voice Mode, Models, Settings quick-access buttons

### 📥 Downloads & Setup
- **Integrated Download Manager:** Pause, resume, and cancel model downloads mid-transfer
- **Progress Tracking:** Real-time download speed, ETA, and percentage
- **Vosk Auto-Download:** ~40 MB offline speech engine (one-time, fully offline after)
- **Portable Ollama:** Self-contained AI engine (no system installation required)
- **First-Run Wizard:** Interactive 7-step setup guide:
  1. Welcome + overview
  2. Provider selection
  3. API key entry
  4. Model fetching & selection
  5. Vosk download (optional)
  6. Hotword training (optional)
  7. Summary & launch
- **Automatic Directory Setup:** Creates all required directories on startup

### 🔧 Settings & Customization

**API Management:**
- Secure API key storage for Gemini, OpenAI, Claude
- One-click model fetching from each provider
- Manual model name entry

**Per-Model Configuration:**
- System prompt for offline inference
- Temperature, top-p, top-k, repeat penalty tuning
- Context window size (512–32k tokens)
- GPU layer allocation (auto-detect or manual)
- CPU thread count for inference
- Seed and keep-alive duration
- Max output tokens

**Animation Toggles:**
- Sphere animation (breathing orb)
- Sonar ripple rings
- Message fade-in effects
- Button pulse on click
- Thinking scan line
- Status bar flash

**Skills Plugin System:**
- Import .py automation plugins
- Enable/disable individual skills
- Skill discovery with error reporting
- Per-skill metadata (name, description)

**Hotword Control:**
- Train wake phrase with multi-sample calibration
- Enable/disable hotword detection on startup
- Calibration confidence threshold
- Energy threshold adjustment for mic sensitivity

### 🔗 Skills Plugin System
- **Plugin Discovery:** Auto-scan and load `.py` tool plugins from the configured `tools/` folder
- **Tool Execution:** AI-driven execution of custom automation tools
- **User Approval:** Critical operations (write files, run commands) require confirmation
- **Skill Management:** Enable, disable, import, and manage plugins from Settings

## System Requirements

- **OS:** Windows 10/11
- **Python:** 3.10+
- **RAM:** 4 GB minimum (8 GB+ recommended for Ollama)
- **Disk:** ~500 MB base + model storage (1–10 GB per model)

## Setup

### Installation

1. **Install Dependencies:**
```bash
pip install -r requirements.txt
```

2. **Create Required Folders (Automatic via manager.py):**
   
   The app creates all required directories automatically on first launch. Manual folder creation is optional:
   
   **If running from source:**
   ```
   your_project_folder/
   ├── main.py
   ├── requirements.txt
   └── tools/  ← For custom Python plugins
   ```
   
   **If using compiled .exe:**
   ```
   your_exe_folder/
   ├── Horowa_AI.exe
   └── tools/  ← For custom Python plugins
   ```

3. **Launch:**
```bash
python main.py
```
   The built-in walkthrough will guide you through API key setup, model selection, Vosk download, and hotword training.

## Project Structure (Web UI Edition)
HOROWA AI is a local web application hosted inside a PyWebView desktop window.
`main.py` starts the authenticated FastAPI/python-socketio service; FastAPI serves
the offline-capable files in `frontend/`. `core/` contains provider and Ollama
logic, while `manager.py` owns application paths and persistent chat/config data.

```text
main.py                 PyWebView launcher, server startup, per-launch token
backend/                FastAPI routes, Socket.IO events, shared app state
core/                   HorowaCore, AI providers, tools, permissions, skills
frontend/
  index.html            Web UI shell
  css/                  UI styles
  js/                   API client, chat, panels, and components
  js/vendor/            Local marked, DOMPurify, and Socket.IO clients
tools/                  Callable Python tool plugins
skills_md/              Markdown instruction skills
agents_md/              Markdown subagent definitions
data/                   Config, chats, models, memory, and downloads
horowa_engine/          Portable Ollama runtime and model data
speech.py               Text-to-speech
mic_listener.py         Optional Vosk/Google hotword input
```

### Archived pre-web GUI layout
The following legacy tree is retained for historical context only; it is not the
current UI architecture.
```
horowa/
├── ENTRY POINT & CORE CONFIG
├── main.py                    # Application entry point & command pipeline
├── manager.py                 # Central import manager & file path definitions
├── design_tokens.py           # Unified color palette & typography constants
│
├── core/                      # AI Logic & Provider Management
│   ├── __init__.py
│   ├── core.py               # HorowaCore: main AI orchestrator, command routing
│   └── providers.py          # Provider adapters (Gemini, OpenAI, Anthropic, Ollama)
│
├── gui/                       # UI Components (customtkinter based)
│   ├── __init__.py
│   ├── main_GUI.py           # HorowaGUI: main window shell & layout manager
│   ├── chat_panel.py         # ChatPanel: message bubbles, chat display
│   ├── chat_box.py           # Input textbox & send button widget
│   ├── welcome_screen.py     # Welcome screen with quick-action cards
│   ├── sidebar.py            # Left sidebar: chat history navigation
│   ├── models_panel.py       # ModelsPanel: Ollama model management
│   ├── models_sidebar.py     # Per-model configuration sidebar
│   ├── settings_panel.py     # SettingsPanel: unified settings overlay
│   ├── download_panel.py     # DownloadPanel: download manager
│   ├── status_indicator.py   # StatusIndicator: Online/Offline status badge
│   ├── controls.py           # Voice mode control pills
│   └── visualizer.py         # Animated orb & waveform renderer
│
├── core/                      # AI logic, providers, tool execution & skills
│   ├── agent_tools.py        # HorowaAgent + TOOLS registry + execute_tool()
│   ├── skills_handler.py     # Skill discovery & plugin management
│   └── md_skills.py          # Markdown skill discovery and prompt injection
│
├── SPEECH & INPUT
├── speech.py                  # HorowaSpeech: TTS engine (pyttsx3/SAPI5 wrapper)
├── mic_listener.py            # HorowaMic: hotword detection (Vosk/Google SR)
├── voice_mode.py              # VoiceModePanel: full-screen voice UI
│
├── UI COMPONENTS & ANIMATION
├── anim_utils.py              # Animation helpers (color lerp, easing)
├── toast.py                   # ToastManager: notification system
├── walkthrough.py             # SetupWizard: first-run setup (7 steps)
│
├── [DEPRECATED - Do Not Use]
├── settings.py                # Superseded by gui/settings_panel.py
├── mini_gui.py                # MiniSphere class unused
│
├── DATA & PERSISTENCE
├── chats/                     # Chat history storage (JSON)
│
├── CONFIGURATION & MODELS
├── horowa_engine/             # Portable AI runtime
│   ├── ollama.exe             # Portable Ollama binary
│   ├── vosk-model/            # Offline speech recognition
│   └── data/                  # Portable model storage
│
├── tools/                     # User automation plugins
│   └── *.py                   # Custom Python skill files
│
├── PROJECT FILES
├── requirements.txt           # Python dependencies
├── README.md                  # Feature documentation
├── structure.txt              # Detailed project structure
├── LICENSE                    # MIT License
└── .gitignore                 # Git ignore patterns
```

## Current Architecture Notes

- **API security:** REST routes require a per-launch `X-Horowa-Token`; Socket.IO clients authenticate with the same token.
- **Chat persistence:** Chats are JSON files; changing chats restores the latest 40 saved messages into the selected provider's history.
- **Provider settings:** API keys are masked in responses. Cloud model discovery uses the stored key server-side.
- **Tools and skills:** Callable Python plugins live under `tools/`; markdown prompt skills live under `skills_md/`; subagent definitions live under `agents_md/`.
- **Offline UI:** JavaScript dependencies, including Socket.IO, are loaded from `frontend/js/vendor/`, not a CDN.

## Keyboard Shortcuts
- **Enter:** Send message
- **Shift+Enter:** New line in input box
- **Escape:** Close sidebars/modals

## Tips for Best Experience

### Offline Mode
- Start with `llama3.2:1b` (~1.3 GB) — fastest, good quality
- Or `phi3:mini` (~2.2 GB) — very efficient
- Download from **Models** panel
- Configure per-model settings: temperature, context length, GPU layers

### Voice Mode
- Use headphones for clearer audio feedback
- Speak naturally after "Hey Horowa"
- Adjust hotword confidence in Settings if misdetection occurs

### Online Mode
- Gemini has free tier; GPT-4.1-mini and Claude are paid
- Configure per-provider system prompts in Models sidebar

### Skills & Automation
- Place `.py` tool plugins in `tools/` folder
- Auto-discovered on launch or via **Rescan** in Settings
- Disable unused skills to keep the tool list clean

### Per-Model Workflow
1. **Add a model:** Models panel → Launch or Pull
2. **Open sidebar:** Click model card to open right sidebar
3. **Configure:** Advanced section → System Prompt, Generation, Runtime settings
4. **Save:** All changes auto-persist

## Building .exe with PyInstaller

Build on Windows so PyInstaller uses `;` as the data-file separator:

```bash
pyinstaller --windowed --onefile --name="Horowa_AI" --icon=1.ico --add-data "frontend;frontend" --add-data "tools;tools" --add-data "skills_md;skills_md" --add-data "agents_md;agents_md" --add-data "design_tokens.py;." --hidden-import=backend --collect-submodules=backend --hidden-import=uvicorn --hidden-import=socketio --hidden-import=engineio --hidden-import=webview --hidden-import=core --hidden-import=core.agent_tools --hidden-import=core.skills_handler --hidden-import=core.md_skills --hidden-import=core.providers --hidden-import=manager --hidden-import=speech --hidden-import=mic_listener --hidden-import=walkthrough --hidden-import=google.genai --hidden-import=openai --hidden-import=anthropic --hidden-import=pyttsx3 --hidden-import=speech_recognition --hidden-import=vosk --hidden-import=psutil --hidden-import=requests --hidden-import=pydub --hidden-import=pyaudio main.py
```

## License
MIT

---

**Report Issues:** GitHub issues, or check Settings **⚙** > **Skills** > **Rescan** to verify plugins are loading.

**Changelog:** See git history for version updates.

**Last Updated:** September 2026