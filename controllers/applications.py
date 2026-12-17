"""Server-owned launch targets. Clients receive only stable IDs and labels."""
import hashlib
import logging
import os
import subprocess
import threading
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import pywintypes

from . import windows_apps

LOCAL_APP_DATA = Path(os.environ["LOCALAPPDATA"])
PROGRAM_FILES = Path(os.environ["ProgramFiles"])
PROGRAM_FILES_X86 = Path(os.environ.get("ProgramFiles(x86)", str(PROGRAM_FILES)))
WINDOWS = Path(os.environ["WINDIR"])

# Keep the old IDs for existing workspaces, favorites and PCs with incomplete
# Start menu registrations. Only show these entries if the program exists.
APPLICATIONS = {
    "vscode": ("Visual Studio Code", [
        LOCAL_APP_DATA / "Programs/Microsoft VS Code/Code.exe",
        PROGRAM_FILES / "Microsoft VS Code/Code.exe",
    ]),
    "chrome": ("Google Chrome", [
        PROGRAM_FILES / "Google/Chrome/Application/chrome.exe",
        PROGRAM_FILES_X86 / "Google/Chrome/Application/chrome.exe",
        LOCAL_APP_DATA / "Google/Chrome/Application/chrome.exe",
    ]),
    "xampp": ("XAMPP Control Panel", [Path("C:/xampp/xampp-control.exe")]),
    "explorer": ("File Explorer", [WINDOWS / "explorer.exe"]),
    "terminal": ("Windows PowerShell", [WINDOWS / "System32/WindowsPowerShell/v1.0/powershell.exe"]),
    "taskmanager": ("Task Manager", [WINDOWS / "System32/Taskmgr.exe"]),
    "calculator": ("Calculator", [WINDOWS / "System32/calc.exe"]),
    "notepad": ("Notepad", [WINDOWS / "System32/notepad.exe"]),
}

WEBSITES = {
    "github": ("GitHub", "https://github.com"),
    "chatgpt": ("ChatGPT", "https://chatgpt.com"),
    "phpmyadmin": ("phpMyAdmin", "http://localhost/phpmyadmin"),
}

_PACKAGED_ALIASES = {
    "microsoft.windowscalculator_8wekyb3d8bbwe!app": "calculator",
    "microsoft.windowsnotepad_8wekyb3d8bbwe!app": "notepad",
}


@dataclass(frozen=True)
class App:
    name: str
    source: Path | bytes  # Local executable or serialized Windows package ID list.
    family: str = ""


def _identifier(key):
    return "app-" + hashlib.sha256(str(key).casefold().encode()).hexdigest()[:24]


def _collect(entries):
    apps = {}
    for legacy, (name, paths) in APPLICATIONS.items():
        for path in paths:
            source = windows_apps.executable(str(path))
            if source:
                apps[legacy] = App(name, source)
                break
    seen = {app.source for app in apps.values()}
    names = Counter(name.casefold() for name, _, _ in entries)
    for name, key, pidl in entries:
        if pidl:
            app_id = _PACKAGED_ALIASES.get(key.casefold()) or _identifier(key)
            if names[name.casefold()] > 1:
                package = key.split("_", 1)[0].split(".")[-1]
                name = f"{name} ({package})"
            apps[app_id] = App(name, pidl, key.split("!", 1)[0])
        elif key not in seen:
            seen.add(key)
            apps[_identifier(key)] = App(name, key)
    return apps


_lock = threading.Lock()
_apps = {}
_expires = 0
_degraded = False


def catalog(refresh=False):
    global _apps, _expires, _degraded
    with _lock:
        if refresh or time.monotonic() >= _expires:
            try:
                _apps = _collect(windows_apps.installed())
                _degraded = False
            except (pywintypes.com_error, pywintypes.error, OSError):
                logging.warning("Windows application list unavailable")
                _apps = _apps or _collect([])
                _degraded = True
            _expires = time.monotonic() + (15 if _degraded else 120)
            windows_apps.icon.cache_clear()
        return _apps


def discovery_available():
    return not _degraded


def listing(refresh=False):
    apps = catalog(refresh)
    rows = [{"id": key, "name": app.name, "web": False} for key, app in apps.items()]
    rows.extend({"id": key, "name": name + " (web)", "web": True} for key, (name, _) in WEBSITES.items())
    rows.sort(key=lambda item: (item["web"], item["name"].casefold(), item["id"]))
    return {"apps": rows, "limited": _degraded}


def app_icon(key):
    app = catalog().get(key)
    return windows_apps.icon(app.source) if app else None


def listed(key):
    return key in APPLICATIONS or key in WEBSITES or (key.startswith("app-") and key in catalog())


def launch_application(app_id):
    if app_id in WEBSITES:
        name, url = WEBSITES[app_id]
        os.startfile(url)
        return {"success": True, "message": f"{name} opened"}

    app = catalog().get(app_id) if app_id in APPLICATIONS or app_id.startswith("app-") else None
    if not app:
        return {"success": False, "message": "Application unavailable. Refresh Applications."}
    if isinstance(app.source, Path):
        if windows_apps.executable(str(app.source)) != app.source:
            return {"success": False, "message": "Application no longer installed"}
        options = {}
        if os.environ.get("NEXUS_SERVER_JOB") == "1":
            options["creationflags"] = subprocess.CREATE_BREAKAWAY_FROM_JOB
            options["env"] = {k: v for k, v in os.environ.items()
                              if not k.startswith("NEXUS_") and k != "DUCKDNS_API_TOKEN"}
        subprocess.Popen([str(app.source)], cwd=str(app.source.parent), shell=False, **options)
    else:
        try:
            windows_apps.open_package(app.source)
        except (pywintypes.com_error, pywintypes.error, OSError):
            return {"success": False, "message": "Windows could not open this application"}
    return {"success": True, "message": f"Opening {app.name}"}
