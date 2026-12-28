"""Speech to text with word timings (faster-whisper)."""
import threading
import wave

import numpy as np

_models, _lock = {}, threading.Lock()


def load_wav(path):
    """Read our own 16 kHz mono WAV. This avoids faster-whisper's decoder, which breaks on some PyAV releases."""
    with wave.open(str(path), "rb") as f:
        return np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768


def transcribe(audio, model="base", device="cpu", language=None, offset=0.0, duration=0, on_progress=lambda f: None):
    """Returns (language, words); each word is {w, s, e} in source seconds."""
    from faster_whisper import WhisperModel
    with _lock:
        key = (model, device)
        if key not in _models:
            _models.clear()
            _models[key] = WhisperModel(model, device=device, compute_type="int8" if device == "cpu" else "int8_float16")
        segments, info = _models[key].transcribe(load_wav(audio), language=language or None, word_timestamps=True,
                                                 vad_filter=True, beam_size=5)
        words = []
        for seg in segments:
            for w in seg.words or []:
                if w.word.strip():
                    words.append({"w": w.word.strip(), "s": round(w.start + offset, 3), "e": round(w.end + offset, 3)})
            on_progress(min(1, seg.end / (duration or info.duration or 1)))
    return info.language, words
