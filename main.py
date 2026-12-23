"""
main.py — HOROWA AI entry point (web UI edition)

Starts the FastAPI + socketio backend (backend.app.asgi_app) with
uvicorn in a background thread, then opens a PyWebView window
pointing at it. Replaces the old customtkinter main.py.
"""

import threading
import time
import atexit
import secrets
from urllib.parse import quote

import uvicorn

import manager
from manager import get_walkthrough
import os
import ollama_proc

HOST = "127.0.0.1"
# Port can be overridden via HOROWA_PORT env var; fallback to 5000
PORT = int(os.environ.get("HOROWA_PORT", "5000"))

_server = None


def _start_ollama():
    """Start the portable Ollama process once, if it is installed."""
    return ollama_proc.start()


def _stop_ollama():
    """Stop the managed Ollama process, allowing five seconds before kill."""
    return ollama_proc.stop()


atexit.register(_stop_ollama)


def _start_server():
    """Run uvicorn in this thread (daemon thread from main())."""
    from backend.app import asgi_app
    global _server
    config = uvicorn.Config(asgi_app, host=HOST, port=PORT, log_level="warning")
    _server = uvicorn.Server(config)
    _server.run()


def _wait_for_server(timeout=10):
    import urllib.request
    import urllib.error
    deadline = time.time() + timeout
    url = f"http://{HOST}:{PORT}/api/health"
    while time.time() < deadline:
        try:
            request = urllib.request.Request(
                url, headers={"X-Horowa-Token": os.environ["HOROWA_TOKEN"]}
            )
            urllib.request.urlopen(request, timeout=1)
            return True
        except Exception:
            time.sleep(0.2)
    return False


def main():
    os.environ["HOROWA_TOKEN"] = secrets.token_urlsafe(32)

    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor DPI aware
        except Exception:
            pass

    walkthrough = get_walkthrough()
    walkthrough.run_if_first_time()
    _start_ollama()

    server_thread = threading.Thread(target=_start_server, daemon=True)
    server_thread.start()
    if not _wait_for_server():
        message = "HOROWA AI could not start its local server. Please check the application logs and try again."
        if os.name == "nt":
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, message, "HOROWA AI", 0x10)
        else:
            print(message)
        if _server is not None:
            _server.should_exit = True
        raise SystemExit(1)

    from backend.api_settings import start_ollama_update_checker
    start_ollama_update_checker()

    import webview

    window = webview.create_window(
        "HOROWA AI",
        url=f"http://{HOST}:{PORT}/?token={quote(os.environ['HOROWA_TOKEN'])}",
        width=1180,
        height=780,
        min_size=(860, 560),
        background_color="#0B0D10",
        frameless=True,
        easy_drag=False,
    )

    # Expose window controls to JS BEFORE webview.start() — exposing
    # inside the 'loaded' event races with the page's own
    # DOMContentLoaded and window.pywebview.api may not exist yet
    # when the custom title bar tries to bind its click handlers.
    _maximized = {"on": False}

    def move_by(dx, dy):
        # Ignore drag deltas while maximized (dragging a maximized
        # frameless window has no sane "position" to move from).
        if _maximized["on"]:
            return
        window.move(window.x + dx, window.y + dy)

    # pywebview's maximize() on a frameless window snaps to the full
    # monitor rect and draws over the taskbar. Instead we snap to the
    # real Windows work area (screen minus taskbar) ourselves and
    # restore the previous geometry when toggled back off.
    _restore_geom = {"x": None, "y": None, "w": 1180, "h": 780}

    def _work_area():
        if os.name != "nt":
            return None
        import ctypes
        from ctypes import wintypes
        rect = wintypes.RECT()
        ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)
        return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top

    def toggle_maximize():
        # pywebview's maximize() is not a toggle — track state ourselves
        # so the button (and double-click) can un-maximize too.
        if _maximized["on"]:
            window.resize(_restore_geom["w"], _restore_geom["h"])
            window.move(_restore_geom["x"], _restore_geom["y"])
            _maximized["on"] = False
            return

        _restore_geom["x"], _restore_geom["y"] = window.x, window.y
        _restore_geom["w"], _restore_geom["h"] = window.width, window.height

        area = _work_area()
        if area:
            x, y, w, h = area
            window.move(x, y)
            window.resize(w, h)
        else:
            window.maximize()
        _maximized["on"] = True

    def end_drag():
        # Safety valve: if a mouseup is missed (e.g. released outside
        # the window), the frontend calls this on blur/mouseleave so
        # a stuck "dragging" state can't fling the window off-screen.
        pass  # state lives in JS; this just gives it a no-op endpoint

    def pick_folder():
        result = window.create_file_dialog(webview.FOLDER_DIALOG)
        return result[0] if result else None

    def pick_file():
        result = window.create_file_dialog(webview.OPEN_DIALOG, file_types=("Python files (*.py)",))
        return result[0] if result else None

    window.expose(window.minimize)
    window.expose(toggle_maximize)
    window.expose(window.destroy)
    window.expose(move_by)
    window.expose(end_drag)
    window.expose(pick_folder)
    window.expose(pick_file)

    def _on_closed():
        _stop_ollama()
        if _server is not None:
            _server.should_exit = True

    window.events.closed += _on_closed

    def _on_loaded():
        print("WINDOW SIZE:", window.width, window.height)

    window.events.loaded += _on_loaded

    webview.start()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        traceback.print_exc()