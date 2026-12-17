import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask, abort, request

from controllers import applications, uninstall


class UninstallTests(unittest.TestCase):
    def setUp(self):
        server = Flask(__name__)
        self.manager = uninstall.Requests()
        self.device = {"id": 5, "device_name": "Phone"}
        self.client = server.test_client()

        def csrf():
            if request.form.get("csrf_token") != "test":
                abort(403)

        def local():
            if request.headers.get("X-Test-Management") != "ok":
                abort(403)

        server.register_blueprint(uninstall.routes(self.manager, lambda: self.device, csrf, local))
        self.entry = applications.App("Reader", b"pidl", "Vendor.Reader_123456789abcd")
        self.catalog = self.enterContext(patch.object(applications, "catalog", return_value={"reader": self.entry}))
        self.active = self.enterContext(patch.object(uninstall.auth, "get_devices", return_value=[self.device]))
        self.remove_original = uninstall.remove
        self.remove = self.enterContext(patch.object(uninstall, "remove", return_value="completed"))
        self.thread = self.enterContext(patch.object(uninstall.threading, "Thread"))

    def create(self):
        response = self.client.post("/api/uninstall", data=dict(app_id="reader", csrf_token="test"))
        self.assertEqual(response.status_code, 202)
        return response.json["request_id"]

    def decide(self, rid, approved):
        return self.client.post("/api/local/uninstall/decide", headers={"X-Test-Management": "ok"},
                                json=dict(request_id=rid, approved=approved))

    def test_denied(self):
        self.assertEqual(self.client.post("/api/uninstall", data={"app_id": "reader"}).status_code, 403)
        self.assertEqual(self.client.post("/api/uninstall", data=dict(app_id="unknown", csrf_token="test")).status_code, 400)
        rid = self.create()
        self.assertEqual(self.client.post("/api/local/uninstall/decide",
                         json=dict(request_id=rid, approved=True)).status_code, 403)
        self.assertEqual(self.decide(rid, "yes").status_code, 409)
        self.assertEqual(self.manager.pending()["app"], "Reader")
        self.assertTrue(self.manager.waiting())
        self.assertEqual(self.decide(rid, False).json["status"], "declined")
        self.assertFalse(self.manager.waiting())
        self.assertEqual(self.decide(rid, True).status_code, 409)
        self.thread.assert_not_called()

    def test_expiry_and_ownership(self):
        rid = self.create()
        self.device = {"id": 6}
        self.assertEqual(self.client.get("/api/uninstall/" + rid).status_code, 404)
        self.manager.job["deadline"] = 0
        self.assertEqual(self.decide(rid, True).status_code, 409)
        self.device = None
        self.assertEqual(self.client.post("/api/uninstall").status_code, 401)
        self.thread.assert_not_called()

    def test_only_one_approval(self):
        rid = self.create()
        self.assertEqual(self.decide(rid, True).status_code, 200)
        self.assertEqual(self.decide(rid, True).status_code, 409)
        self.thread.return_value.start.assert_called_once()
        self.manager._execute(self.manager.job)
        self.remove.assert_called_once_with(uninstall.target(self.entry))
        self.assertEqual(self.client.get("/api/uninstall/" + rid).json["status"], "completed")

    def test_revoked_before_execution(self):
        self.decide(self.create(), True)
        self.active.return_value = []
        self.manager._execute(self.manager.job)
        self.remove.assert_not_called()

    def test_changed_target(self):
        self.decide(self.create(), True)
        self.catalog.return_value = {"reader": applications.App("Other", b"new", "Other_123456789abcd")}
        self.manager._execute(self.manager.job)
        self.remove.assert_not_called()

    def test_settings_and_exact_package(self):
        with patch.object(uninstall.os, "startfile") as start, patch.object(uninstall.subprocess, "run") as run:
            with patch.object(uninstall, "_products", return_value=[]):
                manual = uninstall.target(applications.App("Test", Path("C:/Apps/Test.exe")))
                self.assertEqual(self.remove_original(manual), "settings")
                start.assert_called_once_with("ms-settings:appsfeatures")
            run.return_value.returncode = 0
            self.assertEqual(self.remove_original(uninstall.target(self.entry)), "completed")
            env = run.call_args.kwargs["env"]
            self.assertEqual(env["NEXUS_REMOVE_FAMILY"], self.entry.family)
            self.assertNotIn("NEXUS_MANAGEMENT_TOKEN", env)
            self.assertFalse(run.call_args.kwargs["shell"])
