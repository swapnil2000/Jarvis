"""Push-to-talk speech to text using faster-whisper (runs locally)."""

import os
import queue

SAMPLE_RATE = 16000


class SpeechToText:
    def __init__(self, model_size: str | None = None, device: str | None = None):
        # Imported here so text-only mode works without the voice dependencies.
        from faster_whisper import WhisperModel

        model_size = model_size or os.getenv("JARVIS_STT_MODEL", "small")
        device = device or os.getenv("JARVIS_STT_DEVICE", "auto")
        if device == "auto":
            device = "cuda" if _cuda_available() else "cpu"
        compute_type = "float16" if device == "cuda" else "int8"
        self.model = WhisperModel(model_size, device=device, compute_type=compute_type)
        self.device = device

    def record(self):
        """Record from the default microphone: Enter to start, Enter to stop."""
        import numpy as np
        import sounddevice as sd

        frames: queue.Queue = queue.Queue()

        def callback(indata, _frames, _time, _status):
            frames.put(indata.copy())

        input("Press Enter to start speaking...")
        with sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="float32", callback=callback
        ):
            input("Recording... press Enter to stop.")

        chunks = []
        while not frames.empty():
            chunks.append(frames.get())
        if not chunks:
            return np.zeros(0, dtype="float32")
        return np.concatenate(chunks).flatten()

    def transcribe(self, audio) -> str:
        if len(audio) == 0:
            return ""
        segments, _info = self.model.transcribe(audio, language=None, vad_filter=True)
        return " ".join(s.text.strip() for s in segments).strip()

    def listen(self) -> str:
        return self.transcribe(self.record())


def _cuda_available() -> bool:
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False
