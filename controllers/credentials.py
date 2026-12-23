"""Protect the installer-managed session secret using Windows user credentials."""
import secrets
from pathlib import Path

import win32crypt


def session_secret(folder):
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    encrypted = folder / "flask_secret.dpapi"
    legacy = folder / "flask_secret.key"
    if not encrypted.exists():
        key = legacy.read_text(encoding="ascii").strip() if legacy.exists() else secrets.token_hex(32)
        if len(key) < 32:
            raise RuntimeError("Invalid session key.")
        blob = win32crypt.CryptProtectData(key.encode(), "NEXUS session key", None, None, None, 1)
        if win32crypt.CryptUnprotectData(blob, None, None, None, 1)[1].decode() != key:
            raise RuntimeError("Cannot verify protected session key.")
        tmp = folder / ("session-" + secrets.token_hex(8) + ".tmp")
        try:
            tmp.write_bytes(blob)
            try:
                tmp.rename(encrypted)
            except FileExistsError:
                pass
        finally:
            tmp.unlink(missing_ok=True)
    value = win32crypt.CryptUnprotectData(encrypted.read_bytes(), None, None, None, 1)[1].decode()
    if legacy.exists() and legacy.read_text(encoding="ascii").strip() == value:
        legacy.unlink()
    return value
