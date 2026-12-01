"""Optional cloud writer: long, polished writing (stories, essays, articles, letters) goes to Claude.

Everything else stays on your laptop. Only the text of that one writing request is sent. It is off unless
ANTHROPIC_API_KEY is set in .env (and `pip install anthropic`). If anything fails, Jarvis falls back to the local model.
"""

import os
import re

_WRITING = re.compile(
    r"\b(write|draft|compose|create|generate)\b.{0,40}\b(story|essay|article|blog( post)?|poem|script|speech|letter|"
    r"cover letter|email|linkedin post|post|report|proposal|chapter|newsletter|case study|description|"
    r"thousand|\d{3,5}[- ]words?)\b"
    r"|\b\d{3,5}[- ]?words?\b|\b(thousand|hundred)[- ]words?\b"
    r"|\b(kahani|kavita)\b.{0,20}\b(likh|sunao)|कहानी|निबंध|लेख लिख",
    re.IGNORECASE | re.DOTALL,
)

SYSTEM = (
    "You are Jarvis's writing engine. Write exactly what the user asked, at the length they asked for (if they name "
    "a word count, reach it; it is better to be a little over than under). Make it polished and specific: concrete "
    "scenes and details, a consistent timeline, a real ending, no filler. Write in the user's language (English, "
    "Hindi in Devanagari, or Hinglish in Roman letters as they wrote). Output only the text itself, in plain "
    "paragraphs, with no preface, no notes and no questions."
)


def available() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY")) and os.getenv("JARVIS_CLOUD", "1") == "1"


def wants_cloud(text: str) -> bool:
    return available() and bool(_WRITING.search(text or ""))


def write(request: str, on_text=None, recent: str = "") -> str:
    """Stream the cloud model's answer. Calls on_text(piece) as it arrives and returns the whole text."""
    import anthropic

    client = anthropic.Anthropic()
    model = os.getenv("JARVIS_CLOUD_MODEL", "claude-sonnet-5-5")
    user = (f"Earlier in our conversation:\n{recent}\n\n" if recent else "") + f"Request: {request}"
    out = []
    with client.messages.stream(model=model, max_tokens=int(os.getenv("JARVIS_CLOUD_MAX_TOKENS", "4000")),
                                system=SYSTEM, messages=[{"role": "user", "content": user}]) as stream:
        for piece in stream.text_stream:
            out.append(piece)
            if on_text:
                on_text(piece)
    return "".join(out).strip()
