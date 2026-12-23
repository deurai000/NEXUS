import hashlib
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "nexus.db"

REMEMBER_DAYS = 30
RIGHTS = {
    "apps": "Launch apps and workspaces",
    "media": "Control media and audio",
    "projection": "Change displays and brightness",
    "input": "Mouse, keyboard and windows",
    "files": "Send and receive files",
    "clipboard": "Read and write clipboard text",
    "power": "PC power controls",
    "screen": "View an approved screen share",
    "routines": "Manage scheduled workspaces",
    "uninstall": "Request app removal",
}


def permits(device, right):
    policy = device.get("policy", "*")
    return policy == "*" or right in policy.split(",")


def record(conn, event, device_id=None, result=200):
    conn.execute("INSERT INTO security_log(at,event,device,result) VALUES(?,?,?,?)",
                 (int(time.time()), event, device_id, result))
    conn.execute("DELETE FROM security_log WHERE id <= (SELECT max(id)-500 FROM security_log)")


def audit(event, device_id=None, result=200):
    with closing(sqlite3.connect(DB_PATH, timeout=1)) as conn, conn:
        record(conn, event, device_id, result)


def history():
    with closing(sqlite3.connect(DB_PATH)) as conn:
        return conn.execute("SELECT at,event,device,result FROM security_log ORDER BY id DESC LIMIT 100").fetchall()


def set_access(device_id, rights, hours=None):
    if not set(rights).issubset(RIGHTS) or hours not in (None, 1, 12, 24, 168):
        raise ValueError("Invalid device settings.")
    policy = ",".join(sorted(set(rights)))
    now = int(time.time())
    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        updated = conn.execute("""UPDATE devices SET policy=?,
            expires_at=min(expires_at,coalesce(?,expires_at)) WHERE id=? AND expires_at>?""",
            (policy, now + hours * 3600 if hours else None, device_id, now))
        if not updated.rowcount:
            raise ValueError("Device expired or revoked.")
        record(conn, "permissions changed" if policy else "read-only enabled", device_id)



def initialize_database():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    with closing(sqlite3.connect(DB_PATH)) as conn, conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS devices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                token_hash TEXT UNIQUE NOT NULL,
                device_name TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                last_seen INTEGER NOT NULL
            )
        """)

        if "policy" not in {row[1] for row in conn.execute("PRAGMA table_info(devices)")}:
            conn.execute("ALTER TABLE devices ADD COLUMN policy TEXT NOT NULL DEFAULT '*'")
        conn.execute("""CREATE TABLE IF NOT EXISTS security_log(
            id INTEGER PRIMARY KEY, at INTEGER NOT NULL, event TEXT NOT NULL, device INTEGER, result INTEGER NOT NULL)""")
        conn.execute("DELETE FROM devices WHERE expires_at <= ?", (int(time.time()),))


def hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def authorize_device(device_name, remember=True, read_only=False):
    token = secrets.token_urlsafe(48)
    token_hash = hash_token(token)

    now = int(time.time())

    duration = REMEMBER_DAYS * 24 * 60 * 60 if remember else 12 * 60 * 60

    expires = now + duration

    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.execute(
            """
            INSERT INTO devices (
                token_hash,
                device_name,
                created_at,
                expires_at,
                last_seen, policy
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """,
            (token_hash, device_name, now, expires, now, "" if read_only else "*"),
        )

        record(conn, "paired read-only" if read_only else "paired", conn.execute("SELECT last_insert_rowid()").fetchone()[0])
    return token


def validate_device(token):
    if not token:
        return None

    now = int(time.time())
    token_hash = hash_token(token)

    with closing(sqlite3.connect(DB_PATH)) as conn, conn:

        result = conn.execute(
            """
            SELECT id, device_name, last_seen, policy, expires_at
            FROM devices
            WHERE token_hash = ?
            AND expires_at > ?
        """,
            (token_hash, now),
        ).fetchone()

        if result is None:
            return None

        device_id, device_name, last_seen, policy, expiry = result

        # Avoid unnecessary database writes.
        if now - last_seen >= 60:
            conn.execute(
                """
                UPDATE devices
                SET last_seen = ?
                WHERE id = ?
            """,
                (now, device_id),
            )

    return {"id": device_id, "name": device_name, "policy": policy, "expires_at": expiry}


def revoke_token(token):
    if not token:
        return

    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.execute("DELETE FROM devices WHERE token_hash = ?", (hash_token(token),))


def revoke_device(device_id):
    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        if conn.execute("DELETE FROM devices WHERE id = ?", (device_id,)).rowcount:
            record(conn, "revoked", device_id)


def get_devices():
    now = int(time.time())

    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.row_factory = sqlite3.Row

        rows = conn.execute(
            """
            SELECT id,
                   device_name,
                   policy,
                   created_at,
                   expires_at,
                   last_seen
            FROM devices
            WHERE expires_at > ?
            ORDER BY last_seen DESC
        """,
            (now,),
        ).fetchall()

    return [dict(row) for row in rows]
