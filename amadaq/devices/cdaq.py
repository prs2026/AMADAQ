"""NI cDAQ through NI-DAQmx. The only file that uses NI's software, and only when a cDAQ is needed."""
import logging
import re
import socket
import threading
import time

import numpy as np

from ..files import LIMITS
from .base import Device, DeviceError, Found

log = logging.getLogger("amadaq")
READ_TIMEOUT = 5.0  # seconds without data before the recording is restarted
# NI error codes, named in nidaqmx/error_codes.py
# NETWORK_DEVICE_NOT_RESERVED_BY_HOST, NETWORK_STATUS_CONNECTION_LOST, RETRIEVING_NETWORK_DEVICE_PROPERTIES
# "device cannot be accessed" and "resource is not available"
LOST = (-201388, -201390, -201401, -201003, -88708)
SERVICE_PORT = 3580  # NI's service locator, needed for normal use
BUSY = (-50103, -200022)  # PAL_RESOURCE_RESERVED, RESOURCE_ALREADY_RESERVED

# NI 9214, from its specifications. It converts one channel at a time, plus one to zero itself on every scan and
# three terminal temperatures. Asking for more can repeat old samples without an error, so the rate is checked here.
SLOW = "NI 9214"
SLOW_RANGE, SLOW_MOST = 0.078125, 100.0  # volts, and scans per second however few the channels
CONVERSION = {"HIGH_RESOLUTION": 0.052, "HIGH_SPEED": 735e-6}  # seconds per channel, most accurate first


def _get(thing, name, default=""):
    try:
        return getattr(thing, name) or default
    except Exception:  # NI raises an error for any property a device doesn't have
        return default


class CDaq(Device):
    label, name = "NI cDAQ", "NI cDAQ"
    thermocouple_modules = True
    _lock = threading.RLock()  # recordings at different rates share one chassis
    _reserved = {}  # chassis name: when it was last reserved

    def __init__(self):
        # Reserve unless that was done since this time. A new recording always does it: after a link loss while
        # idle, NI still lists the modules but hangs. It takes 0.1 s when the reservation still holds.
        self._failed = time.perf_counter()

    # finding and reserving -----------------------------------------------------
    @classmethod
    def find(cls):
        try:
            from nidaqmx.system import System
            devices = list(System.local().devices)
        except ImportError:
            return [], ["NI cDAQ: the nidaqmx Python package isn't installed (only needed for a cDAQ)."]
        except Exception as e:
            return [], [f"NI cDAQ: {e}"]
        notes = []
        for d in devices:
            if _get(d, "tcpip_ethernet_ip") and not cls._modules(d):
                if not cls._answers(d):
                    notes.append(f"{d.name} isn't answering. Check its power and cable.")
                    continue
                try:
                    cls._reserve(d)
                except Exception as e:
                    notes.append(f"Could not reserve {d.name}: {e}")
        rows = []
        for d in System.local().devices:
            chassis = _get(d, "compact_daq_chassis_device", None)
            rows.append(Found(d.name, str(_get(d, "product_type")), str(_get(d, "serial_num")),
                              str(_get(d, "tcpip_ethernet_ip")), chassis.name if chassis else "",
                              str(_get(d, "compact_daq_slot_num")),
                              [c.name for c in _get(d, "ai_physical_chans", [])]))
        return rows, notes

    @staticmethod
    def _modules(chassis):
        return [m.name for m in _get(chassis, "chassis_module_devices", [])]

    @classmethod
    def _reserve(cls, chassis, needed=(), wait=15):
        """An Ethernet chassis isn't reserved after a restart, so its modules don't show until this runs.

        It never takes a chassis away from another computer.
        """
        with cls._lock:
            log.info("Reserving %s", chassis.name)
            chassis.reserve_network_device(override_reservation=False)
            end = time.monotonic() + wait
            while not (here := cls._modules(chassis)) or set(needed) - set(here):
                if time.monotonic() > end:
                    missing = ", ".join(sorted(set(needed) - set(here)))
                    raise DeviceError(f"{chassis.name} was reserved but doesn't show {missing or 'any modules'}.")
                time.sleep(0.5)
            cls._reserved[chassis.name] = time.perf_counter()

    @classmethod
    def reserve(cls, name):
        from nidaqmx.system import Device as NiDevice
        cls._reserve(NiDevice(name))

    @staticmethod
    def unreserve(name):
        from nidaqmx.system import Device as NiDevice
        NiDevice(name).unreserve_network_device()

    @staticmethod
    def add(address, reserve):
        from nidaqmx.system import Device as NiDevice
        return NiDevice.add_network_device(address, attempt_reservation=reserve).name

    @staticmethod
    def _answers(chassis):
        """Whether an Ethernet chassis is reachable. NI's own calls hang for 13 to 21 s when it isn't."""
        try:
            socket.create_connection((chassis.tcpip_ethernet_ip, SERVICE_PORT), 1).close()
            return True
        except OSError:
            return False

    @classmethod
    def _prepare(cls, inputs, failed):
        """Check the chassis answers. Reserve it if a module we need is missing, or if not reserved since `failed`."""
        from nidaqmx.system import System
        needed = {}
        for i in inputs:
            module = i.channel.split("/")[0]
            needed.setdefault(re.sub(r"Mod\d+$", "", module), set()).add(module)
        with cls._lock:
            devices = {d.name: d for d in System.local().devices}
            for name, modules in needed.items():
                missing, chassis = modules - set(devices), devices.get(name)
                if chassis is None or not _get(chassis, "tcpip_ethernet_ip"):
                    if not missing:  # a USB chassis is never reserved
                        continue
                    raise DeviceError(f"{', '.join(sorted(missing))} was not found. "
                                      "Check its power and cable, then refresh Discovery.")
                if not cls._answers(chassis):
                    raise DeviceError(f"{name} isn't answering. Check its power and cable.")
                if missing or cls._reserved.get(name, failed) <= failed:
                    cls._reserve(chassis, modules)

    def _attempt(self, inputs, work):
        """Run work(). After any failure the chassis is reserved again first.

        Trying without is slower: after a lost link NI hangs for 15 s before it fails (measured 2026-12-25).
        """
        for last in (False, True):
            self._prepare(inputs, self._failed)
            self._alive = began = time.perf_counter()
            try:
                return work()
            except Exception as e:
                self._failed, code = self._alive, getattr(e, "error_code", None)
                if code in BUSY:
                    raise DeviceError("The cDAQ is in use by another program, such as NI MAX, or more than three "
                                      f"different rates were asked for. ({e})") from e
                if last or code not in LOST or self._alive != began:
                    raise
                log.warning("Reserving again after NI error %s", code)

    # recording -----------------------------------------------------------------
    @staticmethod
    def _slow(inputs):
        """The inputs on each NI 9214, by module name."""
        from nidaqmx.system import Device as NiDevice
        modules = {}
        for i in inputs:
            modules.setdefault(i.channel.split("/")[0], []).append(i)
        return {m: own for m, own in modules.items() if _get(NiDevice(m), "product_type") == SLOW}

    @staticmethod
    def _most(own, speed):
        """The most scans per second for these inputs of one NI 9214."""
        conversions = len(own) + 1 + (3 if any(i.thermocouple for i in own) else 0)
        return min(SLOW_MOST, 1 / (CONVERSION[speed] * conversions))

    @classmethod
    def _set_speeds(cls, task, inputs, rate):
        """Use the most accurate speed that keeps up with the rate. Returns {module: speed}."""
        speeds = {}
        for module, own in cls._slow(inputs).items():
            # 0.1 % spare, because a recording asks for the rate that NI rounded in check()
            speeds[module] = next((s for s in CONVERSION if rate <= cls._most(own, s) * 1.001), None)
            if speeds[module] is None:
                raise DeviceError(
                    f"{module} ({SLOW}) can do at most {int(cls._most(own, 'HIGH_SPEED') * 10) / 10:g} scans per "
                    f"second with {len(own)} channel(s), but {rate:g} was asked for. Set a lower Rate on its channels.")
        if speeds:
            from nidaqmx.constants import ADCTimingMode, AutoZeroType
            for i, channel in zip(inputs, task.ai_channels):
                speed = speeds.get(i.channel.split("/")[0])
                if speed:
                    channel.ai_adc_timing_mode = ADCTimingMode[speed]
                    channel.ai_auto_zero_mode = AutoZeroType.EVERY_SAMPLE  # its accuracy figures assume this
        return speeds

    @classmethod
    def _add_channels(cls, task, inputs):
        from nidaqmx.constants import TerminalConfiguration as T
        from nidaqmx.system import PhysicalChannel
        slow = cls._slow(inputs)
        for i in inputs:
            on_slow = i.channel.split("/")[0] in slow
            if i.thermocouple:
                if not on_slow:
                    raise DeviceError(f"{i.channel} can't use built-in terminal temperature. That needs an {SLOW}.")
                from nidaqmx.constants import CJCSource, TemperatureUnits, ThermocoupleType
                low, high = LIMITS[i.thermocouple]
                channel = task.ai_channels.add_ai_thrmcpl_chan(
                    i.channel, min_val=low, max_val=high, units=TemperatureUnits.DEG_C,
                    thermocouple_type=ThermocoupleType[i.thermocouple], cjc_source=CJCSource.BUILT_IN)
                channel.ai_open_thrmcpl_detect_enable = True  # a broken one then reads out of range
                continue
            can = list(_get(PhysicalChannel(i.channel), "ai_term_cfgs", []))
            if i.mode == "auto":  # single-ended where possible (NI 9205), else differential (NI 9220)
                mode = T.RSE if T.RSE in can else T.DIFF if T.DIFF in can else T.DEFAULT
            else:
                mode = {"rse": T.RSE, "nrse": T.NRSE, "diff": T.DIFF}[i.mode]
                if can and mode not in can:
                    names = ", ".join(c.name.lower() for c in can)
                    raise DeviceError(f"{i.channel} can't use mode {i.mode}. It has: {names}.")
            volts = min(i.range, SLOW_RANGE) if on_slow else i.range  # an NI 9214 has only one range
            task.ai_channels.add_ai_voltage_chan(i.channel, min_val=-volts, max_val=volts, terminal_config=mode)

    @staticmethod
    def _clock(task, rate, scans=None):
        from nidaqmx.constants import AcquisitionType as A
        # the driver keeps 10 seconds, so a slow disk or a busy computer doesn't lose data
        task.timing.cfg_samp_clk_timing(rate, sample_mode=A.FINITE if scans else A.CONTINUOUS,
                                        samps_per_chan=scans or max(1000, int(rate * 10)))
        return task.timing.samp_clk_rate

    def check(self, inputs, rate):
        return self._attempt(inputs, lambda: self._check(inputs, rate))

    def _check(self, inputs, rate):
        import nidaqmx
        with nidaqmx.Task() as task:
            self._add_channels(task, inputs)
            for module, speed in self._set_speeds(task, inputs, rate).items():
                log.info("%s: %s mode at %g scans per second", module, speed.lower().replace("_", " "), rate)
            return self._clock(task, rate)

    def record(self, inputs, rate, write, stop):
        self._attempt(inputs, lambda: self._record(inputs, rate, write, stop))

    def _record(self, inputs, rate, write, stop):
        import nidaqmx
        from nidaqmx.stream_readers import AnalogMultiChannelReader
        count = max(1, round(rate / 10))
        with nidaqmx.Task() as task:
            self._add_channels(task, inputs)
            self._set_speeds(task, inputs, rate)
            self._clock(task, rate)
            reader = AnalogMultiChannelReader(task.in_stream)
            data = np.zeros((len(inputs), count))
            task.start()
            while not stop.is_set():
                reader.read_many_sample(data, count, timeout=READ_TIMEOUT + count / rate)
                self._alive = time.perf_counter()
                write(data.T.astype("<f4"))

    def read(self, inputs, scans=100):
        self._failed -= 30  # called twice a second by the Calibrate tab, so reserve only now and then
        return self._attempt(inputs, lambda: self._read(inputs, scans))

    def _read(self, inputs, scans):
        import nidaqmx
        rate = min([1000.0] + [self._most(own, "HIGH_SPEED") for own in self._slow(inputs).values()])
        scans = max(2, min(scans, round(rate / 5)))  # a fifth of a second is enough on a slow module
        with nidaqmx.Task() as task:
            self._add_channels(task, inputs)
            self._set_speeds(task, inputs, rate)
            self._clock(task, rate, scans)
            data = np.array(task.read(scans, timeout=READ_TIMEOUT)).reshape(len(inputs), -1)
        return [float(v) for v in data.mean(axis=1)]
