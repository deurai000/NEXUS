import os
from controllers.credentials import session_secret
from pathlib import Path

HOST = "127.0.0.1"
PORT = 5000
SECRET_KEY = os.environ.get("NEXUS_SECRET_KEY") or session_secret(Path(__file__).resolve().parent / "data")
