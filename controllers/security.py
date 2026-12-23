"""Device policy, bounded request budgets and privacy-preserving event records."""
from collections import OrderedDict, deque
import sqlite3
from threading import Lock
import time

from flask import abort, g, jsonify, request
from . import auth

OPERATIONS = {
    "/api/windows/control": "input", "/api/tools/input": "input",
    "/api/tools/clipboard": "clipboard", "/api/tools/files": "files",
    "/api/tools/workspace": "apps", "/api/launch": "apps",
    "/api/applications": "apps", "/api/media/control": "media",
    "/api/tools/outputs": "media", "/api/power": "power",
    "/api/brightness/control": "projection", "/api/displays/control": "projection",
    "/api/routines": "routines", "/api/uninstall": "uninstall",
}


def required(path, method):
    if path.startswith("/api/tools/files/") or path == "/api/tools/files":
        return ("files",)
    if path.startswith("/api/screen/"):
        return ("screen", "input") if path in ("/api/screen/pointer", "/api/screen/keyboard") else ("screen",)
    if method in ("GET", "HEAD", "OPTIONS"):
        return ()
    if path == "/api/routines":
        return ("routines", "apps")
    return (OPERATIONS.get(path, "unknown"),)


def enforce(device):
    g.device = device
    if request.path.startswith("/api/"):
        for right in required(request.path, request.method):
            if not auth.permits(device, right):
                abort(403, description="This device lacks permission. Check Devices on Windows.")


class Budgets:
    def __init__(self):
        self.buckets = OrderedDict()
        self.lock = Lock()

    def allow(self, key, limit, seconds=60):
        with self.lock:
            now = time.monotonic()
            bucket = self.buckets.pop(key, deque())
            self.buckets[key] = bucket
            if len(self.buckets) > 2048:
                self.buckets.popitem(last=False)
            while bucket and bucket[0] <= now - seconds:
                bucket.popleft()
            if len(bucket) >= limit:
                return False
            bucket.append(now)
            return True


budgets = Budgets()


def throttle():
    if request.method != "POST":
        return
    limits = {"/api/pair/request": 12, "/api/pair/redeem": 20,
              "/api/pair/status": 120, "/api/uninstall": 8, "/api/power": 10,
              "/api/launch": 60, "/api/tools/workspace": 20}
    limit = limits.get(request.path)
    if limit and not budgets.allow((request.remote_addr, request.path), limit):
        response = jsonify(error="Too many requests. Wait one minute and retry.")
        response.status_code = 429
        response.headers["Retry-After"] = "60"
        return response


def log_result(response):
    path = request.path
    if path.startswith("/api/local/") or not request.endpoint:
        return response
    failed = response.status_code in (401, 403, 429)
    sensitive = path in ("/api/launch", "/api/power", "/api/tools/workspace", "/api/uninstall",
                         "/api/tools/clipboard", "/api/routines", "/api/pair/request",
                         "/api/pair/redeem", "/logout")
    if failed or (request.method == "POST" and sensitive) or path.startswith("/api/tools/files"):
        uid = getattr(g, "device", {}).get("id")
        if (not failed and response.status_code < 400) or budgets.allow(("log", request.remote_addr, request.endpoint, response.status_code), 5):
            try:
                auth.audit(request.endpoint, uid, response.status_code)
            except sqlite3.Error:
                pass
    return response
