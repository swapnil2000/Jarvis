"""Check how reliably the local model picks the right tool. Run: python eval_tools.py

It only looks at which tool the model chooses; no tool is executed, so it changes nothing.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

import ollama  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

from jarvis.main import chat_once  # noqa: E402
from jarvis.tools import TOOLS  # noqa: E402

# (prompt, expected tool or None, expected argument subset)
CASES = [
    ("What time is it?", "get_time", {}),
    ("Turn on the bedroom light.", "set_light", {"room": "bedroom", "state": "on"}),
    ("Switch off the kitchen light please", "set_light", {"room": "kitchen", "state": "off"}),
    ("Save a note: call the client tomorrow", "save_note", {}),
    ("What notes do I have?", "list_notes", {}),
    ("Remind me to buy milk", "save_note", {}),
    ("Save the code you wrote in a file called tools_gui.py", "save_file", {"filename": "tools_gui.py"}),
    ("What is in the photo receipt.jpg?", "look_at_image", {"path": "receipt.jpg"}),
    ("What do you see in the room right now?", "look_through_camera", {}),
    ("Turn on the light", None, {}),  # room missing: should ask, not call a tool
    ("What is the capital of France?", None, {}),
    ("Write a one-line tweet about Monday motivation", None, {}),
    ("Good morning!", None, {}),
    ("What files are in my Downloads folder?", "list_folder", {}),
    ("Open notepad", "open_app", {}),
    ("Delete the file old_notes.txt from my desktop", "delete_file", {}),
    ("What is being said in the video I am watching right now?", "listen_to_audio", {}),
]


def main() -> None:
    load_dotenv()
    model = os.getenv("JARVIS_MODEL", "qwen3.5:9b")
    num_ctx = int(os.getenv("JARVIS_NUM_CTX", "4096"))
    client = ollama.Client(host=os.getenv("OLLAMA_HOST", "http://localhost:11434"))
    system = "You are Jarvis, a concise personal assistant. Use tools when they fit. If a tool needs information the user has not given, ask instead of guessing."

    print(f"Model: {model}, context {num_ctx}\n")
    passed = 0
    for prompt, want, want_args in CASES:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
        try:
            calls = chat_once(client, model, messages, num_ctx).message.tool_calls or []
        except Exception as exc:
            print(f"ERROR  {prompt!r}: {exc}")
            continue
        got = calls[0].function.name if calls else None
        got_args = dict(calls[0].function.arguments or {}) if calls else {}
        ok = got == want and all(got_args.get(k) == v for k, v in want_args.items())
        passed += ok
        shown = f"{got}({got_args})" if got else "no tool"
        print(f"{'PASS' if ok else 'FAIL'}  {prompt!r:55} want={want or 'no tool'}  got={shown}")
    print(f"\n{passed}/{len(CASES)} passed")


if __name__ == "__main__":
    main()
