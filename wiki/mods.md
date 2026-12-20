# Firmware mods: designs and status

Full address-level design, evidence and recovery analysis: [../re/reports/mod-design.md](../re/reports/mod-design.md). Patch specs: `tools/patches/*.json`, built with `tools/fw_patch.py` into `work/patched/` (not in git). **Nothing has been flashed.** Any flash needs an explicit OK and the plan in SAFETY.md.

## How a mod is built
`tools/.venv/Scripts/python.exe -I tools/fw_patch.py fw/4.09/FW_Facecam_Base_4.09.bin tools/patches/<spec>.json` → checks every old byte, applies, recomputes the CY checksum, keeps the Elgato header (signature stale; nobody checks it), re-parses. `--selftest` = no-op identity + apply/revert of every spec (passes 2026-12-16).

## Status (2026-12-16)
| Mod | Spec | Status |
|---|---|---|
| **540p120 UYVY** (960×540 at 120 + 60 fps) | mode_540p120 | designed; 15 descriptor bytes; firmware already has the table entry 0x40032720, probe id 3 and ISP output 0x69; open: ISP really switches the sensor to 120 fps |
| 720p120 UYVY | mode_720p120_exp | experimental: frame index 4→5, entry 0x40032768 1284→1280; 2560-B lines on the 24-bit GPIF untested |
| 1080p > 60 fps | — | not feasible for UYVY (GPIF ~298 MB/s, iso 368.6 MB/s); MJPEG 1080p120 would need ISP table/encoder work |
| XU 21 GET fix | xu21_getfix | ready (1 instruction at 0x4000cd24) |
| XU 28 SET fix | xu28_setfix | ready (0x4000d210-0x4000d247) |
| XU 16 exposed | xu16_expose | ready |
| No USB 2 flash self-write | usb2_noflash | ready (0x40006b54, 0x40006af8) |
| Windows PU/CT controls | vc_gate_noncur, msos_nosuspend | cause found (I): VC requests STALL while `glIspReady`=0, which happens after every selective-suspend resume (ISP restart); Windows does suspend the camera (registry). Run the read-only host test first |
| UVC PTS/SCR flags | uvc_hdr_nopts | ready (1 byte); real timestamps = design |
| DMA reset 100 → 5 ms | dmareset_fast | ready |
| **First flash test** | first_test | ready: bcdDevice 0x0408 + HID BB 4.8 (Studio then offers the official 4.09 = rollback) + XU 21 fix. Waiting for the user's OK and our HID flasher (not written yet) |

## Recovery (summary)
1. Software: patched app's own HID update (or Studio, thanks to the 4.8 marker) → reflash stock 4.09.
2. Elgato loader service mode (flash 0-0x1FFFF) after an erased app marker: behaviour unknown.
3. ROM USB fallback 04B4:00F3 (CX3 SPI boot always has it) forced by holding the SPI flash during power-up, then RAM-load the stock CY image → stock app runs → path 1.
4. SPI clip + CH341A (check 1.8/3.3 V; CX3 RESET# low tri-states its pins): full dump first is the only way to get a copy of the loader.
5. PMODE strap rework (last resort).
