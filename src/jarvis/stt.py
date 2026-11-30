"""Push-to-talk speech to text using faster-whisper (runs locally)."""

import os
import queue
import sys
from pathlib import Path

SAMPLE_RATE = 16000


class SpeechToText:
    def __init__(self, model_size: str | None = None, device: str | None = None):
        # Imported here so text-only mode works without the voice dependencies.
        from faster_whisper import WhisperModel

        _add_nvidia_dlls()
        model_size = model_size or os.getenv("JARVIS_STT_MODEL", "large-v3-turbo")
        device = device or os.getenv("JARVIS_STT_DEVICE", "auto")
        if device == "auto":
            device = "cuda" if _cuda_available() else "cpu"
        self.model_size = model_size
        self._load(device)

    def _load(self, device: str) -> None:
        from faster_whisper import WhisperModel

        # int8_float16 keeps Whisper around 1 GB of VRAM so the LLM stays 100% on GPU.
        compute_type = "int8_float16" if device == "cuda" else "int8"
        self.model = WhisperModel(self.model_size, device=device, compute_type=compute_type)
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

    def record_auto(self, start_timeout: float = 8.0):
        """Hands-free recording: starts when you speak, stops after a pause.

        Returns an empty array if nobody speaks within start_timeout seconds.
        """
        import numpy as np
        import sounddevice as sd

        from jarvis.wake import Endpointer

        chunk = int(SAMPLE_RATE * 0.03)
        endpoint = Endpointer(chunk_seconds=0.03, start_timeout=start_timeout)
        preroll: list = []  # keep a little audio before the first word
        chunks: list = []
        with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", blocksize=chunk) as stream:
            while True:
                data, _overflow = stream.read(chunk)
                data = data.flatten()
                state = endpoint.feed(data)
                if state == "timeout":
                    return np.zeros(0, dtype="float32")
                if endpoint.heard:
                    chunks.extend(preroll)
                    preroll = []
                    chunks.append(data)
                else:
                    preroll.append(data)
                    preroll = preroll[-10:]  # about 0.3 s
                if state == "done":
                    break
        return np.concatenate(chunks) if chunks else np.zeros(0, dtype="float32")

    def listen_auto(self, start_timeout: float = 8.0) -> str:
        return self.transcribe(self.record_auto(start_timeout))

    def transcribe(self, audio) -> str:
        if len(audio) == 0:
            return ""
        try:
            return self._run(audio)
        except RuntimeError as exc:
            # On Windows the GPU is often found but NVIDIA's cuBLAS/cuDNN DLLs are missing.
            if self.device != "cuda" or not any(k in str(exc).lower() for k in ("cublas", "cudnn", "cuda")):
                raise
            print(f"GPU speech failed ({exc}). Switching speech to CPU.")
            self._load("cpu")
            return self._run(audio)

    def _run(self, audio) -> str:
        segments, _info = self.model.transcribe(audio, language=None, vad_filter=True)
        return " ".join(s.text.strip() for s in segments).strip()

    def listen(self) -> str:
        return self.transcribe(self.record())


def _add_nvidia_dlls() -> None:
    """On Windows, make the pip-installed NVIDIA cuBLAS/cuDNN DLLs findable.

    Install them with: pip install nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*"
    """
    if sys.platform != "win32":
        return
    for base in map(Path, sys.path):
        nvidia = base / "nvidia"
        if not nvidia.is_dir():
            continue
        for bin_dir in nvidia.glob("*/bin"):
            os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")
            try:
                os.add_dll_directory(str(bin_dir))
            except OSError:
                pass


def _cuda_available() -> bool:
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False
