# cDAQ-9189

For high-rate tests. Requires NI-DAQmx: see [Set up on a new computer](../README.md#set-up-on-a-new-computer).

## Inputs and modes

| Slot | Module | Inputs | Ranges | AMADAQ modes |
|---|---|---|---|---|
| 3 | NI 9375 | 16 digital in, 16 digital out | - | Not supported |
| 4 | NI 9220 | 16 differential, simultaneous | ±10 V | `diff` |
| 5 | NI 9205 | 32 single-ended or 16 differential | ±0.2 to ±10 V | `rse`, `nrse`, `diff` |

An [NI 9214](#ni-9214-thermocouple-module) thermocouple module is also supported in any free slot.

`Mod4` and `Mod5` in a channel name are slot numbers. `auto` selects `rse` on the 9205 and `diff` on the 9220.

| NI 9205 mode | + input | − input |
|---|---|---|
| `rse` | Any AI | COM |
| `nrse` | Any AI | AISENSE |
| `diff` | AI 0–7 or AI 16–23 | + number plus 8 |

- **Floating source in `diff`:** connect the − input to COM through 1 MΩ.
- **Grounded source in `diff`:** also connect the source ground to COM.
- **Neither module supplies sensor power.** Use an external supply.

Below, AI n is any free 9205 input. For `diff`, AI n+8 is its pair (AI 3 and AI 11, for example).

**To configure a channel:** on the Configure tab, set **Sensor** first, because it resets the other fields. Enter the settings below, click **Update Mapping**, then **Apply to Monitor**.

## Thermocouples

Use an [NI 9214](#ni-9214-thermocouple-module) if you have one. Otherwise use an [amplifier board](#with-an-amplifier-board), or [connect directly to the NI 9205](#direct-to-the-ni-9205). The NI 9220 always needs an amplifier.

> **Our white/red type K extension wire: white is −, red is +**, the reverse of US colors. See [polarity](sensor-basics.md#thermocouple-polarity).

Verify either method with the [ice water check](sensor-basics.md#ice-water-check).

### NI 9214 thermocouple module

16 thermocouples, types J, K, T, E, N, R, S and B. Slow, but the most accurate option. The TB-9214 terminal block measures its own temperature, so no separate cold-junction sensor is needed.

| From | To |
|---|---|
| Thermocouple + | TC+ |
| Thermocouple − | TC− |
| COM | Leave open. If the junctions touch metal at different potentials, connect COM to that metal |

| Sensor | Terminals | Rate |
|---|---|---|
| The thermocouple's type | `built-in` | From the table below, the same for all channels on the module |

AMADAQ selects high-resolution mode when the rate allows it, and high-speed mode above that:

| Channels in use | High resolution, up to | High speed, up to |
|---|---|---|
| 1 | 3.8 scans/s | 100 scans/s |
| 4 | 2.4 scans/s | 100 scans/s |
| 8 | 1.6 scans/s | 100 scans/s |
| 16 | 0.96 scans/s | 68 scans/s |
| **Typical type K error at 0 °C** | **0.36 °C** | **0.86 °C** |

- Not yet tested on a real module. Do the [ice water check](sensor-basics.md#ice-water-check) before relying on it.
- **Set the rate.** The default of 1000 is refused.
- An open thermocouple shows "out of range". So does type B below 250 °C.
- Mode and Range are ignored. The recording and CSV contain °C instead of volts (`_raw_C` columns).
- Keep the terminals facing forward or up, fit the foam pad, and keep heat and drafts away from the block.
- Wire: 30–20 AWG, 5 mm of bare wire. Common-mode limit: ±1.2 V from COM.
- Source: [NI 9214 specifications](https://www.ni.com/docs/en-US/bundle/ni-9214-specs/page/specs.html). Errors exclude the thermocouple's own tolerance.

### With an amplifier board

Our boards output 5 mV/°C with 1.25 V at 0 °C and include cold-junction compensation, like the [AD8495](https://www.analog.com/en/products/ad8495.html).

| From | NI 9205 | NI 9220 |
|---|---|---|
| Thermocouple | Board input | Board input |
| Board output | AI n | AI+ |
| Board ground | COM | AI− and COM |

| Module | Sensor | Mode | Range | Units | Scale | Offset |
|---|---|---|---|---|---|---|
| NI 9205 | `linear` | `rse` | `10` | `°C` | `200` | `-250` |
| NI 9220 | `linear` | `diff` | `10` | `°C` | `200` | `-250` |

Add any correction to the existing offset: if it reads −1 °C, change `-250` to `-249`.

### Direct to the NI 9205

Uses the ±0.2 V range. No amplifier, but noisier and less accurate.

| From | To |
|---|---|
| Thermocouple + | AI n |
| Thermocouple − | AI n+8 |
| AI n+8 | COM through 1 MΩ. If the junction touches grounded metal, connect that metal to COM instead |

Cold-junction compensation: mount a [thermistor](#thermistors) against the 9205's terminals, wired to another 9205 input, and cover both with foam or tape.

| Sensor | Mode | Range | Terminals |
|---|---|---|---|
| `type K` or `type T` | `diff` | `0.2` | The thermistor's channel, at the same sample rate |

Selecting the sensor sets the range to `0.05`. Change it to `0.2`, the 9205's lowest range.

| NI 9205 at ±0.2 V | Voltage | Type K equivalent |
|---|---|---|
| Resolution | 6.6 µV | 0.16 °C |
| Noise, RMS | 15 µV | 0.4 °C |
| Offset error | about 60 µV | 1.5 °C |
| Offset drift, per °C of module temperature | 32 µV | 0.8 °C |

- Cold-junction error adds to these.
- Let the module warm up, then correct the offset with the ice water check. Repeat it if the module's temperature changes.
- Use a moving average of at least 100 ms to reduce noise and 60 Hz pickup.
- Figures are from the [NI 9205 specifications](https://www.ni.com/docs/en-US/bundle/ni-9205-specs/page/specs.html), converted at 41 µV/°C.

## Thermistors

10 kΩ at 25 °C, β = 3950. Needs a regulated 5 V supply.

| From | NI 9205 | NI 9220 |
|---|---|---|
| Supply + | 10 kΩ resistor | 10 kΩ resistor |
| Resistor, other end | AI n and the thermistor | AI+ and the thermistor |
| Thermistor, other end | COM | AI− and COM |
| Supply − | COM | COM |

| Module | Sensor | Mode | Range |
|---|---|---|---|
| NI 9205 | `10k thermistor` | `rse` | `5` |
| NI 9220 | `10k thermistor` | `diff` | `10` |

Expect about 2.7 V at room temperature, falling as it warms. The conversion assumes exactly 5 V.

## Strain gauges

Quarter bridge shown. See [strain gauge bridges](sensor-basics.md#strain-gauge-bridges) for the diagram, resistor selection, half and full bridges, and three-wire gauges.

| From | NI 9205 | NI 9220, with bridge amplifier |
|---|---|---|
| Excitation + (R1 and R2) | Stable 5 V supply + | Amplifier excitation + |
| Excitation − (gauge and R3) | Supply − and COM | Amplifier excitation − |
| Signal + (R1 and gauge) | AI n | Amplifier input + |
| Signal − (R2 and R3) | AI n+8. **Never ground this** | Amplifier input − |
| Amplifier output | - | AI+ |
| Amplifier ground | - | AI− and COM |

| Module | Sensor | Mode | Range | Units | Scale (quarter bridge) | Offset |
|---|---|---|---|---|---|---|
| NI 9205 | `linear` | `diff` | `0.2` | `µε` | 4,000,000 ÷ (GF × V) | [Zero it](sensor-basics.md#strain-gauge-bridges) at no load |
| NI 9220 | `linear` | `diff` | `10` | `µε` | As above, ÷ amplifier gain | Same |

- GF is the gauge factor and V the measured excitation. GF 2 at 5 V: `400000`.
- Half bridge: halve the scale. Full bridge: quarter it.
- NI 9205 resolution is about 2.5 µε at GF 2 and 5 V, before noise. For small strains, use a bridge amplifier or the [6016](daqpad-6016.md#strain-gauges).

## Load cells

| From | NI 9205 | NI 9220, with bridge amplifier |
|---|---|---|
| + excitation | Stable 5–10 V supply, within the cell's rating | Amplifier excitation + |
| − excitation | Supply − and COM | Amplifier excitation − |
| + signal | AI n | Amplifier input + |
| − signal | AI n+8. **Never ground this** | Amplifier input − |
| Amplifier output | - | AI+ |
| Amplifier ground | - | AI− and COM |

| Module | Sensor | Mode | Range | Scale |
|---|---|---|---|---|
| NI 9205 | `linear` | `diff` | `0.2` | Capacity ÷ (sensitivity in V/V × excitation) |
| NI 9220 | `linear` | `diff` | `10` | As above, ÷ amplifier gain |

- 1000 lbf, 2 mV/V, 10 V: `50000` without an amplifier.
- Output is proportional to excitation. Calibrate and test with the same supply.
- Ground the shield at the DAQ end only.
- Unknown wire colors: [find the wires of a bridge](sensor-basics.md#find-the-wires-of-a-bridge).

## 0–5 V automotive pressure transducers

Three-wire, regulated 5 V supply. Most output 0.5–4.5 V, so check the datasheet for the output span and wire colors.

| From | NI 9205 | NI 9220 |
|---|---|---|
| +5 V wire | Supply +. **Never 12 V** | Supply +. **Never 12 V** |
| Ground wire | Supply − and COM | Supply −, AI− and COM |
| Signal wire | AI n | AI+ |

| Module | Sensor | Mode | Range |
|---|---|---|---|
| NI 9205 | `linear` | `rse` | `5` for 0.5–4.5 V, `10` for 0–5 V |
| NI 9220 | `linear` | `diff` | `10` |

| Output | Scale | Offset | 500 psi example |
|---|---|---|---|
| 0.5–4.5 V | Full scale ÷ 4 | −(full scale ÷ 8) | `125`, `-62.5` |
| 0–5 V | Full scale ÷ 5 | 0 | `100`, `0` |

- **Ratiometric sensors** (most of them): multiply Scale by 5 ÷ measured supply. At 5.04 V, `125` becomes `124`.
- A 0.5–4.5 V sensor near 0 V has no supply or a broken wire. Near 5 V usually means an open ground.

## ST3500 pressure transducers

ST3500-7500A-114: 0–7500 psi absolute, 12 V, 8 mA. **Never exceed 18 V.**

| Pin | NI 9205 | NI 9220 |
|---|---|---|
| A, + supply | 12 V supply +, current limit 50 mA | 12 V supply +, current limit 50 mA |
| B, + signal | AI n | AI+ |
| C, − signal | AI n+8, plus 1 MΩ from AI n+8 to COM | AI−, plus 1 MΩ from AI− to COM |
| D, − supply | Supply − | Supply − |
| E, F | Leave open | Leave open |

| Sensor | Mode | Range | Units | Scale |
|---|---|---|---|---|
| `linear` | `diff` | `10` | `psi` | `1500` if full output is 5 V, `750` if 10 V |

- **The pinout and output span aren't confirmed by the manufacturer.** [Calibrate](calibration.md) before trusting a reading.
- Accuracy and pin checks: [ST3500 pinout](sensor-basics.md#st3500-pinout).

## Other pressure transducers

**Bridge (mV/V):** wire and configure as a [load cell](#load-cells), with full-scale pressure as the capacity. 500 psi, 3 mV/V, 5 V: `33333`. Stellar's [ST150](https://www.stellartech.com/media/ST150.pdf) uses A + excitation, B + signal, C − signal, D − excitation, 15 V maximum.

**Voltage output:**

| From | NI 9205 | NI 9220 |
|---|---|---|
| Output | AI n | AI+ |
| Output ground | COM | AI− |
| Supply − | COM | COM |

**4–20 mA**, with a 250 Ω precision shunt:

| From | NI 9205 | NI 9220 |
|---|---|---|
| Supply + | Transducer + | Transducer + |
| Transducer − | Shunt and AI n | Shunt and AI+ |
| Shunt, other end | Supply − and COM | Supply −, AI− and COM |

Use Sensor `linear` and Range `10`, with Mode `rse` on the 9205 or `diff` on the 9220.

| Output | Scale | Offset |
|---|---|---|
| 0–5 V | Full scale ÷ 5 | 0 |
| 0–10 V | Full scale ÷ 10 | 0 |
| 1–5 V or 4–20 mA | Full scale ÷ 4 | −(full scale ÷ 4) |

- Output isolated from its supply: use `diff`, with 1 MΩ from the − input to COM.
- 4–20 mA near 0 V: open loop or no power.

## Good to know

| Connector | Wire | Strip length |
|---|---|---|
| Black, spring | 28–18 AWG | 7 mm |
| Black and orange, push-in (NI 9205) | 26–16 AWG | 10 mm |

- Two wires in one push-in terminal need a two-wire ferrule.
- High vibration: NI recommends its NI 9940 backshell.
- Secure the Ethernet cable at both ends. AMADAQ reconnects after a dropout and marks the gap in the recording.
- Guides: [NI 9205](https://www.ni.com/docs/en-US/bundle/ni-9205-getting-started/page/overview.html), [NI 9220](https://www.ni.com/docs/en-US/bundle/ni-9220-getting-started/page/overview.html)
