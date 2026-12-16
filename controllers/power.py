"""Fixed Windows power operations for a paired device."""
import ctypes
import os
import subprocess
from pathlib import Path


def request_power(action):
    if action == "lock":
        if not ctypes.windll.user32.LockWorkStation():
            raise OSError("Lock failed")
    elif action == "sleep":
        if not ctypes.windll.powrprof.SetSuspendState(False, False, False):
            raise OSError("Sleep failed")
    elif action in ("restart", "shutdown"):
        executable = Path(os.environ["WINDIR"]) / "System32" / "shutdown.exe"
        result = subprocess.run(
            [str(executable), "/r" if action == "restart" else "/s", "/t", "0"],
            creationflags=subprocess.CREATE_NO_WINDOW,
            check=False,
        )
        if result.returncode:
            raise OSError("Power request failed")
    else:
        raise ValueError("Unsupported action")
