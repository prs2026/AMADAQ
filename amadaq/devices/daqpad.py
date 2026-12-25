"""DAQPad-6016, through our own USB driver. Needs no NI software.

The box only sends full packets of 32 samples (measured 2026-12-25), so slow recordings would arrive
seconds late and lose their end. Below SLOW samples/s, all channels together, it samples faster and averages.
"""
import math

import numpy as np

from daqpad6016 import Board, Channel, Settings
from daqpad6016.board import MODES, RANGES

from .base import Device, DeviceError, Found

SLOW, FASTER = 640, 2000  # samples/s, all channels together


class DaqPad(Device):
    prefix, label = "DAQPad6016-", "DAQPad-6016"

    def __init__(self, serial=""):
        self.serial, self.name = serial, self.prefix + serial
        self.averaged = 1  # scans of the box per recorded sample; check() sets it

    @property
    def sample_type(self):
        return "<i2" if self.averaged == 1 else "<f4"

    @classmethod
    def find(cls):
        from daqpad6016.usb import find_serials
        try:
            serials, errors = find_serials()
        except ImportError:
            return [], ["DAQPad-6016: the libusb1 Python package isn't installed (only needed for a 6016)."]
        return [Found(cls.prefix + s, "DAQPad-6016", s, "USB",
                      channels=[f"{cls.prefix}{s}/ai{i}" for i in range(16)]) for s in serials], [
            f"A DAQPad-6016 is connected but can't be opened ({e}). If it is new on this computer, run "
            "tools/set_winusb.py once as administrator. Otherwise close other programs using it." for e in errors]

    def _link(self):
        from daqpad6016.usb import UsbLink
        return UsbLink(self.serial or None)

    def _settings(self, inputs, rate, scans=0):
        channels = []
        for i in inputs:
            fits = [r for r in sorted(RANGES) if r >= i.range]
            if not fits:
                raise DeviceError(f"{i.channel}: the DAQPad-6016 measures up to 10 V, not {i.range:g} V.")
            mode = "diff" if i.mode == "auto" else i.mode
            if mode not in MODES:
                raise DeviceError(f"{i.channel}: the DAQPad-6016 has modes diff and nrse, not {mode}.")
            channels.append(Channel(int(i.channel.rsplit("ai", 1)[1]), fits[0], mode))
        negative = {c.number + 8: c.number for c in channels if c.mode == "diff"}
        for c in channels:
            if c.mode != "diff" and c.number in negative:
                raise DeviceError(f"ai{c.number} is the negative side of ai{negative[c.number]} in diff mode. "
                                  f"Remove one of them, or set ai{negative[c.number]} to nrse.")
        return Settings(channels, rate, scans)

    def _open(self):
        link = self._link()
        try:
            board = Board(link)
            board.reset()
            board.load_calibration()
        except Exception:
            link.close()
            raise
        return link, board

    def volts_per_count(self, inputs):
        if self.averaged > 1:
            return [1.0] * len(inputs)
        return self._volts(inputs)

    def _volts(self, inputs):
        return [c.range / 32768 for c in self._settings(inputs, 1000).channels]

    def check(self, inputs, rate):
        if not rate > 0:
            raise DeviceError("The rate must be above zero.")
        total = rate * len(inputs)
        self.averaged = 1 if total >= SLOW else math.ceil(FASTER / total)
        return self._settings(inputs, rate * self.averaged).actual_rate / self.averaged

    def record(self, inputs, rate, write, stop):
        """Averaged sample i covers the time from i / rate to (i + 1) / rate."""
        k, n, rest = self.averaged, len(inputs), b""
        settings, size, volts = self._settings(inputs, rate * k), 2 * n * k, np.array(self._volts(inputs))

        def split(data):  # USB blocks don't end on a whole scan
            nonlocal rest
            data = rest + data
            whole = len(data) // size * size
            rest = data[whole:]
            if whole:
                block = np.frombuffer(data[:whole], "<i2").reshape(-1, n)
                write(block if k == 1 else (block.reshape(-1, k, n).mean(axis=1) * volts).astype("<f4"))

        link, board = self._open()
        try:
            board.record(settings, split, stop=stop)
        finally:
            link.close()

    def read(self, inputs, scans=100):
        scans = min(scans, 400 // len(inputs))
        settings = self._settings(inputs, min(1000, 100000 / len(inputs)), scans)
        link, board = self._open()
        try:
            return [sum(v) / len(v) for v in board.read(settings)]
        finally:
            link.close()
