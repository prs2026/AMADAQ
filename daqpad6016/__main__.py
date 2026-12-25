"""python -m daqpad6016 info | read SETTINGS | record SETTINGS NAME [--seconds N] | convert NAME"""
import argparse

from .board import Board
from .files import load_settings, record_to_disk, to_csv


def main():
    p = argparse.ArgumentParser(prog="daqpad6016", description="Record analog inputs from a DAQPad-6016")
    p.add_argument("--serial", help="which unit to use, if several are connected")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("info", help="show the unit and its calibration values")
    c = sub.add_parser("read", help="take 50 scans and show the average of each channel")
    c.add_argument("settings")
    c = sub.add_parser("record", help="record to disk until the time is up or Ctrl+C")
    c.add_argument("settings")
    c.add_argument("name", help="file name without extension")
    c.add_argument("--seconds", type=float)
    c = sub.add_parser("convert", help="turn a recording into a CSV file")
    c.add_argument("name")
    a = p.parse_args()

    if a.cmd == "convert":
        out, rows = to_csv(a.name)
        print(f"{rows} rows written to {out}")
        return
    settings = load_settings(a.settings) if a.cmd != "info" else None

    from .usb import UsbLink
    link = UsbLink(a.serial)
    try:
        board = Board(link)
        board.reset()
        calibration = {f"0x{k:03x}": v for k, v in board.load_calibration().items()}
        if a.cmd == "info":
            print(f"DAQPad-6016 serial {link.serial}\ncalibration {calibration}")
        elif a.cmd == "read":
            settings.scans = min(50, 400 // len(settings.channels))
            for ch, v in zip(settings.channels, board.read(settings)):
                print(f"ai{ch.number} {ch.mode}: {sum(v) / len(v):.5f} V  (min {min(v):.5f}, max {max(v):.5f})")
        else:
            print(f"Recording at {settings.actual_rate:g} scans/s. Ctrl+C stops.")
            meta = record_to_disk(board, settings, a.name, a.seconds, link.serial, calibration,
                                  lambda n: print(f"\r{n} samples", end="", flush=True))
            print(f"\r{meta['samples']} samples saved to {a.name}.bin")
    finally:
        link.close()


if __name__ == "__main__":
    main()
