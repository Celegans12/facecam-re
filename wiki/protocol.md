# Control protocol (UVC + HID), normal USB 3 mode

Main source: cali-sb/obtura (2026-10, PID 0x0078, fw 4.09, from Camera Hub USB captures). Not yet verified on our unit.

## UVC topology
Camera terminal = unit 1, Processing unit = 2, **Elgato XU = 3** GUID `{a8e5782b-36e6-4fa1-87f8-83e32b323124}`, output terminal = 4.

| XU selector | Meaning (CX3 code, re/reports/cx3-firmware.md; live ranges from BASICSUPPORT 2026-12-16) | Safety |
|---|---|---|
| 8 | metering (1 centre-weighted, 2 average), 1 B, live range 0-2 | ok to read |
| 16 | **hidden** (not advertised): GET-only 41 B version (ISP version string + CX3 4.09 + build date); Windows usbvideo cannot reach it | read |
| 18 | noise reduction, 1 B, 0-1 | read |
| **19** | `SERVICE_MODE`: **any SET_CUR erases flash 0x20000-0x2FFFF and cold-resets**; GET returns 0 | **never SET** |
| 20 | shutter, 4 B, 50 µs units, 1-5000 (up to 250 ms) | |
| 21 | AE speed, 2 B, 0-100 default 60 (GET_CUR bug: returns PU saturation) | |
| 22 / 23 / 24 | **not handled by the camera** (error 6); Studio 2.1 has dead getters named shutter/ISO/WB | — |
| 25 | AE lock, 1 B, 0-1 | |
| 26 | AE current value, 4 B, GET only (live statistic) | read |
| 27 | AE target value, 4 B, GET only (obtura: constant 11796) | read |
| 28 | PLF mode RAM flag, 2 B, 0-1 (SET bug: ignores the data stage) | never SET |

- Manual ISO = standard Brightness (ISO 100 → 0 … 6400 → 255).
- Elgato Studio 2.1 (re/reports/host-software.md, 2026-12-16) only writes sel 8 and 20; ISO/EV are both Brightness (EV = (b−128)/4.25, ±30); live ISO/shutter/WB come from ISP registers over HID `DD`, not from the XU.

## Vendor HID (interface 2, usage page 0xFF00, 1024 B reports)
- Normal mode: interrupt IN 0x89; host writes via SET_REPORT on EP0. Stub mode (ours now): interrupt OUT 0x08 only, see [device.md](device.md).
- Tags (first byte) seen/named: A2 LED, B2 user profile, B7 transfer mode, B9 exposure priority, BA max profiles, BC video modes, C3 DMA buffer state, DD ReadISPValue (`dd 06 06/07`, `dd 03 0e-11`), C4 polled, startup BB/CC/B2/B7.
- **Full tag table, packet layout and CX3 behaviour: [../re/reports/host-software.md](../re/reports/host-software.md) §2.1** (2026-12-16). Packet = `00 tag args…` zero-padded to 1024 via HidD_SetOutputReport; reply via GET_REPORT `[len][status][data]`, status 0x0C = pending (host re-reads every 30 ms).
- LED mode 0/1/2 = `A1 04 xx` + `A1 03 xx` (idx 4 streaming LED, 3 idle LED). Transfer mode `B7 01` = bulk, `B7 00` = iso, `B7 02` = get. Defaults: `B3` save, `B4` load (flash 0x3F0000).
- **Never send `D1` (`CX3_FLASH_ERASE_BOOTLOADER`: `D1 01` erases flash 0x0-0xFFFF, `D1 02` resets) or `AA` (`AA 01` erases block 2 = app marker).** Studio's "Set to Bootloader Mode" sends `D1 01` + `D1 02`.
- LED mode, profile save and bulk/iso mode are written over HID into flash. **Every HID write needs the user's OK** (the Cam Link sibling can erase flash this way).

## Formats (obtura lsusb)
- UYVY uncompressed (no YUY2), 1080p60 = 4,147,200 B/frame (~249 MB/s); MJPEG from fw 4.00+. Stills MJPEG 4128×3096/4128×2322.
- Default transfer: bulk (Windows/Intel Mac), iso on M1/Surface; stored in flash.

## Other tools
lente (Elgato Studio DLL decompiled, newer models), PrivateGER/ElgatoCam (Facecam 4K: XU7 sel 8 = JSON profile), joelpurra/uvcc, facecam-ubuntu (quirks: NV12/YU12 garbage, lockups after close, ~50 % first-open failures). No Linux uvcvideo quirk for 0fd9:0078 upstream.
