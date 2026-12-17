# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Development Commands

- **Install Dependencies:** `pip install -r requirements.txt`
- **Run Application:** `python main.py`
- **Build Executable:** `pyinstaller --windowed --onefile --name="Horowa_AI" --icon=1.ico --add-data "frontend;frontend" --add-data "tools;tools" --add-data "skills_md;skills_md" --add-data "agents_md;agents_md" --add-data "design_tokens.py;." --hidden-import=backend --collect-submodules=backend --hidden-import=uvicorn --hidden-import=socketio --hidden-import=engineio --hidden-import=webview --hidden-import=core --hidden-import=core.agent_tools --hidden-import=core.skills_handler --hidden-import=core.md_skills --hidden-import=core.providers --hidden-import=manager --hidden-import=speech --hidden-import=mic_listener --hidden-import=walkthrough --hidden-import=google.genai --hidden-import=openai --hidden-import=anthropic --hidden-import=pyttsx3 --hidden-import=speech_recognition --hidden-import=vosk --hidden-import=psutil --hidden-import=requests --hidden-import=pydub --hidden-import=pyaudio main.py`

## Architecture Overview

HOROWA AI is a Windows desktop app with a local FastAPI + python-socketio backend, a browser-based frontend, and a PyWebView window.

### High-Level Structure

- **Startup (`main.py`):** Creates a per-launch token, starts Uvicorn, checks server readiness, and opens the PyWebView window.
- **Backend (`backend/`):** FastAPI REST routes, Socket.IO streaming, shared state, and Vosk transcription.
- **Frontend (`frontend/`):** Static HTML/CSS/JavaScript served locally; vendor libraries are stored in `frontend/js/vendor/` for offline use.
- **Core (`core/`):** Provider adapters, Ollama command routing, tools, permission checks, and plugin discovery.
- **Persistence (`manager.py`, `data/`):** Config, chat JSON files, model paths, and application directories.
- **Speech:** `speech.py` provides TTS; `mic_listener.py` is created and started only when `hotword_enabled` is enabled.

### Key Design Patterns

- **Provider Abstraction:** The core interacts with a generic provider interface, allowing easy swapping between online APIs and local Ollama inference.
- **Plugin-Based Skills:** Python tools are discovered from the configured `tools/` directory; prompt skills are stored in `skills_md/`; subagent profiles are stored in `agents_md/`.
- **Tool Approval Gate:** Approval-gated operations are confirmed through the authenticated Socket.IO connection.
