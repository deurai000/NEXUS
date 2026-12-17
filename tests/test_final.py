import os
import unittest
from unittest.mock import patch

from flask import Flask

from controllers import remote, sharing, tools_api


class FinalTests(unittest.TestCase):
    def test_drag_cleanup(self):
        with patch.object(remote, "win32api") as api:
            api.GetCursorPos.return_value = (0, 0)
            api.SetCursorPos.side_effect = OSError()
            with self.assertRaises(OSError):
                remote.perform({"action": "drag", "x": "40", "y": "-8"})
            self.assertEqual(api.mouse_event.call_args.args[0], remote.vk.MOUSEEVENTF_LEFTUP)

    def test_shortcuts(self):
        with patch.object(remote, "win32api") as api:
            for action, keys in remote.SHORTCUTS.items():
                api.reset_mock()
                remote.perform({"action": action})
                self.assertEqual(api.keybd_event.call_count, len(keys)*2)
            remote.perform({"action": "double"})
            self.assertEqual(api.mouse_event.call_count, 4)

    def test_clipboard_scope(self):
        app = Flask(__name__)
        app.register_blueprint(tools_api.create_tools(lambda:True, lambda:"token"))
        client = app.test_client()
        def read():
            return client.post("/api/tools/clipboard",data={"action":"read"},
                               headers={"X-CSRF-Token":"token"})
        with patch.dict(os.environ, NEXUS_CLIPBOARD="0"), patch.object(sharing,"clipboard") as clip:
            self.assertEqual(read().status_code,403)
            clip.OpenClipboard.assert_not_called()
            os.environ["NEXUS_CLIPBOARD"]="1"
            clip.GetClipboardData.return_value="Example"
            self.assertEqual(read().json["text"], "Example")
            sharing.exchange_text("write","Test")
            clip.SetClipboardText.assert_called_once()
            self.assertEqual(clip.CloseClipboard.call_count,2)

    def test_audio_selection(self):
        with patch.object(sharing,"AudioUtilities") as audio:
            audio.GetAllDevices.return_value=[]
            with self.assertRaises(ValueError):
                sharing.outputs("missing")
            audio.SetDefaultDevice.assert_not_called()
