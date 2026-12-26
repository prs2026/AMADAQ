# Thermistors

**Tried:** a 10 kΩ thermistor on the DAQPad-6016, 2026-12-25. Used to measure the temperature at the screws for [thermocouples](thermocouples.md).

## Wiring on the DAQPad-6016

```
+5 V ---- 10 kΩ resistor ----+---- thermistor ---- AI GND
                             |
                            AI 2

AI SENSE ---- AI GND
```

A thermistor has no polarity.

## AMADAQ settings

| Setting | Value |
|---|---|
| Sensor | `10k thermistor` |
| Mode | `nrse` |

The conversion assumes 10 kΩ at 25 °C, a beta of 3950, and exactly 5 V.

## Good to know

- **Check:** at room temperature the input reads about 2.7 V, and it falls when you warm the thermistor.
- **Resistance:** ours measured 13.8 kΩ at about 18 °C, which fits.
- **Supply error:** our 6016's 5 V output measures 5.04 V, which makes the reading about 0.4 °C low.
- **Placement:** press it firmly against the screws it is measuring.
