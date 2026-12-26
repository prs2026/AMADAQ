# Pressure transducers

> **Safety:** the sensor, fittings, hoses and reference gauge must all be rated for the test pressure. Don't rely on an uncalibrated sensor to tell you a line is safe to open. Don't use surplus sensors with oxygen unless they've been properly cleaned.

## Which type is it?

| Type | Output | Supply |
|---|---|---|
| [Bridge](#bridge-mvv) | A few mV per volt of supply | 5–10 V |
| [Voltage output](#voltage-output) | 0–5 V, 1–5 V or 0–10 V | Often 8–36 V. Check the datasheet |
| [4–20 mA](#420-ma) | Current | Often 9–36 V. Check the datasheet |

### Identify an unknown transducer

1. Search for the part number. Look for the output, supply voltage and pinout.
2. With **nothing connected**, measure resistance between the pins:

| Reading | Likely type |
|---|---|
| Two pairs at about 350 Ω, and about 260 Ω between neighbours | Bridge. The two 350 Ω pairs are supply and signal |
| Open or many kΩ | Built-in electronics |

3. If it has built-in electronics, ask the maker for the pinout and supply voltage. Give them the serial number.
4. For the first power-up, use a bench supply with its current limit set to about 50 mA.

## Our ST3500-7500A-114

Stellar Technology, 0–7500 psi absolute. **Status:** it runs at 12 V and draws 8 mA. It is **not calibrated**, and a response to pressure isn't proven yet.

| Pin | Function | Connect to |
|---|---|---|
| A | + supply | Bench supply +, 12 V. **Never above 18 V** |
| B | + signal | AI 3 on the 6016 |
| C | − signal | AI 11, plus a 10–100 kΩ resistor from AI 11 to AI GND |
| D | − supply | Bench supply − |
| E, F | Unknown | Leave open |

The pinout comes from a related model and matches what we measured. The maker hasn't confirmed it.

**AMADAQ:** Sensor `linear`, Mode `diff`, Range `10`, Units `psi`. The scale is `1500` if full output is 5 V, or `750` if it is 10 V. We don't know which, so [calibrate it](calibration.md).

**Not suited to low pressure:** the datasheet accuracy is ±15 psi, and the zero can be off by ±75 psi before correction.

Datasheet: [Stellar ST35XX](https://www.stellartech.com/media/ST35XX.pdf)

## Bridge (mV/V)

Not tried yet. Example on the DAQPad-6016:

| From | To |
|---|---|
| + supply | A steady 5–10 V supply |
| − supply | Supply −, and AI GND |
| + signal | AI 3 |
| − signal | AI 11. **Don't connect it to AI GND** |

**AMADAQ:** Mode `diff`, Range `0.05`, Scale = full pressure ÷ (sensitivity in V/V × supply volts).

Example: 500 psi, 3 mV/V, 5 V supply: 500 ÷ (0.003 × 5) = `33333`.

Stellar's ST150 uses A = + supply, B = + signal, C = − signal, D = − supply ([datasheet](https://www.stellartech.com/media/ST150.pdf)). Its maximum supply is 15 V.

## Voltage output

Not tried yet.

| From | DAQPad-6016 | cDAQ NI 9205 | cDAQ NI 9220 |
|---|---|---|---|
| Output | AI 3 | An AI input | AI+ |
| Output ground | AI 11 | COM | AI− |
| Supply − | AI GND | COM | COM |
| Mode | `diff` | `rse` | `diff` |

**AMADAQ:** Scale = full pressure ÷ output span in volts. For 1–5 V, the span is 4 V and Offset = −(full pressure ÷ 4).

If the output is isolated from the supply, connect output − to ground through 1 MΩ on the cDAQ, or 10–100 kΩ on the 6016.

## 4–20 mA

Not tried yet. A 250 Ω precision resistor turns the current into 1–5 V.

| From | To |
|---|---|
| Supply + | Transducer + |
| Transducer − | Resistor, and the DAQ's + input |
| Other end of the resistor | Supply −, the DAQ's − input, and the DAQ's ground |

**AMADAQ:** Scale = full pressure ÷ 4, and Offset = −(full pressure ÷ 4). A reading near 0 V means a broken wire or no power.
