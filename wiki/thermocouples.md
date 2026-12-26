# Thermocouples

**Tried:** type K on the DAQPad-6016, in ice water, 2026-12-26. Type K on the cDAQ through amplifier boards. Type T has not been tried.

## Get the polarity right

> **Our white and red type K extension wire: white is −, red is +.**
> This is the opposite of US colors, where red is always −.

| Wire | − | + |
|---|---|---|
| **Our white/red type K extension** | **White** | **Red** |
| US type K | Red | Yellow |
| US type T | Red | Blue |

- On a standard thermocouple plug, the **wider** pin is −.
- Type K's − wire sticks slightly to a magnet, and + doesn't.
- A cable that is reversed at **both** ends still goes up when you warm the tip, so it looks right. Ours read 10 °C too high in ice water.

**Test every thermocouple:** hold the plug in your hand. The reading should barely move. If it drops, the extension wire is reversed or the wrong type.

Use type K wire all the way from the plug to the DAQ, or to the amplifier. Copper in between causes errors.

## DAQPad-6016: connect directly

Example with the thermocouple on AI 1 and the terminal temperature on AI 2:

| From | To |
|---|---|
| Thermocouple + | AI 1 |
| Thermocouple − | AI 9 |
| AI 9 | AI GND, with a short wire. Leave this out if the tip touches grounded metal |

The − input is always the + input's number plus 8: AI 0 with AI 8, AI 3 with AI 11, and so on.

The DAQ also needs the temperature **at its screws**. Fit a [thermistor](thermistors.md) against them, and cover the thermistor and screws with foam or tape.

In AMADAQ:

| Channel | Sensor | Mode | Range | Terminals |
|---|---|---|---|---|
| ai1 | `type K` | `diff` | `0.05` | the ai2 channel |
| ai2 | `10k thermistor` | `nrse` | leave as set | - |

A moving average of 100 at 1000 samples per second removes 60 Hz hum.

## cDAQ: through an amplifier board

Our boards give 5 mV per °C and 1.25 V at 0 °C, and measure their own terminal temperature. That matches [AD8495](https://www.analog.com/en/products/ad8495.html) boards.

| From | To |
|---|---|
| Thermocouple + and − | The board's + and − inputs |
| Board output | An NI 9205 input, for example AI5 |
| Board ground | COM |

In AMADAQ: Sensor `linear`, Mode `rse`, Scale `200`, Offset `-250`, Units `°C`.

## SCXI-1102 with SCXI-1303

See [SCXI](scxi.md#thermocouples).

## Check it in ice water

1. Use plenty of crushed ice with a little water, and stir.
2. Keep the tip among the ice, away from the sides and bottom.
3. Don't touch the DAQ's screws for 10 minutes beforehand. Warm screws made ours read −3 °C for a minute.
4. It should settle within about 2 °C of zero. Enter the opposite of what's left as **Offset**: for example, `1` if it reads −1.
