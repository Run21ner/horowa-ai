"""
settings_panel.py — HOROWA AI Settings (Part 12/13 redesign)

Single scrollable page of section cards (no tabs) with a search bar
that filters cards by title/keyword, live-updating as you type.
Cards use switches, dropdowns, and sliders consistently. Hover and
reveal animations come from anim_utils so they match the rest of
the app instead of being bespoke per-widget.
"""

import os
import threading
import tkinter as tk
import customtkinter as ctk
import requests

from manager import (
    BG, CARD, CARD2, BORDER, BORDER2, CYAN, GREEN, DIM, DIM2, RED, ORANGE,
    load_config, save_config, VOSK_MODEL_DIR, ENGINE_DIR, ENGINE_PATH, OLLAMA_DATA_DIR
)
from design_tokens import SP_SM, SP_MD, SP_LG, SP_XL, R_MD, R_LG, font
from anim_utils import bind_hover, animate_color, fade_in, DUR_MED

PROVIDER_INFO = {
    "gemini":    {"label": "Google Gemini",      "color": "#4285F4", "key_hint": "AIza…"},
    "openai":    {"label": "OpenAI / GPT",       "color": "#10a37f", "key_hint": "sk-…"},
    "anthropic": {"label": "Anthropic / Claude", "color": "#b5836e", "key_hint": "sk-ant-…"},
}

DEFAULT_SYSTEM_PROMPT = (
    "You are HOROWA AI, a high-tech terminal-based AI assistant. "
    "Your responses should be concise, professional, and slightly robotic. "
    "Never output markdown formatting or asterisks."
)
VOSK_MODEL_URL = "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
OLLAMA_DOWNLOAD_URL = "https://github.com/ollama/ollama/releases/latest/download/ollama-windows-amd64.zip"


class SectionCard(ctk.CTkFrame):
    """A titled, searchable settings card. Register with `keywords` so
    the search bar can find it by content, not just its visible title."""

    def __init__(self, parent, title, subtitle=None, keywords="", **kwargs):
        super().__init__(parent, fg_color=CARD, corner_radius=R_LG,
                          border_width=1, border_color=BORDER, **kwargs)
        self.keywords = f"{title} {subtitle or ''} {keywords}".lower()

        hdr = ctk.CTkFrame(self, fg_color="transparent")
        hdr.pack(fill="x", padx=SP_LG, pady=(SP_MD, 2))
        ctk.CTkLabel(hdr, text=title, font=font(13, "bold"),
                     text_color=CYAN, anchor="w").pack(anchor="w")
        if subtitle:
            ctk.CTkLabel(hdr, text=subtitle, font=font(10), text_color=DIM2,
                         anchor="w", wraplength=460, justify="left").pack(anchor="w", pady=(2, 0))

        self.body = ctk.CTkFrame(self, fg_color="transparent")
        self.body.pack(fill="x", padx=SP_LG, pady=(SP_SM, SP_MD))

        bind_hover(self, CARD, CARD2, ms=DUR_MED)

    # ── Row builders ────────────────────────────────────────

    def add_switch(self, label, key, cfg, on_change=None, desc=None):
        row = ctk.CTkFrame(self.body, fg_color="transparent")
        row.pack(fill="x", pady=4)
        txt = ctk.CTkFrame(row, fg_color="transparent")
        txt.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(txt, text=label, font=font(11), text_color="#ddd",
                     anchor="w").pack(anchor="w")
        if desc:
            ctk.CTkLabel(txt, text=desc, font=font(9), text_color=DIM2,
                        anchor="w").pack(anchor="w")
        var = tk.BooleanVar(value=cfg.get(key, True))
        sw = ctk.CTkSwitch(row, text="", variable=var, width=42, height=22,
                            button_color=CYAN, progress_color=BORDER2,
                            command=lambda: on_change and on_change(key, var.get()))
        sw.pack(side="right")
        self.keywords += f" {label} {desc or ''}".lower()
        return var

    def add_dropdown(self, label, key, options, cfg, on_change=None):
        row = ctk.CTkFrame(self.body, fg_color="transparent")
        row.pack(fill="x", pady=4)
        ctk.CTkLabel(row, text=label, font=font(11), text_color="#ddd",
                     anchor="w").pack(side="left")
        var = tk.StringVar(value=str(cfg.get(key, options[0] if options else "")))
        menu = ctk.CTkOptionMenu(
            row, variable=var, values=[str(o) for o in options] or ["—"],
            width=180, height=30, font=font(11), fg_color=CARD2,
            button_color=BORDER, button_hover_color=BORDER2,
            text_color=CYAN, dropdown_fg_color=CARD2, dropdown_text_color=CYAN,
            corner_radius=8, command=lambda v: on_change and on_change(key, v))
        menu.pack(side="right")
        self.keywords += f" {label}".lower()
        return var, menu

    def add_slider(self, label, key, mn, mx, cfg, resolution=0.01, as_int=False, desc=None):
        wrap = ctk.CTkFrame(self.body, fg_color="transparent")
        wrap.pack(fill="x", pady=6)
        top = ctk.CTkFrame(wrap, fg_color="transparent")
        top.pack(fill="x")
        ctk.CTkLabel(top, text=label, font=font(11), text_color="#ddd",
                     anchor="w").pack(side="left")
        init = cfg.get(key, mn)
        entry_var = tk.StringVar(value=str(int(init)) if as_int else f"{float(init):.2f}")
        entry = ctk.CTkEntry(top, textvariable=entry_var, width=56, height=26,
                             font=font(10), fg_color=CARD2, text_color=CYAN,
                             border_color=BORDER, border_width=1, corner_radius=6,
                             justify="center")
        entry.pack(side="right")
        if desc:
            ctk.CTkLabel(wrap, text=desc, font=font(9), text_color=DIM2,
                        anchor="w").pack(anchor="w")
        val_var = tk.DoubleVar(value=float(init))

        def on_slide(v):
            raw = int(round(float(v))) if as_int else float(v)
            raw = max(mn, min(mx, raw))
            val_var.set(raw)
            entry_var.set(str(int(raw)) if as_int else f"{raw:.2f}")

        def on_commit(e=None):
            try:
                raw = float(entry_var.get())
                if as_int: raw = int(round(raw))
                raw = max(mn, min(mx, raw))
            except ValueError:
                raw = val_var.get()
            val_var.set(raw); entry_var.set(str(int(raw)) if as_int else f"{raw:.2f}")
            sl.set(raw)

        entry.bind("<Return>", on_commit); entry.bind("<FocusOut>", on_commit)
        sl = ctk.CTkSlider(wrap, from_=mn, to=mx, variable=val_var, command=on_slide,
                           button_color=CYAN, button_hover_color="#00ccdd",
                           progress_color=BORDER)
        sl.pack(fill="x", pady=(6, 0))
        self.keywords += f" {label} {desc or ''}".lower()
        return val_var


class SettingsPanel(ctk.CTkFrame):
    """Single-page, searchable settings screen made of SectionCards."""

    def __init__(self, parent, core_ref=None, **kwargs):
        super().__init__(parent, fg_color=BG, corner_radius=0, **kwargs)
        self.core_ref = core_ref
        self.cfg = load_config()
        self._cards = []          # list of SectionCard for search filtering

        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self._build()

    # ── Shell ─────────────────────────────────────────────

    def _build(self):
        hdr = ctk.CTkFrame(self, fg_color="transparent", height=50)
        hdr.grid(row=0, column=0, sticky="ew", padx=SP_XL, pady=(SP_XL, SP_SM))
        hdr.grid_propagate(False)
        ctk.CTkLabel(hdr, text="⚙  Settings", font=font(18, "bold"),
                     text_color=CYAN, anchor="w").pack(side="left")

        self._scroll = ctk.CTkScrollableFrame(self, fg_color="transparent",
                                               scrollbar_button_color=BORDER2)
        self._scroll.grid(row=1, column=0, sticky="nsew", padx=SP_XL, pady=(0, SP_XL))

        self._build_general()
        self._build_online()
        self._build_voice()
        self._build_skills()
        self._build_appearance()

    def _card(self, title, subtitle=None, keywords=""):
        c = SectionCard(self._scroll, title, subtitle, keywords)
        c.pack(fill="x", pady=SP_SM)
        self._cards.append(c)
        return c

    # ═══════════════════════════════════════════════════════
    #  GENERAL
    # ═══════════════════════════════════════════════════════

    def _build_general(self):
        c = self._card("System Prompt", "Instructions sent with every offline request.",
                        keywords="prompt persona behavior")
        self._sys_box = ctk.CTkTextbox(c.body, font=font(11), fg_color=CARD2,
                                       text_color=CYAN, border_width=1, border_color=BORDER,
                                       corner_radius=8, height=110)
        self._sys_box.pack(fill="x")
        self._sys_box.insert("1.0", self.cfg.get("system_prompt", DEFAULT_SYSTEM_PROMPT))

        # NOTE: Model-specific generation and runtime parameters (temperature,
        # top_p, top_k, context length, GPU/CPU settings, etc.) have been
        # moved to per-model configuration inside the Models sidebar. They are
        # intentionally not exposed here in global settings anymore.

        m = self._card("Runtime", keywords="seed keep alive unload")
        self._seed_entry = self._labeled_entry(m.body, "Seed (-1 = random)",
                                                str(self.cfg.get("seed", -1)))
        self._keep_alive_entry = self._labeled_entry(m.body, "Keep Alive (e.g. 5m, 1h)",
                                                       self.cfg.get("keep_alive", "5m"))

        self._gen_status = ctk.CTkLabel(m.body, text="", font=font(10), text_color=GREEN, anchor="w")
        self._gen_status.pack(fill="x", pady=(8, 0))
        self._save_btn(m.body, "✓  Save General Settings", self._save_general)

    def _labeled_entry(self, parent, label, default):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=4)
        ctk.CTkLabel(row, text=label, font=font(11), text_color="#ddd",
                     anchor="w").pack(side="left")
        e = ctk.CTkEntry(row, font=font(11), fg_color=CARD2, text_color=CYAN,
                         border_color=BORDER, border_width=1, corner_radius=8,
                         width=140, height=30)
        e.pack(side="right")
        e.insert(0, default)
        return e

    def _save_btn(self, parent, text, cmd):
        b = ctk.CTkButton(parent, text=text, height=34, font=font(11, "bold"),
                          corner_radius=8, fg_color=CYAN, text_color="#000",
                          hover_color="#00c4d1", command=cmd)
        b.pack(anchor="w", pady=(6, 0))
        return b

    def _save_general(self):
        cfg = load_config()
        cfg["system_prompt"] = self._sys_box.get("1.0", "end-1c").strip()
        # Generation/runtime parameters are managed per-model in the Models sidebar.
        # Do not save them into the global config here.
        seed = self._seed_entry.get().strip()
        cfg["seed"] = int(seed) if seed.lstrip("-").isdigit() else -1
        cfg["keep_alive"] = self._keep_alive_entry.get().strip()
        save_config(cfg); self.cfg = cfg
        self._flash(self._gen_status, "✓ Saved")

    def _flash(self, label, text, color=GREEN, ms=2000):
        label.configure(text=text, text_color=color)
        self.after(ms, lambda: label.configure(text=""))

    # ═══════════════════════════════════════════════════════
    #  ONLINE
    # ═══════════════════════════════════════════════════════

    def _build_online(self):
        c = self._card("Online Provider", "Gemini, ChatGPT, or Claude for online mode.",
                        keywords="gemini openai chatgpt anthropic claude api key model provider")
        prow = ctk.CTkFrame(c.body, fg_color="transparent")
        prow.pack(fill="x", pady=(0, 10))
        self._provider_var = tk.StringVar(value=self.cfg.get("online_provider", "gemini"))
        self._provider_btns = {}
        for pid, info in PROVIDER_INFO.items():
            active = (pid == self._provider_var.get())
            btn = ctk.CTkButton(
                prow, text=info["label"], width=140, height=32,
                font=font(10, "bold"), corner_radius=8,
                fg_color=info["color"] if active else "transparent",
                text_color="#fff" if active else DIM,
                border_width=1, border_color=info["color"],
                command=lambda p=pid: self._select_provider(p))
            btn.pack(side="left", padx=(0, 6))
            self._provider_btns[pid] = btn

        self._key_vars = {}
        for pid, info in PROVIDER_INFO.items():
            krow = ctk.CTkFrame(c.body, fg_color="transparent")
            krow.pack(fill="x", pady=3)
            ctk.CTkLabel(krow, text=f"{info['label']} key ({info['key_hint']})",
                         font=font(10), text_color=DIM, anchor="w", width=190
                         ).pack(side="left")
            saved = self.cfg.get("api_keys", {}).get(pid, "")
            var = tk.StringVar(value=saved)
            self._key_vars[pid] = var
            e = tk.Entry(krow, textvariable=var, show="•", font=("Segoe UI", 11),
                        bg=CARD2, fg=CYAN, insertbackground=CYAN, relief="flat",
                        highlightthickness=1, highlightbackground=BORDER, highlightcolor=CYAN)
            e.pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 6))
            sv = tk.BooleanVar(value=False)
            ctk.CTkButton(krow, text="👁", width=30, height=28, fg_color=CARD2,
                         border_width=1, border_color=BORDER, text_color=DIM, corner_radius=6,
                         command=lambda ent=e, v=sv: (v.set(not v.get()),
                                                       ent.configure(show="" if v.get() else "•"))
                         ).pack(side="right")

        m = self._card("Model & Prompt", keywords="model system prompt online")
        mrow = ctk.CTkFrame(m.body, fg_color="transparent")
        mrow.pack(fill="x", pady=(0, 6))
        self._model_var = tk.StringVar(value=self.cfg.get("online_model", "") or "— fetch —")
        self._model_menu = ctk.CTkOptionMenu(
            mrow, variable=self._model_var, values=[self._model_var.get()],
            font=font(11), fg_color=CARD2, button_color=BORDER,
            button_hover_color=BORDER2, text_color=CYAN, dropdown_fg_color=CARD2,
            dropdown_text_color=CYAN, corner_radius=8)
        self._model_menu.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(mrow, text="⟳ Fetch", width=80, height=32, font=font(10, "bold"),
                     corner_radius=6, fg_color=CARD2, text_color=CYAN, border_width=1,
                     border_color=BORDER, command=self._fetch_models).pack(side="right")
        self._manual_model = ctk.CTkEntry(m.body, font=font(11), fg_color=CARD2,
                                          text_color=CYAN, border_color=BORDER,
                                          border_width=1, corner_radius=8, height=32,
                                          placeholder_text="or type a model name manually")
        self._manual_model.pack(fill="x", pady=(0, 8))
        if self._model_var.get() != "— fetch —":
            self._manual_model.insert(0, self._model_var.get())

        self._online_sys_box = ctk.CTkTextbox(m.body, font=font(11), fg_color=CARD2,
                                              text_color=CYAN, border_width=1, border_color=BORDER,
                                              corner_radius=8, height=80)
        self._online_sys_box.pack(fill="x")
        self._online_sys_box.insert("1.0", self.cfg.get("online_system_prompt", DEFAULT_SYSTEM_PROMPT))

        self._online_status = ctk.CTkLabel(m.body, text="", font=font(10), text_color=GREEN, anchor="w")
        self._online_status.pack(fill="x", pady=(8, 0))
        self._save_btn(m.body, "✓  Save & Apply", self._save_online)

    def _select_provider(self, pid):
        self._provider_var.set(pid)
        for p, btn in self._provider_btns.items():
            info = PROVIDER_INFO[p]
            active = (p == pid)
            animate_color(btn, "fg_color",
                          btn.cget("fg_color"), info["color"] if active else "transparent")
            btn.configure(text_color="#fff" if active else DIM)

    def _fetch_models(self):
        self._online_status.configure(text="⟳ Fetching…", text_color=ORANGE)
        provider = self._provider_var.get()
        api_key = self._key_vars.get(provider, tk.StringVar()).get().strip()
        if not api_key:
            self._online_status.configure(text="⚠ Enter API key first.", text_color=RED)
            return
        threading.Thread(target=self._do_fetch, args=(provider, api_key), daemon=True).start()

    def _do_fetch(self, provider, api_key):
        try:
            if provider == "gemini":
                from google import genai
                c = genai.Client(api_key=api_key)
                models = sorted([m.name.replace("models/", "") for m in c.models.list()
                                 if "generateContent" in (getattr(m, "supported_actions", None) or
                                                         getattr(m, "supported_generation_methods", []))])
            elif provider == "openai":
                r = requests.get("https://api.openai.com/v1/models",
                                 headers={"Authorization": f"Bearer {api_key}"}, timeout=8)
                r.raise_for_status()
                models = sorted([m["id"] for m in r.json()["data"] if "gpt" in m["id"].lower()], reverse=True)
            elif provider == "anthropic":
                r = requests.get("https://api.anthropic.com/v1/models",
                                 headers={"x-api-key": api_key, "anthropic-version": "2023-06-01"}, timeout=8)
                r.raise_for_status()
                models = [m["id"] for m in r.json().get("data", [])]
            else:
                models = []
        except Exception as e:
            print(f"[FETCH] {e}"); models = []
        self.after(0, lambda: self._apply_models(models))

    def _apply_models(self, models):
        if not models:
            self._online_status.configure(text="⚠ No models. Check key.", text_color=RED)
            return
        self._model_menu.configure(values=models)
        cur = self._model_var.get()
        val = cur if cur in models else models[0]
        self._model_var.set(val)
        self._manual_model.delete(0, "end"); self._manual_model.insert(0, val)
        self._flash(self._online_status, f"✓ {len(models)} models found.")

    def _save_online(self):
        cfg = load_config()
        keys = cfg.get("api_keys", {})
        for pid, var in self._key_vars.items():
            v = var.get().strip()
            if v: keys[pid] = v
        cfg["api_keys"] = keys
        cfg["online_provider"] = self._provider_var.get()
        manual = self._manual_model.get().strip()
        cfg["online_model"] = manual if manual else self._model_var.get()
        cfg["online_system_prompt"] = self._online_sys_box.get("1.0", "end-1c").strip()
        save_config(cfg); self.cfg = cfg
        if self.core_ref:
            try: self.core_ref.reload_provider()
            except Exception: pass
        self._flash(self._online_status, "✓ Saved & applied")

    # ═══════════════════════════════════════════════════════
    #  VOICE
    # ═══════════════════════════════════════════════════════

    def _build_voice(self):
        c = self._card("Vosk Speech Engine", "Offline wake-word recognition.",
                        keywords="vosk offline wake word hotword download")
        vosk_ok = os.path.isdir(VOSK_MODEL_DIR)
        self._vosk_lbl = ctk.CTkLabel(
            c.body, text=("✓ Installed — offline recognition active" if vosk_ok
                         else "○ Not installed — using Google SR (needs internet)"),
            font=font(11), text_color=(GREEN if vosk_ok else ORANGE), anchor="w")
        self._vosk_lbl.pack(anchor="w", pady=(0, 6))
        self._vosk_prog = ctk.CTkProgressBar(c.body, progress_color=CYAN, fg_color=BORDER2,
                                              height=6, corner_radius=3)
        self._vosk_prog.set(1.0 if vosk_ok else 0.0)
        self._vosk_prog.pack(fill="x", pady=(0, 4))
        self._vosk_prog_lbl = ctk.CTkLabel(c.body, text="", font=font(9), text_color=DIM, anchor="w")
        self._vosk_prog_lbl.pack(anchor="w")
        if not vosk_ok:
            self._vosk_dl_btn = ctk.CTkButton(
                c.body, text="⬇ Download Vosk (~40 MB)", width=200, height=32,
                font=font(10, "bold"), corner_radius=8, fg_color=CARD2, text_color=CYAN,
                border_width=1, border_color=CYAN, command=self._download_vosk)
            self._vosk_dl_btn.pack(anchor="w", pady=(6, 0))

        # Ollama portable runtime (optional)
        c2 = self._card("Local AI Engine (Ollama)", "Portable Ollama runtime for offline models.",
                        keywords="ollama engine download portable offline model server")
        engine_ok = os.path.exists(ENGINE_PATH)
        self._ollama_lbl = ctk.CTkLabel(
            c2.body, text=("✓ Installed" if engine_ok else "○ Not installed"),
            font=font(11), text_color=(GREEN if engine_ok else ORANGE), anchor="w")
        self._ollama_lbl.pack(anchor="w", pady=(0, 6))
        if not engine_ok:
            self._ollama_dl_btn = ctk.CTkButton(
                c2.body, text="⬇ Download Ollama Engine", width=220, height=32,
                font=font(10, "bold"), corner_radius=8, fg_color=CARD2, text_color=CYAN,
                border_width=1, border_color=CYAN, command=self._download_ollama)
            self._ollama_dl_btn.pack(anchor="w", pady=(6, 0))

        w = self._card("Wake Word Training", 'Say "Hey Horowa" 3 times to calibrate.',
                        keywords="hotword calibrate microphone training hey horowa")
        dots_row = ctk.CTkFrame(w.body, fg_color="transparent")
        dots_row.pack(pady=(0, 8))
        self._hw_dots = []
        for _ in range(3):
            dot = ctk.CTkLabel(dots_row, text="○", font=font(18), text_color=BORDER)
            dot.pack(side="left", padx=6)
            self._hw_dots.append(dot)
        self._hw_canvas = tk.Canvas(w.body, bg=CARD2, highlightthickness=0, height=40, width=400)
        self._hw_canvas.pack(fill="x", pady=(0, 8))
        self._hw_status = ctk.CTkLabel(w.body, text="Press Start to begin.", font=font(11),
                                       text_color=DIM, anchor="w")
        self._hw_status.pack(anchor="w", pady=(0, 8))
        self._hw_start_btn = ctk.CTkButton(
            w.body, text="🎙  Start Training", width=180, height=32, font=font(11, "bold"),
            corner_radius=8, fg_color=CARD2, text_color=CYAN, border_width=1,
            border_color=CYAN, command=self._start_hw_training)
        self._hw_start_btn.pack(anchor="w")
        self._hw_samples, self._hw_count = [], 0
        self._hw_listening, self._hw_anim, self._hw_phase = False, False, 0.0

    def _download_vosk(self):
        """Delegates to the shared DownloadsPanel (Part 11) so progress,
        pause/resume, and the installed-toast all live in one place."""
        self._vosk_dl_btn.configure(text="⬇ In Downloads…", state="disabled")
        app = self.winfo_toplevel()
        downloads = (getattr(app, "downloads", None)
                     or getattr(self.core_ref, "downloads", None))
        if not downloads:
            self._vosk_lbl.configure(text="⚠ Downloads panel unavailable.", text_color=RED)
            return
        downloads.add_download(
            key="vosk_model", label="Vosk Speech Model",
            url=VOSK_MODEL_URL, dest_dir=ENGINE_DIR,
            final_name="vosk-model",
            on_complete=lambda path: self._vosk_dl_done(),
        )

    def _vosk_dl_done(self):
        self._vosk_lbl.configure(text="✓ Installed — offline recognition active", text_color=GREEN)
        self._vosk_prog.set(1.0); self._vosk_prog_lbl.configure(text="")
        if hasattr(self, "_vosk_dl_btn"):
            self._vosk_dl_btn.configure(text="✓ Installed", fg_color=CARD2, text_color=GREEN, border_color=GREEN)

    def _download_ollama(self):
        self._ollama_dl_btn.configure(text="⬇ In Downloads…", state="disabled")
        app = self.winfo_toplevel()
        downloads = (getattr(app, "downloads", None) or getattr(self.core_ref, "downloads", None))
        if not downloads:
            self._ollama_lbl.configure(text="⚠ Downloads panel unavailable.", text_color=RED)
            return
        downloads.add_download(
            key="ollama_engine", label="Ollama Engine",
            url=OLLAMA_DOWNLOAD_URL, dest_dir=ENGINE_DIR,
            final_name="ollama.exe",
            on_complete=lambda path: self._ollama_dl_done())

    def _ollama_dl_done(self):
        # Make the freshly-downloaded engine portable: models stay inside
        # horowa_engine/data instead of the user's home profile.
        os.makedirs(OLLAMA_DATA_DIR, exist_ok=True)
        cfg = load_config()
        cfg["ollama_models_dir"] = OLLAMA_DATA_DIR
        save_config(cfg)
        self.cfg = cfg
        self._ollama_lbl.configure(text="✓ Installed (portable)", text_color=GREEN)
        if hasattr(self, "_ollama_dl_btn"):
            self._ollama_dl_btn.configure(text="✓ Installed", fg_color=CARD2,
                                           text_color=GREEN, border_color=GREEN)

    def _start_hw_training(self):
        if self._hw_listening: return
        self._hw_start_btn.configure(state="disabled")
        self._hw_anim = True
        self._animate_hw()
        threading.Thread(target=self._hw_record, daemon=True).start()

    def _hw_record(self):
        try:
            import pyaudio
            RATE, CHUNK, SECS = 16000, 1024, 3
            pa = pyaudio.PyAudio()
            stream = pa.open(format=pyaudio.paInt16, channels=1, rate=RATE,
                             input=True, frames_per_buffer=CHUNK)
            self._hw_listening = True
            idx = self._hw_count
            self.after(0, lambda: self._hw_status.configure(
                text=f"Listening… say 'Hey Horowa' ({idx+1}/3)", text_color=CYAN))
            frames = [stream.read(CHUNK, exception_on_overflow=False)
                      for _ in range(int(RATE / CHUNK * SECS))]
            stream.stop_stream(); stream.close(); pa.terminate()
            self._hw_samples.append(b"".join(frames))
            self._hw_listening = False; self._hw_count += 1
            self.after(0, self._hw_after_sample)
        except Exception as e:
            self._hw_listening = False
            self.after(0, lambda: self._hw_status.configure(text=f"Mic error: {str(e)[:50]}", text_color=RED))
            self.after(0, lambda: self._hw_start_btn.configure(state="normal"))

    def _hw_after_sample(self):
        done = self._hw_count
        for i, dot in enumerate(self._hw_dots):
            dot.configure(text="●" if i < done else "○", text_color=GREEN if i < done else BORDER)
        if done < 3:
            self._hw_status.configure(text=f"✓ Sample {done} recorded.", text_color=GREEN)
            self._hw_start_btn.configure(state="normal", text=f"🎙  Record sample {done+1}")
        else:
            self._hw_anim = False
            self._hw_status.configure(text="Analysing…", text_color=ORANGE)
            threading.Thread(target=self._hw_calibrate, daemon=True).start()

    def _hw_calibrate(self):
        from mic_listener import run_calibration
        ok = run_calibration(self._hw_samples)
        self.after(0, lambda: self._hw_status.configure(
            text="✓ Calibration saved!" if ok else "⚠ Failed.", text_color=GREEN if ok else RED))
        self.after(0, lambda: self._hw_start_btn.configure(state="normal", text="✓ Done"))

    def _animate_hw(self):
        if not self._hw_anim:
            try: self._hw_canvas.delete("all")
            except Exception: pass
            return
        import math
        c = self._hw_canvas; c.delete("all")
        w = c.winfo_width() or 400; h = 40; mid = h // 2; n = 40
        for i in range(n):
            x = i * (w / n)
            amp = 12 * abs(math.sin(self._hw_phase + i * 0.4)) if self._hw_listening else 2
            col = CYAN if self._hw_listening else BORDER2
            c.create_line(x, mid - amp, x, mid + amp, fill=col, width=2)
        self._hw_phase += 0.13
        self.after(40, self._animate_hw)

    # ═══════════════════════════════════════════════════════
    #  SKILLS
    # ═══════════════════════════════════════════════════════

    def _build_skills(self):
        c = self._card("Skills Folder", keywords="plugins skills import scan")
        drow = ctk.CTkFrame(c.body, fg_color="transparent")
        drow.pack(fill="x", pady=(0, 8))
        self._skills_dir_entry = ctk.CTkEntry(drow, font=font(11), fg_color=CARD2,
                                              text_color=CYAN, border_color=BORDER,
                                              border_width=1, corner_radius=8, height=32)
        self._skills_dir_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self._skills_dir_entry.insert(0, self.cfg.get("skills_dir", "skills"))
        ctk.CTkButton(drow, text="Browse", width=80, height=32, font=font(10, "bold"),
                     corner_radius=6, fg_color=CARD2, text_color=CYAN, border_width=1,
                     border_color=BORDER, command=self._browse_skills_dir).pack(side="right", padx=(0, 6))
        ctk.CTkButton(drow, text="Rescan", width=80, height=32, font=font(10, "bold"),
                     corner_radius=6, fg_color=CARD2, text_color=CYAN, border_width=1,
                     border_color=BORDER, command=self._rescan_skills).pack(side="right")
        ctk.CTkButton(c.body, text="⊕  Import Skill (.py)", height=32, font=font(10, "bold"),
                     corner_radius=8, fg_color="transparent", text_color=GREEN,
                     border_width=1, border_color=GREEN, command=self._import_skill).pack(fill="x")

        self._skills_card = self._card("Installed Skills", keywords="skill list enable disable")
        self._skills_list = ctk.CTkFrame(self._skills_card.body, fg_color="transparent")
        self._skills_list.pack(fill="both", expand=True)
        self._skill_toggles = {}
        self._rescan_skills()

    def _browse_skills_dir(self):
        from tkinter import filedialog
        current = self._skills_dir_entry.get().strip() or "skills"
        path = filedialog.askdirectory(title="Select Skills Folder",
                                        initialdir=current if os.path.isdir(current) else ".")
        if not path:
            return
        self._skills_dir_entry.delete(0, "end")
        self._skills_dir_entry.insert(0, path)
        cfg = load_config()
        cfg["skills_dir"] = path
        save_config(cfg)
        self.cfg = cfg
        self._rescan_skills()

    def _rescan_skills(self):
        from skills.skills_handler import discover_skills, _disabled_skills
        skills_dir = self._skills_dir_entry.get().strip() or "skills"
        results = discover_skills(skills_dir)
        for w in self._skills_list.winfo_children(): w.destroy()
        self._skill_toggles = {}
        if not results:
            ctk.CTkLabel(self._skills_list, text="No skills found.", font=font(11),
                         text_color=DIM2).pack(pady=12)
            return
        for fname, mod, err in results:
            row = ctk.CTkFrame(self._skills_list, fg_color=CARD2, corner_radius=8)
            row.pack(fill="x", pady=3)
            inner = ctk.CTkFrame(row, fg_color="transparent")
            inner.pack(fill="x", padx=10, pady=6)
            enabled = fname not in _disabled_skills
            var = tk.BooleanVar(value=enabled)
            self._skill_toggles[fname] = var
            ctk.CTkSwitch(inner, text="", variable=var, width=38,
                         button_color=CYAN, progress_color=BORDER).pack(side="left", padx=(0, 8))
            name = getattr(mod, "SKILL_NAME", fname) if mod else fname
            desc = getattr(mod, "SKILL_DESCRIPTION", "") if mod else f"Load error: {err}"
            col = ctk.CTkFrame(inner, fg_color="transparent")
            col.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(col, text=name, font=font(11, "bold"),
                        text_color=CYAN if mod else RED, anchor="w").pack(anchor="w")
            if desc:
                ctk.CTkLabel(col, text=desc, font=font(9), text_color=DIM,
                            anchor="w", wraplength=350).pack(anchor="w")
            var.trace_add("write", lambda *_a, f=fname, v=var: self._toggle_skill(f, v.get()))
            bind_hover(row, CARD2, CARD, ms=DUR_MED)

    def _toggle_skill(self, fname, enabled):
        from skills.skills_handler import set_skill_enabled
        set_skill_enabled(fname, enabled)

    def _import_skill(self):
        from tkinter import filedialog
        import shutil
        path = filedialog.askopenfilename(title="Import Skill", filetypes=[("Python", "*.py")])
        if not path: return
        skills_dir = self._skills_dir_entry.get().strip() or "skills"
        os.makedirs(skills_dir, exist_ok=True)
        shutil.copy2(path, os.path.join(skills_dir, os.path.basename(path)))
        self._rescan_skills()

    # ═══════════════════════════════════════════════════════
    #  APPEARANCE
    # ═══════════════════════════════════════════════════════

    def _build_appearance(self):
        c = self._card("Animations", "Toggle visual effects across the app.",
                        keywords="sphere ripple fade pulse scan flash motion")
        self._anim_vars = {}
        for key, label in [
            ("anim_sphere",        "Sphere animation"),
            ("anim_ripple",        "Sonar ripple rings"),
            ("anim_message_fade",  "Message fade-in"),
            ("anim_button_pulse",  "Button pulse on click"),
            ("anim_thinking_scan", "Thinking scan line"),
            ("anim_status_flash",  "Status bar flash"),
        ]:
            self._anim_vars[key] = c.add_switch(label, key, self.cfg)

        self._appear_status = ctk.CTkLabel(c.body, text="", font=font(10), text_color=GREEN, anchor="w")
        self._appear_status.pack(fill="x", pady=(8, 0))
        row = ctk.CTkFrame(c.body, fg_color="transparent")
        row.pack(fill="x", pady=(4, 0))
        ctk.CTkButton(row, text="All On", width=70, height=28, font=font(10), corner_radius=6,
                     fg_color=CARD2, text_color=CYAN, border_width=1, border_color=BORDER,
                     command=lambda: [v.set(True) for v in self._anim_vars.values()]
                     ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(row, text="All Off", width=70, height=28, font=font(10), corner_radius=6,
                     fg_color=CARD2, text_color=DIM, border_width=1, border_color=BORDER,
                     command=lambda: [v.set(False) for v in self._anim_vars.values()]
                     ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(row, text="✓ Save", width=80, height=28, font=font(10, "bold"),
                     corner_radius=6, fg_color=CYAN, text_color="#000",
                     command=self._save_appearance).pack(side="left")

    def _save_appearance(self):
        cfg = load_config()
        for k, v in self._anim_vars.items(): cfg[k] = v.get()
        save_config(cfg); self.cfg = cfg
        self._flash(self._appear_status, "✓ Saved")