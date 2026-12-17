"""Optional per-user startup. No administrator rights required."""
import subprocess
import sys
import winreg
from pathlib import Path

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP = Path(__file__).resolve().parents[1] / "desktop.py"


def command():
    return subprocess.list2cmdline([str(Path(sys.executable).with_name("pythonw.exe")),
                                    str(APP), "--startup"])


def enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            return winreg.QueryValueEx(key, "NEXUS")[0] == command()
    except FileNotFoundError:
        return False


def set_enabled(value):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
        if value:
            winreg.SetValueEx(key, "NEXUS", 0, winreg.REG_SZ, command())
        elif enabled():
            winreg.DeleteValue(key, "NEXUS")
