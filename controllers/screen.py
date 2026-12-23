"""One explicitly shared Windows display and one paired viewer at a time."""
import ctypes
import io
import math
import os
import secrets
import threading
import time
from dataclasses import dataclass

import win32api
from flask import Blueprint, Response, abort, jsonify, request
from PIL import Image, ImageDraw, ImageGrab

from . import remote, rtc
from .auth import get_devices, permits

QUALITY = {"data": (800, 45), "balanced": (1280, 65), "detail": (1920, 82)}
PERIOD = 600


@dataclass(frozen=True)
class Display:
    name: str
    box: tuple


def displays():
    result = []
    for handle, _, _ in win32api.EnumDisplayMonitors():
        info = win32api.GetMonitorInfo(handle)
        result.append(Display(info["Device"], tuple(info["Monitor"])))
    return result


def snapshot(display, quality):
    x, y, right, bottom = display.box
    image = ImageGrab.grab(bbox=display.box, all_screens=True).convert("RGB")
    if image.size != (right-x, bottom-y):
        raise OSError("Display dimensions changed")
    px, py = win32api.GetCursorPos()
    if x <= px < right and y <= py < bottom:
        a, b = px-x, py-y
        ImageDraw.Draw(image).ellipse((a-9,b-9,a+9,b+9), outline="white", fill="#6848ed", width=3)
    width, _ = QUALITY[quality]
    image.thumbnail((width, width), Image.Resampling.BILINEAR)
    return image


def capture(display, quality):
    image = snapshot(display, quality)
    compression = QUALITY[quality][1]
    buf = io.BytesIO()
    image.save(buf, "JPEG", quality=compression)
    return buf.getvalue()


@dataclass
class Grant:
    viewer: int
    display: Display
    key: str
    expires: float
    next_frame: float = 0
    stream: rtc.Stream | None = None


def routes(current_device, local, csrf):
    bp = Blueprint("screen", __name__)
    lock = threading.Lock()
    grant = None

    def end():
        nonlocal grant
        if grant and grant.stream:
            grant.stream.close()
        grant = None

    def video_frame(stream, quality):
        switch = ctypes.windll.user32.SetThreadDpiAwarenessContext
        switch.restype = ctypes.c_void_p
        previous = switch(ctypes.c_void_p(-4))
        if not previous:
            return None
        try:
            with lock:
                if not grant or grant.stream is not stream:
                    return None
                if (not active() or time.monotonic() >= stream.deadline or
                        grant.display not in displays() or not any(
                            d["id"] == grant.viewer and permits(d, "screen") for d in get_devices())):
                    end()
                    return None
                display = grant.display
            image = snapshot(display, quality)
            with lock:
                if active() and grant.stream is stream and display in displays():
                    return image
        finally:
            switch(ctypes.c_void_p(previous))

    def active():
        return grant is not None and time.monotonic() < grant.expires

    def sharing():
        with lock:
            return active()

    # Coordinates from Windows and Pillow must use the same physical pixels,
    # including monitors with different scaling factors.
    @bp.before_request
    def use_pixels():
        from flask import g
        switch = ctypes.windll.user32.SetThreadDpiAwarenessContext
        switch.restype = ctypes.c_void_p
        previous = switch(ctypes.c_void_p(-4))
        if not previous:
            abort(503)
        g.screen_dpi = previous

    @bp.teardown_request
    def restore_scale(error):
        from flask import g
        previous = g.pop("screen_dpi", None)
        if previous:
            ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(previous))

    @bp.get("/api/local/screen")
    def choices():
        local()
        return jsonify(devices=[dict(id=d["id"], name=d["device_name"]) for d in get_devices() if permits(d, "screen")],
                       displays=[dict(name=d.name, box=d.box) for d in displays()])

    @bp.post("/api/local/screen")
    def configure():
        nonlocal grant
        local()
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            abort(400)
        with lock:
            if data.get("stop") is True:
                end()
                return jsonify(ok=True)
            viewer = data.get("device")
            display = next((d for d in displays() if d.name == data.get("monitor")),None)
            if display is None or viewer not in [d["id"] for d in get_devices() if permits(d, "screen")]:
                abort(400)
            end()
            grant = Grant(viewer, display, secrets.token_urlsafe(24), time.monotonic()+PERIOD)
            return jsonify(seconds=PERIOD)

    @bp.post("/api/screen/<action>")
    def screen(action):
        nonlocal grant
        user = current_device()
        if not user:
            abort(401)
        csrf()
        if not permits(user, "screen"):
            abort(403)
        if action == "offer":
            with lock:
                if (not active() or grant.viewer != user["id"] or
                        request.form.get("key") != grant.key):
                    abort(403)
                if grant.stream and not grant.stream.stopped.is_set():
                    abort(409)
                try:
                    offer = rtc.video_offer(request.form.get("sdp", ""), request.remote_addr)
                except ValueError:
                    abort(400)
                grant.stream = stream = rtc.Stream(video_frame)
            try:
                answer = stream.answer(offer)
            except Exception:
                return jsonify(error="Direct video unavailable."), 503
            with lock:
                if not active() or grant.stream is not stream:
                    stream.close()
                    abort(403)
                return jsonify(sdp=answer, type="answer")
        with lock:
            if not active() or grant.viewer != user["id"]:
                return jsonify(error="On the PC, select Share Screen and choose this device."), 403
            if action != "join" and request.form.get("key") != grant.key:
                abort(403)
            if action == "stop":
                end()
                return jsonify(ok=True)
            try:
                if grant.display not in displays():
                    end()
                    return jsonify(error="Display layout changed. Share again on the PC."),409
                control = os.environ.get("NEXUS_INPUT") == "1" and permits(user, "input")
                if action == "join":
                    return jsonify(key=grant.key, display=grant.display.name, control=control,
                                   remaining=int(grant.expires-time.monotonic()))
                if action == "fallback":
                    if grant.stream:
                        grant.stream.close()
                        grant.stream = None
                    return jsonify(ok=True)
                if action == "tune":
                    quality = request.form.get("quality")
                    fps = request.form.get("fps", type=int)
                    if quality not in QUALITY or fps not in (2, 5, 10, 15):
                        abort(400)
                    if not grant.stream or grant.stream.stopped.is_set():
                        abort(409)
                    grant.stream.settings = (quality, fps)
                    grant.stream.refresh()
                    return jsonify(ok=True)
                if action == "keyboard":
                    if not control:
                        abort(403)
                    kind = request.form.get("kind")
                    if kind not in ("text", "enter"):
                        abort(400)
                    try:
                        remote.perform({"action": kind, "text": request.form.get("text", "")})
                    except ValueError:
                        abort(400)
                    return jsonify(ok=True)
                if action == "frame":
                    quality = request.form.get("quality", "balanced")
                    if quality not in QUALITY:
                        abort(400)
                    now = time.monotonic()
                    if now < grant.next_frame:
                        return "", 429
                    grant.next_frame = now + 0.1
                    frame = capture(grant.display,quality)
                    if not active() or grant.display not in displays():
                        end()
                        abort(409)
                    return Response(frame, mimetype="image/jpeg", headers={"Cache-Control":"no-store"})
                if action == "pointer":
                    if not control:
                        abort(403)
                    kind = request.form.get("kind")
                    if kind not in ("move","click","secondary","double"):
                        abort(400)
                    try:
                        x,y = (float(request.form.get(k,"")) for k in ("x","y"))
                    except ValueError:
                        abort(400)
                    if not all(math.isfinite(v) and 0 <= v <= 1 for v in (x,y)):
                        abort(400)
                    l,t,r,b = grant.display.box
                    win32api.SetCursorPos((l+round(x*(r-l-1)),t+round(y*(b-t-1))))
                    if kind != "move":
                        remote.perform({"action":kind})
                    return jsonify(ok=True)
                abort(404)
            except OSError:
                return jsonify(error="Display unavailable. Check the PC."),503

    return bp, sharing
