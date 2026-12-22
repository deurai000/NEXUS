"""Shared samples for paired phones and tablets on the System Monitor page."""
import os
import socket
import threading
import time

import psutil

from controllers.gpu import monitor
from controllers.temperatures import temperatures


def optional(read, *args, **kwargs):
    try:
        return read(*args, **kwargs)
    except (psutil.Error, OSError, RuntimeError, ValueError):
        return None


def rates(previous, current, elapsed):
    if not previous or not current or not 0 < elapsed <= 5:
        return None, None
    down = up = 0
    matched = False
    for name in current.keys() & previous.keys():
        before, after = previous[name], current[name]
        received = after.bytes_recv - before.bytes_recv
        sent = after.bytes_sent - before.bytes_sent
        if received < 0 or sent < 0:
            continue
        matched = True
        down += received
        up += sent
    return (down / elapsed, up / elapsed) if matched else (None, None)


class Sampler:
    def __init__(self):
        self.lock = threading.Lock()
        self.last = None
        self.traffic = None
        self.cpu = None

    def read(self):
        with self.lock:
            now = time.monotonic()
            elapsed = now - self.last["sample_time"] if self.last else 0
            if self.last and 0 <= elapsed < 0.8:
                return self.last
            times = optional(psutil.cpu_times)
            usage = None
            if times and self.cpu and 0 < elapsed <= 5:
                # Windows system time already includes interrupt and DPC time.
                busy = (times.user - self.cpu.user) + (times.system - self.cpu.system)
                idle = times.idle - self.cpu.idle
                if min(busy, idle) >= 0 and busy + idle > 0:
                    usage = round(100 * busy / (busy + idle), 1)
            if usage is None:
                usage = optional(psutil.cpu_percent, interval=0.1)
                times = optional(psutil.cpu_times)
            self.cpu = times
            ram = optional(psutil.virtual_memory)
            drive = os.environ.get("SystemDrive", "C:") + "\\"
            disk = optional(psutil.disk_usage, drive)
            battery = optional(psutil.sensors_battery)
            traffic = optional(psutil.net_io_counters, pernic=True, nowrap=False)
            timestamp = time.monotonic()
            interval = timestamp - self.last["sample_time"] if self.last else 0
            down, up = rates(self.traffic, traffic, interval)
            self.traffic = traffic
            self.last = {
                "host": socket.gethostname(),
                "sample_time": timestamp,
                "network_bytes": sum(n.bytes_sent + n.bytes_recv for n in traffic.values()) if traffic else None,
                "download_bytes_per_second": down,
                "upload_bytes_per_second": up,
                "cpu": usage,
                "gpu": optional(monitor.read),
                "cpu_cores": optional(psutil.cpu_count, logical=False),
                "cpu_threads": optional(psutil.cpu_count),
                "battery": battery.percent if battery else None,
                "charging": battery.power_plugged if battery else None,
                "battery_seconds": battery.secsleft if battery and not battery.power_plugged and battery.secsleft > 0 else None,
                "temperatures": temperatures.read(),
                "drive": drive,
            }
            for key, data in (("ram", ram), ("storage", disk)):
                self.last[key] = data.percent if data else None
                self.last[key + "_used"] = round(data.used / 1024**3, 2) if data else None
                self.last[key + "_total"] = round(data.total / 1024**3, 2) if data else None
            return self.last


_sampler = Sampler()


def get_system_stats():
    return _sampler.read()
