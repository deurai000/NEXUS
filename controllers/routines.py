"""Weekly workspace schedules. Only preconfigured app IDs and bounded settings are supported."""
import json
import logging
import os
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime

from flask import Blueprint, abort, jsonify, request

from . import applications, auth, media, windows

log = logging.getLogger(__name__)


@contextmanager
def database():
    conn = sqlite3.connect(auth.DB_PATH, timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys=ON")
        with conn:
            yield conn
    finally:
        conn.close()


def initialize():
    with database() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS routines(
          id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
          workspace TEXT NOT NULL, clock TEXT NOT NULL, days TEXT NOT NULL,
          enabled INTEGER DEFAULT 1, last_day TEXT DEFAULT '', revision INTEGER DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS routine_log(
          id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, started TEXT, result TEXT
        );
        CREATE TABLE IF NOT EXISTS shared_spaces(
          id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
          workspace TEXT NOT NULL
        );
        CREATE TRIGGER IF NOT EXISTS cleanup_schedules AFTER DELETE ON devices BEGIN
            DELETE FROM routines WHERE owner=OLD.id;
            DELETE FROM shared_spaces WHERE owner=OLD.id;
        END;
        """)


def allowed():
    return os.environ.get("NEXUS_ROUTINES") == "1"


def number(value, minimum, maximum):
    if value is None or value == "":
        return None
    if type(value) not in (int, str) or not str(value).isascii() or not str(value).isdigit():
        raise ValueError("Invalid workspace setting.")
    n = int(value)
    if not minimum <= n <= maximum:
        raise ValueError("Setting outside range.")
    return n


def parse_workspace(raw):
    try:
        obj = json.loads(raw)
    except (ValueError, TypeError, RecursionError):
        raise ValueError("Invalid workspace.") from None
    if not isinstance(obj, dict):
        raise ValueError("Select a workspace.")
    name, apps = obj.get("name"), obj.get("apps")
    if not isinstance(name, str) or not name.strip() or len(name) > 32 or not name.isprintable():
        raise ValueError("Enter a workspace name.")
    permitted = set(applications.APPLICATIONS) | set(applications.WEBSITES)
    if (not isinstance(apps, list) or not 1 <= len(apps) <= 6
        or any(not isinstance(k, str) or k not in permitted for k in apps)
        or len(set(apps)) != len(apps)):
        raise ValueError("Choose 1–6 different listed applications.")
    return dict(name=name.strip(), apps=apps, volume=number(obj.get("volume"),0,100),
                brightness=number(obj.get("brightness"),10,100),
                delay=number(obj.get("delay"),0,30) or 0)


def schedule_values(form):
    clock = form.get("clock","")
    days = form.get("days","")
    if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", clock):
        raise ValueError("Choose a time on the PC clock.")
    if not re.fullmatch("[0-6]{1,7}",days) or len(set(days)) != len(days):
        raise ValueError("Choose at least one weekday.")
    return json.dumps(parse_workspace(form.get("workspace"))), clock, "".join(sorted(days))


def stamp(now):
    return now.strftime("%Y-%m-%d %H:%M")


def valid_run(job):
    if not allowed():
        return False
    with database() as db:
        device = db.execute("SELECT policy FROM devices WHERE id=?", (job["owner"],)).fetchone()
        if not device or not all(auth.permits(dict(device), key) for key in ("apps", "routines")):
            return False
        return db.execute("""SELECT 1 FROM routines r JOIN devices d ON r.owner=d.id
            WHERE r.id=? AND r.owner=? AND r.revision=? AND r.enabled=1 AND d.expires_at>?""",
            (job["id"],job["owner"],job["revision"],time.time())).fetchone() is not None


def execute(job, workspace):
    failures = []
    if not valid_run(job):
        return "Cancelled"
    owner = next((d for d in auth.get_devices() if d["id"] == job["owner"]), None)
    if not owner or (workspace["volume"] is not None and not auth.permits(owner, "media")) or (
            workspace["brightness"] is not None and not auth.permits(owner, "projection")):
        return "Cancelled"
    if workspace["volume"] is not None:
        try:
            media.set_volume(workspace["volume"])
        except Exception:
            failures.append("volume")
    if workspace["brightness"] is not None and valid_run(job):
        try:
            monitors = [m for m in windows.get_brightness_status()["monitors"] if m["brightness"] is not None]
            if not monitors:
                failures.append("brightness")
            for m in monitors:
                if not valid_run(job):
                    return "Cancelled"
                windows.set_monitor_brightness(m["id"],workspace["brightness"])
        except Exception:
            failures.append("brightness")
    for index, app in enumerate(workspace["apps"]):
        if index:
            time.sleep(workspace["delay"])
        if not valid_run(job):
            return "Cancelled"
        try:
            if not applications.launch_application(app)["success"]:
                failures.append(app)
        except OSError:
            failures.append(app)
    return "Failed: "+", ".join(failures) if failures else "Completed"


def run_job(job, log_id):
    try:
        result = execute(job,parse_workspace(job["workspace"]))
    except Exception:
        log.exception("Workspace run failed")
        result = "Failed"
    with database() as db:
        db.execute("UPDATE routine_log SET result=? WHERE id=?", (result,log_id))


def tick(now):
    if not allowed():
        return
    today = now.date().isoformat()
    pending = []
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        jobs = db.execute("""SELECT r.* FROM routines r JOIN devices d ON d.id=r.owner
            WHERE r.enabled=1 AND d.expires_at>? AND r.clock=? AND instr(r.days,?) AND r.last_day<>?""",
            (time.time(),now.strftime("%H:%M"),str(now.weekday()),today)).fetchall()
        for job in jobs:
            db.execute("UPDATE routines SET last_day=? WHERE id=?", (today,job["id"]))
            title = parse_workspace(job["workspace"])["name"]
            row = db.execute("INSERT INTO routine_log(title,started,result) VALUES(?,?,'Running')",
                             (title,stamp(now)))
            pending.append((job,row.lastrowid))
        if pending:
            db.execute("DELETE FROM routine_log WHERE id <= (SELECT max(id)-100 FROM routine_log)")
    for args in pending:
        threading.Thread(target=run_job,args=args,daemon=True).start()


def start():
    with database() as db:
        db.execute("UPDATE routine_log SET result='Interrupted' WHERE result='Running'")
    if allowed():
        def loop():
            while True:
                try:
                    tick(datetime.now())
                except Exception:
                    log.exception("Schedule check failed")
                time.sleep(10)
        threading.Thread(target=loop,name="NexusSchedules",daemon=True).start()


def routes(current_device, csrf):
    bp = Blueprint("routines",__name__)

    @bp.errorhandler(ValueError)
    def invalid(error):
        return jsonify(error=str(error)),400

    @bp.route("/api/routines",methods=["GET","POST"])
    def manage():
        user = current_device()
        if user is None:
            abort(401)
        uid = user["id"]
        now = datetime.now()
        if request.method == "GET":
            with database() as db:
                def entries(table):
                    result = []
                    query = ("SELECT t.*,d.device_name FROM "+table+
                             " t JOIN devices d ON t.owner=d.id WHERE d.expires_at>? ORDER BY t.id DESC")
                    for row in db.execute(query,(time.time(),)):
                        item = dict(row)
                        item["workspace"] = json.loads(item["workspace"])
                        item["mine"] = item.pop("owner")==uid
                        result.append(item)
                    return result
                return jsonify(allowed=allowed(), clock=stamp(now), jobs=entries("routines"),
                               library=entries("shared_spaces"),
                               history=[dict(r) for r in db.execute("SELECT * FROM routine_log ORDER BY id DESC LIMIT 30")])
        csrf()
        form = request.form
        action = form.get("action")
        rid = form.get("id",type=int)
        if action in ("save","resume") and not allowed():
            return jsonify(error="Enable scheduled workspaces in NEXUS Control before starting the server."),403
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            if action == "save":
                values = schedule_values(form)
                if rid is None:
                    if db.execute("SELECT count(*) FROM routines").fetchone()[0] >= 20:
                        raise ValueError("Remove a schedule first. Limit 20 per PC.")
                    db.execute("INSERT INTO routines(owner,workspace,clock,days) VALUES(?,?,?,?)",(uid,*values))
                else:
                    updated = db.execute("""UPDATE routines SET workspace=?,clock=?,days=?,revision=revision+1
                        WHERE id=? AND owner=?""",(*values,rid,uid))
                    if not updated.rowcount:
                        abort(404)
            elif action in ("pause","resume"):
                changed = db.execute("UPDATE routines SET enabled=?,revision=revision+1 WHERE id=? AND owner=?",
                                     (int(action=="resume"),rid,uid))
                if not changed.rowcount:
                    abort(404)
            elif action in ("delete","unshare"):
                table = "routines" if action=="delete" else "shared_spaces"
                if not db.execute("DELETE FROM "+table+" WHERE id=? AND owner=?",(rid,uid)).rowcount:
                    abort(404)
            elif action=="share":
                space = parse_workspace(form.get("workspace"))
                if db.execute("SELECT count(*) FROM shared_spaces").fetchone()[0] >= 30:
                    raise ValueError("Remove a shared workspace first. Limit 30 per PC.")
                db.execute("INSERT INTO shared_spaces(owner,workspace) VALUES(?,?)",(uid,json.dumps(space)))
            else:
                raise ValueError("Unknown action.")
        return jsonify(success=True)

    return bp
