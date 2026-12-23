import io
import os
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from controllers import auth, credentials, exchange, security


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(auth, "DB_PATH", self.root / "devices.db"))
        self.enterContext(patch.object(security, "budgets", security.Budgets()))
        import app
        self.server = app
        auth.initialize_database()
        self.client = app.app.test_client()
        self.token = auth.authorize_device("Sample phone")
        self.device = auth.validate_device(self.token)["id"]
        self.client.set_cookie(app.DEVICE_COOKIE, self.token, secure=True)
        with self.client.session_transaction() as session:
            session["csrf_token"] = "test"

    def test_read_only_blocks_controls_and_private_files(self):
        auth.set_access(self.device, [])
        with patch.dict(os.environ, NEXUS_POWER="1", NEXUS_INPUT="1", NEXUS_FILES="1", NEXUS_CLIPBOARD="1"):
            self.assertEqual(self.client.get("/api/connection").status_code, 200)
            flags = self.client.get("/api/tools/permissions").json
            self.assertTrue(flags["read_only"])
            self.assertFalse(flags["input"] or flags["power"] or flags["files"])
            for path in ("/api/tools/files", "/api/tools/files/test.txt"):
                self.assertEqual(self.client.get(path).status_code, 403)
            for path in (*security.OPERATIONS, "/api/screen/pointer", "/api/screen/join"):
                with self.subTest(path=path):
                    response = self.client.post(path, headers={"X-CSRF-Token":"test"},
                                                data={"csrf_token":"test"})
                    self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.post("/logout", data={"csrf_token":"test"}).status_code, 302)
        self.assertIsNone(auth.validate_device(self.token))

    def test_changes_are_live_and_cannot_override_global_switches(self):
        other = auth.authorize_device("Other")
        auth.set_access(self.device, ["input"])
        self.assertTrue(auth.permits(auth.validate_device(other), "power"))
        with patch.object(self.server.remote, "perform") as perform, patch.dict(os.environ, NEXUS_INPUT="0"):
            def send():
                return self.client.post("/api/tools/input", headers={"X-CSRF-Token":"test"},
                                        data={"action":"click"}).status_code
            self.assertEqual(send(), 403)
            os.environ["NEXUS_INPUT"] = "1"
            self.assertEqual(send(), 204)
            auth.set_access(self.device, ["media"])
            self.assertEqual(send(), 403)
            auth.revoke_device(self.device)
            self.assertEqual(send(), 401)
            perform.assert_called_once()

    def test_expiry_can_only_be_shortened(self):
        auth.set_access(self.device, ["apps"], 1)
        expires = auth.validate_device(self.token)["expires_at"]
        auth.set_access(self.device, ["media"], 24)
        self.assertEqual(auth.validate_device(self.token)["expires_at"], expires)
        with patch("controllers.auth.time.time", return_value=expires):
            self.assertEqual(self.client.get("/api/health").status_code, 401)
        with self.assertRaises(ValueError):
            auth.set_access(self.device, ["unexpected"])

    def test_request_limit_resets_and_does_not_log_payload(self):
        with patch("controllers.security.time.monotonic", return_value=1) as clock:
            def attempt():
                return self.client.post("/api/pair/request", base_url="https://localhost",
                                        json={"token":"invalid-private-token", "device_name":"not-logged"})
            for _ in range(12):
                self.assertEqual(attempt().status_code, 400)
            limited = attempt()
            self.assertEqual(limited.status_code, 429)
            self.assertEqual(limited.headers["Retry-After"], "60")
            clock.return_value = 62
            self.assertEqual(attempt().status_code, 400)
        history = str(auth.history())
        self.assertIn("429", history)
        for value in ("invalid-private-token", "not-logged", self.token):
            self.assertNotIn(value, history)

    def test_audit_retention(self):
        with closing(sqlite3.connect(auth.DB_PATH)) as conn, conn:
            for _ in range(510):
                auth.record(conn, "sample", self.device)
            self.assertEqual(conn.execute("SELECT count(*) FROM security_log").fetchone()[0], 500)

    def test_protected_secret_migration(self):
        legacy = self.root / "flask_secret.key"
        key = "temporary-example-" * 4
        legacy.write_text(key)
        self.assertEqual(credentials.session_secret(self.root), key)
        self.assertFalse(legacy.exists())
        protected = self.root / "flask_secret.dpapi"
        self.assertNotIn(key.encode(), protected.read_bytes())
        self.assertEqual(credentials.session_secret(self.root), key)

    def test_invalid_upload_and_linked_download(self):
        with patch.object(exchange, "ROOT", self.root / "Transfer"):
            for name in ("../outside.txt", "NUL.txt", "file.txt:stream", "x.exe"):
                with self.assertRaises(ValueError):
                    exchange.receive(name, io.BytesIO(b"x"), 1)
            original = self.root / "original.txt"
            original.write_text("example")
            alias = exchange.folder("Outbox") / "copy.txt"
            os.link(original, alias)
            self.assertFalse(exchange.available(alias))
