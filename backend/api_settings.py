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

import psutil
import requests
from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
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

ANIMATION_DEFAULTS = {
    "anim_global": None,
    "anim_panels": None,
    "anim_chat": None,
    "anim_buttons": None,
    "anim_lists": None,
    "anim_modals": None,
    "anim_voice": None,
    "anim_shimmer": None,
    "anim_speed": "normal",
    "anim_sphere": None,
    "anim_ripple": None,
    "anim_message_fade": None,
    "anim_button_pulse": None,
    "anim_thinking_scan": None,
    "anim_status_flash": None,
}
ANIM_KEYS = tuple(ANIMATION_DEFAULTS)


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
        "animations": {k: cfg.get(k, ANIMATION_DEFAULTS[k]) for k in ANIM_KEYS},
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
            if k == "anim_speed" and v in ("slow", "normal", "fast"):
                cfg[k] = v
            elif k in ANIM_KEYS and k != "anim_speed" and isinstance(v, bool):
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
    from . import api_downloads
    return api_downloads.start_download(
        "vosk", "Vosk speech model", VOSK_MODEL_URL, ENGINE_DIR,
        extract_zip=True, final_name=os.path.basename(VOSK_MODEL_DIR),
    )


# ═══════════════════════════════════════════════════════════════
#  OLLAMA ENGINE DOWNLOAD
# ═══════════════════════════════════════════════════════════════

@router.post("/settings/ollama-download")
async def ollama_download():
    if os.path.exists(ENGINE_PATH):
        return {"success": True, "already_installed": True}
    from . import api_downloads
    return api_downloads.start_download(
        "ollama_engine", "Ollama engine", OLLAMA_DOWNLOAD_URL, ENGINE_DIR,
        extract_zip=True,
    )


# ═══════════════════════════════════════════════════════════════
#  OLLAMA UPDATE CHECKER AND INSTALLER
# ═══════════════════════════════════════════════════════════════

def start_ollama_update_checker():
    from . import ollama_update
    return ollama_update.start_update_checker()


@router.get("/settings/ollama-update")
async def ollama_update_status(force: bool = False):
    from . import ollama_update
    return await run_in_threadpool(
        ollama_update.get_update_status,
        force,
        False,
    )


@router.post("/settings/ollama-update/install")
async def install_ollama_update():
    from . import ollama_update
    started, error = await run_in_threadpool(ollama_update.start_install)
    if not started:
        raise HTTPException(status_code=409, detail=error)
    return {"success": True, "state": "downloading"}


class OllamaUpdatePreferenceRequest(BaseModel):
    version: str | None = None


@router.post("/settings/ollama-update/snooze")
async def snooze_ollama_update():
    from . import ollama_update
    return ollama_update.snooze_update()


@router.post("/settings/ollama-update/skip")
async def skip_ollama_update(req: OllamaUpdatePreferenceRequest):
    from . import ollama_update
    result = ollama_update.skip_version(req.version)
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["error"])
    return result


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