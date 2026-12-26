# Calibration

For `linear` sensors, AMADAQ computes **value = volts × Scale + Offset**. The Calibrate tab fits both from captured points. For thermocouples, use the [ice water check](sensor-basics.md#ice-water-check).

## Procedure

1. On the Configure tab, set the channel to `linear` with its units and range. Click **Update Mapping**, then **Apply to Monitor**.
2. Warm up the sensor for 10 minutes at the excitation voltage used in the test.
3. On the Calibrate tab, select the channel.
4. Apply a known input, let it settle, enter its value and click **Capture**.
5. Capture at least 5 points from zero to the maximum expected value, then repeat some on the way down to check hysteresis.
6. Check the fit, then complete the calibration.
7. Record the date and reference instrument.

Recalibrate if the sensor, excitation or DAQ channel changes, or if the zero shifts.

## Pressure

- Calibrate hydrostatically if possible. Bleed out all air first: compressed air stores dangerous energy.
- **Absolute sensors:** add atmospheric pressure (about 14.7 psi) to the reference gauge reading. To display gauge pressure, enter the gauge reading as is.
- **ST3500:** at a steady high pressure, raise the supply from 12 to 15 V. If the reading changes, 12 V is too low.
