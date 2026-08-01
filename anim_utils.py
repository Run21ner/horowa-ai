"""
anim_utils.py — shared, subtle animation helpers for HOROWA AI.
One easing/timing source so hover, cards, dialogs, and loaders
all feel like the same app instead of a pile of ad-hoc effects.
"""
import customtkinter as ctk

DUR_FAST   = 90     # hover, button press
DUR_MED    = 160    # card hover, small reveals
DUR_SLOW   = 220    # dialogs, page transitions
_STEPS     = 8


def _ease_out(t):
    return 1 - (1 - t) ** 2


def _hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _rgb_to_hex(rgb):
    return "#{:02x}{:02x}{:02x}".format(*(max(0, min(255, int(c))) for c in rgb))


def _lerp(c1, c2, t):
    a, b = _hex_to_rgb(c1), _hex_to_rgb(c2)
    return _rgb_to_hex([a[i] + (b[i] - a[i]) * t for i in range(3)])


def animate_color(widget, attr, from_color, to_color, ms=DUR_FAST, steps=_STEPS):
    """Crossfade a widget's color option (fg_color, text_color, border_color)."""
    job_attr = f"_anim_{attr}_job"
    if getattr(widget, job_attr, None):
        try: widget.after_cancel(getattr(widget, job_attr))
        except Exception: pass

    def _step(i):
        if i >= steps:
            widget.configure(**{attr: to_color})
            setattr(widget, job_attr, None)
            return
        t = _ease_out((i + 1) / steps)
        widget.configure(**{attr: _lerp(from_color, to_color, t)})
        setattr(widget, job_attr, widget.after(ms // steps, lambda: _step(i + 1)))

    _step(0)


def bind_hover(widget, base_color, hover_color, targets=None, ms=DUR_FAST):
    """Attach a smooth background crossfade on <Enter>/<Leave>.
    `targets` lets you animate child frames too (e.g. row + inner)."""
    targets = targets or [widget]

    def _enter(e=None):
        for w in targets:
            animate_color(w, "fg_color", base_color, hover_color, ms)

    def _leave(e=None):
        for w in targets:
            animate_color(w, "fg_color", hover_color, base_color, ms)

    widget.bind("<Enter>", _enter)
    widget.bind("<Leave>", _leave)
    return widget


def press_scale(button, scale=0.96, ms=DUR_FAST):
    """Tiny scale-down-on-click feel using a height/width nudge,
    since CTk has no transform. Subtle, not bouncy."""
    try:
        w0 = button.cget("width"); h0 = button.cget("height")
    except Exception:
        return
    def _down(e=None):
        button.configure(width=int(w0 * scale), height=int(h0 * scale))
    def _up(e=None):
        button.configure(width=w0, height=h0)
    button.bind("<ButtonPress-1>", _down, add="+")
    button.bind("<ButtonRelease-1>", _up, add="+")


def fade_in(widget, get_alpha_target_color, base_bg, ms=DUR_MED, steps=_STEPS):
    """Simulated fade-in for CTk (no real alpha on frames): widget
    starts at background color and eases to its intended color.
    `get_alpha_target_color` is the final fg_color to land on."""
    animate_color(widget, "fg_color", base_bg, get_alpha_target_color, ms, steps)


def slide_toplevel_in(toplevel, start_y_offset=14, ms=DUR_SLOW, steps=10):
    """Dialog/overlay appearance: soft rise + settle instead of a hard pop."""
    toplevel.update_idletasks()
    x = toplevel.winfo_x()
    y_target = toplevel.winfo_y()
    y_start = y_target + start_y_offset
    toplevel.geometry(f"+{x}+{y_start}")
    try:
        toplevel.attributes("-alpha", 0.0)
    except Exception:
        pass

    def _step(i):
        if i >= steps:
            toplevel.geometry(f"+{x}+{y_target}")
            try: toplevel.attributes("-alpha", 0.97)
            except Exception: pass
            return
        t = _ease_out((i + 1) / steps)
        y = int(y_start + (y_target - y_start) * t)
        toplevel.geometry(f"+{x}+{y}")
        try: toplevel.attributes("-alpha", 0.15 + 0.82 * t)
        except Exception: pass
        toplevel.after(ms // steps, lambda: _step(i + 1))

    _step(0)


class Spinner:
    """Lightweight rotating-dots loading indicator on a tk.Canvas."""
    def __init__(self, canvas, color="#00D9FF", size=16):
        self.c = canvas
        self.color = color
        self.size = size
        self._angle = 0
        self._running = False

    def start(self):
        self._running = True
        self._tick()

    def stop(self):
        self._running = False
        self.c.delete("spinner")

    def _tick(self):
        if not self._running:
            return
        import math
        self.c.delete("spinner")
        cx, cy, r = self.size, self.size, self.size * 0.6
        for i in range(8):
            a = math.radians(self._angle + i * 45)
            fade = (i + 1) / 8
            x1, y1 = cx + r * 0.5 * math.cos(a), cy + r * 0.5 * math.sin(a)
            x2, y2 = cx + r * math.cos(a), cy + r * math.sin(a)
            self.c.create_line(x1, y1, x2, y2, fill=self.color, width=2,
                                stipple="gray50" if fade < 0.5 else "", tags="spinner")
        self._angle = (self._angle + 20) % 360
        self.c.after(60, self._tick)
