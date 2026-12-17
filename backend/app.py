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

import hmac
import os
import secrets

import socketio
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from manager import BASE_DIR
from . import state
from . import ws_handlers

FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")
ALLOWED_ORIGINS = ["http://127.0.0.1:5000", "http://localhost:5000"]
API_TOKEN = os.environ.get("HOROWA_TOKEN") or secrets.token_urlsafe(32)
os.environ["HOROWA_TOKEN"] = API_TOKEN


async def require_api_token(x_horowa_token: str | None = Header(default=None)):
    if not x_horowa_token or not hmac.compare_digest(x_horowa_token, API_TOKEN):
        raise HTTPException(status_code=401, detail="Invalid or missing Horowa token")

# ═══════════════════════════════════════════════════════════════
#  FASTAPI APP
# ═══════════════════════════════════════════════════════════════

fastapi_app = FastAPI(title="HOROWA AI")

fastapi_app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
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


@fastapi_app.get("/api/health", dependencies=[Depends(require_api_token)])
async def health():
    return {"status": "ok", "mode": state.get_mode()}


@fastapi_app.post("/api/mode", dependencies=[Depends(require_api_token)])
async def set_mode(payload: dict):
    mode = (payload or {}).get("mode", "").upper()
    if mode not in ("ONLINE", "OFFLINE"):
        return {"success": False, "error": "mode must be ONLINE or OFFLINE"}
    state.set_mode(mode)
    return {"success": True, "mode": mode}


# Route modules register themselves on fastapi_app (created lazily so
# they can import `state` without circular-import issues).
def _register_routes():
    from . import api_chat, api_context, api_models, api_settings, api_downloads, api_stt, api_projects
    auth = [Depends(require_api_token)]
    fastapi_app.include_router(api_chat.router, dependencies=auth)
    fastapi_app.include_router(api_context.router, dependencies=auth)
    fastapi_app.include_router(api_models.router, dependencies=auth)
    fastapi_app.include_router(api_settings.router, dependencies=auth)
    fastapi_app.include_router(api_downloads.router, dependencies=auth)
    fastapi_app.include_router(api_stt.router, dependencies=auth)
    fastapi_app.include_router(api_projects.router, dependencies=auth)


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

sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins=ALLOWED_ORIGINS)
state.attach_sio(sio)
ws_handlers.register(sio)

# Wraps fastapi_app so one ASGI app serves both HTTP and WebSocket.
asgi_app = socketio.ASGIApp(sio, other_asgi_app=fastapi_app)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(asgi_app, host="127.0.0.1", port=5000)