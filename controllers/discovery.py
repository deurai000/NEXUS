import socket

from zeroconf import IPVersion, ServiceInfo, Zeroconf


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
