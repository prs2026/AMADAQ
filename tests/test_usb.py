"""Choosing between several connected units, with a pretend libusb."""
import sys
import types
import unittest
from unittest import mock

from daqpad6016.usb import PRODUCT, VENDOR, UsbLink


class UsbError(Exception):
    pass


class Unit:
    def __init__(self, serial, busy=False, claim_fails=False):
        self.serial, self.busy, self.claim_fails, self.is_open = serial, busy, claim_fails, False

    getVendorID = staticmethod(lambda: VENDOR)
    getProductID = staticmethod(lambda: PRODUCT)

    def open(self):
        if self.busy:
            raise UsbError("busy")
        self.is_open = True
        return self

    def getSerialNumber(self):
        return self.serial

    def claimInterface(self, _):
        if self.claim_fails:
            raise UsbError("claim")

    def setInterfaceAltSetting(self, *_):
        pass

    def releaseInterface(self, _):
        raise UsbError("unplugged")

    def close(self):
        self.is_open = False


def link(units, serial=None):
    context = mock.Mock()
    context.getDeviceIterator.return_value = units
    with mock.patch.dict(sys.modules, usb1=types.SimpleNamespace(USBContext=lambda: context, USBError=UsbError)):
        return UsbLink(serial)


class SeveralUnits(unittest.TestCase):
    def test_busy_unit_does_not_block_another(self):
        units = [Unit("A", busy=True), Unit("B"), Unit("C")]
        self.assertEqual(link(units, "C").serial, "C")
        self.assertEqual([u.is_open for u in units], [False, False, True])

    def test_reports_why_nothing_opened(self):
        with self.assertRaises(UsbError):
            link([Unit("A", busy=True)])
        with self.assertRaises(OSError):
            link([Unit("A")], "Z")

    def test_always_released(self):
        unit = Unit("A")
        link([unit]).close()
        self.assertFalse(unit.is_open)
        unit = Unit("A", claim_fails=True)
        with self.assertRaises(UsbError):
            link([unit])
        self.assertFalse(unit.is_open)


if __name__ == "__main__":
    unittest.main()
