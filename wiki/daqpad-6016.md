# DAQPad-6016

For medium-rate load and thermal tests. It is the best choice we have for small signals, because it has a ±0.05 V range.

**Go by the terminal names printed on the unit.** NI says older manuals show a wrong pinout, so this page doesn't list terminal numbers.

## Inputs

| Mode in AMADAQ | + input | − input | Channels |
|---|---|---|---|
| `diff` (also what `auto` uses) | AI 0 to AI 7 | The + number plus 8: AI 0 with AI 8, up to AI 7 with AI 15 | 8 |
| `nrse` | AI 0 to AI 15 | AI SENSE, shared by all | 16 |

- You can mix modes. A `diff` channel uses up two inputs.
- For `nrse`, connect AI SENSE to AI GND, or to the sensors' shared ground.
- Ranges are ±10, ±5, ±0.5 and ±0.05 V. Use the smallest one that fits.
- The total speed is 200,000 samples per second, shared by all channels.

| Pair | + | − | Pair | + | − |
|---|---|---|---|---|---|
| ai0 | AI 0 | AI 8 | ai4 | AI 4 | AI 12 |
| ai1 | AI 1 | AI 9 | ai5 | AI 5 | AI 13 |
| ai2 | AI 2 | AI 10 | ai6 | AI 6 | AI 14 |
| ai3 | AI 3 | AI 11 | ai7 | AI 7 | AI 15 |

## Good to know

- **+5 V output:** fine for a thermistor. Ours measures 5.04 V.
- **Zero error:** one unit read about 0.03 mV low on ±0.05 V. That is 0.7 °C on a type K thermocouple. Each unit is different.
- **First use on a computer:** run `set_winusb.py` once for each unit. See the [driver page](../docs/daqpad6016.md).
- **Never write to its calibration memory.**

Limits: [NI specifications](https://www.artisantg.com/info/ni_daqpad_6015_manual.pdf)
