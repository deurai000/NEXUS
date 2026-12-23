import socket
import re
from threading import Lock

from zeroconf import IPVersion, ServiceBrowser, ServiceInfo, ServiceListener, Zeroconf


class NexusDiscovery:

    def __init__(self):
        self.zeroconf = None
        self.service = None

    def start(self, ip):
        self.stop()

        self.zeroconf = Zeroconf(interfaces=[ip], ip_version=IPVersion.V4Only)

        self.service = ServiceInfo(
            type_="_https._tcp.local.",
            name="NEXUS._https._tcp.local.",
            addresses=[socket.inet_aton(ip)],
            port=8443,
            properties={"path": "/"},
            server="nexus.local.",
        )

        self.zeroconf.register_service(self.service)

        print("NEXUS discovery started.")
        print("Hostname: https://nexus.local:8443/")

    def stop(self):
        if self.zeroconf:
            try:
                if self.service:
                    self.zeroconf.unregister_service(self.service)
            finally:
                self.zeroconf.close()
                self.zeroconf = None
                self.service = None

SERVICE = "_nexus._tcp.local."


class LocalPCs(ServiceListener):
    """Only accept NEXUS service names. Never follow arbitrary advertised URLs."""

    def __init__(self):
        self.lock = Lock()
        self.names = set()
        self.browser = None
        self.zc = None
        self.own = ""

    def start(self, ip, host):
        from controllers.trusted import require_private
        require_private(ip)
        self.own = host.split(".")[0] + "." + SERVICE
        self.zc = Zeroconf(interfaces=[ip], ip_version=IPVersion.V4Only)
        self.info = ServiceInfo(SERVICE, self.own, addresses=[socket.inet_aton(ip)],
                                port=8443, server=host + ".")
        self.zc.register_service(self.info)
        self.browser = ServiceBrowser(self.zc, SERVICE, self)

    def add_service(self, zc, type_, name):
        with self.lock:
            if (name != self.own and len(self.names) < 64 and name.endswith("." + SERVICE)
                    and re.fullmatch("nexus-[0-9a-f]{12}", name.removesuffix("." + SERVICE))):
                self.names.add(name)

    def update_service(self, zc, type_, name):
        self.add_service(zc, type_, name)

    def remove_service(self, zc, type_, name):
        with self.lock:
            self.names.discard(name)

    def hosts(self):
        with self.lock:
            return [name.split(".")[0] + ".local" for name in sorted(self.names)]

    def stop(self):
        if self.browser:
            self.browser.cancel()
        if self.zc:
            self.zc.close()
