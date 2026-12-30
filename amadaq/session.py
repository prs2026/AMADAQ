"""Runs a recording. Each device writes to disk from its own thread, so a slow window or plot can't lose data."""
import logging
import threading
from collections import deque
from datetime import timedelta
from pathlib import Path

import numpy as np

from . import files
from .devices import DeviceError, Input, device_for

log = logging.getLogger("amadaq")
RETRY_SECONDS = 1


def make_jobs(entries, rate, volts=10.0, find=device_for):
    """Group channels by device and rate. Each group becomes one recording."""
    groups, module_rates = {}, {}
    for e in entries:
        device = find(e["channel"])
        if files.built_in(e) and not device.thermocouple_modules:
            raise DeviceError(f"{e['channel']} can't use built-in terminal temperature. That needs an NI 9214.")
        r = e.get("rate") or rate
        module = e["channel"].split("/")[0]
        if module_rates.setdefault(module, r) != r:
            raise DeviceError(f"{module} can only run at one rate, but its channels ask for "
                              f"{module_rates[module]:g} and {r:g}.")
        groups.setdefault((device.name, r), (device, []))[1].append(e)
    for _, es in groups.values():
        try:
            files.check_terminals(es)
        except ValueError as e:
            raise DeviceError(str(e)) from e
    return [Job(device, es, r, volts) for (_, r), (device, es) in groups.items()]


class Live:
    """The last few seconds for the plot, as the lowest and highest value in each short slice of time."""
    SECONDS, POINTS = 10.0, 1000

    def __init__(self, entries, rate, volts_per_count):
        self.rate, self.lock = rate, threading.Lock()
        self.size = max(1, round(rate * self.SECONDS / self.POINTS))
        self.points = deque(maxlen=int(self.SECONDS * rate / self.size) + 1)
        self.counts = np.array(volts_per_count)
        self.convert = files.Convert(entries)
        self.average, self.rest, self.raw, self.value = files.MovingAverage(entries), None, None, None
        self.time = 0.0

    def restart(self, seconds):
        self.time, self.rest = seconds, None
        self.average.reset()

    def add(self, block):
        volts = block * self.counts
        values = self.convert(self.average(volts))
        if self.rest is not None:
            values = np.concatenate((self.rest, values))
        k = len(values) // self.size
        slices = values[:k * self.size].reshape(k, self.size, -1)
        self.rest = values[k * self.size:]
        with self.lock:
            self.raw = volts.mean(axis=0)
            self.value = values[-1]
            for low, high in zip(slices.min(axis=1), slices.max(axis=1)):
                self.points.append((self.time, low, high))
                self.time += self.size / self.rate

    def snapshot(self):
        """Return (times, lows, highs); lows and highs have one column per channel."""
        with self.lock:
            points = list(self.points)
        if not points:
            return np.zeros(0), None, None
        t, low, high = zip(*points)
        return np.array(t), np.array(low), np.array(high)


class Job:
    def __init__(self, device, entries, rate, volts=10.0):
        self.device, self.entries, self.rate = device, [dict(e) for e in entries], rate
        self.inputs = [Input(e["channel"], e.get("range") or volts, e.get("mode", "auto"),
                             files.built_in(e)) for e in entries]
        self.save, self.started = True, None  # save False: only watch, write nothing
        self.status, self.error, self.recording, self.live, self.base = "Starting", None, None, None, None

    def run(self, base, stop):
        try:
            self.rate = self.device.check(self.inputs, self.rate)
            counts = self.device.volts_per_count(self.inputs)
            self.live = Live(self.entries, self.rate, counts)
            said = None
            while not stop.is_set():
                self.fresh = True
                try:
                    self.device.record(self.inputs, self.rate, lambda b: self._write(base, counts, b), stop)
                except files.RecordingError:
                    raise
                except Exception as e:
                    if self.started is None:  # it never worked, so retrying would only hide the reason
                        raise
                    if not self.fresh or str(e) != said:  # don't fill the log while a cable is out
                        log.error("%s: interrupted: %s", self.device.name, e)
                    said = str(e)
                    if self.recording and not self.fresh:
                        self.recording.gap(str(e))
                    self.status = f"Interrupted, trying again: {str(e).splitlines()[0]}"
                    stop.wait(RETRY_SECONDS)
        except Exception as e:
            log.exception("%s: stopped with an error", self.device.name)
            self.error = str(e)
        finally:
            if self.recording:
                try:
                    self.recording.close()
                except files.RecordingError as e:
                    self.error = self.error or str(e)
            self.status = "Stopped"

    def _write(self, base, counts, block):
        if self.fresh:  # first block after a start or an interruption
            started = files.now() - timedelta(seconds=len(block) / self.rate)
            if self.started is None:
                if self.save:
                    self.recording = files.Recording(base, self.device.name, self.rate, self.device.sample_type,
                                                     self.entries, counts)
                    self.base = Path(base)
                self.started = started
            if self.recording:
                self.recording.begin_segment(started)
            self.live.restart((started - self.started).total_seconds())
            self.fresh, self.status = False, "Running"
            log.info("%s: %s", self.device.name, f"recording {base}" if self.save else "watching only")
        if self.recording:
            self.recording.append(block)
        self.live.add(block)


class Session:
    def __init__(self, jobs, folder, save=True):
        self.jobs, self.stop_event, self.save = jobs, threading.Event(), save
        for job in jobs:
            job.save = save
        name = "measurement_" + files.now().strftime("%Y%m%d_%H%M%S")
        self.threads = [threading.Thread(
            target=job.run, args=(Path(folder) / (name + (f"_{i}" if len(jobs) > 1 else "")), self.stop_event),
            daemon=True) for i, job in enumerate(jobs, 1)]

    def start(self):
        for t in self.threads:
            t.start()

    def stop(self):
        self.stop_event.set()

    @property
    def running(self):
        return any(t.is_alive() for t in self.threads)

    def join(self, timeout=None):
        for t in self.threads:
            t.join(timeout)
