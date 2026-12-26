"""Thermocouple and cold-junction maths, for type K and T.

The same formulas as thermocouple.h in the bench firmware (nidaqstuff), so the card and the PC agree.
They suit any input, not only the SCXI card.
"""
from functools import lru_cache

import numpy as np

# NIST ITS-90 reference functions: degrees C to millivolts, lowest power first
K_BELOW = (0.0, 0.394501280250e-1, 0.236223735980e-4, -0.328589067840e-6, -0.499048287770e-8,
           -0.675090591730e-10, -0.574103274280e-12, -0.310888728940e-14, -0.104516093650e-16,
           -0.198892668780e-19, -0.163226974860e-22)
K_ABOVE = (-0.176004136860e-1, 0.389212049750e-1, 0.185587700320e-4, -0.994575928740e-7,
           0.318409457190e-9, -0.560728448890e-12, 0.560750590590e-15, -0.320207200030e-18,
           0.971511471520e-22, -0.121047212750e-25)
T_BELOW = (0.0, 0.387481063640e-1, 0.441944343470e-4, 0.118443231050e-6, 0.200329735540e-7,
           0.901380195590e-9, 0.226511565930e-10, 0.360711542050e-12, 0.384939398830e-14,
           0.282135219250e-16, 0.142515947790e-18, 0.487686622860e-21, 0.107955392700e-23,
           0.139450270620e-26, 0.797951539270e-30)
T_ABOVE = (0.0, 0.387481063640e-1, 0.332922278800e-4, 0.206182434040e-6, -0.218822568460e-8,
           0.109968809280e-10, -0.308157587720e-13, 0.454791352900e-16, -0.275129016730e-19)
TOP = {"K": 1372.0, "T": 400.0}
BOTTOM = -200.0


def millivolts(kind, celsius):
    c = np.asarray(celsius, float)
    below, above = (K_BELOW, K_ABOVE) if kind == "K" else (T_BELOW, T_ABOVE)
    high = np.polynomial.polynomial.polyval(c, above)
    if kind == "K":
        high = high + 0.1185976 * np.exp(-0.1183432e-3 * (c - 126.9686) ** 2)
    return np.where(c < 0, np.polynomial.polynomial.polyval(c, below), high)


@lru_cache
def _table(kind):
    c = np.linspace(BOTTOM, TOP[kind], 20001)  # error from the straight lines between points: under 0.001 C
    return millivolts(kind, c), c


def celsius(kind, mv):
    """The inverse. NaN outside -200 C to the top of the type's range."""
    return np.interp(np.asarray(mv, float), *_table(kind), left=np.nan, right=np.nan)


def temperature(kind, volts, junction_celsius):
    """Temperature at the tip, from the volts at the terminals and the terminals' own temperature."""
    return celsius(kind, np.asarray(volts) * 1000 + millivolts(kind, junction_celsius))


def thermistor_celsius(volts, supply=5.0, series=10e3, r25=10e3, beta=3950.0):
    """Thermistor from the input to ground, with a resistor from the supply to the input. NaN outside -40 to 125 C."""
    v = np.asarray(volts, float)
    good = (v > 0) & (v < supply)
    v = np.where(good, v, supply / 2)
    c = 1 / (1 / 298.15 + np.log(series * v / (supply - v) / r25) / beta) - 273.15
    return np.where(good & (c >= -40) & (c <= 125), c, np.nan)


def scxi1303_celsius(volts):
    """SCXI-1303 terminal block sensor. NaN outside 0 to 55 C [1303 guide p. 5]."""
    v = np.asarray(volts, float)
    good = (v >= 0.58) & (v <= 1.91)
    ln = np.log(5000 * np.where(good, v, 1) / (2.5 - np.where(good, v, 1)))
    return np.where(good, 1 / (1.295361e-3 + 2.343159e-4 * ln + 1.018703e-7 * ln ** 3) - 273.15, np.nan)
