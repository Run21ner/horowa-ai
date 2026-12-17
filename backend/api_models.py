"""
backend/api_models.py — /api/models REST endpoints for HOROWA AI web UI

Wraps the same Ollama HTTP calls the old gui/models_panel.py made
directly, plus per-model config (gui/models_sidebar.py's
DEFAULT_MODEL_CONFIG). Pull runs in a background thread and reports
progress via socketio ('download_progress' / 'download_complete'),
matching download_panel.py's pattern.
"""

import os
import json
import threading
import subprocess
import time

import requests
from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

import ollama_proc
from manager import (
    load_config, save_config, ENGINE_DIR, ENGINE_PATH, OLLAMA_DATA_DIR, MODELS_DIR
)
from . import state

router = APIRouter(prefix="/api/models", tags=["models"])

_pull_cancel = {}   # model name -> threading.Event

DEFAULT_MODEL_CONFIG = {
    "system_prompt": "",
    "temperature": 0.7,
    "top_p": 0.9,
    "top_k": 40,
    "repeat_penalty": 1.1,
    "context_length": 4096,
    "stop_sequences": "",
    "max_tokens": -1,
    "keep_alive": "5m",
    "seed": -1,
    "num_gpu_layers": -1,
    "num_threads": 4,
    "batch_size": 512,
    "tools_enabled": False,
    "thinking_enabled": False,
}

DEFAULT_ONLINE_MODEL_CONFIG = {
    "system_prompt": "",
    "temperature": 0.7,
    "max_tokens": 8192,
}


def _ollama_exe():
    return os.path.join(ENGINE_DIR, "ollama.exe") if os.path.exists(ENGINE_PATH) else "ollama"


def _ollama_env():
    cfg = load_config()
    env = os.environ.copy()
    env["OLLAMA_MODELS"] = cfg.get("ollama_models_dir") or OLLAMA_DATA_DIR
    env["OLLAMA_HOST"] = cfg.get("ollama_url", "http://127.0.0.1:11434") \
        .replace("http://", "").replace("https://", "")
    return env


def _emit(event, data):
    from . import ws_handlers
    ws_handlers._emit(event, data)


class DirRequest(BaseModel):
    path: str


def _valid(p):
    return os.path.isdir(os.path.join(p, "blobs")) and os.path.isdir(
        os.path.join(p, "manifests")
    )


def _apply_dir(path):
    cfg = load_config()
    cfg["ollama_models_dir"] = path
    save_config(cfg)
    ollama_proc.restart()
    time.sleep(2)


@router.post("/models-dir")
async def set_models_dir(req: DirRequest):
    p = req.path.strip().strip('"')
    if p:
        if not _valid(p) and _valid(os.path.join(p, "models")):
            p = os.path.join(p, "models")
        if not _valid(p):
            return {
                "success": False,
                "error": "Folder must contain 'blobs' and 'manifests'.",
            }
    if not state.begin_engine_operation("engine_control"):
        raise HTTPException(status_code=409, detail="Ollama is being updated. Try changing the models folder again shortly.")
    try:
        await run_in_threadpool(_apply_dir, p)
        return {"success": True, "path": p}
    finally:
        state.end_engine_operation("engine_control")


# ═══════════════════════════════════════════════════════════════
#  LIST / SELECT / DELETE
# ═══════════════════════════════════════════════════════════════

@router.get("")
async def list_models():
    cfg = load_config()
    url = cfg.get("ollama_url", "http://localhost:11434")
    try:
        r = requests.get(f"{url}/api/tags", timeout=4)
        models = r.json().get("models", [])
    except Exception:
        models = []

    running = {}
    try:
        r2 = requests.get(f"{url}/api/ps", timeout=2)
        for m in r2.json().get("models", []):
            running[m.get("name", "")] = m.get("size_vram", m.get("size", 0))
    except Exception:
        pass

    active = cfg.get("ollama_model", "")
    for m in models:
        m["active"] = (m.get("name") == active)
        m["running"] = m.get("name") in running
        m["mem_bytes"] = running.get(m.get("name"), 0)
    return {"models": models, "active_model": active, "engine_installed": os.path.exists(ENGINE_PATH)}


class SelectRequest(BaseModel):
    name: str


@router.post("/select")
async def select_model(req: SelectRequest):
    cfg = load_config()
    cfg["ollama_model"] = req.name
    save_config(cfg)
    core = state.peek_core()
    if core:
        core.offline_model = req.name
        core.config = cfg
    return {"success": True}


@router.delete("/{name}")
async def delete_model(name: str):
    cfg = load_config()
    url = cfg.get("ollama_url", "http://localhost:11434")
    try:
        r = requests.delete(f"{url}/api/delete", json={"name": name}, timeout=10)
        ok = r.status_code == 200
    except Exception:
        ok = False
    return {"success": ok}


# ═══════════════════════════════════════════════════════════════
#  PULL (background thread + socketio progress)
# ═══════════════════════════════════════════════════════════════

class PullRequest(BaseModel):
    name: str


@router.post("/pull")
async def pull_model(req: PullRequest):
    threading.Thread(target=_do_pull, args=(req.name,), daemon=True).start()
    return {"job_id": f"pull_{req.name}", "status": "started"}


def _do_pull(name):
    if not state.begin_engine_operation("model_pull"):
        _emit("error", {"message": "Ollama is being updated. Try the model pull again shortly."})
        return
    try:
        _do_pull_active(name)
    finally:
        state.end_engine_operation("model_pull")


def _do_pull_active(name):
    url = load_config().get("ollama_url", "http://localhost:11434")
    cancel = threading.Event()
    _pull_cancel[name] = cancel

    layers = {}                       # digest -> [completed, total]
    last_emit = 0.0
    last_t, last_bytes, speed = time.time(), 0, 0.0

    _emit("download_progress", {"key": name, "downloaded": 0, "total": 0,
                                "speed": 0, "eta": -1, "pct": 0})
    try:
        with requests.post(f"{url}/api/pull",
                           json={"model": name, "name": name, "stream": True},
                           stream=True, timeout=(10, None)) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if cancel.is_set():
                    return                      # closing the stream aborts the pull
                if not line:
                    continue
                try:
                    chunk = json.loads(line)
                except Exception:
                    continue

                if chunk.get("error"):
                    _emit("error", {"message": f"Pull failed for '{name}': {chunk['error']}"})
                    return

                digest = chunk.get("digest")
                if digest and chunk.get("total"):
                    layers[digest] = [chunk.get("completed", 0), chunk["total"]]

                now = time.time()
                if now - last_emit < 0.3:
                    continue
                last_emit = now

                done = sum(c for c, _ in layers.values())
                total = sum(t for _, t in layers.values())
                dt = now - last_t
                if dt >= 0.5:
                    inst = (done - last_bytes) / dt
                    speed = inst if speed == 0 else speed * 0.7 + inst * 0.3   # smooth
                    last_t, last_bytes = now, done
                eta = (total - done) / speed if speed > 0 and total > done else -1

                _emit("download_progress", {
                    "key": name, "downloaded": done, "total": total,
                    "speed": speed, "eta": eta,
                    "pct": int(done * 100 / total) if total else 0,
                })

        _emit("download_complete", {"key": name, "path": name})
    except requests.exceptions.ConnectionError:
        _emit("error", {"message": "Ollama isn't running. Start the engine first."})
    except Exception as e:
        _emit("error", {"message": f"Pull error for '{name}': {e}"})
    finally:
        _pull_cancel.pop(name, None)


# ═══════════════════════════════════════════════════════════════
#  PER-MODEL CONFIG
# ═══════════════════════════════════════════════════════════════

@router.get("/{name}/config")
async def get_model_config(name: str):
    cfg = load_config()
    model_cfg = cfg.get("model_configs", {}).get(name, {})
    result = dict(DEFAULT_MODEL_CONFIG)
    for key in DEFAULT_MODEL_CONFIG:
        if key in cfg:
            result[key] = cfg[key]
    result.update(model_cfg)
    return result


@router.post("/{name}/config")
async def save_model_config(name: str, values: dict):
    cfg = load_config()
    model_configs = cfg.setdefault("model_configs", {})
    model_configs[name] = {k: v for k, v in values.items() if k in DEFAULT_MODEL_CONFIG}
    save_config(cfg)
    return {"success": True}


@router.delete("/{name}/config")
async def reset_model_config(name: str):
    cfg = load_config()
    model_configs = cfg.setdefault("model_configs", {})
    model_configs.pop(name, None)
    save_config(cfg)
    return {"success": True}


@router.get("/online/{provider}/{model}/config")
async def get_online_model_config(provider: str, model: str):
    cfg = load_config()
    key = f"{provider}:{model}"
    result = dict(DEFAULT_ONLINE_MODEL_CONFIG)
    result.update(cfg.get("online_model_configs", {}).get(key, {}))
    return result


@router.post("/online/{provider}/{model}/config")
async def save_online_model_config(provider: str, model: str, values: dict):
    if "max_tokens" in values:
        max_tokens = values["max_tokens"]
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or not 1 <= max_tokens <= 200000:
            raise HTTPException(status_code=422, detail="max_tokens must be an integer from 1 to 200000")
    cfg = load_config()
    key = f"{provider}:{model}"
    configs = cfg.setdefault("online_model_configs", {})
    configs[key] = {
        k: v for k, v in values.items() if k in DEFAULT_ONLINE_MODEL_CONFIG
    }
    save_config(cfg)
    return {"success": True}


# ═══════════════════════════════════════════════════════════════
#  REGISTER LOCAL / HUGGINGFACE GGUF
# ═══════════════════════════════════════════════════════════════

class RegisterGGUFRequest(BaseModel):
    path: str
    name: str


class HFRegisterRequest(BaseModel):
    url: str


@router.post("/register-gguf-hf")
async def register_gguf_hf(req: HFRegisterRequest):
    """Look up a HuggingFace repo (optionally :QUANT suffix), download
    the matching .gguf file, and register it with Ollama. Runs in a
    background thread and reports progress via socketio, same pattern
    as /pull."""
    if state.ollama_update_active():
        raise HTTPException(status_code=409, detail="Ollama is being updated. Try registering the model again shortly.")
    threading.Thread(target=_do_hf_pull, args=(req.url,), daemon=True).start()
    return {"success": True, "started": True}


def _do_hf_pull(url):
    if not state.begin_engine_operation("hf_register"):
        _emit("error", {"message": "Ollama is being updated. Try registering the model again shortly."})
        return
    try:
        _do_hf_pull_active(url)
    finally:
        state.end_engine_operation("hf_register")


def _do_hf_pull_active(url):
    from manager import MODELS_DIR

    quant = None
    base = url
    stripped = url.replace("https://", "").replace("http://", "")
    if ":" in stripped:
        repo_part, quant = stripped.split(":", 1)
        base = "https://" + repo_part
    base = base.rstrip("/")
    repo = base.replace("https://huggingface.co/", "")

    if repo.count("/") != 1:
        _emit("error", {"message": f"Invalid HuggingFace URL: {url}"})
        return

    try:
        r = requests.get(f"https://huggingface.co/api/models/{repo}", timeout=15)
        r.raise_for_status()
        files = [s["rfilename"] for s in r.json().get("siblings", [])
                 if s.get("rfilename", "").endswith(".gguf")]
    except Exception as e:
        _emit("error", {"message": f"HF lookup failed: {e}"})
        return

    if not files:
        _emit("error", {"message": f"No .gguf files found in {repo}."})
        return

    chosen = None
    if quant:
        for f in files:
            if quant.lower() in f.lower():
                chosen = f
                break
        if not chosen:
            _emit("error", {"message": f"No file matching quant '{quant}'."})
            return
    else:
        chosen = files[0]

    model_name = os.path.splitext(chosen)[0].lower().replace("_", "-").replace(" ", "-")
    dl_url = f"https://huggingface.co/{repo}/resolve/main/{chosen}"
    os.makedirs(MODELS_DIR, exist_ok=True)
    dest = os.path.join(MODELS_DIR, chosen)

    try:
        with requests.get(dl_url, stream=True, timeout=30) as resp:
            resp.raise_for_status()
            with open(dest, "wb") as f:
                for chunk in resp.iter_content(chunk_size=1 << 20):
                    if chunk:
                        f.write(chunk)
    except Exception as e:
        _emit("error", {"message": f"HF download failed: {e}"})
        return

    modelfile_dir = os.path.join(ENGINE_DIR, "modelfiles")
    os.makedirs(modelfile_dir, exist_ok=True)
    modelfile = os.path.join(modelfile_dir, f"Modelfile_{model_name}")
    try:
        with open(modelfile, "w") as f:
            f.write(f'FROM {dest}\nPARAMETER num_ctx 4096\n')
        result = subprocess.run(
            [_ollama_exe(), "create", model_name, "-f", modelfile],
            capture_output=True, text=True, timeout=300,
            encoding="utf-8", errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
            env=_ollama_env())
        if result.returncode == 0:
            _emit("download_complete", {"key": model_name, "path": model_name})
        else:
            err = (result.stderr.strip() or result.stdout.strip())[:200]
            _emit("error", {"message": f"Register failed for '{model_name}': {err}"})
    except Exception as e:
        _emit("error", {"message": f"Register error for '{model_name}': {e}"})


@router.post("/register-gguf")
async def register_gguf(req: RegisterGGUFRequest):
    if not state.begin_engine_operation("hf_register"):
        raise HTTPException(status_code=409, detail="Ollama is being updated. Try registering the model again shortly.")
    try:
        modelfile_dir = os.path.join(ENGINE_DIR, "modelfiles")
        os.makedirs(modelfile_dir, exist_ok=True)
        modelfile = os.path.join(modelfile_dir, f"Modelfile_{req.name}")
        with open(modelfile, "w") as f:
            f.write(f'FROM {req.path}\nPARAMETER num_ctx 4096\n')
        result = subprocess.run(
            [_ollama_exe(), "create", req.name, "-f", modelfile],
            capture_output=True, text=True, timeout=300,
            encoding="utf-8", errors="replace",
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
            env=_ollama_env())
        if result.returncode == 0:
            return {"success": True}
        return {"success": False, "error": (result.stderr.strip() or result.stdout.strip())[:150]}
    except Exception as e:
        return {"success": False, "error": str(e)[:150]}
    finally:
        state.end_engine_operation("hf_register")