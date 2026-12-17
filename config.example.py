import os
import secrets
from pathlib import Path

HOST = "127.0.0.1"
PORT = 5000
# Persist locally so Flask sessions remain valid across restarts.
_key_file = Path(__file__).resolve().parent / "data" / "flask_secret.key"
_key_file.parent.mkdir(parents=True, exist_ok=True)
if not _key_file.exists():
    _key_file.write_text(secrets.token_hex(32), encoding="ascii")
SECRET_KEY = os.environ.get("NEXUS_SECRET_KEY") or _key_file.read_text(encoding="ascii").strip()
