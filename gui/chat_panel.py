"""
chat_panel.py — Chat message rendering, welcome screen, and input handling

Redesign notes (Part 7):
- When a chat is empty, a welcome screen replaces the blank canvas:
  a time-of-day greeting, quick-action chips, suggested prompts, and
  a short list of recent chats to jump back into.
- Bubbles now have visibly distinct styles per role (user / assistant
  / system) instead of one shared look, and hovering a bubble reveals
  an action row (copy, edit, regenerate, speak, delete) scoped to
  what makes sense for that role.
- Streaming (console_write / console_write_finish) already delivers
  tokens incrementally as they arrive from the model; a soft blinking
  caret is now shown at the end of the streaming bubble so partial
  output reads as "typing" rather than a static half-sentence.
"""

import math
import time
import tkinter as tk
import customtkinter as ctk

from design_tokens import (
    BG, SURFACE, SURFACE_2, SURFACE_3, BORDER, CYAN, GREEN, ORANGE, RED,
    TEXT_HI, TEXT_MED, TEXT_LOW, USER_BUBBLE, font, SP_XS, SP_SM, SP_MD, SP_LG,
    R_LG, R_MD
)

MAX_CONTENT_WIDTH = 820   # cap so lines don't get absurdly long on ultrawide
MIN_CONTENT_WIDTH = 320

SUGGESTED_PROMPTS = [
    ("💡", "Brainstorm ideas",   "Help me brainstorm ideas for "),
    ("📝", "Summarize text",     "Summarize the following: "),
    ("💻", "Write code",         "Write code that "),
    ("🧭", "Explain something",  "Explain how "),
]

QUICK_ACTIONS = [
    ("＋", "New chat"),
    ("🎙", "Voice mode"),
    ("⬡", "Models"),
]


def _greeting():
    h = time.localtime().tm_hour
    if h < 5:   return "Still up?"
    if h < 12:  return "Good morning"
    if h < 18:  return "Good afternoon"
    return "Good evening"


class ChatPanel(ctk.CTkFrame):
    """Handles the welcome screen, chat bubble rendering, and input box."""

    def __init__(self, parent, on_submit_callback,
                 on_new_chat=None, on_voice_mode=None, on_open_models=None,
                 get_recent_chats=None, on_open_chat=None,
                 on_copy=None, on_edit=None, on_regenerate=None,
                 on_speak=None, on_delete=None,
                 on_attach=None, on_image=None, on_voice_input=None,
                 **kwargs):
        super().__init__(parent, fg_color=BG, corner_radius=0, **kwargs)
        self.on_submit = on_submit_callback
        self.on_new_chat = on_new_chat
        self.on_voice_mode = on_voice_mode
        self.on_open_models = on_open_models
        self.get_recent_chats = get_recent_chats
        self.on_open_chat = on_open_chat
        self.on_copy = on_copy
        self.on_edit = on_edit
        self.on_regenerate = on_regenerate
        self.on_speak = on_speak
        self.on_delete = on_delete
        self.on_attach = on_attach
        self.on_image = on_image
        self.on_voice_input = on_voice_input

        self._bubbles = []          # list of dicts: {role, text, textbox, outer, ...}
        self._bubble_texts = []
        self._last_user_text = ""
        self._streaming_buf = ""
        self._streaming_started = False
        self._stream_bubble = None
        self._stream_cursor_on = False
        self._stream_cursor_job = None
        self._is_thinking = False
        self._dot_count = 0
        self._after_dots = None
        self._showing_welcome = True

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._build()

    def _build(self):
        # ── Stacked host: welcome screen OR message canvas ─────
        host = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        host.grid(row=0, column=0, sticky="nsew")
        host.grid_rowconfigure(0, weight=1)
        host.grid_columnconfigure(0, weight=1)

        self._build_welcome(host)
        self._build_message_canvas(host)

        self._thinking_frame = ctk.CTkFrame(self, fg_color=BG, height=24)
        self._thinking_frame.grid(row=1, column=0, sticky="ew", padx=SP_LG)
        self._thinking_frame.grid_propagate(False)
        self._thinking_lbl = ctk.CTkLabel(
            self._thinking_frame, text="",
            font=font(10), text_color=TEXT_LOW, anchor="w")
        self._thinking_lbl.pack(side="left", pady=2)

        self._build_input_area()

        self._show_welcome()

    # ── Welcome screen ──────────────────────────────────────

    def _build_welcome(self, host):
        self._welcome = ctk.CTkScrollableFrame(host, fg_color=BG,
                                               scrollbar_button_color=BORDER)
        self._welcome.grid(row=0, column=0, sticky="nsew")
        self._welcome.grid_columnconfigure(0, weight=1)

        wrap = ctk.CTkFrame(self._welcome, fg_color="transparent")
        wrap.pack(fill="x", expand=True, padx=SP_LG, pady=(SP_LG * 3, SP_LG))

        self._greeting_lbl = ctk.CTkLabel(
            wrap, text=f"{_greeting()}.", font=font(26, "bold"), text_color=TEXT_HI)
        self._greeting_lbl.pack(anchor="center", pady=(0, SP_XS))
        ctk.CTkLabel(wrap, text="What can I help you with today?",
                     font=font(13), text_color=TEXT_MED).pack(anchor="center", pady=(0, SP_LG * 2))

        # Quick actions
        qa_row = ctk.CTkFrame(wrap, fg_color="transparent")
        qa_row.pack(anchor="center", pady=(0, SP_LG))
        actions = [
            (QUICK_ACTIONS[0][0], QUICK_ACTIONS[0][1], self._quick_new_chat),
            (QUICK_ACTIONS[1][0], QUICK_ACTIONS[1][1], self._quick_voice),
            (QUICK_ACTIONS[2][0], QUICK_ACTIONS[2][1], self._quick_models),
        ]
        for icon, label, cmd in actions:
            ctk.CTkButton(
                qa_row, text=f"{icon}  {label}", height=36,
                font=font(12, "bold"), corner_radius=R_MD,
                fg_color=SURFACE_2, hover_color=SURFACE_3, text_color=TEXT_HI,
                border_width=1, border_color=BORDER,
                command=cmd).pack(side="left", padx=(0, SP_SM))

        # Suggested prompts
        ctk.CTkLabel(wrap, text="Suggested prompts", font=font(11, "bold"),
                     text_color=TEXT_LOW, anchor="w").pack(fill="x", pady=(SP_MD, SP_SM))
        prompt_grid = ctk.CTkFrame(wrap, fg_color="transparent")
        prompt_grid.pack(fill="x")
        prompt_grid.grid_columnconfigure((0, 1), weight=1)
        for i, (icon, label, seed) in enumerate(SUGGESTED_PROMPTS):
            card = ctk.CTkFrame(prompt_grid, fg_color=SURFACE_2, corner_radius=R_MD,
                                border_width=1, border_color=BORDER, cursor="hand2")
            card.grid(row=i // 2, column=i % 2, sticky="ew", padx=(0 if i % 2 == 0 else SP_SM, SP_SM if i % 2 == 0 else 0),
                      pady=(0, SP_SM))
            inner = ctk.CTkFrame(card, fg_color="transparent")
            inner.pack(fill="x", padx=SP_MD, pady=SP_SM)
            ctk.CTkLabel(inner, text=icon, font=font(16)).pack(side="left", padx=(0, SP_SM))
            ctk.CTkLabel(inner, text=label, font=font(12, "bold"),
                         text_color=TEXT_HI, anchor="w").pack(side="left", fill="x", expand=True)
            for w in [card, inner] + inner.winfo_children():
                w.bind("<Button-1>", lambda e, s=seed: self._use_suggestion(s))
                try: w.configure(cursor="hand2")
                except Exception: pass
                w.bind("<Enter>", lambda e, c=card: c.configure(fg_color=SURFACE_3))
                w.bind("<Leave>", lambda e, c=card: c.configure(fg_color=SURFACE_2))

        # Recent chats
        self._recent_label = ctk.CTkLabel(wrap, text="Recent chats", font=font(11, "bold"),
                                          text_color=TEXT_LOW, anchor="w")
        self._recent_label.pack(fill="x", pady=(SP_LG, SP_SM))
        self._recent_list = ctk.CTkFrame(wrap, fg_color="transparent")
        self._recent_list.pack(fill="x")
        self._refresh_recent_chats()

    def _refresh_recent_chats(self):
        for w in self._recent_list.winfo_children():
            w.destroy()
        chats = self.get_recent_chats() if self.get_recent_chats else []
        chats = [c for c in chats if c.get("messages")][:5]
        if not chats:
            self._recent_label.pack_forget()
            self._recent_list.pack_forget()
            return
        self._recent_label.pack(fill="x", pady=(SP_LG, SP_SM))
        self._recent_list.pack(fill="x")
        for chat in chats:
            title = chat.get("title") or "New chat"
            row = ctk.CTkFrame(self._recent_list, fg_color=SURFACE_2, corner_radius=R_MD,
                               border_width=1, border_color=BORDER, cursor="hand2", height=40)
            row.pack(fill="x", pady=(0, SP_XS))
            row.pack_propagate(False)
            ctk.CTkLabel(row, text=f"💬  {title[:60]}", font=font(11), text_color=TEXT_MED,
                        anchor="w").pack(fill="both", expand=True, padx=SP_MD)
            cid = chat.get("id")
            for w in [row] + row.winfo_children():
                w.bind("<Button-1>", lambda e, c=cid: self.on_open_chat and self.on_open_chat(c))
                try: w.configure(cursor="hand2")
                except Exception: pass
                w.bind("<Enter>", lambda e, r=row: r.configure(fg_color=SURFACE_3))
                w.bind("<Leave>", lambda e, r=row: r.configure(fg_color=SURFACE_2))

    def _quick_new_chat(self):
        if self.on_new_chat: self.on_new_chat()

    def _quick_voice(self):
        if self.on_voice_mode: self.on_voice_mode()

    def _quick_models(self):
        if self.on_open_models: self.on_open_models()

    def _use_suggestion(self, seed_text):
        self._input_box.delete("1.0", "end")
        self._input_box.insert("1.0", seed_text)
        self._input_box.focus_set()
        self._input_box.mark_set("insert", "end")

    def _show_welcome(self):
        self._showing_welcome = True
        self._refresh_recent_chats()
        self._greeting_lbl.configure(text=f"{_greeting()}.")
        self._welcome.grid(row=0, column=0, sticky="nsew")
        self._msg_outer.grid_remove()

    def _show_messages(self):
        if not self._showing_welcome:
            return
        self._showing_welcome = False
        self._welcome.grid_remove()
        self._msg_outer.grid(row=0, column=0, sticky="nsew")

    # ── Message canvas ───────────────────────────────────────

    def _build_message_canvas(self, host):
        self._msg_outer = ctk.CTkFrame(host, fg_color=BG, corner_radius=0)
        self._msg_outer.grid(row=0, column=0, sticky="nsew")
        self._msg_outer.grid_rowconfigure(0, weight=1)
        self._msg_outer.grid_columnconfigure(0, weight=1)
        self._msg_outer.grid_remove()

        self._msg_canvas = tk.Canvas(self._msg_outer, bg=BG, highlightthickness=0, bd=0)
        self._msg_vsb = tk.Scrollbar(self._msg_outer, orient="vertical",
                                     command=self._msg_canvas.yview)
        self._msg_canvas.configure(yscrollcommand=self._msg_vsb.set)
        self._msg_canvas.grid(row=0, column=0, sticky="nsew")
        self._msg_vsb.grid(row=0, column=1, sticky="ns")

        self._bubble_frame = ctk.CTkFrame(self._msg_canvas, fg_color=BG, corner_radius=0)
        self._bubble_win = self._msg_canvas.create_window(
            (0, 0), window=self._bubble_frame, anchor="nw")
        self._bubble_frame.bind("<Configure>", self._on_bubble_configure)
        self._msg_canvas.bind("<Configure>", self._on_canvas_configure)
        self._msg_canvas.bind("<MouseWheel>",
                              lambda e: self._msg_canvas.yview_scroll(-1*(e.delta//120), "units"))

    def _build_input_area(self):
        """
        Rebuilt: the old version froze a parent frame's height with
        pack_propagate(False) and fought it on every keystroke via a
        window-wide <Configure> handler — that's what collapsed the
        box while typing. This version lets the container size itself
        naturally (no frozen height, no debounced window-resize
        binding) and uses plain-text glyphs instead of emoji, since
        emoji glyphs can silently fail to render depending on the
        system's installed font set (which is why icons were blank).
        """
        input_outer = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        input_outer.grid(row=2, column=0, sticky="ew")
        input_outer.grid_columnconfigure(0, weight=1)

        inp_center = ctk.CTkFrame(input_outer, fg_color="transparent")
        inp_center.pack(fill="x", padx=SP_LG, pady=(SP_MD, SP_LG))

        self._inp_container = ctk.CTkFrame(
            inp_center, fg_color=SURFACE_2, corner_radius=R_LG,
            border_width=1, border_color=BORDER)
        self._inp_container.pack(fill="x")
        self._inp_container.grid_columnconfigure(2, weight=1)
        inp_container = self._inp_container

        # ── Left: attachment button ──────────────────────────
        self._attach_btn = ctk.CTkButton(
            inp_container, text="+", width=32, height=32, font=font(16, "bold"),
            corner_radius=R_MD, fg_color="transparent", hover_color=SURFACE_3,
            text_color=TEXT_MED, command=self._on_attach_click)
        self._attach_btn.grid(row=0, column=0, padx=(SP_SM, 0), pady=SP_SM, sticky="w")

        ctk.CTkFrame(inp_container, fg_color=BORDER, width=1
                     ).grid(row=0, column=1, sticky="ns", pady=SP_SM, padx=(SP_SM, 0))

        # ── Center: growing text input ───────────────────────
        self._input_box = ctk.CTkTextbox(
            inp_container, font=font(13),
            border_width=0,
            fg_color="transparent", text_color=TEXT_HI,
            wrap="word", height=36, corner_radius=14,
            scrollbar_button_color=BORDER, activate_scrollbars=False)
        self._input_box.grid(row=0, column=2, sticky="ew", padx=SP_MD, pady=11)
        self._input_box.bind("<Return>", self._on_return)
        self._input_box.bind("<KeyRelease>", self._resize_input)
        self._input_box.bind("<Shift-Return>", lambda e: None)

        # ── Right: voice + send ──────────────────────────────
        right_cluster = ctk.CTkFrame(inp_container, fg_color="transparent")
        right_cluster.grid(row=0, column=3, padx=(0, SP_SM), pady=SP_SM, sticky="e")

        self._voice_btn = ctk.CTkButton(
            right_cluster, text="Mic", width=44, height=32, font=font(11),
            corner_radius=R_MD, fg_color="transparent", hover_color=SURFACE_3,
            text_color=TEXT_MED, command=self._on_voice_click)
        self._voice_btn.pack(side="left", padx=(0, SP_SM))

        self._send_btn = ctk.CTkButton(
            right_cluster, text="Send",
            font=font(12, "bold"),
            width=56, height=36, corner_radius=10,
            fg_color=CYAN, text_color="#00161a",
            hover_color="#00c4d1",
            command=self._submit)
        self._send_btn.pack(side="left")

        self._attach_hint = ctk.CTkLabel(
            input_outer, text="Enter to send · Shift+Enter for new line",
            font=font(9), text_color=TEXT_LOW)
        self._attach_hint.pack(pady=(SP_SM, 0))

    # ── Attachment / image / voice controls ─────────────────

    def _on_attach_click(self):
        if self.on_attach:
            self.on_attach()
            return
        from tkinter import filedialog
        path = filedialog.askopenfilename(
            title="Attach file or image",
            filetypes=[("All supported", "*.*"),
                       ("Images", "*.png *.jpg *.jpeg *.gif *.webp")])
        if path:
            self._note_attachment(path)

    def _note_attachment(self, path):
        import os
        name = os.path.basename(path)
        self._attach_hint.configure(text=f"📎  {name}", text_color=CYAN)
        self.after(3000, lambda: self._attach_hint.configure(
            text="Enter to send · Shift+Enter for new line", text_color=TEXT_LOW))

    def _on_voice_click(self):
        if self.on_voice_input:
            self.on_voice_input()

    # ── Canvas handlers ───────────────────────────────────

    def _on_bubble_configure(self, event=None):
        self._msg_canvas.configure(scrollregion=self._msg_canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        self._msg_canvas.itemconfig(self._bubble_win, width=event.width)
        for b in self._bubbles:
            try:
                self._auto_height(b["textbox"], b["text"])
            except Exception:
                pass

    # ── Input handling ────────────────────────────────────

    def _on_return(self, event):
        if event.state & 0x1:
            return
        self._submit()
        return "break"

    def _resize_input(self, event=None):
        self._input_box.update_idletasks()
        try:
            n_lines = int(self._input_box._textbox.count("1.0", "end", "displaylines")[0])
        except Exception:
            n_lines = self._input_box.get("1.0", "end-1c").count("\n") + 1
        box_h = max(36, min(n_lines * 22 + 4, 140))
        if getattr(self, "_last_box_h", None) == box_h:
            return
        self._last_box_h = box_h
        self._input_box.configure(height=box_h)

    def _submit(self):
        text = self._input_box.get("1.0", "end-1c").strip()
        if not text:
            return
        self._input_box.delete("1.0", "end")
        self._resize_input()
        self._last_user_text = text
        self.on_submit(text)

    # ── Bubble rendering ──────────────────────────────────

    # Role-specific visual styles
    _ROLE_STYLE = {
        "user":      dict(bg=USER_BUBBLE, text=TEXT_HI,  align="right"),
        "assistant": dict(bg=SURFACE_2,   text="#dfe8ea", align="left"),
        "system":    dict(bg=None,        text=TEXT_LOW,  align="center"),
    }

    def _add_bubble(self, role, text):
        self._show_messages()
        is_user = (role == "user")
        is_system = (role == "system")

        outer = ctk.CTkFrame(self._bubble_frame, fg_color="transparent", corner_radius=0)
        outer.pack(fill="x", padx=0, pady=(3, 0))

        if is_system:
            lbl = ctk.CTkLabel(outer, text=text,
                               font=font(10), text_color=TEXT_LOW,
                               fg_color=SURFACE_2, corner_radius=R_MD,
                               anchor="center", wraplength=600)
            lbl.pack(pady=6, ipady=3, ipadx=8)
            self._scroll_to_bottom()
            return {"role": role, "text": text, "textbox": lbl, "outer": outer}

        row = ctk.CTkFrame(outer, fg_color="transparent", width=MAX_CONTENT_WIDTH)
        row.pack(anchor=("e" if is_user else "w"), padx=SP_LG, pady=(2, 6))
        row.pack_propagate(False)

        def _sync_row_width(event, r=row, o=outer):
            avail = o.winfo_width()
            target = max(MIN_CONTENT_WIDTH, min(MAX_CONTENT_WIDTH, int(avail * 0.68)))
            r.configure(width=target)
        outer.bind("<Configure>", _sync_row_width)

        style = self._ROLE_STYLE[role]

        if is_user:
            bubble_wrap = ctk.CTkFrame(row, fg_color="transparent")
            bubble_wrap.pack(fill="both", expand=True)
            bubble = ctk.CTkTextbox(
                bubble_wrap, font=font(13),
                fg_color=style["bg"], text_color=style["text"],
                border_width=0, corner_radius=R_LG,
                wrap="word", height=40, state="normal",
                activate_scrollbars=False)
            bubble.pack(fill="both", expand=True)
            bubble.bind("<Configure>", lambda e, b=bubble, t=text: self._auto_height(b, t))
            actions_row = self._make_actions_row(bubble_wrap, role, text, anchor="e")
        else:
            ai_row = ctk.CTkFrame(row, fg_color="transparent")
            ai_row.pack(fill="both", expand=True)
            ai_row.grid_columnconfigure(1, weight=1)

            icon = ctk.CTkLabel(
                ai_row, text="◈",
                font=font(14, "bold"), text_color=CYAN,
                fg_color=SURFACE_2, corner_radius=14,
                width=30, height=30)
            icon.grid(row=0, column=0, padx=(0, SP_MD), sticky="n", pady=(4, 0))

            bubble_wrap = ctk.CTkFrame(ai_row, fg_color="transparent")
            bubble_wrap.grid(row=0, column=1, sticky="ew")
            bubble = ctk.CTkTextbox(
                bubble_wrap, font=font(13),
                fg_color=style["bg"], text_color=style["text"],
                border_width=0, corner_radius=R_MD,
                wrap="word", height=40, state="normal",
                activate_scrollbars=False)
            bubble.pack(fill="both", expand=True, padx=(0, 4), pady=(0, 2), ipadx=2)
            bubble.bind("<Configure>", lambda e, b=bubble, t=text: self._auto_height(b, t))
            actions_row = self._make_actions_row(bubble_wrap, role, text, anchor="w")

        if text:
            try:
                bubble._textbox.insert("1.0", text)
            except Exception:
                try: bubble.insert("1.0", text)
                except Exception: pass
        self._auto_height(bubble, text)
        try:
            bubble._textbox.configure(state="disabled")
        except Exception:
            try: bubble.configure(state="disabled")
            except Exception: pass
        self.after(50, lambda b=bubble, t=text: self._auto_height(b, t))

        entry = {"role": role, "text": text, "textbox": bubble, "outer": outer,
                 "actions_row": actions_row}
        self._bubbles.append(entry)
        self._bubble_texts.append((bubble, text))

        # Hover reveal for the action row
        def _show_actions(e=None): actions_row.pack(fill="x", pady=(2, 0),
                                                      anchor=("e" if is_user else "w"))
        def _hide_actions(e=None): actions_row.pack_forget()
        for w in [row, bubble_wrap, bubble]:
            w.bind("<Enter>", _show_actions)
            w.bind("<Leave>", _hide_actions)

        self._scroll_to_bottom()
        return entry

    def _make_actions_row(self, parent, role, text, anchor="w"):
        """Builds (but does not pack) the hover action row for a bubble."""
        actions = ctk.CTkFrame(parent, fg_color="transparent")

        def _mk(icon, tip, cmd):
            b = ctk.CTkButton(
                actions, text=icon, width=26, height=22, font=font(11),
                fg_color="transparent", hover_color=SURFACE_3,
                text_color=TEXT_LOW, corner_radius=R_MD // 2,
                command=cmd)
            b.pack(side="left", padx=(0, 2))
            return b

        entry_ref = {"text": text}

        def _copy():
            t = entry_ref["text"]
            if self.on_copy:
                self.on_copy(t)
            else:
                try:
                    self.clipboard_clear()
                    self.clipboard_append(t)
                except Exception:
                    pass

        _mk("⧉", "Copy", _copy)

        if role == "user":
            def _edit():
                if self.on_edit:
                    self.on_edit(entry_ref["text"])
                self._input_box.delete("1.0", "end")
                self._input_box.insert("1.0", entry_ref["text"])
                self._input_box.focus_set()
            _mk("✎", "Edit", _edit)

        if role == "assistant":
            def _regen():
                seed = self.on_regenerate and self.on_regenerate() or self._last_user_text
                if seed:
                    self.on_submit(seed)
            _mk("↻", "Regenerate", _regen)

            def _speak():
                if self.on_speak:
                    self.on_speak(entry_ref["text"])
            _mk("🔊", "Speak", _speak)

        def _delete():
            if self.on_delete:
                self.on_delete(entry_ref)
            self._remove_bubble(entry_ref)
        _mk("🗑", "Delete", _delete)

        actions._entry_ref = entry_ref
        return actions

    def _remove_bubble(self, entry_ref):
        for b in list(self._bubbles):
            if b["textbox"] is entry_ref.get("textbox") or b["text"] == entry_ref.get("text"):
                try: b["outer"].destroy()
                except Exception: pass
                if b in self._bubbles: self._bubbles.remove(b)
                break
        if not self._bubbles:
            self._show_welcome()

    def _auto_height(self, bubble, text):
        if not text:
            return
        # Use the underlying tk.Text widget for state toggling if available
        current_state = None
        try:
            current_state = bubble._textbox.cget("state")
            if current_state == "disabled":
                bubble._textbox.configure(state="normal")
        except Exception:
            try:
                current_state = bubble.cget("state")
                if current_state == "disabled":
                    bubble.configure(state="normal")
            except Exception:
                current_state = None
        try:
            bubble.update_idletasks()
            try:
                n_lines = int(bubble._textbox.count("1.0", "end", "displaylines")[0])
            except Exception:
                lines = text.count("\n") + 1
                try:
                    w = bubble.winfo_width() or 400
                    wrap_w = max(200, w - 24)
                    chars_p_ln = max(1, wrap_w // 8)
                    n_lines = sum(max(1, math.ceil(len(l) / chars_p_ln)) for l in text.split("\n"))
                    n_lines = max(lines, n_lines)
                except Exception:
                    n_lines = lines
            new_h = max(40, n_lines * 20 + 20)
            bubble.configure(height=new_h)
        finally:
            try:
                if current_state == "disabled":
                    bubble._textbox.configure(state="disabled")
            except Exception:
                try:
                    if current_state == "disabled":
                        bubble.configure(state="disabled")
                except Exception:
                    pass

    def _update_bubble(self, bubble, text):
        try:
            bubble._textbox.configure(state="normal")
            bubble._textbox.delete("1.0", "end")
            bubble._textbox.insert("1.0", text)
            bubble._textbox.configure(state="disabled")
        except Exception:
            try:
                bubble.configure(state="normal")
            except Exception:
                pass
            try:
                bubble.delete("1.0", "end")
                bubble.insert("1.0", text)
            except Exception:
                pass
            try:
                bubble.configure(state="disabled")
            except Exception:
                pass
        self._auto_height(bubble, text)
        self._scroll_to_bottom()

    def _scroll_to_bottom(self):
        self.after(20, lambda: self._msg_canvas.yview_moveto(1.0))

    # ── Public API ────────────────────────────────────────

    def clear_bubbles(self):
        for w in self._bubble_frame.winfo_children():
            w.destroy()
        self._bubbles = []
        self._bubble_texts = []
        self._show_welcome()

    def add_message(self, role, text):
        self.after(0, lambda: self._add_bubble(role, text))

    def console_write(self, text):
        if not self._streaming_started:
            entry = self._add_bubble("assistant", "")
            self._stream_bubble = entry["textbox"]
            self._stream_entry = entry
            self._streaming_buf = ""
            self._pending_chars = []
            self._typewriter_running = False
            self._streaming_started = True
            self._start_stream_cursor()
        # queue characters for typewriter effect
        self._pending_chars.extend(list(text))
        if not self._typewriter_running:
            self._typewriter_running = True
            self._type_next_char()

    def console_write_finish(self):
        if self._streaming_started:
            if getattr(self, "_pending_chars", None):
                self._streaming_buf += "".join(self._pending_chars)
                self._pending_chars = []
                self._update_bubble(self._stream_bubble, self._streaming_buf)
            self._streaming_buf = ""
            self._streaming_started = False
            self._typewriter_running = False
            self._stop_stream_cursor()

    def _type_next_char(self):
        if not self._streaming_started:
            self._typewriter_running = False
            return
        if getattr(self, "_pending_chars", None):
            self._streaming_buf += self._pending_chars.pop(0)
            self._update_bubble(self._stream_bubble, self._streaming_buf)
            if hasattr(self, "_stream_entry"):
                self._stream_entry["text"] = self._streaming_buf
            # schedule next char (~80 chars/sec)
            self.after(12, self._type_next_char)
        else:
            self._typewriter_running = False

    def get_streaming_text(self):
        """Full text so far, including chars not yet 'typed' on screen."""
        return self._streaming_buf + "".join(getattr(self, "_pending_chars", []))

    def _start_stream_cursor(self):
        self._stream_cursor_on = True
        self._blink_cursor()

    def _blink_cursor(self):
        if not self._stream_cursor_on or not self._streaming_started:
            return
        # A soft blinking caret appended after the live text gives
        # streaming output a "typing" feel instead of static chunks.
        base = self._streaming_buf
        show_caret = (int(time.time() * 2) % 2 == 0)
        display = base + (" ▍" if show_caret else "")
        if self._stream_bubble:
            self._update_bubble(self._stream_bubble, display)
        self._stream_cursor_job = self.after(400, self._blink_cursor)

    def _stop_stream_cursor(self):
        self._stream_cursor_on = False
        if self._stream_cursor_job:
            try: self.after_cancel(self._stream_cursor_job)
            except Exception: pass
            self._stream_cursor_job = None
        # NOTE: do not re-render the bubble here. The caller
        # (console_write_finish) already writes the final text before
        # calling this; re-rendering with self._streaming_buf, which is
        # reset to "" right before this runs, would blank the bubble.

    def show_thinking(self, thinking):
        self._is_thinking = thinking
        if not thinking:
            self._thinking_lbl.configure(text="")
            if self._after_dots:
                self.after_cancel(self._after_dots)
                self._after_dots = None
        else:
            self._animate_dots()

    def _animate_dots(self):
        if not self._is_thinking:
            return
        self._dot_count = (self._dot_count + 1) % 4
        self._thinking_lbl.configure(
            text=f"  Thinking{'.' * self._dot_count}")
        self._after_dots = self.after(300, self._animate_dots)

    def refresh_welcome(self):
        """Call after chat list changes so the recent-chats section stays current."""
        if self._showing_welcome:
            self._refresh_recent_chats()