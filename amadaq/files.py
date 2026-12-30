"""Recordings, profiles and monitor settings.

A recording is NAME.bin (raw samples, channels interleaved) plus NAME.json. After an interruption the
recording continues in a new segment with its own start time, so later samples keep the right time.
"""
import csv
import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from scxi_digitizer import thermocouple

MODES = ("auto", "rse", "nrse", "diff")
OWN_CURVES = {"type K": "K", "type T": "T"}  # converted here, from volts
THERMOCOUPLES = {**OWN_CURVES, **{f"type {t}": t for t in "JENRSB"}}
BUILT_IN = "built-in"  # as terminal temperature: the module measures it and NI-DAQmx converts to degrees C
# Lowest and highest degrees C that NI-DAQmx converts, from its manual's Thermocouples page
LIMITS = {"J": (-210, 1200), "K": (-200, 1372), "N": (-200, 1300), "R": (-50, 1768), "S": (-50, 1768),
          "T": (-200, 400), "B": (250, 1820), "E": (-200, 1000)}
SENSORS = ("linear", *THERMOCOUPLES, "10k thermistor")  # linear: only scale and offset


def built_in(entry):
    """The thermocouple type if the module itself returns degrees C for this channel, else an empty string."""
    kind = THERMOCOUPLES.get(entry.get("sensor"), "")
    return kind if entry.get("terminals") == BUILT_IN else ""


class RecordingError(Exception):
    """The file could not be written."""


class Recording:
    def __init__(self, base, device, rate, sample_type, entries, volts_per_count):
        self.base, self.scans, self.type = Path(base), 0, np.dtype(sample_type)
        self.info = {
            "format": "AMADAQ recording", "version": 1, "device": device, "rate": rate,
            "sample_type": sample_type, "volts": "count * volts_per_count",
            "channels": [dict(e, volts_per_count=v) for e, v in zip(entries, volts_per_count)],
            "segments": [], "gaps": [], "scans": None, "finished": False}
        self._synced = time.monotonic()
        try:
            self.base.parent.mkdir(parents=True, exist_ok=True)
            self._file = open(part(self.base, ".bin"), "xb")  # x: never overwrite an earlier recording
            self._save()
        except OSError as e:
            raise RecordingError(f"Could not create the recording: {e}") from e

    def _save(self):
        # write a new file, then swap it in, so a crash can't leave half a file
        target = part(self.base, ".json")
        temporary = part(self.base, ".json.tmp")
        temporary.write_text(json.dumps(self.info, indent=2), encoding="utf-8")
        os.replace(temporary, target)

    def begin_segment(self, started):
        self.info["segments"].append({"first_scan": self.scans, "started": started.isoformat()})
        self._guard(self._save)

    def gap(self, reason):
        self.info["gaps"].append({"after_scan": self.scans, "time": now().isoformat(), "reason": reason})
        self._guard(self._save)

    def append(self, block):
        self._guard(self._write, block)
        self.scans += len(block)

    def _write(self, block):
        self._file.write(block.astype(self.type, copy=False).tobytes())
        if time.monotonic() - self._synced > 2:  # a crash then costs about 2 seconds of data
            self._file.flush()
            os.fsync(self._file.fileno())
            self._synced = time.monotonic()

    @staticmethod
    def _guard(action, *args):
        try:
            action(*args)
        except OSError as e:
            raise RecordingError(f"Could not write the recording: {e}") from e

    def close(self):
        self.info.update(scans=self.scans, finished=True)
        try:
            self._guard(self._file.close)
        finally:
            self._guard(self._save)


def now():
    return datetime.now().astimezone()


def part(base, ending):
    return Path(base).with_name(Path(base).name + ending)


class MovingAverage:
    """Averages each value with the ones before it. Keeps its place between blocks."""

    def __init__(self, entries):
        self.windows = [max(1, int(e.get("filter_window", 10))) if e.get("filter_enabled") else 1 for e in entries]
        self.reset()

    def reset(self):
        self.history = [None] * len(self.windows)

    def __call__(self, volts):
        out = volts.astype(float)
        for i, n in enumerate(self.windows):
            if n == 1 or not len(volts):
                continue
            old = self.history[i]
            joined = np.concatenate((np.full(n - 1, out[0, i]) if old is None else old, out[:, i]))
            total = np.cumsum(np.concatenate(([0.0], joined)))
            self.history[i] = joined[-(n - 1):].copy()
            out[:, i] = (total[n:] - total[:-n]) / n
        return out


class Convert:
    """Volts to measured values, one column per channel. Scale and offset come last, after a sensor's own curve.

    Channels with built-in compensation arrive in degrees C. An open thermocouple reads past its type's limits.
    """

    def __init__(self, entries):
        self.scale = np.array([e.get("scale", 1.0) for e in entries])
        self.offset = np.array([e.get("offset", 0.0) for e in entries])
        kinds = [e.get("sensor", "linear") for e in entries]
        names = [e["channel"] for e in entries]
        self.thermistors = [i for i, k in enumerate(kinds) if k == "10k thermistor"]
        self.thermocouples = []  # (column, type, terminal temperature or None, column that measures it or None)
        self.celsius = [(i, *LIMITS[built_in(e)]) for i, e in enumerate(entries) if built_in(e)]
        for i, k in enumerate(kinds):
            if k in THERMOCOUPLES and not built_in(entries[i]):
                at = entries[i]["terminals"]
                fixed = not isinstance(at, str)
                self.thermocouples.append((i, THERMOCOUPLES[k], at if fixed else None,
                                           None if fixed else names.index(at)))

    def __call__(self, volts):
        out = volts * self.scale + self.offset
        for i, low, high in self.celsius:
            out[(volts[:, i] < low) | (volts[:, i] > high), i] = np.nan
        for i in self.thermistors:
            out[:, i] = thermocouple.thermistor_celsius(volts[:, i]) * self.scale[i] + self.offset[i]
        for i, kind, fixed, column in self.thermocouples:  # last, because they may need another channel's result
            terminals = fixed if column is None else out[:, column]
            out[:, i] = thermocouple.temperature(kind, volts[:, i], terminals) * self.scale[i] + self.offset[i]
        return out


def check_terminals(entries):
    """A thermocouple can take its terminal temperature from a channel in the same recording."""
    by_name = {e["channel"]: e for e in entries}
    for e in entries:
        at = e.get("terminals")
        if e.get("sensor") in THERMOCOUPLES and isinstance(at, str) and not built_in(e):
            if at not in by_name:
                raise ValueError(f"{e['label']} takes its terminal temperature from {at}, which must be switched on "
                                 "in the profile, on the same kind of device and at the same rate.")
            if by_name[at].get("sensor") in THERMOCOUPLES:
                raise ValueError(f"{e['label']} can't take its terminal temperature from {at}, "
                                 "because that is a thermocouple too.")


def load(base):
    """Return (info, samples). Also works for a recording cut short by a crash."""
    base = Path(base)
    if base.suffix in (".bin", ".json"):
        base = base.with_suffix("")
    info = json.loads(part(base, ".json").read_text(encoding="utf-8"))
    n, kind = len(info["channels"]), np.dtype(info["sample_type"])
    scans = part(base, ".bin").stat().st_size // (kind.itemsize * n)
    if not scans:
        return info, np.zeros((0, n), kind)
    return info, np.memmap(part(base, ".bin"), kind, "r", shape=(scans, n))


def to_csv(base, out=None):
    """Same columns as the earlier AMADAQ logs. Returns (path, rows)."""
    base = Path(base)
    if base.suffix in (".bin", ".json"):
        base = base.with_suffix("")
    info, data = load(base)
    entries, rate = info["channels"], info["rate"]
    counts = np.array([e["volts_per_count"] for e in entries])
    convert = Convert(entries)
    segments = [(s["first_scan"], datetime.fromisoformat(s["started"])) for s in info["segments"]]
    average = MovingAverage(entries)
    out = Path(out or part(base, ".csv"))
    with open(out, "x", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["timestamp", "time_seconds"] + [f"{e['channel']}_raw_{'C' if built_in(e) else 'V'}" for e in entries]
                   + [f"{e.get('label') or e['channel']}_adjusted" for e in entries])
        for k, (first, started) in enumerate(segments):
            last = min(len(data), segments[k + 1][0] if k + 1 < len(segments) else len(data))
            begins = (started - segments[0][1]).total_seconds()
            average.reset()
            for i in range(first, last, 20000):
                volts = data[i:min(i + 20000, last)] * counts
                rows = np.hstack((volts, convert(average(volts)))).tolist()
                for j, row in enumerate(rows, i - first):
                    clock = (started + timedelta(seconds=j / rate)).isoformat(timespec="milliseconds")
                    w.writerow([clock, round(begins + j / rate, 7)] + [f"{v:.7g}" for v in row])
    return out, len(data)


# profiles and settings ---------------------------------------------------------
def new_entry(channel):
    """rate and range None mean: use the values on the Configure tab.

    terminals is the temperature where a thermocouple meets the device: a number in C, the channel measuring it,
    or BUILT_IN if the module measures it.
    Channels with the same graph name share a graph.
    """
    return {"channel": channel, "label": channel, "scale": 1.0, "offset": 0.0, "units": "V", "enabled": True,
            "filter_enabled": False, "filter_window": 10, "rate": None, "range": None, "mode": "auto",
            "sensor": "linear", "terminals": 25.0, "graph": ""}


def check_entry(raw):
    if not isinstance(raw, dict):
        raise ValueError("Each channel mapping must be an object.")
    channel = raw.get("channel")
    if not isinstance(channel, str) or not channel.strip():
        raise ValueError("Each mapping needs a channel name.")
    e = new_entry(channel.strip())
    try:
        e["scale"], e["offset"] = float(raw.get("scale", 1.0)), float(raw.get("offset", 0.0))
        e["filter_window"] = int(raw.get("filter_window", 10))
        for key in ("rate", "range"):
            if raw.get(key) not in (None, ""):
                e[key] = float(raw[key])
        good = e["filter_window"] >= 1 and all(e[k] is None or e[k] > 0 for k in ("rate", "range"))
    except (TypeError, ValueError):
        good = False
    e["mode"] = raw.get("mode", "auto")
    if not good or e["mode"] not in MODES:
        raise ValueError(f"Invalid scale, offset, filter window, rate, range or mode for {e['channel']}.")
    e["sensor"] = raw.get("sensor", "linear")
    if e["sensor"] not in SENSORS:
        raise ValueError(f"Unknown sensor for {e['channel']}: {e['sensor']}.")
    at = str(raw.get("terminals", e["terminals"])).strip()
    try:
        e["terminals"] = float(at)
        good = -40 <= e["terminals"] <= 125
    except ValueError:
        e["terminals"], good = at, bool(at) and at != e["channel"]
    if e["sensor"] in THERMOCOUPLES and not good:
        raise ValueError(f"The terminal temperature for {e['channel']} must be -40 to 125 \u00b0C, "
                         "the name of another channel that measures it, or built-in.")
    if e["sensor"] in THERMOCOUPLES and e["sensor"] not in OWN_CURVES and not built_in(e):
        raise ValueError(f"{e['channel']}: {e['sensor']} only works with Terminals set to built-in, on an NI 9214.")
    e["graph"] = str(raw.get("graph", "")).strip()
    e["label"] = str(raw.get("label", e["channel"])).strip() or e["channel"]
    e["units"] = str(raw.get("units", "")).strip()
    e["enabled"], e["filter_enabled"] = bool(raw.get("enabled", True)), bool(raw.get("filter_enabled", False))
    return e


def parse_profile(raw):
    """Reads profiles from this app and from the earlier GUI. Returns (name, entries)."""
    if not isinstance(raw, dict):
        raise ValueError("The JSON root must be an object.")
    if not isinstance(raw.get("channels"), list) or not raw["channels"]:
        raise ValueError("'channels' must be a non-empty list.")
    # the earlier Configure tab saved plain channel names
    entries = [check_entry({"channel": e, "units": "V"} if isinstance(e, str) else e) for e in raw["channels"]]
    names = [e["channel"] for e in entries]
    for n in names:
        if names.count(n) > 1:
            raise ValueError(f"Duplicate channel mapping: {n}")
    if not any(e["enabled"] for e in entries):
        raise ValueError("Enable at least one channel mapping.")
    return str(raw.get("name", "")).strip() or "measurement_profile", entries


def check_defaults(rate, volts):
    try:
        rate, volts = float(rate), float(volts)
        if 0 < rate < float("inf") and 0 < volts < float("inf"):
            return rate, volts
    except (TypeError, ValueError):
        pass
    raise ValueError("The default rate and range must be numbers above zero.")


def parse_defaults(raw, rate, volts):
    """The rate and range saved in a profile or an earlier monitor configuration, or else the ones given."""
    old = raw.get("input_range")
    if isinstance(old, dict):
        volts = max(abs(float(old.get(k, 0))) for k in ("minimum", "maximum"))
    return check_defaults(raw.get("sample_rate", rate), raw.get("default_range", volts))


def profile(name, entries, rate, volts):
    return {"format": "AMADAQ measurement profile", "version": 2, "name": name, "sample_rate": rate,
            "default_range": volts, "channels": list(entries)}
