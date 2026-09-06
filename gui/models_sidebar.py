"""
models_sidebar.py — Right sliding sidebar (per-model management panel)
for models_panel.py.
"""

import os
import threading
import requests
import customtkinter as ctk

from manager import BG, CARD, CARD2, BORDER, BORDER2, CYAN, GREEN, DIM, DIM2, RED, ORANGE, load_config, save_config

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

CONFIG_GROUPS = [
    ("Generation", [
        ("temperature", "Temperature", "decimal"),
        ("top_p", "Top P", "decimal"),
        ("top_k", "Top K", "integer"),
        ("repeat_penalty", "Repeat Penalty", "decimal"),
    ]),
    ("Context", [
        ("context_length", "Context Window", "integer"),
        ("max_tokens", "Maximum Output Tokens", "integer"),
    ]),
    ("Runtime", [
        ("keep_alive", "Keep Alive", "text"),
        ("seed", "Seed", "integer"),
        ("num_gpu_layers", "GPU Layers", "integer"),
        ("num_threads", "Thread Count", "integer"),
        ("batch_size", "Batch Size", "integer"),
    ]),
    ("Advanced", [
        ("stop_sequences", "Stop Sequences", "textarea"),
        ("system_prompt", "System Prompt", "textarea"),
    ]),
]

MODEL_CONFIG_FIELDS = [
    field for _title, fields in CONFIG_GROUPS for field in fields
]


class ModelSidebarMixin:
    """Mixin providing the right sliding model-detail sidebar with resizable width."""

    MIN_SIDEBAR_W = 320
    MAX_SIDEBAR_W = 600
    DEFAULT_SIDEBAR_W = 400
    _saved_sidebar_w = 400

    _ANIM_STEPS = 8
    _ANIM_MS = 10

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._sidebar = None
        self._sidebar_anim = None
        self._sidebar_vars = {}
        self._raw_editor = None
        self._sidebar_configure_bind = None
        self._user_sidebar_w = getattr(ModelSidebarMixin, "_saved_sidebar_w", self.DEFAULT_SIDEBAR_W)

    def _get_current_target_width(self):
        host_w = max(self.winfo_width(), 1)
        target_w = getattr(self, "_user_sidebar_w", ModelSidebarMixin._saved_sidebar_w)
        max_allowed = min(self.MAX_SIDEBAR_W, max(self.MIN_SIDEBAR_W, host_w - 40))
        return int(max(self.MIN_SIDEBAR_W, min(max_allowed, target_w)))

    def _add_detail_row(self, parent, label, value, value_color="#f3f3f3"):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=3, padx=6)
        row.grid_columnconfigure(1, weight=1)
        
        ctk.CTkLabel(row, text=label, font=("Segoe UI", 11), text_color=DIM,
                     anchor="w", width=140).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(row, text=str(value), font=("Segoe UI", 11, "bold"),
                     text_color=value_color, anchor="w",
                     wraplength=240, justify="left").grid(row=0, column=1, sticky="w")

    def _add_tooltip(self, widget, text):
        tip_win = [None]

        def show(e):
            if tip_win[0]: return
            x = e.x_root + 10
            y = e.y_root + 10
            tw = ctk.CTkToplevel(widget)
            tw.wm_overrideredirect(True)
            tw.wm_geometry(f"+{x}+{y}")
            tw.attributes("-topmost", True)

            frame = ctk.CTkFrame(
                tw,
                fg_color=CARD2,
                border_color=BORDER,
                border_width=1,
                corner_radius=6
            )
            frame.pack(fill="both", expand=True)

            ctk.CTkLabel(
                frame,
                text=text,
                font=("Segoe UI", 11),
                text_color="#ffffff"
            ).pack(padx=8, pady=4)

            tip_win[0] = tw

        def hide(e):
            if tip_win[0]:
                tip_win[0].destroy()
                tip_win[0] = None

        widget.bind("<Enter>", show, add="+")
        widget.bind("<Leave>", hide, add="+")

    def _add_section(self, parent, title, subtitle=None, collapsed=False):
        """Clean section container with subtle rounded border and collapsible toggle."""
        wrap = ctk.CTkFrame(parent, fg_color=CARD, border_color=BORDER, border_width=1, corner_radius=10)
        wrap.pack(fill="x", pady=(0, 12))

        header = ctk.CTkFrame(wrap, fg_color="transparent", cursor="hand2", height=40)
        header.pack(fill="x", padx=12, pady=4)
        header.pack_propagate(False)

        chevron = ctk.CTkLabel(header, text="⌄" if not collapsed else "›", font=("Segoe UI", 13, "bold"),
                               text_color=DIM2, width=20)
        chevron.pack(side="right")
        
        ctk.CTkLabel(header, text=title, font=("Segoe UI", 12, "bold"),
                     text_color="#f3f3f3", anchor="w").pack(side="left", fill="x", expand=True)

        body_host = ctk.CTkFrame(wrap, fg_color="transparent")
        if subtitle:
            ctk.CTkLabel(body_host, text=subtitle, font=("Segoe UI", 10), text_color=DIM,
                         anchor="w", wraplength=380, justify="left").pack(anchor="w", padx=12, pady=(0, 8))
            
        body = ctk.CTkFrame(body_host, fg_color="transparent")
        body.pack(fill="x", padx=12, pady=(0, 12))

        state = {"open": not collapsed}

        def _apply():
            if state["open"]:
                body_host.pack(fill="x")
                chevron.configure(text="⌄")
            else:
                body_host.pack_forget()
                chevron.configure(text="›")

        def _toggle(e=None):
            state["open"] = not state["open"]
            _apply()

        for w in (header, chevron):
            w.bind("<Button-1>", _toggle)

        _apply()
        return body

    def _add_config_field(self, parent, key, label, field_type):
        container = ctk.CTkFrame(parent, fg_color="transparent")
        container.pack(fill="x", pady=4)

        # ── Dedicated System Prompt Layout ────────────────────────
        if key == "system_prompt":
            lbl = ctk.CTkLabel(
                container, text=label, font=("Segoe UI", 11, "bold"),
                text_color="#ddd", anchor="w"
            )
            lbl.pack(fill="x", pady=(0, 4))

            txt = ctk.CTkTextbox(
                container, height=110, font=("Segoe UI", 11),
                fg_color=BG, text_color="#f3f3f3", border_color=BORDER,
                border_width=1, corner_radius=8, activate_scrollbars=True, wrap="word"
            )
            txt.pack(fill="x", expand=True)

            txt.bind("<FocusIn>", lambda e: txt.configure(border_color=CYAN))
            txt.bind("<FocusOut>", lambda e: txt.configure(border_color=BORDER))

            self._sidebar_vars[key] = txt
            return txt

        # ── Dedicated Stop Sequences Layout ───────────────────────
        if key == "stop_sequences":
            lbl = ctk.CTkLabel(
                container, text=label, font=("Segoe UI", 11, "bold"),
                text_color="#ddd", anchor="w"
            )
            lbl.pack(fill="x", pady=(0, 4))

            txt = ctk.CTkTextbox(
                container, height=64, font=("Segoe UI", 11),
                fg_color=BG, text_color="#f3f3f3", border_color=BORDER,
                border_width=1, corner_radius=8, activate_scrollbars=True, wrap="word"
            )
            txt.pack(fill="x", expand=True)

            txt.bind("<FocusIn>", lambda e: txt.configure(border_color=CYAN))
            txt.bind("<FocusOut>", lambda e: txt.configure(border_color=BORDER))

            self._sidebar_vars[key] = txt
            return txt

        # ── Generic Multiline Textarea Fallback ───────────────────
        if field_type == "textarea":
            container.grid_columnconfigure(1, weight=1)
            lbl = ctk.CTkLabel(container, text=label, font=("Segoe UI", 11),
                               text_color="#ddd", anchor="w", width=140)
            lbl.grid(row=0, column=0, sticky="w", padx=(0, 8))

            txt = ctk.CTkTextbox(
                container, height=64, font=("Segoe UI", 11),
                fg_color=BG, text_color="#f3f3f3", border_color=BORDER,
                border_width=1, corner_radius=8, wrap="word"
            )
            txt.grid(row=0, column=1, sticky="ew")

            txt.bind("<FocusIn>", lambda e: txt.configure(border_color=CYAN))
            txt.bind("<FocusOut>", lambda e: txt.configure(border_color=BORDER))

            self._sidebar_vars[key] = txt
            return txt

        # ── Standard Single-Line Input Controls ───────────────────
        container.grid_columnconfigure(1, weight=1)

        lbl = ctk.CTkLabel(
            container, text=label, font=("Segoe UI", 11),
            text_color="#ddd", anchor="w", width=140
        )
        lbl.grid(row=0, column=0, sticky="w", padx=(0, 8))

        entry = ctk.CTkEntry(
            container, height=36, font=("Segoe UI", 11),
            fg_color=BG, text_color="#f3f3f3", border_color=BORDER,
            border_width=1, corner_radius=8
        )
        entry.grid(row=0, column=1, sticky="ew")

        state = {"focused": False}

        def _on_focus_in(e):
            state["focused"] = True
            entry.configure(border_color=CYAN)

        def _on_focus_out(e):
            state["focused"] = False
            entry.configure(border_color=BORDER)

        def _on_hover_enter(e):
            if not state["focused"]:
                entry.configure(border_color=BORDER2)

        def _on_hover_leave(e):
            if not state["focused"]:
                entry.configure(border_color=BORDER)

        entry.bind("<FocusIn>", _on_focus_in)
        entry.bind("<FocusOut>", _on_focus_out)
        entry.bind("<Enter>", _on_hover_enter)
        entry.bind("<Leave>", _on_hover_leave)

        self._sidebar_vars[key] = entry
        return entry

    def _load_model_config(self, model_name):
        cfg = load_config()
        model_cfg = cfg.get("model_configs", {}).get(model_name, {})
        result = dict(DEFAULT_MODEL_CONFIG)
        for key in DEFAULT_MODEL_CONFIG:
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
        for key, _, _ in MODEL_CONFIG_FIELDS:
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
        for key, _, field_type in MODEL_CONFIG_FIELDS:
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

    def _position_sidebar(self, event=None):
        if self._sidebar is None:
            return
        try:
            host_w = max(self.winfo_width(), 1)
            host_h = max(self.winfo_height(), 1)
            bar_w = self._get_current_target_width()
            x_pos = max(0, host_w - bar_w)
            self._sidebar.configure(width=bar_w, height=host_h)
            self._sidebar.place_configure(x=x_pos, y=0, width=bar_w, height=host_h)
        except Exception:
            pass

    def _open_sidebar(self, model):
        if self._sidebar is not None:
            self._close_sidebar(reopen_with=model)
            return

        full_name = model.get("name", "unknown")
        base_name, _, tag = full_name.partition(":")
        tag = tag or "latest"
        details = model.get("details", {}) or {}
        size_bytes = model.get("size", 0)
        modified_at = (model.get("modified_at", "") or "—")
        modified_label = modified_at[:19].replace("T", " ") if modified_at != "—" else "—"
        is_active = (full_name == self._active_model)
        is_running = full_name in self._running
        mem_bytes = self._running.get(full_name, 0)

        self.update_idletasks()
        host_w = max(self.winfo_width() or (self.DEFAULT_SIDEBAR_W + 400), 1)
        host_h = max(self.winfo_height() or 600, 1)
        bar_w = self._get_current_target_width()
        x_pos = max(0, host_w - bar_w)

        bar = ctk.CTkFrame(self, fg_color=BG, corner_radius=0, border_width=0, width=bar_w, height=host_h)
        bar.place(x=x_pos, y=0)
        bar.pack_propagate(False)
        self._sidebar = bar

        left_divider = ctk.CTkFrame(bar, fg_color=BORDER, width=1, corner_radius=0)
        left_divider.place(x=0, y=0, relheight=1.0)

        resize_handle = ctk.CTkFrame(bar, fg_color="transparent", width=8,
                                     cursor="sb_h_double_arrow")
        resize_handle.place(x=0, y=0, relheight=1.0)
        resize_handle.lift()

        drag_state = {"dragging": False, "start_x": 0, "start_w": bar_w}

        def _on_handle_enter(event):
            left_divider.configure(fg_color=CYAN)

        def _on_handle_leave(event):
            if not drag_state["dragging"]:
                left_divider.configure(fg_color=BORDER)

        def _on_drag_start(event):
            drag_state["dragging"] = True
            drag_state["start_x"] = event.x_root
            drag_state["start_w"] = self._get_current_target_width()
            left_divider.configure(fg_color=CYAN)

        def _on_drag_motion(event):
            if not drag_state["dragging"]:
                return
            dx = event.x_root - drag_state["start_x"]
            new_w = drag_state["start_w"] - dx
            host_w = max(self.winfo_width(), 1)
            max_allowed = min(self.MAX_SIDEBAR_W,
                              max(self.MIN_SIDEBAR_W, host_w - 40))
            clamped_w = int(max(self.MIN_SIDEBAR_W,
                                min(max_allowed, new_w)))
            self._user_sidebar_w = clamped_w
            ModelSidebarMixin._saved_sidebar_w = clamped_w
            self._position_sidebar()

        def _on_drag_end(event):
            drag_state["dragging"] = False
            left_divider.configure(fg_color=BORDER)

        resize_handle.bind("<Enter>", _on_handle_enter)
        resize_handle.bind("<Leave>", _on_handle_leave)
        resize_handle.bind("<ButtonPress-1>", _on_drag_start)
        resize_handle.bind("<B1-Motion>", _on_drag_motion)
        resize_handle.bind("<ButtonRelease-1>", _on_drag_end)

        if self._sidebar_configure_bind is not None:
            try:
                self.unbind("<Configure>", self._sidebar_configure_bind)
            except Exception:
                pass
        self._sidebar_configure_bind = self.bind("<Configure>", self._position_sidebar, add="+")
        self.after(0, self._position_sidebar)

        # ── Header ────────────────────────────────────────────────
        sticky_hdr = ctk.CTkFrame(bar, fg_color="transparent", corner_radius=0)
        sticky_hdr.pack(fill="x", padx=16, pady=(16, 0))

        top_row = ctk.CTkFrame(sticky_hdr, fg_color="transparent")
        top_row.pack(fill="x")
        top_row.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(top_row, text="⬡", font=("Segoe UI", 18), text_color=CYAN, width=24).grid(row=0, column=0, sticky="w", padx=(0, 6))

        display_name = base_name if len(base_name) <= 22 else base_name[:20] + "…"
        ctk.CTkLabel(top_row, text=display_name, font=("Segoe UI", 16, "bold"),
                     text_color="#f3f3f3", anchor="w").grid(row=0, column=1, sticky="w")

        ctk.CTkButton(top_row, text="✕", width=28, height=28, corner_radius=6,
                      fg_color="transparent", text_color=DIM, hover_color=CARD2,
                      command=self._close_sidebar).grid(row=0, column=2, sticky="e")

        status_row = ctk.CTkFrame(sticky_hdr, fg_color="transparent")
        status_row.pack(fill="x", pady=(6, 12), padx=(30, 0))

        ctk.CTkLabel(status_row, text=("● ACTIVE" if is_active else "○ IDLE"),
                     font=("Segoe UI", 10, "bold"), text_color=CYAN if is_active else DIM2,
                     anchor="w").pack(side="left")
        ctk.CTkLabel(status_row, text=("● RUNNING" if is_running else "○ IDLE"),
                     font=("Segoe UI", 10, "bold"), text_color=GREEN if is_running else DIM2,
                     anchor="w").pack(side="left", padx=(12, 0))
        ctk.CTkLabel(status_row, text=f"|  {tag}", font=("Segoe UI", 10),
                     text_color=DIM2, anchor="w").pack(side="left", padx=(12, 0))

        ctk.CTkFrame(sticky_hdr, fg_color=BORDER, height=1, corner_radius=0).pack(fill="x")

        # ── Main Scroll Area ──────────────────────────────────────
        scroll = ctk.CTkScrollableFrame(bar, fg_color="transparent", scrollbar_button_color=BORDER2)
        scroll.pack(fill="both", expand=True, padx=16, pady=(12, 16))

        # ── Section 1: Overview ───────────────────────────────────
        overview_section = self._add_section(scroll, "Model Overview", collapsed=False)
        overview_items = [
            ("Model Name", full_name),
            ("Version Tag", tag),
            ("Quantization", details.get("quantization_level") or "—"),
            ("File Size", self._fmt_size(size_bytes)),
            ("Family", details.get("family") or "—"),
            ("Format", details.get("format") or "—"),
            ("Parameters", details.get("parameter_size") or "—"),
            ("Modified", modified_label),
        ]
        
        for lbl_text, val_text in overview_items:
            row = ctk.CTkFrame(overview_section, fg_color="transparent")
            row.pack(fill="x", pady=2)
            row.grid_columnconfigure(1, weight=1)
            
            ctk.CTkLabel(row, text=lbl_text, font=("Segoe UI", 11), text_color=DIM,
                         anchor="w", width=120).grid(row=0, column=0, sticky="w")
            
            val_str = str(val_text)
            max_len = 26
            display_val = val_str if len(val_str) <= max_len else val_str[:23] + "…"
            
            val_lbl = ctk.CTkLabel(row, text=display_val, font=("Segoe UI", 11, "bold"),
                                   text_color="#f3f3f3", anchor="w")
            val_lbl.grid(row=0, column=1, sticky="w")
            
            if len(val_str) > max_len:
                self._add_tooltip(val_lbl, val_str)

        # ── Section 2: Configuration Settings ─────────────────────
        self._sidebar_vars.clear()
        self._raw_editor = None
        config_values = self._load_model_config(full_name)
        settings = self._add_section(scroll, "Configuration Settings", "Per-model execution and sampling parameters", collapsed=False)

        for idx, (group_title, fields) in enumerate(CONFIG_GROUPS):
            if idx > 0:
                ctk.CTkFrame(settings, fg_color=BORDER, height=1, corner_radius=0).pack(fill="x", pady=(10, 8))

            grp_hdr = ctk.CTkFrame(settings, fg_color="transparent")
            grp_hdr.pack(fill="x", pady=(2, 4))
            ctk.CTkLabel(grp_hdr, text=group_title.upper(), font=("Segoe UI", 10, "bold"),
                         text_color=CYAN, anchor="w").pack(side="left")

            for key, label, field_type in fields:
                self._add_config_field(settings, key, label, field_type)

        self._set_sidebar_config_values(config_values)

        control_row = ctk.CTkFrame(settings, fg_color="transparent")
        control_row.pack(fill="x", pady=(14, 2))
        control_row.grid_columnconfigure((0, 1), weight=1, uniform="ctrl")

        ctk.CTkButton(control_row, text="Save Settings", height=36,
                      font=("Segoe UI", 11, "bold"), corner_radius=8,
                      fg_color=CYAN, text_color="#000", hover_color="#00ccd4",
                      command=lambda: self._save_sidebar_config(full_name)).grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
                      
        ctk.CTkButton(control_row, text="Reload Config", height=32,
                      font=("Segoe UI", 11), corner_radius=8,
                      fg_color=CARD2, text_color=CYAN, hover_color=BORDER,
                      command=lambda: self._set_sidebar_config_values(self._load_model_config(full_name))).grid(row=1, column=0, sticky="ew", padx=(0, 4))
                      
        ctk.CTkButton(control_row, text="Reset Defaults", height=32,
                      font=("Segoe UI", 11), corner_radius=8,
                      fg_color="transparent", text_color=CYAN,
                      border_width=1, border_color=BORDER, hover_color=CARD2,
                      command=lambda: self._reset_sidebar_config(full_name)).grid(row=1, column=1, sticky="ew", padx=(4, 0))

        # ── Section 3: Raw JSON Editor ─────────────────────────────
        raw_card = self._add_section(scroll, "Raw Modelfile Editor", "Edit raw JSON structure", collapsed=True)
        
        self._raw_editor = ctk.CTkTextbox(raw_card, height=140, font=("Segoe UI", 11),
                                         fg_color=BG, text_color=CYAN,
                                         border_color=BORDER, border_width=1,
                                         corner_radius=8)
        self._raw_editor.pack(fill="both", expand=True, pady=(2, 8))
        self._raw_editor.insert("1.0", self._format_raw_config(config_values))

        ctk.CTkButton(raw_card, text="Save Raw JSON", height=34,
                      font=("Segoe UI", 11, "bold"), corner_radius=8,
                      fg_color=CYAN, text_color="#000", hover_color="#00ccd4",
                      command=lambda: self._save_raw_sidebar_config(full_name)).pack(fill="x")

        # ── Section 4: Runtime Status ─────────────────────────────
        runtime = self._add_section(scroll, "Runtime & Status", collapsed=False)
        self._add_detail_row(runtime, "Installation", "Ollama Local")
        self._add_detail_row(runtime, "Active Model", "Yes" if is_active else "No")
        self._add_detail_row(runtime, "Runtime State", "Running" if is_running else "Idle")
        self._add_detail_row(runtime, "VRAM Footprint", self._fmt_size(mem_bytes) if is_running else "—")

        action_row = ctk.CTkFrame(scroll, fg_color="transparent")
        action_row.pack(fill="x", pady=(0, 12))
        ctk.CTkButton(
            action_row, text=("● Active Model" if is_active else "▶ Set as Active Model"),
            height=38, font=("Segoe UI", 11, "bold"), corner_radius=8,
            fg_color=(CARD2 if is_active else CYAN),
            text_color=(CYAN if is_active else "#00161a"),
            state=("disabled" if is_active else "normal"),
            command=lambda n=full_name: (self._select_model(n), self._close_sidebar())
        ).pack(fill="x")

        status_lbl = ctk.CTkLabel(scroll, text="", font=("Segoe UI", 11), text_color=RED)

        # ── Section 5: Management Actions ─────────────────────────
        mgmt = self._add_section(scroll, "Management & Backup", collapsed=True)
        
        ctk.CTkButton(mgmt, text="⟳ Refresh Info", height=32, corner_radius=8,
                      fg_color=CARD2, text_color="#f3f3f3", hover_color=BORDER,
                      command=self._refresh).pack(fill="x", pady=(2, 6))

        ctk.CTkButton(mgmt, text="⧉ Duplicate Config", height=32, corner_radius=8,
                      fg_color=CARD2, text_color="#f3f3f3", hover_color=BORDER,
                      command=lambda n=full_name: self._duplicate_config(n)).pack(fill="x", pady=(0, 6))

        exp_row = ctk.CTkFrame(mgmt, fg_color="transparent")
        exp_row.pack(fill="x", pady=(0, 10))
        exp_row.grid_columnconfigure((0, 1), weight=1, uniform="exp")
        
        ctk.CTkButton(exp_row, text="Export JSON", height=32, corner_radius=8,
                      fg_color=CARD2, text_color="#f3f3f3", hover_color=BORDER,
                      command=lambda n=full_name: self._export_config(n)).grid(row=0, column=0, sticky="ew", padx=(0, 3))
                      
        ctk.CTkButton(exp_row, text="Import JSON", height=32, corner_radius=8,
                      fg_color=CARD2, text_color="#f3f3f3", hover_color=BORDER,
                      command=lambda n=full_name: self._import_config(n)).grid(row=0, column=1, sticky="ew", padx=(3, 0))

        def _delete():
            self._confirm_delete(full_name, status_lbl)

        ctk.CTkButton(mgmt, text="🗑 Delete Model", height=34, corner_radius=8,
                      font=("Segoe UI", 11, "bold"),
                      fg_color="transparent", text_color=RED, border_width=1,
                      border_color=RED, hover_color=CARD2, command=_delete).pack(fill="x")

        status_lbl.pack(fill="x", pady=(4, 0))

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
        host_w = self.winfo_width() or (self.DEFAULT_SIDEBAR_W + 400)
        target_w = self._get_current_target_width()
        start_x, end_x = host_w, host_w - target_w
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
            host_w = self.winfo_width() or (self.DEFAULT_SIDEBAR_W + 400)
            target_w = self._get_current_target_width()
            start_x, end_x = host_w - target_w, host_w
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

        ctk.CTkLabel(dlg, text="⚠ Delete Model?", font=("Segoe UI", 14, "bold"),
                     text_color=RED).pack(pady=(18, 6))
        ctk.CTkLabel(dlg, text=f"'{name}' will be permanently removed from Ollama.\nThis action cannot be undone.",
                     font=("Segoe UI", 11), text_color=DIM, justify="center").pack(pady=(0, 14))

        btn_row = ctk.CTkFrame(dlg, fg_color="transparent")
        btn_row.pack(pady=6)

        def _confirmed():
            dlg.destroy()
            status_lbl.configure(text="Deleting…", text_color=ORANGE)
            threading.Thread(target=self._do_delete, args=(name, status_lbl), daemon=True).start()

        ctk.CTkButton(btn_row, text="Delete", width=120, fg_color=RED,
                      text_color="#fff", hover_color="#c62828",
                      command=_confirmed).pack(side="left", padx=8)
        ctk.CTkButton(btn_row, text="Cancel", width=120, fg_color="transparent",
                      border_width=1, border_color=BORDER, text_color=DIM,
                      hover_color=CARD2, command=dlg.destroy).pack(side="left", padx=8)

    def _duplicate_config(self, name):
        from tkinter import simpledialog
        new_name = simpledialog.askstring("Duplicate Configuration",
                                          f"New name for copy of '{name}' config:",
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
        path = filedialog.askopenfilename(title="Import Configuration", filetypes=[("JSON", "*.json")])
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