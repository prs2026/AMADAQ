"""Decode a USBPcap recording of a DAQPad-6016 (complete, unlike VirtualBox's own).

    python usbpcap.py <capture.pcap> [HH:MM:SS from] [HH:MM:SS to]
"""
import datetime
import struct
import sys

WINDOW = {2: "Interrupt_A_Ack", 3: "Interrupt_B_Ack", 4: "AI_Command_2", 5: "AO_Command_2",
          6: "G0_Command", 7: "G1_Command", 8: "AI_Command_1", 9: "AO_Command_1",
          10: "DIO_Output", 11: "DIO_Control", 12: "AI_Mode_1", 13: "AI_Mode_2",
          14: "AI_SI_Load_A", 16: "AI_SI_Load_B", 18: "AI_SC_Load_A", 20: "AI_SC_Load_B",
          23: "AI_SI2_Load_A", 25: "AI_SI2_Load_B", 56: "Clock_and_FOUT", 57: "IO_Bidirection_Pin",
          58: "RTSI_Trig_Direction", 59: "Interrupt_Control", 60: "AI_Output_Control",
          61: "Analog_Trigger_Etc", 62: "AI_START_STOP_Select", 63: "AI_Trigger_Select",
          64: "AI_DIV_Load_A", 72: "Joint_Reset", 73: "Interrupt_A_Enable",
          75: "Interrupt_B_Enable", 77: "AI_Personal", 82: "Config_Memory_Clear",
          83: "ADC_FIFO_Clear", 84: "DAC_FIFO_Clear", 87: "AI_Mode_3"}


def transfers(path):
    """Yield (time, kind, setup or endpoint, data); kind is ctl, bulk or int."""
    with open(path, "rb") as f:
        buf = f.read()
    pos, pending = 24, {}
    while pos + 16 <= len(buf):
        sec, usec, cap, _ = struct.unpack("<IIII", buf[pos:pos + 16])
        d = buf[pos + 16:pos + 16 + cap]
        pos += 16 + cap
        if len(d) < 27:
            continue
        hlen, irp, status, _, info, _, _, ep, xfer, _ = struct.unpack("<HQIHBHHBBI", d[:27])
        t, done, body = sec + usec / 1e6, info & 1, d[hlen:]
        if xfer == 2:
            if not done and len(body) >= 8:
                pending[irp] = t, struct.unpack("<BBHHH", body[:8]), body[8:]
            elif done and irp in pending:
                t0, setup, out = pending.pop(irp)
                yield t0, "ctl", setup, body if setup[0] & 0x80 else out
        elif body and bool(done) == bool(ep & 0x80):  # the direction that carries data
            yield t, {1: "int", 3: "bulk"}.get(xfer, "?"), ep, body


def writes(setup, data):
    """Register writes in one 0x91 (16-bit) or 0x11 (8-bit) request, or None."""
    rt, req, value, index, n = setup
    if rt != 0x40 or req not in (0x91, 0x11):
        return None
    if n == 0:
        return [(index, value)]
    if req == 0x91:
        return [struct.unpack("<BH", data[i:i + 3]) for i in range(0, len(data) - 2, 3)]
    return [(data[i], data[i + 1]) for i in range(0, len(data) - 1, 2)]


def main():
    path, lo, hi = (sys.argv[1:] + ["", "~"])[:3] if len(sys.argv) < 4 else sys.argv[1:4]
    window = 0
    for t, kind, what, data in transfers(path):
        clock = datetime.datetime.fromtimestamp(t).strftime("%H:%M:%S.%f")[:-3]
        if not lo <= clock < hi:
            continue
        if kind != "ctl":
            print(clock, f"{kind} {what:02x}  {len(data)} bytes  {data[:16].hex(' ')}")
            continue
        regs = writes(what, data)
        if regs is None:
            print(clock, "request %02x/%02x value=%04x index=%04x len=%d" % what, data[:32].hex(" "))
            continue
        out = []
        for reg, val in regs:
            if what[1] == 0x91 and reg == 0:
                window = val
            elif what[1] == 0x91 and reg == 2:
                out.append(f"{WINDOW.get(window, window)}={val:04x}")
            else:
                out.append(f"{'w' if what[1] == 0x91 else 'b'}{reg:02x}={val:0{4 if what[1] == 0x91 else 2}x}")
        print(clock, " ".join(out))


if __name__ == "__main__":
    main()
