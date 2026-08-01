"""
models_sidebar.py — Right sliding sidebar (per-model management panel)
for models_panel.py. Split out to keep models_panel.py focused on the
model list / pull / HuggingFace logic.
"""

import os
import threading
import requests
import customtkinter as ctk

from manager import BG, CARD, CARD2, BORDER, BORDER2, CYAN, GREEN, DIM, DIM2, RED, ORANGE

DEFAULT_MODEL_CONFIG = {
    "system_prompt": "",
    "temperature": 0.7,
    "top_p": 0.9,
    "top_k": 40,
    "repeat_penalty": 1.1,
    "context_length": 4096,
    "stop_sequences": "",
    "max_tokens": 512,
    "keep_alive": "5m",
    "seed": -1,
    "num_gpu_layers": -1,
    "num_threads": 4,
    "batch_size": 1,
}

MODEL_CONFIG_FIELDS = [
    ("system_prompt", "System prompt", "textarea"),
    ("temperature", "Temperature", "decimal"),
    ("top_p", "Top P", "decimal"),
    ("top_k", "Top K", "integer"),
    ("repeat_penalty", "Repeat penalty", "decimal"),
    ("context_length", "Context window", "integer"),
    ("stop_sequences", "Stop sequences", "textarea"),
    ("max_tokens", "Maximum output tokens", "integer"),
    ("keep_alive", "Keep alive", "text"),
    ("seed", "Seed", "integer"),
    ("num_gpu_layers", "GPU layers", "integer"),
    ("num_threads", "Thread count", "integer"),
    ("batch_size", "Batch size", "integer"),
]


class ModelSidebarMixin:
    """Mixin providing the right sliding model-detail sidebar.
    Expected on self: winfo_width/height, load_config, self._active_model,
    self._running, self.SIDEBAR_W etc. Mixed into ModelsPanel."""

    SIDEBAR_W = 320
    _ANIM_STEPS = 10
    _ANIM_MS = 12

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._sidebar = None
        self._sidebar_anim = None
        self._sidebar_vars = {}
        self._raw_editor = None
        self._sidebar_configure_bind = None

    def _add_detail_row(self, parent, label, value, value_color="#f3f3f3"):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=3)
        ctk.CTkLabel(row, text=label, font=("Segoe UI", 10), text_color=DIM,
                     anchor="w", width=118).pack(side="left")
        ctk.CTkLabel(row, text=str(value), font=("Segoe UI", 10, "bold"),
                     text_color=value_color, anchor="w",
                     wraplength=170, justify="left").pack(side="left", fill="x", expand=True)

    def _add_section(self, parent, title, subtitle=None):
        card = ctk.CTkFrame(parent, fg_color=CARD2, corner_radius=10,
                            border_width=1, border_color=BORDER)
        card.pack(fill="x", pady=(0, 10))
        hdr = ctk.CTkFrame(card, fg_color="transparent")
        hdr.pack(fill="x", padx=12, pady=(10, 4))
        ctk.CTkLabel(hdr, text=title, font=("Segoe UI", 12, "bold"),
                     text_color=CYAN, anchor="w").pack(anchor="w")
        if subtitle:
            ctk.CTkLabel(hdr, text=subtitle, font=("Segoe UI", 9), text_color=DIM2,
                         anchor="w", wraplength=260, justify="left").pack(anchor="w", pady=(2, 0))
        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="x", padx=12, pady=(0, 10))
        return body

    def _load_model_config(self, model_name):
        cfg = load_config()
        model_cfg = cfg.get("model_configs", {}).get(model_name, {})
        result = dict(DEFAULT_MODEL_CONFIG)
        for key, default in DEFAULT_MODEL_CONFIG.items():
            if key in cfg:
                result[key] = cfg[key]
        result.update(model_cfg)
        return result

    def _save_model_config(self, model_name, values):
        cfg = load_config()
        model_configs = cfg.setdefault("model_configs", {})
        model_configs[model_name] = {k: v for k, v in values.items() if k in DEFAULT_MODEL_CONFIG}
        save_config(cfg)

    def _reset_model_config(self, model_name):
        cfg = load_config()
        model_configs = cfg.setdefault("model_configs", {})
        if model_name in model_configs:
            model_configs.pop(model_name, None)
            save_config(cfg)

    def _set_sidebar_config_values(self, config):
        for key, label, field_type in MODEL_CONFIG_FIELDS:
            widget = self._sidebar_vars.get(key)
            if not widget:
                continue
            value = config.get(key, DEFAULT_MODEL_CONFIG.get(key, ""))
            if isinstance(widget, ctk.CTkTextbox):
                widget.delete("1.0", "end")
                widget.insert("1.0", str(value))
            else:
                widget.delete(0, "end")
                widget.insert(0, str(value))
        if self._raw_editor:
            self._raw_editor.delete("1.0", "end")
            self._raw_editor.insert("1.0", self._format_raw_config(config))

    def _get_sidebar_config_values(self):
        result = {}
        for key, label, field_type in MODEL_CONFIG_FIELDS:
            widget = self._sidebar_vars.get(key)
            if not widget:
                continue
            if isinstance(widget, ctk.CTkTextbox):
                result[key] = widget.get("1.0", "end-1c").strip()
            else:
                raw = widget.get().strip()
                if field_type == "integer":
                    try:
                        result[key] = int(raw)
                    except ValueError:
                        result[key] = DEFAULT_MODEL_CONFIG.get(key, 0)
                elif field_type == "decimal":
                    try:
                        result[key] = float(raw)
                    except ValueError:
                        result[key] = DEFAULT_MODEL_CONFIG.get(key, 0.0)
                else:
                    result[key] = raw
        return result

    def _format_raw_config(self, config):
        try:
            import json
            return json.dumps(config, indent=2)
        except Exception:
            return str(config)

    def _parse_raw_config(self, raw_text):
        import json
        try:
            parsed = json.loads(raw_text)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
        return None

    def _add_config_field(self, parent, key, label, field_type):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=4)
        ctk.CTkLabel(row, text=label, font=("Segoe UI", 10), text_color="#ddd",
                     anchor="w", width=130).pack(side="left")
        if field_type == "textarea":
            txt = ctk.CTkTextbox(row, height=80, font=("Segoe UI", 10),
                                 fg_color=CARD, text_color=CYAN,
                                 border_color=BORDER, border_width=1,
                                 corner_radius=8)
            txt.pack(side="right", fill="x", expand=True)
            self._sidebar_vars[key] = txt
        else:
            entry = ctk.CTkEntry(row, font=("Segoe UI", 10), fg_color=CARD,
                                 text_color=CYAN, border_color=BORDER,
                                 border_width=1, corner_radius=8,
                                 width=160)
            entry.pack(side="right")
            self._sidebar_vars[key] = entry
        return self._sidebar_vars[key]

    def _position_sidebar(self, event=None):
        if self._sidebar is None:
            return
        try:
            host_w = max(self.winfo_width(), 1)
            host_h = max(self.winfo_height(), 1)
            bar_w = min(self.SIDEBAR_W, host_w)
            x_pos = max(0, host_w - bar_w)
            self._sidebar.configure(width=bar_w, height=host_h)
            self._sidebar.place_configure(x=x_pos, y=0, width=bar_w, height=host_h)
        except Exception:
            pass

    def _open_sidebar(self, model):
        # Only one sidebar open at a time — close any existing one first.
        if self._sidebar is not None:
            self._close_sidebar(reopen_with=model)
            return

        full_name = model.get("name", "unknown")
        base_name, _, tag = full_name.partition(":")
        tag = tag or "latest"
        details = model.get("details", {}) or {}
        cfg = load_config()
        size_bytes = model.get("size", 0)
        modified_at = (model.get("modified_at", "") or "—")
        modified_label = modified_at[:19].replace("T", " ") if modified_at != "—" else "—"
        is_active = (full_name == self._active_model)
        is_running = full_name in self._running
        mem_bytes = self._running.get(full_name, 0)

        self.update_idletasks()
        host_w = max(self.winfo_width() or (self.SIDEBAR_W + 400), 1)
        host_h = max(self.winfo_height() or 600, 1)
        bar_w = min(self.SIDEBAR_W, host_w)
        x_pos = max(0, host_w - bar_w)

        # NOTE: placed on `self` (the ModelsPanel), not the toplevel window.
        # The old version mixed self's screen coords with the toplevel's
        # screen coords (self.winfo_rooty() - top.winfo_rooty()), which
        # drifted whenever the window moved/resized — the panel floated
        # at the wrong spot instead of docking flush to the right edge.
        bar = ctk.CTkFrame(self, fg_color=CARD, corner_radius=0,
                           border_width=1, border_color=BORDER,
                           width=bar_w, height=host_h)
        bar.place(x=x_pos, y=0)
        bar.pack_propagate(False)
        self._sidebar = bar

        if self._sidebar_configure_bind is not None:
            try:
                self.unbind("<Configure>", self._sidebar_configure_bind)
            except Exception:
                pass
        self._sidebar_configure_bind = self.bind("<Configure>", self._position_sidebar, add="+")
        self.after(0, self._position_sidebar)

        scroll = ctk.CTkScrollableFrame(bar, fg_color="transparent",
                                         scrollbar_button_color=BORDER2)
        scroll.pack(fill="both", expand=True, padx=8, pady=8)

        hdr = ctk.CTkFrame(scroll, fg_color=CARD2, corner_radius=10,
                           border_width=1, border_color=BORDER)
        hdr.pack(fill="x", pady=(0, 10))
        top_row = ctk.CTkFrame(hdr, fg_color="transparent")
        top_row.pack(fill="x", padx=12, pady=10)
        top_row.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top_row, text=base_name, font=("Segoe UI", 14, "bold"),
                     text_color=CYAN, anchor="w").grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(top_row, text=f"Version • {tag}", font=("Segoe UI", 10),
                     text_color=DIM2, anchor="w").grid(row=1, column=0, sticky="w", pady=(2, 0))
        ctk.CTkButton(top_row, text="✕", width=28, height=28, corner_radius=6,
                      fg_color="transparent", text_color=DIM, hover_color=CARD2,
                      command=self._close_sidebar).grid(row=0, column=1, sticky="e")

        status_row = ctk.CTkFrame(hdr, fg_color="transparent")
        status_row.pack(fill="x", padx=12, pady=(0, 10))
        ctk.CTkLabel(status_row, text=("● Active" if is_active else "○ Installed") if is_active or True else "○ Installed",
                     font=("Segoe UI", 10, "bold"), text_color=GREEN if is_active else CYAN,
                     anchor="w").pack(side="left")
        ctk.CTkLabel(status_row, text=("● Running" if is_running else "○ Idle"),
                     font=("Segoe UI", 10), text_color=GREEN if is_running else DIM2,
                     anchor="w").pack(side="left", padx=(10, 0))

        overview = self._add_section(scroll, "Model Overview", "Core metadata and local installation details")
        self._add_detail_row(overview, "Model name", full_name)
        self._add_detail_row(overview, "Installed version", tag)
        self._add_detail_row(overview, "Quantization", details.get("quantization_level") or "—")
        self._add_detail_row(overview, "Model size", self._fmt_size(size_bytes))
        self._add_detail_row(overview, "Family", details.get("family") or "—")
        self._add_detail_row(overview, "Format", details.get("format") or "—")
        self._add_detail_row(overview, "Parameters", details.get("parameter_size") or "—")
        self._add_detail_row(overview, "Modified", modified_label)

        self._sidebar_vars.clear()
        self._raw_editor = None
        config_values = self._load_model_config(full_name)
        settings = self._add_section(scroll, "Configuration", "Per-model configuration stored with the model")
        for key, label, field_type in MODEL_CONFIG_FIELDS:
            self._add_config_field(settings, key, label, field_type)
        self._set_sidebar_config_values(config_values)

        control_row = ctk.CTkFrame(settings, fg_color="transparent")
        control_row.pack(fill="x", pady=(10, 0))
        ctk.CTkButton(control_row, text="Save Changes", height=34,
                      font=("Segoe UI", 11, "bold"), corner_radius=8,
                      fg_color=CYAN, text_color="#000",
                      hover_color="#00ccd4",
                      command=lambda: self._save_sidebar_config(full_name)).pack(side="left", expand=True)
        ctk.CTkButton(control_row, text="Reset to Default", height=34,
                      font=("Segoe UI", 11, "bold"), corner_radius=8,
                      fg_color="transparent", text_color=CYAN,
                      border_width=1, border_color=BORDER, hover_color=CARD2,
                      command=lambda: self._reset_sidebar_config(full_name)).pack(side="left", padx=(8, 0))
        ctk.CTkButton(control_row, text="Reload Current Configuration", height=34,
                      font=("Segoe UI", 11, "bold"), corner_radius=8,
                      fg_color=CARD2, text_color=CYAN,
                      hover_color=BORDER,
                      command=lambda: self._set_sidebar_config_values(self._load_model_config(full_name))).pack(side="left", padx=(8, 0))

        raw_card = self._add_section(scroll, "Advanced Modelfile Editor", "Edit the raw JSON configuration for this model")
        self._raw_editor = ctk.CTkTextbox(raw_card, height=140, font=("Segoe UI", 10),
                                         fg_color=CARD, text_color=CYAN,
                                         border_color=BORDER, border_width=1,
                                         corner_radius=8)
        self._raw_editor.pack(fill="both", expand=True)
        self._raw_editor.insert("1.0", self._format_raw_config(config_values))

        raw_btn_row = ctk.CTkFrame(raw_card, fg_color="transparent")
        raw_btn_row.pack(fill="x", pady=(10, 0))
        ctk.CTkButton(raw_btn_row, text="Save Raw Config", height=34,
                      font=("Segoe UI", 11, "bold"), corner_radius=8,
                      fg_color=CYAN, text_color="#000",
                      hover_color="#00ccd4",
                      command=lambda: self._save_raw_sidebar_config(full_name)).pack(side="left")

        runtime = self._add_section(scroll, "Runtime & Memory", "Live status and memory footprint")
        self._add_detail_row(runtime, "Installation status", "Installed in Ollama")
        self._add_detail_row(runtime, "Active model", "Yes" if is_active else "No")
        self._add_detail_row(runtime, "Runtime state", "Running" if is_running else "Idle")
        self._add_detail_row(runtime, "Memory usage", self._fmt_size(mem_bytes) if is_running else "—")
        self._add_detail_row(runtime, "Source", "Local Ollama runtime")
        self._add_detail_row(runtime, "Model path", "Managed by Ollama")

        action_row = ctk.CTkFrame(scroll, fg_color="transparent")
        action_row.pack(fill="x", pady=(4, 8))
        ctk.CTkButton(
            action_row, text=("● Active" if is_active else "▶ Set as Active"),
            height=34, font=("Segoe UI", 11, "bold"), corner_radius=8,
            fg_color=(CARD2 if is_active else CYAN),
            text_color=(CYAN if is_active else "#00161a"),
            state=("disabled" if is_active else "normal"),
            command=lambda n=full_name: (self._select_model(n), self._close_sidebar())
            ).pack(fill="x", pady=(0, 8))

        status_lbl = ctk.CTkLabel(scroll, text="", font=("Segoe UI", 10), text_color=RED)

        # ── Management section ───────────────────────────────
        mgmt = self._add_section(scroll, "Management", "Delete, refresh, or manage this model's configuration")

        def _delete():
            self._confirm_delete(full_name, status_lbl)

        ctk.CTkButton(mgmt, text="🗑 Delete Model", height=34, corner_radius=8,
                      fg_color="transparent", text_color=RED, border_width=1,
                      border_color=RED, hover_color=CARD2, command=_delete
                      ).pack(fill="x", pady=(0, 8))

        ctk.CTkButton(mgmt, text="⟳ Refresh Model Info", height=34, corner_radius=8,
                      fg_color=CARD2, text_color=CYAN, hover_color=BORDER,
                      command=self._refresh
                      ).pack(fill="x", pady=(0, 8))

        ctk.CTkButton(mgmt, text="⧉ Duplicate Configuration", height=34, corner_radius=8,
                      fg_color=CARD2, text_color=CYAN, hover_color=BORDER,
                      command=lambda n=full_name: self._duplicate_config(n)
                      ).pack(fill="x", pady=(0, 8))

        exp_row = ctk.CTkFrame(mgmt, fg_color="transparent")
        exp_row.pack(fill="x")
        ctk.CTkButton(exp_row, text="⬆ Export Config", height=32, corner_radius=8,
                      fg_color=CARD2, text_color=CYAN, hover_color=BORDER,
                      command=lambda n=full_name: self._export_config(n)
                      ).pack(side="left", expand=True, fill="x", padx=(0, 4))
        ctk.CTkButton(exp_row, text="⬇ Import Config", height=32, corner_radius=8,
                      fg_color=CARD2, text_color=CYAN, hover_color=BORDER,
                      command=lambda n=full_name: self._import_config(n)
                      ).pack(side="left", expand=True, fill="x", padx=(4, 0))

        status_lbl.pack(fill="x", pady=(8, 8))

        self._esc_binding = self.winfo_toplevel().bind("<Escape>", lambda e: self._close_sidebar())
        self._animate_sidebar_in(bar)

    def _save_sidebar_config(self, model_name):
        values = self._get_sidebar_config_values()
        self._save_model_config(model_name, values)
        if self._raw_editor:
            self._raw_editor.delete("1.0", "end")
            self._raw_editor.insert("1.0", self._format_raw_config(values))

    def _save_raw_sidebar_config(self, model_name):
        raw = self._raw_editor.get("1.0", "end-1c")
        parsed = self._parse_raw_config(raw)
        if parsed is None:
            return
        values = {k: parsed.get(k, DEFAULT_MODEL_CONFIG[k]) for k in DEFAULT_MODEL_CONFIG}
        self._save_model_config(model_name, values)
        self._set_sidebar_config_values(values)

    def _reset_sidebar_config(self, model_name):
        self._reset_model_config(model_name)
        values = self._load_model_config(model_name)
        self._set_sidebar_config_values(values)

    def _animate_sidebar_in(self, bar, step=0):
        host_w = self.winfo_width() or (self.SIDEBAR_W + 400)
        start_x, end_x = host_w, host_w - self.SIDEBAR_W
        t = (step + 1) / self._ANIM_STEPS
        t = 1 - (1 - t) ** 2
        x = int(start_x + (end_x - start_x) * t)
        bar.place_configure(x=x)
        if step < self._ANIM_STEPS - 1:
            self._sidebar_anim = self.after(self._ANIM_MS, lambda: self._animate_sidebar_in(bar, step + 1))

    def _close_sidebar(self, reopen_with=None):
        if self._sidebar is None:
            return
        bar = self._sidebar
        self._sidebar = None
        if self._sidebar_anim:
            try: self.after_cancel(self._sidebar_anim)
            except Exception: pass
            self._sidebar_anim = None
        if self._sidebar_configure_bind is not None:
            try:
                self.unbind("<Configure>", self._sidebar_configure_bind)
            except Exception:
                pass
            self._sidebar_configure_bind = None
        try:
            self.winfo_toplevel().unbind("<Escape>", self._esc_binding)
        except Exception:
            pass

        def _slide_out(step=0):
            host_w = self.winfo_width() or (self.SIDEBAR_W + 400)
            start_x, end_x = host_w - self.SIDEBAR_W, host_w
            t = (step + 1) / self._ANIM_STEPS
            t = 1 - (1 - t) ** 2
            x = int(start_x + (end_x - start_x) * t)
            try:
                bar.place_configure(x=x)
            except Exception:
                return
            if step < self._ANIM_STEPS - 1:
                self.after(self._ANIM_MS, lambda: _slide_out(step + 1))
            else:
                bar.destroy()
                if reopen_with is not None:
                    self._open_sidebar(reopen_with)

        _slide_out()

    def _confirm_delete(self, name, status_lbl):
        dlg = ctk.CTkToplevel(self.winfo_toplevel())
        dlg.title("")
        dlg.geometry("380x180")
        dlg.configure(fg_color=BG)
        dlg.attributes("-topmost", True)
        dlg.grab_set()
        dlg.resizable(False, False)

        ctk.CTkLabel(dlg, text="⚠  Delete Model?", font=("Segoe UI", 14, "bold"),
                     text_color=RED).pack(pady=(18, 6))
        ctk.CTkLabel(dlg, text=f"'{name}' will be permanently removed from Ollama.\nThis cannot be undone.",
                     font=("Segoe UI", 11), text_color=DIM, justify="center").pack(pady=(0, 14))

        btn_row = ctk.CTkFrame(dlg, fg_color="transparent")
        btn_row.pack(pady=6)

        def _confirmed():
            dlg.destroy()
            status_lbl.configure(text="Deleting…", text_color=ORANGE)
            threading.Thread(target=self._do_delete,
                             args=(name, status_lbl), daemon=True).start()

        ctk.CTkButton(btn_row, text="🗑 Delete", width=120, fg_color=RED,
                      text_color="#fff", hover_color="#c62828",
                      command=_confirmed).pack(side="left", padx=8)
        ctk.CTkButton(btn_row, text="Cancel", width=120, fg_color="transparent",
                      border_width=1, border_color=BORDER, text_color=DIM,
                      hover_color=CARD2, command=dlg.destroy).pack(side="left", padx=8)

    def _duplicate_config(self, name):
        from tkinter import simpledialog
        new_name = simpledialog.askstring("Duplicate Configuration",
                                          f"New name for a copy of '{name}'s config:",
                                          initialvalue=f"{name}-copy")
        if not new_name:
            return
        values = self._load_model_config(name)
        self._save_model_config(new_name, values)

    def _export_config(self, name):
        from tkinter import filedialog
        import json
        values = self._load_model_config(name)
        path = filedialog.asksaveasfilename(
            title="Export Configuration", defaultextension=".json",
            initialfile=f"{name.replace(':', '_')}_config.json",
            filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            with open(path, "w") as f:
                json.dump(values, f, indent=2)
        except Exception as e:
            print(f"[MODELS] Export failed: {e}")

    def _import_config(self, name):
        from tkinter import filedialog
        import json
        path = filedialog.askopenfilename(title="Import Configuration",
                                          filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            with open(path) as f:
                parsed = json.load(f)
            if not isinstance(parsed, dict):
                return
            values = {k: parsed.get(k, DEFAULT_MODEL_CONFIG[k]) for k in DEFAULT_MODEL_CONFIG}
            self._save_model_config(name, values)
            self._set_sidebar_config_values(values)
        except Exception as e:
            print(f"[MODELS] Import failed: {e}")

    def _do_delete(self, name, status_lbl):
        cfg = load_config()
        url = cfg.get("ollama_url", "http://localhost:11434")
        try:
            r = requests.delete(f"{url}/api/delete", json={"name": name}, timeout=10)
            ok = r.status_code == 200
        except Exception:
            ok = False
        if ok:
            self.after(0, self._close_sidebar)
            self.after(0, self._refresh)
        else:
            self.after(0, lambda: status_lbl.configure(
                text="Delete failed — is Ollama running?", text_color=RED))


# module-level load_config/save_config used by the mixin methods above
from manager import load_config, save_config