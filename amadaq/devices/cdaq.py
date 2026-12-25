"""NI cDAQ through NI-DAQmx. The only file that uses NI's software, and only when a cDAQ is needed."""
import logging
import re
import time

import numpy as np

from .base import Device, DeviceError, Found

log = logging.getLogger("amadaq")
READ_TIMEOUT = 5.0  # seconds without data before the recording is restarted


def _get(thing, name, default=""):
    try:
        return getattr(thing, name) or default
    except Exception:  # NI raises an error for any property a device doesn't have
        return default


class CDaq(Device):
    label, name = "NI cDAQ", "NI cDAQ"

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
    def _reserve(cls, chassis, wait=15):
        """An Ethernet chassis isn't reserved after a restart, so its modules don't show until this runs.

        It never takes a chassis away from another computer.
        """
        log.info("Reserving %s", chassis.name)
        chassis.reserve_network_device(override_reservation=False)
        end = time.monotonic() + wait
        while not cls._modules(chassis):
            if time.monotonic() > end:
                raise DeviceError(f"{chassis.name} was reserved but shows no modules.")
            time.sleep(0.5)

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

    @classmethod
    def _prepare(cls, inputs):
        """Reserve the chassis if any module we need is missing."""
        from nidaqmx.system import System
        devices = {d.name: d for d in System.local().devices}
        for module in {i.channel.split("/")[0] for i in inputs} - set(devices):
            chassis = devices.get(re.sub(r"Mod\d+$", "", module))
            if chassis is None or not _get(chassis, "tcpip_ethernet_ip"):
                raise DeviceError(f"{module} was not found. Check its power and cable, then refresh Discovery.")
            cls._reserve(chassis)

    # recording -----------------------------------------------------------------
    @staticmethod
    def _add_channels(task, inputs):
        from nidaqmx.constants import TerminalConfiguration as T
        from nidaqmx.system import PhysicalChannel
        for i in inputs:
            can = list(_get(PhysicalChannel(i.channel), "ai_term_cfgs", []))
            if i.mode == "auto":  # single-ended where possible (NI 9205), else differential (NI 9220)
                mode = T.RSE if T.RSE in can else T.DIFF if T.DIFF in can else T.DEFAULT
            else:
                mode = {"rse": T.RSE, "nrse": T.NRSE, "diff": T.DIFF}[i.mode]
                if can and mode not in can:
                    names = ", ".join(c.name.lower() for c in can)
                    raise DeviceError(f"{i.channel} can't use mode {i.mode}. It has: {names}.")
            task.ai_channels.add_ai_voltage_chan(i.channel, min_val=-i.range, max_val=i.range, terminal_config=mode)

    @staticmethod
    def _clock(task, rate, scans=None):
        from nidaqmx.constants import AcquisitionType as A
        # the driver keeps 10 seconds, so a slow disk or a busy computer doesn't lose data
        task.timing.cfg_samp_clk_timing(rate, sample_mode=A.FINITE if scans else A.CONTINUOUS,
                                        samps_per_chan=scans or max(1000, int(rate * 10)))
        return task.timing.samp_clk_rate

    def check(self, inputs, rate):
        import nidaqmx
        self._prepare(inputs)
        with nidaqmx.Task() as task:
            self._add_channels(task, inputs)
            return self._clock(task, rate)

    def record(self, inputs, rate, write, stop):
        import nidaqmx
        from nidaqmx.stream_readers import AnalogMultiChannelReader
        self._prepare(inputs)
        count = max(1, round(rate / 10))
        with nidaqmx.Task() as task:
            self._add_channels(task, inputs)
            self._clock(task, rate)
            reader = AnalogMultiChannelReader(task.in_stream)
            data = np.zeros((len(inputs), count))
            task.start()
            while not stop.is_set():
                reader.read_many_sample(data, count, timeout=READ_TIMEOUT + count / rate)
                write(data.T.astype("<f4"))

    def read(self, inputs, scans=100):
        import nidaqmx
        self._prepare(inputs)
        with nidaqmx.Task() as task:
            self._add_channels(task, inputs)
            self._clock(task, 1000, scans)
            data = np.array(task.read(scans, timeout=READ_TIMEOUT)).reshape(len(inputs), -1)
        return [float(v) for v in data.mean(axis=1)]
