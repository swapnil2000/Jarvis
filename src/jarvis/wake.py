"""Wake word ("Hey Jarvis") with openWakeWord, plus silence detection for hands-free recording.

Everything runs on the CPU, so it uses no GPU memory. Nothing is recorded or kept
until the wake word is heard.
"""

import os
import time

import numpy as np

from jarvis.audio import input_device

SAMPLE_RATE = 16000
WAKE_CHUNK = 1280  # 80 ms, the chunk size openWakeWord expects


class WakeWord:
    def __init__(self, model_name: str | None = None, threshold: float | None = None):
        import openwakeword
        from openwakeword.model import Model

        self.model_name = model_name or os.getenv("JARVIS_WAKE_MODEL", "hey_jarvis")
        self.threshold = threshold if threshold is not None else float(os.getenv("JARVIS_WAKE_THRESHOLD", "0.5"))
        try:
            openwakeword.utils.download_models([self.model_name])  # no-op if already downloaded
        except TypeError:  # older versions download everything
            openwakeword.utils.download_models()
        self.model = Model(wakeword_models=[self.model_name], inference_framework="onnx")

    def score(self, chunk_int16) -> float:
        scores = self.model.predict(chunk_int16)
        return max(scores.values()) if scores else 0.0

    def wait(self) -> None:
        """Block until the wake word is heard. Ctrl+C raises KeyboardInterrupt."""
        import sounddevice as sd

        self.model.reset()
        with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=WAKE_CHUNK,
                        device=input_device()) as stream:
            while True:
                data, _overflow = stream.read(WAKE_CHUNK)
                if self.score(data.flatten()) >= self.threshold:
                    return


class Endpointer:
    """Decides when the user has started and finished speaking, from audio energy.

    feed() takes float32 chunks (about 30 ms) and returns "waiting", "speaking",
    "done" (speech then silence) or "timeout" (nobody spoke).
    """

    def __init__(self, chunk_seconds: float = 0.03, start_timeout: float = 8.0,
                 silence_seconds: float | None = None, max_seconds: float = 30.0):
        self.chunk_seconds = chunk_seconds
        self.start_timeout = start_timeout
        self.silence_seconds = silence_seconds if silence_seconds is not None else float(os.getenv("JARVIS_SILENCE_SECONDS", "1.0"))
        self.max_seconds = max_seconds
        self.calibration: list[float] = []
        self.threshold = 0.012
        self.elapsed = 0.0
        self.silent_for = 0.0
        self.heard = False

    def feed(self, chunk) -> str:
        level = float(np.sqrt(np.mean(np.square(chunk)))) if len(chunk) else 0.0
        self.elapsed += self.chunk_seconds
        if len(self.calibration) < 10:  # first 0.3 s sets the room noise level
            self.calibration.append(level)
            if len(self.calibration) == 10:
                self.threshold = min(0.03, max(0.012, float(np.median(self.calibration)) * 3.0))  # capped so speaking right away still counts
            return "waiting"
        if level >= self.threshold:
            self.heard = True
            self.silent_for = 0.0
        elif self.heard:
            self.silent_for += self.chunk_seconds
            if self.silent_for >= self.silence_seconds:
                return "done"
        if self.elapsed >= self.max_seconds:
            return "done" if self.heard else "timeout"
        if not self.heard and self.elapsed >= self.start_timeout:
            return "timeout"
        return "speaking" if self.heard else "waiting"


def beep(freq: float = 880.0, seconds: float = 0.12) -> None:
    """Short tone so the user knows Jarvis is listening."""
    try:
        import sounddevice as sd

        t = np.linspace(0, seconds, int(SAMPLE_RATE * seconds), endpoint=False)
        tone = (0.25 * np.sin(2 * np.pi * freq * t)).astype("float32")
        sd.play(tone, SAMPLE_RATE)
        sd.wait()
    except Exception:
        pass


def record_until_silence(start_timeout: float = 8.0, prefix=None):
    """Record from the default mic: starts when you speak, stops after a pause.

    Returns an empty float32 array if nobody speaks within start_timeout seconds.
    """
    import sounddevice as sd

    chunk = int(SAMPLE_RATE * 0.03)
    endpoint = Endpointer(chunk_seconds=0.03, start_timeout=start_timeout)
    preroll: list = []  # keep a little audio before the first word
    chunks: list = []
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", blocksize=chunk,
                        device=input_device()) as stream:
        while True:
            data, _overflow = stream.read(chunk)
            data = data.flatten()
            state = endpoint.feed(data)
            if state == "timeout":
                return prefix.astype("float32") if prefix is not None and len(prefix) else np.zeros(0, dtype="float32")
            if endpoint.heard:
                chunks.extend(preroll)
                preroll = []
                chunks.append(data)
            else:
                preroll.append(data)
                preroll = preroll[-10:]  # about 0.3 s
            if state == "done":
                break
    audio = np.concatenate(chunks) if chunks else np.zeros(0, dtype="float32")
    if prefix is not None and len(prefix):  # the first words heard while Jarvis was still talking
        audio = np.concatenate([prefix.astype("float32"), audio])
    return audio
