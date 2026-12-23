import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import subprocess

from controllers.trusted import hostname


def get_local_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]

    except OSError:
        return None


TAILSCALE = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tailscale/tailscale.exe"
TAIL_RANGE = ipaddress.ip_network("100.64.0.0/10")
LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"


def mode():
    value = os.environ.get("NEXUS_CONNECTION", "auto")
    if value not in ("auto", "lan", "tailscale"):
        raise RuntimeError("Invalid connection mode. Check Settings.")
    return value


def local_name():
    if mode() == "lan":
        suffix = hashlib.sha256(socket.gethostname().lower().encode()).hexdigest()[:12]
        return f"nexus-{suffix}.local"
    return "nexus.local"


def check_tail(host, ip):
    if not re.fullmatch(rf"{LABEL}\.{LABEL}\.ts\.net", host) or ipaddress.ip_address(ip) not in TAIL_RANGE:
        raise ValueError("Invalid Tailscale device address.")


def tail_identity():
    if not TAILSCALE.is_file():
        raise RuntimeError("Install Tailscale for Windows or select a LAN connection in Settings.")
    try:
        result = subprocess.run([str(TAILSCALE), "status", "--json", "--peers=false"],
                                capture_output=True, timeout=4, check=True,
                                creationflags=subprocess.CREATE_NO_WINDOW,
                                env={k: v for k, v in os.environ.items() if not k.startswith(("NEXUS_", "DUCKDNS_"))})
        status = json.loads(result.stdout)
        if status.get("BackendState") != "Running":
            raise ConnectionError("Sign in to Tailscale and connect this PC.")
        node = status["Self"]
        host = node["DNSName"].removesuffix(".").lower()
        ip = next(item for item in node["TailscaleIPs"]
                  if isinstance(item, str) and ipaddress.ip_address(item) in TAIL_RANGE)
        check_tail(host, ip)
        return host, ip
    except ConnectionError:
        raise
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, StopIteration, TypeError, AttributeError):
        raise ConnectionError("Check Tailscale status, MagicDNS and the PC address.") from None


def get_network_info():
    selected = mode()
    if selected == "tailscale":
        host, ip = tail_identity()
    else:
        ip = get_local_ip()
        host = (hostname() if selected == "auto" else None) or local_name()
    return dict(ip=ip, hostname=socket.gethostname(), host=host, port=8443,
                url=f"https://{host}:8443/" if ip else None)
