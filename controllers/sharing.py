"""User-initiated text exchange and selection of active Windows audio outputs."""
import threading

import comtypes
import win32clipboard as clipboard
import win32con
from pycaw.constants import EDataFlow, ERole
from pycaw.pycaw import AudioUtilities

clipboard_lock = threading.Lock()


def exchange_text(action, text):
    if action not in ("read", "write"):
        raise ValueError("Choose a clipboard action.")
    if action == "write" and (not text or len(text) > 2048 or "\0" in text):
        raise ValueError("Send 1–2048 text characters.")
    with clipboard_lock:
        clipboard.OpenClipboard()
        try:
            if action == "write":
                clipboard.EmptyClipboard()
                clipboard.SetClipboardText(text, win32con.CF_UNICODETEXT)
                return ""
            if not clipboard.IsClipboardFormatAvailable(win32con.CF_UNICODETEXT):
                raise ValueError("The PC clipboard has no text.")
            value = clipboard.GetClipboardData(win32con.CF_UNICODETEXT)
            if len(value) > 2048:
                raise ValueError("The clipboard exceeds 2048 characters.")
            return value
        finally:
            clipboard.CloseClipboard()


def outputs(selected=None):
    comtypes.CoInitialize()
    try:
        devices = AudioUtilities.GetAllDevices(EDataFlow.eRender.value, 1)
        choices = {d.id: d.FriendlyName or "Audio output" for d in devices}
        if selected is not None:
            if selected not in choices:
                raise ValueError("Refresh the list of available outputs.")
            AudioUtilities.SetDefaultDevice(selected, [ERole.eConsole, ERole.eMultimedia])
        return {"choices": choices, "current": AudioUtilities.GetSpeakers().id}
    finally:
        comtypes.CoUninitialize()
