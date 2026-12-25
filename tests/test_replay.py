"""Compare what the driver sends with what NI's software sent for the same readings. No hardware needed."""
import pathlib
import struct
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from daqpad6016 import Board, Channel, Settings  # noqa: E402
from usbpcap import transfers, writes  # noqa: E402

CAPTURE = ROOT / "captures" / "2026-12-25-ni-analog-full.pcap"
C = Channel
RUNS = [Settings([C(0, r)], 1000, 100) for r in (10.0, 5.0, 0.5, 0.05)] + [
    Settings([C(0, mode="nrse")], 1000, 100), Settings([C(1)], 1000, 100), Settings([C(0)], 2000, 100),
    Settings([C(0)], 1000, 200), Settings([C(i) for i in range(3)], 1000, 50),
    Settings([C(0, mode="ground")], 1000, 100), Settings([C(0)], 200000), Settings([C(0)], 500, 100),
    Settings([C(0)], 100000, 100), Settings([C(i) for i in range(8)], 1000, 50),
    Settings([C(0), C(1, 5.0), C(2, 0.5, "nrse")], 1000, 50),
    Settings([C(0)], 1000, 100, start_pfi=0), Settings([C(0)], 1000, 100, start_pfi=0, start_falling=True),
    Settings([C(0)], 1000, 100, reference_pfi=1, pre_scans=20), Settings([C(0)], 1000, 100, clock_pfi=7)]


class Model:
    """Tracks register state and the serial calibration parts from a list of writes."""

    def __init__(self, memory=None):
        self.stc, self.window, self.config, self.low, self.armed = {}, 0, [], None, []
        self.memory, self.commands, self.dacs, self.reads = memory or {}, [], [], []
        self.serial, self.bits, self.shift, self.out = 0, [], [], 0
        self.transfer = self.started = None

    def write(self, request, value=0, index=0, data=b""):
        if request in (0xB0, 0xF0):
            self.transfer = request, data
        for reg, v in writes((0x40, request, value, index, len(data)), data) or []:
            if request == 0x11:
                if reg == 0x0D:
                    self._serial(v)
            elif reg == 0:
                self.window = v
            elif reg == 2:
                self.stc[self.window] = v
                if self.window == 82:
                    self.config = []
                if self.window == 8 and v == 0x1540:
                    self.armed.append((dict(self.stc), list(self.config), self.transfer[0], self.transfer[1][:7]))
                    self.started = False
            elif reg == 0x10:
                self.low = v
            elif reg == 0x12:
                self.config.append((self.low, v))
            elif reg == 0x08 and v == 1:
                self.started = True

    def _serial(self, v):
        rising, selected, was = v & 1 and not self.serial & 1, v & 4, self.serial & 4
        if selected and not was:
            self.bits = []
        if was and not selected:
            self.commands.append(int("".join(map(str, self.bits[:8])) or "0", 2))
        if rising:
            (self.bits if selected else self.shift).append(v >> 1 & 1)
        if selected and not v & 1 and self.serial & 1 or selected and len(self.bits) == 16 and not v & 1:
            n = len(self.bits) - 16
            if 0 <= n < 8:
                word = int("".join(map(str, self.bits[:16])), 2)
                self.out = self.memory.get((word >> 11 & 1) << 8 | word & 0xFF, 0) >> 7 - n & 1
        if v & 0x38 and not self.serial & 0x38:
            word = int("".join(map(str, self.shift)), 2)
            self.dacs.append((word >> 8, word & 0xFF))
            self.shift = []
        self.serial = v

    def read(self, request, value, index, length):
        return bytes([self.out]) if request == 0x10 else b"\x03\x00"

    def clear_data_pipe(self):
        pass


class Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ni = Model()
        for _, kind, what, data in transfers(CAPTURE):
            if kind == "ctl" and what[0] == 0x40:
                cls.ni.write(what[1], what[2], what[3], data)

    def test_same_setup_as_ni(self):
        self.assertEqual(len(self.ni.armed), len(RUNS))
        for s, (stc, config, request, command) in zip(RUNS, self.ni.armed):
            with self.subTest(s=s):
                link = Model()
                board = Board(link)
                board.reset()
                board.configure(s)
                board._start(s.scans * len(s.channels))
                ours = link.armed[-1]
                self.assertEqual(ours[1], config, "channel list")
                self.assertEqual((ours[2], ours[3]), (request, command), "transfer command")
                used = {12, 13, 60, 62, 77, 87, 25}
                if s.clock_pfi is None:
                    used |= {16, 17}
                if s.scans:
                    used |= {18, 19}
                if s.reference_pfi is not None:
                    used |= {20, 21}
                self.assertEqual({k: f"{ours[0][k]:04x}" for k in used}, {k: f"{stc[k]:04x}" for k in used})
                # bits 5 and 13 only clock the analog outputs and serial digital lines
                self.assertEqual(ours[0][56] | 0x2020, stc[56] | 0x2020)
                # NI leaves unused trigger bits 12-13 either way when no trigger is set
                ignore = 0x3000
                if s.reference_pfi is None:
                    ignore |= 0x0F80  # NI leaves the last pre-trigger input selected; unused in this mode
                self.assertEqual(ours[0][63] | ignore, stc[63] | ignore)
                self.assertEqual(bool(link.started), s.start_pfi is None)

    def test_calibration(self):
        memory = {0x16E: 0x97, 0x16F: 0x78, 0x170: 0x75, 0x171: 0x96}
        link = Model(memory)
        self.assertEqual(Board(link).load_calibration(), memory)
        self.assertEqual(link.dacs, self.ni.dacs)
        self.assertTrue(all(c & 0xF7 == 0x03 for c in link.commands), "only read commands allowed")

    def test_limits(self):
        for bad in (dict(rate=200001), dict(rate=1), dict(rate=100000, channels=[C(0), C(1), C(2)]),
                    dict(start_pfi=10), dict(reference_pfi=0, scans=100)):
            with self.assertRaises(ValueError):
                Settings(**bad)
        for bad in (dict(number=8), dict(number=0, range=1.0), dict(number=0, mode="rse")):
            with self.assertRaises(ValueError):
                Channel(**bad)


if __name__ == "__main__":
    unittest.main()
