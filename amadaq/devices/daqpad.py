"""DAQPad-6016, through our own USB driver. Needs no NI software."""
import numpy as np

from daqpad6016 import Board, Channel, Settings
from daqpad6016.board import MODES, RANGES

from .base import Device, DeviceError, Found


class DaqPad(Device):
    prefix, label, sample_type = "DAQPad6016-", "DAQPad-6016", "<i2"

    def __init__(self, serial=""):
        self.serial, self.name = serial, self.prefix + serial

    @classmethod
    def find(cls):
        from daqpad6016.usb import find_serials
        return [Found(cls.prefix + s, "DAQPad-6016", s, "USB",
                      channels=[f"{cls.prefix}{s}/ai{i}" for i in range(16)]) for s in find_serials()], []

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
        return [c.range / 32768 for c in self._settings(inputs, 1000).channels]

    def check(self, inputs, rate):
        return self._settings(inputs, rate).actual_rate

    def record(self, inputs, rate, write, stop):
        settings, size, rest = self._settings(inputs, rate), 2 * len(inputs), b""

        def split(data):  # USB blocks don't end on a whole scan
            nonlocal rest
            data = rest + data
            whole = len(data) // size * size
            rest = data[whole:]
            if whole:
                write(np.frombuffer(data[:whole], "<i2").reshape(-1, len(inputs)))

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
