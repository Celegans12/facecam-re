# CX3 application code (fw 4.09), Ghidra

Decompiled 2026-12-16 offline: flat SRAM image 0x40003000-0x40035D00 + I-TCM block @0x100, ARM:LE:32:v5t, entry 0x4001FB84. 476 functions, 460 decompiled, 0 failures; ~74 % of the bytes are in functions (rest = strings/tables). RTOS: **ThreadX ARM9/RVDS** (Express Logic copyright string) = Cypress FX3 SDK. Code is ARM (339 ARM prologues, 4 Thumb).

How to rebuild (outputs in `work/`, not in git):
1. `tools/fw_parse.py fw/4.09/FW_Facecam_Base_4.09.bin --extract work/4.09`, then build `work/4.09/cx3_sram_40003000.bin` (sections at their addresses, gap zero-filled; snippet in log 2026-12-16).
2. `analyzeHeadless work/ghidra facecam_cx3 -import …cx3_sram_40003000.bin -loader BinaryLoader -loader-baseAddr 0x40003000 -processor ARM:LE:32:v5t -scriptPath re/ghidra -preScript Cx3Setup.java work/4.09/cx3_00000100.bin -postScript FindArmPrologues.java -postScript DecompileAll.java work/decomp`
3. `tools/cx3_strrefs.py <regex>`: string → functions whose literal pools point at it.

## Key functions
| Address | Role (from strings / code) |
|---|---|
| FUN_40003fb0 | **HID class request handler** (iface 2): GET_DESCRIPTOR report (0x22), GET_REPORT (1) returns 0x40-byte status, SET_REPORT (9) = firmware-update commands below |
| FUN_40004698 | Vendor HID packet dispatcher ("HID_Prod_Packet"): UVC LOCK/UNLOCK, profile-sector erase, ISP register read/write, ISP micro boot via HID, 2M ISP download |
| FUN_40008dc0 | UVC extension requests → HID bridge ("HandleUVCExtensionHIDRequests") |
| FUN_4000a17c | UVC XU handler: JPEG Q, AE mode, flicker, AWB lock, CAF scan range, MF lens preset, FW version… |
| FUN_400083b8 | prints "Cypress CX3 FW Version:%d.%d, BUILD_DATE" |
| FUN_40011cf8 | ISP microboot: reads **16 KB from SPI flash 0x60100** and pushes it to the ISP |
| FUN_40012688 | ISP 2M firmware download from flash |
| FUN_40003ad8 | SPI flash: write-enable (06), status (05), **64 KB block erase (D8) at sector<<16** or 4 KB (20) |
| FUN_40003ec8 | SPI flash write (page) |

## Firmware update over HID (SET_REPORT on interface 2), decoded 2026-12-16
Report buffer 0x102 bytes at 0x40032BCA: `[0]` ?, `[1]` command, `[2..0x101]` 256 data bytes. Reply status (GET_REPORT) `[0]=2, [1]=result` (0 OK, 0x0B fail, 0x0C unknown cmd).
| cmd | Action |
|---|---|
| **0xFB** | state=3; **erase 64 KB blocks 2..0x26 = flash 0x20000-0x26FFFF** (corrected 2026-12-16 from the disassembly at 0x40004174); reply [2,0] |
| **0xFF** | write 256 data bytes at flash **0x20100 + n·0x100** (n counts packets). On the first packet the first 2 data bytes are saved and replaced with FF FF (written last = commit). On write error: log, delay, reset sequence |
| **0xFA** | finish: write marker **0x80503525** at flash 0x20000, then the 2 saved bytes at 0x20100; reply; **device reset** |
| other | copied (0x40 B) to 0x40034BA5, reply [2,0x0C], event to the app thread (= the vendor "HID_Prod_Packet" commands handled by FUN_40004698) |

What follows (inferred, to verify):
- The streamed data is the update file **from offset 0x80**: flash 0x20100 = "CY" image (its "CY" magic is the 2 bytes held back), ISP firmware at 0x20100+0x40000 = 0x60100 (matches the microboot read). So the **0x80 Elgato header and its 64 opaque bytes never reach the camera**; any check of them is done by the host app.
- **No signature check in the device's update handler.** Only the boot path could check something.
- The CX3 BootROM boots from SPI offset 0, so flash **0x00000-0x1FFFF (128 KB) must hold a separate Elgato/CX3 bootloader** that checks the marker at 0x20000 and loads the app from 0x20100. That loader is **not in the update file and never erased by it** → likely recovery path if the app region is bad. Its behaviour is unknown (we have no copy).
- Settled 2026-12-16: Studio sends the whole payload (0x2430 packets, flash up to 0x2630FF) and the CX3 erases blocks 2..0x26 (to 0x26FFFF, CX3 study), so the tail lands in erased flash. Remaining host bug: the last packet is wrong (off-by-0x80: FF…+zeros instead of the real tail ending `C2 F2`). Full CX3 study: [re/reports/cx3-firmware.md](../re/reports/cx3-firmware.md).
- HID tags `D1 01` / `AA 01` (vendor dispatcher FUN_40004698) erase 64 KB block 0 / block 2 with 0xD8; `D1 02`/`AA 02` reset. Never send.
