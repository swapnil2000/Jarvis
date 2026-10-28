"""Terminal chat with a local Ollama model, optionally using voice input."""

import argparse
import os

import ollama
from dotenv import load_dotenv


def main() -> None:
    parser = argparse.ArgumentParser(description="Jarvis local assistant")
    parser.add_argument(
        "--voice", action="store_true", help="speak instead of typing (push-to-talk)"
    )
    args = parser.parse_args()

    load_dotenv()
    host = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    model = os.getenv("JARVIS_MODEL", "llama3.1:8b")
    system = os.getenv(
        "JARVIS_SYSTEM_PROMPT",
        "You are Jarvis, a concise and helpful personal assistant.",
    )

    stt = None
    if args.voice:
        from jarvis.stt import SpeechToText

        print("Loading speech model...")
        stt = SpeechToText()
        print(f"Speech model ready on {stt.device}.")

    client = ollama.Client(host=host)
    messages = [{"role": "system", "content": system}]
    print(f"Jarvis ready ({model}). Say or type 'exit' to quit.")

    while True:
        try:
            if stt:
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
        reply = ""
        print("jarvis> ", end="", flush=True)
        for chunk in client.chat(model=model, messages=messages, stream=True):
            piece = chunk["message"]["content"]
            reply += piece
            print(piece, end="", flush=True)
        print()
        messages.append({"role": "assistant", "content": reply})


if __name__ == "__main__":
    main()
