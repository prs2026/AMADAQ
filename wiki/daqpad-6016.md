# DAQPad-6016

For medium-rate load and thermal tests. Best choice for millivolt signals (±0.05 V range).

## Inputs and modes

**Use the terminal names printed on the unit.** Older NI manuals show a wrong pinout.

| AMADAQ mode | + input | − input | Channels |
|---|---|---|---|
| `diff` (`auto` selects this) | AI 0–7 | AI 8–15: + number plus 8 | 8 |
| `nrse` | AI 0–15 | AI SENSE, common to all | 16 |

- Modes can be mixed. A `diff` channel uses two inputs.
- For `nrse`, connect AI SENSE to AI GND.
- Ranges: ±10, ±5, ±0.5 and ±0.05 V. Keep all inputs within ±11 V of AI GND.
- Aggregate sample rate: 200 kS/s across all channels.

Below, AI n is any free input from AI 0 to AI 7, and AI n+8 is its pair (AI 3 and AI 11, for example).

**To configure a channel:** on the Configure tab, set **Sensor** first, because it resets the other fields. Enter the settings below, click **Update Mapping**, then **Apply to Monitor**.

## Thermocouples

> **Our white/red type K extension wire: white is −, red is +**, the reverse of US colors. See [polarity](sensor-basics.md#thermocouple-polarity).

| From | To |
|---|---|
| Thermocouple + | AI n |
| Thermocouple − | AI n+8 |
| AI n+8 | AI GND, short jumper. Omit if the junction touches grounded metal |

Cold-junction compensation: mount a [thermistor](#thermistors) against the DAQ's screw terminals and cover both with foam or tape.

| Sensor | Mode | Range | Terminals |
|---|---|---|---|
| `type K` or `type T` | `diff` | `0.05` | The thermistor's channel |

- 60 Hz noise: use a 100-sample moving average at 1000 S/s.
- Verify with the [ice water check](sensor-basics.md#ice-water-check).

## Thermistors

10 kΩ at 25 °C, β = 3950.

| From | To |
|---|---|
| +5 V | 10 kΩ resistor |
| Resistor, other end | AI n and the thermistor |
| Thermistor, other end | AI GND |
| AI SENSE | AI GND |

| Sensor | Mode | Range |
|---|---|---|
| `10k thermistor` | `nrse` | `10` |

- Expect about 2.7 V at room temperature, falling as it warms.
- The conversion assumes exactly 5 V. Our 5.04 V output makes it read about 0.4 °C low.

## Strain gauges

Quarter bridge shown. See [strain gauge bridges](sensor-basics.md#strain-gauge-bridges) for the diagram, resistor selection, half and full bridges, and three-wire gauges.

| From | To |
|---|---|
| Excitation +: +5 V terminal, or a stable bench supply up to 10 V | R1 and R2 |
| AI n | R1 and gauge |
| AI n+8 | R2 and R3. **Never ground this** |
| AI GND, and bench supply − if used | Gauge and R3 |

| Sensor | Mode | Range | Units | Scale (quarter bridge) | Offset |
|---|---|---|---|---|---|
| `linear` | `diff` | `0.05` | `µε` | 4,000,000 ÷ (GF × V) | [Zero it](sensor-basics.md#strain-gauge-bridges) at no load |

- GF is the gauge factor and V the measured excitation. GF 2 at 5 V: `400000`.
- Half bridge: halve the scale. Full bridge: quarter it.
- Resolution is about 0.6 µε at GF 2 and 5 V, before noise.

## Load cells

| From | To |
|---|---|
| + excitation | Stable 5–10 V supply, within the cell's rating |
| − excitation | Supply − and AI GND |
| + signal | AI n |
| − signal | AI n+8. **Never ground this** |
| Shield | AI GND, at the DAQ end only |

| Sensor | Mode | Range | Scale |
|---|---|---|---|
| `linear` | `diff` | `0.05` | Capacity ÷ (sensitivity in V/V × excitation) |

- 1000 lbf, 2 mV/V, 10 V: `50000`.
- Output is proportional to excitation. Calibrate and test with the same supply.
- Unknown wire colors: [find the wires of a bridge](sensor-basics.md#find-the-wires-of-a-bridge).

## 0–5 V automotive pressure transducers

Three-wire, 5 V supply. Most output 0.5–4.5 V, so check the datasheet for the output span and wire colors.

| From | To |
|---|---|
| +5 V wire | +5 V terminal. **Never 12 V** |
| Ground wire | AI GND |
| Signal wire | AI n |
| AI n+8 | AI GND, at the same terminal as the ground wire |

| Output | Sensor | Mode | Range | Scale | Offset | 500 psi example |
|---|---|---|---|---|---|---|
| 0.5–4.5 V | `linear` | `diff` | `5` | Full scale ÷ 4 | −(full scale ÷ 8) | `125`, `-62.5` |
| 0–5 V | `linear` | `diff` | `10` | Full scale ÷ 5 | 0 | `100`, `0` |

- **Ratiometric sensors** (most of them): multiply Scale by 5 ÷ measured supply. At 5.04 V, `125` becomes `124`.
- More than 8 sensors: use `nrse`, with each signal on any AI and AI SENSE to AI GND.
- A 0.5–4.5 V sensor near 0 V has no supply or a broken wire. Near 5 V usually means an open ground.

## ST3500 pressure transducers

ST3500-7500A-114: 0–7500 psi absolute, 12 V, 8 mA. **Never exceed 18 V.** Needs a bench supply, because the 6016 only provides 5 V.

| Pin | To |
|---|---|
| A, + supply | Bench supply +, 12 V, current limit 50 mA |
| B, + signal | AI n |
| C, − signal | AI n+8, plus a 10–100 kΩ resistor from AI n+8 to AI GND |
| D, − supply | Bench supply − |
| E, F | Leave open |

| Sensor | Mode | Range | Units | Scale |
|---|---|---|---|---|
| `linear` | `diff` | `10` | `psi` | `1500` if full output is 5 V, `750` if 10 V |

- **The pinout and output span aren't confirmed by the manufacturer.** [Calibrate](calibration.md) before trusting a reading.
- Accuracy and pin checks: [ST3500 pinout](sensor-basics.md#st3500-pinout).

## Other pressure transducers

**Bridge (mV/V):** wire and configure as a [load cell](#load-cells), with full-scale pressure as the capacity. 500 psi, 3 mV/V, 5 V: `33333`. Stellar's [ST150](https://www.stellartech.com/media/ST150.pdf) uses A + excitation, B + signal, C − signal, D − excitation, 15 V maximum.

**Voltage output:**

| From | To |
|---|---|
| Output | AI n |
| Output ground | AI n+8 |
| Supply − | AI GND |

**4–20 mA**, with a 250 Ω precision shunt:

| From | To |
|---|---|
| Supply + | Transducer + |
| Transducer − | Shunt and AI n |
| Shunt, other end | Supply −, AI n+8 and AI GND |

| Output | Sensor | Mode | Range | Scale | Offset |
|---|---|---|---|---|---|
| 0–5 V | `linear` | `diff` | `10` | Full scale ÷ 5 | 0 |
| 0–10 V | `linear` | `diff` | `10` | Full scale ÷ 10 | 0 |
| 1–5 V or 4–20 mA | `linear` | `diff` | `10` | Full scale ÷ 4 | −(full scale ÷ 4) |

- Output isolated from its supply: add 10–100 kΩ from AI n+8 to AI GND.
- 4–20 mA near 0 V: open loop or no power.

## Good to know

- **First use on a computer:** run `set_winusb.py` once per unit. See the [driver page](../docs/daqpad6016.md).
- **Zero error:** one unit reads about 0.03 mV low on ±0.05 V, or 0.7 °C on type K. It varies by unit.
- **Never write to its calibration memory.**
- [NI specifications](https://www.artisantg.com/info/ni_daqpad_6015_manual.pdf)
