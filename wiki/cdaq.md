# cDAQ-9189

For high-rate tests. It needs NI's NI-DAQmx driver. See [Set up on a new computer](../README.md#set-up-on-a-new-computer).

| Slot | Module | Inputs |
|---|---|---|
| 3 | NI 9375 | 16 digital in, 16 digital out. AMADAQ doesn't use it |
| 4 | NI 9220 | 16 differential, ±10 V only, all sampled at the same time |
| 5 | NI 9205 | 32 single-ended or 16 differential, from ±0.2 V to ±10 V |

In AMADAQ, `Mod4` and `Mod5` in a channel name are the slot numbers.

## NI 9205

| Mode in AMADAQ | + | − |
|---|---|---|
| `rse` (also what `auto` uses) | Any AI | COM |
| `nrse` | Any AI | AISENSE |
| `diff` | AI0–7 or AI16–23 | The + number plus 8 |

Differential pairs: AI0/AI8, AI1/AI9, up to AI7/AI15. Then AI16/AI24, up to AI23/AI31.

- **`rse`:** the sensor's ground must go to COM.
- **`diff`, grounded sensor:** also connect the sensor's ground to COM.
- **`diff`, floating sensor:** connect the − signal to COM through 1 MΩ.

## NI 9220

Each channel has its own AI+ and AI−. Mode is `diff`.

- **Floating sensor:** connect AI− to COM through 1 MΩ.
- **Single-ended signal:** signal to AI+, ground to AI− and COM.

## Wire

| Connector | Wire | Strip |
|---|---|---|
| Black, spring | 28–18 AWG | 7 mm |
| Black and orange, push-in (9205) | 26–16 AWG | 10 mm |

Two wires in one push-in terminal need a two-wire ferrule. NI recommends its NI 9940 backshell where there's a lot of vibration.

## Cable

The chassis connects straight to its own laptop by Ethernet, and a loose cable has interrupted recordings. Secure it at both ends. AMADAQ reconnects by itself, and marks the gap in the recording.

Guides: [NI 9205](https://www.ni.com/docs/en-US/bundle/ni-9205-getting-started/page/overview.html), [NI 9220](https://www.ni.com/docs/en-US/bundle/ni-9220-getting-started/page/overview.html)
