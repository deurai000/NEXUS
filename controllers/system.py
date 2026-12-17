import os
import socket
import time

import psutil

from controllers.gpu import monitor


def get_system_stats():
    cpu = psutil.cpu_percent(interval=0.1)
    ram = psutil.virtual_memory()

    drive = os.environ.get("SystemDrive", "C:") + "\\"
    disk = psutil.disk_usage(drive)

    battery = psutil.sensors_battery()

    traffic = psutil.net_io_counters()

    return {
        "host": socket.gethostname(),
        "network_bytes": traffic.bytes_sent + traffic.bytes_recv,
        "sample_time": time.monotonic(),
        "cpu": cpu,
        "gpu": monitor.read(),
        "ram": ram.percent,
        "ram_used": round(ram.used / (1024**3), 2),
        "ram_total": round(ram.total / (1024**3), 2),
        "storage": disk.percent,
        "storage_used": round(disk.used / (1024**3), 2),
        "storage_total": round(disk.total / (1024**3), 2),
        "battery": battery.percent if battery else None,
        "charging": battery.power_plugged if battery else None,
        "cpu_cores": psutil.cpu_count(logical=False),
        "cpu_threads": psutil.cpu_count(logical=True),
    }
