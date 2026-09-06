"""
main.py — HOROWA AI entry point
"""

import threading
import subprocess
import os
import re
import sys
import atexit

_PREFIX_RE = re.compile(r'^\s*\[?HOROWA(?:\s*AI)?\]?\s*:\s*', re.IGNORECASE)

import manager
from manager import ENGINE_DIR, ENGINE_PATH, OLLAMA_DATA_DIR, get_core, get_gui, get_walkthrough

_ollama_proc = None

def _start_ollama():
    global _ollama_proc
    if not os.path.exists(ENGINE_PATH):
        return
    try:
        # Portable mode: models live inside horowa_engine/data (not
        # %USERPROFILE%\.ollama), and the server only binds localhost.
        env = os.environ.copy()
        env["OLLAMA_MODELS"] = OLLAMA_DATA_DIR
        env["OLLAMA_HOST"]   = "127.0.0.1:11434"
        _ollama_proc = subprocess.Popen(
            [ENGINE_PATH, "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
            env=env
        )
        print(f"[OLLAMA] Started portable engine (PID {_ollama_proc.pid}) — models: {OLLAMA_DATA_DIR}")
    except Exception as e:
        print(f"[OLLAMA] Failed to start: {e}")

def _stop_ollama():
    global _ollama_proc
    if _ollama_proc and _ollama_proc.poll() is None:
        try:
            _ollama_proc.terminate()
            _ollama_proc.wait(timeout=5)
            print("[OLLAMA] Engine stopped.")
        except Exception as e:
            print(f"[OLLAMA] Stop error: {e}")

atexit.register(_stop_ollama)


def main():
    walkthrough = get_walkthrough()
    walkthrough.run_if_first_time()
    _start_ollama()

    _stream_started = False

    def stream_partial(text, final=False):
        nonlocal _stream_started
        if not _stream_started:
            app.after(0, lambda: app._console_write("[HOROWA]: "))
            _stream_started = True
        app.after(0, lambda t=text: app._console_write(t))
        if final:
            app.after(0, app._console_write_finish)
            _stream_started = False

    def confirm_command(command, reason):
        import customtkinter as ctk
        result = [False]
        dialog = ctk.CTkToplevel(app)
        dialog.title("")
        dialog.geometry("480x200")
        dialog.configure(fg_color="#0a0f18")
        dialog.overrideredirect(True)
        dialog.attributes("-alpha", 0.96)
        dialog.attributes("-topmost", True)
        dialog.grab_set()

        ctk.CTkLabel(dialog, text="⚡ Command Approval",
                     font=("Segoe UI", 14, "bold"), text_color="#ffaa00").pack(pady=(18, 6))
        ctk.CTkLabel(dialog, text=f"  {command}",
                     font=("Courier", 11), text_color="#00fbff",
                     fg_color="#0d1a24", corner_radius=8).pack(fill="x", padx=24, pady=4)
        ctk.CTkLabel(dialog, text=f"Reason: {reason}",
                     font=("Segoe UI", 10), text_color="#666").pack(pady=2)

        btn_frame = ctk.CTkFrame(dialog, fg_color="transparent")
        btn_frame.pack(pady=14)

        def approve(): result[0] = True;  dialog.destroy()
        def deny():    result[0] = False; dialog.destroy()

        ctk.CTkButton(btn_frame, text="✓ Approve", width=110,
                      fg_color="#00fbff", text_color="#000",
                      font=("Segoe UI", 11, "bold"),
                      corner_radius=8, command=approve).pack(side="left", padx=10)
        ctk.CTkButton(btn_frame, text="✕ Deny", width=110,
                      fg_color="transparent", border_width=1,
                      border_color="#ff4444", text_color="#ff4444",
                      font=("Segoe UI", 11, "bold"),
                      corner_radius=8, command=deny).pack(side="left", padx=10)
        dialog.wait_window()
        return result[0]

    def handle_input_pipeline(query, sender="USER"):
        if not query.strip():
            return
        clean = query.lower()
        if "switch to online"   in clean: app.update_status("ONLINE")
        elif "switch to offline" in clean: app.update_status("OFFLINE")

        app.log_msg(query, sender)
        app.show_thinking(True)

        def process():
            nonlocal _stream_started
            _stream_started = False
            # ONLY speak in voice mode
            response = core.process_command(query, speaker_on=app._voice_mode)
            app.after(0, lambda: finish(response))

        def finish(response):
            app.show_thinking(False)
            if response is None:
                return
            response = _PREFIX_RE.sub('', response)
            if core._streaming_completed:
                core._streaming_completed = False
                app.after(0, app._console_write_finish_deferred)
                return
            if app._voice_mode:
                app.log_msg(response, "HOROWA AI")
            else:
                # Online providers return the full reply at once — feed it
                # through the same typewriter reveal used for offline
                # streaming so it always appears letter by letter.
                app._console_write(response)
                app._console_write_finish_deferred()
            lower_r = response.lower()
            if any(k in lower_r for k in ("error", "not running", "not configured")):
                app.notify("error", "Something went wrong", response[:80])
            # ONLY speak in voice mode
            if app._voice_mode:
                core.add_to_speech(response)

        threading.Thread(target=process, daemon=True).start()

    def on_hotword_detected():
        app.after(0, _wake_from_hotword)

    def _wake_from_hotword():
        msg = "Online. How can I help?"
        app.log_msg(msg, "HOROWA AI")
        app.notify("voice", "Voice activated", "Listening for your command…")
        if app._voice_mode:
            core.add_to_speech(msg)

    def on_amplitude(active, amp=0.0):
        app.set_sphere_active(active, amp)

    def toggle_mic():
        core.mic_active = app.mic_on
        if app.mic_on:
            core.start_mic()

    def toggle_speaker():
        pass  # speaker_on already toggled by GUI

    def toggle_mode():
        current = app.get_mode()
        cfg = core._read_config()
        pname = cfg.get("online_provider", "gemini")
        model = cfg.get("online_model", "")
        if current == "OFFLINE":
            app.update_status("ONLINE")
            core.mode = "ONLINE"
            msg = f"Neural link established. {pname.title()} / {model or 'default'} active."
        else:
            app.update_status("OFFLINE")
            core.mode = "OFFLINE"
            offline = core.offline_model or "not set"
            msg = f"Satellite link severed. Offline model: {offline}."
        app.log_msg(msg, "SYSTEM")
        app.notify("info", "Mode switched", msg)
        if app._voice_mode:
            core.add_to_speech(msg)

    def toggle_hotword():
        core.hotword_active = app.hotword_on

    def minimize_window():
        app.after(0, app.iconify)

    HorowaGUI = get_gui()
    HorowaCore = get_core()

    app = HorowaGUI(
        handle_input_pipeline, toggle_mic,
        toggle_speaker, toggle_mode, toggle_hotword
    )

    core = HorowaCore(
        handle_input_pipeline,
        amplitude_callback=on_amplitude,
        hotword_callback=on_hotword_detected,
        stream_callback=stream_partial,
        confirm_callback=confirm_command,
        minimize_callback=minimize_window
    )

    app._core_ref = core
    app._settings_panel.core_ref = core
    app._models_panel.core_ref = core
    app.log_msg("HOROWA AI Booting...", "SYSTEM")
    app.log_msg("Active. Say 'Hey Horowa' then your command.", "SYSTEM")
    app.update_status("OFFLINE")
    app.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback
        traceback.print_exc()