"""Report the busiest Windows GPU engine, summed across its processes."""
import threading
import time
from collections import defaultdict

import win32pdh as pdh


def busiest(samples):
    total = defaultdict(float)
    for instance, percent in samples.items():
        _, sep, engine = instance.partition("_luid_")
        if sep and percent is not None:
            total[engine] += max(0.0, percent)
    return round(min(100.0, max(total.values())), 1) if total else None


class Monitor:
    def __init__(self):
        self.lock = threading.Lock()
        self.query = None
        self.next_read = 0
        self.value = None

    def read(self):
        with self.lock:
            now = time.monotonic()
            if now < self.next_read:
                return self.value
            self.next_read = now + 0.8
            try:
                if self.query is None:
                    self.query = pdh.OpenQuery()
                    self.counter = pdh.AddEnglishCounter(
                        self.query, r"\GPU Engine(*)\Utilization Percentage"
                    )
                    pdh.CollectQueryData(self.query)
                    return None
                pdh.CollectQueryData(self.query)
                self.value = busiest(pdh.GetFormattedCounterArray(self.counter, pdh.PDH_FMT_DOUBLE))
            except (pdh.error, pdh.counter_status_error, OSError, ValueError):
                if self.query is not None:
                    pdh.CloseQuery(self.query)
                self.query = None
                self.value = None
                self.next_read = now + 15
            return self.value


monitor = Monitor()
