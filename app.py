import os
import secrets
import socket
import time
from threading import Lock
from datetime import datetime, timedelta

from flask import (
    Flask,
    g,
    abort,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from waitress import serve
from werkzeug.middleware.proxy_fix import ProxyFix

from controllers.approval import ApprovalGate
from controllers import security
from controllers.foundation import configure_errors, load_settings
from controllers import applications, routines, screen, uninstall, remote
from controllers.applications import launch_application
from controllers.auth import (
    REMEMBER_DAYS,
    authorize_device,
    get_devices,
    initialize_database,
    revoke_device,
    revoke_token,
    validate_device,
)
from controllers.display import change_display_mode, get_display_status
from controllers.media import control_media, get_audio_status
from controllers.playback import playback_status
from controllers.network import get_network_info, mode, local_name
from controllers.discovery import LocalPCs
from controllers.pairing import PairingManager
from controllers.system import get_system_stats
from controllers.version import VERSION
from controllers.tools_api import create_tools
from controllers.windows import (
    control_window,
    get_brightness_status,
    set_monitor_brightness,
)

config = load_settings()
initialize_database()

app = Flask(__name__)
configure_errors(app)
app.before_request(security.throttle)
app.after_request(security.log_result)
pairing_manager = PairingManager()
local_pcs = LocalPCs()
MANAGEMENT_TOKEN = os.environ.pop("NEXUS_MANAGEMENT_TOKEN", "")
approval_gate = ApprovalGate(os.environ.pop("NEXUS_APPROVAL_GATE", None))
app.secret_key = config.SECRET_KEY

# Trust the single local Caddy reverse proxy.
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

app.config.update(
    SESSION_COOKIE_NAME="__Host-nexus_session",
    SESSION_COOKIE_PATH="/",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_SAMESITE="Strict",
    PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    SESSION_REFRESH_EACH_REQUEST=False,
    MAX_CONTENT_LENGTH=16384,
)

DEVICE_COOKIE = "__Host-nexus_device"


# Visible controllers poll at least every 12 seconds. Allow two missed polls.
_activity = {}
_activity_lock = Lock()


def active_device_ids():
    with _activity_lock:
        cutoff = time.monotonic() - 36
        for device_id in list(_activity):
            if _activity[device_id] <= cutoff:
                del _activity[device_id]
        return sorted(_activity)


def current_device():
    token = request.cookies.get(DEVICE_COOKIE)

    device = validate_device(token)
    if device:
        security.enforce(device)
        with _activity_lock:
            _activity[device["id"]] = time.monotonic()
    return device


def authenticated():
    return current_device() is not None


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(32)

    return session["csrf_token"]


app.jinja_env.globals["csrf_token"] = csrf_token
app.register_blueprint(create_tools(authenticated, csrf_token))


def validate_csrf():
    expected = session.get("csrf_token", "")
    supplied = request.form.get("csrf_token", "")

    if not expected or not supplied.isascii() or not secrets.compare_digest(expected, supplied):
        abort(403)


@app.template_filter("datetime")
def format_datetime(timestamp):
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")


@app.after_request
def security_headers(response):
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Referrer-Policy"] = "no-referrer"

    return response


PAGES = {
    "home": ("/", "house", "Home"),
    "boards": ("/dashboards", "blocks", "Dashboards"),
    "allapps": ("/applications", "grid-2x2", "Applications"),
    "stats": ("/monitor", "monitor-activity", "System Monitor"),
    "remote": ("/remote", "touchpad", "Remote"),
    "presentation": ("/presentation", "presentation", "Presentation"),
    "audio": ("/media", "radio", "Media"),
    "files": ("/files", "folder-sync", "Files"),
    "screens": ("/displays", "monitor", "Displays"),
    "window": ("/windows", "panels-top-left", "Windows"),
    "spaces": ("/workspaces", "layers", "Workspaces"),
    "power": ("/power", "power", "PC Controls"),
    "screen": ("/screen", "monitor", "Live Desktop"),
    "computers": ("/computers", "monitor", "My PCs"),
    "settings": ("/settings", "settings", "Settings"),
}


def home(page="home"):
    if not authenticated():
        return redirect(url_for("pairing_page"))
    return render_template("index.html", pages=PAGES, page=page, host=socket.gethostname(),
                           combinations=remote.COMBINATIONS, version=VERSION)


for key, (path, _, _) in PAGES.items():
    app.add_url_rule(path, key, home, defaults={"page": key})


@app.get("/api/connection")
def connection():
    if not authenticated():
        return jsonify(error="Pairing required"), 401
    return jsonify(connected=True)


# Device pairing replaces the traditional password login.
# Authorization still relies on a revocable, securely stored device token.
@app.get("/api/computers")
def computers_status():
    if not authenticated():
        abort(401)
    return jsonify(mode=mode(), nearby=local_pcs.hosts() if mode() == "lan" else [])


@app.get("/login")
def login():
    return redirect(url_for("home") if authenticated() else url_for("pairing_page"))


@app.post("/logout")
def logout():
    validate_csrf()
    revoke_token(request.cookies.get(DEVICE_COOKIE))
    session.clear()
    response = make_response(redirect(url_for("pairing_page")))
    response.delete_cookie(
        DEVICE_COOKIE, path="/", secure=True, httponly=True, samesite="Strict"
    )
    return response


# Authorized devices
@app.route("/devices")
def devices():

    device = current_device()

    if device is None:
        return redirect(url_for("pairing_page"))

    return render_template(
        "devices.html", devices=[row for row in get_devices() if row["id"] == device["id"]], current_id=device["id"]
    )


# Revoke a device
@app.route("/devices/<int:device_id>/revoke", methods=["POST"])
def remove_device(device_id):

    device = current_device()

    if device is None:
        abort(401)

    validate_csrf()

    if device_id != device["id"]:
        abort(403, description="Manage other devices in NEXUS Control on Windows.")
    revoke_device(device_id)
    session.clear()
    response = make_response(redirect(url_for("pairing_page")))
    response.delete_cookie(
        DEVICE_COOKIE, path="/", secure=True, httponly=True, samesite="Strict"
    )
    return response


# Live hardware monitoring
@app.route("/api/system")
def system_stats():

    if not authenticated():
        return jsonify({"error": "Unauthorized"}), 401

    return jsonify(get_system_stats())


@app.post("/api/power")
def power_control():
    if not authenticated():
        return jsonify(error="Unauthorized"), 401
    validate_csrf()
    if os.environ.get("NEXUS_POWER") != "1":
        return jsonify(error="Enable PC power controls on Windows first."), 403
    action = request.form.get("action")
    if not action or action != request.form.get("confirm"):
        return jsonify(error="Confirmation required"), 400

    from controllers.power import request_power
    try:
        request_power(action)
    except ValueError:
        return jsonify(error="Unknown power action"), 400
    except OSError:
        return jsonify(error="Windows declined the power request"), 503
    return jsonify(success=True, message="Power request sent")


@app.route("/api/applications", methods=["GET", "POST"])
def application_list():
    if not authenticated():
        abort(401)
    refresh = request.method == "POST"
    if refresh:
        validate_csrf()
    catalog = applications.listing(refresh)
    catalog["removable"] = [key for key, app_info in applications.catalog().items()
                            if uninstall.supported(app_info)]
    return jsonify(catalog)


@app.get("/api/applications/<app_id>/icon")
def application_icon(app_id):
    if not authenticated():
        abort(401)
    png = applications.app_icon(app_id)
    if not png:
        abort(404)
    return app.response_class(png, mimetype="image/png")


# Application launcher API
@app.route("/api/launch", methods=["POST"])
def launch():

    if not authenticated():
        return jsonify({"success": False, "message": "Unauthorized"}), 401

    validate_csrf()

    app_id = request.form.get("app_id", "")

    try:
        result = launch_application(app_id)

        if not result["success"]:
            return jsonify(**result, error=result["message"]), 400
        return jsonify(result)

    except OSError:
        return (
            jsonify(success=False, message="Unable to launch application",
                    error="Windows could not launch this app."),
            500,
        )


# Audio status API
@app.route("/api/media", methods=["GET"])
def media_status():

    if not authenticated():
        return jsonify({"error": "Unauthorized"}), 401

    try:
        mixer = get_audio_status()
    except Exception:
        app.logger.exception("Audio status failed")
        mixer = {"volume": None, "muted": None}
    return jsonify(**mixer, playback=playback_status())


# Media control API
@app.route("/api/media/control", methods=["POST"])
def media_control():

    if not authenticated():
        return jsonify({"success": False, "message": "Unauthorized"}), 401

    validate_csrf()

    action = request.form.get("action", "")
    value = request.form.get("value")

    try:

        result = control_media(action, value)

        return jsonify({"success": True, "message": "Media command sent", **result})

    except (ValueError, TypeError):

        return jsonify({"success": False, "message": "Invalid media command"}), 400

    except Exception:

        app.logger.exception("Media control failed")

        return jsonify({"success": False, "message": "Audio control unavailable"}), 503


# Display information API
@app.route("/api/displays", methods=["GET"])
def display_status():

    if not authenticated():
        return jsonify({"error": "Unauthorized"}), 401

    try:
        return jsonify(get_display_status())

    except Exception:
        app.logger.exception("Display detection failed")

        return jsonify({"error": "Display detection unavailable"}), 503


# Display control API
@app.route("/api/displays/control", methods=["POST"])
def display_control():

    if not authenticated():
        return jsonify({"success": False, "message": "Unauthorized"}), 401

    validate_csrf()

    if os.environ.get("NEXUS_PROJECTION") != "1":
        return jsonify(error="Enable Display projection on Windows first."), 403
    mode = request.form.get("mode", "")
    if not mode or mode != request.form.get("confirm"):
        return jsonify(error="Confirm this projection change."), 400

    try:
        return jsonify(change_display_mode(mode))

    except ValueError:
        return jsonify({"success": False, "message": "Invalid display mode"}), 400

    except OSError:
        app.logger.exception("Display control failed")

        return (
            jsonify({"success": False, "message": "Display control unavailable"}),
            503,
        )


# Monitor brightness status API
@app.route("/api/brightness", methods=["GET"])
def brightness_status():

    if not authenticated():
        return jsonify({"error": "Unauthorized"}), 401

    try:
        return jsonify(get_brightness_status())

    except Exception:

        app.logger.exception("Brightness detection failed")

        return jsonify({"error": "Brightness unavailable"}), 503


# Monitor brightness control API
@app.route("/api/brightness/control", methods=["POST"])
def brightness_control():

    if not authenticated():
        return jsonify({"success": False, "message": "Unauthorized"}), 401

    validate_csrf()

    try:

        monitor_id = request.form.get("monitor_id")
        value = request.form.get("value")

        return jsonify(set_monitor_brightness(monitor_id, value))

    except (ValueError, TypeError):

        return jsonify({"success": False, "message": "Invalid brightness command"}), 400

    except Exception:

        app.logger.exception("Brightness control failed")

        return (
            jsonify({"success": False, "message": "Monitor brightness unavailable"}),
            503,
        )


# Window management API
@app.route("/api/windows/control", methods=["POST"])
def window_control():

    if not authenticated():
        return jsonify({"success": False, "message": "Unauthorized"}), 401

    validate_csrf()

    if os.environ.get("NEXUS_INPUT") != "1":
        return jsonify(error="Enable remote input on Windows first."), 403

    action = request.form.get("action", "")

    try:
        return jsonify(control_window(action))

    except ValueError:

        return jsonify({"success": False, "message": "Invalid window command"}), 400

    except Exception:

        app.logger.exception("Window control failed")

        return jsonify({"success": False, "message": "Window control unavailable"}), 503


@app.get("/sw.js")
def service_worker():
    response = app.send_static_file("sw.js")

    response.headers["Content-Type"] = "application/javascript"
    response.headers["Cache-Control"] = "no-cache"
    response.headers["Service-Worker-Allowed"] = "/"

    return response


@app.get("/pair")
def pairing_page():
    return render_template("pair.html")


def pairing_payload():
    if not request.is_secure:
        abort(403, description="Pairing requires HTTPS.")
    return request.get_json(silent=True)


@app.post("/api/pair/request")
def request_pairing():
    data = pairing_payload()

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request."}), 400

    result = pairing_manager.create_request(data.get("token"), data.get("device_name"))

    if result is None:
        return jsonify({"error": "Invalid or expired pairing code."}), 400

    return jsonify({"status": "pending", **result}), 201


@app.post("/api/pair/status")
def pairing_status():
    data = pairing_payload()

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request."}), 400

    request_id = data.get("request_id")
    request_secret = data.get("request_secret")

    if not isinstance(request_id, str):
        return jsonify({"error": "Invalid request ID."}), 400

    if not isinstance(request_secret, str):
        return jsonify({"error": "Invalid request secret."}), 400

    status = pairing_manager.get_status(request_id, request_secret)

    return jsonify({"status": status})


@app.post("/api/pair/redeem")
def redeem_pairing():
    data = pairing_payload()

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request."}), 400

    request_id = data.get("request_id")
    request_secret = data.get("request_secret")

    if not isinstance(request_id, str):
        return jsonify({"error": "Invalid request ID."}), 400

    if not isinstance(request_secret, str):
        return jsonify({"error": "Invalid request secret."}), 400

    approval = pairing_manager.consume_approved(request_id, request_secret)

    if approval is None:
        return jsonify({"error": "Request not approved or expired."}), 403

    device_name, read_only = approval
    device_token = authorize_device(device_name, remember=True, read_only=read_only)

    session.clear()
    session.permanent = True

    csrf_token()

    response = jsonify({"status": "connected", "redirect": "/"})

    response.set_cookie(
        DEVICE_COOKIE,
        device_token,
        max_age=REMEMBER_DAYS * 24 * 60 * 60,
        secure=True,
        httponly=True,
        samesite="Strict",
        path="/",
    )

    return response


def require_local_management():
    if request.remote_addr != "127.0.0.1":
        abort(403)

    if any(
        request.headers.get(header)
        for header in ("X-Forwarded-For", "X-Forwarded-Proto", "X-Forwarded-Host")
    ):
        abort(403)

    token = request.headers.get("X-Nexus-Management-Token", "")

    if not MANAGEMENT_TOKEN:
        abort(503)

    if not token.isascii() or not secrets.compare_digest(token, MANAGEMENT_TOKEN):
        abort(403)


removals = uninstall.Requests()
app.register_blueprint(uninstall.routes(removals, current_device, validate_csrf, require_local_management))


@app.before_request
def guard_pc_approval():
    # The desktop owns this mutex throughout each local approval dialog.
    if request.path in ("/api/tools/input", "/api/screen/pointer", "/api/screen/keyboard", "/api/windows/control"):
        remote.lock.acquire()
        g.input_guard = True
        if removals.waiting() or not approval_gate.acquire():
            return jsonify(error="Remote input paused for Windows approval."), 409
        g.approval_guard = True
        if pairing_manager.get_pending_requests():
            return jsonify(error="Remote input paused for Windows approval."), 409


@app.teardown_request
def release_input_guard(error):
    if g.pop("approval_guard", False):
        approval_gate.release()
    if g.pop("input_guard", False):
        remote.lock.release()


screen_routes, sharing_active = screen.routes(current_device, require_local_management, validate_csrf)
app.register_blueprint(screen_routes)
routines.initialize()
app.register_blueprint(routines.routes(current_device, validate_csrf))


@app.get("/switch")
def switch_pc():
    # The local link on this landing page keeps Strict cookies scoped to their own PC.
    return render_template("switch.html")


@app.get("/api/local/pairing/pending")
def pending_pairing_requests():
    require_local_management()

    return jsonify({"requests": pairing_manager.get_pending_requests(), "sharing": sharing_active(),
                    "active_devices": active_device_ids(),
                    "uninstall": removals.pending()})


@app.post("/api/local/pairing/decide")
def decide_pairing_request():
    require_local_management()

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Invalid request."}), 400

    request_id = data.get("request_id")
    approved = data.get("approved")

    if not isinstance(request_id, str):
        return jsonify({"error": "Invalid request ID."}), 400

    if not isinstance(approved, bool):
        return jsonify({"error": "Invalid decision."}), 400

    read_only = data.get("read_only", False)
    if not isinstance(read_only, bool):
        abort(400)
    success = pairing_manager.decide(request_id, approved, read_only)

    if not success:
        return jsonify({"error": "Request expired or unavailable."}), 404

    return jsonify({"status": "approved" if approved else "rejected"})


@app.post("/api/local/pairing/generate")
def generate_pairing():
    require_local_management()

    if os.environ.get("NEXUS_ACTIVE_URL"):
        return jsonify(pairing_manager.generate(os.environ["NEXUS_ACTIVE_URL"]))
    network = get_network_info()

    if not network["ip"]:
        return jsonify({"error": "No network connection"}), 503

    pairing_data = pairing_manager.generate(network["url"])

    return jsonify(pairing_data)


@app.get("/api/health")
def health_check():
    if not authenticated():
        return jsonify(error="Pairing required"), 401
    return jsonify({"status": "online", "application": "NEXUS"})


# Start NEXUS
if __name__ == "__main__":

    print("=" * 40)
    print("       NEXUS COMMAND CENTER")
    print("=" * 40)

    print("Device authorization enabled (pairing-only).")
    print("NEXUS server started successfully.")
    print("Backend: http://127.0.0.1:5000")
    print("Access NEXUS through Caddy HTTPS.")
    print("Press Ctrl+C to stop the server.")

    if mode() == "lan":
        import atexit
        local_pcs.start(os.environ["NEXUS_LAN_IP"], local_name())
        atexit.register(local_pcs.stop)
    routines.start()
    serve(
        app,
        host=config.HOST,
        port=config.PORT,
        threads=4,
        clear_untrusted_proxy_headers=False,
    )
