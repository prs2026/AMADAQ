"""USB access to a DAQPad-6016 through WinUSB/libusb (pip install libusb1)."""
import queue
import threading

VENDOR, PRODUCT = 0x3923, 0x70FB
DATA_IN = 0x82
TIMEOUT = 2000  # ms


def find_serials():
    """Serial numbers of the connected units."""
    import usb1
    with usb1.USBContext() as ctx:
        return [d.getSerialNumber() for d in ctx.getDeviceIterator(skip_on_error=True)
                if (d.getVendorID(), d.getProductID()) == (VENDOR, PRODUCT)]


class UsbLink:
    def __init__(self, serial=None):
        import usb1
        self._usb1 = usb1
        self._ctx = usb1.USBContext()
        self._ctx.open()
        found = [d for d in self._ctx.getDeviceIterator(skip_on_error=True)
                 if (d.getVendorID(), d.getProductID()) == (VENDOR, PRODUCT)]
        for dev in found:
            handle = dev.open()
            self.serial = handle.getSerialNumber()
            if serial in (None, self.serial):
                break
            handle.close()
        else:
            self._ctx.close()
            raise OSError(f"No DAQPad-6016 {serial or ''} found ({len(found)} connected)")
        self._h = handle
        handle.claimInterface(0)
        handle.setInterfaceAltSetting(0, 2)  # the setting with all four data endpoints

    def write(self, request, value=0, index=0, data=b""):
        self._h.controlWrite(0x40, request, value, index, data, TIMEOUT)

    def read(self, request, value, index, length):
        return bytes(self._h.controlRead(0xC0, request, value, index, length, TIMEOUT))

    def clear_data_pipe(self):
        self._h.clearHalt(DATA_IN)

    def read_data(self, length, timeout):
        return bytes(self._h.bulkRead(DATA_IN, length, timeout))

    def stream(self, size=8192, depth=32):
        """Start queued reads. Returns (queue of bytes or exceptions, stop function)."""
        out, stopping, usb1 = queue.Queue(), threading.Event(), self._usb1

        def done(tr):
            status = tr.getStatus()
            if tr.getActualLength():
                out.put(bytes(tr.getBuffer()[:tr.getActualLength()]))
            if status == usb1.TRANSFER_COMPLETED and not stopping.is_set():
                tr.submit()
            elif status not in (usb1.TRANSFER_COMPLETED, usb1.TRANSFER_CANCELLED):
                out.put(OSError(f"USB read failed, status {status}"))

        transfers = []
        for _ in range(depth):
            tr = self._h.getTransfer()
            tr.setBulk(DATA_IN, size, callback=done, timeout=0)
            tr.submit()
            transfers.append(tr)

        def pump():
            while any(t.isSubmitted() for t in transfers):
                self._ctx.handleEventsTimeout(0.1)

        thread = threading.Thread(target=pump, daemon=True)
        thread.start()

        def stop():
            stopping.set()
            for tr in transfers:
                if tr.isSubmitted():
                    try:
                        tr.cancel()
                    except usb1.USBErrorNotFound:
                        pass
            thread.join(2)

        return out, stop

    def close(self):
        self._h.releaseInterface(0)
        self._h.close()
        self._ctx.close()
