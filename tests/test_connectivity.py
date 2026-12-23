import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from controllers import network, preferences, trusted
from controllers.discovery import LocalPCs, SERVICE


class ConnectivityTests(unittest.TestCase):
    def test_migrate_preferences(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(preferences, "FILE", Path(folder, "prefs")):
            old = dict(preferences.defaults(), remember=True, grants=["files"])
            old.pop("connection")
            preferences.FILE.write_text(json.dumps(old))
            self.assertEqual(preferences.load(), dict(old, connection="auto"))
            with self.assertRaises(ValueError):
                preferences.save(dict(old, connection="public"))

    @patch.dict(os.environ, NEXUS_CONNECTION="tailscale", NEXUS_MANAGEMENT_TOKEN="example")
    @patch.object(network, "TAILSCALE")
    @patch("controllers.network.subprocess.run")
    def test_tail_identity_and_binding(self, run, cli):
        node = dict(DNSName="Work.Sample.ts.net.", TailscaleIPs=["fd00::1", "100.80.0.5"])
        run.return_value.stdout = json.dumps(dict(BackendState="Running", Self=node))
        result = network.get_network_info()
        self.assertEqual(result["url"], "https://work.sample.ts.net:8443/")
        self.assertNotIn("NEXUS_MANAGEMENT_TOKEN", run.call_args.kwargs["env"])
        config = trusted.caddy_config(result["ip"], result["host"])
        for expected in ("bind 100.80.0.5", "get_certificate tailscale", "remote_ip 100.64.0.0/10",
                         "strict_sni_host", "respond /api/local/* 404", "reverse_proxy 127.0.0.1:5000"):
            self.assertIn(expected, config)
        self.assertNotIn("duckdns", config)
        self.assertNotIn("192.168.", config)
        for change in (dict(DNSName="other.invalid"), dict(TailscaleIPs=["198.51.100.2"]),
                       dict(DNSName="bad host.sample.ts.net.")):
            run.return_value.stdout = json.dumps(dict(BackendState="Running", Self={**node, **change}))
            with self.assertRaises(ConnectionError):
                network.get_network_info()
        cli.is_file.return_value = False
        with self.assertRaisesRegex(RuntimeError, "Install Tailscale"):
            network.get_network_info()

    @patch.dict(os.environ, NEXUS_CONNECTION="tailscale")
    def test_tail_change_during_startup(self):
        proxy = Mock()
        proxy.poll.return_value = None
        with patch.object(network, "tail_identity", return_value=("pc.sample.ts.net", "100.80.0.7")):
            with self.assertRaisesRegex(ConnectionError, "changed"):
                trusted.wait_trusted(proxy, "100.80.0.6", "pc.sample.ts.net")

    @patch.dict(os.environ, NEXUS_CONNECTION="lan")
    def test_lan_uses_stable_name_without_duckdns(self):
        with patch.object(network, "get_local_ip", side_effect=["192.168.0.5", "10.0.0.5"]), \
                patch.object(network, "hostname", side_effect=AssertionError):
            first, second = network.get_network_info(), network.get_network_info()
        self.assertEqual(first["url"], second["url"])
        self.assertNotEqual(first["ip"], second["ip"])
        self.assertIn(first["host"], trusted.caddy_config(second["ip"]))

    def test_discovery_limits_names_and_removes_departed_pcs(self):
        peers = LocalPCs()
        peers.own = "nexus-aaaaaaaaaaaa." + SERVICE
        valid = "nexus-123456789abc." + SERVICE
        for name in (peers.own, valid, valid, "unexpected." + SERVICE, "nexus-123456789abc.example.org"):
            peers.add_service(None, SERVICE, name)
        self.assertEqual(peers.hosts(), ["nexus-123456789abc.local"])
        peers.remove_service(None, SERVICE, valid)
        self.assertEqual(peers.hosts(), [])

    def test_pc_list_requires_authorization(self):
        import app
        client = app.app.test_client()
        self.assertEqual(client.get("/api/computers").status_code, 401)
        with patch.object(app, "authenticated", return_value=True), \
                patch.object(app.local_pcs, "hosts", return_value=["nexus-123456789abc.local"]):
            with patch.dict(os.environ, NEXUS_CONNECTION="lan"):
                self.assertEqual(len(client.get("/api/computers").json["nearby"]), 1)
            with patch.dict(os.environ, NEXUS_CONNECTION="tailscale"):
                self.assertEqual(client.get("/api/computers").json["nearby"], [])
            self.assertIn(b"/static/js/tools.js", client.get("/windows").data)
