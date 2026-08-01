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
import math
import os
import json
import collections

import design_tokens as dt

# ── Palette (resolved hex, since Canvas can't use CTk's tuples) ─
_P = dt.palette()
HEX_BG     = _P["BG"]
HEX_PANEL  = _P["PANEL"]
HEX_CARD   = _P["CARD"]
HEX_BORDER = _P["BORDER"]
HEX_ACCENT = _P["ACCENT"]
HEX_TEXT   = _P["TEXT_HI"]
HEX_GREEN  = _P["GREEN"]
HEX_ORANGE = _P["ORANGE"]
HEX_RED    = _P["RED"]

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

CONFIG_PATH = "config.json"

# ── States ───────────────────────────────────────────────────
IDLE, LISTENING, THINKING, SPEAKING = "idle", "listening", "thinking", "speaking"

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


def _hsv_to_hex(h, s, v):
    h = h % 360
    c = v * s; x = c * (1 - abs((h / 60) % 2 - 1)); m = v - c
    if   h < 60:  r, g, b = c, x, 0
    elif h < 120: r, g, b = x, c, 0
    elif h < 180: r, g, b = 0, c, x
    elif h < 240: r, g, b = 0, x, c
    elif h < 300: r, g, b = x, 0, c
    else:         r, g, b = c, 0, x
    return f"#{int((r+m)*255):02x}{int((g+m)*255):02x}{int((b+m)*255):02x}"


# ─────────────────────────────────────────────────────────────
#  VOICE MODE PANEL
# ─────────────────────────────────────────────────────────────
class VoiceModePanel(ctk.CTkFrame):
    """
    Left: animated orb + status + waveform + toggle controls.
    Right: conversation-style live transcript.
    """

    WAVE_HISTORY = 42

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

        # Orb / animation state
        self._amp_target   = 0.0
        self._amp           = 0.0
        self._wave_offset   = 0.0
        self._breath        = 0.0
        self._breath_dir    = 1
        self._hue           = 190.0   # near-cyan
        self._is_thinking   = False
        self._state         = IDLE
        self._speaking_until = 0
        self._wave_hist     = collections.deque([0.0] * self.WAVE_HISTORY, maxlen=self.WAVE_HISTORY)
        self._tick          = 0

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
        self.after(80, self._animate)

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

        # ── Toggle-pill controls ─────────────────────────────
        controls = ctk.CTkFrame(left, fg_color="transparent")
        controls.grid(row=4, column=0, pady=(0, 18), padx=16, sticky="ew")
        controls.grid_columnconfigure((0, 1, 2), weight=1)

        self.mic_pill = self._make_toggle_pill(
            controls, "🎤", "Mic", self.mic_on, self._mic_click, CYAN)
        self.mic_pill.grid(row=0, column=0, padx=3, sticky="ew")

        self.spk_pill = self._make_toggle_pill(
            controls, "🔊", "Speaker", self.speaker_on, self._spk_click, CYAN)
        self.spk_pill.grid(row=0, column=1, padx=3, sticky="ew")

        self.hw_pill = self._make_toggle_pill(
            controls, "◉", "Hotword", self.hotword_on, self._hotword_click, GREEN)
        self.hw_pill.grid(row=0, column=2, padx=3, sticky="ew")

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
        inner = ctk.CTkFrame(pill, fg_color="transparent")
        inner.place(relx=0.5, rely=0.5, anchor="center")
        lbl_icon = ctk.CTkLabel(inner, text=icon, font=(UI_FONT, 13),
                                text_color=("#001014" if on else DIM))
        lbl_icon.pack(side="left", padx=(0, 4))
        lbl_text = ctk.CTkLabel(inner, text=label, font=(UI_FONT, 11, "bold"),
                                text_color=("#001014" if on else DIM))
        lbl_text.pack(side="left")

        def _click(e=None): callback()
        for w in (pill, inner, lbl_icon, lbl_text):
            w.bind("<Button-1>", _click)
            try: w.configure(cursor="hand2")
            except Exception: pass

        pill._lbl_icon = lbl_icon
        pill._lbl_text = lbl_text
        pill._active_color = active_color
        return pill

    def _set_pill_state(self, pill, on):
        pill.configure(fg_color=(pill._active_color if on else CARD))
        col = "#001014" if on else DIM
        pill._lbl_icon.configure(text_color=col)
        pill._lbl_text.configure(text_color=col)

    # ── Public API ────────────────────────────────────────────

    def set_sphere_active(self, active, amplitude=0.0, source="listening"):
        """Called by the mic-amplitude callback (listening) and by
        log_msg (speaking). `source` distinguishes which drives state."""
        self._amp_target = max(0.0, min(1.0, amplitude)) if active else 0.0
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
        self._set_pill_state(self.hw_pill, on)

    def update_mic_ui(self, on):
        self.mic_on = on
        self._set_pill_state(self.mic_pill, on)

    def update_speaker_ui(self, on):
        self.speaker_on = on
        self._set_pill_state(self.spk_pill, on)

    def set_status(self, text, color=None):
        self.status_bar.configure(text=text, text_color=color or DIM)

    # ── Button callbacks ──────────────────────────────────────

    def _mic_click(self):
        self.mic_on = not self.mic_on
        self._cb_mic()
        self.update_mic_ui(self.mic_on)

    def _spk_click(self):
        self.speaker_on = not self.speaker_on
        self._cb_spk()
        self.update_speaker_ui(self.speaker_on)

    def _hotword_click(self):
        self.hotword_on = not self.hotword_on
        self._cb_hotword()
        self.update_hotword_ui(self.hotword_on)

    # ── State + status label ───────────────────────────────────

    def _set_state(self, state):
        if state == self._state:
            return
        self._state = state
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

    # ── Waveform ────────────────────────────────────────────────

    def _draw_waveform(self):
        c = self.wave_canvas
        c.delete("all")
        w = c.winfo_width() or 300
        h = c.winfo_height() or 44
        mid = h / 2
        n = len(self._wave_hist)
        if n < 2:
            return
        bar_w = w / n
        active = self._state in (LISTENING, SPEAKING)
        for i, v in enumerate(self._wave_hist):
            x = i * bar_w + bar_w / 2
            amp_h = max(2, v * (h * 0.42))
            col = _STATE_COLOR[self._state] if active else HEX_BORDER
            c.create_line(x, mid - amp_h, x, mid + amp_h, fill=col, width=max(1, int(bar_w * 0.5)))

    # ── Orb animation ───────────────────────────────────────────

    def _animate(self):
        self._tick += 1
        self._amp += (self._amp_target - self._amp) * 0.15
        if self._amp_target < 0.01:
            self._amp_target *= 0.85
        self._wave_offset += 0.07
        self._breath += 0.018 * self._breath_dir
        if self._breath >= 1.0: self._breath_dir = -1
        elif self._breath <= 0.0: self._breath_dir = 1

        # Hue drifts faster with activity, near-cyan at idle
        speed = 0.15 if self._state == IDLE else (0.9 if self._state != THINKING else 0.5)
        target_hue = {IDLE: 190, LISTENING: 190, THINKING: 32, SPEAKING: 150}[self._state]
        self._hue += (target_hue - self._hue) * 0.03
        self._hue = (self._hue + speed) % 360 if self._state != IDLE else self._hue

        self._wave_hist.append(self._amp if self._state in (LISTENING, SPEAKING) else 0.0)

        if self._anim_flags.get("anim_sphere"):
            self._draw_orb()
        self._draw_waveform()

        self.after(30, self._animate)

    def _draw_orb(self):
        c = self.orb_canvas
        c.delete("all")
        w = c.winfo_width(); h = c.winfo_height()
        if w < 10 or h < 10:
            return
        cx, cy = w / 2, h / 2
        base_r = min(w, h) * 0.24

        amp = self._amp
        # Idle breathing: slow scale oscillation with near-zero amplitude
        breath_scale = 1.0 + self._breath * 0.05
        state = self._state

        # Outer glow — soft while speaking, tighter while listening,
        # calm while idle, flickering while thinking.
        glow_strength = {
            IDLE: 0.10, LISTENING: 0.22 + amp * 0.25,
            THINKING: 0.18 + 0.06 * math.sin(self._tick * 0.25),
            SPEAKING: 0.30 + amp * 0.20,
        }[state]
        for gm, gf in [(1.9, 0.5), (1.5, 1.0)]:
            gr = base_r * gm * breath_scale
            col = _hsv_to_hex(self._hue, 0.85, min(1.0, glow_strength * gf))
            c.create_oval(cx - gr, cy - gr, cx + gr, cy + gr, fill=col, outline="")

        # Body — a soft blob that pulses with amplitude when listening,
        # glows/expands gently when speaking, stays near-still when idle,
        # and gets a light jitter when thinking.
        if state == THINKING:
            jitter = 0.05 * math.sin(self._tick * 0.4)
        else:
            jitter = 0.0

        layers = [
            (0,            3, 1.08),
            (math.pi/2,    4, 1.00),
            (math.pi/1.5,  4, 0.94),
            (math.pi/3,    5, 0.88),
        ]
        pts_all = []
        for ph, fr, sc in layers:
            pts = []
            ls = sc * breath_scale + jitter
            col = _hsv_to_hex(self._hue + ph * 20, 0.7, 0.85)
            n = 100
            for i in range(n):
                angle = 2 * math.pi * i / n
                wobble = (
                    amp * base_r * 0.38 * math.sin(fr * angle + self._wave_offset + ph) +
                    amp * base_r * 0.16 * math.sin((fr + 2) * angle - self._wave_offset * 1.3 + ph)
                )
                r = base_r * ls + wobble
                pts.extend([cx + r * math.cos(angle), cy + r * math.sin(angle)])
            if len(pts) >= 4:
                c.create_polygon(pts, fill=col, outline="", smooth=True)

        # Thinking indicator — a soft rotating ring of dots
        if state == THINKING:
            for i in range(8):
                a = self._tick * 0.08 + i * (2 * math.pi / 8)
                dr = base_r * 1.35
                dx = cx + dr * math.cos(a)
                dy = cy + dr * math.sin(a)
                fade = 0.3 + 0.7 * ((i / 8 + self._tick * 0.02) % 1.0)
                col = _hsv_to_hex(self._hue, 0.7, fade)
                sz = 3
                c.create_oval(dx - sz, dy - sz, dx + sz, dy + sz, fill=col, outline="")

        # Core
        core_r = base_r * 0.22 * breath_scale + amp * base_r * 0.12
        c.create_oval(cx - core_r * 2.2, cy - core_r * 2.2, cx + core_r * 2.2, cy + core_r * 2.2,
                     fill=_hsv_to_hex(self._hue, 0.8, 0.16), outline="")
        c.create_oval(cx - core_r * 1.4, cy - core_r * 1.4, cx + core_r * 1.4, cy + core_r * 1.4,
                     fill=_hsv_to_hex(self._hue + 30, 0.5, 0.9), outline="")
        c.create_oval(cx - core_r, cy - core_r, cx + core_r, cy + core_r,
                     fill=_hsv_to_hex(self._hue, 0.25, 1.0), outline="")

        # Idle resting ring with tick marks (quiet-state affordance)
        if state == IDLE and amp < 0.05:
            rr = base_r * 0.9 * breath_scale
            c.create_oval(cx - rr, cy - rr, cx + rr, cy + rr, outline=HEX_BORDER, width=1)
            for i in range(12):
                a = 2 * math.pi * i / 12 + self._wave_offset * 0.2
                tl = 7 if i % 3 == 0 else 3
                col = HEX_ACCENT if i % 3 == 0 else HEX_BORDER
                c.create_line(cx + rr * math.cos(a), cy + rr * math.sin(a),
                              cx + (rr + tl) * math.cos(a), cy + (rr + tl) * math.sin(a),
                              fill=col, width=1)