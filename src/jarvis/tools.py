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
CONFIRM_FIRST: set[str] = {"look_at_image"}  # reading a file on the PC always asks first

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
            "name": "save_file",
            "description": (
                "Save code or text as a real file (for example a .py or .txt file) in the Jarvis files folder. "
                "To save code or text Jarvis already wrote in this chat, leave 'content' empty: the file is "
                "filled in automatically with that exact text. Only fill 'content' for brand-new short text."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "File name with extension, e.g. tools_gui.py"},
                    "content": {"type": "string", "description": "Leave empty to save the code/text from the last reply."},
                },
                "required": ["filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "look_at_image",
            "description": (
                "Look at a photo or image file on the user's computer and describe it, read text in it, "
                "or answer a question about it. Give the file name or full path the user mentioned."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Image file name or full path, e.g. receipt.jpg"},
                    "question": {"type": "string", "description": "What to look for. Default: describe the image."},
                },
                "required": ["path"],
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


ALLOWED_EXTENSIONS = {
    ".py", ".txt", ".md", ".json", ".csv", ".html", ".css", ".js", ".ts", ".jsx", ".tsx",
    ".java", ".c", ".cpp", ".h", ".cs", ".go", ".rs", ".sql", ".yaml", ".yml", ".xml", ".ini", ".toml", ".sh",
}


def _files_dir() -> Path:
    path = Path(os.getenv("JARVIS_FILES_DIR", "files"))
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_file(filename: str, content: str = "") -> str:
    """Write text to a file inside the Jarvis files folder. Never overwrites an existing file."""
    name = Path(str(filename).strip().replace("\\", "/")).name  # no folders, no ../
    if not name or name.startswith("."):
        return "Error: give a plain file name such as tools_gui.py."
    ext = Path(name).suffix.lower()
    if not ext:
        name += ".txt"
        ext = ".txt"
    if ext not in ALLOWED_EXTENSIONS:
        return f"Error: '{ext}' files are not allowed. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}."
    content = str(content or "")
    if not content.strip():
        return "Error: there is no code or text to save yet. Ask the user what to save."
    target = _files_dir() / name
    n = 2
    while target.exists():
        target = _files_dir() / f"{Path(name).stem}_{n}{ext}"
        n += 1
    target.write_text(content.rstrip("\n") + "\n", encoding="utf-8")
    return f"Saved {len(content.splitlines())} lines to {target}"


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
MAX_IMAGE_BYTES = 20 * 1024 * 1024


def allowed_dirs() -> list[Path]:
    """Folders Jarvis may read images from. Override with JARVIS_ALLOWED_DIRS (separated by ;)."""
    raw = os.getenv("JARVIS_ALLOWED_DIRS", "")
    if raw.strip():
        dirs = [Path(p.strip().strip('"')).expanduser() for p in raw.split(os.pathsep) if p.strip()]
    else:
        home = Path.home()
        dirs = [_files_dir(), home / "Pictures", home / "Downloads", home / "Desktop"]
    return [d.resolve() for d in dirs if d.exists()]


def _find_image(path: str) -> tuple[Path | None, str]:
    """Resolve a name or path to a real file inside an allowed folder."""
    path = str(path).strip().strip('"').strip("'")
    if not path:
        return None, "Error: no image file given."
    allowed = allowed_dirs()
    candidate = Path(path).expanduser()
    options = [candidate] if candidate.is_absolute() else [d / candidate for d in allowed]
    for option in options:
        try:
            real = option.resolve()
        except OSError:
            continue
        if real.is_file():
            if not any(real.is_relative_to(d) for d in allowed):
                return None, ("Error: that file is outside the folders Jarvis may read: "
                              + ", ".join(str(d) for d in allowed))
            return real, ""
    return None, f"Error: could not find '{path}' in: " + ", ".join(str(d) for d in allowed)


def _image_bytes(file: Path) -> bytes:
    """Shrink big photos so the vision model stays fast and keeps its VRAM."""
    try:
        from PIL import Image
        import io

        max_side = int(os.getenv("JARVIS_IMAGE_MAX_SIDE", "1024"))
        with Image.open(file) as img:
            img = img.convert("RGB")
            img.thumbnail((max_side, max_side))
            buf = io.BytesIO()
            img.save(buf, format="JPEG", quality=90)
            return buf.getvalue()
    except ImportError:
        return file.read_bytes()


def look_at_image(path: str, question: str = "") -> str:
    file, error = _find_image(path)
    if error:
        return error
    if file.suffix.lower() not in IMAGE_EXTENSIONS:
        return f"Error: '{file.suffix}' is not an image type. Allowed: {', '.join(sorted(IMAGE_EXTENSIONS))}."
    if file.stat().st_size > MAX_IMAGE_BYTES:
        return "Error: the image is larger than 20 MB."
    import ollama

    question = (question or "").strip() or "Describe this image in detail. Read out any text you can see."
    client = ollama.Client(host=os.getenv("OLLAMA_HOST", "http://localhost:11434"))
    kwargs = {
        "model": os.getenv("JARVIS_MODEL", "qwen3.5:9b"),
        "messages": [{
            "role": "user",
            "content": question + "\n(Answer in the same language as this question. Only describe what is visible.)",
            "images": [_image_bytes(file)],
        }],
        "options": {"num_ctx": int(os.getenv("JARVIS_NUM_CTX", "4096"))},
    }
    if kwargs["model"].startswith("qwen3"):
        kwargs["think"] = False
    reply = client.chat(**kwargs).message.content or ""
    return f"[Image {file.name}] {reply.strip()}"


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
    "save_file": save_file,
    "look_at_image": look_at_image,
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
