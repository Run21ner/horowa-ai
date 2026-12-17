"""
backend/ws_handlers.py — socketio event handlers for HOROWA AI web UI

Two jobs:
  1. HorowaCore callbacks (on_gui_message, on_amplitude, ...) — passed
     into HorowaCore by state.init_core(), replacing the old tkinter
     GUI callbacks. These emit socketio events instead of touching a
     GUI object.
  2. @sio.event handlers — client -> server messages (chat, voice).

register(sio) must be called once from app.py after the AsyncServer
is created, since python-socketio's decorator API needs a live
`sio` instance to attach to.
"""

import re
import base64
import asyncio
import hmac
import threading
import uuid

from . import state
from . import stt_engine

_PREFIX_RE = re.compile(r'^\s*\[?HOROWA(?:\s*AI)?\]?\s*:\s*', re.IGNORECASE)

# session id -> chat_id, so streaming callbacks (which don't know
# which browser tab triggered them) can still target a room.
_active_chat = {}
_active_chat_lock = threading.RLock()
_active_sid = None
_pending_confirms = {}  # request_id -> threading.Event + result holder
_confirm_context = threading.local()


def check_cancel(sid):
    return state.check_cancel(sid)


def state_token():
    from .app import API_TOKEN
    return API_TOKEN


def _schedule_stream_end(sid, chat_id, full_text):
    sio = state.get_sio()
    loop = state.get_loop()
    if sio is None or loop is None:
        return

    async def emit_events():
        await sio.emit(
            "stream_end",
            {"chat_id": chat_id, "full_text": full_text},
            to=sid,
        )
        try:
            from fastapi.concurrency import run_in_threadpool
            from .api_context import build_context_usage
            usage = await run_in_threadpool(build_context_usage, chat_id or "")
            await sio.emit("context_usage", usage, to=sid)
        except Exception as error:
            print(f"[CONTEXT] Could not emit context usage: {error}")

    asyncio.run_coroutine_threadsafe(emit_events(), loop)


def register(sio):
    """Attach all @sio.event handlers to the given AsyncServer."""

    @sio.event
    async def connect(sid, environ, auth=None):
        global _active_sid
        token = auth.get("token") if isinstance(auth, dict) else None
        if not isinstance(token, str) or not hmac.compare_digest(token, state_token()):
            return False
        _active_sid = sid
        state.clear_cancel(sid)
        print(f"[WS] Client connected: {sid}")

    @sio.event
    async def disconnect(sid):
        global _active_sid
        state.set_cancel(sid)
        with _active_chat_lock:
            _active_chat.pop(sid, None)
        if _active_sid == sid:
            _active_sid = None
        print(f"[WS] Client disconnected: {sid}")

    @sio.event
    async def stop_generation(sid, data):
        state.set_cancel(sid)

    @sio.event
    async def select_chat(sid, data):
        chat_id = (data or {}).get("chat_id")
        with _active_chat_lock:
            _active_chat[sid] = chat_id
        if chat_id:
            from core import tasks
            from fastapi.concurrency import run_in_threadpool

            try:
                task_items = await run_in_threadpool(tasks.list_tasks, chat_id)
            except ValueError as exc:
                await sio.emit("error", {"message": str(exc)}, to=sid)
                task_items = []
        else:
            task_items = []
        await sio.emit("tasks_updated", {"chat_id": chat_id, "tasks": task_items}, to=sid)

    @sio.event
    async def confirm_response(sid, data):
        req_id = (data or {}).get("id")
        allowed = bool((data or {}).get("allowed"))
        entry = _pending_confirms.get(req_id)
        if entry and entry["sid"] == sid:
            entry["result"] = allowed
            entry["event"].set()

    @sio.event
    async def chat_message(sid, data):
        text    = (data or {}).get("text", "")
        chat_id = (data or {}).get("chat_id")
        options = (data or {}).get("options") or {}
        if not text.strip():
            return
        with _active_chat_lock:
            _active_chat[sid] = chat_id

        state.clear_cancel(sid)
        import threading
        await sio.emit("thinking", {"active": True}, to=sid)
        threading.Thread(target=_run_chat,
               args=(sid, None, text, chat_id, options), daemon=True).start()

    @sio.event
    async def voice_input(sid, data):
        """Browser-recorded audio (webm/opus, base64) -> transcribe ->
        route through the same command pipeline as typed chat."""
        audio_b64 = (data or {}).get("audio_base64", "")
        chat_id   = (data or {}).get("chat_id")
        if not audio_b64:
            await sio.emit("error", {"message": "voice_input: no audio provided"}, to=sid)
            return
        with _active_chat_lock:
            _active_chat[sid] = chat_id

        try:
            raw_bytes = base64.b64decode(audio_b64)
        except Exception as e:
            await sio.emit("error", {"message": f"voice_input: bad audio data ({e})"}, to=sid)
            return

        state.clear_cancel(sid)
        import threading
        await sio.emit("voice_state", {"state": "PROCESSING"}, to=sid)
        threading.Thread(target=_run_voice,
               args=(sid, None, raw_bytes, chat_id), daemon=True).start()


def _run_voice(sid, core, raw_bytes, chat_id):
    if not state.begin_engine_operation("chat_generation"):
        _emit("error", {"message": "Ollama is being updated. Try voice input again shortly."}, to=sid)
        _emit("voice_state", {"state": "IDLE"}, to=sid)
        return
    try:
        _run_voice_active(sid, core, raw_bytes, chat_id)
    finally:
        state.end_engine_operation("chat_generation")


def _run_voice_active(sid, core, raw_bytes, chat_id):
    """Runs on a real OS thread. Decodes, transcribes, then reuses the
    same pipeline as typed chat (process_command + emit)."""
    sio = state.get_sio()
    loop = state.get_loop()
    try:
        core = state.get_core()
    except Exception as e:
        asyncio.run_coroutine_threadsafe(sio.emit("error", {"message": f"Core failed to load: {e}"}, to=sid), loop)
        _schedule_stream_end(sid, chat_id, "")
        asyncio.run_coroutine_threadsafe(sio.emit("thinking", {"active": False}, to=sid), loop)
        return

    try:
        pcm16 = stt_engine.decode_to_pcm16(raw_bytes)
    except Exception as e:
        asyncio.run_coroutine_threadsafe(
            sio.emit("error", {"message": f"voice_input: decode failed ({e})"}, to=sid), loop)
        asyncio.run_coroutine_threadsafe(
            sio.emit("voice_state", {"state": "IDLE"}, to=sid), loop)
        state.clear_cancel(sid)
        return

    if state.check_cancel(sid):
        asyncio.run_coroutine_threadsafe(
            sio.emit("voice_state", {"state": "IDLE"}, to=sid), loop)
        state.clear_cancel(sid)
        return

    text = stt_engine.transcribe(pcm16)

    if state.check_cancel(sid):
        asyncio.run_coroutine_threadsafe(
            sio.emit("voice_state", {"state": "IDLE"}, to=sid), loop)
        state.clear_cancel(sid)
        return

    if not text:
        asyncio.run_coroutine_threadsafe(
            sio.emit("error", {"message": "voice_input: could not understand audio"}, to=sid), loop)
        asyncio.run_coroutine_threadsafe(
            sio.emit("voice_state", {"state": "IDLE"}, to=sid), loop)
        state.clear_cancel(sid)
        return

    asyncio.run_coroutine_threadsafe(
        sio.emit("chat_message_recognized", {"text": text, "sender": "VOICE"}, to=sid), loop)
    asyncio.run_coroutine_threadsafe(
        sio.emit("thinking", {"active": True}, to=sid), loop)

    if state.check_cancel(sid):
        asyncio.run_coroutine_threadsafe(
            sio.emit("thinking", {"active": False}, to=sid), loop)
        asyncio.run_coroutine_threadsafe(
            sio.emit("voice_state", {"state": "IDLE"}, to=sid), loop)
        _schedule_stream_end(sid, chat_id, "*(stopped)*")
        state.clear_cancel(sid)
        return
    from core import permissions
    permissions.set_web_enabled(False)
    from core import projects
    projects.set_active(None)
    from core import tasks
    tasks.set_chat_id(chat_id)
    _confirm_context.sid = sid
    try:
        response = core.process_command(
            text, speaker_on=True, sid=sid,
            options={"context_chat_id": chat_id},
        )
    finally:
        _confirm_context.sid = None
        tasks.set_chat_id(None)
    response = _PREFIX_RE.sub('', response or "") or \
        "*(No text returned. Expand the tools panel to see what happened.)*"

    if chat_id:
        from manager import append_message
        append_message(chat_id, "user", text)
        append_message(chat_id, "assistant", response)

    asyncio.run_coroutine_threadsafe(
        sio.emit("thinking", {"active": False}, to=sid), loop)
    asyncio.run_coroutine_threadsafe(
        sio.emit("voice_state", {"state": "IDLE"}, to=sid), loop)
    asyncio.run_coroutine_threadsafe(
        sio.emit("chat_message_recognized", {"text": response, "sender": "HOROWA AI"}, to=sid), loop)
    _schedule_stream_end(sid, chat_id, response)
    state.clear_cancel(sid)


def _run_chat(sid, core, text, chat_id, options=None):
    from core import tasks

    tasks.set_chat_id(chat_id)
    try:
        if not state.begin_engine_operation("chat_generation"):
            _emit("error", {"message": "Ollama is being updated. Try sending your message again shortly."}, to=sid)
            _emit("thinking", {"active": False}, to=sid)
            _schedule_stream_end(sid, chat_id, "")
            return
        try:
            _run_chat_active(sid, core, text, chat_id, options)
        finally:
            state.end_engine_operation("chat_generation")
    finally:
        tasks.set_chat_id(None)


def _run_chat_active(sid, core, text, chat_id, options=None):
    """Runs on a socketio background task (its own greenlet/thread)."""
    loop = state.get_loop()
    sio = state.get_sio()
    try:
        core = state.get_core()
    except Exception as e:
        asyncio.run_coroutine_threadsafe(sio.emit("error", {"message": f"Core failed to load: {e}"}, to=sid), loop)
        _schedule_stream_end(sid, chat_id, "")
        asyncio.run_coroutine_threadsafe(sio.emit("thinking", {"active": False}, to=sid), loop)
        return

    from core import permissions
    permissions.set_web_enabled((options or {}).get("web_search"))
    from core import projects
    options = dict(options or {})
    options["context_chat_id"] = chat_id
    proj = projects.get_project(options.get("project_id") or "")
    projects.set_active(proj["path"] if proj else None)
    options["project"] = proj["path"] if proj else None
    _confirm_context.sid = sid
    try:
        response = core.process_command(text, speaker_on=False, sid=sid, options=options)
    finally:
        _confirm_context.sid = None
    response = _PREFIX_RE.sub('', response or "") or \
        "*(No text returned. Expand the tools panel to see what happened.)*"

    if chat_id:
        from manager import append_message, load_chat, save_chat
        append_message(chat_id, "user", text)
        append_message(chat_id, "assistant", response)
        c = load_chat(chat_id)
        if c is not None:
            c["project_id"] = proj["id"] if proj else None
            save_chat(c)

    asyncio.run_coroutine_threadsafe(
        sio.emit("thinking", {"active": False}, to=sid), loop)
    _schedule_stream_end(sid, chat_id, response)
    state.clear_cancel(sid)


# ═══════════════════════════════════════════════════════════════
#  HORACORE CALLBACKS (replace old tkinter GUI callbacks)
# ═══════════════════════════════════════════════════════════════
#
# HorowaCore invokes these synchronously from worker threads, not the
# asyncio event loop, so each one hands off via emit(sio) which is a
# thread-safe fire-and-forget wrapper (see _emit below).

def _emit(event, data, to=None):
    sio = state.get_sio()
    loop = state.get_loop()
    if sio is None or loop is None:
        return
    asyncio.run_coroutine_threadsafe(sio.emit(event, data, to=to), loop)


def emit_tasks_updated(chat_id):
    from core import tasks

    payload = {"chat_id": chat_id, "tasks": tasks.list_tasks(chat_id)}
    with _active_chat_lock:
        sessions = [
            sid for sid, active_chat_id in _active_chat.items()
            if active_chat_id == chat_id
        ]
    for sid in sessions:
        _emit("tasks_updated", payload, to=sid)


def on_gui_message(text, sender="USER"):
    """Route recognized hotword commands through the active chat pipeline."""
    sid = _active_sid
    if sid is None:
        _emit("chat_message_recognized", {"text": text, "sender": sender})
        return
    with _active_chat_lock:
        chat_id = _active_chat.get(sid)
    if not chat_id:
        from manager import create_chat
        chat_id = create_chat()["id"]
        with _active_chat_lock:
            _active_chat[sid] = chat_id
    _emit("chat_message_recognized", {"text": text, "sender": sender}, to=sid)
    _emit("thinking", {"active": True}, to=sid)
    threading.Thread(
        target=_run_chat, args=(sid, None, text, chat_id, {}), daemon=True
    ).start()


def on_amplitude(active, level=0.0):
    _emit("amplitude", {"active": active, "level": level})


def on_hotword_detected():
    _emit("voice_state", {"state": "LISTENING"})


def on_stream_chunk(text, final=False):
    _emit("stream_chunk", {"text": text, "final": final})


def on_thinking_chunk(text, final=False):
    _emit("thinking_chunk", {"text": text, "final": final})


def on_tool_call(data):
    _emit("tool_call", data)


def on_confirm_request(command, reason):
    """Wait for the web UI to approve a request, denying on timeout."""
    req_id = str(uuid.uuid4())
    evt = threading.Event()
    sid = getattr(_confirm_context, "sid", None)
    _pending_confirms[req_id] = {"event": evt, "result": False, "sid": sid}

    _emit("confirm_request", {
        "id": req_id, "command": command, "reason": reason
    }, to=sid)

    answered = evt.wait(timeout=60)
    entry = _pending_confirms.pop(req_id, None)
    if not answered or entry is None:
        return False
    return entry["result"]


def on_minimize_request():
    pass  # no native window to minimize from the backend