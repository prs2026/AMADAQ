"""The NI 9214 thermocouple module: its speeds, its own terminal temperature, and what ends up in the files."""
import csv
import sys
import types
import unittest
from enum import Enum
from unittest import mock

import numpy as np

from test_amadaq import Base, FakeNi, entries

from amadaq import files
from amadaq.devices import DeviceError, Input
from amadaq.devices.cdaq import CDaq
from amadaq.session import make_jobs


def names(title, *members):
    return Enum(title, list(members))


class Slow(FakeNi):
    """cMod1 is an NI 9214, cMod2 is something else."""

    def __init__(self):
        super().__init__()
        self.reserved, self.channels, self.rates = True, [], []
        ni, system = self, self.modules["nidaqmx.system"]
        Task = self.modules["nidaqmx"].Task
        system.Device.product_type = property(lambda d: "NI 9214" if d.name == "cMod1" else "NI 9205")

        def add(task, name, **settings):
            task.n += 1
            channel = types.SimpleNamespace(name=name, **settings)
            task.mine = getattr(task, "mine", []) + [channel]
            ni.channels.append(channel)
            return channel

        def clock(task, rate, sample_mode, samps_per_chan):
            task.samp_clk_rate = rate
            ni.rates.append((rate, samps_per_chan))
        Task.add_ai_voltage_chan = Task.add_ai_thrmcpl_chan = add
        Task.__iter__ = lambda task: iter(task.mine)
        Task.cfg_samp_clk_timing = clock
        self.modules["nidaqmx.constants"].__dict__.update(
            ADCTimingMode=names("ADCTimingMode", "HIGH_RESOLUTION", "HIGH_SPEED"),
            AutoZeroType=names("AutoZeroType", "EVERY_SAMPLE"), CJCSource=names("CJCSource", "BUILT_IN"),
            TemperatureUnits=names("TemperatureUnits", "DEG_C"),
            ThermocoupleType=names("ThermocoupleType", *files.LIMITS))


class Ni9214(Base):
    def setUp(self):
        super().setUp()
        self.ni = Slow()
        for p in (mock.patch.dict(sys.modules, self.ni.modules), mock.patch.dict(CDaq._reserved, clear=True),
                  mock.patch.object(CDaq, "_answers", return_value=True)):
            p.start()
            self.addCleanup(p.stop)

    def check(self, count, rate, kind="K"):
        """Returns the speed used."""
        self.ni.channels.clear()
        with self.assertLogs("amadaq"):
            CDaq().check([Input(f"cMod1/ai{i}", thermocouple=kind) for i in range(count)], rate)
        speeds = {c.ai_adc_timing_mode.name for c in self.ni.channels}
        self.assertEqual(len(speeds), 1)  # NI allows one per module
        self.assertEqual({c.ai_auto_zero_mode.name for c in self.ni.channels}, {"EVERY_SAMPLE"})
        return speeds.pop()

    def test_speed_follows_the_rate(self):
        self.assertEqual([self.check(16, r) for r in (0.5, 0.96, 1, 68)],
                         ["HIGH_RESOLUTION"] * 2 + ["HIGH_SPEED"] * 2)
        self.assertEqual([self.check(4, r) for r in (2, 3, 100)], ["HIGH_RESOLUTION"] + ["HIGH_SPEED"] * 2)

    def test_rounded_rate_at_the_limit(self):
        self.assertEqual([self.check(4, 100.00001), self.check(16, 0.9616)], ["HIGH_SPEED", "HIGH_RESOLUTION"])

    def test_too_fast_is_refused(self):
        for count, most in ((16, "68"), (4, "100")):
            with self.assertRaisesRegex(DeviceError, rf"cMod1 \(NI 9214\).*at most {most} scans.*1000 was asked"), \
                    self.assertLogs("amadaq"):
                CDaq().check([Input(f"cMod1/ai{i}", thermocouple="K") for i in range(count)], 1000)

    def test_channels(self):
        for kind, (low, high) in files.LIMITS.items():
            self.check(1, 1, kind)
            c = self.ni.channels[0]
            self.assertEqual((c.min_val, c.max_val, c.thermocouple_type.name, c.cjc_source.name, c.units.name),
                             (low, high, kind, "BUILT_IN", "DEG_C"))
            self.assertTrue(c.ai_open_thrmcpl_detect_enable)

    def test_volts_and_other_modules(self):
        self.ni.channels.clear()
        with self.assertLogs("amadaq"):
            CDaq().check([Input("cMod2/ai0", 10), Input("cMod1/ai0", 10)], 1)
        other, slow = self.ni.channels
        self.assertEqual((other.max_val, slow.max_val, slow.ai_adc_timing_mode.name),
                         (10, 0.078125, "HIGH_RESOLUTION"))
        self.assertFalse(hasattr(other, "ai_adc_timing_mode"))
        with self.assertRaisesRegex(DeviceError, "needs an NI 9214"):
            CDaq().check([Input("cMod2/ai0", thermocouple="K")], 1)

    def test_calibrate_reads_slowly(self):
        CDaq().read([Input("cMod1/ai0")])
        CDaq().read([Input("cMod2/ai0")])
        self.assertEqual(self.ni.rates, [(100.0, 20), (1000.0, 100)])

    def test_recording(self):
        """Degrees C go to the file as they are, next to a fast module at its own rate."""
        e = (entries("cMod1/ai0", "cMod1/ai1", sensor="type J", terminals="built-in", rate=20)
             + entries("cMod2/ai0"))
        e[1]["offset"] = 0.5
        jobs = make_jobs([files.check_entry(x) for x in e], 1000)
        self.run_for(1.5, jobs)
        self.assertEqual([(j.rate, j.error) for j in jobs], [(20, None), (1000, None)])
        path, rows = files.to_csv(jobs[0].base)
        with open(path, newline="", encoding="utf-8") as f:
            table = list(csv.reader(f))
        self.assertEqual(table[0][2:], ["cMod1/ai0_raw_C", "cMod1/ai1_raw_C", "cMod1/ai0_adjusted",
                                        "cMod1/ai1_adjusted"])
        self.assertEqual([float(v) for v in table[6][2:]], [5, 1005, 5, 1005.5])  # sample 5, counted by the fake
        self.assertGreater(rows, 10)

    def test_settings(self):
        def entry(**more):
            return files.check_entry(dict(files.new_entry("cMod1/ai0"), **more))
        self.assertEqual(files.built_in(entry(sensor="type K", terminals="built-in")), "K")
        self.assertEqual(files.built_in(entry(terminals="built-in")), "")  # not a thermocouple
        self.assertEqual(files.built_in(entry(sensor="type K")), "")
        with self.assertRaisesRegex(ValueError, "type J only works with Terminals set to built-in"):
            entry(sensor="type J")
        for channel in ("Sim/ai0", "DAQPad6016-0/ai0"):
            with self.assertRaisesRegex(DeviceError, "needs an NI 9214"):
                make_jobs(entries(channel, sensor="type K", terminals="built-in"), 10)

    def test_open_thermocouple_is_out_of_range(self):
        convert = files.Convert(entries("cMod1/ai0", sensor="type K", terminals="built-in"))
        out = convert(np.array([[25.0], [1372.0], [1900.0], [-250.0]]))[:, 0]
        np.testing.assert_array_equal(out, [25, 1372, np.nan, np.nan])


if __name__ == "__main__":
    unittest.main()
