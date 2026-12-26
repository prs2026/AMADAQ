# Test stand wiki

How to connect sensors to our data acquisition (DAQ) hardware, and how to set them up in AMADAQ.

**Wiring something? Read [Before you wire](before-you-wire.md) first, then find your sensor on your DAQ's page.**

## Supported DAQs

| DAQ | Best for | Works in AMADAQ? |
|---|---|---|
| [NI DAQPad-6016](daqpad-6016.md) | Medium-rate load and thermal tests, small signals | Yes |
| [NI cDAQ-9189](cdaq.md) | High-rate tests | Yes |
| [SCXI chassis](scxi.md) | Many channels, load cells and strain gauges | Not yet |

## Find your sensor

| Sensor | DAQPad-6016 | cDAQ | SCXI |
|---|---|---|---|
| Thermocouple | [6016](daqpad-6016.md#thermocouples) | [cDAQ](cdaq.md#thermocouples) | [SCXI](scxi.md#thermocouples) |
| Thermistor | [6016](daqpad-6016.md#thermistors) | [cDAQ](cdaq.md#thermistors) | [SCXI](scxi.md#thermistors) |
| Strain gauge | [6016](daqpad-6016.md#strain-gauges) | [cDAQ](cdaq.md#strain-gauges) | [SCXI](scxi.md#strain-gauges) |
| Load cell | [6016](daqpad-6016.md#load-cells) | [cDAQ](cdaq.md#load-cells) | [SCXI](scxi.md#load-cells) |
| 0–5 V automotive pressure transducer | [6016](daqpad-6016.md#05-v-automotive-pressure-transducers) | [cDAQ](cdaq.md#05-v-automotive-pressure-transducers) | [SCXI](scxi.md#05-v-automotive-pressure-transducers) |
| ST3500 pressure transducer | [6016](daqpad-6016.md#st3500-pressure-transducers) | [cDAQ](cdaq.md#st3500-pressure-transducers) | [SCXI](scxi.md#st3500-pressure-transducers) |
| Other pressure transducer | [6016](daqpad-6016.md#other-pressure-transducers) | [cDAQ](cdaq.md#other-pressure-transducers) | [SCXI](scxi.md#other-pressure-transducers) |

## Reference

- [Sensor basics](sensor-basics.md): wire colors, bridges, and identifying an unknown sensor
- [Calibration](calibration.md)
- [Troubleshooting](troubleshooting.md)
- [Install and use AMADAQ](../README.md)

## Editing

- Open the page in the repo's [wiki folder](https://github.com/prs2026/AMADAQ/tree/main/wiki), click the pencil, and save. The Wiki tab updates itself a minute later. Don't edit in the Wiki tab, because those changes are overwritten.
- A new page also needs a line in `SIDEBAR` in `tools/build_wiki.py`.
- This repo is public. Don't add passwords, personal details or manufacturers' PDFs. Link to manuals instead.
