# DAQPad-6016 Python driver: plan

Goal: record analog data from the DAQPad-6016 on 64-bit Windows with our own Python software and no NI software. Trigger inputs come after that.

## Why this looks practical

The 6016 behaves like one of NI's older E Series PCI boards with a USB wrapper around it. NI published the register manuals for those boards. We recorded NI's own software reading the 6016 on 2026-12-25 and found:

| Finding | Evidence |
|---|---|
| Raw samples need no correction in software: volts = count × range ÷ 32768 | Matches NI's result to all 5 decimals on 10 of 10 readings |
| Samples are plain 16-bit integers on bulk endpoint 0x82 | 100 samples = 200 bytes; a 1 s run at 200 kS/s decoded the same way |
| Registers and timing-chip (DAQ-STC) windows sit at the published addresses | Window numbers and the ADC data register (0x1C) match the manuals |
| Nothing that looks like a firmware upload | Only small control and bulk writes when it connects |

### USB requests

| Request | Use | Confidence |
|---|---|---|
| 0x91 / 0x90 | Write / read 16-bit registers. A write can carry a list of {register (1 byte), value (2 bytes, low byte first)} | High: recording, manuals and a 2005 forum post agree |
| 0x11 / 0x10 | Write / read 8-bit registers, including the calibration memory and calibration DACs | High |
| 0xB0 | Start a transfer of a fixed number of samples | Medium: 11-byte command, not fully decoded |
| 0xF0 | Start continuous streaming | Medium: seen once, for the 200 kS/s run |
| 0xB2, 0xBF | Stop a transfer and read its status | Medium |
| 0xC0, 0xC1, bulk 0x04, interrupt 0x81 | Setup, polling and event messages | Low: purpose still a guess |

### Full recording

VirtualBox's recorder dropped part of the setup commands, so we made a second recording inside the VM with USBPcap. It is complete: 21 steps covering ranges, input modes, rates, channel lists, triggers and an external clock. It confirmed:

| Setting | How it is set |
|---|---|
| Range ±10 / ±5 / ±0.5 / ±0.05 V | Gain code 0 / 1 / 4 / 7 |
| Mode | 1 = differential, 2 = NRSE, 0 = internal calibration signals |
| Rate | 20 MHz ÷ whole number |
| Calibration | Five values copied from memory to the converter's trim DACs once; they serve every range |
| 0xB0 / 0xF0 | Send a set number of samples / keep sending |

### What we still don't know

- Whether the calibration memory layout is the same on the other two units. One value (DAC 13) was matched by its number alone.
- Why the second unit (serial 01292A0E) reads about 3.1 mV off zero on ±10 V, against 0.95 mV for the first. It could be age or a different calibration layout. Its accuracy has not been checked against a meter.

## Design

| Layer | Job |
|---|---|
| Windows driver | Microsoft's own WinUSB, so there is no kernel driver to write or sign |
| `usb.py` | Find units by serial number, register reads and writes, queued bulk reads (python-libusb1) |
| `stc.py` | Timing chip: sample clock, sample count, triggers |
| `device.py` | Channels, ranges, input mode, calibration loading |
| `logger.py` | Writes to disk on its own thread, so a slow disk can't stall the USB reads |
| `cli.py` | `info`, `read`, `record`, `convert` commands driven by a settings file |

- **Queued reads are essential.** The 6016 buffers only 4,096 samples (NI specification), about 20 ms at 200 kS/s, so several USB reads must always be waiting.
- **File format:** raw 16-bit samples, plus a JSON file with the channels, ranges, rate, start time, serial number and any overrun. 200 kS/s is 0.4 MB/s, or 120 MB for 5 minutes. A converter makes CSV or NumPy files.
- **Channels share one ADC.** The 200 kS/s total is divided between channels, and they are sampled one after another, not at the same instant.

## Steps

**Status, 2026-12-25:** steps 1 to 4 are done and step 5 works. On a real unit (serial 00E099DB) on 64-bit Windows 11, our readings were within 0.1 mV of NI's. Streaming to disk was complete at every rate tried, from 10 to 200,000 samples/s. The 10-minute test at 200 kS/s kept all 120,000,000 samples, with two alternating channels never swapping places. Start triggers and the external clock are written but not tried on hardware. Pre-trigger setup matches NI's but has no way to record yet.

**Second unit, same day (serial 01292A0E):** it works, and it started without NI's software having touched it since it was plugged in. So the connect-time messages (0xC0, 0xC1, bulk 0x04) are not needed. Runs of 12 s with 8 slots at 25 kS/s each, and with 16 NRSE slots at 12.5 kS/s each, kept every sample. One slot in each run was internal ground.

| # | Step | Done when |
|---|---|---|
| 1 | Make a complete recording in the VM with a proper USB recorder: each range, input mode, rate, channel list and start trigger | Every write is decoded with nothing cut |
| 2 | Connect from Python on 64-bit Windows; read the ID and calibration memory | Values match the recording |
| 3 | Load the calibration and read one channel | Battery reads within 1 mV of NI's result on ±5 V and ±10 V; internal ground within 2 mV of zero |
| 4 | Scan several channels and stream continuously | 10 minutes at 200 kS/s with no lost samples |
| 5 | Log to disk with a settings file | A 5-minute recording reads back with the right length, rate and voltages |
| 6 | Triggers: digital start on PFI 0, then pre-trigger, then an external sample clock | A Pico pulse starts a recording at the expected sample |
| 7 | Later: several units at once, digital lines, counters, analog outputs | |

Triggers are digital (5 V TTL). We haven't confirmed whether the 6016 has a hardware analog trigger; one can be done in software if not.

## Rules

- **Never send write or erase commands to the calibration memory.** It holds the factory values. Save a copy of each unit's before anything else.
- Leave the analog outputs alone until step 7.
- Use the manuals and our own recordings only. The Linux Comedi driver covers the same chips, but it is GPL and this repo is MIT, so don't copy its code.
- NI's licence forbids reverse engineering its software. We don't open or decompile it; we record what our own hardware sends and receives over USB. That is a common approach, but this is not legal advice. Get some before publishing or selling the driver.

## Sources

- [NI forum: talking to a DAQPad-6015 at low level](https://forums.ni.com/t5/Driver-Development-Kit-DDK/How-to-talk-to-DAQPad-6015-at-low-level/m-p/276680)
- [DAQ-STC Technical Reference Manual](https://download.ni.com/support/manuals/340934b.pdf)
- [PCI E Series Register-Level Programmer Manual](https://download.ni.com/support/manuals/341079b.pdf)
- [Linux Comedi board table](https://github.com/torvalds/linux/blob/master/drivers/comedi/drivers/ni_pcimio.c) (reference only)
- Recordings in `captures`: `2026-12-25-ni-analog-full.pcap` (complete; decode with `tools/usbpcap.py`) and `2026-12-25-ni-analog-input.pcapng` (cut short; `tools/usbcap.py`)
