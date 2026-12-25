"""Ending a recording from another thread."""
import pathlib
import queue
import struct
import sys
import threading
import time
import unittest

sys.path[:0] = [str(pathlib.Path(__file__).resolve().parents[1]), str(pathlib.Path(__file__).resolve().parent)]
from daqpad6016 import Board, Channel, Settings  # noqa: E402
from test_files import Simulated  # noqa: E402


class Logged(Simulated):
    def __init__(self, silent=False):
        super().__init__()
        self.silent, self.log = silent, []

    def write(self, request, value=0, index=0, data=b""):
        self.log.append((request, value, index, bytes(data)))
        super().write(request, value, index, data)

    def stream(self, size=8192, depth=32):
        if not self.silent:
            return super().stream(size, depth)
        return queue.Queue(), lambda: setattr(self, "stopped", True)


class Stop(unittest.TestCase):
    def run_until_stopped(self, link, settings, after=0.5):
        stop, at, got = threading.Event(), [], []
        threading.Timer(after, lambda: (at.append(time.monotonic()), stop.set())).start()
        count = Board(link).record(settings, got.append, stop=stop)
        late = time.monotonic() - at[0]
        self.assertTrue(link.stopped)
        self.assertLess(late, 0.3)
        return count, b"".join(got)

    def test_with_data(self):
        count, raw = self.run_until_stopped(Logged(), Settings([Channel(0), Channel(1)], 1000))
        self.assertGreater(count, 0)
        self.assertEqual(struct.unpack(f"<{count}H", raw), tuple(i & 0xFFFF for i in range(count)))

    def test_without_data(self):
        for s in (Settings(rate=10), Settings(rate=1000, start_pfi=0)):
            self.assertEqual(self.run_until_stopped(Logged(silent=True), s), (0, b""))

    def test_seconds_still_limits(self):
        self.assertEqual(Board(Logged()).record(Settings(rate=1000), lambda b: None, 2, stop=threading.Event()), 2000)

    def test_same_commands(self):
        s, timed, stopped = Settings([Channel(0), Channel(3, 5.0)], 1000), Logged(), Logged()
        Board(timed).record(s, lambda b: None, seconds=1)
        self.run_until_stopped(stopped, s)
        self.assertEqual(timed.log, stopped.log)

    def test_reads_end_when_unplugged(self):
        link = Logged(silent=True)
        board, stop = Board(link), threading.Event()

        def unplug():
            def write(*a, **k):
                raise OSError("no device")
            link.write = write
            stop.set()
        threading.Timer(0.2, unplug).start()
        with self.assertRaises(OSError):
            board.record(Settings(), lambda b: None, stop=stop)
        self.assertTrue(link.stopped)


if __name__ == "__main__":
    unittest.main()
