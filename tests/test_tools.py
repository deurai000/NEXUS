import ctypes
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from controllers import exchange, remote, tools_api


class ToolsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(exchange, "ROOT", Path(tmp.name) / "Transfer"))
        self.enterContext(patch.dict(os.environ, NEXUS_FILES="1", NEXUS_INPUT="1"))
        self.auth = True
        app = Flask(__name__)
        app.config.update(TESTING=True, MAX_CONTENT_LENGTH=16384)
        app.register_blueprint(tools_api.create_tools(lambda: self.auth, lambda: "csrf"))
        self.client = app.test_client()
        self.headers = {"X-CSRF-Token": "csrf", "X-File-Name": "report.pdf"}

    def post(self, route, data):
        return self.client.post("/api/tools/" + route, data=data, headers=self.headers)

    def test_permissions(self):
        self.auth = False
        self.assertEqual(self.client.get("/api/tools/files").status_code, 401)
        self.auth = True
        self.assertEqual(self.client.post("/api/tools/input").status_code, 403)
        os.environ.update(NEXUS_FILES="0", NEXUS_INPUT="0")
        self.assertEqual(self.post("input", {"action":"click"}).status_code, 403)
        self.assertEqual(self.post("files", b"hi").status_code, 403)
        self.assertEqual(self.client.get("/api/tools/files/test.txt").status_code, 403)

    def test_file_roundtrip(self):
        data = b'abc' * 10000
        self.assertEqual(self.post("files", data).status_code, 201)
        self.assertEqual(self.post("files", b'different').status_code, 400)
        self.assertEqual((exchange.ROOT / "Inbox/report.pdf").read_bytes(), data)
        self.assertEqual(self.client.get("/api/tools/files/report.pdf").status_code, 404)
        (exchange.folder("Outbox") / "hello.txt").write_bytes(data)
        self.assertEqual(self.client.get("/api/tools/files").json["files"][0]["size"],len(data))
        with self.client.get("/api/tools/files/hello.txt") as r:
            self.assertEqual(r.data,data)
            self.assertIn('attachment',r.headers['Content-Disposition'])

    def test_limits(self):
        for name in ("../x.txt","C:\\test.txt","a.exe","CON.txt","file:stream.txt",""):
            self.assertFalse(exchange.valid(name))
        with self.assertRaises(ValueError):
            exchange.receive("a.txt", io.BytesIO(),exchange.LIMIT+1)

    def test_remote(self):
        with patch.object(remote,"win32api") as api:
            api.GetCursorPos.return_value=(10,20)
            self.assertEqual(self.post("input",dict(action="move",x=3,y=-2)).status_code,204)
            api.SetCursorPos.assert_called_once_with((13,18))
            self.assertEqual(self.post("input",dict(action="move",x=999,y=0)).status_code,400)
            self.post("input",dict(action="click"))
            self.assertEqual(api.mouse_event.call_count,2)
        self.assertEqual(ctypes.sizeof(remote.Input),40)
        with patch.object(remote.ct.windll.user32,"SendInput",return_value=6) as send:
            remote.type_text("한😀")
            self.assertEqual(send.call_args.args[0],6)
            with self.assertRaises(ValueError):
                remote.type_text("no\n")

    def test_workspace(self):
        with patch.object(tools_api,"launch_application",return_value={"success":True}) as run:
            self.assertEqual(self.post("workspace",dict(app=["chrome","unknown"])).status_code,400)
            run.assert_not_called()
            self.assertEqual(self.post("workspace",dict(app=["chrome","vscode"])).status_code,200)
            self.assertEqual(run.call_count,2)
