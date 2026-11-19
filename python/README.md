# Logging data from an NI cDAQ-9189 with Python

This guide shows a basic analog-input acquisition program for an NI cDAQ-9189 using Python and NI-DAQmx.

For a live display and CSV logger, use [`daq_gui.py`](daq_gui.py).

To identify the chassis and modules currently visible to NI-DAQmx, run:

```powershell
python discover_daq.py
```

The cDAQ-9189 communicates over Ethernet. If NI MAX can see it but the script reports no devices, copy the chassis IP address from NI MAX and add it to the local NI-DAQmx system:

```powershell
python discover_daq.py --ip 192.168.1.100
```

To add it and reserve it for this computer:

```powershell
python discover_daq.py --ip 192.168.1.100 --reserve
```

The address is only an example; use the address reported by NI MAX. Network-device reservation may fail if another computer currently owns the chassis.

Use `python discover_daq.py --all` to include non-cDAQ NI-DAQmx devices. The discovery script only reads configuration; it does not change hardware settings.

## Requirements

- An NI cDAQ-9189 with one or more compatible C Series modules
- NI-DAQmx installed on the computer
- NI Measurement & Automation Explorer (NI MAX), used to discover and test the chassis
- Python 3

Install the Python packages:

```powershell
pip install nidaqmx numpy
```

For the live GUI, install all dependencies from `requirements.txt`:

```powershell
pip install -r requirements.txt
```

The `nidaqmx` package is the Python API; it does not replace the NI-DAQmx driver.

## Find the channel names

Open NI MAX and verify that the cDAQ chassis and its modules are visible. The chassis is not itself an analog channel; channels belong to installed modules. A channel may look like:

```text
cDAQ1Mod1/ai0
```

Use the exact names shown by NI MAX in the program below.

## Live GUI

Run the GUI:

```powershell
python daq_gui.py
```

The GUI has three tabs:

- **Monitor** starts and stops acquisition, plots a rolling window, displays current values, and logs CSV data under `logs/`.
- **Discovery** finds registered NI-DAQmx devices and provides buttons to add, reserve, or unreserve an Ethernet cDAQ using the IP address from NI MAX.
- **Configure** lists discovered analog-input channels and lets you select channels, sample rate, and voltage range before applying the settings to the Monitor tab.

The Configure tab can save these monitor settings to a JSON file with **Save JSON** and restore them later with **Load JSON**. The saved configuration contains channel names, sample rate, and input voltage range.

The **Profiles** tab maps selected DAQ channels to meaningful measurements. Each mapping supports a label, units, scale, offset, and enabled state. The adjusted value is calculated as:

```text
adjusted = raw_voltage * scale + offset
```

Profile JSON files can be saved and loaded independently of the acquisition settings. When recording, CSV output contains both `{channel}_raw_V` columns and adjusted measurement columns.

The **Calibrate** tab supports transducer calibration. Select a channel, enter the known measured value, and press **Capture** for each calibration point. **Complete Calibration** fits a line of the form `adjusted = scale * raw + offset`, saves the coefficients to `calibrations.json`, and updates that channel's profile mapping. Saved coefficients are loaded automatically when the GUI starts.

The acquisition runs on a background thread so the interface remains responsive.

## Continuous CSV logger

Save this as `log_cdaq.py`:

```python
import csv
from datetime import datetime, timedelta

import numpy as np
import nidaqmx
from nidaqmx.constants import AcquisitionType
from nidaqmx.stream_readers import AnalogMultiChannelReader


CHANNELS = [
    "cDAQ1Mod1/ai0",
    "cDAQ1Mod1/ai1",
]

SAMPLE_RATE = 1000       # samples per second per channel
CHUNK_SIZE = 1000        # samples per channel read at a time
OUTPUT_FILE = "measurement.csv"


def main():
    with nidaqmx.Task() as task:
        for channel in CHANNELS:
            task.ai_channels.add_ai_voltage_chan(
                channel,
                min_val=-10.0,
                max_val=10.0,
            )

        task.timing.cfg_samp_clk_timing(
            rate=SAMPLE_RATE,
            sample_mode=AcquisitionType.CONTINUOUS,
            samps_per_chan=SAMPLE_RATE * 10,
        )

        # Array shape: number of channels x samples per channel.
        samples = np.zeros(
            (len(CHANNELS), CHUNK_SIZE),
            dtype=np.float64,
        )
        reader = AnalogMultiChannelReader(task.in_stream)

        with open(OUTPUT_FILE, "w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["timestamp", *CHANNELS])

            start_time = datetime.now()
            sample_index = 0

            task.start()
            print("Logging. Press Ctrl+C to stop.")

            try:
                while True:
                    reader.read_many_sample(
                        samples,
                        number_of_samples_per_channel=CHUNK_SIZE,
                        timeout=10.0,
                    )

                    for i in range(CHUNK_SIZE):
                        timestamp = start_time + timedelta(
                            seconds=sample_index / SAMPLE_RATE
                        )
                        writer.writerow([
                            timestamp.isoformat(),
                            *samples[:, i],
                        ])
                        sample_index += 1

                    file.flush()

            except KeyboardInterrupt:
                print("\nStopping acquisition.")


if __name__ == "__main__":
    main()
```

Run it from this directory with:

```powershell
python log_cdaq.py
```

Press `Ctrl+C` to stop. The program writes `measurement.csv` with one row per sample and one column per channel.

## Configuration notes

- Replace the example channel names with the names from NI MAX.
- `SAMPLE_RATE` is per channel.
- Set `min_val` and `max_val` to match the input range and the connected signal.
- The generated timestamps are based on the configured hardware sample rate. They are suitable for basic logging but are not device timestamp metadata.
- Reading samples in chunks is preferable to repeatedly reading individual samples for continuous acquisition.

## Test one channel with a finite acquisition

Before running a long recording, test the channel and wiring with a finite acquisition:

```python
import nidaqmx
from nidaqmx.constants import AcquisitionType


with nidaqmx.Task() as task:
    task.ai_channels.add_ai_voltage_chan("cDAQ1Mod1/ai0")
    task.timing.cfg_samp_clk_timing(
        1000,
        sample_mode=AcquisitionType.FINITE,
        samps_per_chan=1000,
    )

    data = task.read(number_of_samples_per_channel=1000)
    print(data)
```

## Higher-rate or long-duration logging

CSV is convenient for inspection but is not ideal for high-rate or very long acquisitions. NI-DAQmx can log directly to TDMS, a binary format designed for streaming measurement data. TDMS files can be read later with the `npTDMS` package.

References:

- [NI cDAQ-9189 documentation](https://www.ni.com/docs/en-US/bundle/cdaq-9189)
- [NI-DAQmx Python documentation](https://nidaqmx-python.readthedocs.io/en/stable/)
- [NI buffered Python acquisition example](https://knowledge.ni.com/KnowledgeArticleDetails?id=kA00Z0000019WrJSAU)
