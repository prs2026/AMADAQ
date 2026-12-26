"""What the cDAQ backend does when the chassis is slow to appear, loses its reservation, or is in use."""
import sys
import threading
import types
import unittest
from unittest import mock

import numpy as np

from test_amadaq import Base, FakeNi, entries

from amadaq import files, session
from amadaq.devices import DeviceError, Input
from amadaq.devices.cdaq import CDaq
from amadaq.session import make_jobs

ONE, TWO = Input("cMod1/ai0"), Input("cMod2/ai0")


class NiError(Exception):
    def __init__(self, code):
        super().__init__(f"NI error {code}")
        self.error_code = code


class Chassis(FakeNi):
    """Lists its modules even when it isn't reserved, as NI may after a lost connection."""

    def __init__(self):
        super().__init__()
        self.reserves, self.listed, self.starts, self.held = 0, ["cMod1", "cMod2"], 0, False
        self.start_errors, self.closed = [], 0
        ni, system = self, self.modules["nidaqmx.system"]
        Dev, Task = system.Device, self.modules["nidaqmx"].Task

        def reserve(dev, override_reservation=None):
            assert override_reservation is False
            ni.reserves += 1
            if ni.held:
                raise NiError(-201420)
            ni.reserved = True

        def start(task):
            ni.starts += 1
            if ni.start_errors:
                raise NiError(ni.start_errors.pop(0))
            if not ni.reserved:
                raise NiError(-201388)
            task.sent = 0

        def leave(task, *a):
            ni.closed += 1
        Dev.reserve_network_device, Task.start, Task.__exit__ = reserve, start, leave
        Dev.chassis_module_devices = property(lambda d: [Dev(m) for m in ni.listed])
        system.System = types.SimpleNamespace(local=lambda: types.SimpleNamespace(
            devices=[Dev("c")] + [Dev(m) for m in ni.listed]))


class Limits(Base):
    def setUp(self):
        super().setUp()
        self.ni, self.answering = Chassis(), True
        for p in (mock.patch.dict(sys.modules, self.ni.modules), mock.patch.dict(CDaq._reserved, clear=True),
                  mock.patch.object(CDaq, "_answers", side_effect=lambda c: self.answering),
                  mock.patch.object(session, "RETRY_SECONDS", 0.1)):
            p.start()
            self.addCleanup(p.stop)

    def record(self, device, scans=20, inputs=(ONE,)):
        stop, got = threading.Event(), []

        def write(block):
            got.append(block)
            if sum(map(len, got)) >= scans:
                stop.set()
        device.record(list(inputs), 1000, write, stop)
        return np.concatenate(got)

    def test_reserves_when_modules_are_listed_but_not_reserved(self):
        with self.assertLogs("amadaq"):
            data = self.record(CDaq(), 300)
        self.assertEqual((self.ni.reserves, self.ni.starts, self.ni.closed), (1, 1, 1))
        np.testing.assert_array_equal(data[:, 0], np.arange(len(data)))

    def test_reserves_once_per_recording(self):
        self.ni.reserved = True
        for n in (1, 2):
            device = CDaq()
            device.check([ONE], 1000)
            self.record(device)
            self.assertEqual(self.ni.reserves, n)

    def test_reserves_again_if_lost_just_before_starting(self):
        self.ni.start_errors = [-88708]
        self.record(CDaq())
        self.assertEqual((self.ni.reserves, self.ni.starts), (2, 2))

    def test_calibrate_does_not_reserve_each_time(self):
        for _ in range(5):
            CDaq().read([ONE])
        self.assertEqual(self.ni.reserves, 1)

    def test_leaves_ni_alone_while_the_chassis_is_away(self):
        self.ni.listed, self.answering = [], False
        self.assertIn("isn't answering", CDaq.find()[1][0])
        for listed in ([], ["cMod1"]):
            self.ni.listed = listed
            with self.assertRaisesRegex(DeviceError, "c isn't answering"):
                self.record(CDaq())
        self.assertEqual((self.ni.reserves, self.ni.starts), (0, 0))

    def test_does_not_retry_forever(self):
        self.ni.start_errors = [-201390, -201390, -201390]
        with self.assertRaisesRegex(NiError, "-201390"), self.assertLogs("amadaq"):
            self.record(CDaq())
        self.assertEqual((self.ni.starts, self.ni.closed), (2, 2))

    def test_lost_link_during_two_recordings(self):
        """Both carry on by themselves with a gap noted, though the modules never left NI's list."""
        self.ni.reserved = True
        e = entries("cMod1/ai0", "cMod2/ai0")
        e[1]["rate"] = 100
        jobs = make_jobs(e, 1000)
        dropped = []

        def drop(s):
            if not dropped and all(j.recording and j.recording.scans for j in jobs):
                dropped.append(True)
                self.ni.reserved = False
        read = self.ni.modules["nidaqmx.stream_readers"].AnalogMultiChannelReader.read_many_sample

        def lost(reader, data, count, timeout):
            if not self.ni.reserved:
                raise NiError(-201390)
            read(reader, data, count, timeout)
        with mock.patch.object(self.ni.modules["nidaqmx.stream_readers"].AnalogMultiChannelReader,
                               "read_many_sample", lost), self.assertLogs("amadaq"):
            self.run_for(2.5, jobs, drop)
        self.assertGreaterEqual(self.ni.reserves, 1)
        for job in jobs:
            info, data = files.load(job.base)
            self.assertIsNone(job.error)
            if job.rate == 1000:
                self.assertEqual(len(info["gaps"]), 1)
            starts = [s["first_scan"] for s in info["segments"]] + [len(data)]
            self.assertGreater(starts[-1] - starts[-2], 0)
            for a, b in zip(starts, starts[1:]):
                np.testing.assert_array_equal(data[a:b, 0], np.arange(b - a))

    def test_two_recordings_reserve_once(self):
        """A recording that lost its link before the other one reserved doesn't reserve again."""
        one, two = CDaq(), CDaq()  # made together, like the jobs of one recording
        with self.assertLogs("amadaq"):
            self.record(one)
            self.record(two, inputs=(TWO,))
        self.assertEqual(self.ni.reserves, 1)

    def test_waits_for_the_module_it_needs(self):
        self.ni.listed = []

        def appear(*modules):
            self.ni.listed = list(modules)
        for t in (threading.Timer(0.1, appear, ("cMod1",)), threading.Timer(0.9, appear, ("cMod1", "cMod2"))):
            t.start()
        with self.assertLogs("amadaq"):
            self.record(CDaq(), inputs=(ONE, TWO))
        self.assertEqual(self.ni.reserves, 1)

    def test_names_the_missing_module(self):
        self.ni.listed = ["cMod1"]
        chassis = self.ni.modules["nidaqmx.system"].Device("c")
        with self.assertRaisesRegex(DeviceError, "doesn't show cMod2"), self.assertLogs("amadaq"):
            CDaq._reserve(chassis, {"cMod1", "cMod2"}, wait=0)

    def test_held_by_another_computer_is_never_taken(self):
        self.ni.held = True
        with self.assertRaisesRegex(NiError, "-201420"), self.assertLogs("amadaq"):
            self.record(CDaq())
        self.assertFalse(self.ni.reserved)

    def test_in_use(self):
        self.ni.reserved, self.ni.start_errors = True, [-50103]
        with self.assertRaisesRegex(DeviceError, "NI MAX, or more than three different rates.*-50103"):
            self.record(CDaq())
        self.assertEqual((self.ni.reserves, self.ni.closed), (1, 1))

    def test_check_and_read_reserve_too(self):
        for call in (lambda d: d.check([ONE], 1000), lambda d: d.read([ONE])):
            self.ni.reserved, add = False, CDaq._add_channels

            def refuse(task, inputs):
                if not self.ni.reserved:
                    raise NiError(-201401)
                add(task, inputs)
            with mock.patch.object(CDaq, "_add_channels", staticmethod(refuse)), self.assertLogs("amadaq"):
                call(CDaq())
            self.assertTrue(self.ni.reserved)

    def test_slow_rates_and_buffer(self):
        self.ni.reserved, sizes = True, []
        clock = CDaq._clock

        def spy(task, rate, scans=None):
            result = clock(task, rate, scans)
            sizes.append(task.buffer)
            return result
        with mock.patch.object(CDaq, "_clock", staticmethod(spy)):
            for rate in (4, 100, 5000):
                stop, got = threading.Event(), []
                CDaq().record([ONE], rate, lambda b: (got.append(len(b)), stop.set()), stop)
                self.assertEqual(got, [max(1, rate // 10)])
        self.assertEqual(sizes, [1000, 1000, 50000])


if __name__ == "__main__":
    unittest.main()
