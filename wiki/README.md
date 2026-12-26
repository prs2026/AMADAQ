# Test stand wiki

How to connect sensors to our data acquisition (DAQ) hardware, and how to set them up in AMADAQ.

These are our working notes for our own equipment. Check your own hardware's manual before copying them.

**Wiring something? Read [Before you wire](before-you-wire.md) first, then the sensor's page.**

## Find your sensor

| Sensor | Page | Tried on our hardware? |
|---|---|---|
| Thermocouple, type K or T | [Thermocouples](thermocouples.md) | Type K: yes, on the 6016, cDAQ and SCXI bench setup. Type T: no |
| 10 kΩ thermistor | [Thermistors](thermistors.md) | Yes, on the 6016 |
| Pressure transducer | [Pressure transducers](pressure-transducers.md) | ST3500: powers up, not calibrated. Other types: no |
| Load cell or other bridge | [Load cells](load-cells.md) | No, written from the manuals |

## Find your DAQ

| DAQ | Page | Best for | Works in AMADAQ? |
|---|---|---|---|
| NI cDAQ-9189 | [cDAQ](cdaq.md) | High-rate tests | Yes |
| NI DAQPad-6016 | [DAQPad-6016](daqpad-6016.md) | Medium-rate load and thermal tests, small signals | Yes |
| SCXI chassis | [SCXI](scxi.md) | Many channels, once our card exists | Not yet |

## Reference

- [Channel map](channel-map.md): what is connected where. **Update it whenever you change the wiring.**
- [Calibration](calibration.md)
- [Troubleshooting](troubleshooting.md)
- [Install and use AMADAQ](../README.md)

## Keeping this useful

- Each sensor page says what was tried on real hardware and what only comes from a manual. Change that line when you've tested something.
- To edit: open the page in the repo's [wiki folder](https://github.com/prs2026/AMADAQ/tree/main/wiki), click the pencil, and save. The Wiki tab updates itself a minute later. Don't edit in the Wiki tab, because those changes are overwritten.
- A new page also needs a line in `SIDEBAR` in `tools/build_wiki.py`.
- This repo is public. Don't add passwords, personal details or manufacturers' PDFs. Link to manuals instead.
