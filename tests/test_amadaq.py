"""The app's recording, files and device backends, with stand-ins for the hardware."""
import csv
import json
import pathlib
import sys
import tempfile
import time
import types
import unittest
from datetime import datetime
from enum import Enum
from unittest import mock

import numpy as np

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
from amadaq import files  # noqa: E402
from amadaq.devices import DeviceError, Input, device_for  # noqa: E402
from amadaq.devices.cdaq import CDaq  # noqa: E402
from amadaq.devices.daqpad import DaqPad  # noqa: E402
from amadaq.devices.simulated import Simulated  # noqa: E402
from amadaq import session  # noqa: E402
from amadaq.session import Session, make_jobs  # noqa: E402
from scxi_digitizer import thermocouple as tc  # noqa: E402
from test_files import Simulated as FakeUsb  # noqa: E402

OLD_PROFILE = {"format": "AMADAQ measurement profile", "version": 1, "name": "default", "channels": [
    {"channel": "cDAQ9189-1D391D8Mod5/ai5", "label": "tcleft", "scale": 200.0, "offset": -250.0, "units": "C",
     "enabled": True, "filter_enabled": True, "filter_window": 25}]}


class Counter(Simulated):
    """Every sample is a running count, so a lost, repeated or swapped one shows up."""
    sample_type = "<i2"

    def signal(self, first, count, inputs, rate):
        n = len(inputs)
        return (np.arange(first * n, (first + count) * n) & 0x7FFF).astype("<i2").reshape(count, n)


class Dropping(Counter):
    """Loses its connection once, after one second."""
    dropped = False

    def record(self, inputs, rate, write, stop):
        if self.dropped:
            return super().record(inputs, rate, write, stop)
        self.dropped = True
        end = time.monotonic() + 1

        def until(block):
            write(block)
            if time.monotonic() > end:
                raise DeviceError("cable unplugged")
        super().record(inputs, rate, until, stop)


def entries(*channels, **more):
    return [dict(files.new_entry(c), **more) for c in channels]


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)

    def run_for(self, seconds, jobs, while_running=lambda s: None):
        s = Session(jobs, self.dir)
        s.start()
        end = time.monotonic() + seconds
        while time.monotonic() < end and s.running:
            while_running(s)
            time.sleep(0.05)
        s.stop()
        s.join(10)
        self.assertFalse(s.running)
        return s


class Recording(Base):
    def test_full_speed_keeps_every_sample(self):
        """16 x 100,000 samples/s, with the plot data held up for 3 seconds."""
        device = Counter()
        jobs = make_jobs(entries(*[f"Sim/ai{i}" for i in range(16)]), 100000, find=lambda c: device)
        stalled = []

        def stall(s):
            if not stalled and s.jobs[0].live and s.jobs[0].live.raw is not None:
                stalled.append(1)
                s.jobs[0].live.snapshot()
                time.sleep(3)
        self.run_for(10, jobs, stall)
        self.assertIsNone(jobs[0].error)
        info, data = files.load(jobs[0].base)
        self.assertGreater(len(data), 900000)
        self.assertEqual((len(data), info["gaps"], info["finished"]), (info["scans"], [], True))
        flat = np.asarray(data).ravel()
        self.assertTrue(np.array_equal(flat, (np.arange(flat.size) & 0x7FFF).astype("<i2")))

    def test_interruption_keeps_the_right_time(self):
        device = Dropping()
        jobs = make_jobs(entries("Sim/ai0"), 1000, find=lambda c: device)
        with self.assertLogs("amadaq"):
            self.run_for(5, jobs)
        info, data = files.load(jobs[0].base)
        self.assertEqual([g["reason"] for g in info["gaps"]], ["cable unplugged"])
        first, second = info["segments"]
        self.assertEqual(second["first_scan"], info["gaps"][0]["after_scan"])
        away = (datetime.fromisoformat(second["started"]) - datetime.fromisoformat(first["started"])).total_seconds()
        self.assertGreater(away - second["first_scan"] / 1000, session.RETRY_SECONDS * 0.9)
        out, rows = files.to_csv(jobs[0].base)
        self.assertEqual(rows, len(data))
        with open(out, newline="") as f:
            table = list(csv.DictReader(f))
        jump = float(table[second["first_scan"]]["time_seconds"]) - float(table[second["first_scan"] - 1]["time_seconds"])
        self.assertAlmostEqual(jump, away - (second["first_scan"] - 1) / 1000, places=3)

    def test_two_rates_at_once(self):
        fast, slow = Counter(), Counter()
        slow.name = "Slow"
        e = entries("Fast/ai0", "Fast/ai1") + entries("Slow/ai0", rate=100.0)
        jobs = make_jobs(e, 5000, find=lambda c: fast if c.startswith("Fast") else slow)
        self.run_for(2, jobs)
        lengths = [len(files.load(j.base)[1]) for j in jobs]
        self.assertGreater(lengths[0], 8000)
        self.assertTrue(130 < lengths[1] <= 200, lengths)
        with self.assertRaisesRegex(DeviceError, "one rate"):
            make_jobs(entries("Sim/ai0") + entries("Sim/ai1", rate=5.0), 1000)

    def test_failed_start_leaves_no_file(self):
        jobs = make_jobs(entries("Sim/ai0"), -1)
        with self.assertLogs("amadaq"):
            self.run_for(1, jobs)
        self.assertIn("above zero", jobs[0].error)
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_full_disk_is_reported(self):
        jobs = make_jobs(entries("Sim/ai0"), 1000)
        with mock.patch.object(files.Recording, "_write", side_effect=OSError("disk full")), \
                self.assertLogs("amadaq"):
            self.run_for(3, jobs)
        self.assertIn("disk full", jobs[0].error)

    def test_crash_leaves_a_readable_recording(self):
        r = files.Recording(self.dir / "x", "Sim", 10, "<i2", entries("Sim/ai0", "Sim/ai1"), [0.5, 0.5])
        r.begin_segment(files.now())
        r.append(np.array([[1, 2], [3, 4], [5, 6]]))
        r._file.write(b"\x07")  # half a sample
        r._file.flush()
        info, data = files.load(self.dir / "x.bin")
        self.assertEqual((np.asarray(data).tolist(), info["finished"]), ([[1, 2], [3, 4], [5, 6]], False))
        self.assertEqual(files.to_csv(self.dir / "x")[1], 3)
        with self.assertRaises(files.RecordingError):
            files.Recording(self.dir / "x", "Sim", 10, "<i2", entries("Sim/ai0"), [1])
        r.close()


class Files(Base):
    def test_old_profile(self):
        name, (e,) = files.parse_profile(OLD_PROFILE)
        self.assertEqual((name, e["scale"], e["filter_window"], e["rate"], e["range"], e["mode"]),
                         ("default", 200.0, 25, None, None, "auto"))
        self.assertEqual(files.parse_profile(json.loads(json.dumps(files.profile(name, [e], 1000, 10)))), (name, [e]))
        for bad in ({"channels": []}, {"channels": [{"channel": "a", "rate": -1}]},
                    {"channels": [{"channel": "a", "mode": "x"}]}, {"channels": [{"channel": "a"}] * 2}):
            with self.assertRaises(ValueError):
                files.parse_profile(bad)

    def test_thermocouple_live_and_csv(self):
        """Type K at 200 C and type T at 100 C, with the terminals at 30 C, measured or typed in."""
        r = 10e3 * np.exp(3950 * (1 / 303.15 - 1 / 298.15))
        k = (tc.millivolts("K", 200) - tc.millivolts("K", 30)) / 1000
        t = (tc.millivolts("T", 100) - tc.millivolts("T", 30)) / 1000
        volts = np.tile([k, 5 * r / (r + 10e3), t, 2.0, 0.2], (50, 1))
        raw = [{"channel": "k", "sensor": "type K", "terminals": "th"}, {"channel": "th", "sensor": "10k thermistor"},
               {"channel": "t", "sensor": "type T", "terminals": "30", "scale": 1.8, "offset": 32, "graph": "TCs"},
               {"channel": "p", "scale": 100, "offset": -50}, {"channel": "open", "sensor": "type K"}]
        es = files.parse_profile({"channels": raw})[1]
        files.check_terminals(es)
        expected = [200, 30, 212, 150, np.nan]
        live = session.Live(es, 100, [1.0] * 5)
        live.add(volts)
        np.testing.assert_allclose(live.value, expected, atol=0.01)
        rec = files.Recording(self.dir / "r", "x", 100, "<f8", es, [1.0] * 5)
        rec.begin_segment(files.now())
        rec.append(volts)
        rec.close()
        with open(files.to_csv(self.dir / "r")[0], encoding="utf-8") as f:
            rows = list(csv.reader(f))
        np.testing.assert_allclose([float(v) for v in rows[-1][7:]], expected, atol=0.01)
        for bad in ({"sensor": "type X"}, {"sensor": "type K", "terminals": 500}, {"sensor": "type K", "terminals": "a"}):
            with self.assertRaises(ValueError):
                files.parse_profile({"channels": [{"channel": "a", **bad}]})
        es[1]["sensor"] = "type T"
        for wrong in (es, es[:1]):
            with self.assertRaises(ValueError):
                files.check_terminals(wrong)

    def test_filter_matches_the_earlier_gui(self):
        data = np.random.default_rng(1).normal(size=(1000, 1))
        e = entries("a", filter_enabled=True, filter_window=25)
        average = files.MovingAverage(e)
        ours = np.concatenate([average(b) for b in np.array_split(data, 37)])[:, 0]
        theirs = np.convolve(np.concatenate((np.full(24, data[0, 0]), data[:, 0])), np.full(25, 1 / 25), "valid")
        self.assertTrue(np.allclose(ours, theirs))


class T(Enum):
    RSE, NRSE, DIFF, DEFAULT = range(4)


class FakeNi:
    """Just enough of nidaqmx: an Ethernet chassis whose modules only show once it is reserved."""

    def __init__(self):
        self.reserved, self.fail, self.used = False, False, []
        ni = self

        class Dev:
            product_type, serial_num, compact_daq_slot_num = "NI", 1, 1

            def __init__(self, name):
                self.name = name

            @property
            def tcpip_ethernet_ip(self):
                if "Mod" in self.name:
                    raise RuntimeError("not supported")
                return "169.254.0.1"

            @property
            def chassis_module_devices(self):
                return [Dev("cMod1"), Dev("cMod2")] if ni.reserved else []

            @property
            def compact_daq_chassis_device(self):
                if "Mod" not in self.name:
                    raise RuntimeError("not supported")
                return Dev("c")

            @property
            def ai_physical_chans(self):
                return [types.SimpleNamespace(name=self.name + "/ai0")] if "Mod" in self.name else []

            def reserve_network_device(self, override_reservation=None):
                assert override_reservation is False
                ni.reserved = True

        class Physical:
            def __init__(self, name):
                self.ai_term_cfgs = [T.RSE, T.NRSE, T.DIFF] if "Mod1" in name else [T.DIFF]

        class Task:
            def __init__(self):
                self.ai_channels = self.timing = self
                self.in_stream, self.n, self.t0 = self, 0, None

            def __enter__(self):
                return self

            def __exit__(self, *a):
                pass

            def add_ai_voltage_chan(self, name, min_val, max_val, terminal_config):
                ni.used.append((name, max_val, terminal_config))
                self.n += 1

            def cfg_samp_clk_timing(self, rate, sample_mode, samps_per_chan):
                self.samp_clk_rate, self.buffer = rate, samps_per_chan

            def start(self):
                self.sent = 0

            def read(self, scans, timeout):
                return [1.5] * scans if self.n == 1 else [[1.5] * scans] * self.n

        class Reader:
            def __init__(self, task):
                self.task = task

            def read_many_sample(self, data, count, timeout):
                if ni.fail:
                    ni.fail = ni.reserved = False
                    raise RuntimeError("NI error -200279")
                time.sleep(count / self.task.samp_clk_rate)
                data[:] = np.arange(self.task.sent, self.task.sent + count) + 1000 * np.arange(self.task.n)[:, None]
                self.task.sent += count

        def module(name, **what):
            m = types.ModuleType(name)
            m.__dict__.update(what)
            return m
        system = types.SimpleNamespace(local=lambda: types.SimpleNamespace(devices=(
            [Dev("c")] + ([Dev("cMod1"), Dev("cMod2")] if ni.reserved else []))))
        self.modules = {
            "nidaqmx": module("nidaqmx", Task=Task),
            "nidaqmx.system": module("nidaqmx.system", System=system, Device=Dev, PhysicalChannel=Physical),
            "nidaqmx.constants": module("nidaqmx.constants", TerminalConfiguration=T,
                                        AcquisitionType=types.SimpleNamespace(FINITE=1, CONTINUOUS=2)),
            "nidaqmx.stream_readers": module("nidaqmx.stream_readers", AnalogMultiChannelReader=Reader)}


class Backends(Base):
    def test_names(self):
        self.assertIsInstance(device_for("cDAQ1Mod1/ai0"), CDaq)
        self.assertEqual(device_for("DAQPad6016-00E099DB/ai3").serial, "00E099DB")
        self.assertIsInstance(device_for("Sim/ai0"), Simulated)

    def test_cdaq(self):
        ni = FakeNi()
        with mock.patch.dict(sys.modules, ni.modules), mock.patch.object(session, "RETRY_SECONDS", 0.2), \
                mock.patch.object(CDaq, "_answers", return_value=True), \
                self.assertLogs("amadaq"):
            rows, notes = CDaq.find()  # reserves by itself, so NI MAX isn't needed
            self.assertEqual(([r.name for r in rows], notes, ni.reserved), (["c", "cMod1", "cMod2"], [], True))
            self.assertEqual(rows[1].channels, ["cMod1/ai0"])
            ni.reserved = False
            jobs = make_jobs(entries("cMod1/ai0", "cMod2/ai0"), 1000, 5.0)

            def drop(s):
                rec = jobs[0].recording
                if rec and rec.scans > 500 and not rec.info["gaps"] and not ni.fail:
                    ni.fail = True
            self.run_for(3, jobs, drop)
            self.assertEqual(ni.used[:2], [("cMod1/ai0", 5.0, T.RSE), ("cMod2/ai0", 5.0, T.DIFF)])
            info, data = files.load(jobs[0].base)
            self.assertEqual([g["reason"] for g in info["gaps"]], ["NI error -200279"])
            cut = info["segments"][1]["first_scan"]
            for piece in (data[:cut], data[cut:]):
                self.assertTrue(np.array_equal(piece[:, 0], np.arange(len(piece))))
                self.assertTrue(np.array_equal(piece[:, 1], np.arange(len(piece)) + 1000))
            self.assertEqual(CDaq().read([Input("cMod1/ai0"), Input("cMod2/ai0")]), [1.5, 1.5])
            with self.assertRaisesRegex(DeviceError, "can't use mode rse"):
                CDaq().check([Input("cMod2/ai0", mode="rse")], 1000)
            with self.assertRaisesRegex(DeviceError, "was not found"):
                CDaq().check([Input("otherMod1/ai0")], 1000)

    def test_cdaq_without_ni_software(self):
        with mock.patch.dict(sys.modules, {"nidaqmx": None, "nidaqmx.system": None}):
            self.assertIn("isn't installed", CDaq.find()[1][0])

    def test_daqpad_without_libusb(self):
        with mock.patch.dict(sys.modules, {"usb1": None}):
            self.assertIn("isn't installed", DaqPad.find()[1][0])

    def test_daqpad(self):
        usb = FakeUsb()
        usb.close = lambda: setattr(usb, "closed", True)
        usb.closed = False
        with mock.patch.object(DaqPad, "_link", lambda self: usb):
            e = entries("DAQPad6016-X/ai0", "DAQPad6016-X/ai1", "DAQPad6016-X/ai2")
            e[1]["range"] = 0.2  # the next range up is 0.5
            jobs = make_jobs(e, 10000)
            t = time.monotonic()
            self.run_for(1, jobs)
            self.assertLess(time.monotonic() - t, 3)
            info, data = files.load(jobs[0].base)
            flat = np.asarray(data).ravel()
            self.assertGreater(len(data), 5000)
            self.assertTrue(np.array_equal(flat, (np.arange(flat.size) & 0xFFFF).astype("<u2").view("<i2")))
            self.assertEqual([c["volts_per_count"] * 32768 for c in info["channels"]], [10.0, 0.5, 10.0])
            self.assertTrue(usb.closed)
            self.assertAlmostEqual(device_for("DAQPad6016-X/ai0").read([Input("DAQPad6016-X/ai0")])[0],
                                   49.5 * 10 / 32768)
        with self.assertRaises(ValueError):
            DaqPad("X").check([Input("DAQPad6016-X/ai0"), Input("DAQPad6016-X/ai1")], 150000)
        with self.assertRaisesRegex(DeviceError, "not rse"):
            DaqPad("X").check([Input("DAQPad6016-X/ai0", mode="rse")], 1000)


if __name__ == "__main__":
    unittest.main()
