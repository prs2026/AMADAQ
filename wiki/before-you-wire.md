# Before you wire

1. Power off the sensor supply and the DAQ before changing wiring.
2. Confirm the sensor's excitation voltage and pinout. If unknown, see [identify an unknown pressure transducer](sensor-basics.md#identify-an-unknown-pressure-transducer).
3. Stay within the input limits. They apply to both the + and − inputs, relative to DAQ ground:

| DAQ | Maximum signal | Maximum input voltage to ground |
|---|---|---|
| DAQPad-6016 | ±10 V | ±11 V |
| cDAQ NI 9205, NI 9220 | ±10 V | ±10 V (to COM) |

4. Give each signal exactly one ground reference. With none, the input drifts out of range. With two, you get a ground loop.
5. Never ground the − signal of a bridge. It sits at about half the excitation voltage.

## Ground reference

| Source | Type | − signal |
|---|---|---|
| Ungrounded thermocouple, battery, isolated output | Floating | Needs a ground reference: see your DAQ's page |
| Sensor, amplifier or bridge powered from a supply tied to DAQ ground | Grounded | To the − input only |
| Thermocouple in contact with grounded metal | Grounded | To the − input only |

## Pre-test checklist

- [ ] Terminations tug-tested, no loose strands
- [ ] Both cable ends labeled to match the AMADAQ channel labels
- [ ] Correct profile loaded and **Apply to Monitor** clicked
- [ ] Every channel plausible at ambient or zero load
- [ ] Every sensor responds to a stimulus
- [ ] Short test recording made and opened
