"""Recording, disk files and error handling with a simulated 6016."""
import json
import pathlib
import queue
import struct
import sys
import tempfile
import threading
import time
import unittest

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
from daqpad6016 import Board, Channel, DaqError, Settings  # noqa: E402
from daqpad6016.files import load_settings, record_to_disk, to_csv  # noqa: E402
from test_replay import Model  # noqa: E402


class Simulated(Model):
    """Sends a counter that wraps, so any lost, repeated or swapped sample shows up."""
    status, fail, stopped = 0x0003, False, False

    def read(self, request, value, index, length):
        return struct.pack("<H", self.status) if request == 0x90 else super().read(request, value, index, length)

    def read_data(self, length, timeout):
        return struct.pack(f"<{length // 2}h", *range(length // 2))

    def stream(self, size=8192, depth=32):
        q, stop = queue.Queue(), threading.Event()

        def feed():
            n = 0
            while not stop.is_set():
                if self.fail and n > 5000:
                    q.put(OSError("unplugged"))
                    return
                if q.qsize() < 50:
                    q.put(struct.pack(f"<{size // 2}H", *((n + i) & 0xFFFF for i in range(size // 2))))
                    n += size // 2
                else:
                    time.sleep(0.001)
        t = threading.Thread(target=feed, daemon=True)
        t.start()

        def end():
            stop.set()
            t.join()
            self.stopped = True
        return q, end


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_record_and_convert(self):
        s = Settings([Channel(0, 5.0), Channel(1), Channel(2)], 1000)
        meta = record_to_disk(Board(Simulated()), s, self.dir / "run.1", seconds=30)
        self.assertEqual((meta["samples"], meta["error"]), (90000, None))
        raw = (self.dir / "run.1.bin").read_bytes()
        self.assertEqual(struct.unpack("<90000H", raw), tuple(i & 0xFFFF for i in range(90000)))
        out, rows = to_csv(self.dir / "run.1.bin")
        self.assertEqual(rows, 30000)
        lines = out.read_text().splitlines()
        self.assertEqual(lines[0], "time_s,ai0_V,ai1_V,ai2_V")
        self.assertEqual(lines[2], f"0.0010000,{3 * 5 / 32768:.6f},{4 * 10 / 32768:.6f},{5 * 10 / 32768:.6f}")
        with self.assertRaises(FileExistsError):
            record_to_disk(Board(Simulated()), s, self.dir / "run.1", seconds=1)
        self.assertEqual((self.dir / "run.1.bin").read_bytes(), raw)

    def test_errors_are_saved(self):
        link = Simulated()
        link.fail = True
        with self.assertRaises(OSError):
            record_to_disk(Board(link), Settings(rate=200000), self.dir / "x")
        meta = json.loads((self.dir / "x.json").read_text())
        self.assertEqual(meta["error"], "unplugged")
        self.assertGreater(meta["samples"], 0)
        self.assertTrue(link.stopped)

    def test_lost_samples_are_reported(self):
        link = Simulated()
        link.status = 0x0403
        with self.assertRaises(DaqError):
            record_to_disk(Board(link), Settings(rate=1000), self.dir / "y", seconds=1)

    def test_read(self):
        a, b = Board(Simulated()).read(Settings([Channel(0), Channel(1, 5.0)], 1000, 10))
        self.assertEqual((a[1], b[1], len(a)), (2 * 10 / 32768, 3 * 5 / 32768, 10))

    def test_example_settings(self):
        s = load_settings(pathlib.Path(__file__).resolve().parents[1] / "example-settings.json")
        self.assertEqual([c.range for c in s.channels], [5.0, 10.0])


if __name__ == "__main__":
    unittest.main()
