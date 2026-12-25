# SCXI digitizer: PC software

A place for the PC side of the custom card that will digitize the SCXI chassis. The card doesn't exist yet, so nothing here talks to hardware.

The card's design is in the nidaqstuff repo: `docs/digitizer-plan.md`, `docs/scxi-interface.md` and `docs/rp2040-pin-plan.md`. Those win if they disagree with this page. This page was written from the working copy of 2026-12-25, which had uncommitted changes.

The Pico bench firmware is a test tool. Don't build against its text output.

## What is ready

- `thermocouple.py`: type K and T, cold junction, and the SCXI-1303 sensor. Same formulas as the bench firmware. The cDAQ and DAQPad-6016 can use it too.
- The app side: a device only needs the four methods in `amadaq/devices/base.py`. Recording, plotting, profiles and calibration then work without changes.

## What the plan already fixes

| Item | Value |
|---|---|
| Controller | RP2040, USB-C. The card also records to its own microSD without a PC |
| Samples | 16-bit. One step is 0.375 mV at the module's output, range ±12.288 V |
| Input volts | ADC volts / module gain |
| Speed | 20,000 samples/s in total by default, up to 100,000. All channels share it, one after another |
| Commands | Text: `scan`, `config`, `start`, `stop`, `status`, `read`, `files` |
| Log blocks | Fixed size: sequence number, timestamp, raw counts, checksum |
| Live view | May skip data when the link is slow. The microSD copy is the complete one |

## Decide before writing the reader

1. **USB link:** a serial port or a custom USB device.
2. **Log block layout:** field sizes, byte order, block length, and which checksum.
3. **Live data over USB:** the same blocks as the log, or something else? Using the same blocks means one reader for both.
4. **Command replies:** how a reply is told apart from live data, and what an error looks like.
5. **`config.json`:** the key names for modules, channel ranges, gains and sensor types.
6. **Cold-junction records:** how they are marked in the stream.

## Steps when the card arrives

| # | Step | Done when |
|---|---|---|
| 1 | Write the block reader, tested on blocks made by the PC | A missing, repeated or damaged block is always reported |
| 2 | Read a real microSD log and convert it | A known voltage reads correctly, and no block is missing |
| 3 | Add `amadaq/devices/scxi.py`, with channel names like `SCXI-<serial>/slot1/ch0` | It records from the AMADAQ window like the other devices |
| 4 | Add gain per channel to profiles, and thermocouple conversion | A thermocouple agrees with a reference thermometer to within 2 °C |

- **One rate per card:** the app allows one rate per device name (the part before the first `/`), which suits this card.
- **Skipped live data:** the app treats lost data as an interruption. For complete data, copy the microSD log.
