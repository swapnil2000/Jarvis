"""Tools the local model can call. All of them are simulated or file-based for now."""

import json
import os
import unicodedata
from datetime import datetime
from pathlib import Path

ROOMS = ["bedroom", "living_room", "kitchen", "garage"]


ROOM_WORDS = {
    "bedroom": ["बेडरूम", "बैडरूम", "शयनकक्ष", "सोने का कमरा", "सोने के कमरे"],
    "living_room": ["लिविंग रूम", "लिविंगरूम", "ड्राइंग रूम", "ड्रॉइंग रूम", "बैठक", "हॉल", "lounge", "hall", "drawing room"],
    "kitchen": ["किचन", "रसोई", "रसोईघर", "rasoi"],
    "garage": ["गैराज", "गराज", "गेराज"],
}


def room_named(room: str, text: str) -> bool:
    """True if the user's own words name this room (models sometimes guess one)."""
    text = unicodedata.normalize("NFC", (text or "").lower())
    words = {room, room.replace("_", " "), room.replace("_", "")}
    words |= set(ROOM_WORDS.get(room, []))
    return any(unicodedata.normalize("NFC", w.lower()) in text for w in words)


# Tools listed here ask for a yes/no before running. Empty for now because the
# light is simulated; add "set_light" once it switches real hardware.
CONFIRM_FIRST: set[str] = set()

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_time",
            "description": "Get the current local date and time.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_light",
            "description": "Turn a room's light on or off. Only call this when the room is known; otherwise ask the user which room.",
            "parameters": {
                "type": "object",
                "properties": {
                    "room": {"type": "string", "enum": ROOMS},
                    "state": {"type": "string", "enum": ["on", "off"]},
                },
                "required": ["room", "state"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "save_note",
            "description": "Save a short note or reminder for the user.",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string", "description": "The note text."}},
                "required": ["text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_notes",
            "description": "List the notes the user has saved, and the file they are stored in.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _data_dir() -> Path:
    path = Path(os.getenv("JARVIS_DATA_DIR", "data"))
    if not path.is_absolute():
        path = PROJECT_ROOT / path  # same place whichever folder Jarvis starts from
    path.mkdir(parents=True, exist_ok=True)
    return path


def _read_json(name: str, default):
    file = _data_dir() / name
    if not file.exists():
        return default
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default


def _write_json(name: str, value) -> None:
    (_data_dir() / name).write_text(json.dumps(value, indent=2), encoding="utf-8")


def get_time() -> str:
    return datetime.now().strftime("%A, %d %B %Y, %I:%M %p")


def set_light(room: str, state: str) -> str:
    if room not in ROOMS:
        return f"Error: unknown room '{room}'. Rooms: {', '.join(ROOMS)}."
    if state not in ("on", "off"):
        return "Error: state must be 'on' or 'off'."
    lights = _read_json("lights.json", {})
    lights[room] = state
    _write_json("lights.json", lights)
    return f"(simulated) {room} light is now {state}."


def save_note(text: str) -> str:
    text = str(text).strip()
    if not text:
        return "Error: the note is empty."
    notes = _read_json("notes.json", [])
    notes.append({"time": datetime.now().isoformat(timespec="seconds"), "text": text})
    _write_json("notes.json", notes)
    return f"Saved note #{len(notes)} in {_data_dir() / 'notes.json'}."


def list_notes() -> str:
    notes = _read_json("notes.json", [])
    if not notes:
        return "No notes saved."
    lines = "\n".join(f"{i}. {n['text']} ({n['time']})" for i, n in enumerate(notes, 1))
    return f"{lines}\n(Stored in {_data_dir() / 'notes.json'})"


_REGISTRY = {
    "get_time": get_time,
    "set_light": set_light,
    "save_note": save_note,
    "list_notes": list_notes,
}


def run_tool(name: str, arguments: dict | None) -> str:
    """Run a tool by name. Always returns a string, even on bad input."""
    func = _REGISTRY.get(name)
    if func is None:
        return f"Error: unknown tool '{name}'. Available: {', '.join(_REGISTRY)}."
    try:
        return func(**(arguments or {}))
    except TypeError as exc:
        return f"Error: bad arguments for {name}: {exc}"
    except Exception as exc:  # keep the chat alive whatever a tool does
        return f"Error while running {name}: {exc}"
