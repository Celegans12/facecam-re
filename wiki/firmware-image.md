# Firmware image 4.09 (FW_Facecam_Base_4.09.bin)

Downloaded 2026-12-16 with the user's OK from Elgato's update feed (`https://edge.elgato.com/egc/es_content/assets/Facecam/firmware/FW_Facecam_Base_4.09.bin`). 2,371,712 B, SHA-256 `bf907aa4b70df2a3a7c0dc96ec91ade3663facadd2cfa136b9d55db8907b4a43`, MD5 = server ETag `35a6d6c5…5436`. Kept in `fw/4.09/` (not in git). Parser: `tools/fw_parse.py` (`--extract work/4.09`).

## Elgato header (decoded 2026-12-16)
Format from schlarpc/elgato-key-light-mini-firmware-re (2026-08, `docs/01-firmware-container.md`, `docs/04-security.md`), fields checked against our file:
| Off | Field | Ours |
|---|---|---|
| 0 | magic u16 0x00CE | CE 00 |
| 2 | header version u16 | 1 |
| 4 | ID text (41 B) | "Elgato Firmware - (c) Elgato Systems GmbH" |
| 45 | board type u8 | 0xCB = 203 |
| 46/48/50/52 | version major/minor/patch/build u16 | 4 / 9 / 0 / 100 |
| 54 | payload size u32 | 0x243000 (= file − 0x80) |
| 58 | payload offset u32 | 0x80 |
| 60 | reserved u16 | 0 |
| 62 | signature slot u16 | **3** (Key Light files use slot 2) |
| 64 | **Ed25519 signature** (64 B) over SHA-512(file[0:64] ‖ payload) | |

- **The camera never checks it:** the update streams only the payload (from 0x80), and neither the CX3 code nor the ISP blob contains SHA-512/SHA-256 IVs, SHA-512 round constants or Ed25519 constants (searched 2026-12-16). Only Elgato's host app can enforce it. The separate bootloader at flash 0-0x1FFFF is unknown but never sees the header either.
- **Elgato Studio 2.1 does not check it either** (no SHA-512/Ed25519 code or constants, checks only size, "Elgato Firmware" and 'CY'; re/reports/host-software.md §1.1, 2026-12-16). The only public key (Key Light slot 2, schlarpc) does not verify our file (`tools/fw_sigcheck.py`); the slot-3 key is not in any Studio binary.

## Layout
| File offset | Size | Content |
|---|---|---|
| 0x00000 | 0x80 | **Elgato header** (see above; Ed25519 signature slot 3). The header text also appears inside the CX3 image (0x12444) as a plain string; not used for verification. |
| 0x00080 | 0x34EB0 (216,752 B) | **Cypress CX3 boot image** ("CY", ctl 0x1C, type 0xB0), checksum OK (0x2F955B2B). Sections: 0x00000100 (0x2380, I-TCM vectors), 0x40003000-0x40035D00 (SRAM), entry **0x4001FB84**. Plain little-endian ARM926 code, not encrypted. |
| 0x34F30 | to 0x40080 | 0xFF padding |
| 0x40080 | ~0x203000 (to 0x24307F) | **ISP firmware ("2M")**, big-endian ARM code + tables, build "Jul 14 2022 14:50:21", tag `TST2207141447`; strings "Fujitsu", "FMSL", C++ RogueWave runtime, Japanese debug words (kando, giji). Sensor drivers **IMX462** and **IMX334**, gyro calib, "cyrus STT" capture state machine. Structure (re/reports/isp-firmware.md): 16 KB micro boot @ISP 0x01000100, main fw header @blob 0x4000 loaded at **0x27C00000** (entry 0x27C00040), 150-entry output-mode table @blob 0x200000 (→0x27DFC000). |
| 0x243080 | to end | zero padding |

So the file is probably a 1:1 image of the SPI flash from offset 0 (CX3 boot image at 0, ISP blob at 0x40000), plus the 0x80 header.

**Where the ISP blob ends up (Round 2, 2026-12-16, V from micro boot code):** the CX3 streams blob 0x4000..0x202FFF (+0x400 B of 0xFF) to the ISP, which writes it to its **own** 2 MB SPI NOR: ISP flash 0x0000-0x0FFF = "SGTY" boot header (built by the micro boot, not part of the file), **0x1000-0x1FEFFF = blob 0x4000-0x201FFF** (main firmware + output-mode table; loaded to 0x27BFF000 so the image starts at 0x27C00000), **0x1FF000 = blob 0x202000 "GNSO" boot config** (DRAM timings, entry 0x27C00040, load 0x27BFF000, size 0x1FF000). The micro boot erases ISP flash 0x1000-0x1FFFFF before every reload. re/reports/isp-firmware.md §R2.2.

## What the CX3 code shows (strings, 2026-12-16)
- Boot: CX3 starts, releases sensor/ISP reset, **"Starting 2M ISP Firmware download"**: it pushes the ISP firmware from SPI flash into the ISP over SPI ("ISP ROM Boot", "ISP Micro Boot", "Time taken from boot via HID").
- **Flash programming over HID:** `SPI_BurnFirmwareStart/Finished`, `HID_Prod_Packet`, `CX3 firmware download failed`, erase-sector routines, "Erasing user profile sector". So HID can erase and write SPI flash, as on the Cam Link 4K. Whether the 64-byte header is checked is still open.
- Settings in flash: profile, transfer mode (iso/bulk), codec, AE priority, AE speed, LED behaviour, "Manufacturer Data".
- UVC "command LOCK/UNLOCK" (a lock on vendor UVC commands), ISP register read/write requests, ISP/sensor colour bars.
- USB: SS/HS descriptors, BOS, MS OS descriptors; "Not Super speed enumeration with MUX_SEL low. Flipping Mux": USB-C orientation mux; the USB 2 stub is built in this firmware.
- Version print "Cypress CX3 FW Version:%d.%d, BUILD_DATE".

## Next
- Load the CX3 sections into Ghidra (ARM926 LE, base 0x40003000 + 0x100). Find the HID command dispatcher, the header/64-byte check, the UVC XU handlers (selector 19 SERVICE_MODE, lock/unlock) and the streaming/DMA path (latency).
- ISP blob: identify the CPU/base address (big-endian ARM), find sensor mode tables (IMX462 modes, frame timing).
