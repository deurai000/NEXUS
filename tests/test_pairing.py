import os
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from controllers.approval import ApprovalGate
import unittest
from pathlib import Path
from unittest.mock import patch

from controllers import auth
from controllers.pairing import PairingManager


class PairingTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.enterContext(patch.object(auth, "DB_PATH", Path(directory.name, "devices.db")))
        import app
        self.app = app
        auth.initialize_database()
        self.manager = PairingManager()
        self.enterContext(patch.multiple(app, pairing_manager=self.manager, MANAGEMENT_TOKEN="local-test", _activity={}))
        self.client = app.app.test_client()
        self.host = {"X-Nexus-Management-Token": "local-test"}

    def pair(self, endpoint, data):
        return self.client.post("/api/pair/" + endpoint, json=data, base_url="https://localhost")

    def test_expiry_and_replay(self):
        with patch("controllers.pairing.time.time", return_value=1000) as clock:
            code = self.manager.generate("https://localhost")["token"]
            data = {"token": code, "device_name": "Test phone"}
            clock.return_value += 120
            self.assertEqual(self.pair("request", data).status_code, 400)
            data["token"] = self.manager.generate("https://localhost")["token"]
            request = self.pair("request", data).json
            self.assertEqual(self.pair("request", data).status_code, 400)
            self.assertTrue(self.manager.decide(request["request_id"], True))
            clock.return_value += 180
            self.assertEqual(self.pair("redeem", request).status_code, 403)
            self.assertEqual(auth.get_devices(), [])

    def test_host_approval_presence_and_revocation(self):
        code = self.manager.generate("https://localhost")["token"]
        request = self.pair("request", {"token": code, "device_name": "Tablet"}).json
        decision = {"request_id": request["request_id"], "approved": True}
        endpoint = "/api/local/pairing/decide"
        self.assertEqual(self.client.post(endpoint, json=decision).status_code, 403)
        self.assertEqual(self.pair("redeem", request).status_code, 403)
        self.assertEqual(self.client.post(endpoint, headers=self.host, json=decision).status_code, 200)
        self.assertEqual(self.pair("redeem", request).status_code, 200)
        self.assertEqual(self.pair("redeem", request).status_code, 403)
        for name in ("__Host-nexus_session", self.app.DEVICE_COOKIE):
            cookie = self.client.get_cookie(name)
            self.assertTrue(cookie.secure and cookie.http_only and cookie.origin_only)
            self.assertEqual((cookie.same_site, cookie.path), ("Strict", "/"))
        device, = auth.get_devices()
        self.assertEqual(device["device_name"], "Tablet")
        with patch("app.time.monotonic", return_value=100) as clock:
            self.assertEqual(self.client.get("/api/connection", base_url="https://localhost").status_code, 200)
            pending = "/api/local/pairing/pending"
            self.assertEqual(self.client.get(pending).status_code, 403)
            self.assertEqual(self.client.get(pending, headers=self.host).json["active_devices"], [device["id"]])
            clock.return_value += 36
            self.assertEqual(self.app.active_device_ids(), [])
        auth.revoke_device(device["id"])
        self.assertEqual(self.client.get("/api/connection", base_url="https://localhost").status_code, 401)

    def authorize(self):
        token = auth.authorize_device("My phone")
        self.client.set_cookie(self.app.DEVICE_COOKIE, token, secure=True)
        with self.client.session_transaction() as session:
            session["csrf_token"] = "test"
        return auth.validate_device(token)["id"]

    def test_mobile_can_only_unpair_itself(self):
        mine = self.authorize()
        other = auth.authorize_device("Other tablet")
        target = auth.validate_device(other)["id"]
        page = self.client.get("/devices").get_data(as_text=True)
        self.assertIn("My phone", page)
        self.assertNotIn("Other tablet", page)
        form = {"csrf_token": "test"}
        self.assertEqual(self.client.post(f"/devices/{target}/revoke", data=form).status_code, 403)
        self.assertEqual(self.client.post(f"/devices/{mine}/revoke").status_code, 403)
        self.assertEqual(self.client.post(f"/devices/{mine}/revoke", data=form).status_code, 302)
        self.assertIsNotNone(auth.validate_device(other))
        self.assertEqual(self.client.get("/api/health").status_code, 401)

    def test_window_input_requires_all_checks(self):
        path = "/api/windows/control"
        form = {"action": "restore", "csrf_token": "test"}
        with patch.object(self.app, "control_window", return_value={"success": True}) as action, \
                patch.dict(os.environ, NEXUS_INPUT="0"):
            self.assertEqual(self.client.post(path, data=form).status_code, 401)
            self.authorize()
            self.assertEqual(self.client.post(path, data=form).status_code, 403)
            os.environ["NEXUS_INPUT"] = "1"
            self.assertEqual(self.client.post(path).status_code, 403)
            action.assert_not_called()
            self.assertEqual(self.client.post(path, data=form).status_code, 200)
            action.assert_called_once_with("restore")

    def test_windows_approval_suspends_input(self):
        name = "Local\\NEXUS.Test." + uuid.uuid4().hex
        paths = ("/api/tools/input", "/api/windows/control", "/api/screen/pointer")
        def attempts():
            client = self.app.app.test_client()
            return [client.post(path).status_code for path in paths]
        with patch.object(self.app, "approval_gate", ApprovalGate(name)), ThreadPoolExecutor(1) as pool:
            with ApprovalGate(name):
                self.assertEqual(pool.submit(attempts).result(timeout=5), [409] * 3)
            self.assertEqual(pool.submit(attempts).result(timeout=5), [401] * 3)

    def test_pending_pairing_pauses_input(self):
        code = self.manager.generate("https://localhost")["token"]
        pending = self.manager.create_request(code, "Tablet")
        self.assertEqual(self.client.post("/api/tools/input").status_code, 409)
        self.manager.decide(pending["request_id"], False)
        self.assertEqual(self.client.post("/api/tools/input").status_code, 401)

    def test_protected_tools_reject_unpaired_and_disabled_requests(self):
        paths = ("/api/tools/input", "/api/tools/files", "/api/tools/clipboard")
        headers = {"X-CSRF-Token": "test"}
        with patch.dict(os.environ, NEXUS_INPUT="0", NEXUS_FILES="0", NEXUS_CLIPBOARD="0"):
            for path in paths:
                self.assertEqual(self.client.post(path, headers=headers).status_code, 401)
            self.authorize()
            for path in paths:
                self.assertEqual(self.client.post(path, headers=headers).status_code, 403)

    def test_pairing_recovery_after_lost_status_response(self):
        code = self.manager.generate("https://localhost")["token"]
        request = self.pair("request", {"token": code, "device_name": "Tablet"}).json
        self.assertTrue(self.manager.decide(request["request_id"], True))
        self.pair("status", request)
        self.assertEqual(self.pair("status", request).json["status"], "approved")
        self.assertEqual(self.pair("redeem", request).status_code, 200)
        self.assertEqual(self.pair("status", request).json["status"], "invalid")
        self.assertEqual(self.pair("redeem", request).status_code, 403)
        self.assertEqual(len(auth.get_devices()), 1)

    def test_host_can_require_read_only_at_pairing(self):
        code = self.manager.generate("https://localhost")["token"]
        pending = self.pair("request", {"token": code, "device_name": "Viewer"}).json
        decision = dict(request_id=pending["request_id"], approved=True, read_only=True)
        response = self.client.post("/api/local/pairing/decide", headers=self.host, json=decision)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.pair("redeem", {**pending, "read_only": False}).status_code, 200)
        self.assertTrue(self.client.get("/api/tools/permissions", base_url="https://localhost").json["read_only"])
