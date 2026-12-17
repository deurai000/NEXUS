import ctypes
import threading

import screen_brightness_control as sbc

control_lock = threading.Lock()

user32 = ctypes.windll.user32

VK_LWIN = 0x5B
VK_SHIFT = 0x10
VK_LEFT = 0x25
VK_UP = 0x26
VK_RIGHT = 0x27
VK_DOWN = 0x28
VK_D = 0x44

KEYUP = 0x0002


WINDOW_ACTIONS = {
    "move_left": [VK_LWIN, VK_SHIFT, VK_LEFT],
    "move_right": [VK_LWIN, VK_SHIFT, VK_RIGHT],
    "maximize": [VK_LWIN, VK_UP],
    "snap_left": [VK_LWIN, VK_LEFT],
    "snap_right": [VK_LWIN, VK_RIGHT],
    "desktop": [VK_LWIN, VK_D],
}


def get_brightness_status():

    monitors = []

    with control_lock:

        for index, monitor in enumerate(sbc.list_monitors_info()):

            try:
                brightness = sbc.get_brightness(display=index)[0]

            except Exception:
                brightness = None

            monitors.append(
                {
                    "id": index,
                    "name": monitor.get("name", f"Monitor {index + 1}"),
                    "brightness": brightness,
                }
            )

    return {"monitors": monitors}


def set_monitor_brightness(monitor_id, value):

    monitor_id = int(monitor_id)
    value = int(value)

    if not 10 <= value <= 100:
        raise ValueError("Invalid brightness")

    with control_lock:

        monitors = sbc.list_monitors_info()

        if not 0 <= monitor_id < len(monitors):
            raise ValueError("Invalid monitor")

        sbc.set_brightness(value, display=monitor_id)

        actual = sbc.get_brightness(display=monitor_id)[0]

    return {
        "success": True,
        "brightness": actual,
        "message": f"Brightness set to {actual}%",
    }


def press_shortcut(keys):

    pressed = []

    try:

        for key in keys:

            user32.keybd_event(key, 0, 0, 0)

            pressed.append(key)

    finally:

        for key in reversed(pressed):

            user32.keybd_event(key, 0, KEYUP, 0)


def control_window(action):

    with control_lock:

        if action in ("minimize", "restore"):

            hwnd = user32.GetForegroundWindow()

            if not hwnd:
                raise ValueError("No active window")

            command = 6 if action == "minimize" else 9

            user32.ShowWindow(hwnd, command)

        elif action in WINDOW_ACTIONS:

            press_shortcut(WINDOW_ACTIONS[action])

        else:
            raise ValueError("Invalid window action")

    return {"success": True, "message": "Window command sent"}
