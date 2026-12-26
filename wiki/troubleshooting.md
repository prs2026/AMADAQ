# Troubleshooting

## Thermocouples

| What you see | Likely cause |
|---|---|
| Reads wrong by a steady amount, but follows the tip | Extension wire reversed at both ends. [Hold the plug](thermocouples.md#get-the-polarity-right): the reading should barely move |
| Goes down when you warm the tip | + and − swapped at one end |
| Moves when you touch the DAQ's screws | The thermistor isn't at the same temperature as the screws. Press it against them and cover both |
| Starts a few degrees low, then settles | The screws were warm from handling. Wait 10 minutes |
| Jumps or spikes | Loose wire |
| `nan` in the CSV | The voltage is outside the sensor's range, often an open wire |
| Believable but never changes | May be unplugged. Warm the tip to check |

## Any sensor

| What you see | Likely cause |
|---|---|
| Stuck at the top or bottom of the range | Open wire, missing ground connection, or range too small |
| Lots of 60 Hz hum | Missing ground connection, or long unshielded wire. A moving average that covers 100 ms removes what's left |
| Drifts slowly | Sensor warming up, or a floating signal |
| Bridge reads near zero and doesn't respond | Its − signal is connected to ground, or it has no supply |
| Readings backwards | The two signal wires are swapped |

## AMADAQ

| What you see | What to do |
|---|---|
| 6016 not listed | Check its power and cable, and click **Refresh**. On a new computer, run `setup.bat`, then `set_winusb.py` |
| cDAQ not listed | Check its power and cable. On a new computer, add it once on the Discovery tab |
| Changes to a channel do nothing | Click **Update Mapping**, then **Apply to Monitor** |
| cDAQ slow to come back after a cable came out | Normal. It can take about 30 seconds |

Errors are saved with times in `recordings/amadaq.log`.
