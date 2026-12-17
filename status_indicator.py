"""
DEPRECATED: Legacy tkinter status widget; unused by the web UI edition.
"""

One component, one state machine, used everywhere a status shows:
header badge, voice mode, downloads. Color + a small motion cue
per state instead of glow/blur effects.
"""
import math
import tkinter as tk
import customtkinter as ctk
import design_tokens as dt

READY, OFFLINE, LISTENING, SPEAKING, PROCESSING, DOWNLOADING, ERROR = (
    "ready", "offline", "listening", "speaking", "processing", "downloading", "error")

_STATE = {
    READY:       dict(color=dt.GREEN,  label="Ready",       motion="pulse"),
    OFFLINE:     dict(color=dt.TEXT_LOW, label="Offline",   motion=None),
    LISTENING:   dict(color=dt.ACCENT, label="Listening…",  motion="pulse"),
    SPEAKING:    dict(color=dt.GREEN,  label="Speaking…",   motion="bounce"),
    PROCESSING:  dict(color=dt.ORANGE, label="Processing…", motion="spin"),
    DOWNLOADING: dict(color=dt.ACCENT, label="Downloading…",motion="spin"),
    ERROR:       dict(color=dt.RED,    label="Error",       motion="shake"),
}


class StatusIndicator(ctk.CTkFrame):
    """Small dot + label. Call set_state(key) to switch."""

    def __init__(self, parent, state=OFFLINE, show_label=True, **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)
        self._state = state
        self._tick = 0
        self._anim_job = None

        self._canvas = tk.Canvas(self, width=14, height=14,
                                  bg=self._parent_bg(), highlightthickness=0)
        self._canvas.pack(side="left", padx=(0, 6))
        self._label = ctk.CTkLabel(self, text="", font=(dt.FONT_UI, 11),
                                    text_color=dt.TEXT_MED) if show_label else None
        if self._label:
            self._label.pack(side="left")

        self.set_state(state)

    def _parent_bg(self):
        try:
            return self.master.cget("fg_color")[1]
        except Exception:
            return dt.BG

    def set_state(self, state):
        if state not in _STATE:
            return
        self._state = state
        info = _STATE[state]
        if self._label:
            self._label.configure(text=info["label"], text_color=info["color"])
        if self._anim_job:
            self.after_cancel(self._anim_job)
            self._anim_job = None
        self._tick = 0
        self._draw()

    def _draw(self):
        c = self._canvas
        c.delete("all")
        info = _STATE[self._state]
        color = info["color"]
        motion = info["motion"]
        cx, cy, r = 7, 7, 4

        if motion == "pulse":
            r = 4 + 1.5 * (0.5 + 0.5 * math.sin(self._tick * 0.15))
        elif motion == "bounce":
            r = 3.5 + 2.5 * abs(math.sin(self._tick * 0.25))
        elif motion == "spin":
            c.create_oval(cx - 6, cy - 6, cx + 6, cy + 6, outline=dt.BORDER, width=1.5)
            a0 = (self._tick * 12) % 360
            c.create_arc(cx - 6, cy - 6, cx + 6, cy + 6, start=a0, extent=110,
                        style="arc", outline=color, width=2)
            self._tick += 1
            self._anim_job = self.after(45, self._draw)
            return
        elif motion == "shake":
            offset = 1.5 * math.sin(self._tick * 0.9)
            cx += offset

        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=color, outline="")

        if motion in ("pulse", "bounce", "shake"):
            self._tick += 1
            self._anim_job = self.after(50, self._draw)

    def destroy(self):
        if self._anim_job:
            try: self.after_cancel(self._anim_job)
            except Exception: pass
        super().destroy()
