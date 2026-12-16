import sqlite3
from contextlib import closing
import secrets
import hashlib
import time

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "data" / "nexus.db"

REMEMBER_DAYS = 30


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

        conn.execute("DELETE FROM devices WHERE expires_at <= ?", (int(time.time()),))


def hash_token(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def authorize_device(device_name, remember=True):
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
                last_seen
            )
            VALUES (?, ?, ?, ?, ?)
        """,
            (token_hash, device_name, now, expires, now),
        )

    return token


def validate_device(token):
    if not token:
        return None

    now = int(time.time())
    token_hash = hash_token(token)

    with closing(sqlite3.connect(DB_PATH)) as conn, conn:

        result = conn.execute(
            """
            SELECT id, device_name, last_seen
            FROM devices
            WHERE token_hash = ?
            AND expires_at > ?
        """,
            (token_hash, now),
        ).fetchone()

        if result is None:
            return None

        device_id, device_name, last_seen = result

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

    return {"id": device_id, "name": device_name}


def revoke_token(token):
    if not token:
        return

    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.execute("DELETE FROM devices WHERE token_hash = ?", (hash_token(token),))


def revoke_device(device_id):
    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.execute("DELETE FROM devices WHERE id = ?", (device_id,))


def get_devices():
    now = int(time.time())

    with closing(sqlite3.connect(DB_PATH)) as conn, conn:
        conn.row_factory = sqlite3.Row

        rows = conn.execute(
            """
            SELECT id,
                   device_name,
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
