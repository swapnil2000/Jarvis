"""Speaker verification: only enrolled voices may approve actions.

Uses a small speaker-embedding model (wespeaker ResNet34, ~26 MB, runs on the CPU through
sherpa-onnx). Only the numeric voiceprint is stored (data/voiceprints.npz), never the audio.
A voiceprint can be fooled by a recording or a cloned voice, so treat it as a convenience
lock, not strong security. Risky actions add a spoken challenge on top (see approve.py).
"""

import os
import urllib.request
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16000
MODEL_NAME = "wespeaker_en_voxceleb_resnet34.onnx"
MODEL_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/" + MODEL_NAME
MIN_SECONDS = 1.0  # shorter clips give unreliable scores

# (sentence, how to read it in Roman letters or "") - 4 English, 4 Hindi, so each person's voice is
# captured in both languages. Anyone who cannot read Devanagari can read the Roman line instead.
ENROLL_PHRASES = [
    ("Hey Jarvis, this is my voice and I give you permission to help me.", ""),
    ("The quick brown fox jumps over the lazy dog near the river bank.", ""),
    ("Please open the file and tell me what is inside it.", ""),
    ("Yes, go ahead and do it, I am happy for you to continue.", ""),
    ("जार्विस, यह मेरी आवाज़ है, मुझे अनुमति देने का अधिकार है।", "Jarvis, yeh meri awaaz hai, mujhe anumati dene ka adhikar hai."),
    ("आज मौसम बहुत अच्छा है और मैं अपना काम पूरा करना चाहता हूँ।", "Aaj mausam bahut achha hai aur main apna kaam poora karna chahta hoon."),
    ("हाँ जार्विस, कर दो, मुझे यह काम अभी करवाना है।", "Haan Jarvis, kar do, mujhe yeh kaam abhi karwana hai."),
    ("ठीक है, आगे बढ़ो और फ़ाइल खोलकर मुझे बताओ कि उसमें क्या है।", "Theek hai, aage badho aur file kholkar mujhe batao ki usme kya hai."),
]


def _root() -> Path:
    return Path(__file__).resolve().parents[2]


def _data_file() -> Path:
    base = Path(os.getenv("JARVIS_DATA_DIR", "data"))
    if not base.is_absolute():
        base = _root() / base
    base.mkdir(parents=True, exist_ok=True)
    return base / "voiceprints.npz"


def _model_path() -> Path:
    base = Path(os.getenv("JARVIS_TTS_DIR", "voices"))
    if not base.is_absolute():
        base = _root() / base
    base.mkdir(parents=True, exist_ok=True)
    return base / MODEL_NAME


def cosine(a, b) -> float:
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))


class SpeakerVerifier:
    def __init__(self, threshold: float | None = None):
        import sherpa_onnx

        self.threshold = threshold if threshold is not None else float(os.getenv("JARVIS_VOICE_THRESHOLD", "0.5"))
        path = _model_path()
        if not path.exists():
            print("Downloading the voice-recognition model (26 MB, one time)...")
            urllib.request.urlretrieve(MODEL_URL, path)
        config = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(path), num_threads=2, debug=False, provider="cpu")
        if not config.validate():
            raise RuntimeError(f"voice model is invalid: {path}")
        self.extractor = sherpa_onnx.SpeakerEmbeddingExtractor(config)
        self.profiles: dict[str, np.ndarray] = {}
        self._load()

    # ---- storage -------------------------------------------------------
    def _load(self) -> None:
        file = _data_file()
        if file.exists():
            with np.load(file) as data:
                self.profiles = {k: data[k] for k in data.files}

    def _save(self) -> None:
        np.savez(_data_file(), **self.profiles)

    def names(self) -> list[str]:
        return sorted(self.profiles)

    # ---- embeddings ----------------------------------------------------
    def embed(self, audio) -> np.ndarray:
        audio = np.ascontiguousarray(audio, dtype=np.float32)
        stream = self.extractor.create_stream()
        stream.accept_waveform(sample_rate=SAMPLE_RATE, waveform=audio)
        stream.input_finished()
        return np.array(self.extractor.compute(stream), dtype=np.float32)

    def enroll(self, name: str, clips: list) -> int:
        """Store the average voiceprint of the usable clips. Returns how many were used."""
        good = [self.embed(c) for c in clips if len(c) >= MIN_SECONDS * SAMPLE_RATE]
        if len(good) < 3:
            raise ValueError("need at least 3 clips of 1 second or more")
        # Drop clips that disagree with the rest (cough, other person, noise).
        mean = np.mean(good, axis=0)
        keep = [e for e in good if cosine(e, mean) >= 0.4] or good
        self.profiles[name] = np.mean(keep, axis=0)
        self._save()
        return len(keep)

    def similar_to(self, name: str) -> list[tuple[str, float]]:
        """Other enrolled people whose voiceprint is close to this one (they could be mixed up)."""
        me = self.profiles.get(name)
        if me is None:
            return []
        return [(n, cosine(me, ref)) for n, ref in self.profiles.items()
                if n != name and cosine(me, ref) >= self.threshold]

    def forget(self, name: str) -> bool:
        if name in self.profiles:
            del self.profiles[name]
            self._save()
            return True
        return False

    # ---- checking ------------------------------------------------------
    def identify(self, audio) -> tuple[str | None, float]:
        """Best matching enrolled name and its score (name is None if below the threshold)."""
        if not self.profiles or len(audio) < MIN_SECONDS * SAMPLE_RATE:
            return None, 0.0
        emb = self.embed(audio)
        best_name, best = None, -1.0
        for name, ref in self.profiles.items():
            score = cosine(emb, ref)
            if score > best:
                best_name, best = name, score
        return (best_name if best >= self.threshold else None), best
