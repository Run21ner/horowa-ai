"""
backend/state.py — Shared backend state for HOROWA AI web UI

Holds the single HorowaCore instance and callback plumbing so
api_*.py route modules and ws_handlers.py don't each construct
their own copy or import each other directly (avoids circular
imports between FastAPI routes and the socketio layer).

Core initialization is lazy and thread-safe; access it through the
module-level getters below.
"""

import threading
import asyncio

from manager import load_config, save_config

# ═══════════════════════════════════════════════════════════════
#  MODULE STATE
# ═══════════════════════════════════════════════════════════════

_core = None                 # HorowaCore instance, set by init_core()
_sio = None                  # python-socketio AsyncServer, set by attach_sio()
_loop = None                 # the asyncio event loop uvicorn is running on
_lock = threading.Lock()
_init_lock = threading.Lock()
_cancel_flags = {}          # sid -> cancellation requested
_engine_ops_lock = threading.Lock()
_active_engine_ops = {
    "model_pull": 0,
    "hf_register": 0,
    "chat_generation": 0,
    "engine_control": 0,
}
_ollama_update_active = False

_current_mode = "OFFLINE"    # mirrors core.mode / old app.get_mode()


# ═══════════════════════════════════════════════════════════════
#  INIT
# ═══════════════════════════════════════════════════════════════

def attach_sio(sio):
    """Called once from app.py after the socketio server is created."""
    global _sio
    _sio = sio


def set_loop(loop):
    """Called once from app.py's startup event with the running asyncio
    loop, so worker threads (chat/voice processing) can schedule emits
    back onto it via run_coroutine_threadsafe without relying on the
    unreliable/deprecated get_event_loop() fallback."""
    global _loop
    _loop = loop


def get_loop():
    return _loop


def init_core():
    """
    Construct the single HorowaCore for the process. Callbacks passed
    to HorowaCore emit socketio events instead of calling into a
    tkinter GUI object (see ws_handlers.py for the emit helpers).
    """
    global _core
    with _init_lock:
        return _init_core_locked()


def _init_core_locked():
    global _core
    if _core is not None:
        return _core

    from manager import get_core
    HorowaCore = get_core()

    # Import here (not top-level) to dodge a circular import: ws_handlers
    # imports state, and these callbacks live in ws_handlers.
    from . import ws_handlers as wsh

    def _cancel_check(sid):
        if sid is None:
            return False
        cancelled = check_cancel(sid)
        if cancelled:
            clear_cancel(sid)
        return cancelled

    _core = HorowaCore(
        gui_callback=wsh.on_gui_message,
        amplitude_callback=wsh.on_amplitude,
        hotword_callback=wsh.on_hotword_detected,
        stream_callback=wsh.on_stream_chunk,
        thinking_callback=wsh.on_thinking_chunk,
        tool_callback=wsh.on_tool_call,
        confirm_callback=wsh.on_confirm_request,
        minimize_callback=wsh.on_minimize_request,
        cancel_check=_cancel_check,
    )
    _core.mode = _current_mode
    if _core.config.get("hotword_enabled", True):
        _core.start_mic()
    return _core


def get_core():
    return _core or init_core()


def peek_core():
    """Returns the core if already loaded, else None. Never triggers loading."""
    return _core


def get_sio():
    return _sio


def set_cancel(sid):
    with _lock:
        _cancel_flags[sid] = True


def check_cancel(sid):
    with _lock:
        return _cancel_flags.get(sid, False)


def clear_cancel(sid):
    with _lock:
        _cancel_flags.pop(sid, None)


def begin_engine_operation(kind):
    if kind not in _active_engine_ops:
        raise ValueError(f"Unknown engine operation: {kind}")
    with _engine_ops_lock:
        if _ollama_update_active:
            return False
        _active_engine_ops[kind] += 1
        return True


def end_engine_operation(kind):
    if kind not in _active_engine_ops:
        raise ValueError(f"Unknown engine operation: {kind}")
    with _engine_ops_lock:
        if _active_engine_ops[kind] <= 0:
            raise RuntimeError(f"Engine operation is not active: {kind}")
        _active_engine_ops[kind] -= 1


def begin_ollama_update():
    global _ollama_update_active
    with _engine_ops_lock:
        if _ollama_update_active:
            return False, "An Ollama engine update is already in progress."
        busy = [name for name, count in _active_engine_ops.items() if count]
        if busy:
            labels = {
                "model_pull": "a model pull",
                "hf_register": "a model registration",
                "chat_generation": "chat generation",
                "engine_control": "an engine configuration change",
            }
            return False, f"Cannot update Ollama while {', '.join(labels[name] for name in busy)} is in progress."
        _ollama_update_active = True
        return True, ""


def end_ollama_update():
    global _ollama_update_active
    with _engine_ops_lock:
        _ollama_update_active = False


def ollama_update_active():
    with _engine_ops_lock:
        return _ollama_update_active


# ═══════════════════════════════════════════════════════════════
#  MODE (ONLINE/OFFLINE badge) — mirrors old main_GUI.update_status
# ═══════════════════════════════════════════════════════════════

def get_mode():
    return _current_mode


def set_mode(mode):
    global _current_mode
    with _lock:
        _current_mode = mode
    if _core is not None:
        _core.mode = mode


# ═══════════════════════════════════════════════════════════════
#  CONFIG passthrough (kept here so routes don't import manager
#  directly everywhere — one place to swap storage later if needed)
# ═══════════════════════════════════════════════════════════════

def read_config():
    return load_config()


def write_config(cfg):
    save_config(cfg)