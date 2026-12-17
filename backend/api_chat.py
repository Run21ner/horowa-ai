"""
backend/api_chat.py — /api/chat REST endpoints for HOROWA AI web UI

Blocking request/response chat. For token-by-token streaming, the
client should use the socketio 'chat_message' event instead (see
ws_handlers.py) — this endpoint just runs process_command() and
returns the full text in one shot.

process_command() is CPU/IO-blocking (network calls to AI providers,
Ollama streaming, etc.), so it's run in a thread via
run_in_threadpool instead of awaited directly on the event loop —
otherwise one slow AI response would stall every other request the
server is handling.
"""

import os
import re
import uuid

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from manager import (
    create_chat, load_chat, append_message, list_chats,
    rename_chat, _chat_path, DATA_DIR,
)
from . import state

router = APIRouter(prefix="/api", tags=["chat"])
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
MAX_UPLOAD_BYTES = 25 * 1024 * 1024

_PREFIX_RE = re.compile(r'^\s*\[?HOROWA(?:\s*AI)?\]?\s*:\s*', re.IGNORECASE)


class ChatRequest(BaseModel):
    message: str
    chat_id: str | None = None


class ChatResponse(BaseModel):
    response: str
    chat_id: str


class RenameChatRequest(BaseModel):
    title: str


class RestoreChatRequest(BaseModel):
    chat_id: str


def _process_chat_command(core, message, chat_id):
    from core import tasks

    tasks.set_chat_id(chat_id)
    try:
        return core.process_command(
            message, False, options={"context_chat_id": chat_id},
        )
    finally:
        tasks.set_chat_id(None)


@router.post("/upload")
async def upload(file: UploadFile = File(...)):
    try:
        contents = await file.read(MAX_UPLOAD_BYTES + 1)
        if len(contents) > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="Upload exceeds 25 MiB.")

        filename = os.path.basename((file.filename or "file").replace("\\", "/"))
        filename = re.sub(r'[<>:"|?*\x00-\x1f]', "_", filename).strip(" .")[:180] or "file"
        file_id = uuid.uuid4().hex[:10]
        os.makedirs(UPLOAD_DIR, exist_ok=True)
        path = os.path.join(UPLOAD_DIR, f"{file_id}_{filename}")
        with open(path, "wb") as destination:
            destination.write(contents)
        return {"id": file_id, "name": filename}
    finally:
        await file.close()


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest):
    if not state.begin_engine_operation("chat_generation"):
        raise HTTPException(status_code=409, detail="Ollama is being updated. Try sending your message again shortly.")
    try:
        chat_id = req.chat_id
        if not chat_id:
            chat_id = create_chat()["id"]

        core = await run_in_threadpool(state.get_core)
        saved_chat = load_chat(chat_id)
        core.restore_history((saved_chat or {}).get("messages", []), chat_id)
        append_message(chat_id, "user", req.message)
        raw = await run_in_threadpool(_process_chat_command, core, req.message, chat_id)
        text = _PREFIX_RE.sub('', raw or "")

        append_message(chat_id, "assistant", text)

        return ChatResponse(response=text, chat_id=chat_id)
    finally:
        state.end_engine_operation("chat_generation")


@router.get("/chats")
async def get_chats():
    return list_chats()


@router.get("/chats/{chat_id}")
async def get_chat(chat_id: str):
    data = load_chat(chat_id)
    if data is None:
        return {"error": "not found"}
    return data


@router.post("/chats")
async def new_chat():
    return create_chat()


@router.patch("/chats/{chat_id}")
async def patch_chat(chat_id: str, req: RenameChatRequest):
    data = rename_chat(chat_id, req.title)
    if data is None:
        return {"success": False, "error": "not found"}
    return {"success": True, "chat": data}


@router.delete("/chats/{chat_id}")
async def delete_chat(chat_id: str):
    path = _chat_path(chat_id)
    if os.path.exists(path):
        os.remove(path)
        return {"success": True}
    return {"success": False, "error": "not found"}


@router.post("/chat/clear-memory")
async def clear_memory(payload: dict | None = None):
    core = state.peek_core()
    if core:
        if core._provider:
            core._provider.clear_memory()
        core._ollama_history = []
        chat_id = (payload or {}).get("chat_id")
        if chat_id:
            context = core._context_by_chat.setdefault(chat_id, {})
            context["history"] = []
            context["history_override"] = True
    return {"success": True}


@router.post("/chat/restore")
async def restore_chat(req: RestoreChatRequest):
    data = load_chat(req.chat_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Chat not found")
    core = await run_in_threadpool(state.get_core)
    core.restore_history(data.get("messages", [])[-40:], req.chat_id)
    return {"success": True, "messages_loaded": min(40, len(data.get("messages", [])))}