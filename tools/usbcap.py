"""Decode a VirtualBox USB recording (pcapng, usbmon headers) of a DAQPad-6016.

    python usbcap.py volts <capture> [range in volts, one per reading]
    python usbcap.py regs  <capture> [HH:MM:SS from] [HH:MM:SS to]

VirtualBox stores only the first 8 bytes of a long control write (marked "cut")
and nothing at all of the data in a control write of 8 bytes or less (marked
"data not recorded"). Bulk data (the samples) is complete.
"""
import datetime
import struct
import sys

STC_WINDOW = {4: "AI_Command_2", 8: "AI_Command_1", 12: "AI_Mode_1", 13: "AI_Mode_2",
              14: "AI_SI_Load_A", 16: "AI_SI_Load_B", 18: "AI_SC_Load_A", 20: "AI_SC_Load_B",
              60: "AI_Output_Control", 62: "AI_START_STOP_Select", 63: "AI_Trigger_Select",
              72: "Joint_Reset", 73: "Interrupt_A_Enable", 77: "AI_Personal",
              82: "Config_Memory_Clear", 83: "ADC_FIFO_Clear", 87: "AI_Mode_3"}


def records(path):
    """Yield (time, 'S'ubmit or 'C'omplete, transfer type, endpoint, status, first 8 bytes, data)."""
    buf = open(path, "rb").read()
    pos = 0
    while pos + 12 <= len(buf):
        kind, size = struct.unpack("<II", buf[pos:pos + 8])
        if size < 12 or pos + size > len(buf):
            break  # the recording was still being written
        if kind == 6:
            cap = struct.unpack("<I", buf[pos + 20:pos + 24])[0]
            d = buf[pos + 28:pos + 28 + cap]
            h = struct.unpack("<QBBBBHbbqiiII", d[:40])
            yield h[8] + h[9] / 1e6, chr(h[1]), h[2], h[3], h[10], d[40:48], d[64:]
        pos += size


def samples(path, gap=1.0):
    """Group the 16-bit samples from bulk endpoint 0x82 into readings split by pauses."""
    out, last = [], None
    for t, what, xfer, ep, _, _, data in records(path):
        if what == "C" and xfer == 3 and ep & 0x7F == 2 and data:
            if last is None or t - last > gap:
                out.append((t, bytearray()))
            out[-1][1].extend(data)
            last = t
    return [(t, struct.unpack("<%dh" % (len(b) // 2), b[:len(b) // 2 * 2])) for t, b in out]


def registers(path):
    pending = None
    for t, what, xfer, ep, _, first, _ in records(path):
        if what != "S" or xfer != 2:
            continue
        if pending:
            _, req = pending
            pending = None
            body, cut = first, " ...cut"
            if req == 0x91:  # list of {register: u8, value: u16}
                parts, i = [], 0
                while i + 3 <= len(body):
                    reg, val = body[i], struct.unpack("<H", body[i + 1:i + 3])[0]
                    parts.append(f"window={val} {STC_WINDOW.get(val, '')}".strip() if reg == 0
                                 else f"r{reg:02x}={val:04x}")
                    i += 3
                yield t, "write list  " + ", ".join(parts) + cut
            else:
                yield t, f"request {req:02x}  {body.hex(' ')}{cut}"
            continue
        rt, req, val, idx, n = struct.unpack("<BBHHH", first)
        if rt == 0x40 and n > 8:
            pending = n, req
        elif rt == 0x40 and n:
            yield t, f"request {req:02x}  {n} bytes, data not recorded"
        elif rt == 0x40:
            yield t, f"write {'16' if req == 0x91 else '8 '}    r{idx:02x}={val:04x} (request {req:02x})"
        elif rt == 0xC0:
            yield t, f"read  {n} byte r{idx:02x} (request {req:02x})"


def main():
    cmd, path, rest = sys.argv[1], sys.argv[2], sys.argv[3:]
    clock = lambda t: datetime.datetime.fromtimestamp(t).strftime("%H:%M:%S.%f")[:-3]
    if cmd == "volts":
        for i, (t, s) in enumerate(samples(path)):
            r = float(rest[i]) if i < len(rest) else 10.0
            print(f"{clock(t)}  {len(s):6d} samples  +/-{r:g} V  mean {sum(s) / len(s) * r / 32768:.5f} V")
    else:
        lo, hi = (rest + ["", "~"])[0], (rest + ["", "~"])[1] if len(rest) > 1 else "~"
        for t, line in registers(path):
            if lo <= clock(t) < hi:
                print(clock(t), line)


if __name__ == "__main__":
    main()
