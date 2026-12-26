# Before you wire

## Rules

1. **Switch off** the sensor supply and the DAQ before changing wires.
2. **Know the supply voltage and pinout** of a powered sensor before connecting it. If you aren't sure, see [identifying an unknown transducer](pressure-transducers.md#identify-an-unknown-transducer).
3. **Stay within the input limits.** Voltages are measured from the DAQ's ground, including on the − wire:

| DAQ | Largest signal it can read |
|---|---|
| DAQPad-6016 | ±10 V. Keep every input within ±11 V of ground |
| cDAQ NI 9205 and NI 9220 | ±10 V. Keep every input within ±10 V of COM |

4. **Give every signal one path to ground.** A sensor with no ground connection drifts out of range. One grounded in two places picks up noise.
5. **Never short a bridge sensor's − signal to ground.** It sits at about half the supply voltage. This is the opposite of a thermocouple.

## Is the signal grounded or floating?

| Source | Kind | What to do with the − signal |
|---|---|---|
| Thermocouple not touching metal, battery, isolated output | Floating | Connect it to ground: directly on the 6016, or through 1 MΩ on the cDAQ |
| Sensor or amplifier whose supply − is already tied to the DAQ ground | Grounded | Connect it to the − input only |
| Bridge with its supply − tied to the DAQ ground | Grounded | Connect it to the − input only |
| Thermocouple welded or clamped to grounded metal | Grounded | Connect it to the − input only |

## Checklist before a test

- [ ] Each wire tugged gently, no loose strands
- [ ] Labels on both ends match the [channel map](channel-map.md)
- [ ] The right profile is loaded in AMADAQ, and **Apply to Monitor** clicked
- [ ] Every channel shows a believable value at rest: room temperature, or zero load
- [ ] Every sensor responds: warm each thermocouple tip, push on each load cell
- [ ] A short recording made, and its file opened
