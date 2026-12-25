"""A pretend device, for tests and for trying the app without hardware."""
import time

import numpy as np

from .base import Device, DeviceError, Found


class Simulated(Device):
    prefix, label, name = "Sim/", "Simulated device", "Simulated"
    buffer_seconds = 10  # like NI's: falling further behind than this loses data

    @classmethod
    def find(cls):
        return [Found("Sim", "Simulated device", channels=[f"Sim/ai{i}" for i in range(16)])], []

    def signal(self, first, count, inputs, rate):
        t = (first + np.arange(count))[:, None] / rate
        return np.sin(2 * np.pi * (0.5 + np.arange(len(inputs))) * t).astype("<f4")

    def check(self, inputs, rate):
        if rate <= 0:
            raise DeviceError("The rate must be above zero.")
        return rate

    def record(self, inputs, rate, write, stop):
        start, sent = time.monotonic(), 0
        while not stop.wait(0.05):
            due = int((time.monotonic() - start) * rate)
            if due - sent > rate * self.buffer_seconds:
                raise DeviceError("The simulated buffer overflowed.")
            if due > sent:
                write(self.signal(sent, due - sent, inputs, rate))
                sent = due

    def read(self, inputs, scans=100):
        return [float(v) for v in self.signal(0, scans, inputs, 1000).mean(axis=0)]
