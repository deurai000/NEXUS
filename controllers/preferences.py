"""Local desktop preferences. Credentials are stored separately."""
import json
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / "data" / "preferences.json"
PERMISSIONS = ("power", "projection", "input", "files", "clipboard", "routines")
DELAYS = (3, 5, 10, 15)
LIMITS = (100, 500, 1000)


def defaults():
    return dict(connection="auto", theme="Dark", retry=3, history=500, auto_server=True, remember=False, grants=[])


def validate(data):
    if not isinstance(data, dict) or data.keys() != defaults().keys():
        raise ValueError("Invalid settings fields")
    if data["connection"] not in ("auto", "lan", "tailscale"):
        raise ValueError("Invalid connection mode")
    if data["theme"] not in ("Dark", "Light"):
        raise ValueError("Invalid appearance")
    for key, choices in (("retry", DELAYS), ("history", LIMITS)):
        if type(data[key]) is not int or data[key] not in choices:
            raise ValueError(f"Invalid {key} setting")
    if any(type(data[key]) is not bool for key in ("auto_server", "remember")):
        raise ValueError("Invalid startup or permission preference")
    grants = data["grants"]
    if (not isinstance(grants, list) or any(name not in PERMISSIONS for name in grants)
            or len(set(grants)) != len(grants) or (grants and not data["remember"])):
        raise ValueError("Invalid permissions")
    return data


def load():
    try:
        raw = FILE.read_text(encoding="utf-8")
    except FileNotFoundError:
        return defaults()
    data = json.loads(raw)
    if isinstance(data, dict):
        data.setdefault("connection", "auto")
    return validate(data)


def save(data):
    payload = json.dumps(validate(data), indent=2)
    FILE.parent.mkdir(exist_ok=True)
    temporary = FILE.with_suffix(".tmp")
    temporary.write_text(payload, encoding="utf-8")
    temporary.replace(FILE)
