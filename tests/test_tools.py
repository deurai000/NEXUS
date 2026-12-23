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

    def test_upload_boundaries_and_partial_cleanup(self):
        for data, declared in [(b"ab", 3), (b"abcd", 3), (b"", 0)]:
            with self.assertRaises(ValueError):
                exchange.receive("test.txt", io.BytesIO(data), declared)
            self.assertEqual(list(exchange.folder("Inbox").iterdir()), [])
        with patch.object(exchange, "LIMIT", 3):
            self.assertEqual(self.post("files", b"abcd").status_code, 413)
            self.assertEqual(self.post("files", b"abc").status_code, 201)

    def test_upload_names_and_outbox_limits(self):
        for name in ("..%2Ftest.txt", "..%5Ctest.txt", "bad%FF.txt", "CON.pdf"):
            self.headers["X-File-Name"] = name
            self.assertEqual(self.post("files", b"test").status_code, 400)
        self.headers["X-File-Name"] = "caf%C3%A9.txt"
        self.assertEqual(self.post("files", b"ok").status_code, 201)
        self.assertEqual((exchange.folder("Inbox") / "café.txt").read_bytes(), b"ok")
        outbox = exchange.folder("Outbox")
        (outbox / "empty.txt").touch()
        (outbox / "large.txt").write_bytes(b"abcd")
        with patch.object(exchange, "LIMIT", 3):
            self.assertEqual(exchange.listing(), [])
            self.assertEqual(self.client.get("/api/tools/files/large.txt").status_code, 404)

    def test_clipboard_unicode_and_file_permissions_are_independent(self):
        with patch.dict(os.environ, NEXUS_CLIPBOARD="1", NEXUS_FILES="0"), \
                patch.object(tools_api.sharing, "clipboard") as clip:
            text = "क" * 2048
            self.assertEqual(self.post("clipboard", {"action":"write", "text":text}).status_code, 200)
            clip.SetClipboardText.assert_called_once()
            self.assertEqual(self.post("clipboard", {"action":"write", "text":text+"x"}).status_code, 400)
            self.assertEqual(self.client.get("/api/tools/files").status_code, 403)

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

    def test_mouse_buttons_and_wheel(self):
        with patch.object(remote, "win32api") as api:
            for action in ("click", "double", "secondary"):
                self.assertEqual(self.post("input", dict(action=action)).status_code, 204)
            for y in (-120, 120):
                self.assertEqual(self.post("input", dict(action="scroll", y=y)).status_code, 204)
            vk = remote.vk
            self.assertEqual([c.args[0] for c in api.mouse_event.call_args_list],
                             [vk.MOUSEEVENTF_LEFTDOWN, vk.MOUSEEVENTF_LEFTUP] * 3 +
                             [vk.MOUSEEVENTF_RIGHTDOWN, vk.MOUSEEVENTF_RIGHTUP] +
                             [vk.MOUSEEVENTF_WHEEL] * 2)
            self.assertEqual([c.args[3] for c in api.mouse_event.call_args_list[-2:]], [-120, 120])

    def test_mouse_rejects_invalid_motion_before_windows(self):
        with patch.object(remote, "win32api") as api:
            for action, value in [("move", "1_2"), ("move", "1.2"), ("scroll", 513),
                                  ("drag", 4097), ("drag", 0), ("drag", "bad")]:
                with self.subTest(action=action, value=value):
                    response = self.post("input", dict(action=action, x=0, y=value))
                    self.assertEqual(response.status_code, 400)
            self.assertFalse(api.mock_calls)

    def test_drag_finishes_and_releases_button(self):
        with patch.object(remote, "win32api") as api, patch.object(remote.time, "sleep"):
            api.GetCursorPos.return_value = (50, 70)
            response = self.post("input", dict(action="drag", x=-80, y=40))
            self.assertEqual(response.status_code, 204)
            api.SetCursorPos.assert_called_with((-30, 110))
            self.assertEqual([c.args[0] for c in api.mouse_event.call_args_list],
                             [remote.vk.MOUSEEVENTF_LEFTDOWN, remote.vk.MOUSEEVENTF_LEFTUP])

    def test_special_keys_and_function_keys(self):
        vk = remote.vk
        with patch.object(remote, "win32api") as api:
            for n in range(1, 13):
                self.assertEqual(self.post("input", {"action": f"f{n}"}).status_code, 204)
                self.assertEqual(api.keybd_event.call_args.args, (vk.VK_F1 + n - 1, 0, vk.KEYEVENTF_KEYUP, 0))
            api.reset_mock()
            self.assertEqual(self.post("input", {"action": "ctrl+shift+right"}).status_code, 204)
            ext, up = vk.KEYEVENTF_EXTENDEDKEY, vk.KEYEVENTF_KEYUP
            self.assertEqual([(c.args[0], c.args[2]) for c in api.keybd_event.call_args_list],
                             [(vk.VK_CONTROL, 0), (vk.VK_SHIFT, 0), (vk.VK_RIGHT, ext),
                              (vk.VK_RIGHT, ext | up), (vk.VK_SHIFT, up), (vk.VK_CONTROL, up)])

    def test_keyboard_rejects_unknown_and_denied_actions(self):
        with patch.object(remote, "win32api") as api:
            for key in ["f13", "ctrl", "alt+f4", "unknown", "ctrl+shift+"]:
                self.assertEqual(self.post("input", {"action": key}).status_code, 400)
            self.assertEqual(self.client.post("/api/tools/input", data={"action": "f1"}).status_code, 403)
            with patch.dict(os.environ, NEXUS_INPUT="0"):
                self.assertEqual(self.post("input", {"action": "copy"}).status_code, 403)
            self.auth = False
            self.assertEqual(self.post("input", {"action": "save"}).status_code, 401)
            api.keybd_event.assert_not_called()

    def test_modifiers_release_even_on_partial_failure(self):
        for fail_at in (3, 4):
            with self.subTest(fail_at=fail_at), patch.object(remote, "win32api") as api:
                def fail_once(*args):
                    if api.keybd_event.call_count == fail_at:
                        raise OSError("Interrupted")
                api.keybd_event.side_effect = fail_once
                self.assertEqual(self.post("input", {"action": "ctrl+shift+right"}).status_code, 409)
                last = api.keybd_event.call_args_list[-2:]
                self.assertEqual([c.args[0] for c in last], [remote.vk.VK_SHIFT, remote.vk.VK_CONTROL])
                self.assertTrue(all(c.args[2] & remote.vk.KEYEVENTF_KEYUP for c in last))

    def test_keyboard_text_validation(self):
        with patch.object(remote.ct.windll.user32, "SendInput", return_value=2) as send:
            for value in ("", "x" * 513, "a\tb"):
                self.assertEqual(self.post("input", {"action": "text", "text": value}).status_code, 400)
            send.assert_not_called()
            self.assertEqual(self.post("input", {"action": "text", "text": "x"}).status_code, 204)
            self.assertEqual(self.post("input", {"action": "text", "text": "xy"}).status_code, 409)

    def test_presentation_shortcuts_and_authorization(self):
        vk = remote.vk
        expected = {"previous_slide": [vk.VK_PRIOR], "next_slide": [vk.VK_NEXT],
                    "present": [vk.VK_F5], "present_current": [vk.VK_SHIFT, vk.VK_F5],
                    "fullscreen": [vk.VK_F11], "end_show": [vk.VK_ESCAPE]}
        with patch.object(remote, "win32api") as api:
            for action, keys in expected.items():
                with self.subTest(action=action):
                    api.reset_mock()
                    with patch.dict(os.environ, NEXUS_INPUT="0"):
                        self.assertEqual(self.post("input", {"action": action}).status_code, 403)
                    api.keybd_event.assert_not_called()
                    self.assertEqual(self.post("input", {"action": action}).status_code, 204)
                    events = api.keybd_event.call_args_list
                    self.assertEqual([e.args[0] for e in events], keys + keys[::-1])
                    self.assertEqual([bool(e.args[2] & vk.KEYEVENTF_KEYUP) for e in events],
                                     [False] * len(keys) + [True] * len(keys))

    def test_workspace(self):
        with patch.object(tools_api, "listed", side_effect={"chrome", "vscode"}.__contains__), \
                patch.object(tools_api,"launch_application",return_value={"success":True}) as run:
            self.assertEqual(self.post("workspace",dict(app=["chrome","unknown"])).status_code,400)
            run.assert_not_called()
            self.assertEqual(self.post("workspace",dict(app=["chrome","vscode"])).status_code,200)
            self.assertEqual(run.call_count,2)
