"""
bootstrap.py — HOROWA AI folder bootstrap

Creates every folder the app needs before it boots. Safe to import
first thing in main.py, or run standalone: `python bootstrap.py`.
Mirrors manager.py's path constants so nothing drifts out of sync.
"""

import os
import sys
from pathlib import Path

BASE_DIR      = os.path.dirname(os.path.abspath(__file__))
APP_DATA_DIR  = Path(os.path.expanduser("~")) / "AppData" / "Local" / "Horowa"
CONFIG_DIR    = os.path.join(str(APP_DATA_DIR), "config")
CHATS_DIR     = os.path.join(str(APP_DATA_DIR), "chats")
DOWNLOADS_DIR = os.path.join(str(APP_DATA_DIR), "downloads")
MODELS_DIR    = os.path.join(str(APP_DATA_DIR), "models")
ENGINE_DIR    = os.path.join(BASE_DIR, "horowa_engine")
OLLAMA_DATA_DIR = os.path.join(ENGINE_DIR, "data")
VOSK_MODEL_DIR  = os.path.join(ENGINE_DIR, "vosk-model")
PLUGINS_DIR   = os.path.join(BASE_DIR, "skills_plugins")

REQUIRED_DIRS = [
    APP_DATA_DIR,
    CONFIG_DIR,
    CHATS_DIR,
    DOWNLOADS_DIR,
    MODELS_DIR,
    ENGINE_DIR,
    OLLAMA_DATA_DIR,
    VOSK_MODEL_DIR,
    PLUGINS_DIR,
]


def ensure_folders():
    """Create every required folder if missing. Idempotent."""
    for d in REQUIRED_DIRS:
        os.makedirs(d, exist_ok=True)
    print(f"[BOOTSTRAP] Verified {len(REQUIRED_DIRS)} folders.")


if __name__ == "__main__":
    ensure_folders()
