"""
walkthrough.py — HOROWA AI first-run setup wizard
Includes multi-sample wake word calibration for Vosk.
"""
import os
import json
import threading
import winsound
import tkinter as tk
import customtkinter as ctk
 
# NOTE: use manager's absolute paths — see settings.py for why bare
# relative "config.json" / "hotword_calibration.json" strings are a bug.
from manager import CONFIG_PATH, CALIB_PATH, VOSK_MODEL_DIR
VOSK_MODEL_URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
 
BG     = "#080d14"
PANEL  = "#0b1520"
CARD   = "#0d1a24"
BORDER = "#1a4a6a"
CYAN   = "#00fbff"
GREEN  = "#00ffaa"
DIM    = "#8ecfdf"
RED    = "#ff4444"
ORANGE = "#ffaa00"
 
PROVIDER_COLORS = {
    "gemini":    "#4285F4",
    "openai":    "#10a37f",
    "anthropic": "#b5836e",
}
 
DEFAULT_CONFIG = {
    "ollama_model":         "",
    "ollama_url":           "http://localhost:11434",
    "ollama_models_dir":    "",
    "temperature":          0.7,
    "top_p":                0.9,
    "top_k":                40,
    "repeat_penalty":       1.1,
    "context_length":       4096,
    "num_gpu_layers":       -1,
    "num_threads":          4,
    "system_prompt": (
        "You are HOROWA AI, a high-tech terminal-based AI assistant. "
        "Your responses should be concise, professional, and slightly robotic. "
        "Never output markdown formatting or asterisks. "
        "When asked to write code, output it in a plain fenced code block "
        "using triple backticks and the language name. "
        "When the user asks you to do something on their computer, use the available tools. "
        "You remember previous messages in this conversation."
    ),
    "online_system_prompt": (
        "You are HOROWA AI, a high-tech terminal-based AI assistant. "
        "Your responses should be concise, professional, and slightly robotic. "
        "Never output markdown formatting or asterisks."
    ),
    "seed":            -1,
    "keep_alive":      "5m",
    "api_keys":        {},
    "online_provider": "gemini",
    "online_model":    "",
    "anim_sphere":         True,
    "anim_ripple":         True,
    "anim_message_fade":   True,
    "anim_button_pulse":   True,
    "anim_thinking_scan":  True,
    "anim_status_flash":   True,
    "disabled_skills":     [],
    "skills_dir":          "skills",
    "hotword_enabled":     True,
}
 
SAMPLE_TARGET = 3   # How many times user says "Hey Horowa"
 
_UH_HUN = [(700, 80), (900, 100)]
 
def _play_uh_hun():
    def _play():
        for freq, dur in _UH_HUN:
            try: winsound.Beep(freq, dur)
            except Exception: pass
    threading.Thread(target=_play, daemon=True).start()
 
def _lbl(parent, text, font=("Segoe UI", 11), color=DIM, **kw):
    return ctk.CTkLabel(parent, text=text, font=font, text_color=color, **kw)
 
def _btn(parent, text, command, color=CYAN, text_color="#000d11", **kw):
    cfg = dict(font=("Segoe UI", 11, "bold"), corner_radius=8,
               fg_color=color, text_color=text_color, height=36)
    cfg.update(kw)
    return ctk.CTkButton(parent, text=text, command=command, **cfg)
 
def _skip_btn(parent, command):
    return ctk.CTkButton(parent, text="Skip →", command=command,
                         font=("Segoe UI", 10), corner_radius=6,
                         fg_color="transparent", text_color="#555",
                         border_width=1, border_color="#333", height=28, width=70)
 
def _back_btn(parent, command):
    return ctk.CTkButton(parent, text="← Back", command=command,
                         font=("Segoe UI", 10), corner_radius=6,
                         fg_color="transparent", text_color="#555",
                         border_width=1, border_color="#333", height=28, width=70)
 
 
class WalkthroughApp(ctk.CTk):
    STEPS = ["welcome", "provider", "api_key", "model",
             "vosk_download", "hotword_train", "done"]
 
    def __init__(self):
        super().__init__()
        self.title("HOROWA AI — Setup Wizard")
        self.geometry("580x560")
        self.minsize(480, 500)
        self.resizable(True, True)
        self.configure(fg_color=BG)
        ctk.set_appearance_mode("dark")
 
        self._step_idx        = 0
        self._cfg             = dict(DEFAULT_CONFIG)
        self._provider        = "gemini"
        self._api_key         = ""
        self._model           = ""
        self._models          = []
        self._hotword_trained = False
        self._hw_samples      = []
        self._hw_sample_count = 0
        self._hw_listening    = False
        self._hw_anim_on      = False
        self._hw_phase        = 0.0
 
        self._build_shell()
        self._show_step()
 
    def _build_shell(self):
        self._dot_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._dot_frame.pack(pady=(18, 0))
        self._content = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=20,
                                      border_width=1, border_color=BORDER)
        self._content.pack(fill="both", expand=True, padx=24, pady=16)
 
    def _refresh_dots(self):
        for w in self._dot_frame.winfo_children(): w.destroy()
        for i, _ in enumerate(self.STEPS):
            active  = (i == self._step_idx)
            visited = (i < self._step_idx)
            color   = CYAN if active else (GREEN if visited else "#1a3a4a")
            size    = 11 if active else 8
            dot = ctk.CTkLabel(self._dot_frame, text="●",
                               font=("Segoe UI", size), text_color=color,
                               cursor="hand2" if visited else "")
            dot.pack(side="left", padx=3)
            if visited:
                dot.bind("<Button-1>", lambda e, idx=i: self._jump(idx))
 
    def _clear_content(self):
        for w in self._content.winfo_children(): w.destroy()
        self._refresh_dots()
 
    def _show_step(self):
        self._clear_content()
        getattr(self, f"_step_{self.STEPS[self._step_idx]}")()
 
    def _next(self):
        self._step_idx = min(self._step_idx + 1, len(self.STEPS) - 1)
        self._show_step()
 
    def _back(self):
        self._step_idx = max(self._step_idx - 1, 0)
        self._show_step()
 
    def _jump(self, idx):
        self._step_idx = idx
        self._show_step()
 
    def _nav_bar(self, parent, on_next, on_skip=None,
                 show_back=True, next_label="Next  →", next_width=120):
        bot = ctk.CTkFrame(parent, fg_color="transparent")
        bot.pack(side="bottom", fill="x", padx=24, pady=20)
        left = ctk.CTkFrame(bot, fg_color="transparent")
        left.pack(side="left")
        if show_back and self._step_idx > 0:
            _back_btn(left, self._back).pack(side="left", padx=(0, 6))
        if on_skip is not None:
            _skip_btn(left, on_skip).pack(side="left")
        _btn(bot, next_label, on_next, width=next_width).pack(side="right")
 
    # ── Steps ─────────────────────────────────────────────────
 
    def _step_welcome(self):
        f = self._content
        _lbl(f, "◈  HOROWA AI", font=("Segoe UI", 28, "bold"), color=CYAN).pack(pady=(40, 6))
        _lbl(f, "First-run setup wizard", font=("Segoe UI", 13), color=DIM).pack()
        _lbl(f, "This will take about 2–3 minutes.", font=("Segoe UI", 11), color="#555").pack(pady=(4, 24))
        for item in [
            "Connect an AI provider (Gemini, ChatGPT, or Claude)",
            "Select a model",
            "Download Vosk for offline voice recognition",
            'Train your wake phrase — "Hey Horowa"',
        ]:
            _lbl(f, f"  ›  {item}", font=("Segoe UI", 11), color="#5a8a9a").pack(anchor="w", padx=60)
        bot = ctk.CTkFrame(f, fg_color="transparent")
        bot.pack(side="bottom", fill="x", padx=24, pady=20)
        _btn(bot, "Get Started  →", self._next, width=180).pack(side="right")
 
    def _step_provider(self):
        f = self._content
        _lbl(f, "Choose AI Provider", font=("Segoe UI", 18, "bold"), color=CYAN).pack(pady=(28, 4))
        _lbl(f, "Which AI service do you want HOROWA to use?",
             font=("Segoe UI", 11), color=DIM).pack(pady=(0, 14))
        cards = ctk.CTkFrame(f, fg_color="transparent")
        cards.pack(fill="x", padx=30)
        providers = [
            ("gemini",    "Google Gemini",       "Free tier available. Recommended for new users."),
            ("openai",    "OpenAI / ChatGPT",    "GPT-4o and GPT-4o-mini. Requires paid plan."),
            ("anthropic", "Anthropic / Claude",  "Claude models. Requires paid plan."),
        ]
        self._provider_var = tk.StringVar(value=self._provider)
        for pid, label, desc in providers:
            color = PROVIDER_COLORS[pid]
            card  = ctk.CTkFrame(cards, fg_color=CARD, corner_radius=12,
                                  border_width=1, border_color=BORDER)
            card.pack(fill="x", pady=4)
            inner = ctk.CTkFrame(card, fg_color="transparent")
            inner.pack(fill="x", padx=16, pady=10)
            inner.grid_columnconfigure(1, weight=1)
            rb = ctk.CTkRadioButton(inner, text="", variable=self._provider_var,
                                    value=pid, fg_color=color, border_color=BORDER)
            rb.grid(row=0, column=0, rowspan=2, padx=(0, 12))
            _lbl(inner, label, font=("Segoe UI", 12, "bold"), color=color, anchor="w").grid(row=0, column=1, sticky="ew")
            _lbl(inner, desc, font=("Segoe UI", 10), color=DIM, anchor="w").grid(row=1, column=1, sticky="ew")
            for w in [card, inner] + inner.winfo_children():
                w.bind("<Button-1>", lambda e, p=pid: self._provider_var.set(p))
                try: w.configure(cursor="hand2")
                except: pass
 
        def _go():
            self._provider = self._provider_var.get()
            self._cfg["online_provider"] = self._provider
            self._next()
        self._nav_bar(f, on_next=_go, on_skip=self._next)
 
    def _step_api_key(self):
        f = self._content
        color = PROVIDER_COLORS.get(self._provider, CYAN)
        label = {"gemini": "Google Gemini", "openai": "OpenAI",
                 "anthropic": "Anthropic"}.get(self._provider, self._provider.title())
        hint  = {"gemini": "AIza…", "openai": "sk-…",
                 "anthropic": "sk-ant-…"}.get(self._provider, "")
        links = {
            "gemini":    "aistudio.google.com/apikey",
            "openai":    "platform.openai.com/api-keys",
            "anthropic": "console.anthropic.com/settings/keys",
        }
        _lbl(f, f"{label} API Key", font=("Segoe UI", 18, "bold"), color=color).pack(pady=(28, 4))
        _lbl(f, f"Get your key at: {links.get(self._provider, '')}",
             font=("Segoe UI", 10), color="#3a6a7a").pack()
        _lbl(f, f"Format: {hint}", font=("Segoe UI", 10), color="#444").pack(pady=(2, 18))
 
        key_frame = ctk.CTkFrame(f, fg_color="transparent")
        key_frame.pack(fill="x", padx=40)
        key_frame.grid_columnconfigure(0, weight=1)
        entry = ctk.CTkEntry(key_frame, font=("Segoe UI", 12), fg_color=CARD,
                             text_color=CYAN, border_color=BORDER, border_width=1,
                             corner_radius=8, show="•",
                             placeholder_text=f"Paste {label} API key here…", height=40)
        entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        saved = self._cfg.get("api_keys", {}).get(self._provider, self._api_key)
        if saved: entry.insert(0, saved)
        show_var = tk.BooleanVar(value=False)
        def _toggle():
            show_var.set(not show_var.get())
            entry.configure(show="" if show_var.get() else "•")
        ctk.CTkButton(key_frame, text="👁", width=36, height=40,
                      fg_color=CARD, border_width=1, border_color=BORDER,
                      text_color=DIM, command=_toggle, corner_radius=8
                      ).grid(row=0, column=1)
        self._key_status = _lbl(f, "", font=("Segoe UI", 10), color=GREEN)
        self._key_status.pack(pady=(8, 0))
 
        def _go():
            key = entry.get().strip()
            if not key:
                self._key_status.configure(text="⚠ Please enter an API key.", text_color=RED)
                return
            self._api_key = key
            keys = self._cfg.get("api_keys", {})
            keys[self._provider] = key
            self._cfg["api_keys"] = keys
            self._models = []
            self._next()
        self._nav_bar(f, on_next=_go, on_skip=self._next)
 
    def _step_model(self):
        f = self._content
        _lbl(f, "Select Model", font=("Segoe UI", 18, "bold"), color=CYAN).pack(pady=(28, 4))
        _lbl(f, "Fetch available models or enter one manually.",
             font=("Segoe UI", 11), color=DIM).pack(pady=(0, 14))
        self._model_var = tk.StringVar(value=self._model or "— fetch models first —")
        mrow = ctk.CTkFrame(f, fg_color="transparent")
        mrow.pack(fill="x", padx=40)
        mrow.grid_columnconfigure(0, weight=1)
        self._model_menu = ctk.CTkOptionMenu(
            mrow, variable=self._model_var,
            values=self._models if self._models else ["— fetch models first —"],
            font=("Segoe UI", 12), fg_color=CARD,
            button_color=BORDER, button_hover_color="#2a5a7a",
            text_color=CYAN, dropdown_fg_color=CARD,
            dropdown_text_color=CYAN, corner_radius=8, height=38)
        self._model_menu.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        _btn(mrow, "⟳ Fetch", self._fetch_models_step,
             width=80, height=38, color=BORDER, text_color=CYAN).grid(row=0, column=1)
        self._fetch_status = _lbl(f, "", font=("Segoe UI", 10), color=DIM)
        self._fetch_status.pack(pady=(6, 0))
        _lbl(f, "Or type model name manually:", font=("Segoe UI", 10), color=DIM).pack(anchor="w", padx=40, pady=(10, 2))
        self._manual = ctk.CTkEntry(f, font=("Segoe UI", 12), fg_color=CARD,
                                    text_color=CYAN, border_color=BORDER, border_width=1,
                                    corner_radius=8, placeholder_text="e.g. gemini-2.5-flash-lite", height=36)
        self._manual.pack(fill="x", padx=40)
 
        def _go():
            manual = self._manual.get().strip()
            chosen = manual if manual else self._model_var.get()
            if chosen in ("— fetch models first —",): chosen = ""
            self._model = chosen
            self._cfg["online_model"] = chosen
            self._next()
        self._nav_bar(f, on_next=_go, on_skip=self._next)
        if self._api_key and not self._models:
            self.after(300, self._fetch_models_step)
        elif self._models:
            self._model_menu.configure(values=self._models)
            if self._model and self._model in self._models:
                self._model_var.set(self._model)
 
    def _fetch_models_step(self):
        self._fetch_status.configure(text="⟳ Fetching…", text_color=ORANGE)
        threading.Thread(target=self._do_fetch, args=(self._provider, self._api_key), daemon=True).start()
 
    def _do_fetch(self, provider, api_key):
        try:
            if provider == "gemini":
                from google import genai
                c = genai.Client(api_key=api_key)
                models = sorted([m.name.replace("models/", "") for m in c.models.list()
                                 if "generateContent" in (getattr(m, "supported_actions", None) or [])])
            elif provider == "openai":
                import requests as req
                r = req.get("https://api.openai.com/v1/models",
                            headers={"Authorization": f"Bearer {api_key}"}, timeout=8)
                r.raise_for_status()
                models = sorted([m["id"] for m in r.json()["data"]
                                 if "gpt" in m["id"].lower()], reverse=True)
            elif provider == "anthropic":
                import requests as req
                r = req.get("https://api.anthropic.com/v1/models",
                            headers={"x-api-key": api_key,
                                     "anthropic-version": "2023-06-01"}, timeout=8)
                r.raise_for_status()
                models = [m["id"] for m in r.json().get("data", [])]
            else:
                models = []
        except Exception as e:
            print(f"[WALKTHROUGH FETCH] {e}")
            models = []
        self.after(0, lambda: self._apply_fetched(models))
 
    def _apply_fetched(self, models):
        self._models = models
        if not models:
            self._fetch_status.configure(
                text="⚠ Could not fetch. Check API key or type model manually.", text_color=RED)
            return
        self._model_menu.configure(values=models)
        self._model_var.set(models[0])
        if hasattr(self, "_manual"): self._manual.delete(0, "end")
        self._fetch_status.configure(text=f"✓ {len(models)} models found.", text_color=GREEN)
 
    # ── Vosk download step ────────────────────────────────────
 
    def _step_vosk_download(self):
        f = self._content
        vosk_ok = os.path.isdir(VOSK_MODEL_DIR)
        _lbl(f, "Vosk Voice Engine", font=("Segoe UI", 18, "bold"), color=CYAN).pack(pady=(28, 4))
        _lbl(f, "Vosk enables offline wake word detection with no internet required.",
             font=("Segoe UI", 11), color=DIM, wraplength=480, justify="center").pack(pady=(0, 14))
 
        status_card = ctk.CTkFrame(f, fg_color=CARD, corner_radius=12,
                                   border_width=1, border_color=BORDER)
        status_card.pack(fill="x", padx=40, pady=(0, 12))
        sci = ctk.CTkFrame(status_card, fg_color="transparent")
        sci.pack(fill="x", padx=16, pady=14)
        sci.grid_columnconfigure(0, weight=1)
 
        if vosk_ok:
            _lbl(sci, "✓  Vosk is installed and ready.", color=GREEN,
                 font=("Segoe UI", 12, "bold"), anchor="w").grid(row=0, column=0, sticky="ew")
            _lbl(sci, "Offline recognition active.", color=DIM, anchor="w").grid(row=1, column=0, sticky="ew")
        else:
            _lbl(sci, "○  Vosk model not found", color=ORANGE,
                 font=("Segoe UI", 12, "bold"), anchor="w").grid(row=0, column=0, sticky="ew")
            _lbl(sci, "~40 MB download · one-time · fully offline after",
                 color=DIM, anchor="w", font=("Segoe UI", 10)).grid(row=1, column=0, sticky="ew")
 
        self._vosk_prog = ctk.CTkProgressBar(f, progress_color=CYAN, fg_color=BORDER,
                                              height=8, corner_radius=4)
        self._vosk_prog.set(1.0 if vosk_ok else 0.0)
        self._vosk_prog.pack(fill="x", padx=40, pady=(0, 4))
 
        self._vosk_dl_lbl = _lbl(f, "Already installed." if vosk_ok else "Press Download to install.",
                                 color=GREEN if vosk_ok else DIM, font=("Segoe UI", 10))
        self._vosk_dl_lbl.pack()
 
        self._vosk_dl_btn = _btn(f, "⬇  Download Vosk (~40 MB)", self._start_vosk_dl,
                                 width=240, color=CARD, text_color=CYAN,
                                 border_width=1, border_color=CYAN)
        if not vosk_ok:
            self._vosk_dl_btn.pack(pady=(10, 0))
 
        _lbl(f, "You can skip this and use Google Speech Recognition instead.",
             font=("Segoe UI", 10), color="#3a5a6a").pack(pady=(10, 0))
 
        def _go():
            self._next()
        self._nav_bar(f, on_next=_go, on_skip=self._next)
 
    def _start_vosk_dl(self):
        self._vosk_dl_btn.configure(state="disabled", text="Downloading…")
        threading.Thread(target=self._do_vosk_dl, daemon=True).start()
 
    def _do_vosk_dl(self):
        import urllib.request, zipfile, shutil
        os.makedirs("horowa_engine", exist_ok=True)
        zip_path = os.path.join("horowa_engine", "_vosk_tmp.zip")
        try:
            def _prog(b, bs, total):
                if total > 0:
                    p = min(1.0, b * bs / total)
                    self.after(0, lambda pv=p: self._vosk_prog.set(pv))
                    self.after(0, lambda pv=p: self._vosk_dl_lbl.configure(
                        text=f"Downloading… {pv*100:.0f}%", text_color=CYAN))
            urllib.request.urlretrieve(VOSK_MODEL_URL, zip_path, reporthook=_prog)
            self.after(0, lambda: self._vosk_dl_lbl.configure(text="Extracting…", text_color=ORANGE))
            with zipfile.ZipFile(zip_path, "r") as z:
                names   = z.namelist()
                top_dir = names[0].split("/")[0] if names else ""
                z.extractall("horowa_engine")
            os.remove(zip_path)
            extracted = os.path.join("horowa_engine", top_dir)
            if os.path.isdir(extracted) and extracted != VOSK_MODEL_DIR:
                if os.path.isdir(VOSK_MODEL_DIR):
                    shutil.rmtree(VOSK_MODEL_DIR)
                os.rename(extracted, VOSK_MODEL_DIR)
            self.after(0, self._vosk_dl_done)
        except Exception as e:
            self.after(0, lambda err=str(e): self._vosk_dl_err(err))
 
    def _vosk_dl_done(self):
        self._vosk_dl_lbl.configure(text="✓ Vosk installed successfully!", text_color=GREEN)
        self._vosk_prog.set(1.0)
        self._vosk_dl_btn.configure(text="✓ Installed", state="normal",
                                    fg_color=CARD, text_color=GREEN, border_color=GREEN)
 
    def _vosk_dl_err(self, err):
        self._vosk_dl_lbl.configure(text=f"Error: {err[:60]}", text_color=RED)
        self._vosk_dl_btn.configure(state="normal", text="⬇  Retry Download")
 
    # ── Hotword training (multi-sample) ───────────────────────
 
    def _step_hotword_train(self):
        f = self._content
        _lbl(f, "Wake Word Training", font=("Segoe UI", 18, "bold"), color=CYAN).pack(pady=(24, 4))
        _lbl(f, f'Say "Hey Horowa" {SAMPLE_TARGET} times to calibrate your mic.',
             font=("Segoe UI", 11), color=DIM, justify="center", wraplength=460).pack(pady=(0, 4))
        _lbl(f, "HOROWA plays a confirmation sound each time it hears you.",
             font=("Segoe UI", 10), color="#3a6a7a", justify="center", wraplength=460).pack()
 
        ww_card = ctk.CTkFrame(f, fg_color=CARD, corner_radius=14,
                               border_width=1, border_color=BORDER)
        ww_card.pack(fill="x", padx=40, pady=14)
        ctk.CTkLabel(ww_card, text='"Hey Horowa"',
                     font=("Segoe UI", 22, "bold"), text_color=CYAN,
                     justify="center").pack(pady=10)
 
        # Sample progress dots
        dots_row = ctk.CTkFrame(ww_card, fg_color="transparent")
        dots_row.pack()
        self._hw_dot_labels = []
        for i in range(SAMPLE_TARGET):
            dot = _lbl(dots_row, "○", font=("Segoe UI", 18), color=BORDER)
            dot.pack(side="left", padx=8)
            self._hw_dot_labels.append(dot)
 
        # Waveform
        self._hw_canvas = tk.Canvas(f, bg=BG, highlightthickness=0, height=42, width=420)
        self._hw_canvas.pack(pady=(6, 0))
        self._hw_anim_on  = True
        self._hw_phase    = 0.0
        self._hw_samples  = []
        self._hw_sample_count = 0
        self._hw_listening = False
        self._animate_waveform_wt()
 
        self._hw_status_var = tk.StringVar(value="Press Start to begin.")
        self._hw_status_lbl = ctk.CTkLabel(
            f, textvariable=self._hw_status_var,
            font=("Segoe UI", 12), text_color=ORANGE, justify="center")
        self._hw_status_lbl.pack(pady=(4, 0))
 
        self._hw_listen_btn = _btn(f, "🎙  Start Listening", self._hw_start_sample,
                                   width=190, color=CARD,
                                   text_color=CYAN, border_color=CYAN, border_width=1)
        self._hw_listen_btn.pack(pady=(10, 0))
 
        self._hw_var = tk.BooleanVar(value=self._cfg.get("hotword_enabled", True))
        ctk.CTkSwitch(f, text=" Enable hotword detection on startup",
                      variable=self._hw_var, button_color=CYAN, progress_color=BORDER,
                      font=("Segoe UI", 11), text_color=DIM).pack(pady=8)
 
        def _go():
            self._hw_anim_on = False
            self._cfg["hotword_enabled"] = self._hw_var.get()
            self._next()
        self._nav_bar(f, on_next=_go, on_skip=self._hw_skip)
 
    def _hw_skip(self):
        self._hw_anim_on = False
        self._next()
 
    def _animate_waveform_wt(self):
        if not self._hw_anim_on:
            return
        import math
        c = self._hw_canvas
        c.delete("all")
        w = 420; h = 42; mid = h // 2; n = 46
        for i in range(n):
            x   = i * (w / n)
            amp = 14 * abs(math.sin(self._hw_phase + i * 0.4)) if self._hw_listening else 3
            col = CYAN if self._hw_listening else "#1a3a4a"
            c.create_line(x, mid - amp, x, mid + amp, fill=col, width=2)
        self._hw_phase += 0.13
        self.after(40, self._animate_waveform_wt)
 
    def _hw_start_sample(self):
        if self._hw_listening:
            return
        self._hw_listen_btn.configure(state="disabled")
        threading.Thread(target=self._hw_record_one, daemon=True).start()
 
    def _hw_record_one(self):
        """Record 3 seconds of audio while user says 'Hey Horowa'."""
        try:
            import pyaudio
            RATE, CHUNK, SECS = 16000, 1024, 3
            pa     = pyaudio.PyAudio()
            stream = pa.open(format=pyaudio.paInt16, channels=1,
                             rate=RATE, input=True, frames_per_buffer=CHUNK)
            self._hw_listening = True
            idx = self._hw_sample_count
            self.after(0, lambda: self._hw_status_var.set(
                f"Listening… say 'Hey Horowa' ({idx+1}/{SAMPLE_TARGET})"))
            self.after(0, lambda: self._hw_status_lbl.configure(text_color=CYAN))
 
            frames = []
            for _ in range(int(RATE / CHUNK * SECS)):
                data = stream.read(CHUNK, exception_on_overflow=False)
                frames.append(data)
            stream.stop_stream(); stream.close(); pa.terminate()
 
            audio_bytes = b"".join(frames)
            self._hw_samples.append(audio_bytes)
            self._hw_listening = False
            self._hw_sample_count += 1
            _play_uh_hun()
            self.after(0, self._hw_after_sample)
        except Exception as e:
            self._hw_listening = False
            self.after(0, lambda err=str(e): self._hw_status_var.set(f"Mic error: {err[:50]}"))
            self.after(0, lambda: self._hw_status_lbl.configure(text_color=RED))
            self.after(0, lambda: self._hw_listen_btn.configure(state="normal"))
 
    def _hw_after_sample(self):
        done = self._hw_sample_count
        for i, dot in enumerate(self._hw_dot_labels):
            dot.configure(text="●" if i < done else "○",
                          text_color=GREEN if i < done else BORDER)
 
        if done < SAMPLE_TARGET:
            self._hw_status_var.set(f"✓ Sample {done} recorded. Ready for next.")
            self._hw_status_lbl.configure(text_color=GREEN)
            self._hw_listen_btn.configure(
                state="normal",
                text=f"🎙  Record sample {done+1}")
        else:
            # All done — calibrate
            self._hw_anim_on = False
            self._hw_status_var.set("Analysing samples…")
            self._hw_status_lbl.configure(text_color=ORANGE)
            threading.Thread(target=self._hw_finalise, daemon=True).start()
 
    def _hw_finalise(self):
        from mic_listener import run_calibration
        ok = run_calibration(self._hw_samples)
        self._hotword_trained = ok
        self.after(0, lambda: self._hw_status_var.set(
            "✓ Calibration complete!" if ok else "⚠ Calibration failed."))
        self.after(0, lambda: self._hw_status_lbl.configure(
            text_color=GREEN if ok else RED))
        self.after(0, lambda: self._hw_listen_btn.configure(
            state="normal",
            text="✓ Training complete" if ok else "↺  Retry"))
 
    # ── Done ──────────────────────────────────────────────────
 
    def _step_done(self):
        f = self._content
        _lbl(f, "✓", font=("Segoe UI", 48, "bold"), color=GREEN).pack(pady=(30, 2))
        _lbl(f, "HOROWA AI is ready.", font=("Segoe UI", 18, "bold"), color=CYAN).pack()
        _lbl(f, "Your settings have been saved.\nChange anything later in Settings ⚙.",
             font=("Segoe UI", 11), color=DIM, justify="center").pack(pady=(10, 0))
 
        summary = ctk.CTkFrame(f, fg_color=CARD, corner_radius=12,
                               border_width=1, border_color=BORDER)
        summary.pack(fill="x", padx=40, pady=14)
        provider_label = {"gemini": "Google Gemini", "openai": "OpenAI",
                          "anthropic": "Anthropic"}.get(self._provider, self._provider.title())
        vosk_status = "✓ Installed" if os.path.isdir(VOSK_MODEL_DIR) else "Skipped (Google SR)"
        for k, v in [
            ("Provider",     provider_label),
            ("Model",        self._model or "default"),
            ("Vosk Engine",  vosk_status),
            ("Wake Word",    "Calibrated ✓" if self._hotword_trained else "Skipped"),
            ("Hotword",      "Enabled" if self._cfg.get("hotword_enabled", True) else "Disabled"),
        ]:
            row = ctk.CTkFrame(summary, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=4)
            _lbl(row, f"{k}:", font=("Segoe UI", 11), color=DIM).pack(side="left")
            _lbl(row, v, font=("Segoe UI", 11, "bold"), color=CYAN).pack(side="left", padx=(8, 0))
 
        bot = ctk.CTkFrame(f, fg_color="transparent")
        bot.pack(side="bottom", fill="x", padx=24, pady=20)
        _back_btn(bot, self._back).pack(side="left")
        _btn(bot, "Launch HOROWA AI  →", self._finish, width=200).pack(side="right")
 
    def _finish(self):
        with open(CONFIG_PATH, "w") as f:
            json.dump(self._cfg, f, indent=2)
        self.destroy()
 
 
def run_if_first_time():
    if os.path.exists(CONFIG_PATH):
        return
    ctk.set_appearance_mode("dark")
    WalkthroughApp().mainloop()
 
 
if __name__ == "__main__":
    if os.path.exists(CONFIG_PATH):
        os.rename(CONFIG_PATH, CONFIG_PATH + ".bak")
    ctk.set_appearance_mode("dark")
    WalkthroughApp().mainloop()