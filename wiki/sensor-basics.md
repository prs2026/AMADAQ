# Sensor basics

Wiring for each DAQ: [DAQPad-6016](daqpad-6016.md), [cDAQ](cdaq.md), [SCXI](scxi.md).

> **Safety:** the sensor, fittings, hoses and reference gauge must all be rated for the test pressure. Do not rely on an uncalibrated sensor to show that a line is safe to open. Do not use surplus sensors with oxygen unless they are properly cleaned.

## Thermocouple polarity

| Wire | − | + |
|---|---|---|
| **Our white/red type K extension** | **White** | **Red** |
| US type K | Red | Yellow |
| US type T | Red | Blue |

- On a standard plug, the wider pin is −.
- The negative leg of type K is slightly magnetic. The positive leg is not.
- Extension wire reversed at both ends still tracks the tip, but adds an offset.
- **Plug test:** warm the plug in your hand. The reading should barely move. If it drops, the extension wire is reversed or the wrong type.

Run matching extension wire from the plug to the DAQ or amplifier. Copper in between causes errors.

## Ice water check

1. Use plenty of crushed ice with a little water, and stir.
2. Keep the tip among the ice, away from the sides and bottom.
3. Do not touch the DAQ's screws for 10 minutes beforehand.
4. The reading should settle within about 2 °C of zero.
5. Subtract the remaining error from **Offset**: if it reads −1 °C, add 1.

## Strain gauge bridges

| Bridge | Active gauges | Completion resistors |
|---|---|---|
| Quarter | 1 | 3 |
| Half | 2 | 2 |
| Full | 4 | 0 |

- Completion resistors have the same value as the gauge (120 Ω or 350 Ω), 0.1 % or better, low temperature drift, and mounted close to the DAQ. 350 Ω gauges heat less and draw less current; prefer them.

Quarter bridge (R1, R2 and R3 are completion resistors):

```
                  Excitation +
                      o
                     / \
            R1      /   \      R2
                   /     \
    Signal +      o       o      Signal −
                   \     /
         Gauge      \   /     R3
                     \ /
                      o
                  Excitation −
```

| Part | From | To |
|---|---|---|
| R1 | Excitation + | Signal + |
| Gauge | Signal + | Excitation − |
| R2 | Excitation + | Signal − |
| R3 | Signal − | Excitation − |

- Tension reads positive with this wiring. To reverse the sign, swap the two signal wires.
- **Half bridge, bending:** gauge 1 (tension) takes the Gauge position. Gauge 2 (compression) takes the R1 position.
- **Full bridge:** tension gauges go in the Gauge and R2 positions (opposite arms). Compression gauges go in the R1 and R3 positions. Wire it like a load cell: see [Find the wires of a bridge](#find-the-wires-of-a-bridge).
- **Three-wire gauge** (cancels lead resistance; use for long leads): two wires go to the same end of the gauge, one to R1 and one to signal +. The third wire goes to excitation −.

**Scale** in µε (microstrain). GF is the gauge factor on the gauge packet (about 2). V is the excitation voltage measured at the bridge. Without an amplifier:

| Bridge | Scale | Example, GF 2, 5 V |
|---|---|---|
| Quarter | 4,000,000 ÷ (GF × V) | `400000` |
| Half, bending | 2,000,000 ÷ (GF × V) | `200000` |
| Full, bending, 4 active gauges | 1,000,000 ÷ (GF × V) | `100000` |

- With amplifier gain G, divide the scale by G.
- Quarter bridge, GF 2, 5 V: 1000 µε gives 2.5 mV of output.

**Zeroing**

- The unloaded reading is often hundreds of µε, because the resistors do not match exactly. Power the gauge for 10 minutes first.
- AMADAQ has no zero button. Read the value at rest with Offset `0`, then enter the opposite of that reading as Offset.

**Warnings**

- **Never ground signal −.** It sits at about half the excitation voltage.
- Temperature moves a quarter bridge. Half and full bridges cancel much of it.

## Find the wires of a bridge

Colors vary, so use the datasheet if there is one. Otherwise, measure resistance with nothing connected:

- The two pairs with the highest readings, often about 350 Ω each, are excitation and signal. On many load cells the excitation pair reads slightly higher.
- Inverted reading: swap the two signal wires.
- A bare or braided wire is the shield. Ground it at the DAQ end only.

## Identify an unknown pressure transducer

| Type | Output | Excitation |
|---|---|---|
| Bridge | A few mV per volt of excitation | 5–10 V |
| 0–5 V automotive | usually 0.5–4.5 V, ratiometric | 5 V |
| Voltage output | 0–5 V, 1–5 V or 0–10 V | Often 8–36 V. Check the datasheet |
| 4–20 mA | Current | Often 9–36 V. Check the datasheet |

1. Search for the part number. Look for the output, excitation voltage and pinout.
2. With **nothing connected**, measure resistance between the pins:

| Reading | Likely type |
|---|---|
| Two pairs at about 350 Ω, and about 260 Ω between adjacent pins | Bridge. The two 350 Ω pairs are excitation and signal |
| Open or many kΩ | Built-in electronics |

3. With built-in electronics, ask the maker for the pinout and excitation voltage. Give them the serial number.
4. For the first power-up, use a bench supply with its current limit set to about 50 mA.

## ST3500 pinout

Our ST3500-7500A-114: Stellar Technology, 0–7500 psi absolute. Runs at 12 V and draws 8 mA. Never above 18 V.

| Pin | Function |
|---|---|
| A | + excitation |
| B | + signal |
| C | − signal |
| D | − excitation |
| E, F | Leave open |

- The pinout comes from a related model. The maker has not confirmed it.
- Check: B to C is about 62 kΩ with nothing connected, and every other pair is open.
- Scale: 1500 psi/V if full output is 5 V, 750 psi/V if 10 V. The output span is unknown, so [calibrate](calibration.md) before trusting a reading.
- Absolute sensor: reads about 14.7 psi with nothing attached. Accuracy is ±15 psi, and the zero can be off by ±75 psi before correction, so it is not suited to low pressure.
- Datasheet: [Stellar ST35XX](https://www.stellartech.com/media/ST35XX.pdf)
