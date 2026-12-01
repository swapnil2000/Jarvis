"""Ask for permission by voice. Only enrolled voices count; silence or doubt means no."""

import random
import re

YES = {
    "yes", "yeah", "yep", "yup", "sure", "ok", "okay", "allow", "approve", "approved", "proceed",
    "go ahead", "do it", "haan", "haa", "han", "ha", "ji", "theek hai", "thik hai", "kar do", "karo",
    "हाँ", "हां", "हा", "जी", "ठीक है", "ठीक", "कर दो", "करो", "अनुमति है", "इजाज़त है",
}
NO = {
    "no", "nope", "nah", "don't", "dont", "do not", "stop", "cancel", "deny", "denied", "never",
    "nahi", "nahin", "mat", "ruko", "ruk", "band",
    "नहीं", "नही", "मत", "रुको", "रुक", "ना", "बंद",
}
DIGIT_WORDS = {"zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6",
               "seven": "7", "eight": "8", "nine": "9", "oh": "0",
               "शून्य": "0", "एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पांच": "5", "पाँच": "5",
               "छह": "6", "छः": "6", "सात": "7", "आठ": "8", "नौ": "9"}
MAX_WORDS = 8  # a long sentence is background talk, not an answer


def _words(text: str) -> list[str]:
    # Split on spaces and punctuation only: Devanagari vowel signs are not \w characters.
    return [w for w in re.split(r"[\s.,!?।;:\"“”()\[\]-]+", (text or "").lower().replace("’", "'")) if w]


def interpret(text: str) -> str:
    """'yes', 'no' or 'unclear'. Any 'no' word wins, so doubt never turns into approval."""
    words = _words(text)
    if not words or len(words) > MAX_WORDS:
        return "unclear"
    joined = " ".join(words)
    has_no = any(w in NO for w in words) or any(p in joined for p in NO if " " in p)
    has_yes = any(w in YES for w in words) or any(p in joined for p in YES if " " in p)
    if has_no:
        return "no"
    return "yes" if has_yes else "unclear"


def digits_in(text: str) -> str:
    out = []
    for w in _words(text):
        out.append(w if w.isdigit() else DIGIT_WORDS.get(w, ""))
    return "".join(out)


def describe_action(name: str, args: dict, hindi: bool = False) -> str:
    if name == "look_at_image":
        target = str(args.get("path", "")).replace("\\", "/").rsplit("/", 1)[-1]
        return f"क्या मैं {target} को देख सकता हूँ?" if hindi else f"May I look at the image {target}?"
    if name == "look_through_camera":
        return "क्या मैं कैमरा चालू करके देख सकता हूँ?" if hindi else "May I turn on the camera and look around?"
    if name == "run_file":
        target = str(args.get("filename", args.get("path", "")))
        return f"क्या मैं {target} चला दूँ?" if hindi else f"May I run {target}?"
    short = lambda v, n=110: (str(v)[:n] + "...") if len(str(v)) > n else str(v)
    if name == "run_command":
        cmd = short(args.get("command", ""))
        return f"क्या मैं यह कमांड चला दूँ: {cmd}?" if hindi else f"May I run this command: {cmd}?"
    if name == "write_file":
        return (f"क्या मैं {short(args.get('path', ''), 70)} फ़ाइल में लिख दूँ?" if hindi
                else f"May I write the file {short(args.get('path', ''), 70)}?")
    if name == "delete_file":
        return (f"क्या मैं {short(args.get('path', ''), 70)} डिलीट कर दूँ?" if hindi
                else f"May I delete {short(args.get('path', ''), 70)}?")
    if name == "open_app":
        return f"क्या मैं {short(args.get('target', ''), 70)} खोल दूँ?" if hindi else f"May I open {short(args.get('target', ''), 70)}?"
    if name in {"read_file", "list_folder", "find_files"}:
        where = short(args.get("path", args.get("name", "")), 70)
        return f"क्या मैं {where} देख सकता हूँ?" if hindi else f"May I look at {where}?"
    return f"क्या मैं {name} चला सकता हूँ?" if hindi else f"May I use {name}?"


class VoiceApproval:
    """Callable approver: approval(name, args) -> bool, spoken and heard."""

    def __init__(self, stt, tts, verifier, strict_tools=(), typed_fallback=None, say=print):
        self.stt, self.tts, self.verifier = stt, tts, verifier
        self.strict_tools = set(strict_tools)
        self.typed_fallback = typed_fallback
        self.say_text = say

    def _say(self, text: str) -> None:
        self.say_text(f"jarvis> {text}")
        if self.tts:
            self.tts.speak(text)

    def _listen(self, seconds: float = 10.0):
        audio = self.stt.record_auto(start_timeout=seconds)
        heard = self.stt.transcribe(audio) if len(audio) else ""
        return audio, heard

    def _speaker_ok(self, audio) -> bool:
        if not self.verifier:
            return True
        name, score = self.verifier.identify(audio)
        self.say_text(f"  (voice check: {name or 'not recognised'}, score {score:.2f})")
        return name is not None

    def __call__(self, name: str, args: dict, hindi: bool = False) -> bool:
        if self.verifier and not self.verifier.profiles:
            self.say_text("  No approved voice is enrolled, so I will ask you to type. "
                          "Run: run.bat --enroll YourName")
            return self.typed_fallback(name, args) if self.typed_fallback else False
        question = describe_action(name, args, hindi)
        hint = "हाँ या नहीं कहिए।" if hindi else "Say yes, go ahead, or no."
        self._say(f"{question} {hint}")
        for attempt in range(2):
            audio, heard = self._listen()
            self.say_text(f"  you> {heard or '(nothing heard)'}")
            if not heard:
                self._say("मुझे कुछ सुनाई नहीं दिया, इसलिए मैं नहीं कर रहा।" if hindi
                          else "I heard nothing, so I will not do it.")
                return False
            answer = interpret(heard)
            if answer == "unclear":
                if attempt == 0:
                    self._say("मैं समझ नहीं पाया। हाँ या नहीं?" if hindi else "I did not catch that. Yes or no?")
                    continue
                self._say("अब भी साफ़ नहीं है, इसलिए नहीं कर रहा।" if hindi
                          else "Still not clear, so I will not do it.")
                return False
            if answer == "no":
                self._say("ठीक है, नहीं करूँगा।" if hindi else "Okay, I will not do it.")
                return False
            # answer == "yes": the voice must belong to an enrolled person
            if not self._speaker_ok(audio):
                self._say("मैं केवल अनुमति प्राप्त आवाज़ से हाँ स्वीकार करता हूँ। नहीं कर रहा।" if hindi
                          else "I only accept a yes from an approved voice, so I will not do it.")
                return False
            if name in self.strict_tools and not self._challenge(hindi):
                return False
            return True
        return False

    def _challenge(self, hindi: bool) -> bool:
        """Random digits that a replayed recording cannot contain."""
        code = "".join(random.choice("123456789") for _ in range(3))
        spaced = " ".join(code)
        self._say(f"सुरक्षा के लिए यह संख्या बोलिए: {spaced}" if hindi else f"To confirm, say the number {spaced}.")
        audio, heard = self._listen(10.0)
        self.say_text(f"  you> {heard or '(nothing heard)'}")
        if digits_in(heard) == code and self._speaker_ok(audio):
            return True
        self._say("संख्या मेल नहीं खाई, नहीं कर रहा।" if hindi else "That did not match, so I will not do it.")
        return False
