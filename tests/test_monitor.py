import unittest
from types import SimpleNamespace as Row
from unittest.mock import patch

from controllers import system, temperatures


class MonitorTests(unittest.TestCase):
    def test_network_separates_directions_and_ignores_adapter_changes(self):
        before = {"wifi": Row(bytes_recv=10, bytes_sent=5), "removed": Row(bytes_recv=300, bytes_sent=200)}
        after = {"wifi": Row(bytes_recv=210, bytes_sent=35), "new": Row(bytes_recv=800, bytes_sent=600)}
        self.assertEqual(system.rates(before, after, 2), (100, 15))
        for elapsed in (0, -1, 6):
            self.assertEqual(system.rates(before, after, elapsed), (None, None))
        self.assertEqual(system.rates(after, before, 1), (None, None))
        self.assertEqual(system.rates(None, after, 1), (None, None))
        self.assertEqual(system.rates(after, after, 1), (0, 0))

    def test_sensor_matching(self):
        rows = [
            Row(Identifier="/amdcpu/0/temperature/0", Name="CPU Package", Value=63.25),
            Row(Identifier="/intelcpu/0/temperature/1", Name="CPU Core #1", Value=65.8),
            Row(Identifier="/gpu-amd/0/temperature/0", Name="GPU Core", Value=41.5),
            Row(Identifier="/gpu-amd/0/temperature/1", Name="GPU Hot Spot", Value=87),
            Row(Identifier="/mainboard/0/temperature/0", Name="CPU Package", Value=85),
        ]
        self.assertEqual(temperatures.hottest(rows), {"cpu": 65.8, "gpu": 41.5})
        for invalid in (None, "", 0, -1, 255, float("nan"), float("inf")):
            self.assertIsNone(temperatures.valid(invalid))

    def test_sensor_errors_clear_old_values(self):
        probe = temperatures.TemperatureMonitor()
        with patch.object(temperatures, "read_windows", return_value={"cpu": 70}):
            probe.refresh()
        self.assertEqual(probe.read(), {"cpu": 70})
        with patch.object(temperatures, "read_windows", side_effect=OSError):
            probe.refresh()
        self.assertEqual(probe.read(), {})

    def test_shared_sample_and_missing_devices(self):
        sampler = system.Sampler()
        ps_error = system.psutil.Error
        ps = self.enterContext(patch.object(system, "psutil", wraps=system.psutil))
        ps.Error = ps_error
        ps.cpu_times.side_effect = [Row(user=u, system=5, idle=i) for u, i in [(3, 3), (4, 4), (5, 7)]]
        ps.cpu_percent.return_value = 42
        ps.cpu_count.return_value = 8
        ps.disk_usage.side_effect = OSError()
        ps.net_io_counters.return_value = None
        ps.virtual_memory.return_value = Row(percent=50, used=2**30, total=2**31)
        ps.sensors_battery.return_value = None
        self.enterContext(patch.object(system.temperatures, "read", return_value={}))
        self.enterContext(patch.object(system.monitor, "read", return_value=None))
        with patch.object(system.time, "monotonic", side_effect=[1, 1.1, 1.2, 2.1, 2.1]):
            first = sampler.read()
            self.assertIs(sampler.read(), first)
            second = sampler.read()
        self.assertEqual(first["cpu"], 42)
        self.assertEqual(second["cpu"], 25)
        self.assertEqual(second["ram_used"], 1)
        self.assertEqual(second["ram_total"], 2)
        for key in ("storage", "battery", "battery_seconds", "gpu", "network_bytes"):
            self.assertIsNone(second[key])
