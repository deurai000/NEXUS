import os
import unittest
from unittest.mock import patch

from flask import Flask, abort, request
from PIL import Image

from controllers import screen


class ScreenTests(unittest.TestCase):
    def setUp(self):
        self.display = screen.Display("Monitor A", (-800, 0, 0, 600))
        self.user = {"id": 1}
        self.clock = self.enterContext(patch.object(screen.time, "monotonic", return_value=1))
        self.monitors = self.enterContext(patch.object(screen, "displays", return_value=[self.display]))
        self.enterContext(patch.object(screen, "get_devices", return_value=[{"id":1,"device_name":"Phone"}]))
        self.enterContext(patch.dict(os.environ, NEXUS_INPUT="0"))
        self.capture = self.enterContext(patch.object(screen.ImageGrab, "grab",
                                      return_value=Image.new("RGB", (800,600), "#24224a")))
        self.mouse = self.enterContext(patch.object(screen,"win32api"))
        self.mouse.GetCursorPos.return_value = (-300, 240)
        app = Flask(__name__)
        def local():
            if request.headers.get("X-Local") != "yes":
                abort(403)
        def csrf():
            if request.form.get("csrf_token") != "test":
                abort(403)
        app.register_blueprint(screen.routes(lambda:self.user,local,csrf)[0])
        self.client = app.test_client()
        self.key = ""

    def send(self, action, **data):
        return self.client.post("/api/screen/"+action,data=dict(key=self.key,csrf_token="test",**data))

    def allow(self):
        response = self.client.post("/api/local/screen",headers={"X-Local":"yes"},
                                    json={"device":1,"monitor":"Monitor A"})
        self.assertEqual(response.status_code,200)
        self.key=self.send("join").json["key"]

    def test_consent(self):
        self.assertEqual(self.send("join").status_code,403)
        self.assertEqual(self.client.post("/api/local/screen",json={"device":1}).status_code,403)
        self.allow()
        self.assertEqual(self.client.post("/api/screen/frame").status_code,403)
        self.user={"id":2}
        self.assertEqual(self.send("frame").status_code,403)
        self.user=None
        self.assertEqual(self.send("frame").status_code,401)
        self.capture.assert_not_called()

    def test_frame(self):
        self.allow()
        r=self.send("frame",quality="balanced")
        self.assertEqual(r.mimetype,"image/jpeg")
        self.assertEqual(r.headers["Cache-Control"],"no-store")
        self.capture.assert_called_once_with(bbox=self.display.box, all_screens=True)
        self.assertEqual(self.send("frame").status_code,429)
        self.send("stop")
        self.assertEqual(self.send("frame").status_code,403)

    def test_expiration(self):
        self.allow()
        self.clock.return_value=605
        self.assertEqual(self.send("frame").status_code,403)
        self.capture.assert_not_called()

    def test_monitor_change(self):
        self.allow()
        self.monitors.return_value=[]
        self.assertEqual(self.send("frame").status_code,409)
        self.capture.assert_not_called()

    def test_pointer(self):
        self.allow()
        self.assertEqual(self.send("pointer",kind="move",x=0,y=0).status_code,403)
        os.environ["NEXUS_INPUT"]="1"
        self.assertEqual(self.send("pointer",kind="move",x=1,y=1).status_code,200)
        self.mouse.SetCursorPos.assert_called_once_with((-1,599))
        self.assertEqual(self.send("pointer",kind="move",x="nan",y=0).status_code,400)
        self.assertEqual(self.send("pointer",kind="move",x=-1,y=0).status_code,400)

    def test_local_stop(self):
        self.allow()
        self.client.post("/api/local/screen",headers={"X-Local":"yes"},json={"stop":True})
        self.assertEqual(self.send("join").status_code,403)

    def test_keyboard_and_video_consent(self):
        self.assertEqual(self.send("offer").status_code, 403)
        self.allow()
        with patch.object(screen.remote, "perform") as send:
            self.assertEqual(self.send("keyboard", kind="enter").status_code, 403)
            os.environ["NEXUS_INPUT"] = "1"
            self.assertEqual(self.send("keyboard", kind="text", text="Hi").status_code, 200)
            send.assert_called_once_with({"action": "text", "text": "Hi"})
            self.send("stop")
            self.assertEqual(self.send("keyboard", kind="enter").status_code, 403)
        self.capture.assert_not_called()

    def test_stream_revocation(self):
        self.allow()
        with patch.object(screen.rtc, "video_offer"), patch.object(screen.rtc.Stream, "answer",
                autospec=True, return_value="answer") as signal:
            self.assertEqual(self.send("offer").status_code, 200)
            stream = signal.call_args.args[0]
            self.assertEqual(self.send("tune", fps=5, quality="data").status_code, 200)
            self.assertEqual(stream.settings, ("data", 5))
            self.assertEqual(self.send("tune", fps=500, quality="data").status_code, 400)
            self.assertIsNotNone(stream.capture(stream, "data"))
            with patch.object(screen, "get_devices", return_value=[]):
                self.assertIsNone(stream.capture(stream, "data"))
            self.assertTrue(stream.stopped.is_set())
            self.assertEqual(self.send("join").status_code, 403)
