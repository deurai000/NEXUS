import tempfile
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
