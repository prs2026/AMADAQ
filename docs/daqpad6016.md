# DAQPad-6016 driver

Python software for recording analog inputs from an NI DAQPad-6016 on 64-bit Windows, without NI's software.

## Set up

1. Install AMADAQ as described in the [main README](../README.md).
2. Connect the 6016 and switch it on.
3. In a terminal opened as administrator, go to the AMADAQ folder and run `.venv\Scripts\python tools\set_winusb.py`. It gives the 6016 Windows' built-in WinUSB driver. To undo it, uninstall the device in Device Manager.

## Use

Run these from the AMADAQ folder:

| Command | What it does |
|---|---|
| `.venv\Scripts\python -m daqpad6016 info` | Show the serial number and calibration values |
| `.venv\Scripts\python -m daqpad6016 read example-settings.json` | Show the average voltage of each channel |
| `.venv\Scripts\python -m daqpad6016 record example-settings.json run1 --seconds 60` | Record to `run1.bin` and `run1.json`; leave out `--seconds` to record until Ctrl+C |
| `.venv\Scripts\python -m daqpad6016 convert run1` | Turn a recording into `run1.csv` |

## Settings file

| Setting | Values |
|---|---|
| `channels` | List of `number`, `range` (10, 5, 0.5 or 0.05, meaning ± volts) and `mode` (`diff` 0-7, `nrse` 0-15) |
| `rate` | Scans per second. Rate × channels can be up to 200,000 |
| `start_pfi`, `start_falling` | Wait for a digital edge on this PFI input before recording (not yet tried on hardware) |
| `clock_pfi` | Take each scan from an external clock on this PFI input (not yet tried on hardware) |

`ground` mode is a true zero check only on channel 0. Channel 1 in that mode read full scale. Run `set_winusb.py` once for each unit.

The 6016 has no single-ended-to-ground (RSE) mode. For a floating source such as a battery in `diff` mode, connect + to AI 0, and − to both AI 8 and AI GND.

## Tests

`.venv\Scripts\python -m unittest discover -s tests` needs no hardware. It compares the driver's commands with a recording of NI's software in `captures/`.

How it works and what's next: [docs/driver-plan.md](driver-plan.md)
