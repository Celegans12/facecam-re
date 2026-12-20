"""Read-only: print USB descriptors and strings of every Elgato (VID 0x0FD9) device.

Only standard GET_DESCRIPTOR requests are sent (libusb reads the cached descriptors on
Windows). No control writes, no HID reports, no UVC SET_CUR.

Run: tools/.venv/Scripts/python.exe -I tools/usb_desc.py
Needs: pyusb, libusb-package
"""
import usb.core
import usb.util
import libusb_package

VID = 0x0FD9


def main():
    be = libusb_package.get_libusb1_backend()
    found = False
    for d in usb.core.find(find_all=True, idVendor=VID, backend=be):
        found = True
        print(d)
        for idx in (d.iManufacturer, d.iProduct, d.iSerialNumber):
            if not idx:
                continue
            try:
                print(f"string {idx}: {usb.util.get_string(d, idx)!r}")
            except Exception as e:  # no driver access on some interfaces
                print(f"string {idx}: ERR {e}")
        print(f"speed={d.speed} (3=high/USB2, 4=super/USB3) bus={d.bus} addr={d.address}")
    if not found:
        print("no 0FD9 device found")


if __name__ == "__main__":
    main()
