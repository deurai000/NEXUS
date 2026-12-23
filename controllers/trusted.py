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


def require_private(ip):
    try:
        address = ipaddress.IPv4Address(ip)
    except (ValueError, TypeError):
        raise ConnectionError("Select a private IPv4 network.") from None
    if str(address) != ip or not any(address in subnet for subnet in PRIVATE):
        raise ConnectionError("Connect the PC to a private IPv4 network.")


def proxy_environment(ip):
    require_private(ip)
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


def caddy_config(ip, tail_host=None):
    from controllers.network import check_tail, local_name, mode
    if mode() == "tailscale":
        if not tail_host:
            raise ConnectionError("Tailscale identity required.")
        check_tail(tail_host, ip)
    else:
        require_private(ip)
        if tail_host:
            raise ValueError("Unexpected private network hostname.")
    host = hostname() if mode() == "auto" else None
    tls = """tls {
        dns duckdns {env.DUCKDNS_API_TOKEN}
        resolvers 1.1.1.1 8.8.8.8
        propagation_timeout 5m
    }""" if host else "tls internal"
    allowed = "10.0.0.0/8 172.16.0.0/12 192.168.0.0/16"
    if tail_host:
        tls = "tls {\n        get_certificate tailscale\n    }"
        allowed = "100.64.0.0/10"
    return f"""{{
    admin off
    persist_config off
    skip_install_trust
    auto_https disable_redirects
    servers {{
        strict_sni_host
    }}
    log {{
        output discard
    }}
}}

https://{tail_host or host or local_name()}:8443 {{
    bind {ip}
    {tls}
    @outside not remote_ip {allowed}
    respond @outside 403
    respond /api/local/* 404
    reverse_proxy 127.0.0.1:5000
}}
"""


def resolves_only_to(host, ip):
    addresses = socket.getaddrinfo(host, 8443, type=socket.SOCK_STREAM)
    return {entry[4][0] for entry in addresses} == {ip}


def verify_https(host, ip, root=None):
    context = ssl.create_default_context(cafile=str(root) if root else None)
    with socket.create_connection((ip, 8443), timeout=4) as conn:
        with context.wrap_socket(conn, server_hostname=host):
            pass


def wait_trusted(proxy, ip, tail_host=None):
    from controllers.network import check_tail, get_local_ip, local_name, mode, tail_identity

    if tail_host:
        check_tail(tail_host, ip)
    else:
        require_private(ip)
    domain = tail_host or (hostname() if mode() == "auto" else None)
    host = domain or local_name()
    root = None
    if not domain:
        root = Path(os.environ["APPDATA"]) / "Caddy/pki/authorities/local/root.crt"
        print("Checking local HTTPS. Your device must trust this PC's Caddy root.", flush=True)
    else:
        print("Waiting for DNS and trusted HTTPS. First setup may take several minutes.", flush=True)
    deadline = time.monotonic() + (420 if domain else 30)
    dns_ok = not domain
    while time.monotonic() < deadline:
        if tail_host:
            if tail_identity() != (host, ip):
                raise ConnectionError("Tailscale address changed during startup.")
        elif get_local_ip() != ip:
            raise ConnectionError("Network changed during HTTPS startup.")
        if proxy.poll() is not None:
            raise RuntimeError("HTTPS proxy stopped. Check Caddy and network settings.")
        try:
            if tail_host:
                dns_ok = set(socket.gethostbyname_ex(host)[2]) == {ip}
            elif domain:
                dns_ok = resolves_only_to(host, ip)
            if dns_ok:
                verify_https(host, ip, root)
                return
        except ssl.SSLCertVerificationError:
            raise RuntimeError("HTTPS certificate verification failed. Check the hostname, clock and trust chain.") from None
        except OSError:
            pass
        time.sleep(3 if domain else 1)
    if tail_host:
        raise ConnectionError("Check Tailscale MagicDNS, HTTPS certificates and device access.")
    if not dns_ok:
        raise ConnectionError("DNS must resolve only to this PC. Check DNS records or router rebind filtering.")
    raise ConnectionError("Certificate not ready. Retrying HTTPS setup.")
