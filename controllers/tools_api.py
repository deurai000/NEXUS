import os
import secrets
from urllib.parse import unquote

import pywintypes
from flask import g, Blueprint, abort, jsonify, request, send_file

from . import auth, exchange, remote, sharing
from .applications import launch_application, listed


def create_tools(authenticated, csrf_token):
    tools = Blueprint("tools", __name__, url_prefix="/api/tools")

    @tools.before_request
    def authorize():
        if not authenticated():
            abort(401)
        if request.method == "POST":
            supplied = request.headers.get("X-CSRF-Token", "")
            if not supplied.isascii() or not secrets.compare_digest(supplied, csrf_token()):
                abort(403)
        capability = request.endpoint.split(".")[-1]
        flag = {"input": "INPUT", "files": "FILES", "download": "FILES",
                "clipboard": "CLIPBOARD"}.get(capability)
        if flag:
            if os.environ.get("NEXUS_" + flag) != "1":
                return jsonify(error="Enable this control on the PC before starting the server."), 403

    @tools.errorhandler(ValueError)
    def invalid(error):
        return jsonify(error=str(error)), 400

    @tools.get("/permissions")
    def permissions():
        device = getattr(g, "device", {})
        flags = {key: auth.permits(device, key) and os.environ.get("NEXUS_" + key.upper()) == "1"
                 for key in ("input", "files", "clipboard", "power", "projection")}
        return jsonify(**flags, read_only=device.get("policy") == "", expires_at=device.get("expires_at"))

    @tools.post("/clipboard")
    def clipboard():
        # URL encoding can expand a non-ASCII character into nine bytes.
        request.max_content_length = 24 * 1024
        return jsonify(text=sharing.exchange_text(request.form.get("action"), request.form.get("text", "")))

    @tools.route("/outputs", methods=["GET","POST"])
    def outputs():
        return jsonify(sharing.outputs(request.form.get("device") if request.method == "POST" else None))

    @tools.errorhandler(pywintypes.error)
    @tools.errorhandler(OSError)
    def unavailable(error):
        return jsonify(error="Windows could not complete this action."), 409

    @tools.post("/input")
    def input():
        remote.perform(request.form)
        return "", 204

    @tools.route("/files", methods=["GET", "POST"])
    def files():
        if request.method == "GET":
            return jsonify(files=exchange.listing())
        request.max_content_length = exchange.LIMIT
        if request.content_length and request.content_length > exchange.LIMIT:
            return jsonify(error="Choose a file up to 50 MiB."), 413
        try:
            name = unquote(request.headers.get("X-File-Name", ""), errors="strict")
        except UnicodeDecodeError:
            return jsonify(error="Invalid filename encoding."), 400
        exchange.receive(name, request.stream, request.content_length)
        return jsonify(message="Saved to the PC Inbox"), 201

    @tools.get("/files/<name>")
    def download(name):
        if not exchange.valid(name):
            abort(404)
        path = exchange.folder("Outbox") / name
        if not exchange.available(path):
            abort(404)
        return send_file(path, as_attachment=True, mimetype="application/octet-stream")

    @tools.post("/workspace")
    def workspace():
        ids = request.form.getlist("app")
        if not 1 <= len(ids) <= 6 or len(set(ids)) != len(ids) or any(
                not listed(key) for key in ids):
            raise ValueError("Select up to six different applications.")
        failed = []
        for key in ids:
            try:
                if not launch_application(key)["success"]:
                    failed.append(key)
            except OSError:
                failed.append(key)
        return jsonify(message="Could not open " + ", ".join(failed) if failed
                       else f"Opened {len(ids)} apps")

    return tools
