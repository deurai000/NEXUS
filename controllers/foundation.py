"""Startup checks and privacy-preserving Flask diagnostics."""

import json
import logging
from datetime import datetime, timezone

from flask import has_request_context, request


def load_settings():
    try:
        import config
    except ModuleNotFoundError as error:
        if error.name == "config":
            raise RuntimeError("Missing config.py. Copy config.example.py to config.py.") from None
        raise RuntimeError("Check imports in config.py.") from None
    except Exception:
        raise RuntimeError("Cannot load config.py. Check its syntax and data folder access.") from None

    # The proxy and desktop management client both require this exact endpoint.
    if getattr(config, "HOST", None) != "127.0.0.1":
        raise RuntimeError("Set HOST to '127.0.0.1' in config.py.")
    port = getattr(config, "PORT", None)
    if type(port) is not int or port != 5000:
        raise RuntimeError("Set PORT to 5000 in config.py for the desktop app and proxy.")
    key = getattr(config, "SECRET_KEY", None)
    if isinstance(key, str):
        key = key.strip()
    if not isinstance(key, (str, bytes)) or len(key) < 32 or not key.strip():
        raise RuntimeError("SECRET_KEY must contain at least 32 characters or bytes.")
    return config


class ErrorFormatter(logging.Formatter):
    def format(self, record):
        # Flask's default message and traceback can contain paths, tokens or input.
        event = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "endpoint": request.endpoint if has_request_context() else None,
            "error": record.exc_info[0].__name__ if record.exc_info and record.exc_info[0] else None,
        }
        return json.dumps(event)


def configure_errors(app):
    handler = logging.StreamHandler()
    handler.setFormatter(ErrorFormatter())
    app.logger.handlers = [handler]
    app.logger.setLevel(logging.WARNING)
    app.logger.propagate = False

    @app.errorhandler(500)
    def server_error(error):
        if request.path.startswith("/api/"):
            return {"error": "Internal server error"}, 500
        return error
