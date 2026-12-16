"""
backend/api_stt.py — /api/stt REST endpoints

One-shot speech-to-text for the chat textbox's mic button: record ->
transcribe -> return text. The frontend pastes it into the input for
the user to edit/send manually. This never calls process_command
(that's voice mode's job, over the socket — see ws_handlers.py).

Also exposes settings for cloud/local mode and uploading a custom
offline STT model (any Vosk-format model directory, zipped).
"""

import os
import shutil
import zipfile
import base64

from fastapi import APIRouter, UploadFile, File
from pydantic import BaseModel

from manager import load_config, save_config, BASE_DIR
from . import stt_engine

router = APIRouter(prefix="/api/stt", tags=["stt"])

CUSTOM_MODELS_DIR = os.path.join(BASE_DIR, "horowa_engine", "stt_models")


# ═══════════════════════════════════════════════════════════════
#  TRANSCRIBE (textbox mic button)
# ═══════════════════════════════════════════════════════════════

class TranscribeRequest(BaseModel):
    audio_base64: str


@router.post("/transcribe")
async def transcribe(req: TranscribeRequest):
    try:
        raw_bytes = base64.b64decode(req.audio_base64)
    except Exception as e:
        return {"success": False, "error": f"bad audio data: {e}"}

    try:
        pcm16 = stt_engine.decode_to_pcm16(raw_bytes)
    except Exception as e:
        return {"success": False, "error": f"decode failed: {e}"}

    text = stt_engine.transcribe(pcm16)
    if not text:
        return {"success": False, "error": "could not understand audio"}
    return {"success": True, "text": text}


# ═══════════════════════════════════════════════════════════════
#  SETTINGS (cloud/local toggle, custom model selection)
# ═══════════════════════════════════════════════════════════════

@router.get("/settings")
async def get_stt_settings():
    cfg = load_config()
    return {
        "stt_mode": cfg.get("stt_mode", "local"),
        "custom_model_path": cfg.get("stt_custom_model_path", ""),
        "custom_models": _list_custom_models(),
    }


class STTSettingsRequest(BaseModel):
    stt_mode: str | None = None           # "local" | "cloud"
    custom_model_path: str | None = None  # "" clears back to the bundled Vosk model


@router.post("/settings")
async def save_stt_settings(req: STTSettingsRequest):
    if req.stt_mode is not None and req.stt_mode not in ("local", "cloud"):
        return {"success": False, "error": "stt_mode must be 'local' or 'cloud'"}
    cfg = load_config()
    if req.stt_mode is not None:
        cfg["stt_mode"] = req.stt_mode
    if req.custom_model_path is not None:
        cfg["stt_custom_model_path"] = req.custom_model_path
    save_config(cfg)
    return {"success": True}


def _list_custom_models():
    if not os.path.isdir(CUSTOM_MODELS_DIR):
        return []
    out = []
    for d in sorted(os.listdir(CUSTOM_MODELS_DIR)):
        path = os.path.join(CUSTOM_MODELS_DIR, d)
        if os.path.isdir(path):
            out.append({"name": d, "path": path})
    return out


# ═══════════════════════════════════════════════════════════════
#  CUSTOM MODEL UPLOAD (swap in any offline Vosk-format model)
# ═══════════════════════════════════════════════════════════════

@router.post("/upload-model")
async def upload_model(file: UploadFile = File(...)):
    """Accepts a zipped offline STT model folder (Vosk format: am/,
    conf/, graph/, ...), extracts it under horowa_engine/stt_models/,
    and returns its name + absolute path so it can be selected."""
    os.makedirs(CUSTOM_MODELS_DIR, exist_ok=True)
    if not file.filename.endswith(".zip"):
        return {"success": False, "error": "expected a .zip file"}

    tmp_path = os.path.join(CUSTOM_MODELS_DIR, f"_upload_{file.filename}")
    try:
        with open(tmp_path, "wb") as f:
            shutil.copyfileobj(file.file, f)

        with zipfile.ZipFile(tmp_path, "r") as z:
            names = z.namelist()
            top = names[0].split("/")[0] if names else ""
            z.extractall(CUSTOM_MODELS_DIR)
        os.remove(tmp_path)

        final_dir = os.path.join(CUSTOM_MODELS_DIR, top)
        if not os.path.isdir(final_dir):
            return {"success": False, "error": "zip did not contain a model folder"}

        return {"success": True, "name": top, "path": final_dir}
    except Exception as e:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        return {"success": False, "error": str(e)}


@router.delete("/models/{name}")
async def delete_model(name: str):
    path = os.path.join(CUSTOM_MODELS_DIR, name)
    if not os.path.isdir(path):
        return {"success": False, "error": "not found"}
    shutil.rmtree(path)
    cfg = load_config()
    if cfg.get("stt_custom_model_path") == path:
        cfg["stt_custom_model_path"] = ""
        save_config(cfg)
    return {"success": True}
