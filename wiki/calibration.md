# Calibration

AMADAQ turns volts into units with a straight line: **value = volts × Scale + Offset**.

The Calibrate tab works out both numbers from points you capture. It only works for sensors set to `linear`. For thermocouples, use the [ice water check](thermocouples.md#check-it-in-ice-water).

## Steps

1. On the Configure tab, set the channel's sensor to `linear`, with its units and range. Click **Update Mapping**, then **Apply to Monitor**.
2. Leave the sensor powered for 10 minutes. Use the same supply voltage as in the test.
3. On the Calibrate tab, choose the channel.
4. Apply a known value, wait for it to settle, type it in, and click **Capture**.
5. Capture at least 5 points from zero up to the highest value you'll use. Repeat a few on the way down.
6. Check that the points sit on the line, then complete the calibration.
7. Write the date and the reference you used in the [channel map](channel-map.md).

## Pressure

- We plan to use a hydrostatic setup. Bleed out all the air first, because trapped air stores a lot of energy.
- **Absolute sensors:** add the local air pressure, about 14.7 psi, to the gauge reading. Or enter gauge readings if you want AMADAQ to show gauge pressure.
- **ST3500:** at a steady high pressure, move its supply from 12 to 15 V. If the reading changes, 12 V isn't enough.

## Calibrate again when

- the sensor, its supply or its DAQ channel changes
- the reading at rest has moved
