"""Spoken replies with Piper. Runs locally on the CPU, so it uses no GPU memory."""

import os
import re
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_VOICES = {"en": "en_US-ryan-medium", "hi": "hi_IN-pratham-medium"}
ON_SCREEN = {"en": "The full answer is on screen.", "hi": "पूरा जवाब स्क्रीन पर है।"}
CODE_NOTE = {"en": "I have put the code on screen.", "hi": "कोड स्क्रीन पर है।"}

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_LATIN = re.compile(r"[A-Za-z]")


def sentence_lang(sentence: str) -> str:
    """'hi' for Devanagari text, 'en' for everything else (including Hinglish in Roman letters)."""
    hindi = len(_DEVANAGARI.findall(sentence))
    latin = len(_LATIN.findall(sentence))
    return "hi" if hindi > latin else "en"


def spoken_segments(reply: str, max_chars: int = 1500) -> list[tuple[str, str]]:
    """Turn a reply into [(language, text)] to read aloud.

    Markdown and code are not read out (main.py first rewrites code replies into a spoken
    summary; the code note below is only a fallback). Replies up to max_chars are read in
    full; longer ones are cut with a note that the full answer is on screen.
    """
    text = reply or ""
    has_code = "```" in text
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"^\s*\d+[.)]\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-•*]\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"[*#>|]+", " ", text).replace("_", " ")
    text = re.sub(r"([^\s.!?।:,;])[ \t]*\n+", r"\1. ", text)  # a line break becomes a pause
    text = re.sub(r"\s+", " ", text).strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?।])\s+", text) if s.strip()]

    chosen: list[str] = []
    total = 0
    truncated = False
    for sentence in sentences:
        if chosen and total + len(sentence) > max_chars:
            truncated = True
            break
        if not chosen and len(sentence) > max_chars:
            sentence = sentence[:max_chars].rsplit(" ", 1)[0]
            truncated = True
        chosen.append(sentence)
        total += len(sentence)

    note_lang = sentence_lang(chosen[0]) if chosen else "en"
    if has_code:
        chosen.append(CODE_NOTE[note_lang])
    elif truncated:
        chosen.append(ON_SCREEN[note_lang])

    segments: list[tuple[str, str]] = []
    for sentence in chosen:
        lang = sentence_lang(sentence)
        if segments and segments[-1][0] == lang:
            segments[-1] = (lang, segments[-1][1] + " " + sentence)
        else:
            segments.append((lang, sentence))
    return segments


class TextToSpeech:
    def __init__(self) -> None:
        self.voices = {
            "en": os.getenv("JARVIS_TTS_VOICE_EN", DEFAULT_VOICES["en"]),
            "hi": os.getenv("JARVIS_TTS_VOICE_HI", DEFAULT_VOICES["hi"]),
        }
        folder = Path(os.getenv("JARVIS_TTS_DIR", "voices"))
        self.folder = folder if folder.is_absolute() else PROJECT_ROOT / folder
        self.max_chars = int(os.getenv("JARVIS_TTS_MAX_CHARS", "1500"))
        self._loaded: dict = {}

    def _download(self, name: str) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        print(f"Downloading voice {name} (one time only)...")
        subprocess.run(
            [sys.executable, "-m", "piper.download_voices", name, "--download-dir", str(self.folder)],
            check=True,
        )

    def _voice(self, lang: str):
        if lang not in self._loaded:
            from piper import PiperVoice

            name = self.voices[lang]
            path = self.folder / f"{name}.onnx"
            if not path.exists():
                self._download(name)
            self._loaded[lang] = PiperVoice.load(str(path))
        return self._loaded[lang]

    def preload(self) -> None:
        """Load both voices now so the first reply is not delayed."""
        for lang in self.voices:
            self._voice(lang)

    def speak(self, reply: str) -> None:
        import numpy as np
        import sounddevice as sd

        try:
            for lang, text in spoken_segments(reply, self.max_chars):
                chunks = list(self._voice(lang).synthesize(text))
                if not chunks:
                    continue
                audio = np.concatenate(
                    [np.frombuffer(c.audio_int16_bytes, dtype=np.int16) for c in chunks]
                )
                sd.play(audio, chunks[0].sample_rate)
                sd.wait()
        except KeyboardInterrupt:
            sd.stop()
