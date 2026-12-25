"""Settings files and recordings. A recording is NAME.bin (raw 16-bit samples) plus NAME.json."""
import csv
import datetime
import json
import pathlib
import struct
from dataclasses import asdict

from .board import Channel, Settings


def load_settings(path):
    raw = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    raw["channels"] = [Channel(**c) for c in raw["channels"]]
    return Settings(**raw)


def record_to_disk(board, settings, name, seconds=None, serial=None, calibration=None, on_progress=None):
    base = pathlib.Path(name)
    data, info = base.with_name(base.name + ".bin"), base.with_name(base.name + ".json")
    meta = {"device": "DAQPad-6016", "serial": serial, "settings": asdict(settings),
            "actual_rate": settings.actual_rate, "format": "int16 little-endian, channels interleaved",
            "volts": "count * range / 32768", "calibration": calibration,
            "started": datetime.datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "samples": None, "error": "recording did not finish"}
    with open(data, "xb") as f:  # x: never overwrite an earlier recording
        info.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        try:
            board.record(settings, f.write, seconds, on_progress)
            meta["error"] = None
        except Exception as e:
            meta["error"] = str(e)
            raise
        finally:
            f.flush()
            meta["samples"] = f.tell() // 2
            info.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def to_csv(name, out=None):
    base = pathlib.Path(name)
    if base.suffix in (".bin", ".json"):
        base = base.with_suffix("")
    meta = json.loads(base.with_name(base.name + ".json").read_text(encoding="utf-8"))
    chans, rate = meta["settings"]["channels"], meta["actual_rate"]
    clocked = meta["settings"]["clock_pfi"] is not None
    frame = struct.Struct(f"<{len(chans)}h")
    out = pathlib.Path(out or base.with_name(base.name + ".csv"))
    with open(base.with_name(base.name + ".bin"), "rb") as f, open(out, "x", newline="") as g:
        w = csv.writer(g)
        w.writerow(["scan" if clocked else "time_s"] + [f"ai{c['number']}_V" for c in chans])
        i = 0
        while len(block := f.read(frame.size)) == frame.size:
            w.writerow([i if clocked else f"{i / rate:.7f}"]
                       + [f"{v * c['range'] / 32768:.6f}" for v, c in zip(frame.unpack(block), chans)])
            i += 1
    return out, i
