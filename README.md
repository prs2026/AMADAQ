# AMADAQ

Records analog inputs from an NI cDAQ and an NI DAQPad-6016 in one window.

**Wiring a sensor?** See the [test stand wiki](https://github.com/prs2026/AMADAQ/wiki), or the same pages in the [wiki folder](wiki/README.md) if you are offline.

**Status:** recording from the real cDAQ works, and it reconnects after its cable or power is interrupted. Recording from two real DAQPad-6016 units works too, but not yet tried through the window. Long cDAQ recordings on battery power are still to be tested. The earlier cDAQ-only window is still in [python/](python/README.md).

## Set up on a new computer

You need 64-bit Windows and an internet connection.

1. Install 64-bit Python 3.10 or newer from [python.org](https://www.python.org/downloads/).
2. Get this folder: run `git clone https://github.com/prs2026/AMADAQ`, or choose **Code > Download ZIP** and unpack it.
3. Double-click `setup.bat`. It installs every Python package into `.venv` in this folder. If you move the folder, delete `.venv` and run it again.
4. Do the step for your hardware:

| Hardware | One-time step |
|---|---|
| cDAQ | Install NI's NI-DAQmx driver from [ni.com](https://www.ni.com/en/support/downloads/drivers/download.ni-daq-mx.html), or run `.venv\Scripts\python -m nidaqmx installdriver`. Restart if asked. Then add an Ethernet chassis once on the Discovery tab. You don't need to open NI MAX |
| DAQPad-6016 | Connect it and switch it on. In a terminal opened **as administrator**, go to this folder and run `.venv\Scripts\python tools\set_winusb.py`. Do this for each unit. It needs no NI software. Details: [docs/daqpad6016.md](docs/daqpad6016.md) |

To check the installation without hardware, run `.\amadaq.bat --simulated` in a terminal in this folder.

## Use

Double-click `amadaq.bat`, or use a terminal in this folder:

| Command | What it does |
|---|---|
| `.\amadaq.bat` | Open the window |
| `.\amadaq.bat --simulated` | Also show a pretend device, to try it without hardware |
| `.\amadaq.bat --folder D:\tests` | Save recordings somewhere else |

- **cDAQ after a restart:** the app reserves the chassis itself when it starts. An Ethernet chassis this computer has never used must be added once on the Discovery tab.
- **Record or Watch only:** Watch only shows the live plot and saves nothing.
- **Saved calibrations:** if a profile you load has different values, the app asks which to use.
- **Choosing channels:** on the Configure tab, select channels in the list and click **Add to Profile** (or double-click one). Set them up in the table, then click **Apply to Monitor**. A saved profile also keeps the default rate and range.
- **Different rates:** set a rate per channel on the Configure tab. Each cDAQ module, and each 6016, runs at one rate. Every rate gets its own files. Recordings at different rates start within moments of each other, not at the same instant.
- **Thermocouples:** see [below](#thermocouples).
- **Separate graphs:** on the Configure tab, give channels a graph name, such as `Pressures`. Channels with the same name share a graph, and each graph has its own scale. Blank means the main graph.
- **Input mode `auto`:** single-ended (RSE) on modules that have it, such as the NI 9205. Differential on the NI 9220 and the 6016.
- **Old files:** profiles, settings and calibrations from the earlier window still load.

## Thermocouples

On the Configure tab, select a channel and set its **Sensor** to `type K` or `type T`. This resets the scale, offset, units and range to suit. Then fill in **Terminals**, the temperature where the thermocouple wires meet the device:

- **A number in °C:** simple, but any error in it goes straight into the reading.
- **A channel that measures it:** better, because it follows changes. It must be switched on, on the same kind of device and at the same rate. It can be a `10k thermistor` or any channel scaled to °C.
- **`built-in`, on an NI 9214:** best, because the module measures its own terminals. It also allows types J, E, N, R, S and B. Set a low rate, see [the wiki](wiki/cdaq.md#ni-9214-thermocouple-module). Not yet tested on a real module.

Click **Update Mapping**, then **Apply to Monitor**.

`10k thermistor` expects +5 V, then a 10 kΩ resistor, then the input, then the thermistor to ground. It assumes 10 kΩ at 25 °C and a beta of 3950.

Recordings still hold the raw volts (°C with `built-in`). The CSV has both raw values and temperatures, with `nan` where the voltage is outside the sensor's range. Except with `built-in`, an unplugged thermocouple can still show a believable temperature.

## Recordings

They go in `recordings/`:

| File | Contents |
|---|---|
| `measurement_….bin` | Every raw sample, before scaling and filtering. Exception: below 640 samples/s in total, the 6016 samples faster and saves averages in volts |
| `measurement_….json` | Channels, scaling, rate, start time and any interruptions |
| `measurement_….csv` | Written after you stop, if "Also save CSV" is ticked. Same columns as before |
| `amadaq.log` | Errors and reconnections, with times |

If the connection drops, the app keeps trying to reconnect. The recording continues with correct times, and the gap is listed in the `.json` file. To make a CSV later: `.venv\Scripts\python -c "from amadaq.files import to_csv; to_csv('recordings/NAME')"`

## Folders

| Folder | Contents |
|---|---|
| `amadaq/` | The app. `devices/` has one file per kind of device |
| `daqpad6016/` | Our USB driver for the DAQPad-6016 |
| `scxi_digitizer/` | Preparation for the custom SCXI card |
| `python/` | The earlier cDAQ window |
| `wiki/` | [How to connect each sensor to each DAQ](wiki/README.md), calibration and troubleshooting |
| `docs/` | [Merge plan](docs/merge-plan.md), [6016 driver plan](docs/driver-plan.md) |

## Tests

`.venv\Scripts\python -m unittest discover -s tests` takes about 30 seconds and needs no hardware.
