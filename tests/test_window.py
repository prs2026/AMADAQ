"""Drives the real window with the simulated device."""
import json
import pathlib
import sys
import tempfile
import time
import tkinter as tk
import unittest
from unittest import mock

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
from amadaq import app, files  # noqa: E402
from test_amadaq import OLD_PROFILE  # noqa: E402


class Window(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = pathlib.Path(tmp.name)
        try:
            self.root = tk.Tk()
        except tk.TclError as e:
            self.skipTest(str(e))
        self.root.withdraw()
        self.dialogs = []
        for p in (mock.patch.object(app, "CALIBRATION_FILE", self.dir / "cal.json"),
                  mock.patch.object(app, "OLD_CALIBRATION_FILE", self.dir / "none.json"),
                  mock.patch.object(app, "KINDS", (), create=True),
                  mock.patch("amadaq.devices.KINDS", ())):
            p.start()
            self.addCleanup(p.stop)
        for name in ("showwarning", "showerror"):
            p = mock.patch.object(app.messagebox, name, lambda *a: self.dialogs.append(a))
            p.start()
            self.addCleanup(p.stop)
        self.root.report_callback_exception = lambda *a: self.dialogs.append(a)
        self.app = app.App(self.root, simulated=True, folder=self.dir)
        self.wait(lambda: self.app.available_channels)

    def wait(self, ready, seconds=10):
        end = time.monotonic() + seconds
        while not ready():
            self.assertLess(time.monotonic(), end, "timed out")
            self.root.update()
            time.sleep(0.01)

    def spin(self, seconds):
        end = time.monotonic() + seconds
        self.wait(lambda: time.monotonic() > end, seconds + 5)

    def choose(self, *indexes):
        self.app.channel_list.selection_clear(0, tk.END)
        for i in indexes:
            self.app.channel_list.selection_set(i)
        self.app.profile_entries.clear()
        self.app.add_profile_channels()
        self.app.apply_profile()

    def test_record_calibrate_and_close(self):
        a = self.app
        self.choose(0, 1)
        a.start_acquisition()
        self.spin(2)
        self.assertIn("Running", a.status_var.get())
        self.assertGreater(len(a.lines[1].get_xdata()), 100)
        self.assertNotIn("---", a.value_vars[0].get())
        a.stop_acquisition()
        self.wait(lambda: "rows" in a.status_var.get())
        bins, csvs = list(self.dir.glob("*.bin")), list(self.dir.glob("*.csv"))
        self.assertEqual((len(bins), len(csvs)), (1, 1))
        self.assertGreater(len(files.load(bins[0])[1]), 1500)

        a.notebook.select(a.calibration_tab)
        a.calibration_channel_var.set("Sim/ai1")
        a._calibration_channel_changed()
        for value, measured in ((1.0, 10.0), (2.0, 30.0)):
            a.calibration_value = value
            a.calibration_measured_entry.delete(0, tk.END)
            a.calibration_measured_entry.insert(0, str(measured))
            a.capture_calibration_point()
        a.complete_calibration()
        saved = json.loads((self.dir / "cal.json").read_text())["Sim/ai1"]
        self.assertAlmostEqual(saved["scale"], 20)
        self.assertAlmostEqual(a.profile_entries["Sim/ai1"]["offset"], -10)
        a.calibration_value = None
        self.wait(lambda: a.calibration_value is not None)  # reads the device by itself

        self.choose(2)
        a.start_acquisition()
        self.spin(0.5)
        a.close()
        with self.assertRaises(tk.TclError):
            self.root.winfo_exists()
        self.assertTrue(all(json.loads(p.read_text())["finished"] for p in self.dir.glob("measurement_*.json")))
        self.assertEqual(self.dialogs, [])

    def test_watch_only_writes_nothing(self):
        a = self.app
        self.choose(0)
        a.start_acquisition(False)
        self.spin(1)
        self.assertIn("NOT RECORDING", a.status_var.get())
        self.assertGreater(len(a.lines[0].get_xdata()), 100)
        a.stop_acquisition()
        self.wait(lambda: not a.running)
        self.assertEqual((a.status_var.get(), list(self.dir.iterdir()), self.dialogs), ("Stopped", [], []))
        a.close()

    def test_calibration_is_only_used_if_accepted(self):
        a, path, channel = self.app, self.dir / "old.json", OLD_PROFILE["channels"][0]["channel"]
        path.write_text(json.dumps(OLD_PROFILE))
        a.calibrations = {channel: {"scale": 3.0, "offset": 4.0}}
        for answer, scale in ((False, 200.0), (True, 3.0)):
            with mock.patch.object(app.filedialog, "askopenfilename", return_value=str(path)), \
                    mock.patch.object(app.messagebox, "askyesno", return_value=answer) as ask:
                a.load_profile()
            self.assertIn("calibration 3 and 4", ask.call_args[0][1])
            self.assertEqual(a.profile_entries[channel]["scale"], scale)
        a.close()

    def test_thermocouple_and_separate_graphs(self):
        a = self.app
        self.choose(0, 1, 2)
        self.assertEqual(len(a.figure.axes), 1)

        def edit(channel, sensor=None, **fields):
            a.profile_tree.selection_set(channel)
            self.root.update()
            if sensor:
                a.profile_sensor_var.set(sensor)
                a._sensor_chosen()
            for name, value in fields.items():
                getattr(a, f"profile_{name}_var").set(value)
            a.update_profile_entry()

        a.profile_entries["Sim/ai1"]["scale"] = 24390.0
        edit("Sim/ai0", "10k thermistor", graph="Temperatures")
        edit("Sim/ai1", "type K", graph="Temperatures", terminals="Sim/ai0")
        self.assertIn("Sim/ai0", a.profile_terminals_combo["values"])
        e = a.profile_entries["Sim/ai1"]
        self.assertEqual((e["scale"], e["units"], e["range"], e["terminals"]), (1.0, "\u00b0C", 0.05, "Sim/ai0"))
        a.apply_profile()
        self.assertEqual([x.get_title() for x in a.figure.axes], ["Temperatures", "Analog input"])
        self.assertEqual([a.figure.axes.index(line.axes) for line in a.lines], [0, 0, 1])
        self.assertEqual([x.get_ylabel() for x in a.figure.axes], ["\u00b0C", "V"])

        a.start_acquisition(False)
        self.spin(1)
        self.assertGreater(len(a.lines[2].get_xdata()), 100)
        a.stop_acquisition()
        self.wait(lambda: not a.running)
        self.assertEqual(self.dialogs, [])

        a.calibration_channel_var.set("Sim/ai1")
        a.complete_calibration()  # refused: a straight line would replace the type K curve
        edit("Sim/ai1", terminals="")
        self.assertEqual([d[0] for d in self.dialogs], ["Not a linear sensor", "Invalid mapping"])
        a.profile_entries["Sim/ai0"]["enabled"] = False
        a.start_acquisition(False)
        self.assertEqual((a.running, self.dialogs[-1][0]), (False, "Could not start"))
        a.close()

    def test_built_in_terminals(self):
        a, channel = self.app, "cDAQ1Mod6/ai0"
        self.choose(0)
        a.profile_entries[channel] = files.new_entry(channel)
        a._refresh_profile_tree()
        for name, offered in (("Sim/ai0", False), (channel, True)):
            a.profile_tree.selection_set(name)
            self.root.update()
            self.assertEqual("built-in" in a.profile_terminals_combo["values"], offered)
        a.profile_sensor_var.set("type N")  # only the module can convert it
        a._sensor_chosen()
        a.update_profile_entry()
        e = a.profile_entries[channel]
        self.assertEqual((e["sensor"], e["terminals"], e["units"], self.dialogs), ("type N", "built-in", "\u00b0C", []))
        a.calibration_channel_var.set(channel)
        a.notebook.select(a.calibration_tab)
        a._update_calibration_readout()
        self.assertIn("already reads", a.calibration_status_var.get())
        a.close()

    def test_add_channels_and_keep_defaults(self):
        a, path = self.app, self.dir / "p.json"
        self.assertEqual([a.notebook.tab(t, "text") for t in a.notebook.tabs()],
                         ["Monitor", "Discovery", "Configure", "Calibrate"])
        self.choose(0)
        a.profile_entries["Sim/ai0"]["label"] = "kept"
        a.channel_list.selection_set(3)
        a.add_profile_channels()  # adds ai3 and leaves ai0 as it was
        self.assertEqual([(c, e["label"]) for c, e in a.profile_entries.items()],
                         [("Sim/ai0", "kept"), ("Sim/ai3", "Sim/ai3")])
        self.assertEqual(a.profile_tree.selection(), ("Sim/ai3",))

        def buttons(widget):
            for child in widget.winfo_children():
                if child.winfo_class() == "TButton":
                    yield str(child.cget("text")), child
                yield from buttons(child)

        on_tab = dict(buttons(a.profile_tab))
        on_tab["Remove from Profile"].invoke()
        self.assertEqual(list(a.profile_entries), ["Sim/ai0"])
        on_tab["Add to Profile \u2192"].invoke()
        self.assertEqual(list(a.profile_entries), ["Sim/ai0", "Sim/ai3"])

        def defaults(rate, volts):
            for entry, value in ((a.rate_entry, rate), (a.range_entry, volts)):
                entry.delete(0, tk.END)
                entry.insert(0, value)

        defaults("250", "5")
        with mock.patch.object(app.filedialog, "asksaveasfilename", return_value=str(path)):
            a.save_profile()
        old = self.dir / "monitor_config.json"
        old.write_text(json.dumps({"format": "AMADAQ monitor configuration", "version": 1, "channels": ["Sim/ai7"],
                                   "sample_rate": 40, "input_range": {"minimum": -0.5, "maximum": 0.2}}))
        for source, expected in ((old, (["Sim/ai7"], 40, 0.5)), (path, (["Sim/ai0", "Sim/ai3"], 250, 5))):
            with mock.patch.object(app.filedialog, "askopenfilename", return_value=str(source)):
                a.load_profile()
            self.assertEqual((a.channels, a.sample_rate, a.default_range), expected)
            self.assertEqual((float(a.rate_entry.get()), float(a.range_entry.get())), expected[1:])
        self.assertEqual(self.dialogs, [])

        defaults("100", "2")  # Record uses what is typed, also without Apply
        a.start_acquisition(False)
        self.assertEqual((a.session.jobs[0].rate, a.session.jobs[0].inputs[0].range), (100, 2))
        a.stop_acquisition()
        self.wait(lambda: not a.running)
        defaults("fast", "2")
        a.start_acquisition(False)
        self.assertEqual((a.running, self.dialogs[-1][0]), (False, "Invalid settings"))
        a.close()

    def test_old_profile_and_mapping_edit(self):
        a, path = self.app, self.dir / "old.json"
        path.write_text(json.dumps(OLD_PROFILE))
        with mock.patch.object(app.filedialog, "askopenfilename", return_value=str(path)):
            a.load_profile()
        self.assertEqual(a.channels, ["cDAQ9189-1D391D8Mod5/ai5"])
        a.profile_tree.selection_set(a.channels[0])
        self.root.update()
        a.profile_rate_entry.insert(0, "100")
        a.profile_mode_var.set("diff")
        a.update_profile_entry()
        e = a.profile_entries[a.channels[0]]
        self.assertEqual((e["rate"], e["mode"], e["scale"], e["filter_window"]), (100.0, "diff", 200.0, 25))
        with mock.patch.object(app.filedialog, "asksaveasfilename", return_value=str(path)):
            a.save_profile()
        self.assertEqual(files.parse_profile(json.loads(path.read_text()))[1], [e])
        self.assertEqual(self.dialogs, [])
        a.close()


if __name__ == "__main__":
    unittest.main()
