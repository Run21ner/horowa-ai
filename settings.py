"""
settings.py — HOROWA AI Settings overlays
"""
import os
import sys
from skills import skills_handler
import json
import math
import threading
import tkinter as tk
import customtkinter as ctk
import requests

import design_tokens as dt
# NOTE: CONFIG_PATH/CALIB_PATH must come from manager.py (absolute paths).
# Redeclaring them as bare relative strings here meant this module could
# read/write a different config.json than manager.py/core.py whenever the
# app's working directory differs from BASE_DIR (e.g. a shortcut, or a
# frozen exe launched from another folder) — a silent settings desync.
from manager import CONFIG_PATH, CALIB_PATH, VOSK_MODEL_DIR

VOSK_MODEL_URL = (
    "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
)

# ── Palette (premium/minimal — see design_tokens.py) ───────────
BG      = dt.BG
PANEL   = dt.SURFACE
CARD    = dt.SURFACE_2
BORDER  = dt.BORDER
BORDER2 = dt.BORDER_2
CYAN    = dt.ACCENT
GREEN   = dt.GREEN
DIM     = dt.TEXT_MED
RED     = dt.RED
ORANGE  = dt.ORANGE
PURPLE  = dt.PURPLE
UI_FONT = dt.FONT_UI

DEFAULT_CONFIG = {
    "ollama_model":       "",
    "ollama_url":         "http://localhost:11434",
    "ollama_models_dir":  "",
    "temperature":        0.7,
    "top_p":              0.9,
    "top_k":              40,
    "repeat_penalty":     1.1,
    "context_length":     4096,
    "num_gpu_layers":     -1,
    "num_threads":        4,
    "system_prompt": (
        "You are HOROWA AI, a high-tech terminal-based AI assistant. "
        "Your responses should be concise, professional, and slightly robotic. "
        "Never output markdown formatting or asterisks. "
        "When asked to write code, output it in a plain fenced code block using triple backticks and the language name. "
        "Never attempt to execute or run code. You have no run_code tool. "
        "When the user asks you to do something on their computer, use the available tools. "
        "You remember previous messages in this conversation."
    ),
    "seed":         -1,
    "keep_alive":   "5m",
    "anim_message_fade":    True,
    "anim_button_pulse":    True,
    "anim_thinking_scan":   True,
    "anim_sphere":          True,
    "anim_ripple":          True,
    "anim_status_flash":    True,
}

PROVIDER_INFO = {
    "gemini":    {"label": "Google Gemini",       "color": "#4285F4", "key_hint": "AIza…"},
    "openai":    {"label": "OpenAI / ChatGPT",    "color": "#10a37f", "key_hint": "sk-…"},
    "anthropic": {"label": "Anthropic / Claude",  "color": "#b5836e", "key_hint": "sk-ant-…"},
}


# ── Helpers ───────────────────────────────────────────────────

def load_config():
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH) as f:
                data = json.load(f)
            for k, v in DEFAULT_CONFIG.items():
                data.setdefault(k, v)
            return data
        except Exception:
            pass
    return dict(DEFAULT_CONFIG)

def save_config(cfg):
    with open(CONFIG_PATH, "w") as f:
        json.dump(cfg, f, indent=2)

def _lbl(parent, text, font=(UI_FONT, 11), color=DIM, **kw):
    return ctk.CTkLabel(parent, text=text, font=font, text_color=color, **kw)

def _entry(parent, width=None, **kw):
    cfg = dict(font=(UI_FONT, 12), fg_color=CARD, text_color=CYAN,
               border_color=BORDER, border_width=1, corner_radius=8)
    cfg.update(kw)
    if width: cfg["width"] = width
    return ctk.CTkEntry(parent, **cfg)

def _btn(parent, text, command, color=CYAN, text_color="#000d11", **kw):
    cfg = dict(font=(UI_FONT, 11, "bold"), corner_radius=8,
               fg_color=color, text_color=text_color, height=32)
    cfg.update(kw)
    return ctk.CTkButton(parent, text=text, command=command, **cfg)

def _ghost_btn(parent, text, command, **kw):
    cfg = dict(font=(UI_FONT, 11, "bold"), corner_radius=8,
               fg_color="transparent", border_width=1,
               border_color=BORDER, text_color=DIM, height=32)
    cfg.update(kw)
    return ctk.CTkButton(parent, text=text, command=command, **cfg)

def _section_card(parent, **kw):
    return ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12,
                        border_width=1, border_color=BORDER2, **kw)

def _nav_bar(parent, title, back_cmd):
    bar = ctk.CTkFrame(parent, fg_color="transparent")
    bar.pack(fill="x", padx=16, pady=(14, 8))
    if back_cmd:
        _ghost_btn(bar, "←", back_cmd, width=36, height=32,
                   border_color=BORDER).pack(side="left", padx=(0, 8))
    _lbl(bar, title, font=(UI_FONT, 15, "bold"), color=CYAN).pack(side="left")
    return bar

def pulse_button(btn, original_color, pulse_color, steps=6, interval=40):
    def _step(i):
        if i >= steps:
            try: btn.configure(fg_color=original_color)
            except Exception: pass
            return
        color = pulse_color if i % 2 == 0 else original_color
        try:
            btn.configure(fg_color=color)
            btn.after(interval, lambda: _step(i + 1))
        except Exception: pass
    _step(0)


# ─────────────────────────────────────────────────────────────
#  MAIN SETTINGS OVERLAY
# ─────────────────────────────────────────────────────────────
class HorowaSettingsOverlay(ctk.CTkToplevel):
    def __init__(self, master, on_restart=None):
        super().__init__(master)
        self.on_restart = on_restart
        self.title("HOROWA AI — Settings")
        self.geometry("480x540")
        self.configure(fg_color=BG)
        self.attributes("-alpha", 0.96)
        self.attributes("-topmost", True)
        self.resizable(False, False)
        self.grab_set()
        self.lift()
        self._build()

    def _build(self):
        for w in self.winfo_children(): w.destroy()
        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", padx=16, pady=(14, 8))
        _lbl(hdr, "⚙  SETTINGS", font=(UI_FONT, 15, "bold"), color=CYAN).pack(side="left")
        _btn(hdr, "✕", self.destroy, color="transparent",
             text_color=RED, border_width=1, border_color=RED, width=32, height=32).pack(side="right")

        ctk.CTkFrame(self, fg_color=BORDER, height=1).pack(fill="x", padx=16, pady=(0, 14))

        cards_frame = ctk.CTkFrame(self, fg_color="transparent")
        cards_frame.pack(fill="both", expand=True, padx=16, pady=(0, 16))

        for icon, title, subtitle, cmd in [
            ("⬡", "Local Model",
             "Ollama model, temperature, context, system prompt…",
             self._open_local_llm),
            ("🔑", "API & Online Models",
             "Connect Gemini, ChatGPT, Claude. Select model, set system prompt…",
             self._open_api),
            ("◈", "Animations",
             "Toggle sphere, ripples, message fade, button pulse, scan line…",
             self._open_animations),
            ("🎙", "Wake Word",
             "Retrain 'Hey Horowa' wake phrase. Download Vosk for offline recognition.",
             self._open_wake_word),
            ("⬡", "Skills",
             "Manage skill plugins — enable, disable, import .py skills…",
             self._open_skills),
        ]:
            self._make_card(cards_frame, icon, title, subtitle, cmd)

        ctk.CTkFrame(self, fg_color=BORDER, height=1).pack(fill="x", padx=16, pady=(8, 0))
        _lbl(self, "by Run21ner", font=(UI_FONT, 10), color="#334455").pack(pady=(5, 8))

    def _make_card(self, parent, icon, title, subtitle, command):
        card = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=14,
                            border_width=1, border_color=BORDER, cursor="hand2")
        card.pack(fill="x", pady=5)
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=12)
        inner.grid_columnconfigure(1, weight=1)
        _lbl(inner, icon, font=(UI_FONT, 20), color=CYAN).grid(row=0, column=0, rowspan=2, padx=(0, 14), sticky="ns")
        _lbl(inner, title, font=(UI_FONT, 13, "bold"), color=CYAN, anchor="w").grid(row=0, column=1, sticky="ew")
        _lbl(inner, subtitle, font=(UI_FONT, 10), color=DIM, anchor="w",
             wraplength=300, justify="left").grid(row=1, column=1, sticky="ew")
        _lbl(inner, "›", font=(UI_FONT, 20, "bold"), color=BORDER).grid(row=0, column=2, rowspan=2, padx=(10, 0))
        for w in [card, inner] + inner.winfo_children():
            w.bind("<Button-1>", lambda e, c=command: c())
            try: w.configure(cursor="hand2")
            except Exception: pass

    def _open_local_llm(self):
        self.withdraw()
        LocalModelOverlay(self.master, on_back=self._reshow, on_restart=self.on_restart)

    def _open_api(self):
        self.withdraw()
        HorowaAPIOverlay(self.master, on_back=self._reshow)

    def _open_animations(self):
        self.withdraw()
        HorowaAnimationsOverlay(self.master, on_back=self._reshow)

    def _open_wake_word(self):
        self.withdraw()
        WakeWordOverlay(self.master, on_back=self._reshow)

    def _open_skills(self):
        self.withdraw()
        HorowaSkillsOverlay(self.master, on_back=self._reshow)

    def _reshow(self):
        self.deiconify(); self.lift()
        self.attributes("-topmost", True); self.grab_set()


# ─────────────────────────────────────────────────────────────
#  WAKE WORD OVERLAY
# ─────────────────────────────────────────────────────────────
class WakeWordOverlay(ctk.CTkToplevel):
    SAMPLE_TARGET = 3   # number of training samples

    def __init__(self, master, on_back=None):
        super().__init__(master)
        self.on_back = on_back
        self.title("HOROWA AI — Wake Word")
        self.geometry("520x600")
        self.configure(fg_color=BG)
        self.attributes("-alpha", 0.97)
        self.attributes("-topmost", True)
        self.resizable(False, True)
        self.grab_set()
        self._samples       = []
        self._listening     = False
        self._current_sample= 0
        self._anim_on       = False
        self._phase         = 0.0
        self._dl_thread     = None
        self._build()

    def _build(self):
        _nav_bar(self, "🎙  WAKE WORD", back_cmd=self._back)
        ctk.CTkFrame(self, fg_color=BORDER, height=1).pack(fill="x", padx=16, pady=(0, 10))

        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent",
                                         scrollbar_button_color=CYAN)
        scroll.pack(fill="both", expand=True, padx=12)

        # ── Vosk status ───────────────────────────────────────
        vc = _section_card(scroll); vc.pack(fill="x", pady=5)
        _lbl(vc, "Vosk Speech Engine", font=(UI_FONT, 12, "bold"), color=CYAN).pack(anchor="w", padx=14, pady=(10, 2))

        vosk_ok = os.path.isdir(VOSK_MODEL_DIR)
        vstatus = "✓ Installed — offline recognition active" if vosk_ok \
                  else "○ Not installed — using Google SR (requires internet)"
        self._vosk_lbl = _lbl(vc, vstatus,
                              color=GREEN if vosk_ok else ORANGE)
        self._vosk_lbl.pack(anchor="w", padx=14)

        vrow = ctk.CTkFrame(vc, fg_color="transparent")
        vrow.pack(fill="x", padx=14, pady=(6, 10))

        self._vosk_prog = ctk.CTkProgressBar(vrow, progress_color=CYAN,
                                              fg_color=BORDER2, height=6, corner_radius=4)
        self._vosk_prog.set(1.0 if vosk_ok else 0.0)
        self._vosk_prog.pack(fill="x", pady=(0, 6))

        self._vosk_prog_lbl = _lbl(vrow, "~40 MB download" if not vosk_ok else "",
                                   color=DIM, font=(UI_FONT, 10))
        self._vosk_prog_lbl.pack(anchor="w")

        if not vosk_ok:
            _btn(vrow, "⬇ Download Vosk", self._download_vosk,
                 width=160, color=CARD, text_color=CYAN,
                 border_width=1, border_color=CYAN).pack(anchor="w", pady=(6, 0))

        # ── Training section ──────────────────────────────────
        tc = _section_card(scroll); tc.pack(fill="x", pady=5)
        _lbl(tc, "Train Wake Word", font=(UI_FONT, 12, "bold"), color=CYAN).pack(anchor="w", padx=14, pady=(10, 2))
        _lbl(tc, f'Say "Hey Horowa" {self.SAMPLE_TARGET} times to calibrate.',
             color=DIM, font=(UI_FONT, 10)).pack(anchor="w", padx=14)

        # Current calibration info
        calib_info = ""
        if os.path.exists(CALIB_PATH):
            try:
                with open(CALIB_PATH) as f:
                    c = json.load(f)
                calib_info = f"Last calibration: {c.get('samples', 0)} samples"
            except Exception:
                pass
        if calib_info:
            _lbl(tc, calib_info, color=GREEN, font=(UI_FONT, 10)).pack(anchor="w", padx=14)

        # Sample progress dots
        dots_row = ctk.CTkFrame(tc, fg_color="transparent")
        dots_row.pack(padx=14, pady=(8, 0))
        self._dot_labels = []
        for i in range(self.SAMPLE_TARGET):
            dot = _lbl(dots_row, "○", font=(UI_FONT, 18), color=BORDER)
            dot.pack(side="left", padx=6)
            self._dot_labels.append(dot)

        # Waveform canvas
        self._wv_canvas = tk.Canvas(tc, bg=CARD, highlightthickness=0,
                                    height=50, width=460)
        self._wv_canvas.pack(padx=14, pady=(8, 0))

        self._train_status = _lbl(tc, "Press Start to begin training.",
                                  color=DIM, font=(UI_FONT, 11))
        self._train_status.pack(padx=14, pady=(6, 0))

        btn_row = ctk.CTkFrame(tc, fg_color="transparent")
        btn_row.pack(padx=14, pady=(8, 12))
        self._start_btn = _btn(btn_row, "▶  Start Training", self._start_training,
                               width=180, color=CARD, text_color=CYAN,
                               border_width=1, border_color=CYAN)
        self._start_btn.pack(side="left", padx=(0, 10))
        _ghost_btn(btn_row, "↺ Reset", self._reset_training, width=80).pack(side="left")

        self._status_lbl = _lbl(self, "", color=GREEN)
        self._status_lbl.pack(pady=(4, 0))

        bot = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=0)
        bot.pack(fill="x", side="bottom")
        _btn(bot, "✓  Save & Close", self._back, width=140).pack(side="right", padx=16, pady=10)

    # ── Vosk download ─────────────────────────────────────────

    def _download_vosk(self):
        if self._dl_thread and self._dl_thread.is_alive():
            return
        self._vosk_lbl.configure(text="⟳ Downloading Vosk model…", text_color=ORANGE)
        self._vosk_prog.set(0)
        self._dl_thread = threading.Thread(target=self._do_vosk_dl, daemon=True)
        self._dl_thread.start()

    def _do_vosk_dl(self):
        import urllib.request, zipfile, shutil
        zip_path = VOSK_MODEL_DIR + "_tmp.zip"
        os.makedirs("horowa_engine", exist_ok=True)
        try:
            def _prog(b, bs, total):
                if total > 0:
                    p = min(1.0, b * bs / total)
                    self.after(0, lambda pv=p: self._vosk_prog.set(pv))
                    self.after(0, lambda pv=p: self._vosk_prog_lbl.configure(
                        text=f"{p*100:.0f}%…"))
            urllib.request.urlretrieve(VOSK_MODEL_URL, zip_path, reporthook=_prog)
            self.after(0, lambda: self._vosk_prog_lbl.configure(text="Extracting…"))
            with zipfile.ZipFile(zip_path, "r") as z:
                # The zip contains a single top-level folder; extract then rename
                names   = z.namelist()
                top_dir = names[0].split("/")[0] if names else ""
                z.extractall("horowa_engine")
            os.remove(zip_path)
            # Rename extracted folder to standard name
            extracted = os.path.join("horowa_engine", top_dir)
            if os.path.isdir(extracted) and extracted != VOSK_MODEL_DIR:
                if os.path.isdir(VOSK_MODEL_DIR):
                    shutil.rmtree(VOSK_MODEL_DIR)
                os.rename(extracted, VOSK_MODEL_DIR)
            self.after(0, self._vosk_dl_done)
        except Exception as e:
            self.after(0, lambda err=str(e): self._vosk_dl_error(err))

    def _vosk_dl_done(self):
        self._vosk_lbl.configure(
            text="✓ Installed — offline recognition active", text_color=GREEN)
        self._vosk_prog.set(1.0)
        self._vosk_prog_lbl.configure(text="")

    def _vosk_dl_error(self, err):
        self._vosk_lbl.configure(text=f"Error: {err[:60]}", text_color=RED)

    # ── Training ──────────────────────────────────────────────

    def _start_training(self):
        if self._listening:
            return
        self._start_btn.configure(state="disabled")
        self._anim_on = True
        self._animate_waveform()
        threading.Thread(target=self._collect_sample, daemon=True).start()

    def _collect_sample(self):
        """Record one sample of 'Hey Horowa' and store raw bytes."""
        try:
            import pyaudio
            RATE, CHUNK = 16000, 1024
            RECORD_SECS = 3
            pa     = pyaudio.PyAudio()
            stream = pa.open(format=pyaudio.paInt16, channels=1,
                             rate=RATE, input=True, frames_per_buffer=CHUNK)
            self._listening = True
            idx = self._current_sample
            self.after(0, lambda i=idx: self._train_status.configure(
                text=f"Listening… say 'Hey Horowa' ({i+1}/{self.SAMPLE_TARGET})",
                text_color=CYAN))

            frames = []
            for _ in range(int(RATE / CHUNK * RECORD_SECS)):
                data = stream.read(CHUNK, exception_on_overflow=False)
                frames.append(data)

            stream.stop_stream()
            stream.close()
            pa.terminate()

            audio_bytes = b"".join(frames)
            self._samples.append(audio_bytes)
            self._listening = False
            self._current_sample += 1
            self.after(0, self._after_sample)
        except Exception as e:
            self._listening = False
            self.after(0, lambda err=str(e): self._train_status.configure(
                text=f"Mic error: {err[:50]}", text_color=RED))
            self.after(0, lambda: self._start_btn.configure(state="normal"))

    def _after_sample(self):
        """Update UI after recording one sample."""
        done = self._current_sample
        for i, dot in enumerate(self._dot_labels):
            dot.configure(text="●" if i < done else "○",
                          text_color=GREEN if i < done else BORDER)

        if done < self.SAMPLE_TARGET:
            self._train_status.configure(
                text=f"✓ Sample {done} recorded. Ready for next.",
                text_color=GREEN)
            self._start_btn.configure(state="normal",
                                      text=f"▶  Record sample {done+1}")
        else:
            # All samples collected — run calibration
            self._anim_on = False
            self._train_status.configure(text="Analysing samples…", text_color=ORANGE)
            threading.Thread(target=self._finalise_calibration, daemon=True).start()

    def _finalise_calibration(self):
        from mic_listener import run_calibration

        def _progress(pct, msg):
            self.after(0, lambda m=msg: self._train_status.configure(
                text=m, text_color=ORANGE))

        ok = run_calibration(self._samples, progress_cb=_progress)
        self.after(0, lambda: self._train_status.configure(
            text="✓ Wake word calibration saved!" if ok
                 else "⚠ Calibration failed — check mic.",
            text_color=GREEN if ok else RED))
        self.after(0, lambda: self._start_btn.configure(
            state="normal", text="✓ Done"))
        if ok:
            self.after(0, lambda: self._status_lbl.configure(
                text="✓ Calibration complete.", text_color=GREEN))

    def _reset_training(self):
        self._samples        = []
        self._current_sample = 0
        self._anim_on        = False
        for dot in self._dot_labels:
            dot.configure(text="○", text_color=BORDER)
        self._train_status.configure(text="Press Start to begin training.", text_color=DIM)
        self._start_btn.configure(state="normal", text="▶  Start Training")

    # ── Waveform animation ────────────────────────────────────

    def _animate_waveform(self):
        if not self._anim_on:
            try:
                c = self._wv_canvas
                c.delete("all")
            except Exception:
                pass
            return
        import math
        c = self._wv_canvas
        c.delete("all")
        w = c.winfo_width() or 460
        h = 50; mid = h // 2; n = 46
        for i in range(n):
            x   = i * (w / n)
            amp = 14 * abs(math.sin(self._phase + i * 0.4)) if self._listening else 3
            col = CYAN if self._listening else "#1a3a4a"
            c.create_line(x, mid - amp, x, mid + amp, fill=col, width=2)
        self._phase += 0.14
        self.after(40, self._animate_waveform)

    def _back(self):
        self._anim_on = False
        self.destroy()
        if self.on_back: self.on_back()


# ─────────────────────────────────────────────────────────────
#  ANIMATIONS OVERLAY
# ─────────────────────────────────────────────────────────────
class HorowaAnimationsOverlay(ctk.CTkToplevel):
    ANIM_OPTIONS = [
        ("anim_sphere",        "Sphere animation",        "Animated Siri-style colour sphere"),
        ("anim_ripple",        "Sonar ripple rings",       "Ripple pulse rings after each response"),
        ("anim_message_fade",  "Message fade-in",          "New messages fade in smoothly"),
        ("anim_button_pulse",  "Button pulse on click",    "Buttons flash on press"),
        ("anim_thinking_scan", "Thinking scan line",       "Animated scan bar while processing"),
        ("anim_status_flash",  "Status bar flash",         "Status bar flashes on mode toggle"),
    ]

    def __init__(self, master, on_back=None):
        super().__init__(master)
        self.on_back = on_back
        self.title("HOROWA AI — Animations")
        self.geometry("500x480")
        self.configure(fg_color=BG)
        self.attributes("-alpha", 0.97)
        self.resizable(False, False)
        self.grab_set()
        self.cfg = load_config()
        self._vars = {}
        self._build()

    def _build(self):
        _nav_bar(self, "◈  ANIMATIONS", back_cmd=self._back)
        ctk.CTkFrame(self, fg_color=BORDER, height=1).pack(fill="x", padx=16, pady=(0, 10))
        _lbl(self, "Toggle visual effects. All animations are on by default.",
             font=(UI_FONT, 11), color=DIM).pack(anchor="w", padx=20, pady=(0, 10))
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", scrollbar_button_color=CYAN)
        scroll.pack(fill="both", expand=True, padx=12)
        for key, label, desc in self.ANIM_OPTIONS:
            card = _section_card(scroll); card.pack(fill="x", pady=5)
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=12)
            row.grid_columnconfigure(1, weight=1)
            var = tk.BooleanVar(value=self.cfg.get(key, True))
            self._vars[key] = var
            ctk.CTkSwitch(row, text="", variable=var, width=44,
                          button_color=CYAN, progress_color=BORDER).grid(row=0, column=0, rowspan=2, padx=(0, 14))
            _lbl(row, label, font=(UI_FONT, 12, "bold"), color=CYAN, anchor="w").grid(row=0, column=1, sticky="ew")
            _lbl(row, desc, font=(UI_FONT, 10), color=DIM, anchor="w", wraplength=340).grid(row=1, column=1, sticky="ew")

        self._status_lbl = _lbl(self, "", color=GREEN)
        self._status_lbl.pack(pady=(6, 0))
        bot = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=0)
        bot.pack(fill="x", side="bottom")
        bi = ctk.CTkFrame(bot, fg_color="transparent")
        bi.pack(fill="x", padx=16, pady=10)
        _btn(bi, "✓  Save", self._save, width=100).pack(side="right")
        _ghost_btn(bi, "All On",  lambda: [v.set(True)  for v in self._vars.values()], width=80).pack(side="right", padx=(0, 8))
        _ghost_btn(bi, "All Off", lambda: [v.set(False) for v in self._vars.values()], width=80).pack(side="right", padx=(0, 8))

    def _save(self):
        cfg = load_config()
        for k, v in self._vars.items(): cfg[k] = v.get()
        save_config(cfg)
        try:
            gui = self.master
            if hasattr(gui, "_anim_flags"):
                for k, v in self._vars.items():
                    gui._anim_flags[k] = v.get()
        except Exception: pass
        self._status_lbl.configure(text="✓ Saved — restart not required", text_color=GREEN)
        self.after(2000, lambda: self._status_lbl.configure(text=""))

    def _back(self):
        self.destroy()
        if self.on_back: self.on_back()


# ─────────────────────────────────────────────────────────────
#  API OVERLAY
# ─────────────────────────────────────────────────────────────
class HorowaAPIOverlay(ctk.CTkToplevel):
    def __init__(self, master, on_back=None):
        super().__init__(master)
        self.on_back = on_back
        self.title("HOROWA AI — API & Online Models")
        self.geometry("580x720")
        self.configure(fg_color=BG)
        self.attributes("-alpha", 0.97)
        self.attributes("-topmost", True)
        self.resizable(False, True)
        self.grab_set()
        self.cfg           = load_config()
        self._provider_var = tk.StringVar(value=self.cfg.get("online_provider", "gemini"))
        self._model_var    = tk.StringVar(value=self.cfg.get("online_model", ""))
        self._key_entries  = {}
        self._model_options= []
        self._key_vars     = {}
        self._build()

    def _build(self):
        _nav_bar(self, "🔑  API & ONLINE MODELS", back_cmd=self._back)
        ctk.CTkFrame(self, fg_color=BORDER, height=1).pack(fill="x", padx=16, pady=(0, 10))
        scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", scrollbar_button_color=CYAN)
        scroll.pack(fill="both", expand=True, padx=12)

        # Provider selector
        pc = _section_card(scroll); pc.pack(fill="x", pady=5)
        _lbl(pc, "Active Provider", font=(UI_FONT, 12, "bold"), color=CYAN).pack(anchor="w", padx=14, pady=(10, 4))
        prow = ctk.CTkFrame(pc, fg_color="transparent")
        prow.pack(fill="x", padx=14, pady=(8, 12))
        self._provider_btns = prow
        for pid, info in PROVIDER_INFO.items():
            active = (pid == self._provider_var.get())
            ctk.CTkButton(
                prow, text=info["label"], width=150, height=36,
                font=(UI_FONT, 11, "bold"), corner_radius=10,
                fg_color=info["color"] if active else "transparent",
                text_color="#ffffff" if active else DIM,
                border_width=1, border_color=info["color"],
                command=lambda p=pid: self._select_provider(p)
            ).pack(side="left", padx=(0, 8))

        # API keys
        for pid, info in PROVIDER_INFO.items():
            c = _section_card(scroll); c.pack(fill="x", pady=5)
            hdr = ctk.CTkFrame(c, fg_color="transparent")
            hdr.pack(fill="x", padx=14, pady=(10, 2))
            ctk.CTkLabel(hdr, text="●", font=(UI_FONT, 14), text_color=info["color"]).pack(side="left", padx=(0, 6))
            _lbl(hdr, info["label"], font=(UI_FONT, 12, "bold"), color=CYAN).pack(side="left")
            _lbl(c, f"API Key  ({info['key_hint']})", color=DIM).pack(anchor="w", padx=14)
            key_row = ctk.CTkFrame(c, fg_color="transparent")
            key_row.pack(fill="x", padx=14, pady=(4, 10))
            key_row.grid_columnconfigure(0, weight=1)
            saved_key = self.cfg.get("api_keys", {}).get(pid, "")
            key_var = tk.StringVar(value=saved_key)
            self._key_vars[pid] = key_var
            e = tk.Entry(key_row, textvariable=key_var, show="•",
                         font=(UI_FONT, 12), bg="#0d1a24", fg="#00fbff",
                         insertbackground="#00fbff", relief="flat",
                         highlightthickness=1, highlightbackground="#1a4a6a",
                         highlightcolor="#00fbff")
            e.grid(row=0, column=0, sticky="ew", padx=(0, 8), ipady=6)
            self._key_entries[pid] = e
            show_var = tk.BooleanVar(value=False)
            def _toggle(entry=e, var=show_var):
                var.set(not var.get())
                entry.configure(show="" if var.get() else "•")
            _ghost_btn(key_row, "👁", _toggle, width=36, height=32).grid(row=0, column=1)

        # Model selector
        mc = _section_card(scroll); mc.pack(fill="x", pady=5)
        _lbl(mc, "Model", font=(UI_FONT, 12, "bold"), color=CYAN).pack(anchor="w", padx=14, pady=(10, 2))
        mrow = ctk.CTkFrame(mc, fg_color="transparent")
        mrow.pack(fill="x", padx=14, pady=(6, 4))
        mrow.grid_columnconfigure(0, weight=1)
        self._model_menu = ctk.CTkOptionMenu(
            mrow, variable=self._model_var,
            values=[self._model_var.get() or "— fetch models first —"],
            font=(UI_FONT, 12), fg_color=CARD,
            button_color=BORDER, button_hover_color="#2a5a7a",
            text_color=CYAN, dropdown_fg_color=CARD,
            dropdown_text_color=CYAN, corner_radius=8)
        self._model_menu.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        _btn(mrow, "⟳ Fetch", self._fetch_models, width=80, height=32).grid(row=0, column=1)
        _lbl(mc, "Or type model name manually:", color=DIM).pack(anchor="w", padx=14, pady=(6, 2))
        self._manual_model = _entry(mc)
        self._manual_model.pack(fill="x", padx=14, pady=(0, 10))
        if self._model_var.get():
            self._manual_model.insert(0, self._model_var.get())

        # System prompt
        sc = _section_card(scroll); sc.pack(fill="x", pady=5)
        _lbl(sc, "Online System Prompt", font=(UI_FONT, 12, "bold"), color=CYAN).pack(anchor="w", padx=14, pady=(10, 2))
        self._sys_box = ctk.CTkTextbox(sc, font=(UI_FONT, 11), fg_color=CARD,
                                       text_color=CYAN, border_color=BORDER, border_width=1,
                                       corner_radius=8, height=110)
        self._sys_box.pack(fill="x", padx=14, pady=(6, 10))
        default_p = ("You are HOROWA AI, a high-tech terminal-based AI assistant. "
                     "Your responses should be concise, professional, and slightly robotic. "
                     "Never output markdown formatting or asterisks.")
        self._sys_box.insert("1.0", self.cfg.get("online_system_prompt", default_p))

        self._status_lbl = _lbl(self, "", color=GREEN)
        self._status_lbl.pack(pady=(4, 0))
        bot = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=0)
        bot.pack(fill="x", side="bottom")
        bi = ctk.CTkFrame(bot, fg_color="transparent")
        bi.pack(fill="x", padx=16, pady=10)
        _btn(bi, "✓  Save & Apply", self._save, width=140).pack(side="right")

    def _select_provider(self, pid):
        self._provider_var.set(pid)
        for widget in self._provider_btns.winfo_children():
            label = widget.cget("text")
            for p, info in PROVIDER_INFO.items():
                if info["label"] == label:
                    active = (p == pid)
                    widget.configure(
                        fg_color=info["color"] if active else "transparent",
                        text_color="#ffffff" if active else DIM)
                    break
        default = {"gemini": "gemini-2.5-flash-lite", "openai": "gpt-4o-mini",
                   "anthropic": "claude-sonnet-4-5"}.get(pid, "")
        cur = self.cfg.get("online_model", default)
        self._model_var.set(cur)
        self._manual_model.delete(0, "end")
        self._manual_model.insert(0, cur)

    def _fetch_models(self):
        self._status_lbl.configure(text="⟳ Fetching models…", text_color=ORANGE)
        provider = self._provider_var.get()
        api_key  = self._key_vars.get(provider, tk.StringVar()).get().strip()
        if not api_key:
            self._status_lbl.configure(text="⚠ Enter API key first.", text_color=RED)
            return
        threading.Thread(target=self._do_fetch, args=(provider, api_key), daemon=True).start()

    def _do_fetch(self, provider, api_key):
        try:
            if provider == "gemini":
                from google import genai
                c = genai.Client(api_key=api_key)
                models = sorted([
                    m.name.replace("models/", "") for m in c.models.list()
                    if "generateContent" in (getattr(m, "supported_actions", None) or
                                             getattr(m, "supported_generation_methods", []))
                ])
            elif provider == "openai":
                r = requests.get("https://api.openai.com/v1/models",
                                 headers={"Authorization": f"Bearer {api_key}"}, timeout=8)
                r.raise_for_status()
                models = sorted([m["id"] for m in r.json()["data"]
                                 if "gpt" in m["id"].lower()], reverse=True)
            elif provider == "anthropic":
                r = requests.get("https://api.anthropic.com/v1/models",
                                 headers={"x-api-key": api_key,
                                          "anthropic-version": "2023-06-01"}, timeout=8)
                r.raise_for_status()
                models = [m["id"] for m in r.json().get("data", [])]
            else:
                models = []
        except Exception as e:
            print(f"[FETCH MODELS] {provider}: {e}")
            models = []
        self.after(0, lambda: self._apply_models(models))

    def _apply_models(self, models):
        if not models:
            self._status_lbl.configure(text="⚠ No models returned. Check key.", text_color=RED)
            return
        self._model_options = models
        self._model_menu.configure(values=models)
        cur = self._model_var.get()
        val = cur if cur in models else models[0]
        self._model_var.set(val)
        self._manual_model.delete(0, "end")
        self._manual_model.insert(0, val)
        self._status_lbl.configure(text=f"✓ {len(models)} models fetched.", text_color=GREEN)
        self.after(3000, lambda: self._status_lbl.configure(text=""))

    def _save(self):
        cfg  = load_config()
        keys = cfg.get("api_keys", {})
        for pid, var in self._key_vars.items():
            v = var.get().strip()
            if v: keys[pid] = v
        cfg["api_keys"] = keys
        cfg["online_provider"] = self._provider_var.get()
        manual = self._manual_model.get().strip()
        cfg["online_model"] = manual if manual else self._model_var.get()
        cfg["online_system_prompt"] = self._sys_box.get("1.0", "end-1c").strip()
        save_config(cfg)
        try:
            gui = self.master
            if hasattr(gui, "_core_ref") and gui._core_ref:
                gui._core_ref.reload_provider()
        except Exception: pass
        self._status_lbl.configure(text="✓ Saved & applied.", text_color=GREEN)
        self.after(2500, lambda: self._status_lbl.configure(text=""))

    def _back(self):
        self.destroy()
        if self.on_back: self.on_back()


# ─────────────────────────────────────────────────────────────
#  LOCAL LLM OVERLAY
# ─────────────────────────────────────────────────────────────
class LocalModelOverlay(ctk.CTkToplevel):
    def __init__(self, master, on_back=None, on_restart=None):
        super().__init__(master)
        self.on_back = on_back
        self.on_restart = on_restart
        self.title("HOROWA AI — Local LLM Settings")
        self.geometry("560x700")
        self.configure(fg_color=BG)
        self.attributes("-alpha", 0.97)
        self.resizable(False, True)
        self.grab_set()
        self.cfg = load_config()
        self._vars = {}
        self._model_var = tk.StringVar(value=self.cfg.get("ollama_model", ""))
        self._build()
        threading.Thread(target=self._fetch_models, daemon=True).start()

    def _build(self):
        _nav_bar(self, "⬡  LOCAL LLM", back_cmd=self._back)
        ctk.CTkFrame(self, fg_color=BORDER, height=1).pack(fill="x", padx=16, pady=(0, 10))
        self._scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", scrollbar_button_color=CYAN)
        self._scroll.pack(fill="both", expand=True, padx=12)
        s = self._scroll

        c = _section_card(s); c.pack(fill="x", pady=5)
        _lbl(c, "Model", font=(UI_FONT, 12, "bold"), color=CYAN).pack(anchor="w", padx=14, pady=(10, 2))
        self._model_menu = ctk.CTkOptionMenu(
            c, variable=self._model_var, values=["Fetching…"],
            font=(UI_FONT, 12), fg_color=CARD,
            button_color=BORDER, button_hover_color="#2a5a7a",
            text_color=CYAN, dropdown_fg_color=CARD,
            dropdown_text_color=CYAN, corner_radius=8)
        self._model_menu.pack(fill="x", padx=14, pady=(6, 10))

        for key, label, placeholder in [
            ("ollama_url",        "Ollama Server URL",        "http://localhost:11434"),
            ("ollama_models_dir", "Models Storage Directory", ""),
        ]:
            c2 = _section_card(s); c2.pack(fill="x", pady=5)
            _lbl(c2, label, font=(UI_FONT, 12, "bold"), color=CYAN).pack(anchor="w", padx=14, pady=(10, 2))
            e = _entry(c2)
            e.pack(fill="x", padx=14, pady=(6, 10))
            e.insert(0, str(self.cfg.get(key, placeholder)))
            self._vars[key] = e

        for key, label, desc, mn, mx, init, res, as_int in [
            ("temperature",    "Temperature",         "Lower = focused, Higher = creative.",        0.0,  2.0,   0.7,  0.01, False),
            ("top_p",          "Top-P",               "Nucleus sampling probability.",              0.0,  1.0,   0.9,  0.01, False),
            ("top_k",          "Top-K",               "Limits next token candidates.",             1,    200,   40,   1,    True),
            ("repeat_penalty", "Repeat Penalty",      ">1 = less repetition.",                     0.5,  2.0,   1.1,  0.01, False),
            ("context_length", "Context Length",      "Max tokens in memory.",                     512,  32768, 4096, 128,  True),
            ("num_gpu_layers", "GPU Layers",          "-1 = auto, 0 = CPU only.",                 -1,   128,  -1,   1,    True),
            ("num_threads",    "CPU Threads",         "CPU threads for inference.",                1,    32,    4,    1,    True),
        ]:
            c3 = _section_card(s); c3.pack(fill="x", pady=5)
            _lbl(c3, label, font=(UI_FONT, 12, "bold"), color=CYAN).pack(anchor="w", padx=14, pady=(10, 2))
            _lbl(c3, desc, color=DIM).pack(anchor="w", padx=14)
            self._slider_row(c3, key, mn, mx, self.cfg.get(key, init), res, as_int)

        for key, label, desc, default in [
            ("seed",       "Seed",       "-1 = random each time.",       str(self.cfg.get("seed", -1))),
            ("keep_alive", "Keep Alive", "e.g. 5m, 1h, 0 = unload now.", self.cfg.get("keep_alive", "5m")),
        ]:
            c4 = _section_card(s); c4.pack(fill="x", pady=5)
            _lbl(c4, label, font=(UI_FONT, 12, "bold"), color=CYAN).pack(anchor="w", padx=14, pady=(10, 2))
            _lbl(c4, desc, color=DIM).pack(anchor="w", padx=14)
            e = _entry(c4); e.pack(fill="x", padx=14, pady=(6, 10))
            e.insert(0, default)
            self._vars[key] = e

        c5 = _section_card(s); c5.pack(fill="x", pady=5)
        _lbl(c5, "System Prompt", font=(UI_FONT, 12, "bold"), color=CYAN).pack(anchor="w", padx=14, pady=(10, 2))
        self._sys_prompt_box = ctk.CTkTextbox(c5, font=(UI_FONT, 11), fg_color=CARD,
                                              text_color=CYAN, border_color=BORDER,
                                              border_width=1, corner_radius=8, height=100)
        self._sys_prompt_box.pack(fill="x", padx=14, pady=(6, 10))
        self._sys_prompt_box.insert("1.0", self.cfg.get("system_prompt", DEFAULT_CONFIG["system_prompt"]))

        bot = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=0)
        bot.pack(fill="x", side="bottom")
        bi = ctk.CTkFrame(bot, fg_color="transparent")
        bi.pack(fill="x", padx=16, pady=10)
        self._status_lbl = _lbl(bi, "", color=GREEN)
        self._status_lbl.pack(side="left")
        _btn(bi, "↺  RESTART", self._save_and_restart,
             color="#1a3a00", text_color=GREEN,
             border_width=1, border_color=GREEN, width=130).pack(side="right", padx=(8, 0))
        _btn(bi, "✓  SAVE", self._save_only, width=100).pack(side="right")

    def _slider_row(self, parent, key, min_val, max_val, init_val, resolution=0.01, as_int=False):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(6, 10))
        row.grid_columnconfigure(0, weight=1)
        val_var   = tk.DoubleVar(value=float(init_val))
        entry_var = tk.StringVar(value=str(int(init_val)) if as_int else f"{float(init_val):.2f}")
        entry = ctk.CTkEntry(row, textvariable=entry_var, width=68,
                             font=(UI_FONT, 12), fg_color=CARD, text_color=CYAN,
                             border_color=BORDER, border_width=1, corner_radius=6, justify="center")
        entry.grid(row=0, column=1, padx=(8, 0))
        def on_slider(v):
            raw = int(round(float(v))) if as_int else float(v)
            raw = max(min_val, min(max_val, raw))
            val_var.set(raw); entry_var.set(str(int(raw)) if as_int else f"{raw:.2f}")
        def on_commit(event=None):
            try:
                raw = float(entry_var.get())
                if as_int: raw = int(round(raw))
                raw = max(min_val, min(max_val, raw))
            except ValueError:
                raw = val_var.get()
            val_var.set(raw); entry_var.set(str(int(raw)) if as_int else f"{raw:.2f}"); sl.set(raw)
        entry.bind("<Return>", on_commit); entry.bind("<FocusOut>", on_commit)
        sl = ctk.CTkSlider(row, from_=min_val, to=max_val, variable=val_var, command=on_slider,
                           button_color=CYAN, button_hover_color="#00ccdd", progress_color=BORDER)
        sl.grid(row=0, column=0, sticky="ew")
        self._vars[key] = val_var

    def _fetch_models(self):
        url = self.cfg.get("ollama_url", "http://localhost:11434")
        try:
            r = requests.get(f"{url}/api/tags", timeout=4)
            models = [m["name"] for m in r.json().get("models", [])]
        except Exception:
            models = []
        self.after(0, lambda: self._set_model_list(models))

    def _set_model_list(self, models):
        if not models: models = ["(no models — is Ollama running?)"]
        self._model_menu.configure(values=models)
        current = self.cfg.get("ollama_model", "")
        self._model_var.set(current if current in models else models[0])

    def _collect(self):
        cfg = dict(self.cfg)
        cfg["ollama_model"]      = self._model_var.get()
        cfg["system_prompt"]     = self._sys_prompt_box.get("1.0", "end-1c").strip()
        cfg["ollama_url"]        = self._vars["ollama_url"].get().strip()
        cfg["ollama_models_dir"] = self._vars["ollama_models_dir"].get().strip()
        cfg["seed"]              = int(self._vars["seed"].get().strip() or -1)
        cfg["keep_alive"]        = self._vars["keep_alive"].get().strip()
        for key in ["temperature", "top_p", "top_k", "repeat_penalty",
                    "context_length", "num_gpu_layers", "num_threads"]:
            v = self._vars[key].get()
            cfg[key] = int(round(v)) if key in ("top_k", "context_length", "num_gpu_layers", "num_threads") else round(v, 3)
        return cfg

    def _save_only(self):
        save_config(self._collect())
        self._status_lbl.configure(text="✓ Saved", text_color=GREEN)
        self.after(2000, lambda: self._status_lbl.configure(text=""))

    def _save_and_restart(self):
        save_config(self._collect())
        self._status_lbl.configure(text="⟳  Restarting…", text_color=ORANGE)
        self.after(800, lambda: os.execl(sys.executable, sys.executable, *sys.argv)
                   if not self.on_restart else self.on_restart())

    def _back(self):
        self.destroy()
        if self.on_back: self.on_back()


# ─────────────────────────────────────────────────────────────
#  SKILLS OVERLAY
# ─────────────────────────────────────────────────────────────
class HorowaSkillsOverlay(ctk.CTkToplevel):
    def __init__(self, master, on_back=None):
        super().__init__(master)
        self.on_back = on_back
        self.title("HOROWA AI — Skills")
        self.geometry("540x640")
        self.configure(fg_color=BG)
        self.attributes("-alpha", 0.97)
        self.resizable(False, True)
        self.grab_set()
        self.cfg = load_config()
        self._skill_toggles = {}
        self._build()

    def _build(self):
        _nav_bar(self, "⬡  SKILLS", back_cmd=self._back)
        ctk.CTkFrame(self, fg_color=BORDER, height=1).pack(fill="x", padx=16, pady=(0, 10))

        fc = _section_card(self); fc.pack(fill="x", padx=14, pady=(0, 8))
        _lbl(fc, "Skills Folder", font=(UI_FONT, 12, "bold"), color=CYAN).pack(anchor="w", padx=14, pady=(10, 2))
        row = ctk.CTkFrame(fc, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=(6, 10))
        row.grid_columnconfigure(0, weight=1)
        self._dir_entry = _entry(row)
        self._dir_entry.insert(0, self.cfg.get("skills_dir", "skills"))
        self._dir_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        _ghost_btn(row, "Browse", self._browse_dir, width=70).grid(row=0, column=1, padx=(0, 8))
        _btn(row, "Rescan", self._rescan, width=70).grid(row=0, column=2)

        imp_row = ctk.CTkFrame(self, fg_color="transparent")
        imp_row.pack(fill="x", padx=14, pady=(0, 8))
        _btn(imp_row, "⊕  Import Skill (.py)", self._import_skill,
             color="transparent", text_color=GREEN,
             border_width=1, border_color=GREEN, height=34).pack(fill="x")

        self._scroll = ctk.CTkScrollableFrame(self, fg_color="transparent", scrollbar_button_color=CYAN)
        self._scroll.pack(fill="both", expand=True, padx=12)
        self._status_lbl = _lbl(self, "", color=GREEN)
        self._status_lbl.pack(pady=(4, 0))
        bot = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=0)
        bot.pack(fill="x", side="bottom")
        _btn(bot, "✓  Save", self._save, width=100).pack(side="right", padx=16, pady=10)
        self._rescan()

    def _rescan(self):
        skills_dir = self._dir_entry.get().strip() or "skills"
        from skills.skills_handler import discover_skills, _disabled_skills
        results = discover_skills(skills_dir)
        for w in self._scroll.winfo_children(): w.destroy()
        self._skill_toggles = {}
        if not results:
            _lbl(self._scroll, "No skill files found.", color=DIM).pack(pady=20)
            return
        for fname, mod, err in results:
            card = _section_card(self._scroll); card.pack(fill="x", pady=4)
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=14, pady=10)
            row.grid_columnconfigure(1, weight=1)
            enabled = fname not in _disabled_skills
            var = tk.BooleanVar(value=enabled)
            self._skill_toggles[fname] = var
            ctk.CTkSwitch(row, text="", variable=var, width=44,
                          button_color=CYAN, progress_color=BORDER).grid(row=0, column=0, rowspan=2, padx=(0, 12))
            if mod:
                name = getattr(mod, "SKILL_NAME", fname)
                desc = getattr(mod, "SKILL_DESCRIPTION", "No description.")
                _lbl(row, name, font=(UI_FONT, 12, "bold"), color=CYAN, anchor="w").grid(row=0, column=1, sticky="ew")
                _lbl(row, desc, font=(UI_FONT, 10), color=DIM, anchor="w", wraplength=350).grid(row=1, column=1, sticky="ew")
            else:
                _lbl(row, fname, font=(UI_FONT, 12, "bold"), color=RED, anchor="w").grid(row=0, column=1, sticky="ew")
                _lbl(row, f"Load error: {err}", font=(UI_FONT, 10), color=RED, anchor="w", wraplength=350).grid(row=1, column=1, sticky="ew")

    def _browse_dir(self):
        from tkinter import filedialog
        path = filedialog.askdirectory(title="Select Skills Folder")
        if path: self._dir_entry.delete(0, "end"); self._dir_entry.insert(0, path)

    def _import_skill(self):
        from tkinter import filedialog, shutil as sh
        import shutil
        path = filedialog.askopenfilename(title="Import Skill", filetypes=[("Python files", "*.py")])
        if not path: return
        skills_dir = self._dir_entry.get().strip() or "skills"
        os.makedirs(skills_dir, exist_ok=True)
        shutil.copy2(path, os.path.join(skills_dir, os.path.basename(path)))
        self._rescan()

    def _save(self):
        for fname, var in self._skill_toggles.items():
            skills_handler.set_skill_enabled(fname, var.get())
        cfg = load_config()
        cfg["skills_dir"] = self._dir_entry.get().strip() or "skills"
        save_config(cfg)
        self._status_lbl.configure(text="✓ Saved", text_color=GREEN)
        self.after(2000, lambda: self._status_lbl.configure(text=""))

    def _back(self):
        self.destroy()
        if self.on_back: self.on_back()