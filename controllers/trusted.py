"""Optional DuckDNS setup. The token is scoped to the current Windows user."""
import ipaddress
import os
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import win32crypt

DATA = Path(__file__).resolve().parents[1] / "data"
HOST_FILE = DATA / "duckdns.txt"
SECRET = DATA / "duckdns.dpapi"
CADDY = DATA / "caddy-duckdns.exe"
PRIVATE = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def hostname():
    if not HOST_FILE.exists():
        return None
    return validate_host(HOST_FILE.read_text(encoding="utf-8-sig"))


def validate_host(value):
    host = value.strip().lower()
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.duckdns\.org", host):
        raise ValueError("Invalid DuckDNS hostname in data/duckdns.txt")
    return host


def store_token(token):
    if not re.fullmatch(r"[a-zA-Z0-9-]{20,128}", token):
        raise ValueError("Invalid token format")
    DATA.mkdir(exist_ok=True)
    encrypted = win32crypt.CryptProtectData(token.encode(), "NEXUS DuckDNS", None, None, None, 1)
    tmp = SECRET.with_suffix(".tmp")
    tmp.write_bytes(encrypted)
    tmp.replace(SECRET)


def proxy_environment(ip):
    if not any(ipaddress.ip_address(ip) in subnet for subnet in PRIVATE):
        raise ConnectionError("Connect the PC to a private IPv4 network.")
    token = win32crypt.CryptUnprotectData(SECRET.read_bytes(), None, None, None, 1)[1].decode()
    query = urllib.parse.urlencode(dict(domains=hostname().split(".")[0], token=token, ip=ip))
    try:
        with urllib.request.urlopen("https://www.duckdns.org/update?" + query, timeout=15) as r:
            ok = r.read(32).strip() == b"OK"
    except urllib.error.HTTPError as exc:
        if 400 <= exc.code < 500 and exc.code != 429:
            raise RuntimeError("Check DuckDNS configuration.") from None
        raise ConnectionError("DuckDNS is temporarily unavailable.") from None
    except OSError:
        raise ConnectionError("Cannot reach DuckDNS. Check internet access.") from None
    if not ok:
        raise RuntimeError("DuckDNS refused the update. Check your hostname and token.")
    env = os.environ.copy()
    env.pop("NEXUS_MANAGEMENT_TOKEN", None)
    env["DUCKDNS_API_TOKEN"] = token
    return env


def caddy_config(ip):
    return f"""{{
    admin off
    auto_https disable_redirects
    log {{
        output discard
    }}
}}

https://{hostname()}:8443 {{
    bind {ip}
    tls {{
        dns duckdns {{env.DUCKDNS_API_TOKEN}}
        resolvers 1.1.1.1 8.8.8.8
        propagation_timeout 5m
    }}
    @outside not remote_ip private_ranges
    respond @outside 403
    respond /api/local/* 404
    reverse_proxy 127.0.0.1:5000
}}
"""


def wait_trusted(proxy, ip):
    host = hostname()
    context = ssl.create_default_context()
    print("Waiting for DNS and trusted HTTPS. First setup may take several minutes.", flush=True)
    deadline = time.monotonic() + 420
    dns_ok = False
    from controllers.network import get_local_ip
    while time.monotonic() < deadline:
        if get_local_ip() != ip:
            raise ConnectionError("Network changed during HTTPS startup.")
        if proxy.poll() is not None:
            raise RuntimeError("Trusted proxy stopped. Check Caddy and network settings.")
        try:
            dns_ok = set(socket.gethostbyname_ex(host)[2]) == {ip}
            if dns_ok:
                with socket.create_connection((ip, 8443), timeout=4) as conn:
                    with context.wrap_socket(conn, server_hostname=host):
                        return
        except OSError:
            pass
        time.sleep(3)
    if not dns_ok:
        raise ConnectionError("DNS does not resolve to this PC. Check LAN DNS or router rebind filtering.")
    raise ConnectionError("Trusted certificate not ready. Retrying HTTPS setup.")

