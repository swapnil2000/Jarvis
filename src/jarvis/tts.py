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


def _tail_seconds() -> float:
    """Silence played after the last word, so Bluetooth delay never cuts it off (JARVIS_TTS_TAIL_SECONDS)."""
    return float(os.getenv("JARVIS_TTS_TAIL_SECONDS", "1.0"))


SUMMARY_INTRO = {"en": "Here is the summary of your question.", "hi": "आपके सवाल का सारांश यह है।"}
SUMMARY_OUTRO = {"en": "The full answer is on screen. Ask me for the detailed answer if you want it read out.",
                 "hi": "पूरा जवाब स्क्रीन पर है। अगर पूरा सुनना हो तो डिटेल में बताने को कहिए।"}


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
                rate = chunks[0].sample_rate
                audio = np.concatenate([audio, np.zeros(int(_tail_seconds() * rate), dtype=np.int16)])  # last word is not cut
                sd.play(audio, rate)
                sd.wait()
        except KeyboardInterrupt:
            sd.stop()


class StreamSpeaker:
    """Speaks a reply while it is still being written, and stops when you start talking over it.

    Use: begin(), feed(text) for each piece the model writes, then end(). feed() cuts the text into sentences, a
    background thread turns each into speech, and another plays it, so the first sentence is heard after about a second
    instead of after the whole reply. Code blocks are not read. With barge-in on, the microphone is watched while
    Jarvis talks; if you speak, Jarvis stops, and end() returns the start of what you said so nothing is lost.
    """

    END = re.compile(r"(?<=[.!?।])\s+|\n+")

    def __init__(self, tts: "TextToSpeech", barge_in: bool = True) -> None:
        self.tts = tts
        self.barge_in = barge_in
        self.stop_evt = None
        self.interrupted = False
        self.spoke = False

    # -- turn lifecycle --------------------------------------------------------------------------------------
    def begin(self, force: bool = False) -> None:
        """force=True speaks everything, however long (used when you ask for the detailed answer)."""
        import queue
        import threading

        self.summary_chars = int(os.getenv("JARVIS_SUMMARY_CHARS", "400"))
        self.mode = "speak" if force or self.summary_chars <= 0 else "hold"  # hold -> speak (short) or long
        self.held: list[str] = []
        self.summary = ""

        self.buf, self.pending, self.in_code = "", "", False
        self.spoke, self.interrupted, self.prefix = False, False, None
        self._queued = False
        self.synth_q: queue.Queue = queue.Queue()
        self.audio_q: queue.Queue = queue.Queue()
        self.stop_evt = threading.Event()
        self.playing = threading.Event()
        self.finished = threading.Event()
        self.monitor_done = threading.Event()
        self._threads = [threading.Thread(target=self._synth_loop, daemon=True),
                         threading.Thread(target=self._play_loop, daemon=True)]
        if self.barge_in:
            self._threads.append(threading.Thread(target=self._monitor_loop, daemon=True))
        else:
            self.monitor_done.set()
        for t in self._threads:
            t.start()

    def feed(self, text: str) -> None:
        self.buf += text
        while True:
            if self.in_code:
                i = self.buf.find("```")
                if i < 0:
                    self.buf = self.buf[-2:]  # a fence may be split across pieces
                    return
                self.in_code, self.buf = False, self.buf[i + 3:]
                continue
            i = self.buf.find("```")
            if i >= 0:
                self._take(self.buf[:i], final=True)
                self.in_code, self.buf = True, self.buf[i + 3:]
                continue
            break
        parts = self.END.split(self.buf)
        if len(parts) > 1:
            for sentence in parts[:-1]:
                self._take(sentence)
            self.buf = parts[-1]

    def say(self, text: str) -> None:
        """Speak a short line right away (for example 'Let me check.')."""
        self._emit(text, final=True)

    def drain(self) -> None:
        """Wait until everything queued so far has been spoken (used before asking permission)."""
        import time

        if not self.in_code:
            self._take(self.buf, final=True)
        self.buf = ""
        self.release()
        self.monitor_done.set()  # free the microphone for the spoken yes/no
        deadline = time.time() + 40
        while time.time() < deadline and not self.stop_evt.is_set():
            if self.synth_q.empty() and self.audio_q.empty() and not self.playing.is_set():
                time.sleep(0.15)  # the player may be between two sentences
                if self.synth_q.empty() and self.audio_q.empty() and not self.playing.is_set():
                    return
            time.sleep(0.05)

    def end(self, summarize=None):
        """Finish speaking. Returns (interrupted, audio of the user's first words or None).

        A long answer was held back; summarize(text) turns it into a short spoken summary (key numbers kept).
        """
        if self.in_code:
            self.buf = ""
        self._take(self.buf, final=True)
        self.buf = ""
        self.release()
        if self.mode == "long" and summarize and not self.interrupted:
            text = " ".join(self.held)
            try:
                self.summary = (summarize(text) or "").strip()
            except Exception as exc:
                print(f"(could not summarise: {exc})")
            lang = sentence_lang(text)
            if self.summary:
                self._emit(f"{SUMMARY_INTRO[lang]} {self.summary} {SUMMARY_OUTRO[lang]}", final=True)
            else:  # no summary possible: read the beginning instead of staying silent
                self._emit(" ".join(self.held)[: self.summary_chars], final=True)
        elif self.mode == "long" and not self.interrupted:
            self._emit(" ".join(self.held)[: self.summary_chars], final=True)
        self.synth_q.put(None)
        while not (self.finished.is_set() or self.stop_evt.is_set()):
            self.finished.wait(0.05)
        self.monitor_done.set()  # tells the microphone watcher to close
        for t in self._threads:
            t.join(timeout=2)
        return self.interrupted, self.prefix

    # -- internals ---------------------------------------------------------------------------------------------
    def _take(self, text: str, final: bool = False) -> None:
        """Gate: short answers are spoken; a long one is held back so it can be summarised instead."""
        if self.mode == "speak":
            self._emit(text, final)
            return
        if text.strip():
            self.held.append(text.strip())
        if self.mode == "hold" and len(" ".join(self.held)) > self.summary_chars:
            self.mode = "long"

    def release(self) -> None:
        """The answer so far is short enough: speak what was held back."""
        if self.mode != "hold":
            return
        if not self.in_code and self.buf.strip():
            self.held.append(self.buf.strip())
            self.buf = ""
        self.mode = "speak"
        held, self.held = self.held, []
        for text in held:
            self._emit(text)
        self._emit("", final=True)

    def _emit(self, text: str, final: bool = False) -> None:
        self.pending = (self.pending + " " + text).strip() if text.strip() else self.pending
        limit = 14 if not self.spoke and not self._queued else 45
        if self.pending and (final or len(self.pending) >= limit):
            chunk, self.pending = self.pending, ""
            for lang, part in spoken_segments(chunk, 100000):
                self._queued = True
                self.synth_q.put((lang, part))

    def _synth_loop(self) -> None:
        import numpy as np

        while True:
            item = self.synth_q.get()
            if item is None or self.stop_evt.is_set():
                self.audio_q.put(None)
                return
            lang, text = item
            try:
                chunks = list(self.tts._voice(lang).synthesize(text))
            except Exception as exc:
                print(f"(speech failed: {exc})")
                continue
            if chunks:
                audio = np.concatenate([np.frombuffer(c.audio_int16_bytes, dtype=np.int16) for c in chunks])
                self.audio_q.put((audio, chunks[0].sample_rate))

    def _play_loop(self) -> None:
        import time

        import numpy as np

        import sounddevice as sd

        while True:
            item = self.audio_q.get()
            if item is None or self.stop_evt.is_set():
                if item is None and self.spoke and not self.stop_evt.is_set():
                    sd.play(np.zeros(int(_tail_seconds() * 16000), dtype=np.int16), 16000)  # keeps the last word
                    time.sleep(_tail_seconds())
                sd.stop()
                self.playing.clear()
                self.finished.set()
                return
            audio, rate = item
            self.spoke = True
            self.playing.set()
            sd.play(audio, rate)
            end_at = time.time() + len(audio) / rate + 0.25
            while time.time() < end_at and not self.stop_evt.is_set():
                time.sleep(0.02)
            if self.stop_evt.is_set():
                sd.stop()
            self.playing.clear()

    def _monitor_loop(self) -> None:
        """Watch the microphone while Jarvis talks; if you speak, stop Jarvis and keep what you said."""
        import numpy as np
        import sounddevice as sd

        from jarvis.audio import input_device

        threshold = float(os.getenv("JARVIS_BARGE_THRESHOLD", "0.05"))
        need = int(os.getenv("JARVIS_BARGE_CHUNKS", "8"))  # 8 x 30 ms of loud sound in a row
        chunk, run, kept = 480, 0, []
        try:
            with sd.InputStream(samplerate=16000, channels=1, dtype="float32", blocksize=chunk,
                                device=input_device()) as stream:
                while not self.monitor_done.is_set() and not self.stop_evt.is_set():
                    data, _ = stream.read(chunk)
                    data = data.flatten()
                    if not self.playing.is_set():
                        run, kept = 0, []
                        continue
                    if float(np.sqrt(np.mean(data ** 2))) > threshold:
                        run += 1
                        kept.append(data)
                        if run >= need:
                            self.interrupted = True
                            self.prefix = np.concatenate(kept)
                            self.stop_evt.set()
                            return
                    else:
                        run, kept = 0, []
        except Exception:
            return  # no microphone access while speaking: simply no barge-in
