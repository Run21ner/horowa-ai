"""
chat_box.py — HOROWA AI chat input box component (rebuilt)

Compact, fixed-height pill input row: attach, single/double-line
textbox, voice, send. Rebuilt from scratch to fix an oversized pill
(previous version could stretch to ~300px tall).

Key fix: the CTkTextbox is given an explicit small pixel height and
the outer pill/frame chain never uses expand="y" or grid weights that
let it grow — everything is height-capped with pack_propagate(False)
on the pill itself.
"""

import customtkinter as ctk

from design_tokens import (
    BG, SURFACE_2, SURFACE_3, BORDER, CYAN, TEXT_HI, TEXT_MED, TEXT_LOW,
    font, SP_SM, SP_MD, SP_LG, R_LG, R_MD
)

PILL_H = 64      # total fixed height of the pill row
BOX_H  = 44       # textbox height inside the pill (leaves room for padding)


class ChatBox(ctk.CTkFrame):
    """Self-contained message input row: attach, fixed-height textbox,
    voice, send. Use `insert_text()` to seed text (suggestions/edit),
    `note_attachment()` to flash an attached-file hint."""

    def __init__(self, parent, on_submit,
                 on_attach=None, on_voice_input=None, **kwargs):
        super().__init__(parent, fg_color=BG, corner_radius=0, **kwargs)
        self.on_submit = on_submit
        self.on_attach = on_attach
        self.on_voice_input = on_voice_input

        self._build()

    def _build(self):
        outer = ctk.CTkFrame(self, fg_color="transparent")
        outer.pack(fill="x", padx=SP_LG, pady=(SP_SM, SP_SM))

        # ── Pill: fixed height, never grows ──────────────────
        self._pill = ctk.CTkFrame(
            outer, fg_color=SURFACE_2, corner_radius=R_LG,
            border_width=1, border_color=BORDER, height=PILL_H)
        self._pill.pack(fill="x")
        self._pill.pack_propagate(False)   # <- the actual fix: children can't stretch this

        # ── Center: fixed-height text input (scrolls internally) ──
        self.input_box = ctk.CTkTextbox(
            self._pill, font=font(13),
            border_width=0,
            fg_color=SURFACE_2, text_color=TEXT_HI,
            wrap="word", height=BOX_H, corner_radius=10,
            scrollbar_button_color=BORDER, activate_scrollbars=False)
        self.input_box.pack(side="left", fill="x", expand=True,
                             padx=(SP_SM, 4), pady=(PILL_H - BOX_H) // 2)
        self.input_box.bind("<Return>", self._on_return)
        self.input_box.bind("<Shift-Return>", lambda e: None)

        # ── Right: send ───────────────────────────────────────
        self._send_btn = ctk.CTkButton(
            self._pill, text="Send",
            font=font(12, "bold"),
            width=56, height=32, corner_radius=10,
            fg_color=CYAN, text_color="#00161a",
            hover_color="#00c4d1",
            command=self._submit)
        self._send_btn.pack(side="left", padx=(0, SP_SM))

        self._attach_hint = ctk.CTkLabel(
            self, text="Enter to send · Shift+Enter for new line",
            font=font(9), text_color=TEXT_LOW)
        self._attach_hint.pack(pady=(2, 0))

    # ── Attachment / voice controls ─────────────────────────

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
            self.note_attachment(path)

    def note_attachment(self, path):
        import os
        name = os.path.basename(path)
        self._attach_hint.configure(text=f"📎  {name}", text_color=CYAN)
        self.after(3000, lambda: self._attach_hint.configure(
            text="Enter to send · Shift+Enter for new line", text_color=TEXT_LOW))

    def _on_voice_click(self):
        if self.on_voice_input:
            self.on_voice_input()

    # ── Input handling ────────────────────────────────────

    def _on_return(self, event):
        if event.state & 0x1:
            return
        self._submit()
        return "break"

    def _submit(self):
        text = self.input_box.get("1.0", "end-1c").strip()
        if not text:
            return
        self.input_box.delete("1.0", "end")
        self.on_submit(text)

    # ── Public API (used by ChatPanel) ──────────────────────

    def insert_text(self, text):
        self.input_box.delete("1.0", "end")
        self.input_box.insert("1.0", text)
        self.input_box.focus_set()
        self.input_box.mark_set("insert", "end")

    def clear(self):
        self.input_box.delete("1.0", "end")

    def focus(self):
        self.input_box.focus_set()