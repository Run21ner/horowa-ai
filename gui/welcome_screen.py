"""
welcome_screen.py — Chat welcome screen (greeting, quick actions,
suggested prompts, recent chats). Extracted from chat_panel.py so
bubble rendering / streaming logic doesn't share a file with the
empty-state UI.
"""

import time
import customtkinter as ctk

from design_tokens import (
    BG, SURFACE_2, SURFACE_3, BORDER, TEXT_HI, TEXT_MED,
    font, SP_XS, SP_SM, SP_MD, SP_LG, R_MD
)

SUGGESTED_PROMPTS = [
    ("💡", "Brainstorm ideas",  "Generate creative ideas for your next project",
        "Help me brainstorm ideas for "),
    ("💻", "Write code",        "Create or debug code",
        "Write code that "),
    ("📄", "Summarize text",    "Turn long text into concise notes",
        "Summarize the following: "),
    ("✨", "Explain something", "Get a simple explanation of any topic",
        "Explain how "),
]

QUICK_ACTIONS = [
    ("＋", "New chat"),
    ("🎙", "Voice mode"),
    ("⬡", "Models"),
]


def greeting():
    h = time.localtime().tm_hour
    if h < 5:   return "Still up?"
    if h < 12:  return "Good morning"
    if h < 18:  return "Good afternoon"
    return "Good evening"


class WelcomeScreen(ctk.CTkScrollableFrame):
    """Empty-chat state: greeting, quick actions, suggested prompts,
    and a short list of recent chats. Owned/hosted by ChatPanel."""

    def __init__(self, parent, on_new_chat=None, on_voice_mode=None,
                 on_open_models=None, get_recent_chats=None,
                 on_open_chat=None, on_use_suggestion=None, **kwargs):
        super().__init__(parent, fg_color=BG, scrollbar_button_color=BORDER, **kwargs)
        self.on_new_chat = on_new_chat
        self.on_voice_mode = on_voice_mode
        self.on_open_models = on_open_models
        self.get_recent_chats = get_recent_chats
        self.on_open_chat = on_open_chat
        self.on_use_suggestion = on_use_suggestion

        self.grid_columnconfigure(0, weight=1)
        self._build()

    def _build(self):
        wrap = ctk.CTkFrame(self, fg_color="transparent")
        wrap.pack(fill="x", expand=True, padx=SP_LG, pady=(SP_LG * 3, SP_LG))

        self._greeting_lbl = ctk.CTkLabel(
            wrap, text=f"{greeting()}.", font=font(26, "bold"), text_color=TEXT_HI)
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
                     text_color=BORDER, anchor="w").pack(fill="x", pady=(SP_MD, SP_SM))
        prompt_grid = ctk.CTkFrame(wrap, fg_color="transparent")
        prompt_grid.pack(fill="x")
        prompt_grid.grid_columnconfigure((0, 1), weight=1)
        for i, (icon, label, desc, seed) in enumerate(SUGGESTED_PROMPTS):
            card = ctk.CTkFrame(prompt_grid, fg_color=SURFACE_2, corner_radius=R_MD,
                                border_width=1, border_color=BORDER, cursor="hand2")
            card.grid(row=i // 2, column=i % 2, sticky="ew", padx=(0 if i % 2 == 0 else SP_SM, SP_SM if i % 2 == 0 else 0),
                      pady=(0, SP_SM))
            inner = ctk.CTkFrame(card, fg_color="transparent")
            inner.pack(fill="x", padx=SP_MD, pady=SP_SM)

            icon_badge = ctk.CTkLabel(inner, text=icon, font=font(16),
                                       fg_color=SURFACE_3, corner_radius=R_MD,
                                       width=32, height=32)
            icon_badge.pack(side="left", padx=(0, SP_SM))

            text_col = ctk.CTkFrame(inner, fg_color="transparent")
            text_col.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(text_col, text=label, font=font(12, "bold"),
                         text_color=TEXT_HI, anchor="w").pack(fill="x", anchor="w")
            ctk.CTkLabel(text_col, text=desc, font=font(10),
                         text_color=TEXT_MED, anchor="w",
                         wraplength=220, justify="left").pack(fill="x", anchor="w")

            for w in [card, inner, icon_badge, text_col] + text_col.winfo_children():
                w.bind("<Button-1>", lambda e, s=seed: self._use_suggestion(s))
                try: w.configure(cursor="hand2")
                except Exception: pass
                w.bind("<Enter>", lambda e, c=card: c.configure(fg_color=SURFACE_3))
                w.bind("<Leave>", lambda e, c=card: c.configure(fg_color=SURFACE_2))

        # Recent chats
        self._recent_label = ctk.CTkLabel(wrap, text="Recent chats", font=font(11, "bold"),
                                          text_color=BORDER, anchor="w")
        self._recent_label.pack(fill="x", pady=(SP_LG, SP_SM))
        self._recent_list = ctk.CTkFrame(wrap, fg_color="transparent")
        self._recent_list.pack(fill="x")
        self.refresh_recent_chats()

    def refresh_recent_chats(self):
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

    def refresh_greeting(self):
        self._greeting_lbl.configure(text=f"{greeting()}.")

    def _quick_new_chat(self):
        if self.on_new_chat: self.on_new_chat()

    def _quick_voice(self):
        if self.on_voice_mode: self.on_voice_mode()

    def _quick_models(self):
        if self.on_open_models: self.on_open_models()

    def _use_suggestion(self, seed_text):
        if self.on_use_suggestion:
            self.on_use_suggestion(seed_text)