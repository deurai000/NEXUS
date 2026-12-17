import socket

from controllers.trusted import hostname


def get_local_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]

    except OSError:
        return None


def get_network_info():
    ip = get_local_ip()

    host = hostname() or "nexus.local"
    return {
        "ip": ip,
        "hostname": socket.gethostname(),
        "port": 8443,
        "url": f"https://{host}:8443/" if ip else None,
    }
