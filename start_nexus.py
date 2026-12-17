import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import win32api
import win32job

from controllers import trusted
from controllers.discovery import NexusDiscovery
from controllers.network import get_network_info

BASE_DIR = Path(__file__).resolve().parent

REQUIRED_PORTS = {
    5000: "Flask Backend",
    2019: "Caddy Administration",
    8443: "NEXUS HTTPS",
}


def check_ports():

    for port, service in REQUIRED_PORTS.items():
        if port == 2019 and trusted.hostname():
            continue

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:

            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)

            try:
                sock.bind(("0.0.0.0", port))

            except OSError:
                raise RuntimeError(
                    f"Port {port} is occupied: {service}. "
                    "Another server may already be running."
                )


def create_job():

    job = win32job.CreateJobObject(None, "")

    info = win32job.QueryInformationJobObject(
        job, win32job.JobObjectExtendedLimitInformation
    )

    info["BasicLimitInformation"][
        "LimitFlags"
    ] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE

    win32job.SetInformationJobObject(
        job, win32job.JobObjectExtendedLimitInformation, info
    )

    win32job.AssignProcessToJobObject(job, win32api.GetCurrentProcess())

    return job


def configure_caddy():

    network = get_network_info()
    ip = network["ip"]

    if not ip:
        raise ConnectionError("No network connection detected.")

    config = f"""
{{
    auto_https disable_redirects
}}

https://{ip}:8443, https://nexus.local:8443 {{
    tls internal

    respond /api/local/* 404

    reverse_proxy 127.0.0.1:5000
}}
"""

    if trusted.hostname():
        config = trusted.caddy_config(ip)

    caddyfile = BASE_DIR / "Caddyfile"

    caddyfile.write_text(config.strip() + "\n", encoding="utf-8")

    return network


def wait_for_port(process, port, name, timeout=20):

    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:

        if process.poll() is not None:
            raise RuntimeError(f"{name} exited with code " f"{process.returncode}.")

        try:

            with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                return

        except OSError:
            time.sleep(0.3)

    raise RuntimeError(f"{name} failed to start on port {port}.")


def stop_process(process, name):

    if process is None:
        return

    if process.poll() is not None:
        return

    print(f"Stopping {name}...", flush=True)

    process.terminate()

    try:
        process.wait(timeout=5)

    except subprocess.TimeoutExpired:

        process.kill()
        process.wait(timeout=5)


def start_nexus():

    job = None
    backend = None
    proxy = None
    discovery = None

    try:

        print("Checking NEXUS requirements...", flush=True)

        secure = trusted.hostname()
        caddy = str(trusted.CADDY) if secure or trusted.CADDY.is_file() else shutil.which("caddy")
        if secure and not trusted.CADDY.is_file():
            raise RuntimeError("DuckDNS Caddy build missing in data/.")

        if not caddy:
            raise RuntimeError("Caddy was not found.")

        check_ports()

        job = create_job()

        network = configure_caddy()

        proxy_env = trusted.proxy_environment(network["ip"]) if secure else None
        print("Starting Flask backend...", flush=True)

        backend = subprocess.Popen(
            [sys.executable, "-u", "app.py"], cwd=BASE_DIR,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

        wait_for_port(backend, 5000, "Flask")

        print("Starting Caddy HTTPS...", flush=True)

        proxy = subprocess.Popen(
            [caddy, "run", "--config", "Caddyfile", "--adapter", "caddyfile"],
            cwd=BASE_DIR,
            env=proxy_env,
            creationflags=subprocess.CREATE_NO_WINDOW,
            stdout=subprocess.DEVNULL if secure else None,
            stderr=subprocess.DEVNULL if secure else None,
        )

        if secure:
            trusted.wait_trusted(proxy, network["ip"])
        else:
            wait_for_port(proxy, 8443, "Caddy")
            discovery = NexusDiscovery()
            discovery.start(network["ip"])

        current_ip = network["ip"]

        print("\n==============================")
        print("       NEXUS ONLINE")
        print("==============================")
        print(f"Hostname: {network['hostname']}")
        print(f"Dashboard: {network['url']}")
        print("==============================\n")
        print("NEXUS_READY", flush=True)

        while True:

            if backend.poll() is not None:

                raise RuntimeError(
                    f"Flask stopped unexpectedly. " f"Exit code: {backend.returncode}"
                )

            if proxy.poll() is not None:

                raise RuntimeError(
                    f"Caddy stopped unexpectedly. " f"Exit code: {proxy.returncode}"
                )

            new_network = get_network_info()
            new_ip = new_network["ip"]

            if new_ip != current_ip and (secure or not new_ip):
                raise ConnectionError("Network changed. Refreshing the connection.")

            if new_ip and new_ip != current_ip:

                print(f"Network changed: " f"{current_ip} -> {new_ip}", flush=True)

                updated_network = configure_caddy()

                result = subprocess.run(
                    [
                        caddy,
                        "reload",
                        "--config",
                        "Caddyfile",
                        "--adapter",
                        "caddyfile",
                    ],
                    cwd=BASE_DIR,
                    timeout=15,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )

                if result.returncode == 0:

                    current_ip = updated_network["ip"]

                    discovery.start(current_ip)

                    print("Network updated successfully.", flush=True)

                    print(f"Dashboard: " f"{updated_network['url']}", flush=True)

                else:

                    print("Network reload failed. Retrying...", flush=True)

            time.sleep(2)

    except ConnectionError as error:
        print(f"NEXUS: {error}", flush=True)
        return 75

    except KeyboardInterrupt:

        print("\nStopping NEXUS...", flush=True)

    except Exception as error:

        print(f"\nNEXUS ERROR: {error}", flush=True)

        return 1

    finally:

        if discovery is not None:

            try:
                discovery.stop()

            except Exception as error:
                print(f"Discovery cleanup error: {error}")

        for process, name in ((proxy, "Caddy"), (backend, "Flask")):

            try:
                stop_process(process, name)

            except Exception as error:
                print(f"{name} cleanup error: {error}")

        print("NEXUS stopped.", flush=True)

        # Keep the job handle alive until process exit.
        # Windows closes it automatically and terminates
        # any remaining processes belonging to the job.

    return 0


if __name__ == "__main__":

    sys.exit(start_nexus())
