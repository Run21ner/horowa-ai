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
- **Model Management:** Pull, delete, configure, and manage models directly in the GUI
- **HuggingFace GGUF Support:** Register and use community models from HuggingFace
- **Per-Model Configuration:** 
  - Temperature, top-p, top-k, repeat penalty for output quality
  - Context length (up to 32k tokens)
  - GPU layer allocation and CPU thread count
  - Custom system prompts per model
  - Keep-alive duration and seed control

### 💬 Chat & Conversation
- **Message Bubbles:** Role-specific visual styles (user, assistant, system) with distinct colors
- **Message Actions:** Copy, edit, regenerate, delete, or speak any message with hover-reveal controls
- **Persistent Chat History:** All conversations saved as JSON; auto-titled from first user message
- **Recent Chats Panel:** Quick access to past conversations with one-click restore
- **Welcome Screen:** Time-of-day greeting, quick-action chips, suggested prompt starters
- **Thinking Indicator:** Animated status when AI is processing (online mode with Claude)
- **Chat Management:** Create, delete, and switch between multiple concurrent conversations

### ⚙️ Automation & Tools
**App & Web Control:**
- App Launcher: Open any Windows application by name
- URL Handler: Open websites and URLs
- Web Search: Search Google and open results
- Browser Control: New tab/window, close tab, refresh page

**File & Folder Operations:**
- Read files with 1500-char preview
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

### 🔧 Settings & Customization

**API Management:**
- Secure API key storage for Gemini, OpenAI, Claude
- One-click model fetching from each provider
- Manual model name entry
- Per-provider system prompts

**Model Settings:**
- Offline system prompt + online system prompt
- Temperature, top-p, top-k tuning
- Repeat penalty for less repetitive output
- Context window size (512–32k tokens)
- GPU layer allocation (auto-detect or manual)
- CPU thread count for inference
- Seed and keep-alive duration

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
- **Plugin Discovery:** Auto-scan and load .py skill files from configurable folder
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

2. **Create Skills Folder (Required):**
   
   **If running from source:**
   ```
   your_project_folder/
   ├── main.py
   ├── requirements.txt
   └── skills/  ← Create this empty folder
   ```
   
   **If using compiled .exe:**
   ```
   your_exe_folder/
   ├── Horowa_AI.exe
   └── skills/  ← Create this empty folder
   ```

3. **Launch:**
```bash
python main.py
```
   The built-in walkthrough will guide you through API key setup, model selection, Vosk download, and hotword training.

## Project Structure
```
horowa/
├── main.py                    # Entry point & command pipeline
├── manager.py                 # Central import manager & paths
├── design_tokens.py           # Unified color & typography system
│
├── core/                      # AI logic
│   ├── core.py               # HorowaCore: provider routing & commands
│   ├── providers.py          # Gemini, OpenAI, Anthropic adapters
│   └── __init__.py
│
├── gui/                       # UI components (customtkinter)
│   ├── main_GUI.py           # HorowaGUI shell & layout
│   ├── chat_panel.py         # Chat bubbles, welcome screen, input
│   ├── sidebar.py            # Navigation & chat history
│   ├── models_panel.py       # Ollama model management
│   ├── models_sidebar.py     # Per-model config sidebar
│   ├── settings_panel.py     # Settings overlay
│   ├── download_panel.py     # Download manager
│   └── __init__.py
│
├── skills/                    # Tool execution & plugins
│   ├── agent.py              # HorowaAgent: tool-calling loop
│   ├── tools.py              # TOOLS definitions & execute_tool()
│   ├── skills_handler.py     # Skill discovery & management
│   └── __init__.py
│
├── speech.py                  # HorowaSpeech: TTS engine (pyttsx3/SAPI5)
├── mic_listener.py            # HorowaMic: hotword detection (Vosk/Google SR)
├── voice_mode.py              # VoiceModePanel: voice UI with animated orb
├── walkthrough.py             # First-run setup wizard
├── settings.py                # Legacy settings overlays (superseded by gui/)
├── anim_utils.py              # Animation helpers (easing, color lerp)
├── status_indicator.py        # Unified status indicator widget
├── toast.py                   # Toast notification manager
│
├── chats/                     # Persistent chat JSON files
├── horowa_engine/             # Portable Ollama + Vosk models
│   ├── ollama.exe
│   ├── vosk-model/
│   └── data/                 # Portable model storage
│
├── skills_plugins/            # User automation plugins (.py files)
├── requirements.txt           # Python dependencies
└── README.md                  # This file
```

## Keyboard Shortcuts
- **Enter:** Send message
- **Shift+Enter:** New line in input box
- **Escape:** Close sidebars/modals

## Tips for Best Experience

### Offline Mode
- Start with `llama3.2:1b` (~1.3 GB) — fastest, good quality
- Or `phi3:mini` (~2.2 GB) — very efficient
- Download from **Models** panel, or set context window in Settings

### Voice Mode
- Use headphones for clearer audio feedback
- Speak naturally after "Hey Horowa"
- Adjust hotword confidence in Settings if misdetection occurs

### Online Mode
- Gemini has free tier; GPT-4o-mini and Claude are paid
- System prompts are separate for online/offline — customize both

### Skills & Automation
- Place `.py` skill files in the `skills/` folder
- They're auto-discovered on launch or via **Rescan** in Settings
- Disable unused skills to keep the tool list clean

## License
MIT

---

**Report Issues:** GitHub issues, or check Settings **⚙** > **Skills** > **Rescan** to verify plugins are loading.

**Changelog:** See git history for version updates.