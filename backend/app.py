"""
backend/app.py — FastAPI app + socketio server for HOROWA AI web UI

Wires together:
  - FastAPI (REST routes, static frontend serving)
  - python-socketio AsyncServer (streaming, live status)
  - state.py (HorowaCore instance, shared config access)

Run directly for dev (`python -m backend.app`) or import `asgi_app`
into main.py's PyWebView wrapper, which starts it with uvicorn in a
background thread.
"""

import os

import socketio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from manager import BASE_DIR
from . import state
from . import ws_handlers

FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")

# ═══════════════════════════════════════════════════════════════
#  FASTAPI APP
# ═══════════════════════════════════════════════════════════════

fastapi_app = FastAPI(title="HOROWA AI")

fastapi_app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],       # local desktop app only; not internet-facing
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@fastapi_app.on_event("startup")
async def _startup():
    _capture_loop()
    print("[APP] Ready (core loads on first message).")


def _capture_loop():
    """Called once from the FastAPI startup event so worker threads
    have a live loop reference — calling asyncio.get_event_loop() from
    a plain (non-asyncio) thread has no current loop and is unreliable
    across Python versions."""
    import asyncio
    from . import state
    state.set_loop(asyncio.get_running_loop())


@fastapi_app.get("/api/health")
async def health():
    return {"status": "ok", "mode": state.get_mode()}


@fastapi_app.post("/api/mode")
async def set_mode(payload: dict):
    mode = (payload or {}).get("mode", "").upper()
    if mode not in ("ONLINE", "OFFLINE"):
        return {"success": False, "error": "mode must be ONLINE or OFFLINE"}
    state.set_mode(mode)
    return {"success": True, "mode": mode}


# Route modules register themselves on fastapi_app (created lazily so
# they can import `state` without circular-import issues).
def _register_routes():
    from . import api_chat, api_models, api_settings, api_downloads, api_stt, api_projects
    fastapi_app.include_router(api_chat.router)
    fastapi_app.include_router(api_models.router)
    fastapi_app.include_router(api_settings.router)
    fastapi_app.include_router(api_downloads.router)
    fastapi_app.include_router(api_stt.router)
    fastapi_app.include_router(api_projects.router)


try:
    _register_routes()
except ImportError as e:
    # Expected until the api_*.py files exist (later Phase 1 steps).
    print(f"[APP] Route modules not ready yet: {e}")

# Serve the built frontend (frontend/index.html etc.) once it exists.
if os.path.isdir(FRONTEND_DIR):
    fastapi_app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


# ═══════════════════════════════════════════════════════════════
#  SOCKET.IO SERVER
# ═══════════════════════════════════════════════════════════════

sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")
state.attach_sio(sio)
ws_handlers.register(sio)

# Wraps fastapi_app so one ASGI app serves both HTTP and WebSocket.
asgi_app = socketio.ASGIApp(sio, other_asgi_app=fastapi_app)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(asgi_app, host="127.0.0.1", port=5000)