"""
chat_panel.py — Chat message rendering, streaming, and input handling

Welcome-screen UI (greeting, quick actions, suggested prompts, recent
chats) now lives in welcome_screen.py — this file owns bubble
rendering, the typewriter streaming effect, and the message canvas.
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
from .chat_box import ChatBox
from .welcome_screen import WelcomeScreen

MAX_CONTENT_WIDTH = 820   # cap so lines don't get absurdly long on ultrawide
MIN_CONTENT_WIDTH = 320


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
        self._pending_height_jobs = []
        self._in_batch_load = False

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)

        self._build()

    def _build(self):
        # ── Stacked host: welcome screen OR message canvas ─────
        host = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        host.grid(row=0, column=0, sticky="nsew")
        host.grid_rowconfigure(0, weight=1)
        host.grid_columnconfigure(0, weight=1)

        self._welcome = WelcomeScreen(
            host,
            on_new_chat=self.on_new_chat,
            on_voice_mode=self.on_voice_mode,
            on_open_models=self.on_open_models,
            get_recent_chats=self.get_recent_chats,
            on_open_chat=self.on_open_chat,
            on_use_suggestion=self._use_suggestion,
        )
        self._welcome.grid(row=0, column=0, sticky="nsew")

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

    def _use_suggestion(self, seed_text):
        self._chat_box.insert_text(seed_text)

    def _show_welcome(self):
        self._showing_welcome = True
        self._welcome.refresh_recent_chats()
        self._welcome.refresh_greeting()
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

        def _safe_vsb_set(lo, hi):
            # Guard against a stray scroll-sync callback firing after the
            # scrollbar/canvas were torn down mid chat-switch — calling
            # .set on a destroyed widget is what produces the garbled
            # "<widgetid>set 0.0 1.0" Tcl error and freezes the app.
            try:
                if self._msg_vsb.winfo_exists():
                    self._msg_vsb.set(lo, hi)
            except Exception:
                pass

        self._msg_canvas.configure(yscrollcommand=_safe_vsb_set)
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
        """Input row now lives in gui/chat_box.py as ChatBox."""
        self._chat_box = ChatBox(
            self, on_submit=self._route_submit,
            on_attach=self.on_attach, on_voice_input=self.on_voice_input)
        self._chat_box.grid(row=2, column=0, sticky="ew")

    def _route_submit(self, text):
        self._last_user_text = text
        self.on_submit(text)

    # ── Canvas handlers ───────────────────────────────────

    def _on_bubble_configure(self, event=None):
        try:
            if self._msg_canvas.winfo_exists():
                self._msg_canvas.configure(scrollregion=self._msg_canvas.bbox("all"))
        except Exception:
            pass

    def _on_canvas_configure(self, event):
        self._msg_canvas.itemconfig(self._bubble_win, width=event.width)
        if getattr(self, "_canvas_resize_job", None):
            try: self.after_cancel(self._canvas_resize_job)
            except Exception: pass
        self._canvas_resize_job = self.after(150, self._recalc_all_heights)

    def _recalc_all_heights(self):
        self._canvas_resize_job = None
        for b in self._bubbles:
            try:
                self._auto_height(b["textbox"], b["text"])
            except Exception:
                pass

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
                self._chat_box.insert_text(entry_ref["text"])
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
        try:
            if not bubble.winfo_exists():
                return
        except Exception:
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
            if self._in_batch_load:
                # Avoid update_idletasks() during batch loads — it pumps
                # the Tk event loop and processes queued after(0) calls,
                # which is what caused deep add_message() recursion.
                # Fall back straight to line-count estimation instead.
                lines = text.count("\n") + 1
                try:
                    w = bubble.winfo_width() or 400
                    wrap_w = max(200, w - 24)
                    chars_p_ln = max(1, wrap_w // 8)
                    n_lines = sum(max(1, math.ceil(len(l) / chars_p_ln)) for l in text.split("\n"))
                    n_lines = max(lines, n_lines)
                except Exception:
                    n_lines = lines
            else:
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
            try:
                current_h = int(bubble.cget("height"))
            except Exception:
                current_h = -1
            # Only resize if it actually changed — bubble.configure(height=...)
            # itself fires another <Configure> event on this same bubble
            # (it's bound to call _auto_height), so writing the same value
            # every time creates an infinite feedback loop that pegs the
            # UI thread and freezes the window ("Not Responding").
            if abs(new_h - current_h) > 1:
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
            if bubble is None or not bubble.winfo_exists():
                return
        except Exception:
            return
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
        def _do():
            try:
                if self.winfo_exists() and self._msg_canvas.winfo_exists():
                    self._msg_canvas.yview_moveto(1.0)
            except Exception:
                pass
        self.after(20, _do)

    # ── Public API ────────────────────────────────────────

    def clear_bubbles(self):
        # Cancel any pending typewriter/cursor jobs from the previous chat —
        # if left running, they fire after these widgets are destroyed and
        # can corrupt an unrelated (recycled) widget's scroll command.
        self._streaming_started = False
        self._typewriter_running = False
        self._stream_cursor_on = False
        if self._stream_cursor_job:
            try: self.after_cancel(self._stream_cursor_job)
            except Exception: pass
            self._stream_cursor_job = None
        self._stream_bubble = None
        self._pending_chars = []
        for job in self._pending_height_jobs:
            try: self.after_cancel(job)
            except Exception: pass
        self._pending_height_jobs = []
        for w in self._bubble_frame.winfo_children():
            w.destroy()
        self._bubbles = []
        self._bubble_texts = []
        self._show_welcome()

    def add_message(self, role, text):
        self._add_bubble(role, text)

    def load_messages(self, messages):
        """Batch-load all messages for a chat at once (used when opening
        a chat) instead of N separate add_message() calls, each of which
        would otherwise recurse into the event loop via after(0)/
        update_idletasks() and stack overflow on long chats."""
        self._in_batch_load = True
        try:
            for msg in messages:
                role = msg.get("role", "system")
                content = msg.get("content", "")
                if role in ("user", "assistant"):
                    self._add_bubble(role, content)
        finally:
            self._in_batch_load = False
        # One pass to fix up heights now that geometry has settled.
        self.after(30, self._recalc_all_heights)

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
        if not self._streaming_started or not self.winfo_exists():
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
        if not self._stream_cursor_on or not self._streaming_started or not self.winfo_exists():
            return
        if not self._stream_bubble or not self._stream_bubble.winfo_exists():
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
        if not self._is_thinking or not self.winfo_exists():
            return
        self._dot_count = (self._dot_count + 1) % 4
        self._thinking_lbl.configure(
            text=f"  Thinking{'.' * self._dot_count}")
        self._after_dots = self.after(300, self._animate_dots)

    def refresh_welcome(self):
        """Call after chat list changes so the recent-chats section stays current."""
        if self._showing_welcome:
            self._welcome.refresh_recent_chats()