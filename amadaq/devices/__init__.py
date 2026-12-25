"""Finds devices, and picks the right one from a channel's name."""
from .base import Device, DeviceError, Found, Input
from .cdaq import CDaq
from .daqpad import DaqPad
from .simulated import Simulated

__all__ = ["Device", "DeviceError", "Found", "Input", "device_for", "find_all"]
KINDS = (CDaq, DaqPad)


def device_for(channel):
    if channel.startswith(DaqPad.prefix):
        return DaqPad(channel.split("/")[0][len(DaqPad.prefix):])
    if channel.startswith(Simulated.prefix):
        return Simulated()
    return CDaq()


def find_all(simulated=False):
    """Return (devices found, problems as text). One kind failing doesn't hide the other."""
    found, problems = [], []
    for kind in KINDS + ((Simulated,) if simulated else ()):
        try:
            rows, notes = kind.find()
            found += rows
            problems += notes
        except Exception as e:
            problems.append(f"{kind.label}: {e}")
    return found, problems
