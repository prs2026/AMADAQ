# SCXI chassis

**AMADAQ can't record from SCXI yet.** Our interface card is still in design. The scales below are for reference.

## Inputs and modes

| Module | Channels | Bandwidth | Terminal block | Use for |
|---|---|---|---|---|
| SCXI-1102 | 32 | 2 Hz | SCXI-1303 | Thermocouples |
| SCXI-1102B | 32 | 200 Hz | SCXI-1303 or 1300 | Thermocouples, voltages up to ±10 V |
| SCXI-1121 | 4 | 4 Hz or 10 kHz, by jumper | SCXI-1321 | Strain gauges, load cells, other bridges |

- **Power off the chassis before fitting or removing a terminal block.**
- Module output = input × gain. Divide any scale by the gain.
- The SCXI-1102 and 1102B can't power a sensor. The 1303's +5 V is only for open-thermocouple detection.
- The SCXI-1121 supplies 3.333 V (28 mA maximum) or 10 V (14 mA maximum) per channel. Use 3.333 V, the factory setting, for 120 Ω and 350 Ω bridges.
- The SCXI-1321 needs an SCXI-1121 of revision C or later.

**SCXI-1303 resistor packs:** with the 1102 or 1102B, keep the 10 MΩ packs, marked **106**. They reference floating sources to ground. **Never use the 10 Ω packs, marked 100, with grounded sensors:** they can burn out and damage the block.

## Thermocouples

SCXI-1102 or 1102B with SCXI-1303. The 1303 has a built-in cold-junction sensor.

> **Our white/red type K extension wire: white is −, red is +**, the reverse of US colors. See [polarity](sensor-basics.md#thermocouple-polarity).

| From | To |
|---|---|
| Thermocouple + | CH+ |
| Thermocouple − | CH− |

## Thermistors

SCXI-1102B with SCXI-1303 at gain 1, and a regulated 5 V supply. Not needed for cold-junction compensation.

| From | To |
|---|---|
| Supply + | 10 kΩ resistor |
| Resistor, other end | CH+ and the thermistor |
| Thermistor, other end | CH− and supply − |

## Strain gauges

SCXI-1121 with SCXI-1321. The module provides excitation and half-bridge completion. See [strain gauge bridges](sensor-basics.md#strain-gauge-bridges) for resistor selection and general notes.

| From | Quarter bridge | Half bridge | Full bridge |
|---|---|---|---|
| EX+ to CH+ | Gauge | Compression gauge | Wire as a [load cell](#load-cells) |
| CH+ to EX− | Completion resistor, same value as the gauge | Tension gauge | |
| CH− | Leave open | Leave open | |
| Completion jumpers | Enabled | Enabled | Disabled (factory setting) |
| Scale, µε per volt | −4,000,000 ÷ (GF × V × gain) | 2,000,000 ÷ (GF × V × gain) | 1,000,000 ÷ (GF × V × gain) |

GF is the gauge factor and V the excitation. The quarter-bridge scale is negative because tension lowers the signal in this circuit. GF 2, 3.333 V, gain 1: `-600060`.

| Channel | Completion jumpers (1121) | Offset-null trimmer (1321) |
|---|---|---|
| 0 | W1, W2 | R1 |
| 1 | W17, W18 | R2 |
| 2 | W27, W28 | R14 |
| 3 | W39, W40 | R15 |

- Jumper positions are in the completion network table of the [SCXI-1121 manual](https://www.artisantg.com/info/ni_scxi1121_manual.pdf). Gain and filter are also set by jumper.
- **Zero:** after a 10-minute warm-up at no load, adjust the trimmer for 0 V output. Its range is about ±2.5 mV with a 120 Ω gauge at 3.333 V.
- **Shunt calibration:** the 1321's 301 kΩ resistor simulates −199 µε on a 120 Ω quarter bridge with GF 2.

## Load cells

SCXI-1121 with SCXI-1321, completion jumpers disabled.

| From | To |
|---|---|
| + excitation | EX+ |
| − excitation | EX− |
| + signal | CH+ |
| − signal | CH−. **Never ground this** |

- Scale = capacity ÷ (sensitivity in V/V × excitation × gain). 1000 lbf, 3 mV/V, 3.333 V, gain 500: `200`.
- Unknown wire colors: [find the wires of a bridge](sensor-basics.md#find-the-wires-of-a-bridge).

## 0–5 V automotive pressure transducers

SCXI-1102B with SCXI-1303 at gain 1, and a regulated 5 V supply. Most output 0.5–4.5 V, so check the datasheet for the output span and wire colors.

| From | To |
|---|---|
| +5 V wire | Supply +. **Never 12 V** |
| Ground wire | Supply − and CH− |
| Signal wire | CH+ |
| Supply − | Chassis ground |

| Output | Scale | Offset | 500 psi example |
|---|---|---|---|
| 0.5–4.5 V | Full scale ÷ 4 | −(full scale ÷ 8) | `125`, `-62.5` |
| 0–5 V | Full scale ÷ 5 | 0 | `100`, `0` |

- **Ratiometric sensors** (most of them): multiply Scale by 5 ÷ measured supply. At 5.04 V, `125` becomes `124`.
- A 0.5–4.5 V sensor near 0 V has no supply or a broken wire. Near 5 V usually means an open ground.

## ST3500 pressure transducers

ST3500-7500A-114: 0–7500 psi absolute, 12 V, 8 mA. **Never exceed 18 V.** SCXI-1102B with SCXI-1303 at gain 1, and an external 12 V supply.

| Pin | To |
|---|---|
| A, + supply | 12 V supply +, current limit 50 mA |
| B, + signal | CH+ |
| C, − signal | CH− |
| D, − supply | Supply − |
| E, F | Leave open |

- Scale: `1500` psi/V if full output is 5 V, `750` if 10 V.
- **The pinout and output span aren't confirmed by the manufacturer.** [Calibrate](calibration.md) before trusting a reading.
- Accuracy and pin checks: [ST3500 pinout](sensor-basics.md#st3500-pinout).

## Other pressure transducers

**Bridge (mV/V):** wire as a [load cell](#load-cells), with full-scale pressure as the capacity. Stellar's [ST150](https://www.stellartech.com/media/ST150.pdf) uses A + excitation, B + signal, C − signal, D − excitation.

**Voltage output and 4–20 mA:** SCXI-1102B with SCXI-1303 at gain 1.

| From | Voltage output | 4–20 mA, with a 250 Ω precision shunt |
|---|---|---|
| CH+ | Output | Transducer − and shunt |
| CH− | Output ground | Shunt, other end, and supply − |

| Output | Scale | Offset |
|---|---|---|
| 0–5 V | Full scale ÷ 5 | 0 |
| 0–10 V | Full scale ÷ 10 | 0 |
| 1–5 V or 4–20 mA | Full scale ÷ 4 | −(full scale ÷ 4) |

## Good to know

- Our card design and the module control protocol are in the private nidaqstuff repo.
- [SCXI-1303 guide](https://www.apexwaves.com/pdf/manuals/SCXI-1303/scxi-1303-32-channel-isothermal-terminal-block-installation-guide-and-specifications.pdf)
