import os
import subprocess

from manager import ENGINE_PATH, OLLAMA_DATA_DIR, load_config

_proc = None


def models_dir():
    return load_config().get("ollama_models_dir") or OLLAMA_DATA_DIR


def start():
    global _proc
    if not os.path.exists(ENGINE_PATH):
        return
    env = os.environ.copy()
    env["OLLAMA_MODELS"] = models_dir()
    env["OLLAMA_HOST"] = "127.0.0.1:11434"
    _proc = subprocess.Popen(
        [ENGINE_PATH, "serve"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )


def stop():
    global _proc
    if _proc and _proc.poll() is None:
        _proc.terminate()
        try:
            _proc.wait(timeout=5)
        except Exception:
            _proc.kill()
    _proc = None


def restart():
    stop()
    start()
