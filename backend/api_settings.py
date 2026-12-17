"""
backend/api_settings.py — /api/settings + /api/skills REST endpoints
for HOROWA AI web UI

Wraps gui/settings_panel.py's logic (API keys, online model/provider,
system prompt, animation toggles, Vosk/hotword training, skills
management) as stateless HTTP handlers. Long-running Vosk downloads
run in a background thread and report progress via socketio, same
pattern as api_models.py.
"""

import ctypes
import os
import threading

import psutil
import requests
from fastapi import APIRouter
from pydantic import BaseModel, Field

from manager import (
    load_config, save_config, VOSK_MODEL_DIR, ENGINE_DIR, ENGINE_PATH
)
from core import permissions
from core.skills_handler import (
    get_all_skills, set_skill_enabled, import_skill_file
)
from core.agent_tools import refresh_tools
from core.md_skills import discover_md_skills, get_all_md_skills, get_md_dir
from . import state

router = APIRouter(prefix="/api", tags=["settings"])

VOSK_MODEL_URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
OLLAMA_DOWNLOAD_URL = "https://github.com/ollama/ollama/releases/latest/download/ollama-windows-amd64.zip"

ANIM_KEYS = [
    "anim_global", "anim_sphere", "anim_ripple", "anim_message_fade",
    "anim_button_pulse", "anim_thinking_scan", "anim_status_flash",
]


def _emit(event, data):
    from . import ws_handlers
    ws_handlers._emit(event, data)


@router.get("/system")
async def system_stats():
    vm = psutil.virtual_memory()
    ram_total_gib = vm.total / (1024 ** 3)
    if os.name == "nt":
        try:
            installed_kb = ctypes.c_ulonglong()
            get_installed_memory = ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory
            if get_installed_memory(ctypes.byref(installed_kb)):
                ram_total_gib = installed_kb.value / (1024 ** 2)
        except (AttributeError, OSError):
            pass
    return {
        "cpu": psutil.cpu_percent(interval=0.1),
        "ram_used_gb": round((vm.total - vm.available) / (1024 ** 3), 1),
        "ram_total_gb": round(ram_total_gib, 1),
    }


# ═══════════════════════════════════════════════════════════════
#  SETTINGS (API keys, online provider/model, system prompt, anims)
# ═══════════════════════════════════════════════════════════════

@router.get("/settings")
async def get_settings():
    cfg = load_config()
    api_keys = {
        provider: (key[:3] + "…" + key[-4:] if len(key) > 7 else "••••")
        for provider, key in cfg.get("api_keys", {}).items()
        if isinstance(key, str) and key
    }
    return {
        "api_keys": api_keys,
        "online_provider": cfg.get("online_provider", "gemini"),
        "online_model": cfg.get("online_model", ""),
        "online_system_prompt": cfg.get("online_system_prompt", ""),
        "api_connect_timeout": cfg.get("api_connect_timeout", 60),
        "api_read_timeout": cfg.get("api_read_timeout", 3600),
        "animations": {k: cfg.get(k, True) for k in ANIM_KEYS},
        "skills_dir": cfg.get("skills_dir", "tools"),
        "ollama_models_dir": cfg.get("ollama_models_dir", ""),
        "hotword_enabled": cfg.get("hotword_enabled", True),
        "vosk_installed": os.path.isdir(VOSK_MODEL_DIR),
        "ollama_installed": os.path.exists(ENGINE_PATH),
    }


class SettingsRequest(BaseModel):
    api_keys: dict | None = None
    online_provider: str | None = None
    online_model: str | None = None
    online_system_prompt: str | None = None
    api_connect_timeout: int | None = Field(default=None, ge=1, le=3600)
    api_read_timeout: int | None = Field(default=None, ge=1, le=86400)
    animations: dict | None = None
    skills_dir: str | None = None
    hotword_enabled: bool | None = None


@router.post("/settings")
async def save_settings(req: SettingsRequest):
    cfg = load_config()
    if req.api_keys is not None:
        keys = cfg.setdefault("api_keys", {})
        for provider, value in req.api_keys.items():
            if not isinstance(value, str):
                continue
            value = value.strip()
            old_value = keys.get(provider, "")
            masked_old = (old_value[:3] + "…" + old_value[-4:]
                          if isinstance(old_value, str) and len(old_value) > 7
                          else "••••" if old_value else "")
            if (not value or value == old_value or value == masked_old
                    or "…" in value or value.startswith("••••")):
                continue
            keys[provider] = value
        cfg["api_keys"] = keys
    if req.online_provider is not None:
        cfg["online_provider"] = req.online_provider
    if req.online_model is not None:
        cfg["online_model"] = req.online_model
    if req.online_system_prompt is not None:
        cfg["online_system_prompt"] = req.online_system_prompt
    if req.api_connect_timeout is not None:
        cfg["api_connect_timeout"] = req.api_connect_timeout
    if req.api_read_timeout is not None:
        cfg["api_read_timeout"] = req.api_read_timeout
    if req.animations is not None:
        for k, v in req.animations.items():
            if k in ANIM_KEYS:
                cfg[k] = v
    if req.skills_dir is not None:
        cfg["skills_dir"] = req.skills_dir
    if req.hotword_enabled is not None:
        cfg["hotword_enabled"] = req.hotword_enabled
    save_config(cfg)

    core = state.peek_core()
    reloaded = bool(core)
    if core:
        core.reload_provider()

    return {"success": True, "reloaded": reloaded}


@router.get("/settings/models")
async def fetch_provider_models(provider: str):
    """List available models with the provider's saved key."""
    from core.providers import PROVIDER_MAP
    cls = PROVIDER_MAP.get(provider)
    if not cls:
        return {"models": []}
    key = load_config().get("api_keys", {}).get(provider, "")
    if not key:
        return {"models": []}
    return {"models": cls.fetch_models(key)}


# ═══════════════════════════════════════════════════════════════
#  VOSK DOWNLOAD
# ═══════════════════════════════════════════════════════════════

@router.post("/settings/vosk-download")
async def vosk_download():
    if os.path.isdir(VOSK_MODEL_DIR):
        return {"success": True, "already_installed": True}
    threading.Thread(target=_do_vosk_download, daemon=True).start()
    return {"success": True, "started": True}


def _do_vosk_download():
    import urllib.request, zipfile, shutil

    def _prog(b, bs, total):
        if total > 0:
            pct = min(100, int(b * bs * 100 / total))
            _emit("download_progress", {"key": "vosk", "pct": pct})

    zip_path = os.path.join(ENGINE_DIR, "_vosk_tmp.zip")
    try:
        os.makedirs(ENGINE_DIR, exist_ok=True)
        urllib.request.urlretrieve(VOSK_MODEL_URL, zip_path, reporthook=_prog)
        with zipfile.ZipFile(zip_path, "r") as z:
            names = z.namelist()
            top = names[0].split("/")[0] if names else ""
            z.extractall(ENGINE_DIR)
        os.remove(zip_path)
        extracted = os.path.join(ENGINE_DIR, top)
        if os.path.isdir(extracted) and extracted != VOSK_MODEL_DIR:
            if os.path.isdir(VOSK_MODEL_DIR):
                shutil.rmtree(VOSK_MODEL_DIR)
            os.rename(extracted, VOSK_MODEL_DIR)
        _emit("download_complete", {"key": "vosk", "path": VOSK_MODEL_DIR})
    except Exception as e:
        _emit("error", {"message": f"Vosk download failed: {e}"})


# ═══════════════════════════════════════════════════════════════
#  OLLAMA ENGINE DOWNLOAD
# ═══════════════════════════════════════════════════════════════

@router.post("/settings/ollama-download")
async def ollama_download():
    if os.path.exists(ENGINE_PATH):
        return {"success": True, "already_installed": True}
    threading.Thread(target=_do_ollama_download, daemon=True).start()
    return {"success": True, "started": True}


def _do_ollama_download():
    import urllib.request, zipfile

    def _prog(b, bs, total):
        if total > 0:
            pct = min(100, int(b * bs * 100 / total))
            _emit("download_progress", {"key": "ollama_engine", "pct": pct})

    zip_path = os.path.join(ENGINE_DIR, "_ollama_tmp.zip")
    try:
        os.makedirs(ENGINE_DIR, exist_ok=True)
        urllib.request.urlretrieve(OLLAMA_DOWNLOAD_URL, zip_path, reporthook=_prog)
        with zipfile.ZipFile(zip_path, "r") as z:
            z.extractall(ENGINE_DIR)
        os.remove(zip_path)
        _emit("download_complete", {"key": "ollama_engine", "path": ENGINE_PATH})
    except Exception as e:
        _emit("error", {"message": f"Ollama engine download failed: {e}"})


# ═══════════════════════════════════════════════════════════════
#  SKILLS
# ═══════════════════════════════════════════════════════════════

@router.get("/skills")
async def list_skills():
    return get_all_skills()


@router.post("/skills/rescan")
async def rescan_skills():
    cfg = load_config()
    refresh_tools(cfg.get("skills_dir"))
    _emit("skill_list_changed", {})
    return get_all_skills()


@router.get("/skills/md")
async def list_md_skills():
    return [{k: s[k] for k in ("name", "description", "keywords", "path")}
            for s in get_all_md_skills()]


@router.post("/skills/md/rescan")
async def rescan_md_skills():
    discover_md_skills()
    return {"success": True}


@router.get("/skills/md/location")
async def md_location():
    return {"path": get_md_dir()}


class LocationRequest(BaseModel):
    path: str


@router.post("/skills/md/location")
async def set_md_location(req: LocationRequest):
    path = req.path.strip()
    if not path:
        return {"success": False, "error": "Empty path"}
    os.makedirs(path, exist_ok=True)
    cfg = load_config()
    cfg["skills_md_dir"] = path
    save_config(cfg)
    discover_md_skills()
    return {"success": True}


class SkillEnableRequest(BaseModel):
    enabled: bool


@router.post("/skills/{fname}/enable")
async def enable_skill(fname: str, req: SkillEnableRequest):
    set_skill_enabled(fname, req.enabled)
    refresh_tools()
    _emit("skill_list_changed", {})
    return {"success": True}


@router.post("/skills/import")
async def import_skill(path: str):
    """Import a skill .py file already present on disk (the web UI
    should have uploaded it via a normal file upload route first, or
    this can be pointed at a local path when running desktop-embedded)."""
    path = os.path.realpath(path)
    if not os.path.isfile(path) or not path.lower().endswith(".py"):
        return {"success": False, "error": "Skill path must be an existing .py file."}
    try:
        dest = import_skill_file(path)
    except Exception as e:
        return {"success": False, "error": str(e)}
    cfg = load_config()
    refresh_tools(cfg.get("skills_dir"))
    _emit("skill_list_changed", {})
    return {"success": True, "path": dest}


class PermissionRequest(BaseModel):
    mode: str


@router.get("/permissions")
async def get_permissions():
    return {"mode": permissions.get_mode()}


@router.post("/permissions")
async def set_permissions(req: PermissionRequest):
    if not permissions.set_mode(req.mode):
        return {"success": False, "error": "invalid mode"}
    return {"success": True, "mode": req.mode}