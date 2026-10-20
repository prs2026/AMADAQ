"""List NI-DAQmx devices, cDAQ chassis, attached modules, and channels.

This script only queries the NI-DAQmx system configuration; it does not create
an acquisition task or change device settings.
"""

from __future__ import annotations

import argparse
import sys

try:
    from nidaqmx.system import Device, System
except ImportError:
    print(
        "nidaqmx is not installed. Run: python -m pip install -r requirements.txt",
        file=sys.stderr,
    )
    raise SystemExit(1)


def names(collection) -> list[str]:
    """Return physical-channel names without assuming a collection version."""
    return [channel.name for channel in collection]


def print_device(device, indent: str = "") -> None:
    product_type = getattr(device, "product_type", "unknown")
    serial_number = getattr(device, "serial_num", 0)
    product_number = getattr(device, "product_num", 0)

    print(f"{indent}{device.name}: {product_type}")
    print(f"{indent}  product number: {product_number}")
    print(f"{indent}  serial number:  {serial_number or 'not reported'}")

    # Ethernet properties are available on network cDAQ chassis, but may not
    # be supported by every device, so query them defensively.
    for label, attribute in (
        ("hostname", "tcpip_hostname"),
        ("IP address", "tcpip_ethernet_ip"),
    ):
        try:
            value = getattr(device, attribute)
        except Exception:
            value = None
        if value and value not in ("0.0.0.0", ""):
            print(f"{indent}  {label}:       {value}")

    try:
        modules = list(device.chassis_module_devices)
    except Exception:
        modules = []
    if modules:
        print(f"{indent}  attached modules: {', '.join(module.name for module in modules)}")

    channel_groups = (
        ("analog input", "ai_physical_chans"),
        ("analog output", "ao_physical_chans"),
        ("digital input lines", "di_lines"),
        ("digital output lines", "do_lines"),
        ("counter input", "ci_physical_chans"),
        ("counter output", "co_physical_chans"),
    )

    for label, attribute in channel_groups:
        try:
            channel_names = names(getattr(device, attribute))
        except Exception:
            channel_names = []
        if channel_names:
            print(f"{indent}  {label}: {', '.join(channel_names)}")


def is_chassis(device) -> bool:
    """Identify cDAQ chassis by name or product type."""
    name = device.name.lower()
    product_type = str(getattr(device, "product_type", "")).lower()
    return name.startswith("cdaq") and "mod" not in name or "cdaq" in product_type


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Discover NI-DAQmx devices and attached cDAQ modules."
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="show every NI-DAQmx device instead of only cDAQ devices/modules",
    )
    parser.add_argument(
        "--ip",
        metavar="ADDRESS",
        help=(
            "add the cDAQ network device using its IPv4 address or hostname "
            "before listing devices"
        ),
    )
    parser.add_argument(
        "--reserve",
        action="store_true",
        help="reserve the network cDAQ for this computer when using --ip",
    )
    args = parser.parse_args()

    if args.reserve and not args.ip:
        parser.error("--reserve requires --ip")

    if args.ip:
        try:
            device = Device.add_network_device(
                args.ip,
                attempt_reservation=args.reserve,
            )
            print(f"Added network device {device.name} at {args.ip}.\n")
        except Exception as exc:
            print(f"Could not add network device {args.ip}: {exc}", file=sys.stderr)
            print(
                "Confirm the IP address in NI MAX and verify that the computer and "
                "cDAQ are on the same network.",
                file=sys.stderr,
            )
            return 1

    system = System.local()
    devices = list(system.devices)

    if not devices:
        print("No NI-DAQmx devices found.")
        print(
            "If NI MAX can see an Ethernet cDAQ, run this script with its IP "
            "address, for example:"
        )
        print("  python discover_daq.py --ip 192.168.1.100")
        return 0

    print(f"Found {len(devices)} NI-DAQmx device(s):\n")

    displayed = 0
    for device in devices:
        if args.all or is_chassis(device) or device.name.lower().startswith("cdaq"):
            print_device(device)
            print()
            displayed += 1

    if displayed == 0:
        print("No cDAQ chassis or modules were found.")
        print("Use --all to show every device known to NI-DAQmx.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
