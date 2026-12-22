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

    def test_startup(self):
        self.assertIn("pythonw.exe",startup.command())
        self.assertTrue(startup.command().endswith("--startup"))
        with patch.object(startup, "winreg") as reg:
            startup.set_enabled(True)
            reg.SetValueEx.assert_called_once()
            reg.QueryValueEx.return_value=(startup.command(),1)
            startup.set_enabled(False)
            reg.DeleteValue.assert_called_once()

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
