# HOROWA AI

A sci-fi voice assistant for Windows with multi-model AI support, local Ollama integration, and extensive automation tools.

## 🌟 New in 3.0.0

This release introduces a complete overhaul of the application architecture, adding robust tool support, agent capabilities, and enhanced automation features.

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

#### App & Web Control

- **App Launcher:** Open any Windows application by name
- **URL Handler:** Open websites and URLs
- **Web Search:** Search Google and open results
- **Browser Control:** New tab/window, close tab, refresh page

#### File & Folder Operations

- Read files with preview
- Write/create files with user approval
- List folder contents
- Create folders with user approval

#### System Information

- Battery status and charge level
- CPU usage (real-time %)
- RAM usage and available memory
- Disk space and free space

#### Input & Output

- Type text into any active window
- Read system clipboard
- Write to system clipboard

#### Media & Audio

- Play/pause media
- Next/previous track
- Volume up/down/mute
- Adjust system volume (0–100%)
- Set reminders with spoken alerts

#### Advanced Tools

- **Vision:** Screenshot capture and AI scene description
- **Shell Commands:** Execute safe Windows shell commands (read-only)
- **Tool Approval Gate:** User confirmation required for write/command operations

### 🤖 Agent & Subagent System

- **Built-in Subagents:** General-purpose, Explore, and Plan agents for complex tasks
- **Agent SDK:** Framework for building custom automation agents
- **Tool Execution:** AI-driven execution of custom automation tools
- **User Approval:** Critical operations require confirmation through authenticated Socket.IO connection
- **Skill Management:** Enable, disable, import, and manage plugins from Settings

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
- **First-Run Wizard:** Interactive setup guide for API keys, model selection, Vosk download, and hotword training
- **Automatic Folder Bootstrap:** Creates all required directories on startup

### 🔧 Settings & Customization

#### API Management

- Secure API key storage for Gemini, OpenAI, Claude
- One-click model fetching from each provider
- Manual model name entry

#### Per-Model Configuration

- System prompt for offline inference
- Temperature, top-p, top-k, repeat penalty tuning
- Context window size (512–32k tokens)
- GPU layer allocation (auto-detect or manual)
- CPU thread count for inference
- Seed and keep-alive duration
- Max output tokens

#### Animation Toggles

- Sphere animation (breathing orb)
- Sonar ripple rings
- Message fade-in effects
- Button pulse on click
- Thinking scan line
- Status bar flash

#### Skills Plugin System

- Import .py automation plugins
- Enable/disable individual skills
- Skill discovery with error reporting
- Per-skill metadata (name, description)

#### Hotword Control

- Train wake phrase with multi-sample calibration
- Enable/disable hotword detection on startup
- Calibration confidence threshold
- Energy threshold adjustment for mic sensitivity

### 📋 System Requirements

- **OS:** Windows 10/11
- **Python:** 3.10+
- **RAM:** 4 GB minimum (8 GB+ recommended for Ollama)
- **Disk:** ~500 MB base + model storage (1–10 GB per model)

### 🛠️ Building .exe with PyInstaller

Build on Windows so PyInstaller uses `;` as the data-file separator:

```bash
pyinstaller --windowed --onefile --name="Horowa_AI" --icon=1.ico \
  --add-data "frontend;frontend" --add-data "tools;tools" \
  --add-data "skills_md;skills_md" --add-data "agents_md;agents_md" \
  --add-data "design_tokens.py;." \
  --hidden-import=backend --collect-submodules=backend \
  --hidden-import=uvicorn --hidden-import=socketio --hidden-import=engineio \
  --hidden-import=webview --hidden-import=core --hidden-import=core.agent_tools \
  --hidden-import=core.skills_handler --hidden-import=core.md_skills \
  --hidden-import=core.providers --hidden-import=manager \
  --hidden-import=speech --hidden-import=mic_listener --hidden-import=walkthrough \
  --hidden-import=google.genai --hidden-import=openai --hidden-import=anthropic \
  --hidden-import=pyttsx3 --hidden-import=speech_recognition --hidden-import=vosk \
  --hidden-import=psutil --hidden-import=requests --hidden-import=pydub --hidden-import=pyaudio \
  main.py
```

### 📄 License

MIT

### 🐛 Report Issues

GitHub issues, or check Settings ⚙ > Skills > Rescan to verify plugins are loading.

### 📜 Changelog

See git history for version updates.

### 🕒 Last Updated

December 2026

---

**New Features in this release:**

- **Agent System:** Complete subagent framework with general-purpose, explore, and plan agents
- **Tool Ecosystem:** 20+ new Python tools including grep, powershell, task tools, and automation utilities
- **Backend Enhancements:** FastAPI routes, Socket.IO streaming, permissions system, and Vosk transcription
- **Frontend Overhaul:** Message bubbles, modals, chat panels, and interactive components
- **Test Suite:** Comprehensive test coverage for tools, subagents, and task execution
- **Skills Plugin System:** Import and manage .py automation plugins
- **Agent SDK:** Framework for building custom automation agents
- **Enhanced Model Management:** Per-model configuration with GPU/CPU settings
- **First-Run Wizard:** 7-step interactive setup guide
- **Automatic Directory Setup:** All required folders created on startup
