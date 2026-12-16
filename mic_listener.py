"""
mic_listener.py — HOROWA AI microphone + hotword detection
Uses Vosk for offline speech recognition with calibration-based wake word detection.
Falls back to Google Speech Recognition if Vosk model is unavailable.
"""
import os
import json
import queue
import threading
import time
import winsound
import struct
import math

# NOTE: use manager's absolute paths so this module can't drift from
# the config.json / hotword_calibration.json that the rest of the app
# reads and writes (see settings.py for the full explanation).
from manager import CONFIG_PATH, CALIB_PATH, VOSK_MODEL_DIR

# Confirmation beep: two-tone "uh-hun"
_UH_HUN = [(700, 80), (900, 100)]

def _play_uh_hun():
    def _play():
        for freq, dur in _UH_HUN:
            try: winsound.Beep(freq, dur)
            except Exception: pass
    threading.Thread(target=_play, daemon=True).start()


def _load_calibration():
    if os.path.exists(CALIB_PATH):
        try:
            with open(CALIB_PATH) as f:
                return json.load(f)
        except Exception:
            pass
    return {"confidence_threshold": 0.65, "energy_threshold": 2200, "samples": 0}


def _vosk_available():
    try:
        import vosk  # noqa
        return os.path.isdir(VOSK_MODEL_DIR)
    except ImportError:
        return False


class HorowaMic:
    def __init__(self, gui_callback, amplitude_callback=None,
                 hotword_callback=None):
        self.gui_callback       = gui_callback
        self.amplitude_callback = amplitude_callback
        self.hotword_callback   = hotword_callback
        self.active             = True
        self.hotword_active     = True
        self._thread            = None
        self._listening_for_cmd = False
        self._lock              = threading.Lock()
        self._calib             = _load_calibration()

    # ── Public ────────────────────────────────────────────────

    def start(self):
        self._thread = threading.Thread(
            target=self._loop_vosk if _vosk_available() else self._loop_google,
            daemon=True)
        self._thread.start()

    def stop(self):
        self.active = False

    # ── Vosk loop ─────────────────────────────────────────────

    def _loop_vosk(self):
        import vosk
        import pyaudio

        print("[MIC] Starting Vosk recognizer")
        model = vosk.Model(VOSK_MODEL_DIR)
        RATE, CHUNK = 16000, 4096
        pa = pyaudio.PyAudio()
        threshold = self._calib.get("confidence_threshold", 0.65)
        triggers = ["hey horowa", "hey harova", "hey harrow", "horowa"]

        while self.active:
            try:
                stream = pa.open(format=pyaudio.paInt16, channels=1,
                                 rate=RATE, input=True, frames_per_buffer=CHUNK)
                rec = vosk.KaldiRecognizer(model, RATE)
                rec.SetWords(True)

                # ── Hotword mode ──────────────────────────────
                if self.hotword_active and not self._listening_for_cmd:
                    self._amp(False)
                    buf = b""
                    deadline = time.time() + 4.0   # 4-second windows

                    while self.active and self.hotword_active \
                            and not self._listening_for_cmd:
                        data = stream.read(CHUNK, exception_on_overflow=False)
                        self._amp(True, self._rms_level(data))
                        buf += data

                        if rec.AcceptWaveform(data):
                            result = json.loads(rec.Result())
                            text   = result.get("text", "").lower()
                            conf   = self._max_word_conf(result)
                            print(f"[VOSK hotword] {text!r}  conf={conf:.2f}")
                            if text and any(t in text for t in triggers):
                                if conf >= threshold or conf == 0.0:
                                    self._on_hotword()
                        elif time.time() > deadline:
                            # Partial check
                            partial = json.loads(rec.PartialResult()).get("partial", "").lower()
                            if partial and any(t in partial for t in triggers):
                                self._on_hotword()
                            deadline = time.time() + 4.0
                            rec = vosk.KaldiRecognizer(model, RATE)

                # ── Command mode ──────────────────────────────
                else:
                    self._amp(True, 0.35)
                    frames = []
                    silence = 0
                    SILENCE_LIMIT = int(RATE / CHUNK * 2.5)   # 2.5s silence
                    MAX_FRAMES    = int(RATE / CHUNK * 10)     # 10s max

                    rec2 = vosk.KaldiRecognizer(model, RATE)
                    rec2.SetWords(False)

                    for _ in range(MAX_FRAMES):
                        if not self.active: break
                        data = stream.read(CHUNK, exception_on_overflow=False)
                        rms  = self._rms_level(data)
                        self._amp(True, rms)
                        frames.append(data)
                        rec2.AcceptWaveform(data)
                        if rms < 0.05:
                            silence += 1
                            if silence >= SILENCE_LIMIT:
                                break
                        else:
                            silence = 0

                    self._amp(False)
                    result = json.loads(rec2.FinalResult())
                    command = result.get("text", "").strip()
                    print(f"[VOSK command] {command!r}")

                    if command:
                        lower = command.lower()
                        if any(t in lower for t in triggers):
                            self._on_hotword()
                        else:
                            self.gui_callback(command, "VOICE")

                    with self._lock:
                        self._listening_for_cmd = False

                stream.stop_stream()
                stream.close()

            except OSError as e:
                print(f"[MIC OS error] {e} — retrying in 1s")
                self._amp(False)
                time.sleep(1.0)
            except Exception as e:
                print(f"[MIC ERROR] {e}")
                self._amp(False)
                time.sleep(0.5)

        pa.terminate()

    # ── Google SR fallback ────────────────────────────────────

    def _loop_google(self):
        import speech_recognition as sr
        print("[MIC] Vosk not available — using Google Speech Recognition")
        r = sr.Recognizer()
        r.dynamic_energy_threshold = True
        r.energy_threshold = self._calib.get("energy_threshold", 2200)
        r.pause_threshold  = 0.6
        triggers = ["hey horowa", "hey, horowa", "hey harrow",
                    "hey harova", "a horowa", "horowa"]

        while self.active:
            try:
                with sr.Microphone() as source:
                    r.adjust_for_ambient_noise(source, duration=0.15)

                    if self.hotword_active and not self._listening_for_cmd:
                        self._amp(False)
                        try:
                            audio = r.listen(source, timeout=None, phrase_time_limit=2.5)
                        except sr.WaitTimeoutError:
                            continue
                        try:
                            phrase = r.recognize_google(audio).lower()
                            print(f"[MIC hotword candidate] {phrase!r}")
                            if any(t in phrase for t in triggers):
                                self._on_hotword()
                        except (sr.UnknownValueError, sr.RequestError):
                            pass

                    else:
                        self._amp(True, 0.35)
                        try:
                            audio = r.listen(source, timeout=6.0, phrase_time_limit=8)
                            self._amp(True, min(1.0, len(audio.get_raw_data()) / 80000))
                        except sr.WaitTimeoutError:
                            with self._lock:
                                self._listening_for_cmd = False
                            self._amp(False)
                            continue
                        try:
                            command = r.recognize_google(audio)
                            print(f"[MIC command] {command!r}")
                            self._amp(False)
                            lower = command.lower()
                            if any(t in lower for t in triggers):
                                self._on_hotword()
                            elif command.strip():
                                self.gui_callback(command, "VOICE")
                        except (sr.UnknownValueError, sr.RequestError):
                            self._amp(False)

                        with self._lock:
                            self._listening_for_cmd = False

            except OSError as e:
                print(f"[MIC OS error] {e} — retrying in 1s")
                self._amp(False)
                time.sleep(1.0)
            except Exception as e:
                print(f"[MIC ERROR] {e}")
                self._amp(False)
                time.sleep(0.5)

    # ── Helpers ───────────────────────────────────────────────

    def _on_hotword(self):
        with self._lock:
            self._listening_for_cmd = True
        _play_uh_hun()
        if self.hotword_callback:
            self.hotword_callback()

    def _amp(self, active, level=0.0):
        if self.amplitude_callback:
            self.amplitude_callback(active, level)

    @staticmethod
    def _rms_level(data):
        """Normalised RMS 0-1 from 16-bit PCM bytes."""
        if not data:
            return 0.0
        count  = len(data) // 2
        shorts = struct.unpack(f"<{count}h", data[:count * 2])
        if not shorts:
            return 0.0
        rms = math.sqrt(sum(s * s for s in shorts) / count)
        return min(1.0, rms / 32768.0)

    @staticmethod
    def _max_word_conf(result):
        words = result.get("result", [])
        if not words:
            return 0.0
        return max(w.get("conf", 0.0) for w in words)


# ── Calibration helper (used by walkthrough / settings) ───────

def run_calibration(samples_audio, progress_cb=None):
    """
    Given a list of raw audio bytes (16-bit, 16 kHz, mono) recorded
    while the user said 'Hey Horowa', compute calibration values and save them.

    samples_audio: list of bytes objects
    progress_cb:   optional callable(pct: float, msg: str)
    """
    if not samples_audio:
        return False

    energy_values = []
    for i, audio_bytes in enumerate(samples_audio):
        rms = HorowaMic._rms_level(audio_bytes)
        energy_values.append(rms)
        if progress_cb:
            progress_cb((i + 1) / len(samples_audio), f"Analysing sample {i+1}…")

    avg_energy = sum(energy_values) / len(energy_values)
    # Set energy threshold slightly below the average so quieter attempts still trigger
    energy_threshold = max(300, int(avg_energy * 32768 * 0.6))

    calib = {
        "confidence_threshold": 0.55,   # Vosk confidence gate
        "energy_threshold":     energy_threshold,
        "samples":              len(samples_audio),
        "avg_rms":              avg_energy,
    }
    try:
        with open(CALIB_PATH, "w") as f:
            json.dump(calib, f, indent=2)
        print(f"[CALIB] Saved: {calib}")
        return True
    except Exception as e:
        print(f"[CALIB] Save failed: {e}")
        return False