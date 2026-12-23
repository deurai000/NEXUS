"""One short-lived, device-bound uninstall request at a time. No remote commands."""
import os
import re
import secrets
import subprocess
import threading
import time
import winreg
from dataclasses import dataclass
from pathlib import Path

from flask import Blueprint, abort, jsonify, request

from . import applications, auth, remote


@dataclass(frozen=True)
class Target:
    name: str
    kind: str
    identity: str
    location: str


def _value(key, name):
    try:
        return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def _products(path):
    # Match an exact local executable. Never read or execute UninstallString.
    base = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, base, 0, winreg.KEY_READ | view) as root:
                    for i in range(winreg.QueryInfoKey(root)[0]):
                        try:
                            code = winreg.EnumKey(root, i)
                            if not re.fullmatch(r"[A-Za-z0-9{][A-Za-z0-9_.{} -]{0,180}", code):
                                continue
                            with winreg.OpenKey(root, code, 0, winreg.KEY_READ | view) as sub:
                                icon = _value(sub, "DisplayIcon")
                                if not isinstance(icon, str):
                                    continue
                                icon = re.sub(r",\s*-?\d+$", "", icon).strip().strip('"')
                                if Path(os.path.expandvars(icon)) != path:
                                    continue
                                if _value(sub, "SystemComponent") or _value(sub, "NoRemove"):
                                    continue
                                name = _value(sub, "DisplayName")
                                if name:
                                    yield str(name), code, bool(_value(sub, "WindowsInstaller"))
                        except OSError:
                            continue
            except OSError:
                continue


def supported(app):
    if not app:
        return False
    if app.family:
        return bool(re.fullmatch(r"[\w.-]+_[a-z0-9]{13}", app.family, re.ASCII | re.I))
    return (isinstance(app.source, Path) and not app.source.is_relative_to(applications.WINDOWS)
            and app.source.name.lower() not in {"nexus.exe", "winget.exe", "msedge.exe"})


def target(app):
    if not supported(app):
        return None
    if app.family:
        return Target(app.name, "package", app.family, app.family)
    path = app.source
    products = set(_products(path))
    if len(products) == 1:
        name, code, msi = products.pop()
        if msi and re.fullmatch(r"\{[a-fA-F0-9-]{36}\}", code):
            return Target(name, "msi", code, str(path))
        if WINGET.is_file():
            return Target(name, "winget", code, str(path))
    # Ambiguous and unsupported desktop programs require manual selection.
    return Target(app.name, "settings", "", str(path))


WINGET = applications.LOCAL_APP_DATA / "Microsoft/WindowsApps/winget.exe"
SYSTEM = applications.WINDOWS / "System32"
# Use the exact family from AppsFolder, scoped to this Windows user only.
_REMOVE = """
$ErrorActionPreference = 'Stop'
$items = @(Get-AppxPackage -PackageTypeFilter Main | Where-Object {
    $_.PackageFamilyName -eq $env:NEXUS_REMOVE_FAMILY -and
    -not $_.NonRemovable -and -not $_.IsFramework -and -not $_.IsResourcePackage
})
if ($items.Count -ne 1) { exit 2 }
Remove-AppxPackage -Package $items[0].PackageFullName -ErrorAction Stop
"""


def remove(item):
    env = {k: v for k, v in os.environ.items() if not k.startswith("NEXUS_") and k != "DUCKDNS_API_TOKEN"}
    if item.kind == "package":
        env["NEXUS_REMOVE_FAMILY"] = item.identity
        cmd = [SYSTEM / "WindowsPowerShell/v1.0/powershell.exe", "-NoProfile",
               "-NonInteractive", "-Command", _REMOVE]
    elif item.kind == "msi":
        cmd = [SYSTEM / "msiexec.exe", "/x", item.identity, "/norestart"]
    elif item.kind == "winget":
        cmd = [WINGET, "uninstall", "--product-code", item.identity, "--exact",
               "--interactive", "--disable-interactivity", "--source", "winget"]
    else:
        os.startfile("ms-settings:appsfeatures")
        return "settings"
    result = subprocess.run(cmd, shell=False, env=env, creationflags=subprocess.CREATE_NO_WINDOW,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if result.returncode in (0, 3010):
        return "completed"
    if result.returncode == 1602:
        return "cancelled"
    return "failed"


class Requests:
    def __init__(self):
        self.lock = threading.Lock()
        self.job = None
        self.next_allowed = 0

    def _active(self):
        job = self.job
        if job and job["status"] == "pending" and time.monotonic() >= job["deadline"]:
            job["status"] = "expired"
        return job and job["status"] in ("pending", "running")

    def waiting(self):
        with self.lock:
            return bool(self._active())

    def create(self, device, key):
        with self.lock:
            if self._active() or time.monotonic() < self.next_allowed:
                abort(409, "Another request is active or too recent.")
            app = applications.catalog().get(key)
            item = target(app)
            if not item:
                abort(400, "This app cannot be removed through NEXUS.")
            self.next_allowed = time.monotonic() + 15
            self.job = dict(request_id=secrets.token_urlsafe(24), device=device["id"],
                            key=key, label=app.name, item=item, status="pending",
                            deadline=time.monotonic() + 90)
            return self.job["request_id"]

    def pending(self):
        with self.lock:
            job = self.job
            if not self._active() or job["status"] != "pending":
                return None
            device = next((d for d in auth.get_devices() if d["id"] == job["device"] and auth.permits(d, "uninstall")), None)
            if not device:
                job["status"] = "expired"
                return None
            item = job["item"]
            return dict(request_id=job["request_id"], device=device["device_name"],
                        number=device["id"], app=job["label"], product=item.name,
                        location=item.location, kind=item.kind,
                        seconds=max(1, int(job["deadline"] - time.monotonic())))

    def decide(self, rid, approved):
        with self.lock:
            job = self.job
            if (not self._active() or job["status"] != "pending"
                    or job["request_id"] != rid or not isinstance(approved, bool)):
                abort(409)
            job["status"] = "running" if approved else "declined"
            if approved:
                threading.Thread(target=self._execute, args=(job,), daemon=True).start()
            return job["status"]

    def _execute(self, job):
        state = "failed"
        try:
            fresh = applications.catalog(refresh=True).get(job["key"])
            if (not applications.discovery_available() or target(fresh) != job["item"]
                    or time.monotonic() >= job["deadline"]
                    or not any(d["id"] == job["device"] and auth.permits(d, "uninstall") for d in auth.get_devices())):
                state = "expired"
                return
            state = remove(job["item"])
            applications.catalog(refresh=True)
        finally:
            with self.lock:
                job["status"] = state

    def status(self, device, rid):
        with self.lock:
            self._active()
            if not self.job or self.job["request_id"] != rid or self.job["device"] != device["id"]:
                abort(404)
            return self.job["status"]


def routes(manager, current, csrf, local):
    bp = Blueprint("uninstall", __name__)

    @bp.post("/api/uninstall")
    def create():
        device = current()
        if not device:
            abort(401)
        csrf()
        # Drain any input already executing before a PC prompt can appear.
        with remote.lock:
            rid = manager.create(device, request.form.get("app_id", ""))
        return jsonify(request_id=rid), 202

    @bp.get("/api/uninstall/<rid>")
    def status(rid):
        device = current()
        if not device:
            abort(401)
        return jsonify(status=manager.status(device, rid))

    @bp.post("/api/local/uninstall/decide")
    def decide():
        local()
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            abort(400)
        return jsonify(status=manager.decide(data.get("request_id"), data.get("approved")))

    @bp.errorhandler(400)
    @bp.errorhandler(409)
    def invalid(error):
        return jsonify(error=error.description), error.code

    return bp
