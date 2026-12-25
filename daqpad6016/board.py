"""DAQPad-6016 analog input, written from NI's public register manuals and our own USB recordings.

Register names follow the DAQ-STC Technical Reference Manual (NI 340934B).
The calibration memory is only ever read: this file contains no write or erase command for it.
"""
import queue
import struct
import time
from dataclasses import dataclass, field

CLOCK = 20_000_000
RANGES = {10.0: 0, 5.0: 1, 0.5: 4, 0.05: 7}  # +/- volts: gain code
MODES = {"ground": 0, "diff": 1, "nrse": 2}  # "ground" is the internal zero check
MAX_RATE = 200_000  # all channels together
SERIAL_CMD, SERIAL_STATUS = 0x0D, 0x01  # 8-bit registers
STATUS_OVERRUN, STATUS_OVERFLOW = 1 << 11, 1 << 10

# converter calibration: DAC address <- calibration memory address (read from unit E099DB)
CALIBRATION = ((2, 0x171), (13, 0x170), (0, 0x170), (8, 0x16F), (4, 0x16E))


class DaqError(Exception):
    pass


@dataclass
class Channel:
    number: int
    range: float = 10.0
    mode: str = "diff"

    def __post_init__(self):
        if self.range not in RANGES:
            raise ValueError(f"range must be one of {sorted(RANGES)} V")
        if self.mode not in MODES:
            raise ValueError(f"mode must be one of {sorted(MODES)}")
        if not 0 <= self.number < (8 if self.mode == "diff" else 16):
            raise ValueError(f"no {self.mode} channel {self.number}")


@dataclass
class Settings:
    channels: list = field(default_factory=lambda: [Channel(0)])
    rate: float = 1000.0      # scans per second; each scan reads every channel once
    scans: int = 0            # 0 = run until stopped
    start_pfi: int = None     # wait for a digital edge on this PFI input
    start_falling: bool = False
    reference_pfi: int = None  # rising edge; needs scans and pre_scans
    pre_scans: int = 0
    clock_pfi: int = None     # external scan clock, rising edge

    def __post_init__(self):
        n = len(self.channels)
        if not 1 <= n <= 512:
            raise ValueError("1 to 512 channels")
        self.period = round(CLOCK / self.rate)
        if self.rate * n > MAX_RATE:
            raise ValueError(f"{self.rate:g} x {n} channels is over {MAX_RATE} samples/s")
        if not 2 <= self.period <= 1 << 24:
            raise ValueError("rate is too low for the 20 MHz clock (minimum about 1.2 per second)")
        for pfi in (self.start_pfi, self.reference_pfi, self.clock_pfi):
            if pfi is not None and not 0 <= pfi <= 9:
                raise ValueError("PFI inputs are 0 to 9")
        if self.reference_pfi is not None and not 2 <= self.pre_scans <= self.scans - 2:
            raise ValueError("a reference trigger needs at least 2 scans before and 2 after")
        if not 0 <= self.scans <= 1 << 24:
            raise ValueError("too many scans for one finite recording; use scans=0")

    @property
    def actual_rate(self):
        return CLOCK / self.period


class Board:
    def __init__(self, link):
        self.usb = link
        self._mode2 = 0
        self._running = False

    # registers ---------------------------------------------------------------
    def _stc(self, *pairs):
        """Write timing-chip registers, in order, in one request."""
        self.usb.write(0x91, data=b"".join(
            struct.pack("<BHBH", 0, reg, 2, value) for reg, value in pairs))

    def _status(self):
        return struct.unpack("<H", self.usb.read(0x90, 0, 0x04, 2))[0]

    def _serial(self, *values):
        self.usb.write(0x11, data=b"".join(bytes((SERIAL_CMD, v)) for v in values))

    # calibration -------------------------------------------------------------
    def read_memory(self, address):
        """Read one byte of the calibration memory (0 to 0x1FF)."""
        if not 0 <= address <= 0x1FF:
            raise ValueError("address must be 0 to 0x1FF")
        select = 0x04
        command = 0x03 | (address >> 8) << 3  # read is the only command used here
        self._serial(0, select)
        for bit in f"{command:08b}{address & 0xFF:08b}":
            d = select | int(bit) << 1
            self._serial(d, d, d | 1, d | 1)
        value = 0
        for _ in range(8):
            self._serial(select, select)
            value = value << 1 | self.usb.read(0x10, 0, SERIAL_STATUS, 1)[0] & 1
            self._serial(select | 1, select | 1)
        self._serial(select, 0)
        return value

    def load_calibration(self):
        memory = {a: self.read_memory(a) for a in sorted({a for _, a in CALIBRATION})}
        for dac, address in CALIBRATION:
            for bit in f"{dac:04b}{memory[address]:08b}":
                d = int(bit) << 1
                self._serial(d, d, d | 1, d | 1)
            self._serial(0, 0x08, 0)
        return memory

    # setup -------------------------------------------------------------------
    def reset(self):
        """Put the analog input section into a known state. Outputs are left alone."""
        self._stc((72, 0x0001), (72, 0x0010), (73, 0))
        for ack in (0x80, 0x100, 0x200, 0x400, 0x800, 0x1000, 0x2000):
            self.usb.write(0x91, ack, 0x04)
        self._stc((8, 0), (12, 0x000C), (13, 0), (87, 0), (60, 0), (77, 0), (62, 0), (63, 0), (72, 0x0100))
        self._stc((72, 0x0010), (56, 0x1880), (60, 0x032E), (77, 0xA420), (72, 0x0100))
        self._running = False

    def configure(self, s):
        if self._running:
            raise DaqError("already recording")
        self.settings = s
        n, finite, ref = len(s.channels), s.scans > 0, s.reference_pfi is not None
        mode2 = (0xC3E0 if finite else 0xC380) | (0x0006 if ref else 0)
        mode1 = 0x000D if finite else 0x000C
        mode3 = 0x0900 if s.clock_pfi is None else 0x0800
        start = 0x29E0 | (0 if s.clock_pfi is None else s.clock_pfi + 1)
        trigger = 0x0060 if s.start_pfi is None else 0x0060 | (s.start_pfi + 1) | (0x8000 if s.start_falling else 0)
        trigger |= 0x3000 | (0 if not ref else (s.reference_pfi + 1) << 7)

        # channel list
        self._stc((82, 1))
        for i, ch in enumerate(s.channels):
            low = 0x0200 | RANGES[ch.range] | (0x8000 if i == n - 1 else 0)
            high = MODES[ch.mode] << 12 | ch.number
            self.usb.write(0x91, data=struct.pack("<BHBH", 0x10, low, 0x12, high))

        # stop anything left over and load the channel list
        self._stc((72, 0x0010), (8, 0x2000), (13, mode2), (12, mode1), (87, mode3), (13, mode2 & 0x3FFF),
                  (72, 0x0100), (83, 1))
        self._stc((8, 0x0001))
        self._status()
        self._stc((72, 0x0010), (13, mode2), (72, 0x0100), (83, 1))

        # triggers and clocks
        self._stc((72, 0x0010), (12, mode1), (62, start), (63, trigger))
        base = mode2 | 0x0060  # NI sets these while loading, whatever the final mode
        convert = max(100, min(300, s.period // n))  # 5 to 15 us between channels
        self._stc((23, 1), (25, convert - 1), (13, base & ~0x0200), (8, 0x0800), (13, base))
        if s.clock_pfi is None:
            self._stc((14, 0), (15, 1), (16, s.period - 1 >> 16), (17, s.period - 1 & 0xFFFF),
                      (13, base & ~0x0080), (8, 0x0200), (13, base))
        if finite:
            post = s.scans - (s.pre_scans if ref else 0) - 1
            pre = s.pre_scans - 1 if ref else 0
            self._stc((18, post >> 16), (19, post & 0xFFFF), (20, pre >> 16), (21, pre & 0xFFFF))
        self._stc((8, 0x0020))
        if not finite:
            self._stc((12, 0x000E))
        self._mode2 = mode2 | (0x2000 if ref else 0)
        self._stc((13, self._mode2), (72, 0x0100))

    def _transfer(self, samples):
        """Tell the box to send samples from the converter's buffer; 0 = keep sending."""
        self.usb.write(0xB0 if samples else 0xF0, 0, 1,
                       bytes.fromhex("9f10200400081c") + struct.pack("<I", samples))

    def _start(self, samples):
        self._transfer(samples)
        self._stc((83, 1))
        self.usb.write(0x11, 1, 0x09)
        self._stc((73, 0x0020), (72, 0x0010), (13, self._mode2 & 0x3FFF), (72, 0x0100), (8, 0x1540))
        if self.settings.start_pfi is None:
            self.usb.write(0x91, 0x0001, 0x08)
        self._running = True

    def stop(self):
        self._stc((72, 0x0010), (8, 0x2000), (72, 0x0100), (72, 0x0010), (13, self._mode2), (72, 0x0100), (73, 0))
        self.usb.write(0xB2)
        self.usb.write(0x11, 0, 0x09)
        self._stc((72, 0x0010), (62, 0x3060), (63, 0x3060), (72, 0x0100))
        self._running = False

    def check(self):
        status = self._status()
        if status & (STATUS_OVERRUN | STATUS_OVERFLOW):
            raise DaqError("samples were lost: the converter's buffer overflowed")

    # reading -----------------------------------------------------------------
    def read(self, settings, timeout=5.0):
        """Take a short finite recording. Returns one list of volts per channel."""
        n = len(settings.channels)
        if not settings.scans or settings.scans * n > 400 or settings.reference_pfi is not None:
            raise ValueError("read() takes up to 400 samples; use record() for more")
        self.configure(settings)
        self.usb.clear_data_pipe()
        want = settings.scans * n
        try:
            self._start(want)
            wait = timeout + settings.scans / settings.rate
            data = self.usb.read_data(want * 2, int(wait * 1000))
        finally:
            self.stop()
        if len(data) != want * 2:
            raise DaqError(f"got {len(data) // 2} of {want} samples")
        raw = struct.unpack(f"<{want}h", data)
        return [[v * ch.range / 32768 for v in raw[i::n]] for i, ch in enumerate(settings.channels)]

    def record(self, settings, write, seconds=None, on_progress=None, stop=None):
        """Record continuously. write(bytes) gets raw 16-bit samples. Returns the sample count.

        stop: a threading.Event that ends the recording, noticed within 0.2 s even when no samples arrive.
        """
        if settings.scans:
            raise ValueError("record() needs scans=0; use seconds to limit it")
        self.configure(settings)
        n = len(settings.channels)
        limit = None if seconds is None else round(seconds * settings.actual_rate) * n * 2
        total, checked = 0, time.monotonic()
        self.usb.clear_data_pipe()
        # about 50 ms per USB read, in whole 64-byte packets, so slow rates still arrive promptly
        size = max(64, min(16384, int(settings.actual_rate * n * 2 * 0.05) // 64 * 64))
        data, stop_reads = self.usb.stream(size)
        try:
            self._start(0)
            while (limit is None or total < limit) and not (stop and stop.is_set()):
                try:
                    block = data.get(timeout=0.2 if stop else 1.0)
                except queue.Empty:  # nothing arrived in time: slow rate or waiting for a trigger
                    block = b""
                if isinstance(block, Exception):
                    raise block
                if limit is not None:
                    block = block[:limit - total]
                if block:
                    write(block)
                    total += len(block)
                if time.monotonic() - checked > 1:
                    self.check()
                    checked = time.monotonic()
                    if on_progress:
                        on_progress(total // 2)
            self.check()
        except KeyboardInterrupt:
            pass
        finally:
            try:
                self.stop()
            finally:  # also when the unit was unplugged
                stop_reads()
        return total // 2
