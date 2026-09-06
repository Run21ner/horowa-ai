"""
visualizer.py — HOROWA AI voice orb + waveform renderer

Extracted from voice_mode.py. Owns the animated orb canvas and the
waveform strip beneath it — amplitude/state come in via
set_amplitude()/set_state(), everything else (hue drift, breathing,
wobble, per-state glow) lives here.
"""
import math
import collections

import design_tokens as dt

# ── States (kept in sync with voice_mode.py) ────────────────
IDLE, LISTENING, THINKING, SPEAKING = "idle", "listening", "thinking", "speaking"

_P = dt.palette()
HEX_PANEL  = _P["PANEL"]
HEX_BORDER = _P["BORDER"]
HEX_ACCENT = _P["ACCENT"]

_STATE_COLOR = {
    IDLE:      dt.TEXT_MED,
    LISTENING: dt.ACCENT,
    THINKING:  dt.ORANGE,
    SPEAKING:  dt.GREEN,
}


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


class VoiceVisualizer:
    """Owns the orb canvas + waveform canvas drawing and the shared
    animation tick. VoiceModePanel feeds it state; it handles the rest."""

    WAVE_HISTORY = 42

    def __init__(self, orb_canvas, wave_canvas, anim_flags):
        self.orb_canvas  = orb_canvas
        self.wave_canvas = wave_canvas
        self._anim_flags = anim_flags

        self._amp_target = 0.0
        self._amp        = 0.0
        self._wave_offset = 0.0
        self._breath      = 0.0
        self._breath_dir  = 1
        self._hue         = 190.0
        self._state       = IDLE
        self._wave_hist   = collections.deque([0.0] * self.WAVE_HISTORY, maxlen=self.WAVE_HISTORY)
        self._tick        = 0
        self._running     = False

    # ── Public API ────────────────────────────────────────────

    def start(self):
        if self._running:
            return
        self._running = True
        self._animate()

    def stop(self):
        self._running = False

    def set_state(self, state):
        self._state = state

    def set_amplitude(self, amp_target):
        self._amp_target = max(0.0, min(1.0, amp_target))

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
        if not self._running:
            return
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

        self.orb_canvas.after(30, self._animate)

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