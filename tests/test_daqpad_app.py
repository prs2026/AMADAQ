"""Problems found with a real DAQPad-6016 on 2026-12-25, repeated here with a pretend one."""
import sys
import threading
import types
import unittest
from unittest import mock

import numpy as np

from amadaq.devices import DeviceError, Input
from amadaq.devices.daqpad import DaqPad
from daqpad6016.usb import PRODUCT, VENDOR


def inputs(*numbers, mode="auto"):
    return [Input(f"DAQPad6016-X/ai{n}", mode=mode) for n in numbers]


class FakeBoard:
    def record(self, settings, write, stop=None):
        self.settings = settings
        data = np.arange(20000 * len(settings.channels), dtype="<i8").astype("<u2").tobytes()
        for i in range(0, len(data), 64):  # 32-sample packets, like the box
            write(data[i:i + 64])


class SlowRates(unittest.TestCase):
    def record(self, chosen, rate):
        pad, board, blocks = DaqPad("X"), FakeBoard(), []
        actual = pad.check(chosen, rate)
        with mock.patch.object(DaqPad, "_open", lambda self: (mock.Mock(), board)):
            pad.record(chosen, actual, blocks.append, threading.Event())
        return pad, board, actual, np.concatenate(blocks)

    def test_averages_below_the_limit(self):
        for numbers, rate in (((0,), 10), ((0, 1, 2), 7), ((0,), 1), ((0,), 0.1), ((0, 1), 300)):
            pad, board, actual, got = self.record(inputs(*numbers), rate)
            n, k = len(numbers), pad.averaged
            self.assertAlmostEqual(actual / rate, 1, places=3)
            self.assertGreaterEqual(board.settings.rate * n, 1999)
            self.assertAlmostEqual(board.settings.actual_rate, actual * k, places=6)  # the same clock both times
            raw = np.arange(len(got) * k * n).astype("<u2").view("<i2").reshape(-1, k, n)
            np.testing.assert_allclose(got * pad.volts_per_count(inputs(*numbers)),
                                       raw.mean(axis=1) * 10 / 32768, atol=1e-5)
            self.assertEqual((pad.sample_type, got.dtype), ("<f4", np.dtype("<f4")))

    def test_raw_above_it(self):
        pad, _, actual, got = self.record(inputs(0, 1), 1000)
        self.assertEqual((pad.averaged, pad.sample_type, actual), (1, "<i2", 1000))
        np.testing.assert_array_equal(got.ravel(), np.arange(40000).astype("<u2").view("<i2"))


class Choices(unittest.TestCase):
    def test_negative_side_in_use(self):
        chosen = inputs(0) + inputs(8, mode="nrse")
        with self.assertRaisesRegex(DeviceError, "ai8 is the negative side of ai0"):
            DaqPad("X").check(chosen, 1000)
        DaqPad("X").check(inputs(0, 8, mode="nrse"), 1000)

    def test_zero_rate(self):
        with self.assertRaisesRegex(DeviceError, "above zero"):
            DaqPad("X").check(inputs(0), 0)

    def test_unusable_unit_does_not_hide_the_others(self):
        class UsbError(Exception):
            pass

        def unit(**serial):
            return mock.Mock(getVendorID=lambda: VENDOR, getProductID=lambda: PRODUCT,
                             getSerialNumber=mock.Mock(**serial))
        context = mock.MagicMock()
        context.__enter__.return_value.getDeviceIterator.return_value = [
            unit(side_effect=UsbError("not supported")), unit(return_value="B")]
        usb1 = types.SimpleNamespace(USBContext=lambda: context, USBError=UsbError)
        with mock.patch.dict(sys.modules, usb1=usb1):
            found, notes = DaqPad.find()
        self.assertEqual([f.serial for f in found], ["B"])
        self.assertIn("set_winusb.py", notes[0])


if __name__ == "__main__":
    unittest.main()
