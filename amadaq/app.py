"""The AMADAQ window: live monitor, device discovery, settings, profiles and calibration."""

from __future__ import annotations

import json
import logging
import os
import queue
import threading
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from . import files
from .devices import Input, device_for, find_all
from .devices.cdaq import CDaq
from .files import new_entry
from .session import Session, make_jobs

log = logging.getLogger("amadaq")
ROOT = Path(__file__).resolve().parents[1]
RECORDINGS = ROOT / "recordings"
CALIBRATION_FILE = ROOT / "calibrations.json"
OLD_CALIBRATION_FILE = ROOT / "python" / "calibrations.json"
DEFAULT_SAMPLE_RATE = 1000.0
DEFAULT_INPUT_RANGE = (-10.0, 10.0)
DISPLAY_SECONDS = 10.0


class App:
    def __init__(self, root: tk.Tk, simulated=False, folder=RECORDINGS):
        self.root, self.simulated, self.folder = root, simulated, Path(folder)
        self.root.title("AMADAQ")
        self.root.geometry("1250x780")
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.results: queue.Queue = queue.Queue()  # finished background work, handled in the window's thread
        self.session: Session | None = None
        self.busy = False  # a device is being searched, reserved or read
        self.exports = 0

        self.channels: list[str] = []
        self.sample_rate = DEFAULT_SAMPLE_RATE
        self.input_range = DEFAULT_INPUT_RANGE
        self.profile_name = "default"
        self.profile_entries: dict[str, dict] = {}
        self.calibrations = self._load_calibrations()
        self.available_channels: list[str] = []
        self.devices: dict[str, object] = {}
        self.lines = []
        self.calibration_points: list[tuple[float, float]] = []
        self.calibration_channel = ""
        self.calibration_value: float | None = None  # latest raw volts on that channel

        self._build_notebook()
        self._update_gui()
        self._update_calibration_readout()
        self.refresh_devices()

    @property
    def running(self):
        return self.session is not None

    def background(self, work, done):
        """Run work() off the window's thread, then done(result, error) in it."""
        def run():
            try:
                self.results.put((done, work(), None))
            except Exception as exc:
                log.exception("Background work failed")
                self.results.put((done, None, exc))
        threading.Thread(target=run, daemon=True).start()

    def device_work(self, work, done):
        """Like background(), but only one at a time and never during a recording."""
        if self.busy or self.running:
            return False

        def finished(result, error):
            self.busy = False
            done(result, error)
        self.busy = True
        self.background(work, finished)
        return True

    def _build_notebook(self):
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        self.monitor_tab = ttk.Frame(self.notebook, padding=8)
        self.discovery_tab = ttk.Frame(self.notebook, padding=8)
        self.config_tab = ttk.Frame(self.notebook, padding=8)
        self.profile_tab = ttk.Frame(self.notebook, padding=8)
        self.calibration_tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(self.monitor_tab, text="Monitor")
        self.notebook.add(self.discovery_tab, text="Discovery")
        self.notebook.add(self.config_tab, text="Configure")
        self.notebook.add(self.profile_tab, text="Profiles")
        self.notebook.add(self.calibration_tab, text="Calibrate")

        self._build_monitor_tab()
        self._build_discovery_tab()
        self._build_config_tab()
        self._build_profile_tab()
        self._build_calibration_tab()

    def _build_monitor_tab(self):
        controls = ttk.Frame(self.monitor_tab)
        controls.pack(fill=tk.X, pady=(0, 8))

        self.start_button = ttk.Button(
            controls, text="Record", command=self.start_acquisition
        )
        self.start_button.pack(side=tk.LEFT, padx=(0, 5))
        self.watch_button = ttk.Button(
            controls, text="Watch only", command=lambda: self.start_acquisition(False)
        )
        self.watch_button.pack(side=tk.LEFT, padx=(0, 5))

        self.stop_button = ttk.Button(
            controls, text="Stop", command=self.stop_acquisition, state=tk.DISABLED
        )
        self.stop_button.pack(side=tk.LEFT, padx=(0, 15))

        self.csv_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(controls, text="Also save CSV", variable=self.csv_var).pack(
            side=tk.LEFT, padx=(0, 15)
        )
        self.status_var = tk.StringVar(value="Stopped")
        ttk.Label(controls, textvariable=self.status_var).pack(side=tk.LEFT)

        self.config_summary_var = tk.StringVar()
        ttk.Label(
            self.monitor_tab, textvariable=self.config_summary_var, anchor=tk.W
        ).pack(fill=tk.X, pady=(0, 6))
        self._update_config_summary()

        self.values_frame = ttk.LabelFrame(
            self.monitor_tab, text="Current values", padding=8
        )
        self.values_frame.pack(fill=tk.X, pady=(0, 8))
        self.value_vars: list[tk.StringVar] = []

        self.figure = Figure(figsize=(9, 5), layout="constrained")
        self.canvas = FigureCanvasTkAgg(self.figure, master=self.monitor_tab)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        self._reset_plot()

    def _build_discovery_tab(self):
        controls = ttk.Frame(self.discovery_tab)
        controls.pack(fill=tk.X, pady=(0, 8))

        ttk.Button(
            controls, text="Discover / Refresh", command=self.refresh_devices
        ).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Label(controls, text="IP or hostname:").pack(side=tk.LEFT, padx=(15, 5))
        self.ip_entry = ttk.Entry(controls, width=20)
        self.ip_entry.pack(side=tk.LEFT, padx=(0, 5))
        ttk.Button(controls, text="Add", command=self.add_device).pack(
            side=tk.LEFT, padx=(0, 5)
        )
        ttk.Button(controls, text="Add and Reserve", command=self.add_and_reserve).pack(
            side=tk.LEFT, padx=(0, 5)
        )
        ttk.Button(
            controls, text="Reserve Selected", command=self.reserve_selected
        ).pack(side=tk.LEFT, padx=(15, 5))
        ttk.Button(
            controls, text="Unreserve Selected", command=self.unreserve_selected
        ).pack(side=tk.LEFT)

        self.discovery_status_var = tk.StringVar(value="")
        ttk.Label(
            self.discovery_tab, textvariable=self.discovery_status_var, anchor=tk.W
        ).pack(fill=tk.X, pady=(0, 6))

        columns = ("name", "product", "serial", "ip", "parent", "slot")
        self.device_tree = ttk.Treeview(
            self.discovery_tab, columns=columns, show="headings", height=15
        )
        headings = {
            "name": "Device",
            "product": "Product",
            "serial": "Serial",
            "ip": "IP address",
            "parent": "Chassis",
            "slot": "Slot",
        }
        widths = {
            "name": 150,
            "product": 180,
            "serial": 100,
            "ip": 140,
            "parent": 120,
            "slot": 60,
        }
        for column in columns:
            self.device_tree.heading(column, text=headings[column])
            self.device_tree.column(column, width=widths[column], anchor=tk.W)
        self.device_tree.pack(fill=tk.BOTH, expand=True)
        self.device_tree.bind("<<TreeviewSelect>>", self._device_selected)

        ttk.Label(
            self.discovery_tab,
            text="An Ethernet cDAQ that this computer has used before is reserved automatically. "
            "A new one has to be added once, by its IP address.",
            wraplength=900,
        ).pack(fill=tk.X, pady=(8, 0))

    def _build_config_tab(self):
        top = ttk.Frame(self.config_tab)
        top.pack(fill=tk.X, pady=(0, 8))
        ttk.Button(top, text="Refresh Channels", command=self.refresh_devices).pack(
            side=tk.LEFT, padx=(0, 8)
        )
        ttk.Label(top, text="Select analog input channels below, then apply.").pack(
            side=tk.LEFT
        )
        ttk.Button(top, text="Save JSON", command=self.save_config).pack(
            side=tk.RIGHT, padx=(5, 0)
        )
        ttk.Button(top, text="Load JSON", command=self.load_config).pack(
            side=tk.RIGHT
        )

        body = ttk.Frame(self.config_tab)
        body.pack(fill=tk.BOTH, expand=True)

        self.channel_list = tk.Listbox(
            body, selectmode=tk.EXTENDED, exportselection=False, height=16
        )
        self.channel_list.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        channel_scroll = ttk.Scrollbar(
            body, orient=tk.VERTICAL, command=self.channel_list.yview
        )
        channel_scroll.pack(side=tk.LEFT, fill=tk.Y)
        self.channel_list.configure(yscrollcommand=channel_scroll.set)

        settings = ttk.LabelFrame(body, text="Acquisition settings", padding=12)
        settings.pack(side=tk.LEFT, fill=tk.Y, padx=(12, 0), anchor=tk.N)

        ttk.Label(settings, text="Sample rate (scans per second)").grid(
            row=0, column=0, sticky=tk.W, pady=(0, 4)
        )
        self.rate_entry = ttk.Entry(settings, width=15)
        self.rate_entry.insert(0, str(DEFAULT_SAMPLE_RATE))
        self.rate_entry.grid(row=1, column=0, sticky=tk.W, pady=(0, 12))

        ttk.Label(settings, text="Minimum voltage").grid(
            row=2, column=0, sticky=tk.W, pady=(0, 4)
        )
        self.min_entry = ttk.Entry(settings, width=15)
        self.min_entry.insert(0, str(DEFAULT_INPUT_RANGE[0]))
        self.min_entry.grid(row=3, column=0, sticky=tk.W, pady=(0, 12))

        ttk.Label(settings, text="Maximum voltage").grid(
            row=4, column=0, sticky=tk.W, pady=(0, 4)
        )
        self.max_entry = ttk.Entry(settings, width=15)
        self.max_entry.insert(0, str(DEFAULT_INPUT_RANGE[1]))
        self.max_entry.grid(row=5, column=0, sticky=tk.W, pady=(0, 12))

        ttk.Button(
            settings, text="Apply to Monitor", command=self.apply_configuration
        ).grid(row=6, column=0, sticky=tk.W, pady=(8, 0))
        self.config_status_var = tk.StringVar(value="")
        ttk.Label(
            settings, textvariable=self.config_status_var, wraplength=220
        ).grid(row=7, column=0, sticky=tk.W, pady=(12, 0))

    def _build_profile_tab(self):
        top = ttk.Frame(self.profile_tab)
        top.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(top, text="Profile name:").pack(side=tk.LEFT)
        self.profile_name_entry = ttk.Entry(top, width=24)
        self.profile_name_entry.insert(0, self.profile_name)
        self.profile_name_entry.pack(side=tk.LEFT, padx=(5, 15))
        ttk.Button(top, text="Save Profile JSON", command=self.save_profile).pack(
            side=tk.RIGHT, padx=(5, 0)
        )
        ttk.Button(top, text="Load Profile JSON", command=self.load_profile).pack(
            side=tk.RIGHT
        )
        ttk.Button(
            top, text="Apply Profile to Monitor", command=self.apply_profile
        ).pack(side=tk.RIGHT, padx=(0, 8))

        body = ttk.Frame(self.profile_tab)
        body.pack(fill=tk.BOTH, expand=True)

        available = ttk.LabelFrame(body, text="Available analog channels", padding=8)
        available.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.profile_channel_list = tk.Listbox(
            available, selectmode=tk.EXTENDED, exportselection=False
        )
        self.profile_channel_list.pack(fill=tk.BOTH, expand=True)
        ttk.Button(
            available, text="Add Selected to Profile", command=self.add_profile_channels
        ).pack(fill=tk.X, pady=(8, 0))

        middle = ttk.Frame(body, padding=(10, 0))
        middle.pack(side=tk.LEFT, fill=tk.Y)
        ttk.Button(middle, text="Remove Selected", command=self.remove_profile_entry).pack(
            pady=(8, 0)
        )

        configured = ttk.LabelFrame(body, text="Profile channel mappings", padding=8)
        configured.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        columns = (
            "enabled",
            "channel",
            "label",
            "scale",
            "offset",
            "units",
            "filter",
            "window",
            "rate",
            "range",
            "mode",
            "sensor",
            "terminals",
            "graph",
        )
        self.profile_tree = ttk.Treeview(
            configured, columns=columns, show="headings", height=10
        )
        headings = {
            "enabled": "Use",
            "channel": "DAQ channel",
            "label": "Meaningful name",
            "scale": "Scale",
            "offset": "Offset",
            "units": "Units",
            "filter": "Filter",
            "window": "Window",
            "rate": "Rate",
            "range": "Range \u00b1V",
            "mode": "Mode",
            "sensor": "Sensor",
            "terminals": "Terminals \u00b0C",
            "graph": "Graph",
        }
        widths = {
            "enabled": 45,
            "channel": 135,
            "label": 135,
            "scale": 65,
            "offset": 65,
            "units": 65,
            "filter": 85,
            "window": 55,
            "rate": 60,
            "range": 65,
            "mode": 50,
            "sensor": 95,
            "terminals": 85,
            "graph": 90,
        }
        for column in columns:
            self.profile_tree.heading(column, text=headings[column])
            self.profile_tree.column(column, width=widths[column], anchor=tk.W)
        self.profile_tree.configure(displaycolumns=(
            "enabled", "channel", "label", "sensor", "terminals", "graph", "scale", "offset", "units",
            "rate", "range", "mode", "filter", "window"))
        self.profile_tree.pack(fill=tk.BOTH, expand=True)
        across = ttk.Scrollbar(configured, orient=tk.HORIZONTAL, command=self.profile_tree.xview)
        across.pack(fill=tk.X)
        self.profile_tree.configure(xscrollcommand=across.set)
        self.profile_tree.bind("<<TreeviewSelect>>", self._profile_entry_selected)

        editor = ttk.LabelFrame(configured, text="Edit selected mapping", padding=8)
        editor.pack(fill=tk.X, pady=(8, 0))
        self.profile_enabled_var = tk.BooleanVar(value=True)
        self.profile_label_entry = ttk.Entry(editor, width=15)
        self.profile_scale_entry = ttk.Entry(editor, width=8)
        self.profile_offset_entry = ttk.Entry(editor, width=8)
        self.profile_units_entry = ttk.Entry(editor, width=8)
        self.profile_filter_enabled_var = tk.BooleanVar(value=False)
        self.profile_filter_window_entry = ttk.Entry(editor, width=8)
        ttk.Checkbutton(
            editor, text="Use", variable=self.profile_enabled_var
        ).grid(row=0, column=0, padx=(0, 8))
        for column, text, entry in (
            (1, "Name", self.profile_label_entry),
            (2, "Scale", self.profile_scale_entry),
            (3, "Offset", self.profile_offset_entry),
            (4, "Units", self.profile_units_entry),
            (6, "Filter window", self.profile_filter_window_entry),
        ):
            ttk.Label(editor, text=text).grid(row=0, column=column, padx=3)
            entry.grid(row=1, column=column, padx=3)
        ttk.Checkbutton(
            editor,
            text="Moving average",
            variable=self.profile_filter_enabled_var,
        ).grid(row=0, column=5, padx=3)
        self.profile_rate_entry = ttk.Entry(editor, width=8)
        self.profile_range_entry = ttk.Entry(editor, width=8)
        self.profile_mode_var = tk.StringVar(value="auto")
        for column, text, widget in (
            (1, "Rate (blank = default)", self.profile_rate_entry),
            (3, "Range \u00b1V", self.profile_range_entry),
            (4, "Mode", ttk.Combobox(editor, textvariable=self.profile_mode_var, values=files.MODES,
                                     state="readonly", width=6)),
        ):
            ttk.Label(editor, text=text).grid(row=2, column=column, padx=3, pady=(6, 0))
            widget.grid(row=3, column=column, padx=3)
        self.profile_sensor_var = tk.StringVar(value="linear")
        self.profile_terminals_var = tk.StringVar()
        self.profile_graph_var = tk.StringVar()
        sensor = ttk.Combobox(editor, textvariable=self.profile_sensor_var, values=files.SENSORS,
                              state="readonly", width=13)
        sensor.bind("<<ComboboxSelected>>", self._sensor_chosen)
        self.profile_terminals_combo = ttk.Combobox(editor, textvariable=self.profile_terminals_var, width=22)
        self.profile_graph_combo = ttk.Combobox(editor, textvariable=self.profile_graph_var, width=16)
        for column, span, text, widget in (
            (1, 1, "Sensor", sensor),
            (2, 2, "Terminals: \u00b0C or channel", self.profile_terminals_combo),
            (4, 2, "Graph (blank = main)", self.profile_graph_combo),
        ):
            ttk.Label(editor, text=text).grid(row=4, column=column, columnspan=span, padx=3, pady=(6, 0))
            widget.grid(row=5, column=column, columnspan=span, padx=3)
        ttk.Button(
            editor, text="Update Mapping", command=self.update_profile_entry
        ).grid(row=1, column=5, padx=(8, 0))

        self.profile_status_var = tk.StringVar(value="")
        ttk.Label(
            self.profile_tab,
            textvariable=self.profile_status_var,
            anchor=tk.W,
            wraplength=950,
        ).pack(fill=tk.X, pady=(8, 0))

    def _build_calibration_tab(self):
        controls = ttk.Frame(self.calibration_tab)
        controls.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(controls, text="Channel:").pack(side=tk.LEFT)
        self.calibration_channel_var = tk.StringVar()
        self.calibration_channel_combo = ttk.Combobox(
            controls,
            textvariable=self.calibration_channel_var,
            state="readonly",
            width=24,
        )
        self.calibration_channel_combo.pack(side=tk.LEFT, padx=(5, 15))
        self.calibration_channel_combo.bind(
            "<<ComboboxSelected>>", self._calibration_channel_changed
        )

        ttk.Label(controls, text="Current raw voltage:").pack(side=tk.LEFT)
        self.calibration_raw_var = tk.StringVar(value="---")
        ttk.Label(controls, textvariable=self.calibration_raw_var, width=14).pack(
            side=tk.LEFT, padx=(5, 15)
        )
        ttk.Label(controls, text="Measured value:").pack(side=tk.LEFT)
        self.calibration_measured_entry = ttk.Entry(controls, width=12)
        self.calibration_measured_entry.pack(side=tk.LEFT, padx=(5, 5))
        ttk.Button(controls, text="Capture", command=self.capture_calibration_point).pack(
            side=tk.LEFT, padx=(0, 5)
        )
        ttk.Button(
            controls, text="Complete Calibration", command=self.complete_calibration
        ).pack(side=tk.LEFT, padx=(10, 5))
        ttk.Button(controls, text="Clear Points", command=self.clear_calibration).pack(
            side=tk.LEFT
        )

        self.calibration_status_var = tk.StringVar(value="")
        ttk.Label(
            self.calibration_tab,
            textvariable=self.calibration_status_var,
            anchor=tk.W,
        ).pack(fill=tk.X, pady=(0, 6))

        body = ttk.Frame(self.calibration_tab)
        body.pack(fill=tk.BOTH, expand=True)

        points_frame = ttk.LabelFrame(body, text="Captured calibration points", padding=8)
        points_frame.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 8))
        self.calibration_tree = ttk.Treeview(
            points_frame,
            columns=("point", "raw", "measured"),
            show="headings",
            height=20,
        )
        for column, heading, width in (
            ("point", "#", 45),
            ("raw", "Raw voltage", 110),
            ("measured", "Measured", 110),
        ):
            self.calibration_tree.heading(column, text=heading)
            self.calibration_tree.column(column, width=width, anchor=tk.W)
        self.calibration_tree.pack(fill=tk.Y, expand=True)

        plot_frame = ttk.LabelFrame(body, text="Calibration regression", padding=8)
        plot_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.calibration_figure = Figure(figsize=(7, 5))
        self.calibration_axes = self.calibration_figure.add_subplot()
        self.calibration_figure.subplots_adjust(
            bottom=0.12, left=0.11, right=0.97, top=0.92
        )
        self.calibration_canvas = FigureCanvasTkAgg(
            self.calibration_figure, master=plot_frame
        )
        self.calibration_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        self._reset_calibration_plot()

    def refresh_devices(self):
        if self.device_work(lambda: find_all(self.simulated), self._show_devices):
            self.discovery_status_var.set("Looking for devices. Reserving a cDAQ can take 15 seconds...")

    def _show_devices(self, result, error):
        if error:
            self.discovery_status_var.set(f"Could not look for devices: {error}")
            return
        found, problems = result
        self.devices = {device.name: device for device in found}
        self.device_tree.delete(*self.device_tree.get_children())
        for d in found:
            self.device_tree.insert(
                "", tk.END, values=(d.name, d.model, d.serial, d.address, d.chassis, d.slot)
            )
        self._refresh_channel_list(found)
        self._refresh_profile_channels()
        self._refresh_profile_tree()
        self._refresh_calibration_channels()
        self.discovery_status_var.set("   |   ".join([f"Found {len(found)} device(s)."] + problems))

    def _refresh_channel_list(self, devices):
        self.available_channels = [channel for device in devices for channel in device.channels]
        # keep chosen channels visible while their device is disconnected
        self.available_channels += [c for c in self.channels if c not in self.available_channels]
        self.channel_list.delete(0, tk.END)
        for index, channel in enumerate(self.available_channels):
            self.channel_list.insert(tk.END, channel)
            if channel in self.channels:
                self.channel_list.selection_set(index)

    def _refresh_profile_channels(self):
        self.profile_channel_list.delete(0, tk.END)
        for channel in self.available_channels:
            self.profile_channel_list.insert(tk.END, channel)

    def _refresh_calibration_channels(self):
        channels = list(self.available_channels)
        for channel in self.profile_entries:
            if channel not in channels:
                channels.append(channel)
        self.calibration_channel_combo["values"] = channels
        current = self.calibration_channel_var.get()
        if current not in channels:
            current = channels[0] if channels else ""
            self.calibration_channel_var.set(current)
        if current != self.calibration_channel:
            self._calibration_channel_changed()

    def _refresh_profile_tree(self):
        for item in self.profile_tree.get_children():
            self.profile_tree.delete(item)
        for channel, entry in self.profile_entries.items():
            self.profile_tree.insert(
                "",
                tk.END,
                iid=channel,
                values=(
                    "yes" if entry.get("enabled", True) else "no",
                    channel,
                    entry.get("label", channel),
                    entry.get("scale", 1.0),
                    entry.get("offset", 0.0),
                    entry.get("units", ""),
                    "moving average" if entry.get("filter_enabled", False) else "off",
                    entry.get("filter_window", 10),
                    entry["rate"] or "default",
                    entry["range"] or "default",
                    entry["mode"],
                    entry["sensor"],
                    entry["terminals"] if entry["sensor"] in files.THERMOCOUPLES else "",
                    entry["graph"] or "main",
                ),
            )

    def add_profile_channels(self):
        selected = self.profile_channel_list.curselection()
        if not selected:
            messagebox.showwarning(
                "No channels selected", "Select one or more channels to add."
            )
            return
        for index in selected:
            channel = self.profile_channel_list.get(index)
            if channel not in self.profile_entries:
                self.profile_entries[channel] = self._calibrated_entry(channel)
        self._refresh_profile_tree()
        self.profile_status_var.set("Added selected channels to the profile.")

    def remove_profile_entry(self):
        selected = self.profile_tree.selection()
        if not selected:
            messagebox.showwarning(
                "No mapping selected", "Select a profile mapping to remove."
            )
            return
        for item in selected:
            self.profile_entries.pop(item, None)
        self._refresh_profile_tree()
        self.profile_status_var.set("Removed selected mapping(s) from the profile.")

    def _profile_entry_selected(self, _event=None):
        selected = self.profile_tree.selection()
        if not selected:
            return
        entry = self.profile_entries[selected[0]]
        self.profile_enabled_var.set(bool(entry.get("enabled", True)))
        self.profile_label_entry.delete(0, tk.END)
        self.profile_label_entry.insert(0, entry.get("label", selected[0]))
        self.profile_scale_entry.delete(0, tk.END)
        self.profile_scale_entry.insert(0, str(entry.get("scale", 1.0)))
        self.profile_offset_entry.delete(0, tk.END)
        self.profile_offset_entry.insert(0, str(entry.get("offset", 0.0)))
        self.profile_units_entry.delete(0, tk.END)
        self.profile_units_entry.insert(0, entry.get("units", ""))
        self.profile_filter_enabled_var.set(bool(entry.get("filter_enabled", False)))
        self.profile_filter_window_entry.delete(0, tk.END)
        self.profile_filter_window_entry.insert(0, str(entry.get("filter_window", 10)))
        for widget, key in ((self.profile_rate_entry, "rate"), (self.profile_range_entry, "range")):
            widget.delete(0, tk.END)
            widget.insert(0, "" if entry[key] is None else f"{entry[key]:g}")
        self.profile_mode_var.set(entry["mode"])
        self.profile_sensor_var.set(entry["sensor"])
        at = entry["terminals"]
        self.profile_terminals_var.set(at if isinstance(at, str) else f"{at:g}")
        self.profile_graph_var.set(entry["graph"])
        others = [e for e in self.profile_entries.values() if e is not entry]
        self.profile_terminals_combo["values"] = [
            e["channel"] for e in others if e["sensor"] == "10k thermistor" or e["units"] in ("\u00b0C", "C", "degC")]
        self.profile_graph_combo["values"] = sorted({e["graph"] for e in self.profile_entries.values()} - {""})

    def _sensor_chosen(self, _event=None):
        """A sensor has its own curve, so a scale meant for plain volts would give nonsense."""
        sensor = self.profile_sensor_var.get()
        units = {"linear": "V"}.get(sensor, "\u00b0C")
        for widget, text in ((self.profile_scale_entry, "1"), (self.profile_offset_entry, "0"),
                             (self.profile_units_entry, units),
                             (self.profile_range_entry, "0.05" if sensor in files.THERMOCOUPLES else "")):
            widget.delete(0, tk.END)
            widget.insert(0, text)
        if not self.profile_terminals_var.get().strip():
            self.profile_terminals_var.set("25")
        self.profile_status_var.set("Scale, offset, units and range were reset for this sensor. " + (
            "Enter the temperature at the terminals, or the channel that measures it, then Update Mapping."
            if sensor in files.THERMOCOUPLES else "Check them, then Update Mapping."))

    def update_profile_entry(self):
        selected = self.profile_tree.selection()
        if not selected:
            messagebox.showwarning(
                "No mapping selected", "Select a profile mapping to edit."
            )
            return
        channel = selected[0]
        try:
            entry = files.check_entry({
                "channel": channel,
                "label": self.profile_label_entry.get(),
                "scale": self.profile_scale_entry.get(),
                "offset": self.profile_offset_entry.get(),
                "units": self.profile_units_entry.get(),
                "enabled": self.profile_enabled_var.get(),
                "filter_enabled": self.profile_filter_enabled_var.get(),
                "filter_window": self.profile_filter_window_entry.get(),
                "rate": self.profile_rate_entry.get().strip(),
                "range": self.profile_range_entry.get().strip(),
                "mode": self.profile_mode_var.get(),
                "sensor": self.profile_sensor_var.get(),
                "terminals": self.profile_terminals_var.get(),
                "graph": self.profile_graph_var.get(),
            })
        except ValueError as exc:
            messagebox.showwarning("Invalid mapping", str(exc))
            return
        self.profile_entries[channel] = entry
        self._refresh_profile_tree()
        self.profile_tree.selection_set(channel)
        self.profile_status_var.set(f"Updated mapping for {channel}.")

    def _active_profile_entries(self):
        return [
            entry for entry in self.profile_entries.values()
            if entry.get("enabled", True)
        ]

    def _apply_profile_to_monitor(self):
        active = self._active_profile_entries()
        if not active:
            messagebox.showwarning(
                "No active channels", "Enable at least one profile mapping first."
            )
            return False
        self.channels = [entry["channel"] for entry in active]
        self._reset_plot()
        self._update_config_summary()
        return True

    @staticmethod
    def _load_calibrations():
        for path in (CALIBRATION_FILE, OLD_CALIBRATION_FILE):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                return data if isinstance(data, dict) else {}
            except FileNotFoundError:
                continue
            except (OSError, ValueError):
                log.exception("Could not read %s", path)
        return {}

    def _calibrated_entry(self, channel):
        entry = new_entry(channel)
        self._apply_calibration(entry)
        return entry

    def _apply_calibration(self, entry):
        saved = self.calibrations.get(entry["channel"], {})
        try:
            entry["scale"], entry["offset"] = float(saved["scale"]), float(saved["offset"])
        except (KeyError, TypeError, ValueError):
            pass

    def _offer_saved_calibrations(self):
        """Ask before a saved calibration replaces what the profile says."""
        changed = []
        for entry in self.profile_entries.values():
            new = self._calibrated_entry(entry["channel"])
            if entry["sensor"] == "linear" and entry["channel"] in self.calibrations and (
                    (new["scale"], new["offset"]) != (entry["scale"], entry["offset"])):
                changed.append((entry, new))
        lines = [
            f"{e['label']} ({e['channel']}): profile {e['scale']:g} and {e['offset']:g}, "
            f"calibration {new['scale']:g} and {new['offset']:g}" for e, new in changed
        ]
        if changed and messagebox.askyesno(
                "Use the saved calibration?",
                "Scale and offset differ between this profile and your saved calibration:\n\n"
                + "\n".join(lines) + "\n\nYes uses the calibration. No keeps the profile's values."):
            for entry, _new in changed:
                self._apply_calibration(entry)

    def _calibration_channel_changed(self, _event=None):
        channel = self.calibration_channel_var.get()
        if not channel:
            self.calibration_channel = ""
            self.calibration_raw_var.set("---")
            self.calibration_value = None
            return
        if channel != self.calibration_channel:
            self.calibration_channel = channel
            self.calibration_points = []
            self._refresh_calibration_points()
            self._reset_calibration_plot()
            self.calibration_value = None
            self.calibration_raw_var.set("---")

    def _update_calibration_readout(self):
        """Keep the raw voltage fresh while the Calibrate tab is open."""
        self.root.after(500, self._update_calibration_readout)
        channel = self.calibration_channel_var.get()
        if not channel or self.notebook.select() != str(self.calibration_tab):
            return
        if self.running:
            value = self._live_volts(channel)
            self._show_raw(channel, value, None if value is not None else "This channel isn't being recorded.")
        else:
            self._read_channel(channel, lambda value, error: self._show_raw(channel, value, error))

    def _read_channel(self, channel, done):
        entry = self.profile_entries.get(channel, new_entry(channel))
        one = Input(channel, entry["range"] or self._volts(), entry["mode"])
        return self.device_work(
            lambda: device_for(channel).read([one])[0], lambda value, error: done(value, error)
        )

    def _live_volts(self, channel):
        for job in self.session.jobs:
            for index, entry in enumerate(job.entries):
                if entry["channel"] == channel and job.live is not None and job.live.raw is not None:
                    return float(job.live.raw[index]) if job.status == "Running" else None
        return None

    def _show_raw(self, channel, value, problem):
        if channel != self.calibration_channel_var.get():
            return
        self.calibration_value = value
        self.calibration_raw_var.set("unavailable" if value is None else f"{value:.6g} V")
        if problem:
            self.calibration_status_var.set(f"Readout: {problem}")

    def capture_calibration_point(self):
        channel = self.calibration_channel_var.get()
        if not channel:
            messagebox.showwarning("No channel", "Select a channel first.")
            return
        try:
            measured = float(self.calibration_measured_entry.get())
        except ValueError:
            messagebox.showwarning("Invalid measured value", "Enter a numeric measured value.")
            return

        raw_value = self.calibration_value
        if raw_value is None:
            messagebox.showwarning("No reading", "Wait until the current raw voltage shows a value.")
            return

        self.calibration_points.append((raw_value, measured))
        self._refresh_calibration_points()
        self._plot_calibration()
        self.calibration_status_var.set(
            f"Captured raw {raw_value:.6g} V = measured {measured:.6g}."
        )

    def _refresh_calibration_points(self):
        for item in self.calibration_tree.get_children():
            self.calibration_tree.delete(item)
        for index, (raw_value, measured) in enumerate(self.calibration_points, 1):
            self.calibration_tree.insert(
                "", tk.END, values=(index, f"{raw_value:.8g}", f"{measured:.8g}")
            )

    def _reset_calibration_plot(self):
        self.calibration_axes.clear()
        self.calibration_axes.set_title("Measured value vs. raw voltage")
        self.calibration_axes.set_xlabel("Raw voltage (V)")
        self.calibration_axes.set_ylabel("Measured value")
        self.calibration_axes.grid(True)
        self.calibration_canvas.draw_idle()

    def _plot_calibration(self):
        self._reset_calibration_plot()
        if not self.calibration_points:
            return
        raw_values = np.array([point[0] for point in self.calibration_points])
        measured_values = np.array([point[1] for point in self.calibration_points])
        self.calibration_axes.scatter(raw_values, measured_values, label="Captured")
        if len(self.calibration_points) >= 2 and len(np.unique(raw_values)) >= 2:
            slope, offset = np.polyfit(raw_values, measured_values, 1)
            line_x = np.linspace(raw_values.min(), raw_values.max(), 100)
            self.calibration_axes.plot(
                line_x,
                slope * line_x + offset,
                label=f"Fit: y = {slope:.6g}x + {offset:.6g}",
            )
            self.calibration_axes.legend(loc="best")
        self.calibration_canvas.draw_idle()

    def clear_calibration(self):
        self.calibration_points = []
        self._refresh_calibration_points()
        self._reset_calibration_plot()
        self.calibration_status_var.set("Calibration points cleared.")

    def complete_calibration(self):
        if self.running:
            messagebox.showwarning(
                "Acquisition running", "Stop recording before completing calibration."
            )
            return
        channel = self.calibration_channel_var.get()
        if self.profile_entries.get(channel, new_entry(channel))["sensor"] != "linear":
            messagebox.showwarning(
                "Not a linear sensor", "This channel is set to a temperature sensor, which has its own curve. "
                "To calibrate it as a straight line, set its Sensor to linear on the Profiles tab first."
            )
            return
        if len(self.calibration_points) < 2:
            messagebox.showwarning(
                "Not enough points", "Capture at least two calibration points."
            )
            return
        raw_values = np.array([point[0] for point in self.calibration_points])
        measured_values = np.array([point[1] for point in self.calibration_points])
        if len(np.unique(raw_values)) < 2:
            messagebox.showwarning(
                "Insufficient range", "Calibration points must have different raw values."
            )
            return

        slope, offset = np.polyfit(raw_values, measured_values, 1)
        self.calibrations[channel] = {
            "scale": float(slope),
            "offset": float(offset),
            "updated": datetime.now().isoformat(timespec="seconds"),
        }
        self.profile_entries.setdefault(channel, self._calibrated_entry(channel))
        self.profile_entries[channel].update(
            {"scale": float(slope), "offset": float(offset), "enabled": True}
        )
        try:
            with CALIBRATION_FILE.open("w", encoding="utf-8") as file:
                json.dump(self.calibrations, file, indent=2)
                file.write("\n")
        except OSError as exc:
            messagebox.showerror("Could not save calibration", str(exc))
            return

        self._refresh_profile_tree()
        self._apply_profile_to_monitor()
        self.calibration_status_var.set(
            f"Saved {channel}: adjusted = {slope:.8g} * raw + {offset:.8g}."
        )

    def _device_selected(self, _event=None):
        selection = self.device_tree.selection()
        if not selection:
            return
        values = self.device_tree.item(selection[0], "values")
        if values:
            self.discovery_status_var.set(f"Selected {values[0]} ({values[1]}).")

    def add_device(self):
        self._add_network_device(False)

    def add_and_reserve(self):
        self._add_network_device(True)

    def _add_network_device(self, reserve: bool):
        address = self.ip_entry.get().strip()
        if not address:
            messagebox.showwarning("Missing address", "Enter the cDAQ's IP address.")
            return
        self._cdaq_work(f"Adding {address}...", lambda: CDaq.add(address, reserve))

    def _cdaq_work(self, text, work):
        def done(_result, error):
            if error:
                self.discovery_status_var.set("")
                messagebox.showerror("cDAQ", str(error))
            else:
                self.refresh_devices()
        if self.device_work(work, done):
            self.discovery_status_var.set(text)
        else:
            messagebox.showwarning("Busy", "Stop recording, or wait for the current search to finish.")

    def _selected_chassis(self):
        """An Ethernet chassis is reserved as a whole, so a module's row stands for its chassis."""
        selection = self.device_tree.selection()
        if not selection:
            messagebox.showwarning("No device selected", "Select a device first.")
            return None
        found = self.devices[str(self.device_tree.item(selection[0], "values")[0])]
        return found.chassis or found.name

    def reserve_selected(self):
        if name := self._selected_chassis():
            self._cdaq_work(f"Reserving {name}...", lambda: CDaq.reserve(name))

    def unreserve_selected(self):
        """Doesn't search again afterwards, because that would reserve the chassis again."""
        name = self._selected_chassis()
        if name and self.device_work(lambda: CDaq.unreserve(name), lambda _r, error: self.discovery_status_var.set(
                f"Could not unreserve {name}: {error}" if error else f"Unreserved {name}.")):
            self.discovery_status_var.set(f"Unreserving {name}...")

    def apply_configuration(self):
        selected = self.channel_list.curselection()
        channels = [self.channel_list.get(index) for index in selected]
        if not channels:
            messagebox.showwarning(
                "No channels selected", "Select at least one analog input channel."
            )
            return
        try:
            rate = float(self.rate_entry.get())
            minimum = float(self.min_entry.get())
            maximum = float(self.max_entry.get())
            if rate <= 0 or minimum >= maximum:
                raise ValueError
        except ValueError:
            messagebox.showwarning(
                "Invalid settings",
                "Use a positive sample rate and minimum voltage below maximum voltage.",
            )
            return

        if self.running:
            messagebox.showwarning("Acquisition running", "Stop acquisition first.")
            return

        self.sample_rate = rate
        self.input_range = (minimum, maximum)
        for channel in list(self.profile_entries):
            self.profile_entries[channel]["enabled"] = channel in channels
        for channel in channels:
            self.profile_entries.setdefault(
                channel, self._calibrated_entry(channel)
            )
            self.profile_entries[channel]["enabled"] = True
        self._refresh_profile_tree()
        self._apply_profile_to_monitor()
        self.config_status_var.set(
            f"Applied {len(channels)} channel(s) and settings to Monitor."
        )

    def apply_profile(self):
        if self.running:
            messagebox.showwarning("Acquisition running", "Stop acquisition first.")
            return
        if self._apply_profile_to_monitor():
            self.profile_status_var.set(
                f"Applied profile '{self.profile_name}' to Monitor."
            )

    def save_profile(self):
        path = filedialog.asksaveasfilename(
            title="Save measurement profile",
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            initialfile=f"{self.profile_name or 'measurement_profile'}.json",
        )
        if not path:
            return
        name = self.profile_name_entry.get().strip() or "measurement_profile"
        mappings = list(self.profile_entries.values())
        if not mappings:
            messagebox.showwarning("Empty profile", "Add at least one channel mapping first.")
            return
        configuration = files.profile(name, mappings)
        try:
            with open(path, "w", encoding="utf-8") as file:
                json.dump(configuration, file, indent=2)
                file.write("\n")
            self.profile_name = name
            self.profile_name_entry.delete(0, tk.END)
            self.profile_name_entry.insert(0, name)
            self.profile_status_var.set(f"Saved profile: {path}")
        except OSError as exc:
            messagebox.showerror("Could not save profile", str(exc))

    def load_profile(self):
        if self.running:
            messagebox.showwarning(
                "Acquisition running", "Stop acquisition before loading a profile."
            )
            return
        path = filedialog.askopenfilename(
            title="Load measurement profile",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as file:
                configuration = json.load(file)
            name, entries = files.parse_profile(configuration)
        except (OSError, json.JSONDecodeError, ValueError, TypeError) as exc:
            messagebox.showerror("Invalid measurement profile", str(exc))
            return

        self.profile_name = name
        self.profile_name_entry.delete(0, tk.END)
        self.profile_name_entry.insert(0, name)
        self.profile_entries = {entry["channel"]: entry for entry in entries}
        self._offer_saved_calibrations()
        self._refresh_profile_tree()
        if self._apply_profile_to_monitor():
            self.profile_status_var.set(f"Loaded and applied profile: {path}")

    def save_config(self):
        path = filedialog.asksaveasfilename(
            title="Save monitor configuration",
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
            initialfile="monitor_config.json",
        )
        if not path:
            return

        configuration = {
            "format": "AMADAQ monitor configuration",
            "version": 1,
            "channels": self.channels,
            "sample_rate": self.sample_rate,
            "input_range": {
                "minimum": self.input_range[0],
                "maximum": self.input_range[1],
            },
        }
        try:
            with open(path, "w", encoding="utf-8") as file:
                json.dump(configuration, file, indent=2)
                file.write("\n")
            self.config_status_var.set(f"Saved configuration: {path}")
        except OSError as exc:
            messagebox.showerror("Could not save configuration", str(exc))

    def load_config(self):
        if self.running:
            messagebox.showwarning(
                "Acquisition running", "Stop acquisition before loading a configuration."
            )
            return

        path = filedialog.askopenfilename(
            title="Load monitor configuration",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )
        if not path:
            return

        try:
            with open(path, "r", encoding="utf-8") as file:
                configuration = json.load(file)
            channels, rate, input_range = self._parse_config(configuration)
        except (OSError, json.JSONDecodeError, ValueError, TypeError) as exc:
            messagebox.showerror("Invalid monitor configuration", str(exc))
            return

        self.channels = channels
        self.sample_rate = rate
        self.input_range = input_range
        for channel in list(self.profile_entries):
            self.profile_entries[channel]["enabled"] = channel in channels
        for channel in channels:
            self.profile_entries.setdefault(
                channel, self._calibrated_entry(channel)
            )
            self.profile_entries[channel]["enabled"] = True
        self._refresh_profile_tree()
        self.rate_entry.delete(0, tk.END)
        self.rate_entry.insert(0, str(rate))
        self.min_entry.delete(0, tk.END)
        self.min_entry.insert(0, str(input_range[0]))
        self.max_entry.delete(0, tk.END)
        self.max_entry.insert(0, str(input_range[1]))

        # Keep loaded channels visible even if the device is temporarily
        # disconnected. They will be checked again when acquisition starts.
        for channel in channels:
            if channel not in self.available_channels:
                self.available_channels.append(channel)
                self.channel_list.insert(tk.END, channel)
        for index in range(self.channel_list.size()):
            self.channel_list.selection_clear(index)
            if self.channel_list.get(index) in channels:
                self.channel_list.selection_set(index)

        self._reset_plot()
        self._update_config_summary()
        self.config_status_var.set(f"Loaded configuration: {path}")

    @staticmethod
    def _parse_config(configuration):
        if not isinstance(configuration, dict):
            raise ValueError("The JSON root must be an object.")

        channels = configuration.get("channels")
        if not isinstance(channels, list) or not channels or not all(
            isinstance(channel, str) and channel.strip() for channel in channels
        ):
            raise ValueError("'channels' must be a non-empty list of channel names.")
        channels = [channel.strip() for channel in channels]

        rate = float(configuration["sample_rate"])
        input_range = configuration["input_range"]
        minimum = float(input_range["minimum"])
        maximum = float(input_range["maximum"])
        if rate <= 0:
            raise ValueError("'sample_rate' must be greater than zero.")
        if minimum >= maximum:
            raise ValueError("The input range minimum must be below the maximum.")
        return channels, rate, (minimum, maximum)

    def _volts(self):
        return max(abs(v) for v in self.input_range)

    def _update_config_summary(self):
        self.config_summary_var.set(
            f"Profile: {self.profile_name}   |   "
            f"Channels: {', '.join(self.channels) or 'none yet'}   |   "
            f"Default rate: {self.sample_rate:g} Hz   |   "
            f"Default range: \u00b1{self._volts():g} V"
        )

    def start_acquisition(self, save=True):
        if self.running:
            return
        if self.busy:
            self.status_var.set("Waiting for the device search or reading to finish...")
            self.root.after(200, self.start_acquisition, save)
            return
        active_entries = self._active_profile_entries()
        if not active_entries:
            messagebox.showwarning(
                "No active channels", "Choose channels on the Configure or Profiles tab first."
            )
            return
        try:
            jobs = make_jobs(active_entries, self.sample_rate, self._volts())
        except Exception as exc:
            messagebox.showerror("Could not start", str(exc))
            return

        self.channels = [entry["channel"] for job in jobs for entry in job.entries]
        self._reset_plot()
        self.session = Session(jobs, self.folder, save)
        self.session.start()
        self.start_button.configure(state=tk.DISABLED)
        self.watch_button.configure(state=tk.DISABLED)
        self.stop_button.configure(state=tk.NORMAL)
        self.status_var.set("Starting...")

    def stop_acquisition(self):
        if self.running:
            self.session.stop()
            self.stop_button.configure(state=tk.DISABLED)

    def _update_gui(self):
        try:
            while True:
                done, result, error = self.results.get_nowait()
                done(result, error)
        except queue.Empty:
            pass
        if self.running:
            self._show_live()
            if not self.session.running:
                self._acquisition_finished()
        self.root.after(100, self._update_gui)

    def _show_live(self):
        """Draws a copy of the newest data. However slow this is, it can't affect the recording."""
        column, newest = 0, 0.0
        for job in self.session.jobs:
            if job.live is not None:
                times, low, high = job.live.snapshot()
                for i, entry in enumerate(job.entries):
                    if len(times):
                        x = np.repeat(times, 2)
                        self.lines[column + i].set_data(x, np.column_stack((low[:, i], high[:, i])).ravel())
                    if job.live.value is not None:
                        value = job.live.value[i]
                        self.value_vars[column + i].set(f"{entry['label']}: " + (
                            "out of range" if np.isnan(value) else f"{value:.5g} {entry['units']}".rstrip()))
                newest = max(newest, times[-1] if len(times) else 0.0)
            column += len(job.entries)
        for axes in self.figure.axes:
            axes.set_xlim(max(0.0, newest - DISPLAY_SECONDS), max(DISPLAY_SECONDS, newest))
            axes.relim()
            axes.autoscale_view(scalex=False, scaley=True)
        self.canvas.draw_idle()
        if self.session.stop_event.is_set():
            self.status_var.set("Stopping...")
        else:
            self.status_var.set(("" if self.session.save else "NOT RECORDING   |   ") + "   |   ".join(dict.fromkeys(
                f"{job.device.name}: {job.error or job.status}" for job in self.session.jobs)))

    def _reset_plot(self):
        for child in self.values_frame.winfo_children():
            child.destroy()
        self.value_vars = []
        for channel in self.channels:
            entry = self.profile_entries.get(channel, new_entry(channel))
            units = f" {entry.get('units', '')}" if entry.get("units") else ""
            value_var = tk.StringVar(
                value=f"{entry.get('label', channel)}: ---{units}"
            )
            self.value_vars.append(value_var)
            ttk.Label(self.values_frame, textvariable=value_var).pack(
                side=tk.LEFT, padx=(0, 15)
            )

        entries = [self.profile_entries.get(channel, new_entry(channel)) for channel in self.channels]
        names = list(dict.fromkeys(entry["graph"] for entry in entries)) or [""]
        self.figure.clear()
        graphs = dict(zip(names, self.figure.subplots(len(names), squeeze=False)[:, 0]))
        self.lines = [graphs[e["graph"]].plot([], [], label=e["label"])[0] for e in entries]
        for name, axes in graphs.items():
            units = {e["units"] for e in entries if e["graph"] == name}
            axes.set_title(name or "Analog input")
            axes.set_ylabel((units.pop() if len(units) == 1 else "") or "Value")
            axes.grid(True)
            if entries:
                axes.legend(loc="upper right")
            axes.label_outer()
        axes.set_xlabel("Time (s)")
        self.canvas.draw_idle()

    def _acquisition_finished(self):
        jobs, self.session = self.session.jobs, None
        self.start_button.configure(state=tk.NORMAL)
        self.watch_button.configure(state=tk.NORMAL)
        self.stop_button.configure(state=tk.DISABLED)
        saved = [job for job in jobs if job.base]
        gaps = sum(len(job.recording.info["gaps"]) for job in saved)
        text = "Stopped"
        if saved:
            text += " \u2014 " + ", ".join(f"{job.base.name}.bin" for job in saved)
        if gaps:
            text += f" ({gaps} interruption(s), listed in the .json file)"
        self.status_var.set(text)
        if self.csv_var.get():
            for job in saved:
                self.exports += 1
                self.background(lambda base=job.base: files.to_csv(base), self._csv_saved)
        errors = [f"{job.device.name}: {job.error}" for job in jobs if job.error]
        if errors:
            messagebox.showerror("Recording stopped with an error", "\n\n".join(errors))

    def _csv_saved(self, result, error):
        self.exports -= 1
        if error:
            messagebox.showerror("Could not save the CSV", f"{error}\n\nThe .bin recording is not affected.")
        elif not self.running:
            self.status_var.set(f"Stopped \u2014 saved {result[0].name}, {result[1]:,} rows")

    def close(self):
        if self.exports and not messagebox.askyesno(
                "Still saving", "A CSV is still being saved. Close anyway? The .bin recording is safe."):
            return
        if self.running:
            self.session.stop()
            self.session.join(8)
        self.root.destroy()


def main(argv=None):
    import argparse

    p = argparse.ArgumentParser(prog="amadaq", description=__doc__)
    p.add_argument("--simulated", action="store_true", help="add a pretend device, to try the app without hardware")
    p.add_argument("--folder", default=RECORDINGS, help="where recordings go")
    a = p.parse_args(argv)
    Path(a.folder).mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=Path(a.folder) / "amadaq.log", level=logging.INFO, encoding="utf-8",
                        format="%(asctime)s %(levelname)s %(message)s")
    root = tk.Tk()
    App(root, a.simulated, a.folder)
    root.mainloop()
    logging.shutdown()
    os._exit(0)  # NI's driver can leave a call hanging; recordings are already closed here
