import os
import subprocess
import shutil
from pathlib import Path

LOCAL_APP_DATA = Path(os.environ["LOCALAPPDATA"])
PROGRAM_FILES = Path(os.environ["ProgramFiles"])
PROGRAM_FILES_X86 = Path(os.environ.get("ProgramFiles(x86)", str(PROGRAM_FILES)))
WINDOWS = Path(os.environ["WINDIR"])


APPLICATIONS = {
    "vscode": [
        LOCAL_APP_DATA / "Programs/Microsoft VS Code/Code.exe",
        PROGRAM_FILES / "Microsoft VS Code/Code.exe",
    ],
    "chrome": [
        PROGRAM_FILES / "Google/Chrome/Application/chrome.exe",
        PROGRAM_FILES_X86 / "Google/Chrome/Application/chrome.exe",
        LOCAL_APP_DATA / "Google/Chrome/Application/chrome.exe",
    ],
    "xampp": [Path("C:/xampp/xampp-control.exe")],
    "explorer": [WINDOWS / "explorer.exe"],
    "terminal": [WINDOWS / "System32/WindowsPowerShell/v1.0/powershell.exe"],
    "taskmanager": [WINDOWS / "System32/Taskmgr.exe"],
    "calculator": [WINDOWS / "System32/calc.exe"],
    "notepad": [WINDOWS / "System32/notepad.exe"],
}


WEBSITES = {
    "github": "https://github.com",
    "chatgpt": "https://chatgpt.com",
    "phpmyadmin": "http://localhost/phpmyadmin",
}


def launch_application(app_id):

    if app_id in WEBSITES:
        os.startfile(WEBSITES[app_id])

        return {"success": True, "message": f"{app_id} opened"}

    if app_id not in APPLICATIONS:
        return {"success": False, "message": "Application not allowed"}

    for path in APPLICATIONS[app_id]:

        if path.is_file():

            subprocess.Popen([str(path)], shell=False)

            return {"success": True, "message": f"{app_id} launched"}

    return {"success": False, "message": f"{app_id} installation not found"}
