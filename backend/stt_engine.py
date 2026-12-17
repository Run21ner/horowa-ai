"""
backend/stt_engine.py — shared speech-to-text transcription logic

Used by:
  - api_stt.py    (one-shot REST transcribe for the chat textbox mic button)
  - ws_handlers.py (socket-based transcribe for full voice mode)

Both paths now go through one implementation and one config key
(stt_mode: "local" | "cloud") instead of each having their own copy.
"""

import os
import threading
from manager import load_config, VOSK_MODEL_DIR

_model_cache = {}
_model_cache_lock = threading.Lock()


def decode_to_pcm16(raw_bytes):
    """Browser-recorded audio (webm/opus, ogg, wav, ...) -> raw 16-bit/16kHz mono PCM."""
    from pydub import AudioSegment
    import io
    audio = AudioSegment.from_file(io.BytesIO(raw_bytes))
    audio = audio.set_frame_rate(16000).set_channels(1).set_sample_width(2)
    return audio.raw_data


def get_stt_mode():
    return load_config().get("stt_mode", "local")


def get_custom_model_path():
    return load_config().get("stt_custom_model_path", "") or None


def _try_local(pcm16_bytes):
    try:
        import vosk, json
        model_dir = os.path.realpath(get_custom_model_path() or VOSK_MODEL_DIR)
        if not os.path.isdir(model_dir):
            return None
        with _model_cache_lock:
            model = _model_cache.get(model_dir)
            if model is None:
                model = vosk.Model(model_dir)
                _model_cache[model_dir] = model
        rec = vosk.KaldiRecognizer(model, 16000)
        rec.SetWords(False)
        rec.AcceptWaveform(pcm16_bytes)
        result = json.loads(rec.FinalResult())
        return result.get("text", "").strip()
    except Exception as e:
        print(f"[STT] local engine failed: {e}")
        return None


def _try_cloud(pcm16_bytes):
    try:
        import speech_recognition as sr
        r = sr.Recognizer()
        audio = sr.AudioData(pcm16_bytes, 16000, 2)
        return r.recognize_google(audio).strip()
    except Exception as e:
        print(f"[STT] cloud engine failed: {e}")
        return None


def transcribe(pcm16_bytes, mode=None):
    """Transcribe honoring stt_mode, falling back to the other engine if
    the preferred one errors or isn't installed. Returns "" on total failure."""
    mode = mode or get_stt_mode()
    if mode == "cloud":
        text = _try_cloud(pcm16_bytes)
        if text is None:
            text = _try_local(pcm16_bytes)
    else:
        text = _try_local(pcm16_bytes)
        if text is None:
            text = _try_cloud(pcm16_bytes)
    return text or ""
