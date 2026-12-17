"""
manager.py — Central import manager for HOROWA AI
Handles all imports, paths, and shared constants.
"""

import os
import sys
import json
import uuid
import shutil
import importlib
import threading
from pathlib import Path
from datetime import datetime

import design_tokens as dt

# ═══════════════════════════════════════════════════════════════
#  COLOR PALETTE — aliased to design_tokens.py (single source of
#  truth). Kept as module-level names for backward compatibility
#  with older files that still `from manager import CYAN, ...`.
#  These are (light, dark) tuples usable directly by customtkinter.
# ═══════════════════════════════════════════════════════════════

BG      = dt.BG
PANEL   = dt.SURFACE
SIDEBAR = dt.SURFACE
CARD    = dt.SURFACE_2
CARD2   = dt.SURFACE_3
BORDER  = dt.BORDER
BORDER2 = dt.BORDER_2
CYAN    = dt.ACCENT
GREEN   = dt.GREEN
DIM     = dt.TEXT_MED
DIM2    = dt.TEXT_LOW
RED     = dt.RED
ORANGE  = dt.ORANGE
PURPLE  = dt.PURPLE
USER_BG = dt.USER_BUBBLE
AI_BG   = dt.AI_BUBBLE
ACCENT  = dt.ACCENT

# ═══════════════════════════════════════════════════════════════
#  PATH CONFIGURATION
# ═══════════════════════════════════════════════════════════════

BASE_DIR      = os.path.dirname(os.path.abspath(__file__))
CORE_DIR      = os.path.join(BASE_DIR, "core")
GUI_DIR       = os.path.join(BASE_DIR, "gui")
DATA_DIR      = os.path.join(BASE_DIR, "data")
CONFIG_DIR    = os.path.join(DATA_DIR, "config")
CHATS_DIR     = os.path.join(DATA_DIR, "chats")
DOWNLOADS_DIR = os.path.join(DATA_DIR, "downloads")
MODELS_DIR    = os.path.join(DATA_DIR, "models")
MEMORY_DIR    = os.path.join(DATA_DIR, "memory")
MEMORY_FILE   = os.path.join(MEMORY_DIR, "memory.md")
CONFIG_PATH   = os.path.join(CONFIG_DIR, "config.json")
CALIB_PATH    = os.path.join(CONFIG_DIR, "hotword_calibration.json")
DOWNLOADS_STATE_PATH = os.path.join(DOWNLOADS_DIR, "downloads_installed.json")
ENGINE_DIR    = os.path.join(BASE_DIR, "horowa_engine")
ENGINE_PATH   = os.path.join(ENGINE_DIR, "ollama.exe")
OLLAMA_DATA_DIR = os.path.join(ENGINE_DIR, "data")   # portable model storage, not %USERPROFILE%
VOSK_MODEL_DIR= os.path.join(ENGINE_DIR, "vosk-model")
OLLAMA_UPDATE_ZIP = os.path.join(ENGINE_DIR, "_ollama_update.zip")
OLLAMA_BACKUP_DIR = os.path.join(ENGINE_DIR, "_backup")
PLUGINS_DIR   = os.path.join(BASE_DIR, "tools")
SKILLS_MD_DIR = os.path.join(BASE_DIR, "skills_md")
_OLD_APP_DATA_DIR = Path(os.path.expanduser("~")) / "AppData" / "Local" / "Horowa"
_CONFIG_LOCK = threading.RLock()

# ═══════════════════════════════════════════════════════════════
#  PATH INITIALIZATION
# ═══════════════════════════════════════════════════════════════

def _migrate_existing_data():
    """Copy legacy AppData files into the repository data directory once."""
    os.makedirs(CONFIG_DIR, exist_ok=True)
    os.makedirs(CHATS_DIR, exist_ok=True)
    os.makedirs(DOWNLOADS_DIR, exist_ok=True)

    legacy_targets = [
        (os.path.join(str(_OLD_APP_DATA_DIR), "config", "config.json"), CONFIG_PATH),
        (os.path.join(str(_OLD_APP_DATA_DIR), "config", "hotword_calibration.json"), CALIB_PATH),
        (os.path.join(str(_OLD_APP_DATA_DIR), "downloads", "downloads_installed.json"), DOWNLOADS_STATE_PATH),
    ]

    for src, dst in legacy_targets:
        if os.path.exists(src) and not os.path.exists(dst):
            try:
                shutil.copy2(src, dst)
            except Exception:
                pass

    legacy_chats_dir = os.path.join(str(_OLD_APP_DATA_DIR), "chats")
    if os.path.isdir(legacy_chats_dir):
        for fname in os.listdir(legacy_chats_dir):
            src = os.path.join(legacy_chats_dir, fname)
            dst = os.path.join(CHATS_DIR, fname)
            if os.path.isfile(src) and not os.path.exists(dst):
                try:
                    shutil.copy2(src, dst)
                except Exception:
                    pass


def init_paths():
    """
    Only add BASE_DIR to sys.path.
    Adding subdirectories causes 'no known parent package' errors
    because Python can't tell which 'core' is the package vs the directory.
    """
    if BASE_DIR not in sys.path:
        sys.path.insert(0, BASE_DIR)

    # Create necessary directories
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(CONFIG_DIR, exist_ok=True)
    os.makedirs(CHATS_DIR, exist_ok=True)
    os.makedirs(DOWNLOADS_DIR, exist_ok=True)
    os.makedirs(MEMORY_DIR, exist_ok=True)
    os.makedirs(ENGINE_DIR, exist_ok=True)
    os.makedirs(PLUGINS_DIR, exist_ok=True)
    os.makedirs(SKILLS_MD_DIR, exist_ok=True)
    os.makedirs(OLLAMA_DATA_DIR, exist_ok=True)
    os.makedirs(MODELS_DIR, exist_ok=True)
    _migrate_existing_data()

# Initialize on import
init_paths()

# ═══════════════════════════════════════════════════════════════
#  LAZY MODULE LOADER
# ═══════════════════════════════════════════════════════════════

class _ModuleLoader:
    """
    Lazy module loader using importlib.import_module().
    
    IMPORTANT: We use importlib instead of __import__ because
    __import__('core.core') doesn't properly set up the package
    context for relative imports (from .providers import ...).
    """
    _cache = {}
    
    @classmethod
    def get(cls, module_path, attr=None):
        """Import a module and optionally get an attribute from it."""
        if module_path not in cls._cache:
            try:
                cls._cache[module_path] = importlib.import_module(module_path)
            except ImportError as e:
                raise ImportError(f"Failed to import {module_path}: {e}")
        
        if attr:
            return getattr(cls._cache[module_path], attr)
        return cls._cache[module_path]
    
    @classmethod
    def clear_cache(cls):
        """Clear the module cache (useful for hot-reload)."""
        cls._cache.clear()


# ═══════════════════════════════════════════════════════════════
#  CONVENIENCE IMPORT FUNCTIONS
# ═══════════════════════════════════════════════════════════════

def get_core():
    """Get HorowaCore class"""
    return _ModuleLoader.get('core.core', 'HorowaCore')

def get_agent():
    """Get HorowaAgent class"""
    return _ModuleLoader.get('core.agent_tools', 'HorowaAgent')

def get_tools():
    """Get TOOLS and execute_tool from core.agent_tools"""
    mod = _ModuleLoader.get('core.agent_tools')
    return mod.TOOLS, mod.execute_tool

def get_speech():
    """Get HorowaSpeech class"""
    return _ModuleLoader.get('speech', 'HorowaSpeech')

def get_mic():
    """Get HorowaMic class"""
    return _ModuleLoader.get('mic_listener', 'HorowaMic')

def get_walkthrough():
    """Get walkthrough module"""
    return _ModuleLoader.get('walkthrough')

# ═══════════════════════════════════════════════════════════════
#  CONFIG HELPERS
# ═══════════════════════════════════════════════════════════════

def load_config():
    """Load configuration from config.json"""
    with _CONFIG_LOCK:
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH) as f:
                    return json.load(f)
            except (OSError, ValueError):
                pass
        return {}

def save_config(cfg):
    """Save configuration to config.json"""
    with _CONFIG_LOCK:
        temp_path = CONFIG_PATH + ".tmp"
        try:
            with open(temp_path, "w") as f:
                json.dump(cfg, f, indent=2)
            os.replace(temp_path, CONFIG_PATH)
        finally:
            if os.path.exists(temp_path):
                os.remove(temp_path)


# ═══════════════════════════════════════════════════════════════
#  CHAT PERSISTENCE HELPERS
# ═══════════════════════════════════════════════════════════════

def _chat_path(chat_id):
    return os.path.join(CHATS_DIR, f"{chat_id}.json")

def list_chats():
    """List all saved chats"""
    chats = []
    if not os.path.isdir(CHATS_DIR):
        return chats
    for fname in sorted(os.listdir(CHATS_DIR), reverse=True):
        if fname.endswith(".json"):
            path = os.path.join(CHATS_DIR, fname)
            try:
                with open(path) as f:
                    chats.append(json.load(f))
            except Exception:
                pass
    return chats

def create_chat(title="New chat"):
    """Create a new chat"""
    chat_id = str(uuid.uuid4())[:8]
    data = {
        "id": chat_id,
        "title": title,
        "created": datetime.now().isoformat(),
        "messages": []
    }
    with open(_chat_path(chat_id), "w") as f:
        json.dump(data, f, indent=2)
    return data

def load_chat(chat_id):
    """Load a chat by ID"""
    path = _chat_path(chat_id)
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return None

def save_chat(data):
    """Save chat data"""
    with open(_chat_path(data["id"]), "w") as f:
        json.dump(data, f, indent=2)

def rename_chat(chat_id, new_title):
    """Rename a chat's title"""
    data = load_chat(chat_id)
    if data is None:
        return None
    data["title"] = new_title.strip()[:60] or data["title"]
    save_chat(data)
    return data

def append_message(chat_id, role, content):
    """Append a message to a chat"""
    data = load_chat(chat_id)
    if data is None:
        return
    data["messages"].append({
        "role": role,
        "content": content,
        "ts": datetime.now().isoformat()
    })
    if len(data["messages"]) == 1 and role == "user":
        data["title"] = content[:40].strip()
    save_chat(data)
    return data

def engine_present():
    """Check if portable Ollama engine is present"""
    return os.path.exists(ENGINE_PATH)


# ═══════════════════════════════════════════════════════════════
#  EXPORTS
# ═══════════════════════════════════════════════════════════════

__all__ = [
    # Colors
    'BG', 'PANEL', 'SIDEBAR', 'CARD', 'CARD2', 'BORDER', 'BORDER2',
    'CYAN', 'GREEN', 'DIM', 'DIM2', 'RED', 'ORANGE', 'PURPLE',
    'USER_BG', 'AI_BG', 'ACCENT',
    # Paths
    'BASE_DIR', 'CORE_DIR', 'GUI_DIR', 'DATA_DIR', 'SKILLS_MD_DIR',
    'CONFIG_DIR', 'CHATS_DIR', 'DOWNLOADS_DIR',
    'MEMORY_DIR', 'MEMORY_FILE',
    'CONFIG_PATH', 'CALIB_PATH', 'DOWNLOADS_STATE_PATH', 'ENGINE_DIR', 'ENGINE_PATH',
    'OLLAMA_UPDATE_ZIP', 'OLLAMA_BACKUP_DIR',
    'VOSK_MODEL_DIR', 'PLUGINS_DIR', 'OLLAMA_DATA_DIR', 'MODELS_DIR',
    # Functions
    'init_paths', 'load_config', 'save_config',
    'list_chats', 'create_chat', 'load_chat', 'save_chat', 'rename_chat', 'append_message',
    'engine_present',
    # Module loaders
    'get_core', 'get_agent', 'get_tools',
    'get_speech', 'get_mic', 'get_walkthrough',
    '_ModuleLoader',
]