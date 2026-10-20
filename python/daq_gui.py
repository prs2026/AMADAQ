"""Tabbed live monitor, cDAQ discovery, and acquisition configuration GUI."""

from __future__ import annotations

import csv
import json
import queue
import threading
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import matplotlib

matplotlib.use("TkAgg")

import matplotlib.pyplot as plt
import numpy as np
import nidaqmx
from nidaqmx.constants import AcquisitionType
from nidaqmx.stream_readers import AnalogMultiChannelReader
from nidaqmx.system import Device, System
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg


LOG_DIRECTORY = Path("logs")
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
        self.available_channels: list[str] = []
        self.devices: dict[str, object] = {}

        self.time_data = np.array([], dtype=float)
        self.value_data: list[np.ndarray] = []
        self.lines = []
        self.log_file = None
        self.log_writer = None
        self.log_path: Path | None = None

        self._build_notebook()
        self._update_gui()
        self.refresh_devices()

    def _build_notebook(self):
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        self.monitor_tab = ttk.Frame(self.notebook, padding=8)
        self.discovery_tab = ttk.Frame(self.notebook, padding=8)
        self.config_tab = ttk.Frame(self.notebook, padding=8)
        self.notebook.add(self.monitor_tab, text="Monitor")
        self.notebook.add(self.discovery_tab, text="Discovery")
        self.notebook.add(self.config_tab, text="Configure")

        self._build_monitor_tab()
        self._build_discovery_tab()
        self._build_config_tab()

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

        self.channels = channels
        self.sample_rate = rate
        self.input_range = (minimum, maximum)
        self._reset_plot()
        self._update_config_summary()
        self.config_status_var.set(f"Applied {len(channels)} channel(s) to Monitor.")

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
            f"Channels: {', '.join(self.channels)}   |   "
            f"Rate: {self.sample_rate:g} Hz/channel   |   "
            f"Range: {self.input_range[0]:g} to {self.input_range[1]:g} V"
        )

    def start_acquisition(self):
        if self.running:
            return
        if not self.channels:
            messagebox.showwarning("No channels", "Configure at least one channel first.")
            return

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
            with nidaqmx.Task() as task:
                for channel in self.channels:
                    task.ai_channels.add_ai_voltage_chan(
                        channel,
                        min_val=self.input_range[0],
                        max_val=self.input_range[1],
                    )
                task.timing.cfg_samp_clk_timing(
                    rate=self.sample_rate,
                    sample_mode=AcquisitionType.CONTINUOUS,
                    samps_per_chan=max(int(self.sample_rate * 10), READ_CHUNK_SIZE),
                )

                reader = AnalogMultiChannelReader(task.in_stream)
                samples = np.zeros(
                    (len(self.channels), READ_CHUNK_SIZE), dtype=np.float64
                )
                sample_index = 0
                task.start()
                self.data_queue.put(("status", "Running"))

                while not self.stop_event.is_set():
                    reader.read_many_sample(
                        samples,
                        number_of_samples_per_channel=READ_CHUNK_SIZE,
                        timeout=1.0,
                    )
                    chunk = samples.copy()
                    timestamps = (
                        sample_index + np.arange(READ_CHUNK_SIZE)
                    ) / self.sample_rate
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
        self.time_data = np.concatenate((self.time_data, timestamps))
        for index in range(len(self.channels)):
            self.value_data[index] = np.concatenate(
                (self.value_data[index], samples[index])
            )

        maximum_samples = max(1, int(self.sample_rate * DISPLAY_SECONDS))
        self.time_data = self.time_data[-maximum_samples:]
        self.value_data = [values[-maximum_samples:] for values in self.value_data]
        for index, line in enumerate(self.lines):
            line.set_data(self.time_data, self.value_data[index])
            if len(self.value_data[index]):
                self.value_vars[index].set(
                    f"{self.channels[index]}: {self.value_data[index][-1]:.5f}"
                )

        if len(self.time_data):
            self.axes.set_xlim(
                max(0.0, self.time_data[-1] - DISPLAY_SECONDS),
                max(DISPLAY_SECONDS, self.time_data[-1]),
            )
            self.axes.relim()
            self.axes.autoscale_view(scalex=False, scaley=True)
            self.canvas.draw_idle()
        self._write_log(timestamps, samples)

    def _reset_plot(self):
        self.time_data = np.array([], dtype=float)
        self.value_data = [np.array([], dtype=float) for _ in self.channels]
        for child in self.values_frame.winfo_children():
            child.destroy()
        self.value_vars = []
        for channel in self.channels:
            value_var = tk.StringVar(value=f"{channel}: ---")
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
            line, = self.axes.plot([], [], label=channel)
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
        self.log_writer.writerow(["time_seconds", *self.channels])

    def _write_log(self, timestamps, samples):
        if self.log_writer is None:
            return
        for index, timestamp in enumerate(timestamps):
            self.log_writer.writerow([timestamp, *samples[:, index]])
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
