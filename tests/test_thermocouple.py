import pathlib
import sys
import unittest

import numpy as np

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1])]
from scxi_digitizer import thermocouple as tc  # noqa: E402


class Thermocouple(unittest.TestCase):
    def test_against_nist_tables(self):
        for kind, c, mv in (("K", -100, -3.554), ("K", 0, 0), ("K", 25, 1.000), ("K", 100, 4.096), ("K", 1000, 41.276),
                            ("T", -100, -3.379), ("T", 0, 0), ("T", 100, 4.279), ("T", 300, 14.862)):
            self.assertAlmostEqual(float(tc.millivolts(kind, c)), mv, delta=0.0006, msg=f"{kind} {c}")

    def test_there_and_back(self):
        for kind in "KT":
            c = np.linspace(-199, tc.TOP[kind] - 1, 5000)
            self.assertLess(np.abs(tc.celsius(kind, tc.millivolts(kind, c)) - c).max(), 0.001)
        self.assertTrue(np.isnan(tc.celsius("K", 60)))

    def test_cold_junction(self):
        volts = (tc.millivolts("K", 200) - tc.millivolts("K", 22)) / 1000
        self.assertAlmostEqual(float(tc.temperature("K", volts, 22)), 200, places=2)
        self.assertAlmostEqual(float(tc.scxi1303_celsius(1.25)), 25, delta=0.1)
        self.assertAlmostEqual(float(tc.scxi1303_celsius(1.480)), 16.7, delta=0.1)  # read on the bench
        self.assertTrue(np.isnan(tc.scxi1303_celsius(2.2)))


if __name__ == "__main__":
    unittest.main()
