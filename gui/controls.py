"""
controls.py — HOROWA AI voice-mode toggle pills (mic / speaker / hotword)

Extracted from voice_mode.py. Builds the three pill buttons, wires
their click handlers to the callbacks passed in, and exposes
update_*_ui() so VoiceModePanel can sync state from outside (e.g.
after main_GUI toggles the mic).
"""
import customtkinter as ctk
import design_tokens as dt

UI_FONT = dt.FONT_UI
CARD    = dt.SURFACE_2
DIM     = dt.TEXT_MED
CYAN    = dt.ACCENT
GREEN   = dt.GREEN


class VoiceControls:
    """Builds and manages the mic/speaker/hotword toggle pills inside
    a parent frame. Call update_mic_ui/update_speaker_ui/update_hotword_ui
    to reflect external state changes."""

    def __init__(self, parent, mic_on, speaker_on, hotword_on,
                 on_mic, on_speaker, on_hotword):
        self.mic_on     = mic_on
        self.speaker_on = speaker_on
        self.hotword_on = hotword_on
        self._cb_mic     = on_mic
        self._cb_spk     = on_speaker
        self._cb_hotword = on_hotword

        parent.grid_columnconfigure((0, 1, 2), weight=1)

        self.mic_pill = self._make_toggle_pill(
            parent, "🎤", "Mic", self.mic_on, self._mic_click, CYAN)
        self.mic_pill.grid(row=0, column=0, padx=3, sticky="ew")

        self.spk_pill = self._make_toggle_pill(
            parent, "🔊", "Speaker", self.speaker_on, self._spk_click, CYAN)
        self.spk_pill.grid(row=0, column=1, padx=3, sticky="ew")

        self.hw_pill = self._make_toggle_pill(
            parent, "◉", "Hotword", self.hotword_on, self._hotword_click, GREEN)
        self.hw_pill.grid(row=0, column=2, padx=3, sticky="ew")

    # ── Pill construction ────────────────────────────────────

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

    # ── Click handlers ────────────────────────────────────────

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

    # ── Public sync API ───────────────────────────────────────

    def update_mic_ui(self, on):
        self.mic_on = on
        self._set_pill_state(self.mic_pill, on)

    def update_speaker_ui(self, on):
        self.speaker_on = on
        self._set_pill_state(self.spk_pill, on)

    def update_hotword_ui(self, on):
        self.hotword_on = on
        self._set_pill_state(self.hw_pill, on)