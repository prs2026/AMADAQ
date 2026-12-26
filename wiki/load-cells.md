# Load cells and other bridges

**Tried:** nothing on this page has been tried on our hardware. It comes from the manuals.

## Find the wires

Colors vary, so use the datasheet. Without one, measure resistance with nothing connected:

- The two pairs with the **highest** readings, often about 350 Ω each, are supply and signal.
- On many load cells the supply pair reads slightly higher.
- If the reading goes down when you push the right way, swap the two signal wires.
- A bare or braided wire is the shield. Ground it at the DAQ end only.

## DAQPad-6016: connect directly

| From | To |
|---|---|
| + supply | A steady 5–10 V supply, within the load cell's limit |
| − supply | Supply −, and AI GND |
| + signal | AI 0 |
| − signal | AI 8. **Don't connect it to AI GND** |

**AMADAQ:** Sensor `linear`, Mode `diff`, Range `0.05`, Scale = capacity ÷ (sensitivity in V/V × supply volts).

Example: 1000 lbf, 2 mV/V, 10 V supply: 1000 ÷ (0.002 × 10) = `50000`.

The reading changes in step with the supply voltage, so use the same steady supply for calibration and testing.

## cDAQ

The NI 9205 has a ±0.2 V range, so a bridge works but with coarser steps than on the 6016. Wire a differential pair (see [cDAQ](cdaq.md)), and connect the supply − to COM. The NI 9220 only has ±10 V, so it needs a bridge amplifier.

## SCXI-1121 with SCXI-1321

This is the SCXI option made for load cells. AMADAQ [can't read it yet](scxi.md).

| Load cell | SCXI-1321 |
|---|---|
| + supply | EX+ |
| − supply | EX− |
| + signal | CH+ |
| − signal | CH− |

- **Set the supply to 3.333 V, the factory setting.** A 350 Ω bridge draws 9.5 mA there. At 10 V it would draw 29 mA, and the limit is 14 mA.
- The 1321 only works with revision C or later of the 1121.
- Gain, filter (4 Hz or 10 kHz) and supply voltage are jumpers, one set per channel.
- With 3.333 V and 3 mV/V, full load is 10 mV. A gain of 500 makes that 5 V.

Manual: [SCXI-1121](https://www.artisantg.com/info/ni_scxi1121_manual.pdf)
