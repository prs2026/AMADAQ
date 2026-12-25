# Trying the cDAQ on the real laptop

So far this version has only run against a stand-in for NI's driver. Do the steps in order, in PowerShell, from this folder on the cDAQ laptop. Stop at the first step that goes wrong and keep `recordings/amadaq.log`.

Nothing here changes the laptop's settings. The only change on the chassis is that this laptop reserves it. Back up the laptop's recordings and its uncommitted AMADAQ code first, and use a separate folder for this version. Close NI MAX and the old AMADAQ window.

The commands use `cDAQ9189-1D391D8`, with the NI 9205 in slot 5 and the NI 9220 in slot 2. The modules have been moved before: the NI 9205 was in slot 1 in October 2026 and in slot 5 in November. **Use the slots that step 2 shows.**

## Without the window

**1. The tests pass on this laptop**

```
python -m unittest discover -s tests
```

Ends with `OK`.

**2. No NI MAX after a restart.** Restart the laptop, wait for the chassis to be ready, then:

```
python -c "from amadaq.devices.cdaq import CDaq; rows, notes = CDaq.find(); [print(r.name, r.model, r.slot, len(r.channels)) for r in rows]; print(notes)"
```

Within about 15 seconds it lists the chassis, the NI 9205 with 32 channels, the NI 9220 with 16 and the NI 9375 with 0. The last line is `[]`. Run it again: same list, faster.

**3. What NI says about each module**

```
python -c "from nidaqmx.system import System; [print(d.name, d.product_type, d.ai_voltage_rngs, d.ai_max_single_chan_rate, d.ai_max_multi_chan_rate, d.ai_min_rate) for d in System.local().devices if len(d.ai_physical_chans)]"
```

Write the numbers down. Expected: the NI 9205 has 0.2, 1, 5 and 10 V and 250,000 samples per second in total. The NI 9220 has 10 V and 100,000 per channel.

**4. A known voltage.** Connect a battery to one NI 9205 channel (single-ended) and one NI 9220 channel (differential), then use those channel numbers:

```
python -c "from amadaq.devices.cdaq import CDaq; from amadaq.devices import Input; print(CDaq().read([Input('cDAQ9189-1D391D8Mod5/ai0'), Input('cDAQ9189-1D391D8Mod2/ai0')]))"
```

Both match a multimeter.

**5. The actual rate.** 70,001 per second isn't possible exactly:

```
python -c "from amadaq.devices.cdaq import CDaq; from amadaq.devices import Input; print([CDaq().check([Input('cDAQ9189-1D391D8Mod2/ai0')], r) for r in (100, 5000, 70001)])"
```

Prints 100 and 5000, then a number close to but not exactly 70001. If it prints exactly 70001, timestamps at odd rates are slightly wrong: report it.

## With the window

```
python -m amadaq
```

**6. Planned test.** On the Profiles tab set two NI 9220 channels to 5000 and five to ten NI 9205 channels to 100. Record for 10 minutes, then press Stop.

- The values on the Monitor tab start within a few seconds and keep moving, also at 100 per second.
- Stop finishes within about a second.

Then check the newest recordings:

```
python -c "import glob; from amadaq import files; [print(p, i['rate'], len(d), round(len(d)/i['rate'], 2), 's', i['gaps']) for p in sorted(glob.glob('recordings/*.json'))[-2:] for i, d in [files.load(p)]]"
```

Two recordings, both within about a second of the time you recorded, each ending in `[]` (no gaps).

**7. Cable out for 3 seconds.** Start the same recording. After a minute, unplug the Ethernet cable for 3 seconds, plug it back in, and record for another minute.

- Status shows "Interrupted, trying again", then "Running" without any action.
- The command from step 6 shows the gap in both recordings, or no gap at all if NI's driver bridged it.
- Note every NI error number in `amadaq.log`, and how long it took to carry on.

**8. Cable out for 30 seconds.** The same. Also press Stop once while the cable is out, and note how long it takes. More than 10 seconds means a call into NI's driver is hanging.

**9. Chassis power off for 30 seconds.** The same as step 8.

**10. Cable out while idle.** With nothing recording, unplug the cable for 30 seconds and plug it back in. Wait 15 seconds, then press Record. It records, without NI MAX or Refresh.

**11. Too many rates.** Only if there are four analog modules: give each its own rate and press Record. Three record, and the fourth says that more than three rates were asked for. With the present modules, skip this.

**12. The Ethernet drops.** Record for 30 minutes on the charger and 30 minutes on battery without touching any cable. Compare the gaps with the link losses in Windows' log.

## What to send back

`amadaq.log`, the output of steps 2 to 6, and the notes from steps 7 to 10.
