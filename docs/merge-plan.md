# AMADAQ and pyDAQpad: merge plan and cDAQ assessment

Written 2026-12-25. Moved here from pyDAQpad when the merge started the same day.

## Progress

| # | Step | State |
|---|---|---|
| 0a | Fix the Ethernet drops | The port's three power-saving settings were turned off on 2026-12-25. The two 30-minute test recordings are still to do |
| 0b | Back up the laptop's recordings and code | Done: 69 recordings and 3 other files, all checked, in `Documents\AMADAQ laptop backup 2026-12-25` on the development PC |
| 1 | Bring in pyDAQpad with its history | Done |
| 2 | Shared interface, simulated device, separate recording | Done. A simulated 16 x 100,000/s recording kept every sample while the plot data was held up for 3 s |
| 3 | cDAQ backend | Short recordings work on the real cDAQ, without NI MAX. Cable and power tests are still to do: [checklist](cdaq-hardware-test.md) |
| 4 | Move the window onto the interface | Written and tested with the simulated device |
| 5 | 6016 backend | Recording code tested on two real units, from 1 to 200,000 samples/s, with no errors or gaps. Not yet tried from the window, and unplugging during a recording is untested |
| 6 | Archive pyDAQpad | Not started |

**Changed from the plan below:** cDAQ recordings use the same `.bin` and `.json` files as the 6016, not TDMS. One format needs one reader, and it can be tested without hardware. NI's driver holds 10 seconds of data, and the recording runs on its own thread. The cDAQ runs in the app itself, not in a separate process.

## Recommendation

1. **Make one app from both, in the AMADAQ repo** (agreed). Use AMADAQ's five-tab window as the front end, with a DAQPad-6016 backend and a cDAQ backend behind one shared interface.
2. **Fix the laptop's Ethernet connection first.** The link keeps dropping, and at least 9 recordings ended within 2 seconds of a drop. New software alone won't cure that.
3. **Keep NI's driver for the cDAQ, but stop needing NI MAX.** The app can add and reserve the chassis itself.
4. **Don't replace NI-DAQmx for the cDAQ now.** Its network protocol is proprietary and NI has published nothing usable about it.

## Setup and uses

| | Use | Details |
|---|---|---|
| cDAQ-9189 | High-rate recording of tests. Used so far: 2 channels at up to 2 kS/s. Planned: 2 at 5 kHz plus 5 to 10 at 100 Hz | Ethernet cable straight to its own laptop (not `polarisfw`, the 6016's laptop). Modules: NI 9205, NI 9220, NI 9375 |
| DAQPad-6016 | Medium-rate recording, such as load and thermal tests | USB, up to 200 kS/s shared between channels |

## What the cDAQ laptop showed (2026-12-25)

| Finding | Evidence |
|---|---|
| **The Ethernet link drops often** | 55 link losses in Windows' log since recording began on 20 October: 54 over 5 test days and 1 today. The user was not unplugging anything |
| **Drops end recordings** | 9 of 42 recordings with data closed within 2 s of a link loss, on 28 October and 21 November |
| **Some drops come with power changes** | 6 of all 62 logged losses came within 2 s of the laptop losing its charger. The charger flickered on and off within seconds on 28 October and 21 November |
| **The chassis needs reserving after a restart** | The laptop has restarted since the last test. NI's driver now lists the chassis at `169.254.54.2` but none of its modules |
| **Power saving is on for the Ethernet port** | Energy Efficient Ethernet, Ultra Low Power Mode, and Windows may switch the port off |
| **The laptop has crashed** | Blue screens recorded on 21 November (0x154) and 25 December (0x9F, a driver power problem), plus three other unclean restarts |
| **No samples missing inside recordings** | None of the 42 recordings with data has a jump in its time column. That can't rule out loss after a read error: see below |

**The link is fine while idle:** 20 of 20 pings were answered, with no adapter errors since the restart.

**Cause: not proven.** The likely ones are the port's power saving, a loose cable or socket, or a shared power supply that also cuts the chassis. Around 12:02 on 21 November, the pattern of links looked like the chassis restarting. Dell has a page on [this adapter's disconnects](https://www.dell.com/support/kbdoc/en-ie/000367262/network-disconnection-issues-on-intel-ethernet-connection-i219-lm), and another on [Energy Efficient Ethernet](https://dell.com/support/kbdoc/en-uk/000134483/resolving-issues-with-energy-efficient-ethernet-eee-or-green-ethernet).

**Fix being tested:** turn off those three power-saving settings (done 2026-12-25) on the Ethernet port only, then record for 30 minutes on the charger and 30 on battery, without touching the cable. No drops points to power saving. If it still drops, swap the cable, then check the chassis's power supply.

### The laptop has newer AMADAQ code

Its `daq_gui.py` has about 115 added lines that were never committed: a moving-average filter, clock times in the CSV, a longer timeout, and retrying after read errors. It also has about 60 recordings that aren't on GitHub. **The merge must start from this version**, and with two blue screens, everything there should be backed up first.

Problems in the newer code, found by reading it:

- **Wrong times after a retry.** It doesn't count samples lost during an interruption, so everything afterwards is stamped too early.
- **The NI 9220 probably won't work.** Every channel is now set to single-ended (RSE), but the NI 9220 has differential inputs only.
- A retry alone may not recover from a real link loss, because it never reserves the chassis or restarts the recording.

## 1. What AMADAQ's GUI does

This section describes the version on GitHub. It is one 1,348-line Python file using Tkinter (Python's built-in window toolkit), with matplotlib for plots. References are to `python/daq_gui.py` in AMADAQ unless noted.

| Tab | What you can do | Lines |
|---|---|---|
| Monitor | Start and Stop, status, current value of each channel, live plot of the last 10 s | 97-130, 1219-1258 |
| Discovery | List NI devices with serial, IP, chassis and slot; add a chassis by IP; reserve or unreserve it | 132-191, 422-466, 819-859 |
| Configure | Pick channels from a list; set one sample rate and one voltage range for all of them; save or load as JSON | 193-252, 861-899, 1012-1115 |
| Profiles | Give each channel a name, scale, offset, units and on/off switch; save or load as JSON | 254-346, 541-616, 910-1010 |
| Calibrate | Capture (raw voltage, known value) points, fit a straight line, save scale and offset | 348-420, 650-801 |

**Recording.** Every Start opens a new `logs/measurement_<date>_<time>.csv` (1291-1302). There is no way to monitor without recording. Columns are time, then raw volts for each channel, then the scaled values. Units, sample rate and range are not saved in the file.

**Files.** Settings and profiles are JSON with a `format` name and `version: 1` (924-929, 1022-1031). Calibrations go in `calibrations.json` in whatever folder the program was started from (27-28).

**Not there:** triggers, sequencing, timed recordings, outputs, digital lines, counters, thermocouples or any input type other than voltage.

### How it uses NI-DAQmx

It uses very little of it, which makes a shared interface easy.

| Use | NI-DAQmx feature | Lines |
|---|---|---|
| Find devices and channels | `System.local().devices`, `ai_physical_chans`, chassis and slot properties | 422-483 |
| Network chassis | `add_network_device`, `reserve_network_device`, `unreserve_network_device` | 825-859 |
| Record | One task, `add_ai_voltage_chan` per channel, continuous sample clock, reads of 100 samples per channel | 1147-1182 |
| Calibration readout | A new one-sample task each time | 669-685, 698-710 |

`python/discover_daq.py` is a separate command-line device lister that only uses the discovery calls.

### Problems to fix during the merge

The first two were reproduced in the simulation below. The others were found by reading the code.

| Problem | Effect | Lines |
|---|---|---|
| **Data is dropped silently at high rates.** Recording and plotting share the window's thread. When it falls 100 blocks behind, the oldest block is thrown away before it reaches the file | Missing data with no error | 1184-1191, 1203-1258 |
| **Rates below 100 per second fail.** Each read waits for 100 samples but gives up after 1 s | Looks like an NI timeout | 32, 1174-1178 |
| **Closing the window leaves the program running** in the simulation. The likely cause is matplotlib's own hidden windows | Leftover Python processes | 126, 412, 1332-1338 |
| **Calibration can use an old voltage.** The last recorded value is never cleared, so after a recording the Calibrate tab keeps showing it and Capture saves it | Wrong scale and offset, with no warning | 669-670, 698-699, 1221 |
| **The default channel is `cDAQ1Mod1/ai0`**, but your saved logs show the real name is `cDAQ9189-1D391D8Mod1/...` | Start fails until channels are applied | 29 |
| **Idle polling.** The Calibrate tab opens a new NI task every 0.5 s from the window's own thread, starting at launch. Each channel change adds another timer | The window can freeze when the chassis is away | 650-685 |
| The rate you asked for is used for timestamps, not the rate NI actually set | Small time errors at some rates | 1150, 1180-1182 |
| Saved calibrations overwrite the scale and offset in a profile you load | The profile isn't what you saved | 641-648, 965 |
| Errors appear in a pop-up and are not written anywhere | Nothing to look at afterwards | 1211-1212 |

Three of the six logs in the repo contain only a header. One used the default channel name. The files don't show why the other two are empty. The three with data have no gaps; all ran at 1,000 scans/s.

### Simulated high-rate recording

AMADAQ's unchanged code, run on the desktop PC with a fake cDAQ that supplies samples in real time. Each run lasted 4 to 5 s, once per rate, with all five running at the same time. The cDAQ laptop's limits will differ.

| Channels x rate | Saved to file | Longest window freeze | Error shown |
|---|---|---|---|
| 2 x 50/s | 0% | 0.1 s | Timeout |
| 9 x 1,000/s | 100% | 0.2 s | None |
| 16 x 10,000/s | 100% | 4.2 s | None |
| 16 x 25,000/s | 48% | 6.8 s | None |
| 16 x 100,000/s | 12% | 6.8 s | None |

The fake cDAQ handed over every sample in the last four runs, so the loss happened inside AMADAQ. **Treat earlier high-rate AMADAQ recordings with care:** a jump in `time_seconds` marks missing data.

Two longer runs of 40 s at real rates lost nothing: 2 x 2,000/s, and 12 x 5,000/s (all planned channels at the fastest planned rate). So this data loss doesn't explain recordings that stop with an error at 2 kS/s.

**The stops match the Ethernet drops above.** The committed version also gives up after 1 s without data (line 1177), so even a 3-second drop ends a recording. The laptop's newer version waits longer and retries.

### Modules in the chassis

| Module | What it is | In AMADAQ today |
|---|---|---|
| NI 9205 | 32 single-ended or 16 differential voltage inputs sharing one converter | Works. Matches slot 1 in the logs |
| [NI 9220](https://www.ni.com/en/shop/hardware/voltage/model-ni-9220) | 16 voltage inputs sampled at the same time, up to 100 kS/s each | Works. Probably slot 2 in the logs |
| [NI 9375](https://download.ni.com/support/manuals/378026b.pdf) | 16 digital inputs and 16 digital outputs, 30 V | Not supported: AMADAQ only handles analog inputs. Nothing is connected to it now |

## 2. Merge plan

### Where the code should live

One repo: AMADAQ. The app covers both devices, one person maintains it, and a change to the shared interface can then be a single commit. pyDAQpad moves in with its history, then gets archived. `daqpad6016` never imports from the app, so it can be split out again if you want to publish it alone.

```
AMADAQ/
  amadaq/
    app.py              window and tabs
    plot.py             live plot
    session.py          start, stop, writes to disk on its own thread
    files.py            recordings, settings, profiles, calibrations
    devices/
      base.py           the shared interface
      daqpad6016.py     adapter around the driver
      cdaq.py           the only file that imports nidaqmx
      simulated.py      fake device for tests and for trying the GUI
  daqpad6016/           the USB driver, from pyDAQpad
  captures/ tools/ docs/ tests/
```

### Shared interface

```python
class Device:
    info        # name, model, serial, channels, ranges and modes per channel, rate limits
    def check(self, settings): ...               # returns settings with the actual rate, or a clear error
    def read(self, settings): ...                # short reading in volts, for Calibrate
    def record(self, settings, write, stop): ... # calls write(block) until stop is set
    def close(self): ...
```

- Range and input mode are set per channel. The 6016 supports that; the cDAQ backend passes the range to each `add_ai_voltage_chan`.
- Rate means scans per second in both. The 6016 shares 200 kS/s between its channels, so `check` must reject combinations that are too fast.
- On the cDAQ, each module gets its own rate, so a fast NI 9220 recording doesn't force the same rate on the NI 9205.
- For the planned tests: the two 5 kHz channels on the NI 9220, and the 100 Hz channels on the NI 9205 as a second NI task. Sample the slow channels faster and average them to cut noise. AMADAQ can't do this today, because it has one rate for everything.
- Channel names stay as they are for the cDAQ, so old profiles keep working. 6016 channels become `DAQPad6016-<serial>/ai0`.
- `nidaqmx` and `libusb1` are both optional. A PC with only a 6016 needs no NI software.

### Keep, change, drop

| Part | Decision |
|---|---|
| AMADAQ's tabs, profiles, calibration fit, JSON checks | Keep |
| Tkinter and matplotlib | Keep for now. Reduce the plot to a minimum and maximum per pixel column, and change toolkit only if a test shows it is too slow |
| Recording from the window's thread | Replace: the disk gets every block; the plot gets a copy and may skip |
| File format | 6016: pyDAQpad's `.bin` plus `.json`. cDAQ: let NI's driver [write its own TDMS file](https://github.com/ni/nidaqmx-python/blob/master/generated/nidaqmx/task/_in_stream.py) while the app reads a copy for the plot, so Python can't lose data. Add names, scale, offset and units to a JSON file for both |
| CSV | Make it an export, with an "also save CSV" tick box for short recordings |
| `daqpad6016.Board.record` | Small change: accept a stop signal. Today it ends only after `seconds` or on Ctrl+C (`board.py` 220-257), which a GUI can't use |
| Settings files | New version 2 with a range and mode per channel. Still load both existing formats |

On this PC, AMADAQ's way of writing CSV managed about 200,000 two-channel scans/s on its own. CSV isn't the main limit; sharing one thread with the plot is. A full NI 9220 makes 1.6 million samples/s, or 3.2 MB/s as 16-bit values, so binary files are the right default.

Exporting TDMS to CSV needs a reader. The usual one, npTDMS, is LGPL (not GPL): fine as a separate optional package, but don't copy its code in.

### Steps

| # | Step | Done when |
|---|---|---|
| 0a | Fix the Ethernet drops | Two 30-minute recordings, on charger and on battery, with no link loss in Windows' log |
| 0b | Back up the laptop's recordings and commit its newer AMADAQ code. Commit the open pyDAQpad changes | Both repos have nothing uncommitted, and the recordings exist in a second place |
| 1 | Bring pyDAQpad into AMADAQ with its history | Both sets of files are in one repo; the 6016 tests pass there; the old GUI still starts |
| 2 | Add the shared interface, the simulated device and separate recording | A simulated 16 x 100,000/s recording has every sample, even with the plot deliberately stalled |
| 3 | Add the cDAQ backend: automatic add and reserve, TDMS recording, an error log | After restarting both the computer and the chassis, the app records without NI MAX being opened; a 10-minute recording at your highest real rate has every sample; after unplugging the cable for 10 s it gives a clear message and can record again |
| 4 | Move the GUI onto the interface and fix the problems listed above | All five tabs work with the simulated device, old profile and settings files load, and closing the window ends the program |
| 5 | Add the 6016 backend | A battery reads the same in the GUI and the command line to within 1 mV; a 10-minute 200 kS/s recording from the GUI loses nothing; Stop works within 1 s |
| 6 | Archive pyDAQpad and update the README | A new PC can be set up for the 6016 from the README alone, with no NI software |

The cDAQ comes before the 6016 because its recordings are the ones stopping with errors. After that: NI 9375 support if you need it, timed recordings and start triggers (the 6016 driver has untested code for them), then several devices at once.

### Risks

| Risk | What to do |
|---|---|
| Two sessions editing the 6016 driver during the move | Do step 1 only when nobody else is working in pyDAQpad |
| The plot can't keep up | It gets its own copy of the data, so it can never affect the file |
| The cDAQ and 6016 have separate clocks | Don't present them as synchronized. Record separate files; line them up later with a shared pulse if needed |
| NI code hangs and takes the window with it | Run the cDAQ backend as a separate process the app can stop |
| Publishing the driver | Get legal advice first. pyDAQpad's plan says MIT, but the repo has no LICENSE file yet |

## 3. Should we replace NI-DAQmx for the cDAQ?

**Not now.** It might be possible, but the odds and the effort are much worse than for the 6016.

### How it differs from the 6016

| | DAQPad-6016 | cDAQ-9189 |
|---|---|---|
| Published manuals | Yes, for its chip family | None. NI's [list of supported hardware](https://www.ni.com/en/support/documentation/supplemental/18/measurement-hardware-driver-development-kit--mhddk--frequently-a.html) has no CompactDAQ, and says a device not listed has no documentation available |
| What we'd have to work out | A few unknown USB messages around known registers | Discovery, reservation, chassis setup, module setup, calibration, and the data stream |
| Different modules | One fixed set of inputs | Each module type may need its own work |
| Code sent to the device | Nothing that looks like firmware in our recordings | Possibly. See below |

### What is publicly known

- NI's [specifications](https://download.ni.com/support/manuals/376607a.pdf) list TCP ports 3580 and 31415 for normal use. Ports 80, 5353, 7865 and 8473 are for configuration only.
- An NI employee called port 31415 a [proprietary data streaming protocol](https://forums.ni.com/t5/Multifunction-DAQ/201388-quot-Network-device-not-reserved-for-this-host-quot/td-p/1810952). That was about the older cDAQ-9188.
- In 2011 NI said the 9188 protocol was [too complicated to document](https://forums.ni.com/t5/Linux-Users/cDAQ-9188-with-Linux/m-p/3438853), and mentioned patented technology in it.
- I found no open-source replacement. The closest is [cickok/cdaq-9188](https://github.com/cickok/cdaq-9188) (December 2026), which still installs NI's driver on Linux.
- That project reports that NI's driver includes [chip configuration files for the 9188](https://github.com/cickok/cdaq-9188/blob/HEAD/docs/how-it-works.md). If NI's software sends such a file to the 9189, we'd have to copy an NI file to replace it, and that would end the idea. I don't know whether it does.

That project also ran a debugger on NI's driver. We don't do that, so treat it as background and don't build on its code.

### Legal position

This is not legal advice.

- A [recent copy of NI's licence](https://it.polito.it/sites/default/files/2025-12/software_license_agreement_en.pdf) (hosted by a university) bars reverse engineering and attempts to discover the software's structure or "non-public APIs", except where the law overrides that. I haven't checked it against the version on your laptop.
- Recording traffic between your own devices doesn't open or decompile NI's software. Whether this clause covers it is unclear. The same doubt applies to the 6016 work.
- The cDAQ is the riskier case: with no manuals, almost everything would come from watching NI's software.
- A US appeals court has [enforced a licence clause like this](https://www.wilmerhale.com/en/insights/publications/shrink-wrap-licenses-and-reverse-engineering-april-16-2003). The EFF warns that [getting around encryption or login steps](https://www.eff.org/issues/coders/reverse-engineering-faq) is legally risky, so stop if we meet either.

### Doing without NI MAX

NI [explains the behaviour](https://knowledge.ni.com/KnowledgeArticleDetails?id=kA00Z000000kKJySAM&l=en-US): a USB chassis is reserved automatically after a restart, but an Ethernet one is not, so its modules don't show up. NI MAX's Self-Test fixes it only because it reserves the chassis. The app can make the same request itself.

1. **When the app starts:** add the chassis at its saved address if it's missing, reserve it, wait for the three modules, then show "ready". Keep retrying while the chassis powers up.
2. **If another computer holds it:** ask before [taking over the reservation](https://github.com/ni/nidaqmx-python/blob/master/generated/nidaqmx/system/device.py).
3. **Fix the addresses** of the chassis and the cDAQ laptop's Ethernet port, so the chassis is always in the same place. NI's [troubleshooting guide](https://knowledge.ni.com/KnowledgeArticleDetails?id=kA03q000000YGv1CAG&l=en-US) covers matching subnets and the firewall ports above.
4. **If a connection drops:** reserve again, which fixed short drops for [one user](https://forums.ni.com/t5/Multifunction-DAQ/201388-quot-Network-device-not-reserved-for-this-host-quot/td-p/1810952). Don't reset the device automatically: [another user](https://forums.ni.com/t5/Multifunction-DAQ/cDAQ-9185-network-error-recovery/td-p/4106656) found that it hung.
5. **Log every NI error code with its time.**

If other programs also need the chassis, a small Windows startup task could reserve it at every boot. Try the app on its own first. NI's driver stays installed, but nobody needs to open NI MAX day to day.

Options that help less:

| Option | Verdict |
|---|---|
| `nidaqmx` Python package | AMADAQ already uses it. It still needs NI-DAQmx installed |
| Smaller NI install | NI says [none of the "Additional items" are required](https://github.com/ni/nidaqmx-python#installation) for the Python package. Good for a new PC; not worth redoing on one that works |
| Bridge program such as NI's [gRPC Device Server](https://github.com/ni/grpc-device) | Keeps NI on one PC and lets others connect. It still sits on NI's driver, and adds another part that can fail |

### Smallest experiment that would settle it

**Not done. It needs your OK first**, because it records cDAQ traffic on the cDAQ laptop.

- **Record:** on the cDAQ laptop, reserve the chassis, then take 1,000 samples from one channel on a known battery. Do it twice, exactly the same. Save NI's raw sample values too.
- **Tool:** Windows' built-in `pktmon`, run as administrator. Nothing to install.
- **Changes:** none beyond a normal reservation and recording. NI's software does all the talking and we only listen.

| Question | Go on if | Stop if |
|---|---|---|
| Is the traffic readable? | Plain data | Encrypted or needs a login |
| Can we find the samples? | NI's raw values appear in order | They can't be found |
| Is a large file sent to the chassis? | No | Yes: probably NI's own code |
| Is it repeatable? | Both runs match apart from counters and times | They differ in ways we can't explain |

Any "stop" ends the idea. Four "go on" results would only show it's possible. The next decision would be whether to support one module type, probably the NI 9205, for reading only.

## 4. Thermocouples without separate amplifiers

A type K thermocouple gives about 41 µV per °C, so the input needs a small voltage range. It also needs a temperature sensor where the thermocouple wires meet the copper (the cold junction). The NI 9205, NI 9220 and DAQPad-6016 don't have that sensor built in. Today's setup uses amplifiers with a scale of 200 °C/V and an offset of -250 °C, which matches [AD8495](https://www.analog.com/en/products/ad8495.html)-type boards. Errors below are my calculations from NI's specifications, and leave out the thermocouple and the cold-junction sensor.

| Input | Smallest range | One step (type K) | Error from the input | Verdict |
|---|---|---|---|---|
| NI 9220 | ±10 V only | About 8 °C | - | No |
| [NI 9205](https://www.farnell.com/datasheets/4387207.pdf) | ±0.2 V | 0.16 °C | About 1.5 °C, plus 0.8 °C for each °C the module warms or cools | Workable, 16 channels, with a shorted channel to cancel the drift |
| DAQPad-6016 ([specifications](https://www.artisantg.com/info/ni_daqpad_6015_manual.pdf)) | ±0.05 V | 0.04 °C | About 1 °C, averaged | Good fit for thermal tests, 8 channels |
| [NI 9213](https://www.farnell.com/datasheets/4381302.pdf) | Made for thermocouples | Not compared | NI gives 0.8 °C typical for its cold junction | Simplest. 16 channels, up to 100 S/s each. [From about $2,529](https://www.ni.com/en/shop/hardware/temperature/model-ni-9213) new |

To use the 9205 or 6016:

- Wire each thermocouple as a differential pair into one screw-terminal block that stays at an even temperature.
- Fix one thermistor to that block and read it on a spare channel. One sensor serves every thermocouple there.
- Short one channel at the block and subtract its reading to remove offset and drift.
- Add a high-value resistor from the negative input to ground for thermocouples that aren't already grounded.
- Do the conversion in the app. The K and T formulas in `nidaqstuff/firmware/scxi-1100-bench/src/thermocouple.h` can be reused.

Channels aren't isolated from each other. Thermocouples touching metal at different voltages need care.

## 5. Open questions

Nobody was unplugging anything during the drops, but a loose cable is plausible.

1. Do the laptop's charger and the chassis share a power strip, generator or battery?
2. Are the 5 to 10 channels at 100 Hz the thermocouples, or other sensors?
3. Which thermocouple type, what temperature range, and how accurate must they be?
