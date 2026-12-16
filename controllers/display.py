import os
import subprocess

from pathlib import Path
from screeninfo import get_monitors

DISPLAY_SWITCH = Path(os.environ["WINDIR"]) / "System32" / "DisplaySwitch.exe"


DISPLAY_MODES = {
    "internal": "/internal",
    "duplicate": "/clone",
    "extend": "/extend",
    "external": "/external",
}


def get_display_status():

    displays = []

    for index, monitor in enumerate(get_monitors(), start=1):

        displays.append(
            {
                "id": index,
                "name": monitor.name or f"Display {index}",
                "width": monitor.width,
                "height": monitor.height,
                "x": monitor.x,
                "y": monitor.y,
                "primary": bool(monitor.is_primary),
            }
        )

    return {"count": len(displays), "displays": displays}


def change_display_mode(mode):

    if mode not in DISPLAY_MODES:
        raise ValueError("Invalid display mode")

    if not DISPLAY_SWITCH.is_file():
        raise FileNotFoundError("Windows DisplaySwitch not found")

    subprocess.Popen([str(DISPLAY_SWITCH), DISPLAY_MODES[mode]], shell=False)

    return {"success": True, "message": f"Display mode requested: {mode}"}
