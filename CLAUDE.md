# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Development Commands

- **Install Dependencies:** `pip install -r requirements.txt`
- **Run Application:** `python main.py`
- **Build Executable:** `pyinstaller --windowed --onefile --name="Horowa_AI" --icon=1.ico --add-data="design_tokens.py:." --hidden-import=customtkinter --hidden-import=google.generativeai --hidden-import=openai --hidden-import=anthropic --hidden-import=pyttsx3 --hidden-import=speech_recognition --hidden-import=vosk --hidden-import=psutil --hidden-import=requests --hidden-import=PIL --hidden-import=pydub --hidden-import=pyaudio --hidden-import=core --hidden-import=core.agent_tools --hidden-import=core.skills_handler --hidden-import=core.md_skills --hidden-import=manager --hidden-import=speech --hidden-import=mic_listener --hidden-import=voice_mode --hidden-import=anim_utils --hidden-import=toast --hidden-import=welcome_screen --hidden-import=chat_box --hidden-import=chat_panel --hidden-import=controls --hidden-import=download_panel --hidden-import=models_panel --hidden-import=models_sidebar --hidden-import=settings_panel --hidden-import=sidebar --hidden-import=status_indicator --hidden-import=visualizer --hidden-import=walkthrough --collect-all=customtkinter main.py`

## Architecture Overview

HOROWA AI is a sci-fi voice assistant for Windows that integrates multiple AI providers (Gemini, OpenAI, Anthropic, and local Ollama).

### High-Level Structure

- **Entry Point:** `main.py` handles the application startup and primary command pipeline. `manager.init_paths()` creates required directories on import.
- **Core Logic (`core/`):** 
    - `core.py`: The `HorowaCore` class orchestrates AI logic, provider selection, and command routing.
    - `providers.py`: Contains adapters for different AI providers, ensuring a consistent interface for the core.
- **GUI (`gui/`):** Built with `customtkinter`.
    - `main_GUI.py`: The main window shell and layout manager.
    - Panels (e.g., `chat_panel.py`, `settings_panel.py`, `models_panel.py`) handle specific UI sections.
    - `visualizer.py`: Renders the animated AI orb and waveform.
- **Speech & Input:**
    - `speech.py`: TTS engine wrapper using `pyttsx3`/SAPI5.
    - `mic_listener.py`: Handles hotword detection via Vosk or Google Speech Recognition.
    - `voice_mode.py`: Manages the full-screen immersive voice interface.
- **Automation & Skills (`core/` & `tools/`):**
    - `core/agent_tools.py`: Implements the tool-calling loop (`HorowaAgent`) and the TOOLS registry.
    - `core/skills_handler.py`: Manages discovery and loading of `.py` plugins from `tools/`.
- **Configuration & State:**
    - `manager.py`: Central import manager and file path definitions.
    - `design_tokens.py`: Unified color palette and typography constants.
    - Per-model configuration: Each model stores its own settings (system prompt, temperature, GPU layers, etc.) in the app config.

### Key Design Patterns

- **Provider Abstraction:** The core interacts with a generic provider interface, allowing easy swapping between online APIs and local Ollama inference.
- **Plugin-Based Skills:** New capabilities are added by dropping Python files into `skills_plugins/`, which are auto-discovered at runtime.
- **Tool Approval Gate:** Critical operations (e.g., writing files, shell commands) are routed through a user confirmation mechanism for security.
