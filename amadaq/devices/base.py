"""What every device offers the app. Blocks are numpy arrays with one row per scan, one column per channel."""
from dataclasses import dataclass, field


class DeviceError(Exception):
    pass


@dataclass
class Input:
    channel: str
    range: float = 10.0  # plus or minus volts
    mode: str = "auto"
    thermocouple: str = ""  # K, for example: the module measures its own terminals and returns degrees C


@dataclass
class Found:
    """One row in the Discovery tab."""
    name: str
    model: str = ""
    serial: str = ""
    address: str = ""
    chassis: str = ""
    slot: str = ""
    channels: list = field(default_factory=list)


class Device:
    name = ""
    sample_type = "<f4"  # how one sample is stored on disk
    thermocouple_modules = False  # whether Input.thermocouple can be used

    def volts_per_count(self, inputs):
        return [1.0] * len(inputs)

    def check(self, inputs, rate):
        """Return the rate the hardware will really use, or raise a clear error."""
        raise NotImplementedError

    def record(self, inputs, rate, write, stop):
        """Call write(block) until the stop event is set. Any lost data must raise an error."""
        raise NotImplementedError

    def read(self, inputs, scans=100):
        """Average a short reading, in volts per channel."""
        raise NotImplementedError
