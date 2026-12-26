# Troubleshooting

## Thermocouples

| Symptom | Likely cause |
|---|---|
| Constant offset, but tracks the tip | Extension wire reversed at both ends. Do the [plug test](sensor-basics.md#thermocouple-polarity) |
| Falls when the tip is heated | + and − swapped at one end |
| Shifts when the DAQ terminals are touched | Thermistor not at terminal temperature. Press it against the terminals and insulate both |
| Starts a few degrees low, then settles | Terminals warm from handling. Wait 10 minutes |
| Spikes | Loose connection |
| `nan` in the CSV | Voltage outside the sensor's range, often an open circuit |
| Plausible but constant | Possible open circuit. Heat the tip to check |

## Any sensor

| Symptom | Likely cause |
|---|---|
| Saturated at a range limit | Open circuit, no ground reference, or range too small |
| 60 Hz noise | No ground reference, a ground loop, or long unshielded wiring. A 100 ms moving average removes the remainder |
| Slow drift | Sensor warm-up or floating input |
| Bridge near zero with no response | − signal grounded, or no excitation |
| Inverted polarity | Signal wires swapped |

## AMADAQ

| Symptom | Action |
|---|---|
| 6016 not listed | Check power and USB, then click **Refresh**. On a new computer, run `setup.bat`, then `set_winusb.py` |
| cDAQ not listed | Check power and Ethernet. On a new computer, add it once on the Discovery tab |
| Channel edits have no effect | Click **Update Mapping**, then **Apply to Monitor** |
| cDAQ slow to reconnect | Normal, up to about 30 seconds |

Errors are logged with timestamps in `recordings/amadaq.log`.
