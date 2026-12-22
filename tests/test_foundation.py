import io
import json
import os
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from flask import Flask

from controllers.foundation import configure_errors, load_settings


class FoundationTests(unittest.TestCase):
    def test_settings(self):
        defaults = dict(HOST="127.0.0.1", PORT=5000, SECRET_KEY=os.urandom(32))
        with patch.dict(sys.modules, config=SimpleNamespace(**defaults)):
            self.assertEqual(load_settings().PORT, 5000)
        for field, value in [
            ("HOST", "0.0.0.0"), ("PORT", "5000"), ("PORT", 5001),
            ("SECRET_KEY", "short"), ("SECRET_KEY", " " * 64), ("SECRET_KEY", None),
        ]:
            with self.subTest(field=field), patch.dict(
                sys.modules, config=SimpleNamespace(**{**defaults, field: value})
            ), self.assertRaisesRegex(RuntimeError, field) as caught:
                load_settings()
            self.assertNotIn("short", str(caught.exception))

    def test_private_error_response_and_log(self):
        app = Flask(__name__)
        configure_errors(app)
        output = io.StringIO()
        app.logger.handlers[0].setStream(output)

        @app.get("/api/check/<value>")
        def check(value):
            raise RuntimeError(value)

        client = app.test_client()
        self.assertEqual(client.get("/api/absent").status_code, 404)
        response = client.get("/api/check/private-value?token=private-token")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json, {"error": "Internal server error"})
        event = json.loads(output.getvalue())
        self.assertEqual(event["endpoint"], "check")
        self.assertEqual(event["error"], "RuntimeError")
        self.assertNotIn("private", output.getvalue())
