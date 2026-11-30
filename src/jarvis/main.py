"""Terminal chat with a local Ollama model: tool calling, optional voice input."""

import argparse
import os
import re

import ollama
from dotenv import load_dotenv

from jarvis.tools import CONFIRM_FIRST, TOOLS, room_named, run_tool

MAX_HISTORY = 40


def clean(text: str) -> str:
    """Drop <think>...</think> blocks some models put in the reply."""
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL).strip()


def trim(messages: list) -> list:
    """Keep the system prompt plus the latest turns, starting at a user message."""
    if len(messages) <= MAX_HISTORY:
        return messages
    tail = messages[-(MAX_HISTORY - 1):]
    while tail and not (isinstance(tail[0], dict) and tail[0].get("role") == "user"):
        tail = tail[1:]
    return [messages[0]] + tail


def chat_once(client, model, messages, num_ctx):
    kwargs = {"model": model, "messages": messages, "tools": TOOLS,
              "options": {"num_ctx": num_ctx}}
    if model.startswith("qwen3"):
        kwargs["think"] = False  # skip slow reasoning output
    return client.chat(**kwargs)


def last_user(messages: list) -> str:
    """Text of the most recent user message."""
    for m in reversed(messages):
        if isinstance(m, dict) and m.get("role") == "user":
            return str(m.get("content", ""))
    return ""


def _role_content(m) -> tuple[str, str]:
    if isinstance(m, dict):
        return m.get("role", ""), str(m.get("content") or "")
    return getattr(m, "role", ""), str(getattr(m, "content", "") or "")


def last_saveable(messages: list) -> str:
    """Code from the latest assistant reply that has a code block (the longest block),
    else the text of the latest assistant reply. Lets save_file write the exact code
    Jarvis already showed, instead of the model retyping it."""
    texts = [c for r, c in map(_role_content, messages) if r == "assistant" and c.strip()]
    for text in reversed(texts):
        blocks = re.findall(r"```[^\n`]*\n(.*?)```", text, flags=re.DOTALL)
        if blocks:
            return max(blocks, key=len).strip("\n")
    return clean(texts[-1]) if texts else ""


def respond(client, model, messages, num_ctx, max_steps, confirm=input) -> str:
    """Send the conversation, run any tool calls, return the final reply text."""
    for _ in range(max_steps):
        msg = chat_once(client, model, messages, num_ctx).message
        messages.append(msg)
        calls = msg.tool_calls or []
        if not calls:
            return clean(msg.content)
        for call in calls:
            name, args = call.function.name, dict(call.function.arguments or {})
            if name == "set_light" and not room_named(str(args.get("room", "")), last_user(messages)):
                result = ("Error: the user did not say which room. Do not guess; "
                          "ask the user which room they mean.")
            elif name in CONFIRM_FIRST and confirm(f"  allow {name}({args})? [y/N] ").lower() != "y":
                result = "The user declined this action."
            else:
                if name == "save_file" and not str(args.get("content", "")).strip():
                    args["content"] = last_saveable(messages)
                result = run_tool(name, args)
            shown = {k: (v[:60] + "..." if isinstance(v, str) and len(v) > 60 else v) for k, v in args.items()}
            print(f"  [tool] {name}({shown}) -> {result}")
            messages.append({"role": "tool", "tool_name": name, "content": result})
    return "I stopped because I was calling tools too many times in a row."


def main() -> None:
    parser = argparse.ArgumentParser(description="Jarvis local assistant")
    parser.add_argument(
        "--voice", action="store_true", help="speak instead of typing (push-to-talk)"
    )
    parser.add_argument("--speak", action="store_true", help="read replies aloud (on by default with --voice)")
    parser.add_argument("--wake", action="store_true", help="wait for 'Hey Jarvis' instead of pressing Enter (use with --voice)")
    parser.add_argument("--mute", action="store_true", help="do not read replies aloud")
    args = parser.parse_args()

    load_dotenv()
    host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    model = os.getenv("JARVIS_MODEL", "qwen3.5:9b")
    num_ctx = int(os.getenv("JARVIS_NUM_CTX", "4096"))
    max_steps = int(os.getenv("JARVIS_MAX_TOOL_STEPS", "5"))
    system = os.getenv(
        "JARVIS_SYSTEM_PROMPT",
        "You are Jarvis, a concise and helpful personal assistant. "
        "Use tools when they fit the request. If a tool needs information the user "
        "has not given (for example which room), ask instead of guessing. "
        "Reply in the same language and style as the user's latest message: "
        "English for English, Hindi for Hindi, Hinglish for Hinglish. "
        "When the user writes Hindi in Devanagari, answer in Devanagari; "
        "when the user writes Hinglish in Roman letters, answer in Roman letters. "
        "Notes are saved locally in notes.json in the Jarvis data folder, not in any notes app.",
    )

    # Always added, even when JARVIS_SYSTEM_PROMPT is overridden in .env
    system += (" When the user asks to save code or text to a file (.py, .txt, ...), call save_file with "
               "the file name and leave content empty, so the code you already wrote is saved exactly. "
               "Never tell the user to copy and paste it themselves. "
               "When the user asks about a photo or image file, call look_at_image with its name or path, "
               "then answer in the user's language using what the tool returned. Never invent what is in an image.")

    stt = None
    if args.voice:
        from jarvis.stt import SpeechToText

        print("Loading speech model...")
        stt = SpeechToText()
        print(f"Speech model ready on {stt.device}.")

    tts = None
    if (args.speak or args.voice) and not args.mute:
        from jarvis.tts import TextToSpeech

        print("Loading voices...")
        try:
            tts = TextToSpeech()
            tts.preload()
            print("Voices ready.")
        except Exception as exc:
            tts = None
            print(f"Spoken replies are off: {exc}")

    wake = None
    if args.wake and stt:
        from jarvis.wake import WakeWord

        print("Loading wake word...")
        try:
            wake = WakeWord()
            print("Wake word ready: say 'Hey Jarvis'.")
        except Exception as exc:
            print(f"Wake word is off, using Enter to talk: {exc}")
    greeting = os.getenv("JARVIS_GREETING", "What can I help you with?")
    follow_up = False  # after a reply, keep listening a few seconds without the wake word
    follow_secs = float(os.getenv("JARVIS_FOLLOWUP_SECONDS", "8"))

    client = ollama.Client(host=host)
    messages = [{"role": "system", "content": system}]
    print(f"Jarvis ready ({model}, context {num_ctx}). Say or type 'exit' to quit.")

    while True:
        try:
            if stt and wake:
                if not follow_up:
                    print("Waiting for 'Hey Jarvis'...")
                    wake.wait()
                    from jarvis.wake import beep

                    beep()
                    print(f"jarvis> {greeting}")
                    if tts:
                        tts.speak(greeting)
                user = stt.listen_auto(start_timeout=follow_secs if follow_up else 8.0)
                if not user:
                    follow_up = False
                    print("(heard nothing, going back to sleep)")
                    continue
                print(f"you> {user}")
            elif stt:
                user = stt.listen()
                print(f"you> {user}")
            else:
                user = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if user.lower().strip(" .!") in {"exit", "quit"}:
            break
        if not user:
            continue

        messages.append({"role": "user", "content": user})
        messages[:] = trim(messages)
        try:
            reply = respond(client, model, messages, num_ctx, max_steps)
        except ollama.ResponseError as exc:
            print(f"jarvis> Ollama error: {exc}")
            messages.pop()
            continue
        except Exception as exc:
            print(f"jarvis> Could not reach Ollama ({exc}). Is it running?")
            messages.pop()
            continue
        print(f"jarvis> {reply}")
        follow_up = wake is not None
        if tts and reply:
            try:
                tts.speak(reply)
            except Exception as exc:
                tts = None
                print(f"(Spoken replies stopped: {exc})")


if __name__ == "__main__":
    main()
