"""
models_panel.py — Local Ollama model management
"""

import os
import threading
import subprocess
import requests
import customtkinter as ctk

from manager import (
    BG, CARD, CARD2, BORDER, BORDER2, CYAN, GREEN, DIM, DIM2, RED, ORANGE,
    load_config, save_config, ENGINE_DIR, ENGINE_PATH, OLLAMA_DATA_DIR, MODELS_DIR
)
from design_tokens import SP_MD, SP_LG, SP_XL, SP_SM, R_MD
from gui.models_sidebar import ModelSidebarMixin

RECOMMENDED_MODELS = [
    ("llama3.2",         "~2.0 GB", "Best balance of speed + quality"),
    ("llama3.2:1b",      "~1.3 GB", "Fastest, lower quality"),
    ("mistral",          "~4.1 GB", "Strong reasoning"),
    ("phi3:mini",        "~2.2 GB", "Microsoft — very efficient"),
    ("gemma2:2b",        "~1.6 GB", "Google — fast and capable"),
    ("deepseek-r1:1.5b", "~1.1 GB", "Reasoning model, very small"),
    ("qwen2.5:3b",       "~2.0 GB", "Multilingual, strong coder"),
]

class ModelsPanel(ModelSidebarMixin, ctk.CTkFrame):
    """Panel to view and manage local Ollama models."""

    def __init__(self, parent, core_ref=None, **kwargs):
        super().__init__(parent, fg_color=BG, corner_radius=0, **kwargs)
        self.core_ref = core_ref
        self._models = []
        self._active_model = ""

        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._build()
        self.after(200, self._refresh)

    def _build(self):
        # ── Header ────────────────────────────────────────
        hdr = ctk.CTkFrame(self, fg_color="transparent", height=50)
        hdr.grid(row=0, column=0, sticky="ew", padx=SP_XL, pady=(SP_XL, SP_MD))
        hdr.grid_propagate(False)

        ctk.CTkLabel(hdr, text="⬡  Local Models",
                     font=("Segoe UI", 18, "bold"),
                     text_color=CYAN, anchor="w").pack(side="left")

        self._refresh_btn = ctk.CTkButton(
            hdr, text="⟳", width=34, height=34,
            font=("Segoe UI", 14), corner_radius=8,
            fg_color=CARD, text_color=CYAN, border_width=1,
            border_color=BORDER, hover_color=CARD2,
            command=self._refresh)
        self._refresh_btn.pack(side="right")

        # ── Engine status ─────────────────────────────────
        eng = ctk.CTkFrame(self, fg_color=CARD, corner_radius=R_MD,
                           border_width=1, border_color=BORDER)
        eng.grid(row=1, column=0, sticky="new", padx=SP_XL, pady=(0, SP_MD))
        eng.grid_columnconfigure(0, weight=1)

        eng_inner = ctk.CTkFrame(eng, fg_color="transparent")
        eng_inner.pack(fill="x", padx=SP_LG, pady=SP_MD)
        eng_inner.grid_columnconfigure(0, weight=1)

        engine_ok = os.path.exists(ENGINE_PATH)
        status_icon = "✓" if engine_ok else "○"
        status_col = GREEN if engine_ok else ORANGE
        ctk.CTkLabel(eng_inner,
                     text=f"{status_icon}  Ollama Engine  —  "
                          f"{'Installed' if engine_ok else 'Not found. Download in Settings → Voice.'}",
                     font=("Segoe UI", 11), text_color=status_col,
                     anchor="w").grid(row=0, column=0, sticky="ew")

        # ── Model list ────────────────────────────────────
        list_frame = ctk.CTkFrame(self, fg_color="transparent")
        list_frame.grid(row=2, column=0, sticky="nsew", padx=SP_XL, pady=(0, SP_MD))
        list_frame.grid_rowconfigure(0, weight=1)
        list_frame.grid_columnconfigure(0, weight=1)

        self._model_scroll = ctk.CTkScrollableFrame(
            list_frame, fg_color="transparent",
            scrollbar_button_color=BORDER2)
        self._model_scroll.grid(row=0, column=0, sticky="nsew")

        # ── Pull model section ───────────────────────────
        pull_frame = ctk.CTkFrame(self, fg_color=CARD, corner_radius=R_MD,
                                 border_width=1, border_color=BORDER)
        pull_frame.grid(row=3, column=0, sticky="ew", padx=SP_XL, pady=(0, SP_XL))
        pull_frame.grid_columnconfigure(0, weight=1)

        pull_inner = ctk.CTkFrame(pull_frame, fg_color="transparent")
        pull_inner.pack(fill="x", padx=SP_LG, pady=SP_MD)
        pull_inner.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(pull_inner, text="Pull Model",
                     font=("Segoe UI", 12, "bold"), text_color=CYAN,
                     anchor="w").grid(row=0, column=0, sticky="ew")

        # ── Save location ─────────────────────────────────
        loc_row = ctk.CTkFrame(pull_inner, fg_color="transparent")
        loc_row.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        loc_row.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(loc_row, text="Save location", font=("Segoe UI", 9),
                     text_color=DIM, anchor="w").grid(row=0, column=0, sticky="w")

        loc_inner = ctk.CTkFrame(pull_inner, fg_color="transparent")
        loc_inner.grid(row=2, column=0, sticky="ew", pady=(2, 0))
        loc_inner.grid_columnconfigure(0, weight=1)

        cfg = load_config()
        current_dir = cfg.get("ollama_models_dir") or OLLAMA_DATA_DIR
        self._models_dir_lbl = ctk.CTkLabel(
            loc_inner, text=current_dir, font=("Segoe UI", 10),
            text_color=DIM2, anchor="w")
        self._models_dir_lbl.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkButton(
            loc_inner, text="Browse", width=80, height=28,
            font=("Segoe UI", 10, "bold"), corner_radius=6,
            fg_color=CARD2, text_color=CYAN, border_width=1,
            border_color=BORDER, hover_color=BORDER,
            command=self._browse_models_dir).grid(row=0, column=1)

        # ── Recommended quick-pick chips (8GB RAM / CPU-only friendly) ──
        rec_wrap = ctk.CTkFrame(pull_inner, fg_color="transparent")
        rec_wrap.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        for name, size, desc in RECOMMENDED_MODELS:
            chip = ctk.CTkButton(
                rec_wrap, text=f"{name}  ·  {size}", height=26,
                font=("Segoe UI", 9, "bold"), corner_radius=13,
                fg_color=CARD2, text_color=CYAN, hover_color=BORDER,
                border_width=1, border_color=BORDER,
                command=lambda n=name: self._quick_pull(n))
            chip.pack(side="left", padx=(0, 6), pady=(0, 6))

        row = ctk.CTkFrame(pull_inner, fg_color="transparent")
        row.grid(row=4, column=0, sticky="ew", pady=(4, 0))
        row.grid_columnconfigure(0, weight=1)

        self._pull_entry = ctk.CTkEntry(
            row, font=("Segoe UI", 12),
            fg_color=CARD2, text_color=CYAN,
            border_color=BORDER, border_width=1,
            corner_radius=8, placeholder_text="e.g. llama3.2, phi3, mistral",
            height=36)
        self._pull_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self._pull_btn = ctk.CTkButton(
            row, text="⬇ Pull", width=90, height=36,
            font=("Segoe UI", 11, "bold"), corner_radius=8,
            fg_color=CYAN, text_color="#000",
            hover_color="#00ccd4",
            command=self._pull_model)
        self._pull_btn.grid(row=0, column=1)

        self._pull_status = ctk.CTkLabel(
            pull_inner, text="", font=("Segoe UI", 10),
            text_color=DIM, anchor="w")
        self._pull_status.grid(row=5, column=0, sticky="ew", pady=(6, 0))

        # ── Extra sources: HuggingFace GGUF + register local file ──
        extra_row = ctk.CTkFrame(pull_inner, fg_color="transparent")
        extra_row.grid(row=6, column=0, sticky="ew", pady=(8, 0))
        ctk.CTkButton(
            extra_row, text="🤗 Add from HuggingFace (GGUF)", height=32,
            font=("Segoe UI", 10, "bold"), corner_radius=8,
            fg_color="transparent", text_color=CYAN, border_width=1,
            border_color=BORDER, hover_color=CARD2,
            command=self._open_hf_dialog).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            extra_row, text="📁 Register local GGUF", height=32,
            font=("Segoe UI", 10, "bold"), corner_radius=8,
            fg_color="transparent", text_color=CYAN, border_width=1,
            border_color=BORDER, hover_color=CARD2,
            command=self._register_local_gguf).pack(side="left")

    def _browse_models_dir(self):
        from tkinter import filedialog
        current = load_config().get("ollama_models_dir") or OLLAMA_DATA_DIR
        path = filedialog.askdirectory(
            title="Select Models Save Location",
            initialdir=current if os.path.isdir(current) else OLLAMA_DATA_DIR)
        if not path:
            return
        cfg = load_config()
        cfg["ollama_models_dir"] = path
        save_config(cfg)
        self._models_dir_lbl.configure(text=path)
        if self.core_ref:
            self.core_ref.config = cfg

    def _refresh(self):
        self._refresh_btn.configure(state="disabled")
        threading.Thread(target=self._fetch_models, daemon=True).start()

    # ── Busy indicator (animated dots on a status label) ────────

    def _start_busy(self, label, base_text):
        label._busy = True
        label._busy_dots = 0
        self._tick_busy(label, base_text)

    def _tick_busy(self, label, base_text):
        if not getattr(label, "_busy", False):
            return
        n = getattr(label, "_busy_dots", 0)
        try:
            label.configure(text=f"⟳ {base_text}{'.' * (n % 4)}", text_color=ORANGE)
        except Exception:
            return
        label._busy_dots = n + 1
        label.after(350, lambda: self._tick_busy(label, base_text))

    def _stop_busy(self, label):
        label._busy = False

    def _fetch_models(self):
        cfg = load_config()
        url = cfg.get("ollama_url", "http://localhost:11434")
        try:
            r = requests.get(f"{url}/api/tags", timeout=4)
            data = r.json()
            self._models = data.get("models", [])
        except Exception:
            self._models = []

        # Running models (memory usage) — best-effort, older Ollama
        # builds may not expose /api/ps.
        self._running = {}
        try:
            r2 = requests.get(f"{url}/api/ps", timeout=2)
            for m in r2.json().get("models", []):
                self._running[m.get("name", "")] = m.get("size_vram", m.get("size", 0))
        except Exception:
            pass

        self._active_model = cfg.get("ollama_model", "")
        self._context_length = cfg.get("context_length", 4096)
        self.after(0, self._render_list)

    @staticmethod
    def _fmt_size(num_bytes):
        if not num_bytes:
            return "—"
        gb = num_bytes / (1024 ** 3)
        if gb >= 0.05:
            return f"{gb:.1f} GB"
        return f"{num_bytes / (1024 ** 2):.0f} MB"

    def _render_list(self):
        self._close_sidebar()
        for w in self._model_scroll.winfo_children():
            w.destroy()
        self._refresh_btn.configure(state="normal")

        if not self._models:
            ctk.CTkLabel(self._model_scroll,
                         text="No models found.\nIs Ollama running?",
                         font=("Segoe UI", 12), text_color=DIM2,
                         justify="center").pack(pady=40)
            return

        for m in self._models:
            self._make_model_card(m)

    def _make_model_card(self, m):
        full_name = m.get("name", "unknown")
        base_name, _, _tag = full_name.partition(":")
        size_bytes = m.get("size", 0)
        is_active = (full_name == self._active_model)
        is_running = full_name in self._running
        mem_bytes = self._running.get(full_name, 0)

        card = ctk.CTkFrame(
            self._model_scroll,
            fg_color=CARD2 if is_active else CARD,
            corner_radius=R_MD,
            border_width=1, border_color=CYAN if is_active else BORDER)
        card.pack(fill="x", padx=2, pady=SP_SM)

        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=SP_LG, pady=SP_MD)
        inner.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(inner, text=base_name,
                     font=("Segoe UI", 14, "bold"),
                     text_color=CYAN if is_active else "#eee",
                     anchor="w").grid(row=0, column=0, sticky="w")

        stats = ctk.CTkFrame(inner, fg_color="transparent")
        stats.grid(row=0, column=1, sticky="e", padx=(10, 10))
        ctk.CTkLabel(stats, text=f"MEM {self._fmt_size(mem_bytes) if is_running else '—'}",
                     font=("Segoe UI", 10), text_color=DIM2).pack(side="left", padx=(0, 10))
        ctk.CTkLabel(stats, text=f"SIZE {self._fmt_size(size_bytes)}",
                     font=("Segoe UI", 10), text_color=DIM2).pack(side="left")

        launch_btn = ctk.CTkButton(
            inner, text="● Active" if is_active else "▶ Launch",
            width=100, height=30, font=("Segoe UI", 10, "bold"), corner_radius=8,
            fg_color=(CARD2 if is_active else CYAN),
            text_color=(CYAN if is_active else "#00161a"),
            hover_color=(CARD2 if is_active else "#00c4d1"),
            border_width=1 if is_active else 0, border_color=CYAN,
            state=("disabled" if is_active else "normal"),
            command=lambda n=full_name: self._select_model(n))
        launch_btn.grid(row=0, column=2, sticky="e")

        # Clicking anywhere on the card (but not the Launch button)
        # opens the right-side management sidebar for this model.
        for w in (card, inner):
            w.bind("<Button-1>", lambda e, m=m: self._open_sidebar(m))
            try: w.configure(cursor="hand2")
            except Exception: pass

    def _select_model(self, name):
        cfg = load_config()
        cfg["ollama_model"] = name
        save_config(cfg)
        if self.core_ref:
            self.core_ref.offline_model = name
            self.core_ref.config = cfg
        self._active_model = name
        print(f"[MODELS] Active model set to '{name}'.")
        self._render_list()

    def _deactivate_model(self):
        cfg = load_config()
        cfg["ollama_model"] = ""
        save_config(cfg)
        if self.core_ref:
            self.core_ref.offline_model = ""
            self.core_ref.config = cfg
        self._active_model = ""
        print("[MODELS] Active model cleared.")
        self._render_list()
        self._render_list()


    def _pull_model(self):
        name = self._pull_entry.get().strip()
        if not name:
            self._pull_status.configure(text="Enter a model name.", text_color=RED)
            return
        self._pull_btn.configure(state="disabled", text="Pulling…")
        print(f"[MODELS] Pulling '{name}' via Ollama…")
        self._start_busy(self._pull_status, f"Pulling {name}")
        threading.Thread(target=self._do_pull, args=(name,), daemon=True).start()

    def _do_pull(self, name):
        cfg = load_config()
        url = cfg.get("ollama_url", "http://localhost:11434")
        try:
            ollama_exe = self._ollama_exe()
            env = self._ollama_env()
            result = subprocess.run(
                [ollama_exe, "pull", name],
                capture_output=True, text=True, timeout=600,
                encoding="utf-8", errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
                env=env
            )
            if result.returncode == 0:
                print(f"[MODELS] '{name}' pulled successfully.")
                self.after(0, lambda: self._pull_done(name, True))
            else:
                err = result.stderr.strip() or result.stdout.strip()
                print(f"[MODELS] Pull failed for '{name}': {err[:200]}")
                self.after(0, lambda: self._pull_done(name, False, err[:100]))
        except subprocess.TimeoutExpired:
            print(f"[MODELS] Pull timed out for '{name}'.")
            self.after(0, lambda: self._pull_done(name, False, "Timeout — model may be too large"))
        except Exception as e:
            print(f"[MODELS] Pull error for '{name}': {e}")
            self.after(0, lambda: self._pull_done(name, False, str(e)[:100]))

    def _pull_done(self, name, success, err=""):
        self._stop_busy(self._pull_status)
        self._pull_btn.configure(state="normal", text="⬇ Pull")
        if success:
            self._pull_status.configure(text=f"✓ {name} pulled successfully.", text_color=GREEN)
            self._pull_entry.delete(0, "end")
            self._refresh()
        else:
            self._pull_status.configure(text=f"Error: {err}", text_color=RED)

    # ── Shared portable Ollama helpers ─────────────────────────

    def _ollama_exe(self):
        return os.path.join(ENGINE_DIR, "ollama.exe") if os.path.exists(ENGINE_PATH) else "ollama"

    def _ollama_env(self):
        cfg = load_config()
        env = os.environ.copy()
        env["OLLAMA_MODELS"] = cfg.get("ollama_models_dir") or OLLAMA_DATA_DIR
        env["OLLAMA_HOST"]   = cfg.get("ollama_url", "http://127.0.0.1:11434") \
            .replace("http://", "").replace("https://", "")
        return env

    # ── Quick-pick recommended models ──────────────────────────

    def _quick_pull(self, name):
        self._pull_entry.delete(0, "end")
        self._pull_entry.insert(0, name)
        self._pull_model()

    # ── HuggingFace GGUF ─────────────────────────────────────

    def _open_hf_dialog(self):
        dlg = ctk.CTkToplevel(self)
        dlg.title("")
        dlg.geometry("480x260")
        dlg.configure(fg_color=BG)
        dlg.attributes("-topmost", True)
        dlg.grab_set()

        ctk.CTkLabel(dlg, text="🤗  Pull from HuggingFace (GGUF)",
                     font=("Segoe UI", 14, "bold"), text_color=CYAN
                     ).pack(padx=18, pady=(18, 6), anchor="w")
        ctk.CTkLabel(dlg, text="Paste a repo URL. Add :QUANT to auto-pick a file\n"
                               "(e.g. …/Llama-3.2-3B-Instruct-GGUF:Q4_K_M).\n"
                               "Leave off the quant to use the first .gguf found.",
                     font=("Segoe UI", 10), text_color=DIM, justify="left"
                     ).pack(padx=18, anchor="w")

        entry = ctk.CTkEntry(dlg, font=("Segoe UI", 11), fg_color=CARD2,
                             text_color=CYAN, border_color=BORDER, border_width=1,
                             corner_radius=8, height=36,
                             placeholder_text="https://huggingface.co/owner/repo[:QUANT]")
        entry.pack(fill="x", padx=18, pady=(12, 4))

        status = ctk.CTkLabel(dlg, text="", font=("Segoe UI", 10), text_color=DIM, anchor="w")
        status.pack(fill="x", padx=18)

        def _go():
            url = entry.get().strip()
            if not url:
                return
            self._start_busy(status, "Looking up repo")
            print(f"[MODELS] HuggingFace lookup: {url}")
            threading.Thread(target=self._do_hf_pull, args=(url, status, dlg), daemon=True).start()

        ctk.CTkButton(dlg, text="⬇ Fetch & Register", height=34,
                     font=("Segoe UI", 11, "bold"), corner_radius=8,
                     fg_color=CYAN, text_color="#000", command=_go
                     ).pack(fill="x", padx=18, pady=(14, 18))

    def _do_hf_pull(self, url, status, dlg):
        quant = None
        base = url
        stripped = url.replace("https://", "").replace("http://", "")
        if ":" in stripped:
            repo_part, quant = stripped.split(":", 1)
            base = "https://" + repo_part
        base = base.rstrip("/")
        repo = base.replace("https://huggingface.co/", "")

        if repo.count("/") != 1:
            print(f"[MODELS] Invalid HuggingFace URL: {url}")
            self.after(0, lambda: self._fail_busy(
                status, "⚠ Expected https://huggingface.co/owner/repo"))
            return

        try:
            r = requests.get(f"https://huggingface.co/api/models/{repo}", timeout=15)
            r.raise_for_status()
            files = [s["rfilename"] for s in r.json().get("siblings", [])
                     if s.get("rfilename", "").endswith(".gguf")]
        except Exception as e:
            print(f"[MODELS] HF lookup failed for {repo}: {e}")
            self.after(0, lambda: self._fail_busy(status, f"⚠ Lookup failed: {e}"))
            return

        if not files:
            print(f"[MODELS] No .gguf files found in {repo}.")
            self.after(0, lambda: self._fail_busy(status, "⚠ No .gguf files in that repo."))
            return

        chosen = None
        if quant:
            for f in files:
                if quant.lower() in f.lower():
                    chosen = f
                    break
            if not chosen:
                print(f"[MODELS] No file matching quant '{quant}' in {repo}.")
                self.after(0, lambda: self._fail_busy(
                    status, f"⚠ No file matching quant '{quant}'."))
                return
        else:
            chosen = files[0]

        model_name = os.path.splitext(chosen)[0].lower().replace("_", "-").replace(" ", "-")
        dl_url = f"https://huggingface.co/{repo}/resolve/main/{chosen}"
        os.makedirs(MODELS_DIR, exist_ok=True)
        dest = os.path.join(MODELS_DIR, chosen)

        print(f"[MODELS] Downloading {chosen} from {repo} → {dest}")
        self.after(0, lambda: self._start_busy(status, f"Downloading {chosen}"))
        try:
            with requests.get(dl_url, stream=True, timeout=30) as resp:
                resp.raise_for_status()
                with open(dest, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=1 << 20):
                        if chunk:
                            f.write(chunk)
        except Exception as e:
            print(f"[MODELS] HF download failed: {e}")
            self.after(0, lambda: self._fail_busy(status, f"⚠ Download failed: {e}"))
            return

        print(f"[MODELS] Download complete. Registering '{model_name}' with Ollama…")
        self.after(0, lambda: self._start_busy(status, f"Registering '{model_name}'"))
        ok, err = self._do_register(dest, model_name)
        self.after(0, lambda: self._stop_busy(status))
        if ok:
            print(f"[MODELS] '{model_name}' registered successfully.")
            self.after(0, lambda: status.configure(text=f"✓ '{model_name}' ready.", text_color=GREEN))
            self.after(1200, dlg.destroy)
            self.after(0, self._refresh)
        else:
            print(f"[MODELS] Register failed for '{model_name}': {err}")
            self.after(0, lambda: status.configure(text=f"⚠ Register failed: {err}", text_color=RED))

    def _fail_busy(self, label, text):
        self._stop_busy(label)
        label.configure(text=text, text_color=RED)

    # ── Register a local .gguf file already on disk ─────────────

    def _register_local_gguf(self):
        from tkinter import filedialog, simpledialog
        path = filedialog.askopenfilename(title="Select GGUF file",
                                          initialdir=MODELS_DIR if os.path.isdir(MODELS_DIR) else None,
                                          filetypes=[("GGUF model", "*.gguf")])
        if not path:
            return
        suggested = os.path.splitext(os.path.basename(path))[0].lower().replace("_", "-")
        name = simpledialog.askstring("Model name", "Name for this model in Ollama:",
                                      initialvalue=suggested)
        if not name:
            return
        print(f"[MODELS] Registering local file '{path}' as '{name}'…")
        self._start_busy(self._pull_status, f"Registering '{name}'")
        threading.Thread(target=self._do_register_ui, args=(path, name), daemon=True).start()

    def _do_register_ui(self, path, name):
        ok, err = self._do_register(path, name)
        self.after(0, lambda: self._stop_busy(self._pull_status))
        if ok:
            print(f"[MODELS] '{name}' registered successfully.")
            self.after(0, lambda: self._pull_status.configure(
                text=f"✓ Registered '{name}'.", text_color=GREEN))
            self.after(0, self._refresh)
        else:
            print(f"[MODELS] Register failed for '{name}': {err}")
            self.after(0, lambda: self._pull_status.configure(
                text=f"⚠ Register failed: {err}", text_color=RED))

    def _do_register(self, gguf_path, model_name):
        """Write a minimal Modelfile and `ollama create` it. Returns (ok, err)."""
        print(f"[MODELS] ollama create {model_name} -f Modelfile_{model_name}")
        modelfile_dir = os.path.join(ENGINE_DIR, "modelfiles")
        os.makedirs(modelfile_dir, exist_ok=True)
        modelfile = os.path.join(modelfile_dir, f"Modelfile_{model_name}")
        try:
            with open(modelfile, "w") as f:
                f.write(f'FROM {gguf_path}\nPARAMETER num_ctx 4096\n')
            result = subprocess.run(
                [self._ollama_exe(), "create", model_name, "-f", modelfile],
                capture_output=True, text=True, timeout=300,
                encoding="utf-8", errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
                env=self._ollama_env())
            if result.returncode == 0:
                return True, ""
            return False, (result.stderr.strip() or result.stdout.strip())[:150]
        except Exception as e:
            return False, str(e)[:150]