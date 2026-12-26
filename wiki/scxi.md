# SCXI chassis

**Status:** AMADAQ can't record from it yet. We are designing a card for that. Until then it only works with the Pico bench setup, which is for testing, not for real recordings.

## Which module and terminal block

| Sensor | Module | Terminal block |
|---|---|---|
| Thermocouple | SCXI-1102 (32 channels, 2 Hz) or 1102B (200 Hz) | SCXI-1303 |
| Voltage up to ±10 V | SCXI-1102B | SCXI-1303 or 1300 |
| Load cell or bridge | SCXI-1121 (4 channels) | SCXI-1321 |

- **Only the 1121 and 1122 can power a sensor.** The 1121 gives 3.333 V (28 mA maximum) or 10 V (14 mA maximum) on each channel.
- The +5 V on the 1303 only detects broken thermocouples. It can't power anything.

## Thermocouples

| SCXI-1303 terminal | Connect to |
|---|---|
| CH+ | Thermocouple + |
| CH− | Thermocouple − |

- Check the [polarity of our white and red wire](thermocouples.md#get-the-polarity-right).
- With an 1102 or 1102B, keep the 10 MΩ resistor packs, marked **106**. They work with grounded and floating thermocouples.
- **Don't fit the 10 Ω packs, marked 100, with grounded sensors.** They can burn out and damage the block.
- The 1303 has its own sensor for the terminal temperature, so no thermistor is needed.

Switch the chassis off before fitting or removing a terminal block.

## More detail

The card's design and the module control protocol are in our nidaqstuff repo, which is private. Ask the team for access.

Guide: [SCXI-1303](https://www.apexwaves.com/pdf/manuals/SCXI-1303/scxi-1303-32-channel-isothermal-terminal-block-installation-guide-and-specifications.pdf)
