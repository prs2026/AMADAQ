# Trying the cDAQ on the real laptop

So far this version has only run against a stand-in for NI's driver. Do the steps in order, in PowerShell, from this folder on the cDAQ laptop. Stop at the first step that goes wrong and keep `recordings/amadaq.log`.

Nothing here changes the laptop's settings. The only change on the chassis is that this laptop reserves it. Back up the laptop's recordings and its uncommitted AMADAQ code first, and use a separate folder for this version. Close NI MAX and the old AMADAQ window.

The commands use `cDAQ9189-1D391D8`, with the NI 9375 in slot 3, the NI 9220 in slot 4 and the NI 9205 in slot 5, as found on 2026-12-25. If a module moves, use the slots that step 2 shows.

## Results so far, 2026-12-25

| Step | Result |
|---|---|
| 1 | All 51 tests passed on the laptop |
| 2 | The laptop had restarted and only the chassis was listed. The app reserved it in 8.8 s and all three modules appeared, without NI MAX. **Not tried: the chassis losing power too** |
| 3 | As expected: NI 9205 has 0.2, 1, 5 and 10 V and 250,000 samples/s in total. NI 9220 has 10 V, 100,000/s per channel, and differential only |
| 5 | 100, 5000 and 70052.5394 |
| 6, short version | 2 channels at 5,000/s with 8 at 100/s for 40 s, then 16 at 100,000/s for 15 s: no gaps or errors. Run without the window |
| Extra | Reserving again during a recording disturbed nothing. After unreserving during a recording, both rates carried on 11 s later with the gap noted and the times correct. The error was -88710 |

The two rates started 0.01 s apart in one recording and 1 s apart in another. Their start times in the `.json` files are correct either way.

### The user's tests, and reconnection times

A 13-minute recording of 2 channels at 1,000/s had two gaps, both caused on purpose. No unexpected link losses in Windows' log from 15:25 to 16:09.

| Cause | Link away | Back after the link returned | Why |
|---|---|---|---|
| Cable out | 8 s | 20 s | NI's reserve call was made while the cable was out, and hung for 13 s. Then a second one took 9 s |
| Link lost twice 19 s apart, as when the chassis restarts | 22 s in all | 30 s | The same: hung for 21 s, then 9 s |

**Changed after that:** the app first checks that the chassis answers on port 3580 (it does within 14 ms), and only then calls NI. While it's away, the app checks about once a second.

Measured with the new version, switching the laptop's port off for about 8 s:

| Part | Time |
|---|---|
| Port on until the chassis can be reached | 18 s. The link takes about 3 s and the laptop is ready after 6 s. The chassis itself doesn't answer until 18 s |
| NI reserving the chassis and the recording starting | 13 s |

- **A fixed address on the laptop's port didn't help.** It was set on 2026-12-25 (169.254.171.141, mask 255.255.0.0) and the time stayed at 18 s. To undo it, run as administrator: `netsh interface ipv4 set address name="Ethernet" dhcp`
- **Untested idea:** the chassis may be looking for an address each time its link returns. A fixed address on the chassis might save up to about 11 s.
- **Link lost while idle:** NI still lists the modules, but starting used to hang. The app now reserves at every start, which takes 0.1 s if nothing was lost. After a loss, it started by itself in 13 s.
- **Not measured:** the new version with a real cable pull.
- **Reserving can't be skipped.** Without it, NI hung for 15 s and then failed with -88708, and the chassis needed over a minute to settle.
- **After a failed attempt** the chassis may accept a reservation but show no modules for a while. Waiting a minute and trying again fixed it.

Still to do: step 4 results, and 30 minutes each on the charger and on battery (step 12).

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
python -c "from amadaq.devices.cdaq import CDaq; from amadaq.devices import Input; print(CDaq().read([Input('cDAQ9189-1D391D8Mod5/ai0'), Input('cDAQ9189-1D391D8Mod4/ai0')]))"
```

Both match a multimeter.

**5. The actual rate.** 70,001 per second isn't possible exactly:

```
python -c "from amadaq.devices.cdaq import CDaq; from amadaq.devices import Input; print([CDaq().check([Input('cDAQ9189-1D391D8Mod4/ai0')], r) for r in (100, 5000, 70001)])"
```

Prints 100 and 5000, then a number close to but not exactly 70001. If it prints exactly 70001, timestamps at odd rates are slightly wrong: report it.

## With the window

```
python -m amadaq
```

**6. Planned test.** On the Configure tab set two NI 9220 channels to 5000 and five to ten NI 9205 channels to 100. Record for 10 minutes, then press Stop.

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
