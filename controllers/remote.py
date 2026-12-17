"""Bounded touchpad actions and literal Unicode text for the interactive desktop."""
import ctypes as ct
import threading
import time

import win32api
import win32con as vk

lock = threading.RLock()
KEYS = {"enter": vk.VK_RETURN, "back": vk.VK_BACK, "space": vk.VK_SPACE,
        "left": vk.VK_LEFT, "right": vk.VK_RIGHT, "escape": vk.VK_ESCAPE}


class Key(ct.Structure):
    _fields_ = [("vk", ct.c_ushort), ("scan", ct.c_ushort), ("flags", ct.c_uint),
                ("time", ct.c_uint), ("extra", ct.c_size_t)]


class Payload(ct.Union):
    _fields_ = [("key", Key), ("mouse", ct.c_byte * (32 if ct.sizeof(ct.c_void_p) == 8 else 24))]


class Input(ct.Structure):
    _fields_ = [("kind", ct.c_uint), ("payload", Payload)]


def type_text(text):
    if not 1 <= len(text) <= 512 or not text.isprintable():
        raise ValueError("Send 1–512 printable characters.")
    data = text.encode("utf-16-le")
    events = (Input * len(data))()
    for i in range(0, len(data), 2):
        unit = int.from_bytes(data[i:i+2], "little")
        for up in (0, 1):
            events[i+up].kind = 1
            events[i+up].payload.key = Key(0, unit, 4 | (up * 2), 0, 0)
    if ct.windll.user32.SendInput(len(events), events, ct.sizeof(Input)) != len(events):
        raise OSError("Focus a normal text field on the PC.")


def delta(value):
    amount = int(value)
    if not -512 <= amount <= 512:
        raise ValueError("Motion outside range")
    return amount


SHORTCUTS = {
    "copy": (vk.VK_CONTROL, ord("C")), "paste": (vk.VK_CONTROL, ord("V")),
    "switch": (vk.VK_MENU, vk.VK_TAB), "undo": (vk.VK_CONTROL, ord("Z")),
    "previous_slide": (vk.VK_PRIOR,), "next_slide": (vk.VK_NEXT,),
    "present": (vk.VK_F5,), "end_show": (vk.VK_ESCAPE,),
}


def shortcut(keys):
    pressed = []
    try:
        for key in keys:
            win32api.keybd_event(key, 0, 0, 0)
            pressed.append(key)
    finally:
        for key in reversed(pressed):
            win32api.keybd_event(key, 0, vk.KEYEVENTF_KEYUP, 0)


def drag(form):
    # A complete gesture in one request prevents a dropped connection holding the mouse down.
    dx, dy = int(form.get("x", "")), int(form.get("y", ""))
    if max(abs(dx), abs(dy)) > 4096:
        raise ValueError("Drag outside range")
    x, y = win32api.GetCursorPos()
    win32api.mouse_event(vk.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    try:
        for i in range(1, 13):
            win32api.SetCursorPos((x + round(dx*i/12), y + round(dy*i/12)))
            time.sleep(0.012)
    finally:
        win32api.mouse_event(vk.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def perform(form):
    action = form.get("action")
    with lock:
        if action == "move":
            x, y = win32api.GetCursorPos()
            win32api.SetCursorPos((x + delta(form.get("x", "")), y + delta(form.get("y", ""))))
        elif action == "drag":
            drag(form)
        elif action == "double":
            for _ in range(2):
                win32api.mouse_event(vk.MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
                win32api.mouse_event(vk.MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
        elif action in SHORTCUTS:
            shortcut(SHORTCUTS[action])
        elif action == "scroll":
            win32api.mouse_event(vk.MOUSEEVENTF_WHEEL, 0, 0, delta(form.get("y", "")), 0)
        elif action in ("click", "secondary"):
            down, up = ((vk.MOUSEEVENTF_LEFTDOWN, vk.MOUSEEVENTF_LEFTUP) if action == "click"
                        else (vk.MOUSEEVENTF_RIGHTDOWN, vk.MOUSEEVENTF_RIGHTUP))
            win32api.mouse_event(down, 0, 0, 0, 0)
            win32api.mouse_event(up, 0, 0, 0, 0)
        elif action in KEYS:
            win32api.keybd_event(KEYS[action], 0, 0, 0)
            win32api.keybd_event(KEYS[action], 0, vk.KEYEVENTF_KEYUP, 0)
        elif action == "text":
            type_text(form.get("text", ""))
        else:
            raise ValueError("Unknown action")
