"""Assign Windows' built-in WinUSB driver to connected DAQPad-6016 units. Run as administrator.

Undo: Device Manager > Universal Serial Bus devices > the unit > Uninstall device.
"""
import ctypes as C
import subprocess
import sys
import winreg
from ctypes import wintypes as W

HARDWARE = r"USB\VID_3923&PID_70FB"
INTERFACE = "{6B1C0E52-8D1F-4C57-9C62-6016DA900001}"  # ours; libusb needs one to open the unit
INF = r"C:\Windows\INF\winusb.inf"


class GUID(C.Structure):
    _fields_ = [("a", W.DWORD), ("b", W.WORD), ("c", W.WORD), ("d", C.c_ubyte * 8)]


class DevInfo(C.Structure):
    _fields_ = [("cb", W.DWORD), ("cls", GUID), ("inst", W.DWORD), ("r", C.c_void_p)]


class InstallParams(C.Structure):
    _fields_ = [("cb", W.DWORD), ("flags", W.DWORD), ("flags_ex", W.DWORD), ("hwnd", W.HWND),
                ("handler", C.c_void_p), ("ctx", C.c_void_p), ("q", C.c_void_p), ("cls", C.c_void_p),
                ("r", W.DWORD), ("path", W.WCHAR * 260)]


class DrvInfo(C.Structure):
    _fields_ = [("cb", W.DWORD), ("type", W.DWORD), ("r", C.c_void_p), ("desc", W.WCHAR * 256),
                ("mfg", W.WCHAR * 256), ("provider", W.WCHAR * 256), ("date", W.FILETIME), ("ver", C.c_uint64)]


setup = C.WinDLL("setupapi", use_last_error=True)
newdev = C.WinDLL("newdev", use_last_error=True)
setup.SetupDiCreateDeviceInfoList.restype = C.c_void_p


def ok(result, what):
    if not result:
        raise OSError(f"{what}: {C.WinError(C.get_last_error())}")


def install(instance):
    devs = C.c_void_p(setup.SetupDiCreateDeviceInfoList(None, None))
    dev = DevInfo(cb=C.sizeof(DevInfo))
    ok(setup.SetupDiOpenDeviceInfoW(devs, instance, None, 0, C.byref(dev)), "open device")
    par = InstallParams(cb=C.sizeof(InstallParams))
    ok(setup.SetupDiGetDeviceInstallParamsW(devs, C.byref(dev), C.byref(par)), "get parameters")
    par.flags |= 0x10000  # look only in the INF named here
    par.flags_ex |= 0x800  # include drivers Windows would not pick by itself
    par.path = INF
    ok(setup.SetupDiSetDeviceInstallParamsW(devs, C.byref(dev), C.byref(par)), "set parameters")
    ok(setup.SetupDiBuildDriverInfoList(devs, C.byref(dev), 1), "list drivers")
    i, drv = 0, DrvInfo(cb=C.sizeof(DrvInfo))
    while setup.SetupDiEnumDriverInfoW(devs, C.byref(dev), 1, i, C.byref(drv)):
        if drv.desc.lower() == "winusb device":
            break
        i += 1
    else:
        raise OSError("Windows did not offer its WinUSB driver")
    ok(setup.SetupDiSetSelectedDriverW(devs, C.byref(dev), C.byref(drv)), "select driver")
    reboot = W.BOOL()
    ok(newdev.DiInstallDevice(None, devs, C.byref(dev), C.byref(drv), 0, C.byref(reboot)), "install")
    key = rf"SYSTEM\CurrentControlSet\Enum\{instance}\Device Parameters"
    with winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, key, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "DeviceInterfaceGUIDs", 0, winreg.REG_MULTI_SZ, [INTERFACE])
    subprocess.run(["pnputil", "/restart-device", instance], check=False, stdout=subprocess.DEVNULL)
    print(f"{instance}: {drv.desc} installed" + (", restart Windows to finish" if reboot else ""))


def main():
    out = subprocess.run(["pnputil", "/enum-devices", "/connected"], capture_output=True, text=True).stdout
    units = [w for w in out.split() if w.upper().startswith(HARDWARE + "\\")]
    if not units:
        sys.exit("No DAQPad-6016 connected (or a virtual machine is using it)")
    for unit in units:
        install(unit)


if __name__ == "__main__":
    main()
