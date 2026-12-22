"""Optional Windows temperature providers. Never block a stats request on WMI."""
import math
import threading
import time

import pythoncom
from win32com.client import GetObject


def valid(value):
    try:
        number = float(value)
    except (ValueError, TypeError):
        return None
    return round(number, 1) if math.isfinite(number) and 0 < number < 150 else None


def hottest(rows):
    readings = {}
    for row in rows:
        device = str(row.Identifier).strip("/").split("/")[0].lower()
        name = str(row.Name).strip().lower()
        value = valid(row.Value)
        if value is None:
            continue
        if device in ("amdcpu", "intelcpu") and name.startswith(
            ("cpu package", "cpu core", "core #", "core (", "cpu (tctl", "cpu die")
        ):
            key = "cpu"
        elif device in ("gpu-amd", "gpu-nvidia", "gpu-intel", "atigpu", "nvidiagpu") and name in (
            "gpu core", "gpu temperature", "gpu"
        ):
            key = "gpu"
        else:
            continue
        readings[key] = max(readings.get(key, value), value)
    return readings


def read_windows():
    pythoncom.CoInitialize()
    try:
        # Release the query objects before leaving this worker's COM apartment.
        return _query()
    finally:
        pythoncom.CoUninitialize()


def _query():
    readings = {}
    for provider in ("LibreHardwareMonitor", "OpenHardwareMonitor"):
        try:
            service = GetObject("winmgmts:root\\" + provider)
            rows = service.ExecQuery("SELECT Identifier, Name, Value FROM Sensor WHERE SensorType='Temperature'")
            for key, value in hottest(rows).items():
                readings.setdefault(key, value)
        except (pythoncom.com_error, AttributeError, OSError):
            continue
        if len(readings) == 2:
            break
    try:
        storage = GetObject(r"winmgmts:root\Microsoft\Windows\Storage")
        rows = storage.ExecQuery("SELECT Temperature FROM MSFT_StorageReliabilityCounter")
        readings["drive"] = max(filter(None, (valid(r.Temperature) for r in rows)), default=None)
    except (pythoncom.com_error, AttributeError, OSError):
        pass
    return readings


class TemperatureMonitor:
    def __init__(self):
        self.lock = threading.Lock()
        self.running = False
        self.updated = -math.inf
        self.readings = {}

    def refresh(self):
        values = {}
        try:
            values = read_windows()
        except Exception:
            # Optional WMI providers may be absent, offline or deny access.
            pass
        finally:
            with self.lock:
                self.readings = values
                self.updated = time.monotonic()
                self.running = False

    def read(self):
        with self.lock:
            age = time.monotonic() - self.updated
            if not self.running and age >= (5 if any(self.readings.values()) else 30):
                self.running = True
                threading.Thread(target=self.refresh, daemon=True, name="NexusTemperatures").start()
            return dict(self.readings) if age < 15 else {}


temperatures = TemperatureMonitor()
