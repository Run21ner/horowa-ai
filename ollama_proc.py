import os
import subprocess
import threading
from urllib.parse import urlsplit

from manager import ENGINE_PATH, OLLAMA_DATA_DIR, load_config

_proc = None
_lock = threading.RLock()


def models_dir():
    return load_config().get("ollama_models_dir") or OLLAMA_DATA_DIR


def start():
    global _proc
    with _lock:
        if _proc is not None and _proc.poll() is None:
            return _proc
        _proc = None
        if not os.path.exists(ENGINE_PATH):
            return None

        cfg = load_config()
        ollama_url = cfg.get("ollama_url", "http://127.0.0.1:11434")
        parsed_url = urlsplit(ollama_url)
        ollama_host = parsed_url.netloc or parsed_url.path
        env = os.environ.copy()
        env["OLLAMA_MODELS"] = models_dir()
        env["OLLAMA_HOST"] = ollama_host.rstrip("/")
        _proc = subprocess.Popen(
            [ENGINE_PATH, "serve"],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        return _proc


def stop():
    global _proc
    with _lock:
        proc = _proc
        if proc is None:
            return
        try:
            if proc.poll() is None:
                try:
                    proc.terminate()
                except OSError:
                    if proc.poll() is None:
                        raise
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    try:
                        proc.kill()
                    except OSError:
                        if proc.poll() is None:
                            raise
                    proc.wait(timeout=5)
        finally:
            if proc.poll() is not None:
                _proc = None


def is_running():
    with _lock:
        return _proc is not None and _proc.poll() is None


def restart():
    stop()
    start()
