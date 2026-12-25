# AMADAQ

Records analog inputs from an NI cDAQ and an NI DAQPad-6016 in one window.

**Status:** recording from two real DAQPad-6016 units works, tested without the window. Short recordings from the real cDAQ work too, also without the window. Pulling its cable or power hasn't been tested. The earlier cDAQ-only window is still in [python/](python/README.md) until it has.

## Set up

1. Install Python 3.10 or newer, then run `pip install -r requirements.txt` in this folder.
2. For a cDAQ, install NI-DAQmx. You don't need to open NI MAX.
3. For a DAQPad-6016, run `python tools/set_winusb.py` once as administrator. It needs no NI software. Details: [docs/daqpad6016.md](docs/daqpad6016.md)

## Use

| Command | What it does |
|---|---|
| `python -m amadaq` | Open the window |
| `python -m amadaq --simulated` | Also show a pretend device, to try it without hardware |

- **cDAQ after a restart:** the app reserves the chassis itself when it starts. An Ethernet chassis this computer has never used must be added once on the Discovery tab.
- **Record or Watch only:** Watch only shows the live plot and saves nothing.
- **Saved calibrations:** if a profile you load has different values, the app asks which to use.
- **Different rates:** set a rate per channel on the Profiles tab. Each cDAQ module, and each 6016, runs at one rate. Every rate gets its own files. Recordings at different rates start within moments of each other, not at the same instant.
- **Input mode `auto`:** single-ended (RSE) on modules that have it, such as the NI 9205. Differential on the NI 9220 and the 6016.
- **Old files:** profiles, settings and calibrations from the earlier window still load.

## Recordings

They go in `recordings/`:

| File | Contents |
|---|---|
| `measurement_….bin` | Every raw sample, before scaling and filtering. Exception: below 640 samples/s in total, the 6016 samples faster and saves averages in volts |
| `measurement_….json` | Channels, scaling, rate, start time and any interruptions |
| `measurement_….csv` | Written after you stop, if "Also save CSV" is ticked. Same columns as before |
| `amadaq.log` | Errors and reconnections, with times |

If the connection drops, the app keeps trying to reconnect. The recording continues with correct times, and the gap is listed in the `.json` file. To make a CSV later: `python -c "from amadaq.files import to_csv; to_csv('recordings/NAME')"`

## Folders

| Folder | Contents |
|---|---|
| `amadaq/` | The app. `devices/` has one file per kind of device |
| `daqpad6016/` | Our USB driver for the DAQPad-6016 |
| `scxi_digitizer/` | Preparation for the custom SCXI card |
| `python/` | The earlier cDAQ window |
| `docs/` | [Merge plan](docs/merge-plan.md), [6016 driver plan](docs/driver-plan.md) |

## Tests

`python -m unittest discover -s tests` takes about 30 seconds and needs no hardware.
