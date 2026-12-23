import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from controllers import auth, gpu, startup, trusted

# Use a temporary database even while importing the Flask application.
tmp = tempfile.TemporaryDirectory()
auth.DB_PATH = Path(tmp.name) / 'nexus.db'
sys.modules['config'] = SimpleNamespace(HOST="127.0.0.1", PORT=5000, SECRET_KEY=os.urandom(32))
import app


class ReleaseTests(unittest.TestCase):
    def test_controller_pages_have_recovery_and_release_version(self):
        from controllers.version import VERSION
        client = app.app.test_client()
        with patch.object(app, "authenticated", return_value=True):
            for path, _, _ in app.PAGES.values():
                with self.subTest(path=path):
                    html = client.get(path).get_data(as_text=True)
                    self.assertEqual(html.count('id="offline"'), 1)
                    self.assertIn('aria-label="Connection lost. Retry now"', html)
            self.assertIn("NEXUS " + VERSION, client.get("/settings").get_data(as_text=True))

    def test_page_access(self):
        client = app.app.test_client()
        with patch.object(app, "authenticated", return_value=False):
            for path, _, _ in app.PAGES.values():
                self.assertEqual(client.get(path).location, "/pair")
            self.assertEqual(client.get("/api/connection").status_code, 401)

    def test_isolated_pages(self):
        client = app.app.test_client()
        with patch.object(app, "authenticated", return_value=True):
            for page, (path, _, _) in app.PAGES.items():
                html = client.get(path).get_data(as_text=True)
                self.assertIn(f'id="{page}"', html)
                self.assertEqual('id="clock"' in html, page == "home")
                self.assertEqual('id="pad"' in html, page == "remote")
                self.assertEqual('id="volume"' in html, page == "audio")
                self.assertEqual("<canvas" in html, page == "stats")
            with patch.object(app, "get_system_stats") as stats:
                self.assertTrue(client.get("/api/connection").json["connected"])
                stats.assert_not_called()

    def test_presentation_page(self):
        with patch.object(app, "authenticated", return_value=True):
            client = app.app.test_client()
            html = client.get("/presentation").get_data(as_text=True)
            for action in ("present", "present_current", "next_slide", "previous_slide", "fullscreen", "end_show"):
                self.assertIn(f'data-slide="{action}"', html)
            self.assertIn('id="elapsed"', html)
            self.assertLess(html.index("/static/js/presentation.js"), html.index("/static/js/tools.js"))
            self.assertNotIn('id="elapsed"', client.get("/").get_data(as_text=True))
            self.assertIn('href="/presentation"', client.get("/remote").get_data(as_text=True))

    def test_media_access(self):
        client = app.app.test_client()
        with patch.object(app, "playback_status", return_value={"state": "playing"}) as playback, \
                patch.object(app, "get_audio_status", return_value={"volume": 35, "muted": False}), \
                patch.object(app, "control_media", return_value={}) as command:
            self.assertEqual(client.get("/api/media").status_code, 401)
            self.assertEqual(client.post("/api/media/control").status_code, 401)
            playback.assert_not_called()
            with patch.object(app, "authenticated", return_value=True):
                self.assertIn("media.js", client.get("/media").get_data(as_text=True))
                data = client.get("/api/media")
                self.assertTrue(data.cache_control.no_store)
                self.assertEqual(data.json["playback"]["state"], "playing")
                self.assertEqual(client.post("/api/media/control").status_code, 403)
                command.assert_not_called()
                with client.session_transaction() as session:
                    token = session["csrf_token"]
                result = client.post("/api/media/control", data={"action":"play_pause","csrf_token":token})
                self.assertEqual(result.status_code, 200)
                command.assert_called_once_with("play_pause", None)

    @patch.dict(os.environ, NEXUS_POWER="0", NEXUS_PROJECTION="0")
    def test_pc_control_permissions(self):
        client = app.app.test_client()
        with patch("controllers.power.request_power") as power, \
                patch.object(app, "change_display_mode", return_value={"success": True}) as display:
            self.assertEqual(client.post("/api/displays/control").status_code, 401)
            with patch.object(app, "current_device", return_value={"id": 1}):
                self.assertIn("pc-controls.js", client.get("/displays").get_data(as_text=True))
                with client.session_transaction() as session:
                    token = session["csrf_token"]
                power_data = dict(action="restart", confirm="restart", csrf_token=token)
                display_data = dict(mode="external", confirm="external", csrf_token=token)
                self.assertEqual(client.post("/api/power", data=power_data).status_code, 403)
                self.assertEqual(client.post("/api/displays/control", data=display_data).status_code, 403)
                os.environ["NEXUS_PROJECTION"] = "1"
                flags = client.get("/api/tools/permissions").json
                self.assertTrue(flags["projection"])
                self.assertFalse(flags["power"])
                self.assertEqual(client.post("/api/power", data=power_data).status_code, 403)
                for field, value, code in [("csrf_token", "", 403), ("confirm", "", 400), ("confirm", "extend", 400)]:
                    response = client.post("/api/displays/control", data={**display_data, field:value})
                    self.assertEqual(response.status_code, code)
                display.assert_not_called()
                self.assertEqual(client.post("/api/displays/control", data=display_data).status_code, 200)
                display.assert_called_once_with("external")
                power.assert_not_called()

    def test_keyboard_layout(self):
        with patch.object(app, "authenticated", return_value=True):
            html = app.app.test_client().get("/remote").get_data(as_text=True)
            for key in app.remote.KEYS:
                self.assertIn(f'data-special="{key}"', html)
            for name in app.remote.MODIFIERS:
                self.assertIn(f'data-modifier="{name}"', html)
            self.assertIn("ctrl+shift", html)

    def test_release_version(self):
        from controllers.version import VERSION
        with patch.object(app, "authenticated", return_value=True):
            html = app.app.test_client().get("/settings").get_data(as_text=True)
            self.assertIn("NEXUS " + VERSION, html)

    def test_launch_requires_pairing_and_csrf(self):
        client = app.app.test_client()
        with patch.object(app, "launch_application") as launch:
            self.assertEqual(client.post("/api/launch").status_code, 401)
            with patch.object(app, "authenticated", return_value=True):
                html = client.get("/applications").get_data(as_text=True)
                self.assertIn('id="newWorkspace"', html)
                self.assertEqual(client.post("/api/launch", data={"app_id":"chrome"}).status_code, 403)
                launch.assert_not_called()
                with client.session_transaction() as session:
                    data = {"csrf_token": session["csrf_token"], "app_id": "chrome"}
                launch.return_value = {"success": False, "message": "Application no longer installed"}
                response = client.post("/api/launch", data=data)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json["error"], launch.return_value["message"])
                launch.return_value = {"success": True, "message": "Opening Chrome"}
                self.assertTrue(client.post("/api/launch", data=data).json["success"])

    def test_application_access(self):
        client = app.app.test_client()
        url = "/api/applications"
        icon = url + "/example/icon"
        with patch.object(app.applications, "catalog", return_value={}), patch.object(app.applications, "listing", return_value={"apps": []}) as listing, \
                patch.object(app.applications, "app_icon", return_value=b"image") as image:
            with patch.object(app, "authenticated", return_value=False):
                for path in (url, icon):
                    self.assertEqual(client.get(path).status_code, 401)
                self.assertEqual(client.post(url).status_code, 401)
                listing.assert_not_called()
                image.assert_not_called()
            with patch.object(app, "authenticated", return_value=True):
                client.get("/applications")
                with client.session_transaction() as session:
                    token = session["csrf_token"]
                self.assertEqual(client.post(url).status_code, 403)
                listing.assert_not_called()
                self.assertEqual(client.get(url).json, {"apps": [], "removable": []})
                listing.assert_called_once_with(False)
                self.assertEqual(client.post(url, data={"csrf_token": token}).status_code, 200)
                listing.assert_called_with(True)
                response = client.get(icon)
                self.assertEqual(response.mimetype, "image/png")
                self.assertEqual(response.data, b"image")
                self.assertTrue(response.cache_control.no_store)
                image.return_value = None
                self.assertEqual(client.get(icon).status_code, 404)

    def test_uninstall_remote_guard(self):
        client = app.app.test_client()
        with patch.object(app.removals, "waiting", return_value=True):
            for path in ("/api/tools/input", "/api/screen/pointer", "/api/windows/control"):
                self.assertEqual(client.post(path).status_code, 409)
        self.assertEqual(client.post("/api/uninstall").status_code, 401)
        with patch.object(app, "MANAGEMENT_TOKEN", "local-test"):
            self.assertEqual(client.post("/api/local/uninstall/decide").status_code, 403)
            self.assertEqual(client.post("/api/local/uninstall/decide",
                headers={"X-Nexus-Management-Token": "local-test", "X-Forwarded-For": "127.0.0.1"}).status_code, 403)

    def test_gpu(self):
        self.assertEqual(gpu.busiest({"pid_1_luid_x_eng_0":20,
                                      "pid_2_luid_x_eng_0":35,
                                      "pid_3_luid_x_eng_1":48}),55)
        self.assertIsNone(gpu.busiest({}))
        self.assertEqual(gpu.busiest({"pid_1_luid_x":105}),100)

    def test_dns(self):
        self.assertEqual(trusted.validate_host("My-PC.duckdns.org"), "my-pc.duckdns.org")
        with self.assertRaises(ValueError):
            trusted.validate_host("example.com")
        with self.assertRaises(ConnectionError):
            trusted.proxy_environment("8.8.8.8")
        with patch.object(trusted, 'hostname', return_value='test.duckdns.org'):
            config = trusted.caddy_config("192.168.1.2")
            self.assertIn("bind 192.168.1.2", config)
            self.assertIn("respond /api/local/* 404", config)
            self.assertIn("respond @outside 403", config)

    def test_unpaired_endpoints(self):
        client = app.app.test_client()
        with patch.object(app, "get_system_stats") as stats:
            for url in ("/api/system", "/api/connection", "/api/health"):
                response = client.get(url)
                self.assertEqual(response.status_code, 401)
                self.assertNotIn("application", response.json)
                self.assertTrue(response.cache_control.no_store)
            stats.assert_not_called()

    @patch.dict(app.app.config, PREFERRED_URL_SCHEME="https")
    def test_pairing_via_pc_and_revocation(self):
        pc = app.app.test_client()
        phone = app.app.test_client()
        headers = {"X-Nexus-Management-Token": "test-management"}
        root = "/api/local/pairing/"
        network = {"ip": "192.168.1.2", "url": "https://test.invalid"}
        with patch.object(app, "MANAGEMENT_TOKEN", "test-management"), \
                patch.object(app, "get_network_info", return_value=network), \
                patch.object(app, "pairing_manager", app.PairingManager()):
            self.assertEqual(pc.post(root + "generate").status_code, 403)
            forwarded = {**headers, "X-Forwarded-Proto": "https"}
            self.assertEqual(pc.post(root + "generate", headers=forwarded).status_code, 403)
            token = pc.post(root + "generate", headers=headers).json["token"]
            payload = dict(device_name="Phone", token=token)
            request = phone.post("/api/pair/request", json=payload)
            self.assertEqual(request.status_code, 201)
            self.assertEqual(phone.post("/api/pair/request", json=payload).status_code, 400)
            credentials = request.json
            decision = dict(request_id=credentials["request_id"], approved=True)
            self.assertEqual(phone.post(root + "decide", json=decision, headers=forwarded).status_code, 403)
            self.assertEqual(phone.post("/api/pair/status", json=credentials).json["status"], "pending")
            self.assertEqual(pc.post(root + "decide", json=decision, headers=headers).status_code, 200)
            self.assertEqual(phone.post("/api/pair/status", json=credentials).json["status"], "approved")
            self.assertEqual(phone.post("/api/pair/redeem", json=credentials).status_code, 200)
            cookie = phone.get_cookie(app.DEVICE_COOKIE)
            self.assertTrue(cookie.secure and cookie.http_only and cookie.same_site == "Strict")
            self.assertEqual(phone.get("/api/health").json["status"], "online")
            self.assertEqual(pc.get("/api/health").status_code, 401)
            app.revoke_token(cookie.value)
            self.assertEqual(phone.get("/api/health").status_code, 401)
            self.assertEqual(phone.get("/api/system").status_code, 401)

    def test_pairing_requires_https(self):
        for action in ("request", "status", "redeem"):
            response = app.app.test_client().post("/api/pair/" + action, json={}, base_url="http://localhost")
            self.assertEqual(response.status_code, 403)

    def test_pairing_validation_and_expiry(self):
        manager = app.PairingManager()
        token = manager.generate("https://test.invalid")["token"]
        self.assertIsNone(manager.create_request("é", "Phone"))
        for name in (" ", "Phone\nOther", "x" * 65, None):
            self.assertIsNone(manager.create_request(token, name))
        request = manager.create_request(token, "Test phone")
        rid = request["request_id"]
        self.assertEqual(manager.get_status(rid, "é"), "invalid")
        self.assertTrue(manager.decide(rid, False))
        self.assertEqual(manager.get_status(**request), "rejected")
        self.assertIsNone(manager.consume_approved(**request))
        token = manager.generate("https://test.invalid")["token"]
        request = manager.create_request(token, "Tablet")
        self.assertTrue(manager.decide(request["request_id"], True))
        with patch("controllers.pairing.time.time", return_value=float("inf")):
            self.assertEqual(manager.get_status(**request), "invalid")
            self.assertIsNone(manager.consume_approved(**request))

    def test_startup(self):
        self.assertIn("pythonw.exe",startup.command())
        self.assertTrue(startup.command().endswith("--startup"))
        with patch.object(startup, "winreg") as reg:
            startup.set_enabled(True)
            reg.SetValueEx.assert_called_once()
            reg.QueryValueEx.return_value=(startup.command(),1)
            startup.set_enabled(False)
            reg.DeleteValue.assert_called_once()

    @patch.dict(app.app.config, PREFERRED_URL_SCHEME="https")
    @patch.dict(os.environ, NEXUS_POWER="1")
    def test_pair_and_control(self):
        c = app.app.test_client()
        self.assertEqual(c.post('/api/power').status_code,401)
        self.assertEqual(c.get('/api/system').status_code,401)
        token = app.pairing_manager.generate('https://test.invalid')['token']
        data = c.post('/api/pair/request',json=dict(token=token,device_name='Test phone')).json
        self.assertEqual(c.post('/api/pair/redeem',json=data).status_code,403)
        self.assertTrue(app.pairing_manager.decide(data['request_id'],True))
        self.assertEqual(c.post('/api/pair/redeem',json=data).status_code,200)
        self.assertEqual(c.post('/api/pair/redeem',json=data).status_code,403)
        self.assertIn('gpu',c.get('/api/system').json)
        self.assertEqual(c.get('/').status_code,200)
        with c.session_transaction() as sess:
            csrf = sess['csrf_token']
        with patch('controllers.power.request_power') as power:
            self.assertEqual(c.post('/api/power',data=dict(action='lock')).status_code,403)
            self.assertEqual(c.post('/api/power',data=dict(action='lock',csrf_token=csrf)).status_code,400)
            power.assert_not_called()
            for action in ('lock','sleep','restart','shutdown'):
                r=c.post('/api/power',data=dict(action=action,confirm=action,csrf_token=csrf))
                self.assertEqual(r.status_code,200)
                power.assert_called_with(action)
        c.post('/logout',data=dict(csrf_token=csrf))
        self.assertEqual(c.get('/api/system').status_code,401)


if __name__ == '__main__':
    unittest.main()
