"""Tabbed live monitor, cDAQ discovery, and acquisition configuration GUI."""

from __future__ import annotations

import csv
import json
import queue
import threading
from datetime import datetime, timedelta
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import matplotlib

matplotlib.use("TkAgg")

import matplotlib.pyplot as plt
import numpy as np
import nidaqmx
from nidaqmx.constants import AcquisitionType, TerminalConfiguration
from nidaqmx.stream_readers import AnalogMultiChannelReader
from nidaqmx.system import Device, System
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg


LOG_DIRECTORY = Path("logs")
CALIBRATION_FILE = Path("calibrations.json")
DEFAULT_CHANNELS = ["cDAQ1Mod1/ai0"]
DEFAULT_SAMPLE_RATE = 1000.0
DEFAULT_INPUT_RANGE = (-10.0, 10.0)
READ_CHUNK_SIZE = 100
DISPLAY_SECONDS = 10.0


class DaqGui:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("NI cDAQ Monitor")
        self.root.geometry("1100x750")
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.data_queue: queue.Queue = queue.Queue(maxsize=100)
        self.stop_event = threading.Event()
        self.worker: threading.Thread | None = None
        self.running = False

        self.channels = list(DEFAULT_CHANNELS)
        self.sample_rate = DEFAULT_SAMPLE_RATE
        self.input_range = DEFAULT_INPUT_RANGE
        self.profile_name = "default"
        self.profile_entries: dict[str, dict] = {
            channel: self._default_profile_entry(channel)
            for channel in self.channels
        }
        self.calibrations = self._load_calibrations()
        self._apply_saved_calibrations_to_profile()
        self.available_channels: list[str] = []
        self.devices: dict[str, object] = {}

        self.time_data = np.array([], dtype=float)
        self.value_data: list[np.ndarray] = []
        self.lines = []
        self.log_file = None
        self.log_writer = None
        self.log_path: Path | None = None
        self.log_start_time: datetime | None = None
        self.record_entries: list[dict] = []
        self.filter_history: dict[str, np.ndarray] = {}
        self.latest_raw_values: dict[str, float] = {}
        self.calibration_points: list[tuple[float, float]] = []
        self.calibration_channel = ""

        self._build_notebook()
        self._update_gui()
        self.refresh_devices()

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
            controls, text="Start", command=self.start_acquisition
        )
        self.start_button.pack(side=tk.LEFT, padx=(0, 5))

        self.stop_button = ttk.Button(
            controls, text="Stop", command=self.stop_acquisition, state=tk.DISABLED
        )
        self.stop_button.pack(side=tk.LEFT, padx=(0, 15))

        self.status_var = tk.StringVar(value="Stopped")
        ttk.Label(controls, textvariable=self.status_var).pack(side=tk.LEFT)

        self.config_summary_var = tk.StringVar()
        ttk.Label(
            self.monitor_tab, textvariable=self.config_summary_var, anchor=tk.W
        ).pack(fill=tk.X, pady=(0, 6))
        self._update_config_summary()

        self.values_frame = ttk.LabelFrame(
            self.monitor_tab, text="Current values (V)", padding=8
        )
        self.values_frame.pack(fill=tk.X, pady=(0, 8))
        self.value_vars: list[tk.StringVar] = []

        self.figure, self.axes = plt.subplots(figsize=(9, 5))
        self.figure.subplots_adjust(bottom=0.12, left=0.09, right=0.98, top=0.92)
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
            text="For an Ethernet cDAQ, use the address shown by NI MAX. "
            "Reservation may fail if another computer owns the chassis.",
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

        ttk.Label(settings, text="Sample rate (samples/sec/channel)").grid(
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
        }
        for column in columns:
            self.profile_tree.heading(column, text=headings[column])
            self.profile_tree.column(column, width=widths[column], anchor=tk.W)
        self.profile_tree.pack(fill=tk.BOTH, expand=True)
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
        self.calibration_figure, self.calibration_axes = plt.subplots(figsize=(7, 5))
        self.calibration_figure.subplots_adjust(
            bottom=0.12, left=0.11, right=0.97, top=0.92
        )
        self.calibration_canvas = FigureCanvasTkAgg(
            self.calibration_figure, master=plot_frame
        )
        self.calibration_canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)
        self._reset_calibration_plot()

    def refresh_devices(self):
        try:
            devices = list(System.local().devices)
        except Exception as exc:
            self.discovery_status_var.set(f"NI-DAQmx error: {exc}")
            return

        self.devices = {device.name: device for device in devices}
        for item in self.device_tree.get_children():
            self.device_tree.delete(item)
        for device in devices:
            self._insert_device(device)

        self._refresh_channel_list(devices)
        self._refresh_profile_channels()
        self._refresh_profile_tree()
        self._refresh_calibration_channels()
        if devices:
            self.discovery_status_var.set(f"Found {len(devices)} NI-DAQmx device(s).")
        else:
            self.discovery_status_var.set(
                "No registered devices. If NI MAX sees the cDAQ, add it by IP above."
            )

    def _insert_device(self, device):
        product = self._safe_property(device, "product_type", "unknown")
        serial = self._safe_property(device, "serial_num", "")
        ip = self._safe_property(device, "tcpip_ethernet_ip", "")
        parent = ""
        slot = ""
        try:
            parent_device = device.compact_daq_chassis_device
            parent = parent_device.name if parent_device else ""
        except Exception:
            pass
        try:
            slot = device.compact_daq_slot_num
        except Exception:
            pass

        self.device_tree.insert(
            "",
            tk.END,
            values=(device.name, product, serial or "", ip or "", parent, slot),
        )

    @staticmethod
    def _safe_property(device, property_name, default=""):
        try:
            return getattr(device, property_name)
        except Exception:
            return default

    def _refresh_channel_list(self, devices):
        self.available_channels = []
        for device in devices:
            try:
                self.available_channels.extend(
                    channel.name for channel in device.ai_physical_chans
                )
            except Exception:
                continue

        self.channel_list.delete(0, tk.END)
        for channel in self.available_channels:
            self.channel_list.insert(tk.END, channel)

        selected = set(self.channels) & set(self.available_channels)
        for index, channel in enumerate(self.available_channels):
            if channel in selected:
                self.channel_list.selection_set(index)

    @staticmethod
    def _default_profile_entry(channel):
        return {
            "channel": channel,
            "label": channel,
            "scale": 1.0,
            "offset": 0.0,
            "units": "V",
            "enabled": True,
            "filter_enabled": False,
            "filter_window": 10,
        }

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
                self.profile_entries[channel] = self._default_profile_entry(channel)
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

    def update_profile_entry(self):
        selected = self.profile_tree.selection()
        if not selected:
            messagebox.showwarning(
                "No mapping selected", "Select a profile mapping to edit."
            )
            return
        channel = selected[0]
        try:
            scale = float(self.profile_scale_entry.get())
            offset = float(self.profile_offset_entry.get())
            filter_window = int(self.profile_filter_window_entry.get())
            if filter_window < 1:
                raise ValueError
        except ValueError:
            messagebox.showwarning(
                "Invalid mapping",
                "Scale and offset must be numbers; filter window must be a positive integer.",
            )
            return

        label = self.profile_label_entry.get().strip() or channel
        units = self.profile_units_entry.get().strip()
        self.profile_entries[channel].update(
            {
                "label": label,
                "scale": scale,
                "offset": offset,
                "units": units,
                "enabled": self.profile_enabled_var.get(),
                "filter_enabled": self.profile_filter_enabled_var.get(),
                "filter_window": filter_window,
            }
        )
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
        if not CALIBRATION_FILE.exists():
            return {}
        try:
            with CALIBRATION_FILE.open("r", encoding="utf-8") as file:
                data = json.load(file)
            return data if isinstance(data, dict) else {}
        except (OSError, json.JSONDecodeError, TypeError):
            return {}

    def _apply_saved_calibrations_to_profile(self):
        for channel, calibration in self.calibrations.items():
            self.profile_entries.setdefault(channel, self._default_profile_entry(channel))
            try:
                self.profile_entries[channel]["scale"] = float(calibration["scale"])
                self.profile_entries[channel]["offset"] = float(calibration["offset"])
            except (KeyError, TypeError, ValueError):
                continue

    def _calibration_channel_changed(self, _event=None):
        channel = self.calibration_channel_var.get()
        if not channel:
            self.calibration_channel = ""
            self.calibration_raw_var.set("---")
            return
        if channel != self.calibration_channel:
            self.calibration_channel = channel
            self.calibration_points = []
            self._refresh_calibration_points()
            self._reset_calibration_plot()
        self._update_calibration_readout()

    def _update_calibration_readout(self):
        channel = self.calibration_channel_var.get()
        if not channel:
            self.root.after(500, self._update_calibration_readout)
            return

        raw_value = self.latest_raw_values.get(channel)
        if raw_value is None and not self.running:
            try:
                with nidaqmx.Task() as task:
                    task.ai_channels.add_ai_voltage_chan(
                        channel,
                        min_val=self.input_range[0],
                        max_val=self.input_range[1],
                        terminal_config=TerminalConfiguration.RSE,
                    )
                    raw_value = float(task.read())
            except Exception as exc:
                self.calibration_raw_var.set("unavailable")
                self.calibration_status_var.set(f"Readout error: {exc}")

        if raw_value is not None:
            self.calibration_raw_var.set(f"{raw_value:.6g} V")
        self.root.after(500, self._update_calibration_readout)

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

        raw_value = self.latest_raw_values.get(channel)
        if raw_value is None:
            try:
                with nidaqmx.Task() as task:
                    task.ai_channels.add_ai_voltage_chan(
                        channel,
                        min_val=self.input_range[0],
                        max_val=self.input_range[1],
                        terminal_config=TerminalConfiguration.RSE,
                    )
                    raw_value = float(task.read())
            except Exception as exc:
                messagebox.showerror("Could not read channel", str(exc))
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
        self.profile_entries.setdefault(channel, self._default_profile_entry(channel))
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

    def _selected_device(self):
        selection = self.device_tree.selection()
        if not selection:
            messagebox.showwarning("No device selected", "Select a device first.")
            return None
        name = self.device_tree.item(selection[0], "values")[0]
        return self.devices.get(name)

    def add_device(self):
        self._add_network_device(False)

    def add_and_reserve(self):
        self._add_network_device(True)

    def _add_network_device(self, reserve: bool):
        address = self.ip_entry.get().strip()
        if not address:
            messagebox.showwarning("Missing address", "Enter the IP address from NI MAX.")
            return
        try:
            device = Device.add_network_device(
                address, attempt_reservation=reserve
            )
            self.discovery_status_var.set(
                f"Added {device.name} ({device.product_type}) at {address}."
            )
            self.refresh_devices()
        except Exception as exc:
            messagebox.showerror("Could not add cDAQ", str(exc))

    def reserve_selected(self):
        device = self._selected_device()
        if device is None:
            return
        try:
            device.reserve_network_device()
            self.discovery_status_var.set(f"Reserved {device.name}.")
        except Exception as exc:
            messagebox.showerror("Could not reserve device", str(exc))

    def unreserve_selected(self):
        device = self._selected_device()
        if device is None:
            return
        try:
            device.unreserve_network_device()
            self.discovery_status_var.set(f"Unreserved {device.name}.")
        except Exception as exc:
            messagebox.showerror("Could not unreserve device", str(exc))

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
                channel, self._default_profile_entry(channel)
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
        configuration = {
            "format": "AMADAQ measurement profile",
            "version": 1,
            "name": name,
            "channels": mappings,
        }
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
            name, entries = self._parse_profile(configuration)
        except (OSError, json.JSONDecodeError, ValueError, TypeError) as exc:
            messagebox.showerror("Invalid measurement profile", str(exc))
            return

        self.profile_name = name
        self.profile_name_entry.delete(0, tk.END)
        self.profile_name_entry.insert(0, name)
        self.profile_entries = {entry["channel"]: entry for entry in entries}
        self._apply_saved_calibrations_to_profile()
        self._refresh_profile_tree()
        if self._apply_profile_to_monitor():
            self.profile_status_var.set(f"Loaded and applied profile: {path}")

    @staticmethod
    def _parse_profile(configuration):
        if not isinstance(configuration, dict):
            raise ValueError("The JSON root must be an object.")
        name = str(configuration.get("name", "measurement_profile")).strip()
        if not name:
            name = "measurement_profile"
        raw_entries = configuration.get("channels")
        if not isinstance(raw_entries, list) or not raw_entries:
            raise ValueError("'channels' must be a non-empty list.")

        entries = []
        seen = set()
        for raw_entry in raw_entries:
            if not isinstance(raw_entry, dict):
                raise ValueError("Each channel mapping must be an object.")
            channel = raw_entry.get("channel")
            if not isinstance(channel, str) or not channel.strip():
                raise ValueError("Each mapping needs a channel name.")
            channel = channel.strip()
            if channel in seen:
                raise ValueError(f"Duplicate channel mapping: {channel}")
            seen.add(channel)
            try:
                scale = float(raw_entry.get("scale", 1.0))
                offset = float(raw_entry.get("offset", 0.0))
                filter_window = int(raw_entry.get("filter_window", 10))
                if filter_window < 1:
                    raise ValueError
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Invalid scale, offset, or filter window for {channel}."
                ) from exc
            entries.append(
                {
                    "channel": channel,
                    "label": str(raw_entry.get("label", channel)).strip() or channel,
                    "scale": scale,
                    "offset": offset,
                    "units": str(raw_entry.get("units", "")).strip(),
                    "enabled": bool(raw_entry.get("enabled", True)),
                    "filter_enabled": bool(raw_entry.get("filter_enabled", False)),
                    "filter_window": filter_window,
                }
            )
        if not any(entry["enabled"] for entry in entries):
            raise ValueError("Enable at least one channel mapping.")
        return name, entries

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
                channel, self._default_profile_entry(channel)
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

    def _update_config_summary(self):
        self.config_summary_var.set(
            f"Profile: {self.profile_name}   |   "
            f"Channels: {', '.join(self.channels)}   |   "
            f"Rate: {self.sample_rate:g} Hz/channel   |   "
            f"Range: {self.input_range[0]:g} to {self.input_range[1]:g} V"
        )

    def start_acquisition(self):
        if self.running:
            return
        active_entries = self._active_profile_entries()
        if not active_entries:
            messagebox.showwarning(
                "No active channels", "Enable at least one profile mapping first."
            )
            return

        self.channels = [entry["channel"] for entry in active_entries]
        self.record_entries = [dict(entry) for entry in active_entries]
        self.filter_history = {}
        self._reset_plot()
        self._open_log()
        self.stop_event.clear()
        self.running = True
        self.start_button.configure(state=tk.DISABLED)
        self.stop_button.configure(state=tk.NORMAL)
        self.status_var.set("Starting...")
        self.worker = threading.Thread(target=self._acquisition_worker, daemon=True)
        self.worker.start()

    def _acquisition_worker(self):
        try:
            channels = [entry["channel"] for entry in self.record_entries]
            sample_rate = self.sample_rate
            input_range = self.input_range
            read_timeout = max(2.0, READ_CHUNK_SIZE / sample_rate + 1.0)
            with nidaqmx.Task() as task:
                for channel in channels:
                    task.ai_channels.add_ai_voltage_chan(
                        channel,
                        min_val=input_range[0],
                        max_val=input_range[1],
                        terminal_config=TerminalConfiguration.RSE,
                    )
                task.timing.cfg_samp_clk_timing(
                    rate=sample_rate,
                    sample_mode=AcquisitionType.CONTINUOUS,
                    samps_per_chan=max(int(sample_rate * 10), READ_CHUNK_SIZE),
                )

                reader = AnalogMultiChannelReader(task.in_stream)
                samples = np.zeros(
                    (len(channels), READ_CHUNK_SIZE), dtype=np.float64
                )
                sample_index = 0
                task.start()
                self.log_start_time = datetime.now().astimezone()
                self.data_queue.put(("status", "Running"))
                consecutive_read_errors = 0

                while not self.stop_event.is_set():
                    try:
                        reader.read_many_sample(
                            samples,
                            number_of_samples_per_channel=READ_CHUNK_SIZE,
                            timeout=read_timeout,
                        )
                    except Exception as exc:
                        consecutive_read_errors += 1
                        self.data_queue.put(
                            (
                                "status",
                                "DAQ read interrupted; retrying "
                                f"({consecutive_read_errors}): {exc}",
                            )
                        )
                        if self.stop_event.wait(min(5.0, 0.5 * consecutive_read_errors)):
                            break
                        continue

                    if consecutive_read_errors:
                        self.data_queue.put(("status", "DAQ read recovered; logging resumed"))
                        consecutive_read_errors = 0
                    chunk = samples.copy()
                    timestamps = (
                        sample_index + np.arange(READ_CHUNK_SIZE)
                    ) / sample_rate
                    sample_index += READ_CHUNK_SIZE
                    try:
                        self.data_queue.put_nowait(("data", timestamps, chunk))
                    except queue.Full:
                        try:
                            self.data_queue.get_nowait()
                            self.data_queue.put_nowait(("data", timestamps, chunk))
                        except queue.Empty:
                            pass
        except Exception as exc:
            self.data_queue.put(("error", str(exc)))
        finally:
            self.data_queue.put(("stopped", None))

    def stop_acquisition(self):
        if self.running:
            self.stop_event.set()
            self.status_var.set("Stopping...")
            self.stop_button.configure(state=tk.DISABLED)

    def _update_gui(self):
        try:
            while True:
                message = self.data_queue.get_nowait()
                if message[0] == "status":
                    self.status_var.set(message[1])
                elif message[0] == "data":
                    self._consume_data(message[1], message[2])
                elif message[0] == "error":
                    messagebox.showerror("DAQ acquisition error", message[1])
                elif message[0] == "stopped":
                    self._acquisition_finished()
        except queue.Empty:
            pass
        self.root.after(50, self._update_gui)

    def _consume_data(self, timestamps, samples):
        for index, channel in enumerate(self.channels):
            self.latest_raw_values[channel] = float(samples[index, -1])
        filtered_samples = self._filter_samples(samples)
        scales = np.array(
            [entry.get("scale", 1.0) for entry in self.record_entries],
            dtype=float,
        )[:, None]
        offsets = np.array(
            [entry.get("offset", 0.0) for entry in self.record_entries],
            dtype=float,
        )[:, None]
        adjusted_samples = filtered_samples * scales + offsets
        self.time_data = np.concatenate((self.time_data, timestamps))
        for index in range(len(self.channels)):
            self.value_data[index] = np.concatenate(
                (self.value_data[index], adjusted_samples[index])
            )

        maximum_samples = max(1, int(self.sample_rate * DISPLAY_SECONDS))
        self.time_data = self.time_data[-maximum_samples:]
        self.value_data = [values[-maximum_samples:] for values in self.value_data]
        for index, line in enumerate(self.lines):
            line.set_data(self.time_data, self.value_data[index])
            if len(self.value_data[index]):
                entry = self.record_entries[index]
                units = f" {entry.get('units', '')}" if entry.get("units") else ""
                self.value_vars[index].set(
                    f"{entry.get('label', self.channels[index])}: "
                    f"{self.value_data[index][-1]:.5f}{units}"
                )

        if len(self.time_data):
            self.axes.set_xlim(
                max(0.0, self.time_data[-1] - DISPLAY_SECONDS),
                max(DISPLAY_SECONDS, self.time_data[-1]),
            )
            self.axes.relim()
            self.axes.autoscale_view(scalex=False, scaley=True)
            self.canvas.draw_idle()
        self._write_log(timestamps, samples, adjusted_samples)

    def _filter_samples(self, samples):
        """Apply each profile channel's optional causal moving-average filter."""
        filtered = samples.copy()
        for index, entry in enumerate(self.record_entries):
            if not entry.get("filter_enabled", False):
                self.filter_history.pop(entry["channel"], None)
                continue

            window = max(1, int(entry.get("filter_window", 10)))
            values = samples[index]
            if window == 1:
                filtered[index] = values
                self.filter_history.pop(entry["channel"], None)
                continue

            history = self.filter_history.get(entry["channel"])
            if history is None or len(history) != window - 1:
                history = np.full(window - 1, values[0], dtype=float)
            combined = np.concatenate((history, values))
            filtered[index] = np.convolve(
                combined, np.full(window, 1.0 / window), mode="valid"
            )
            self.filter_history[entry["channel"]] = combined[-(window - 1) :].copy()
        return filtered

    def _reset_plot(self):
        self.time_data = np.array([], dtype=float)
        self.value_data = [np.array([], dtype=float) for _ in self.channels]
        for child in self.values_frame.winfo_children():
            child.destroy()
        self.value_vars = []
        for channel in self.channels:
            entry = self.profile_entries.get(channel, self._default_profile_entry(channel))
            units = f" {entry.get('units', '')}" if entry.get("units") else ""
            value_var = tk.StringVar(
                value=f"{entry.get('label', channel)}: ---{units}"
            )
            self.value_vars.append(value_var)
            ttk.Label(self.values_frame, textvariable=value_var).pack(
                side=tk.LEFT, padx=(0, 15)
            )

        self.axes.clear()
        self.axes.set_title("Analog input")
        self.axes.set_xlabel("Time (s)")
        self.axes.set_ylabel("Voltage (V)")
        self.axes.grid(True)
        self.lines = []
        for channel in self.channels:
            entry = self.profile_entries.get(channel, self._default_profile_entry(channel))
            line, = self.axes.plot([], [], label=entry.get("label", channel))
            self.lines.append(line)
        if self.lines:
            self.axes.legend(loc="upper right")
        self.canvas.draw_idle()

    def _open_log(self):
        LOG_DIRECTORY.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.log_path = LOG_DIRECTORY / f"measurement_{stamp}.csv"
        self.log_file = self.log_path.open("w", newline="")
        self.log_writer = csv.writer(self.log_file)
        raw_columns = [f"{entry['channel']}_raw_V" for entry in self.record_entries]
        adjusted_columns = [
            f"{entry.get('label', entry['channel'])}_adjusted"
            for entry in self.record_entries
        ]
        self.log_writer.writerow(
            ["timestamp", "time_seconds", *raw_columns, *adjusted_columns]
        )

    def _write_log(self, timestamps, raw_samples, adjusted_samples):
        if self.log_writer is None:
            return
        for index, timestamp in enumerate(timestamps):
            global_timestamp = (
                self.log_start_time + timedelta(seconds=float(timestamp))
                if self.log_start_time is not None
                else datetime.now().astimezone()
            )
            self.log_writer.writerow(
                [
                    global_timestamp.isoformat(timespec="milliseconds"),
                    timestamp,
                    *raw_samples[:, index],
                    *adjusted_samples[:, index],
                ]
            )
        self.log_file.flush()

    def _close_log(self):
        if self.log_file is not None:
            self.log_file.close()
        self.log_file = None
        self.log_writer = None

    def _acquisition_finished(self):
        if not self.running:
            return
        self.running = False
        self._close_log()
        self.start_button.configure(state=tk.NORMAL)
        self.stop_button.configure(state=tk.DISABLED)
        self.status_var.set(f"Stopped — {self.log_path}" if self.log_path else "Stopped")

    def close(self):
        if self.running:
            self.stop_event.set()
            if self.worker is not None:
                self.worker.join(timeout=2.0)
        self._close_log()
        self.root.destroy()


def main():
    root = tk.Tk()
    DaqGui(root)
    root.mainloop()


if __name__ == "__main__":
    main()
