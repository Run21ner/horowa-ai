"""
voice_mode.py — HOROWA AI Voice Mode Panel (Part 9 redesign)

Replaces the old concentric-circle sphere with a single animated AI
orb that has four explicit states — Idle, Listening, Thinking,
Speaking — each with its own motion/glow behavior, a live amplitude
waveform beneath it, a conversation-style transcript (rounded bubbles
instead of a raw text console), and modern toggle-pill controls for
mic / speaker / hotword.

Public API is unchanged from the previous version so main_GUI.py
needs no changes:
    VoiceModePanel(master, on_toggle_mic, on_toggle_speaker,
                    on_toggle_hotword, mic_on, speaker_on, hotword_on)
    .set_sphere_active(active, amplitude=0.0)
    .show_thinking(thinking: bool)
    .log_msg(msg, sender)
    .update_mic_ui / update_speaker_ui / update_hotword_ui
"""
import tkinter as tk
import customtkinter as ctk
import os
import json

import design_tokens as dt
from manager import CONFIG_PATH
from .visualizer import VoiceVisualizer, IDLE, LISTENING, THINKING, SPEAKING
from .controls import VoiceControls

# ── Palette (resolved hex, since Canvas can't use CTk's tuples) ─
_P = dt.palette()
HEX_PANEL  = _P["PANEL"]

BG     = dt.BG
PANEL  = dt.SURFACE
CARD   = dt.SURFACE_2
CARD3  = dt.SURFACE_3
BORDER = dt.BORDER
CYAN   = dt.ACCENT
GREEN  = dt.GREEN
DIM    = dt.TEXT_MED
DIM2   = dt.TEXT_LOW
RED    = dt.RED
ORANGE = dt.ORANGE
TEXT_HI= dt.TEXT_HI
UI_FONT = dt.FONT_UI

# ── States (imported from visualizer so both modules agree) ───

_STATE_LABEL = {
    IDLE:      "○  Idle — say \u201cHey Horowa\u201d",
    LISTENING: "●  Listening…",
    THINKING:  "◐  Thinking…",
    SPEAKING:  "◈  Speaking…",
}
_STATE_COLOR = {
    IDLE:      DIM,
    LISTENING: CYAN,
    THINKING:  ORANGE,
    SPEAKING:  GREEN,
}


def _load_cfg():
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH) as f:
                return json.load(f)
        except Exception:
            pass
    return {}


# ─────────────────────────────────────────────────────────────
#  VOICE MODE PANEL
# ─────────────────────────────────────────────────────────────
class VoiceModePanel(ctk.CTkFrame):
    """
    Left: animated orb + status + waveform + toggle controls.
    Right: conversation-style live transcript.
    """

    def __init__(self, master,
                 on_toggle_mic=None,
                 on_toggle_speaker=None,
                 on_toggle_hotword=None,
                 mic_on=True, speaker_on=True, hotword_on=True,
                 **kwargs):
        super().__init__(master, fg_color=BG, **kwargs)

        self.mic_on      = mic_on
        self.speaker_on  = speaker_on
        self.hotword_on  = hotword_on
        self._cb_mic     = on_toggle_mic     or (lambda: None)
        self._cb_spk     = on_toggle_speaker or (lambda: None)
        self._cb_hotword = on_toggle_hotword or (lambda: None)

        self._is_thinking    = False
        self._state          = IDLE
        self._speaking_until = 0

        cfg = _load_cfg()
        self._anim_flags = {
            "anim_sphere":        cfg.get("anim_sphere",        True),
            "anim_ripple":        cfg.get("anim_ripple",        True),
            "anim_message_fade":  cfg.get("anim_message_fade",  True),
            "anim_button_pulse":  cfg.get("anim_button_pulse",  True),
            "anim_thinking_scan": cfg.get("anim_thinking_scan", True),
            "anim_status_flash":  cfg.get("anim_status_flash",  True),
        }

        self._build()
        self._visualizer.start()

    # ── Layout ────────────────────────────────────────────────

    def _build(self):
        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        # ── Left: orb column ────────────────────────────────
        left = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=20,
                            border_width=1, border_color=BORDER)
        left.grid(row=0, column=0, padx=(16, 8), pady=16, sticky="nsew")
        left.grid_rowconfigure(1, weight=1)
        left.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(left, text="HOROWA VOICE",
                     font=(UI_FONT, 12, "bold"), text_color=DIM2
                     ).grid(row=0, column=0, pady=(18, 0))

        # Orb canvas
        self.orb_canvas = tk.Canvas(left, bg=HEX_PANEL, highlightthickness=0)
        self.orb_canvas.grid(row=1, column=0, sticky="nsew", padx=10, pady=(6, 0))
        left.grid_rowconfigure(1, weight=1)

        # Status beneath orb
        self.status_label = ctk.CTkLabel(
            left, text=_STATE_LABEL[IDLE],
            font=(UI_FONT, 13, "bold"), text_color=_STATE_COLOR[IDLE])
        self.status_label.grid(row=2, column=0, pady=(2, 6))

        # Waveform strip
        self.wave_canvas = tk.Canvas(left, bg=HEX_PANEL, highlightthickness=0, height=44)
        self.wave_canvas.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 12))

        # ── Orb + waveform renderer ───────────────────────────
        self._visualizer = VoiceVisualizer(self.orb_canvas, self.wave_canvas, self._anim_flags)

        # ── Toggle-pill controls ─────────────────────────────
        controls = ctk.CTkFrame(left, fg_color="transparent")
        controls.grid(row=4, column=0, pady=(0, 18), padx=16, sticky="ew")

        self._controls = VoiceControls(
            controls, self.mic_on, self.speaker_on, self.hotword_on,
            on_mic=self._mic_click, on_speaker=self._spk_click, on_hotword=self._hotword_click)

        # ── Right: conversation-style transcript ─────────────
        right = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=20,
                             border_width=1, border_color=BORDER)
        right.grid(row=0, column=1, padx=(8, 16), pady=16, sticky="nsew")
        right.grid_rowconfigure(1, weight=1)
        right.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(right, text="CONVERSATION",
                     font=(UI_FONT, 12, "bold"), text_color=DIM2
                     ).grid(row=0, column=0, sticky="w", padx=18, pady=(16, 4))

        self.transcript = ctk.CTkScrollableFrame(
            right, fg_color="transparent", scrollbar_button_color=BORDER)
        self.transcript.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        self.transcript.grid_columnconfigure(0, weight=1)

        # Status bar
        self.status_bar = ctk.CTkLabel(
            right, text="Say \u201cHey Horowa\u201d to activate",
            anchor="w", fg_color=CARD, text_color=DIM,
            font=(UI_FONT, 11), padx=12, height=30, corner_radius=10)
        self.status_bar.grid(row=2, column=0, padx=14, pady=(0, 14), sticky="ew")

    # ── Toggle pills ──────────────────────────────────────────

    def _make_toggle_pill(self, parent, icon, label, on, callback, active_color):
        pill = ctk.CTkFrame(parent, fg_color=(active_color if on else CARD),
                            corner_radius=18, height=40, cursor="hand2")
        pill.grid_propagate(False)
    # ── Public API ────────────────────────────────────────────

    def set_sphere_active(self, active, amplitude=0.0, source="listening"):
        """Called by the mic-amplitude callback (listening) and by
        log_msg (speaking). `source` distinguishes which drives state."""
        self._visualizer.set_amplitude(amplitude if active else 0.0)
        if self._is_thinking:
            return
        if active and source == "speaking":
            self._set_state(SPEAKING)
        elif active:
            self._set_state(LISTENING)
        else:
            self._set_state(IDLE)

    def show_thinking(self, thinking):
        self._is_thinking = thinking
        if thinking:
            self._set_state(THINKING)
        else:
            self._set_state(IDLE)
            try:
                self.scan_canvas
            except AttributeError:
                pass

    def log_msg(self, msg, sender="SYSTEM"):
        self._add_bubble(sender, msg)
        if sender == "HOROWA AI":
            self.set_sphere_active(True, 0.65, source="speaking")
            self.after(2600, lambda: self.set_sphere_active(False))

    def update_hotword_ui(self, on):
        self.hotword_on = on
        self._controls.update_hotword_ui(on)

    def update_mic_ui(self, on):
        self.mic_on = on
        self._controls.update_mic_ui(on)

    def update_speaker_ui(self, on):
        self.speaker_on = on
        self._controls.update_speaker_ui(on)

    def set_status(self, text, color=None):
        self.status_bar.configure(text=text, text_color=color or DIM)

    # ── Button callbacks (wired into VoiceControls) ────────────

    def _mic_click(self):
        self.mic_on = self._controls.mic_on
        self._cb_mic()

    def _spk_click(self):
        self.speaker_on = self._controls.speaker_on
        self._cb_spk()

    def _hotword_click(self):
        self.hotword_on = self._controls.hotword_on
        self._cb_hotword()

    # ── State + status label ───────────────────────────────────

    def _set_state(self, state):
        if state == self._state:
            return
        self._state = state
        self._visualizer.set_state(state)
        self.status_label.configure(text=_STATE_LABEL[state], text_color=_STATE_COLOR[state])
        badge = {
            IDLE:      ("Say \u201cHey Horowa\u201d to activate", DIM),
            LISTENING: ("Listening…", CYAN),
            THINKING:  ("Thinking…", ORANGE),
            SPEAKING:  ("Speaking…", GREEN),
        }[state]
        self.set_status(*badge)

    # ── Conversation-style transcript bubbles ──────────────────

    _ROLE_STYLE = {
        "user":  dict(bg=dt.USER_BUBBLE, align="e", label="You"),
        "ai":    dict(bg=CARD3,          align="w", label="HOROWA"),
        "sys":   dict(bg=None,           align="c", label="System"),
    }

    def _role_for(self, sender):
        if sender in ("USER", "VOICE"): return "user"
        if sender == "HOROWA AI":       return "ai"
        return "sys"

    def _add_bubble(self, sender, msg):
        role = self._role_for(sender)
        style = self._ROLE_STYLE[role]

        row = ctk.CTkFrame(self.transcript, fg_color="transparent")
        row.pack(fill="x", pady=(0, 6))

        if role == "sys":
            ctk.CTkLabel(row, text=msg, font=(UI_FONT, 10), text_color=DIM2,
                        anchor="center").pack(fill="x")
            self._scroll_bottom()
            return

        row.grid_columnconfigure(0, weight=1)
        wrap = ctk.CTkFrame(row, fg_color="transparent")
        wrap.pack(anchor=("e" if style["align"] == "e" else "w"), fill="x")

        label_lbl = ctk.CTkLabel(wrap, text=style["label"], font=(UI_FONT, 9, "bold"),
                                 text_color=DIM2)
        label_lbl.pack(anchor=("e" if style["align"] == "e" else "w"), padx=4)

        bubble = ctk.CTkLabel(
            wrap, text=msg, font=(UI_FONT, 12), text_color=TEXT_HI,
            fg_color=style["bg"], corner_radius=14, wraplength=340,
            justify="left", anchor="w")
        bubble.pack(anchor=("e" if style["align"] == "e" else "w"),
                    padx=4, pady=(2, 0), ipadx=10, ipady=8)

        self._scroll_bottom()

    def _scroll_bottom(self):
        self.after(30, lambda: self.transcript._parent_canvas.yview_moveto(1.0))