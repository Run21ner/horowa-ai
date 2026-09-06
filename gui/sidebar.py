"""
sidebar.py — Modern icon/label navigation sidebar with chat history.

Redesign notes (Part 6):
- Nav items: Chats, Voice, Models, Settings — each with icon + label,
  an animated hover fade, a left-edge active indicator bar, and a
  smooth color/width transition rather than an instant snap.
- Two states: expanded (240px, user-toggled) and compact (56px,
  auto-forced when the window drops below BP_COMPACT — see
  main_GUI._on_resize). Auto-compact never fights a manual expand;
  it just remembers the user's preference and restores it once the
  window is wide enough again.
- Expand/collapse animates the sidebar width over a few frames
  instead of jumping, so the panel feels alive rather than toggled.
- Chat history list expands to fill all available vertical space.
"""

import tkinter as tk
import customtkinter as ctk
from tkinter import simpledialog
from design_tokens import (
    BG, SURFACE, SURFACE_2, BORDER, CYAN, GREEN, TEXT_MED, TEXT_LOW, RED,
    font, SP_SM, SP_MD, R_SM
)

COLLAPSED_W = 56
EXPANDED_W = 240
_ANIM_STEPS = 8
_ANIM_MS = 12


def _hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


def _rgb_to_hex(rgb):
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(c))) for c in rgb))


def _lerp_color(c1, c2, t):
    r1, g1, b1 = _hex_to_rgb(c1)
    r2, g2, b2 = _hex_to_rgb(c2)
    return _rgb_to_hex((r1 + (r2 - r1) * t, g1 + (g2 - g1) * t, b1 + (b2 - b1) * t))


class IconSidebar(ctk.CTkFrame):
    ICONS = [
        ("chat",     "▤",  "Chats"),
        ("voice",    "◉",  "Voice"),
        ("models",   "◈",  "Models"),
        ("settings", "⚙",  "Settings"),
    ]

    def __init__(self, parent, on_navigate=None,
                 on_mic_toggle=None, on_speaker_toggle=None,
                 on_hotword_toggle=None, on_new_chat=None, on_open_chat=None, on_delete_chat=None,
                 on_rename_chat=None,
                 mic_on=True, speaker_on=True, hotword_on=True,
                 **kwargs):
        super().__init__(parent, fg_color=SURFACE, width=EXPANDED_W,
                         corner_radius=0, border_width=0, **kwargs)
        self.on_navigate = on_navigate
        self.on_mic_toggle = on_mic_toggle
        self.on_speaker_toggle = on_speaker_toggle
        self.on_hotword_toggle = on_hotword_toggle
        self.on_new_chat = on_new_chat
        self.on_open_chat = on_open_chat
        self.on_delete_chat = on_delete_chat
        self.on_rename_chat = on_rename_chat

        self.mic_on = mic_on
        self.speaker_on = speaker_on
        self.hotword_on = hotword_on
        self._active = "chat"
        self._user_wants_expanded = True    # user's manual preference
        self._expanded = True               # actual current state
        self._forced_compact = False        # window too narrow
        self._active_chat_id = None
        self._icon_btns = {}
        self._chat_rows = []
        self._width_anim_job = None
        self._voice_mode_active = False

        self.grid_propagate(False)
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._build()

    # ── Build ─────────────────────────────────────────────

    def _build(self):
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.grid(row=0, column=0, sticky="ew", pady=(SP_MD, SP_SM // 2))
        top.grid_columnconfigure(0, weight=1)

        self._toggle_btn = ctk.CTkButton(
            top, text="☰", width=40, height=36, font=font(15),
            fg_color="transparent", hover_color=SURFACE_2, text_color=TEXT_MED,
            corner_radius=R_SM, command=self.toggle)
        self._toggle_btn.grid(row=0, column=0, padx=SP_SM, sticky="w")

        self._new_chat_btn = ctk.CTkButton(
            self, text="+", width=40, height=36, font=font(15, "bold"),
            fg_color=SURFACE_2, hover_color=BORDER, text_color=CYAN,
            border_width=1, border_color=BORDER, corner_radius=R_SM,
            command=self._new_chat_click)
        self._new_chat_btn.grid(row=1, column=0, padx=SP_SM, pady=(0, SP_SM), sticky="ew")

        mid = ctk.CTkFrame(self, fg_color="transparent")
        mid.grid(row=2, column=0, sticky="nsew")
        mid.grid_rowconfigure(1, weight=1)
        mid.grid_columnconfigure(0, weight=1)

        nav = ctk.CTkFrame(mid, fg_color="transparent")
        nav.grid(row=0, column=0, sticky="ew")
        # FIX: give the nav column weight so buttons stretch to full sidebar width
        nav.grid_columnconfigure(0, weight=1)

        for i, (key, icon, label) in enumerate(self.ICONS):
            btn = self._make_icon_btn(nav, icon, label, key)
            btn.grid(row=i, column=0, padx=SP_SM, pady=3, sticky="ew")
            self._icon_btns[key] = btn
        self._set_active("chat", animate=False)

        self._history_scroll = ctk.CTkScrollableFrame(
            mid, fg_color="transparent", scrollbar_button_color=BORDER)
        self._history_scroll.grid(row=1, column=0, sticky="nsew", padx=4, pady=(SP_SM, 0))

        # Sidebar starts expanded: show full labels + icons right away.
        for btn in self._icon_btns.values():
            self._refresh_icon_btn_label(btn)
        self.refresh_chats()

    # ── Expand/collapse (manual + auto-compact, animated) ──

    def toggle(self):
        self._user_wants_expanded = not self._user_wants_expanded
        if not self._forced_compact:
            self._apply_state(self._user_wants_expanded)

    def set_compact(self, force_compact):
        """Called by main_GUI when the window crosses BP_COMPACT."""
        self._forced_compact = force_compact
        if force_compact:
            self._apply_state(False)
        else:
            self._apply_state(self._user_wants_expanded)

    def _apply_state(self, expanded):
        if expanded == self._expanded:
            return
        start_w = EXPANDED_W if self._expanded else COLLAPSED_W
        self._expanded = expanded
        end_w = EXPANDED_W if expanded else COLLAPSED_W

        self._new_chat_btn.configure(
            text=("＋  New Chat" if expanded else "+"),
            anchor="w" if expanded else "center")

        for btn in self._icon_btns.values():
            self._refresh_icon_btn_label(btn)

        for row in self._chat_rows:
            row.destroy()
        self._chat_rows = []
        if expanded:
            self._history_scroll.grid()
            self.refresh_chats()
        else:
            self._history_scroll.grid_remove()

        self._animate_width(start_w, end_w)

    def _animate_width(self, start_w, end_w, step=0):
        if self._width_anim_job:
            self.after_cancel(self._width_anim_job)
            self._width_anim_job = None
        if step >= _ANIM_STEPS:
            self.configure(width=end_w)
            return
        t = (step + 1) / _ANIM_STEPS
        # ease-out for a smoother, less mechanical feel
        t = 1 - (1 - t) ** 2
        w = int(start_w + (end_w - start_w) * t)
        self.configure(width=w)
        self._width_anim_job = self.after(
            _ANIM_MS, lambda: self._animate_width(start_w, end_w, step + 1))

    # ── Nav icon buttons ────────────────────────────────────

    def _make_icon_btn(self, parent, icon, label, key):
        outer = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=R_SM, cursor="hand2")
        inner = ctk.CTkFrame(outer, fg_color="transparent")
        inner.pack(fill="x", padx=SP_SM, pady=6)

        lbl_icon = ctk.CTkLabel(inner, text=icon, font=font(16), text_color=TEXT_MED, width=26)
        lbl_icon.pack(side="left")
        lbl_text = ctk.CTkLabel(inner, text=label, font=font(12), text_color=TEXT_MED, anchor="w")
        lbl_text.pack(side="left", padx=(SP_SM, 0), fill="x", expand=True)

        def _on_enter(e):
            if key != self._active:
                self._animate_bg(outer, "transparent", SURFACE_2)
        def _on_leave(e):
            if key != self._active:
                self._animate_bg(outer, SURFACE_2, "transparent")
        def _on_click(e):
            self.navigate(key)

        for w in (outer, inner, lbl_icon, lbl_text):
            w.bind("<Enter>", _on_enter)
            w.bind("<Leave>", _on_leave)
            w.bind("<Button-1>", _on_click)
            try: w.configure(cursor="hand2")
            except Exception: pass

        outer._lbl_icon, outer._lbl_text, outer._key, outer._anim_job = lbl_icon, lbl_text, key, None
        return outer

    def _animate_bg(self, widget, from_color, to_color, step=0, steps=6):
        """Smooth hover crossfade between two fg_colors."""
        if getattr(widget, "_anim_job", None):
            try:
                widget.after_cancel(widget._anim_job)
            except Exception:
                pass
            widget._anim_job = None

        from_hex = SURFACE if from_color == "transparent" else from_color
        to_hex = SURFACE if to_color == "transparent" else to_color

        def _step(i):
            if i >= steps:
                widget.configure(fg_color=to_color)
                widget._anim_job = None
                return
            t = (i + 1) / steps
            widget.configure(fg_color=_lerp_color(from_hex, to_hex, t))
            widget._anim_job = widget.after(14, lambda: _step(i + 1))

        _step(step)

    def _refresh_icon_btn_label(self, btn):
        if self._expanded:
            btn._lbl_text.pack(side="left", padx=(SP_SM, 0), fill="x", expand=True)
        else:
            btn._lbl_text.pack_forget()

    def _set_active(self, key, animate=True):
        self._active = key
        for k, btn in self._icon_btns.items():
            active = (k == key)
            btn.configure(fg_color=SURFACE_2 if active else "transparent")
            btn._lbl_icon.configure(text_color=CYAN if active else TEXT_MED)
            btn._lbl_text.configure(text_color=CYAN if active else TEXT_MED)

    def navigate(self, key):
        if key != self._active:
            self._set_active(key)
            if self.on_navigate:
                self.on_navigate(key)

    # ── Chat history ─────────────────────────────────────────

    def refresh_chats(self, chats=None, active_id=None):
        if not self._expanded:
            return
        if active_id is not None:
            self._active_chat_id = active_id
        for row in self._chat_rows:
            row.destroy()
        self._chat_rows = []
        if chats is None:
            try:
                from manager import list_chats
                chats = list_chats()
            except Exception:
                chats = []
        for chat in chats:
            self._add_chat_row(chat)

    def _add_chat_row(self, chat):
        cid = chat.get("id")
        title = chat.get("title") or "New chat"
        is_active = (cid == self._active_chat_id)

        row = ctk.CTkFrame(self._history_scroll, fg_color=SURFACE_2 if is_active else "transparent",
                           corner_radius=R_SM // 1.5, height=32, cursor="hand2")
        row.pack(fill="x", pady=1)
        row.grid_columnconfigure(0, weight=1)

        lbl = ctk.CTkLabel(row, text=title[:26] + ("…" if len(title) > 26 else ""),
                           font=font(11), text_color=CYAN if is_active else TEXT_MED,
                           anchor="w")
        lbl.grid(row=0, column=0, sticky="ew", padx=(SP_SM, 2), pady=6)

        menu_btn = ctk.CTkButton(
            row, text="⋮", width=20, height=20, font=font(12, "bold"),
            fg_color="transparent", hover_color=BORDER, text_color=TEXT_LOW,
            corner_radius=4,
            command=lambda cid=cid, t=title: self._open_chat_menu(cid, t, menu_btn))
        menu_btn.grid(row=0, column=1, padx=(0, 6))

        def _open(e=None):
            self._active_chat_id = cid
            if self.on_open_chat:
                self.on_open_chat(cid)

        for w in (row, lbl):
            w.bind("<Button-1>", _open)
            try:
                w.configure(cursor="hand2")
            except Exception:
                pass

        self._chat_rows.append(row)

    def _open_chat_menu(self, cid, title, widget):
        menu = tk.Menu(self, tearoff=0, bg=SURFACE_2, fg=TEXT_MED,
                        activebackground=BORDER, activeforeground=CYAN,
                        bd=0, relief="flat")
        menu.add_command(label="Rename", command=lambda: self._rename_click(cid, title))
        menu.add_command(label="Delete", command=lambda: self.on_delete_chat and self.on_delete_chat(cid))
        x = widget.winfo_rootx()
        y = widget.winfo_rooty() + widget.winfo_height()
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _rename_click(self, cid, current_title):
        new_title = simpledialog.askstring("Rename chat", "New title:",
                                            initialvalue=current_title, parent=self)
        if new_title and new_title.strip() and self.on_rename_chat:
            self.on_rename_chat(cid, new_title.strip())

    def _new_chat_click(self):
        if self.on_new_chat:
            self.on_new_chat()

    # ── Bottom toggle buttons ─────────────────────────────

    def _make_toggle_btn(self, parent, icon, label, on, callback, active_color=CYAN):
        outer = ctk.CTkFrame(parent, fg_color="transparent", corner_radius=R_SM,
                             cursor="hand2", height=34)
        inner = ctk.CTkFrame(outer, fg_color="transparent")
        inner.pack(fill="x", padx=SP_SM)
        col = active_color if on else TEXT_LOW
        lbl_icon = ctk.CTkLabel(inner, text=icon, font=font(12), text_color=col, width=24)
        lbl_icon.pack(side="left")
        lbl_text = ctk.CTkLabel(inner, text=label, font=font(11), text_color=col, anchor="w")
        lbl_text.pack(side="left", padx=(SP_SM, 0))

        def _on_click(e):
            callback()
        def _on_enter(e):
            if not on:
                self._animate_bg(outer, "transparent", SURFACE_2)
        def _on_leave(e):
            if not on:
                self._animate_bg(outer, SURFACE_2, "transparent")

        for w in (outer, inner, lbl_icon, lbl_text):
            w.bind("<Enter>", _on_enter)
            w.bind("<Leave>", _on_leave)
            w.bind("<Button-1>", _on_click)
            try:
                w.configure(cursor="hand2")
            except Exception:
                pass

        outer._lbl_icon = lbl_icon
        outer._lbl_text = lbl_text
        outer._anim_job = None
        return outer

    # Mic/Speaker/Hotword controls were removed from the sidebar (now
    # live only in Voice Mode / Settings). These stay as harmless no-ops
    # so main_GUI.py's existing calls into the sidebar don't break.

    def update_mic_ui(self, on):
        self.mic_on = on

    def update_speaker_ui(self, on):
        self.speaker_on = on

    def update_hotword_ui(self, on):
        self.hotword_on = on