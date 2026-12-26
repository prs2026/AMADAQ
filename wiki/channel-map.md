# Channel map

What is connected where. **Update this whenever you change the wiring.** Lines marked ❓ need someone to check them.

## cDAQ-9189

| Channel | Sensor | Location on the stand | Settings | Last checked |
|---|---|---|---|---|
| Mod5/ai5 | Type K, amplifier board, `tcleft` | ❓ | Scale 200, Offset −250 | 2026-12-26, ice water. ❓ Which of the two was tested |
| Mod5/ai22 | Type K, amplifier board, `tcright` | ❓ | Scale 200, Offset −250 | ❓ |
| Mod5/ai20 | ❓ Unknown sensor with a saved calibration | ❓ | Scale −499.17, Offset 43.63 | 2026-11-19 |

## DAQPad-6016, serial 00E099DB

Bench setup, not on the stand.

| Channel | Sensor | Location | Settings | Last checked |
|---|---|---|---|---|
| ai1 | Type K | Bench | `type K`, `diff`, 0.05, Terminals = ai2 | 2026-12-26, ice water |
| ai2 | 10 kΩ thermistor | At the 6016's screws | `10k thermistor`, `nrse` | 2026-12-26 |
| ai3 | ST3500-7500A-114 pressure | Bench | `linear`, `diff`, 10. **Not calibrated** | 2026-12-26, powers up |

## Blank row to copy

```
| ModX/aiY | Sensor, serial number | Where it is | Scale, Offset, mode, range | Date, how |
```
