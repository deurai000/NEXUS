import socket
import ssl
import unittest
from unittest.mock import Mock, patch

from controllers import trusted
from controllers.discovery import NexusDiscovery


class HttpsTests(unittest.TestCase):
    ip = "192.168.1.4"

    def test_proxy_modes(self):
        for domain in (None, "example.duckdns.org"):
            with self.subTest(domain=domain), patch.object(trusted, "hostname", return_value=domain):
                config = trusted.caddy_config(self.ip)
                for directive in ("admin off", "persist_config off", "strict_sni_host",
                                  "skip_install_trust", "bind " + self.ip, "respond @outside 403",
                                  "respond /api/local/* 404", "reverse_proxy 127.0.0.1:5000"):
                    self.assertIn(directive, config)
                self.assertIn("https://" + (domain or "nexus.local") + ":8443", config)
                self.assertEqual("tls internal" in config, domain is None)
                self.assertEqual("dns duckdns" in config, domain is not None)

    def test_private_interfaces_only(self):
        for ip in ("127.0.0.1", "0.0.0.0", "8.8.8.8", "169.254.1.1", "100.64.0.1",
                   "172.32.0.1", "::1", "fe80::1", "192.168.1.4/24", None):
            with self.subTest(ip=ip), self.assertRaises(ConnectionError):
                trusted.caddy_config(ip)
        for ip in ("10.1.1.1", "172.31.1.1", self.ip):
            trusted.require_private(ip)

    @patch("controllers.discovery.Zeroconf")
    def test_discovery_bound_to_selected_interface(self, zeroconf):
        discovery = NexusDiscovery()
        discovery.start(self.ip)
        self.assertEqual(zeroconf.call_args.kwargs["interfaces"], [self.ip])
        discovery.stop()

    def test_mixed_dns_answers_rejected(self):
        for addresses in ([self.ip], [], [self.ip, "::1"], [self.ip, "192.168.1.6"]):
            answers = [(0, 0, 0, "", (value, 8443)) for value in addresses]
            with patch.object(socket, "getaddrinfo", return_value=answers):
                self.assertEqual(trusted.resolves_only_to("test.duckdns.org", self.ip),
                                 addresses == [self.ip])

    def test_invalid_certificate_blocks_readiness(self):
        proxy = Mock()
        proxy.poll.return_value = None
        with patch("controllers.network.get_local_ip", return_value=self.ip), \
                patch.object(trusted, "hostname", return_value="pc.duckdns.org"), \
                patch.object(trusted, "resolves_only_to", return_value=True), \
                patch.object(trusted, "verify_https", side_effect=ssl.SSLCertVerificationError), \
                self.assertRaisesRegex(RuntimeError, "certificate verification failed"):
            trusted.wait_trusted(proxy, self.ip)
