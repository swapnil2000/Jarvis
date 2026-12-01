"""A camera that stays on until you say "camera off" (or it sits unused for a while).

A background thread keeps reading the webcam so the newest picture is always ready, which
makes questions about "this" instant. Pictures are held in memory only and never saved.
"""

import atexit
import os
import re
import sys
import threading
import time

_OFF = re.compile(
    r"(camera|cam)\b.{0,25}\b(off|close|closed|band|stop|disable|shut)\b"
    r"|\b(turn off|switch off|close|stop|shut|disable)\b.{0,20}\b(camera|cam)\b"
    r"|कैमरा.{0,20}(बंद|ऑफ|बन्द)|(बंद|ऑफ|बन्द).{0,20}कैमरा|camera\s*band",
    re.IGNORECASE | re.DOTALL,
)
_ON = re.compile(
    r"\b(open|turn on|switch on|start|enable)\b.{0,20}\b(camera|cam)\b"
    r"|(camera|cam)\b.{0,15}\b(on|open|start|chalu|shuru)\b"
    r"|कैमरा.{0,20}(चालू|ऑन|खोल|शुरू)|(चालू|ऑन|खोल|शुरू).{0,20}कैमरा",
    re.IGNORECASE | re.DOTALL,
)


_LOOK = re.compile(
    r"\b(can|could|do|did)\s+(you|u)\s+(see|look|read)\b"
    r"|\b(what|which)\b.{0,25}\b(am i|i am|i'm)\b.{0,15}\b(holding|showing|wearing)\b"
    r"|\b(look at|see|read|check)\s+(this|that|it|me|here)\b"
    r"|\b(show(ing)?|showcase)\b.{0,25}\b(you|this|it)\b"
    r"|\b(what is|what's|whats)\s+(this|that|in front|on (the|my))\b"
    r"|\b(i am|i'm|im)\s+holding\b"
    r"|\b(dekh|dekho|dikh|dikha|dikhta|dikhai)\w*"
    r"|देख|दिख",
    re.IGNORECASE | re.DOTALL,
)
# While the camera is already on, any question about "this / it / the details / colour ..." is about the picture.
_LOOK_WHEN_ON = re.compile(
    r"\b(this|that|it|these|those|here|holding|details?|colou?r|text|written|label|brand|model|number|"
    r"read|describe|left|right|behind|front|closer|zoom|show|see|look)\b|क्या|कौन|रंग",
    re.IGNORECASE,
)


_NOT_VISUAL = re.compile(
    r"\b(time|date|day|weather|light|lights|lamp|fan|note|notes|file|save|remind|timer|exit|quit)\b|समय|लाइट|नोट",
    re.IGNORECASE,
)


def wants_to_look(text: str, camera_on: bool = False) -> bool:
    """True when the user is asking about what the camera sees (so Jarvis must look instead of guessing)."""
    text = text or ""
    if wants_camera_off(text) or wants_camera_on(text):
        return False
    if _LOOK.search(text):
        return True
    return camera_on and bool(_LOOK_WHEN_ON.search(text)) and not _NOT_VISUAL.search(text)


def wants_camera_off(text: str) -> bool:
    return bool(_OFF.search(text or ""))


def wants_camera_on(text: str) -> bool:
    return bool(_ON.search(text or "")) and not wants_camera_off(text)


class CameraSession:
    def __init__(self, cv2_module=None):
        self._cv2 = cv2_module
        self._cap = None
        self._thread: threading.Thread | None = None
        self._preview: threading.Thread | None = None
        self._lock = threading.Lock()
        self._frame = None
        self._running = False
        self._last_used = 0.0
        self.error = ""

    @property
    def is_on(self) -> bool:
        return self._running

    def _cv(self):
        if self._cv2 is None:
            import cv2

            self._cv2 = cv2
        return self._cv2

    def start(self) -> None:
        """Open the camera and start reading. Does nothing if it is already on."""
        if self._running:
            self._last_used = time.time()
            return
        cv2 = self._cv()
        index = int(os.getenv("JARVIS_CAMERA_INDEX", "0"))
        cap = cv2.VideoCapture(index, cv2.CAP_DSHOW) if sys.platform == "win32" else cv2.VideoCapture(index)
        if not cap.isOpened():
            cap.release()
            raise RuntimeError(
                f"could not open camera {index}. Close other apps using it, allow camera access for desktop "
                "apps in Windows Settings > Privacy > Camera, or set JARVIS_CAMERA_INDEX to another number."
            )
        try:
            cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # keep only the newest picture
        except Exception:
            pass
        self._cap, self._frame, self._running, self.error = cap, None, True, ""
        self._last_used = time.time()
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        print("  [camera on]")
        if os.getenv("JARVIS_CAMERA_PREVIEW", "1") == "1":
            self._open_preview()
        deadline = time.time() + 5
        while self._frame is None and self._running and time.time() < deadline:
            time.sleep(0.05)  # first pictures are dark while exposure settles
        time.sleep(float(os.getenv("JARVIS_CAMERA_SETTLE", "0.8")))
        if self._frame is None:
            self.stop()
            raise RuntimeError(self.error or "the camera opened but gave no picture.")

    def _loop(self) -> None:
        idle = float(os.getenv("JARVIS_CAMERA_IDLE_SECONDS", "120"))
        while self._running:
            ok, frame = self._cap.read()
            if not ok or frame is None:
                self.error = "the camera stopped giving pictures."
                self._running = False
                break
            with self._lock:
                self._frame = frame
            if idle and time.time() - self._last_used > idle:
                print(f"  [camera off: not used for {int(idle)} s]")
                self._running = False
                break
            time.sleep(0.03)
        self._release()

    def _open_preview(self) -> None:
        """Show a small live window of what the camera sees. Closing it does not turn the camera off."""
        try:
            self._preview = threading.Thread(target=_preview_window, args=(self,), daemon=True)
            self._preview.start()
        except Exception as exc:  # the preview is optional; never block the camera
            print(f"  [camera preview unavailable: {exc}]")

    def latest_frame(self):
        """A copy of the newest picture (BGR array) or None. Does not count as using the camera."""
        with self._lock:
            return None if self._frame is None else self._frame.copy()

    def _release(self) -> None:
        cap, self._cap = self._cap, None
        if cap is not None:
            cap.release()  # the camera light goes off here

    def stop(self) -> bool:
        """Turn the camera off. Returns False if it was already off."""
        was_on = self._running or self._cap is not None
        self._running = False
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(timeout=2)
        self._release()
        self._frame = None
        if self._preview and self._preview is not threading.current_thread():
            self._preview.join(timeout=2)  # lets the window close itself in its own thread
        self._preview = None
        if was_on:
            print("  [camera off]")
        return was_on

    def snapshots(self, count: int = 1, gap: float = 2.0) -> list[bytes]:
        """JPEG pictures from the live feed. Starts the camera first if it is off."""
        if not self._running:
            self.start()
        cv2 = self._cv()
        max_side = int(os.getenv("JARVIS_IMAGE_MAX_SIDE", "1024"))
        out: list[bytes] = []
        for i in range(count):
            if i:
                time.sleep(gap)
            self._last_used = time.time()
            with self._lock:
                frame = None if self._frame is None else self._frame.copy()
            if frame is None:
                raise RuntimeError(self.error or "the camera is not giving pictures.")
            h, w = frame.shape[:2]
            scale = max_side / max(h, w)
            if scale < 1:
                frame = cv2.resize(frame, (int(w * scale), int(h * scale)))
            ok, jpg = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
            if not ok:
                raise RuntimeError("could not encode the camera picture.")
            out.append(jpg.tobytes())
        self._last_used = time.time()
        return out


def _preview_window(session: "CameraSession") -> None:
    """Runs in its own thread; all Tk calls stay in this thread."""
    try:
        import tkinter as tk

        from PIL import Image, ImageTk
    except Exception as exc:
        print(f"  [camera preview unavailable: {exc}]")
        return
    cv2 = session._cv()
    width = int(os.getenv("JARVIS_CAMERA_PREVIEW_WIDTH", "480"))
    try:
        root = tk.Tk()
    except Exception as exc:
        print(f"  [camera preview unavailable: {exc}]")
        return
    root.title("Jarvis camera (closing this window keeps the camera on; say 'camera off')")
    root.attributes("-topmost", True)
    label = tk.Label(root)
    label.pack()
    state = {"photo": None}

    def tick():
        if not session.is_on:
            root.destroy()
            return
        frame = session.latest_frame()
        if frame is not None:
            h, w = frame.shape[:2]
            frame = cv2.resize(frame, (width, int(h * width / w)))
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            state["photo"] = ImageTk.PhotoImage(Image.fromarray(rgb))
            label.configure(image=state["photo"])
        root.after(50, tick)

    root.after(50, tick)
    try:
        root.mainloop()
    except Exception:
        pass
    finally:
        # Tk objects must be released in the thread that made them, or Python prints
        # "Tcl_AsyncDelete: async handler deleted by the wrong thread" on exit.
        state.clear()
        try:
            label.destroy()
            root.destroy()
        except Exception:
            pass
        del label, root
        import gc

        gc.collect()


CAMERA = CameraSession()
atexit.register(CAMERA.stop)
