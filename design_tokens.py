"""
design_tokens.py — HOROWA AI unified design system (v3 palette)
Single source of truth for color, spacing, radius, and typography.
Import this everywhere instead of redefining palettes per-file.

Palette source: "HOROWA AI GUI Redesign — Part 3: Visual Identity"
The cyan ACCENT is reserved for active/important elements only —
don't tint neutral chrome with it, and keep glow effects rare.
"""

# ── Color palette ────────────────────────────────────────────
BG        = "#0B0D10"   # app background
SURFACE   = "#111317"   # secondary background / panels
SURFACE_2 = "#171A20"   # cards
SURFACE_3 = "#1c202a"   # raised / hover card (derived, one step up from CARD)
BORDER    = "#252A33"   # default border
BORDER_2  = "#323847"   # emphasized border (derived)

ACCENT       = "#00D9FF"   # primary accent — active/important only
ACCENT_DIM   = "#0a5c66"   # derived low-emphasis accent (e.g. inactive icon hover)
SECONDARY    = "#4F8CFF"   # secondary accent
GREEN        = "#22C55E"   # success
ORANGE       = "#F59E0B"   # warning
RED          = "#EF4444"   # error
PURPLE       = "#a855f7"   # kept for legacy sphere/voice-mode gradients

# Backward-compat alias (older files import CYAN)
CYAN      = ACCENT
CYAN_DIM  = ACCENT_DIM

TEXT_HI   = "#FFFFFF"   # primary text
TEXT_MED  = "#B8BEC7"   # secondary text (light gray)
TEXT_LOW  = "#6B7280"   # muted text (medium gray)

USER_BUBBLE = "#12384a"
AI_BUBBLE   = "transparent"

# Deprecated: the web UI uses frontend CSS; these Python widget helpers are unused.
# Legacy CustomTkinter widget helpers below are unused by the web UI.
# ── Typography ───────────────────────────────────────────────
FONT_UI       = "Segoe UI"
FONT_MONO     = "Cascadia Code"   # falls back to Consolas/Courier if unavailable
FONT_UI_FALLBACK = ("Segoe UI", "Inter", "Arial")

def font(size, weight="normal", mono=False):
    """
    mono=True is reserved for code, logs, console/transcript output,
    and raw technical values (paths, commands, hex, JSON). Everything
    else — labels, buttons, titles, body copy — uses FONT_UI.
    """
    family = FONT_MONO if mono else FONT_UI
    return (family, size, weight) if weight != "normal" else (family, size)

# ── Typography hierarchy ────────────────────────────────────
# Named sizes so panels stop picking arbitrary point sizes ad hoc.
# All FONT_UI (sans) unless mono=True is passed explicitly at the
# call site for a code/log/console context.
def font_display(mono=False):   return font(20, "bold", mono)   # rare, hero/welcome text
def font_title(mono=False):     return font(16, "bold", mono)   # panel/header titles
def font_heading(mono=False):   return font(13, "bold", mono)   # card/section headings
def font_body(mono=False):      return font(12, "normal", mono) # default UI copy, inputs
def font_label(mono=False):     return font(11, "normal", mono) # secondary labels, buttons
def font_caption(mono=False):   return font(10, "normal", mono) # hints, timestamps, meta
def font_console():             return font(12, "normal", mono=True)  # console/transcript/log text

# ── Spacing scale (multiples of 4) ──────────────────────────
SP_XS = 4
SP_SM = 8
SP_MD = 12
SP_LG = 16
SP_XL = 24
SP_XXL = 32

# ── Radius scale ─────────────────────────────────────────────
R_SM = 8
R_MD = 12
R_LG = 16
R_XL = 20

# ── Responsive breakpoints (content width) ──────────────────
BP_COMPACT = 760    # collapse sidebar labels, stack panels
BP_REGULAR = 1100   # standard two-pane layouts
BP_WIDE    = 1400   # allow extra side padding / wider chat column

# ── Minimum window size ──────────────────────────────────────
MIN_WIDTH  = 860
MIN_HEIGHT = 560


# Deprecated: this tkinter widget palette helper is unused by the web UI.
# ── Flat-hex palette dict (for plain tk widgets: Canvas, Text) ─
# Some modules (voice_mode.py) can't use CTk's (light, dark) tuples
# and need resolved hex strings instead.
def palette():
    return {
        "BG":       BG,
        "PANEL":    SURFACE,
        "CARD":     SURFACE_2,
        "BORDER":   BORDER,
        "ACCENT":   ACCENT,
        "TEXT_HI":  TEXT_HI,
        "TEXT_MED": TEXT_MED,
        "TEXT_LOW": TEXT_LOW,
        "GREEN":    GREEN,
        "ORANGE":   ORANGE,
        "RED":      RED,
        "PURPLE":   PURPLE,
    }