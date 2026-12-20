# Facecam vendor HID commands: authoritative table (fw 4.09)

2026-12-16 audit. Offline only, nothing sent to the camera. Sources: CX3 decompile (`work/decomp/cx3_sram_40003000.bin.c`), the dispatcher jump table read from the image bytes, and the Elgato Studio 2.1 tag map (re/reports/host-software.md §2.1). **V** = read in CX3 code or data; **I** = inferred. This page supersedes the tag tables in host-software.md §2.1 and cx3-firmware.md §4 where they differ (differences listed at the end).

## Transport (V)
- Host → camera: HID class **SET_REPORT** (bmRequestType 0x21, bRequest 9, wIndex 2) on EP0, up to 1024 B. The camera has no report IDs. Byte [0] is ignored (Studio sends 0x00), **byte [1] = tag**, [2..] = arguments. `Hid_ClassRequestHandler` 0x40003fb0 copies the first 0x102 B.
- Tags **FB / FF / FA** run directly in the EP0 callback (firmware update). Every other byte value is copied (first **0x40 B only**) to `gHidProdPacket` 0x40034ba5, the reply buffer is preset to `[02, 0C]` (= pending) and event 4 wakes the app thread, which runs `CyCx3_HandleUVCExtensionHIDRequests` 0x40004698.
- Camera → host: **GET_REPORT** returns 0x40 B: `[0]=length, [1]=status, [2..]=data` (Studio's buffer shows it shifted by one, with the report-ID byte first).
- Dispatcher = `switch(tag − 0xA1)` with 0x55 entries at 0x400046e8. **Exactly 29 tags have handlers** (list below); every other value (including 0x00 and anything below 0xA1) gives `[02, 04]` after a 10 ms sleep.
- **Stale-pending rule (V):** several handlers return without writing a reply when an argument is invalid. The preset `[02, 0C]` then stays in the buffer, so a polling host (Studio re-reads every 30 ms, 5 tries) sees "pending" until it gives up. Marked "→ pending" below.
- Status codes: 0 OK, 2 flash/read error, 3 reset follows, 4 bad tag or argument, 6 ISP micro boot failed, 7 ISP download failed, 8 camera suspending (written by the suspend path), 0x0B flash erase/write failed, 0x0C pending, 0x10 ISP start failed, 0x12 UVC locked, 0x40 bad F3 argument.
- The UVC lock (`B6 01`) only blocks B1 and B3 here, plus UVC SET_CUR. It does **not** block any erase command.

## Table

Columns: Flash = what the CX3 itself erases/writes in SPI NOR; Danger: **NEVER** = in the SAFETY.md never-list, OK-ask = harmless but writes flash (user OK needed per SAFETY.md), read = read-only.

| Tag | Host name (Studio) | Args | Reply | Effect (V) | Flash | Danger |
|---|---|---|---|---|---|---|
| A1 | LED_CONTROL | [2]=entry 0..6, [3]=flags (bit 7 = on), [4..5]=blink period ms (u16 LE) | [2,0]; entry > 6 → pending | writes `glLedBehaviorTable` 0x4003049e entry (RAM). Entry 0 with bit 7 → LED state 2, entry 0 without → state 1, entry 3 while idle → state 4, entry 4 while streaming → state 5 | **none** (persisted only by a later B3) | RAM; SAFETY.md lists it as a flash writer, the CX3 code does not write flash for A1 |
| A2 | READ_LED_STATUS | [2]=entry 0, 2..6 (1 rejected) | [5,0,flags,period lo,period hi]; bad → [2,0] | reads LED table entry | – | read |
| AA | CX3_FLASH_ERASE | [2]=1 | [2,0] / [2,2] | **64 KB erase of block 2 (0x20000-0x2FFFF)**: app marker + first 64 KB of the CX3 app | ERASE | **NEVER** |
| AA | | [2]=2 | [2,3] | 10 ms, `CyU3PCx3DeviceReset(0,1)` (cold reset) | – | reset |
| AA | | other | → pending | nothing | – | |
| B1 | USER_PROFILE_SET | not locked; [2..7]="elFc\0\x02"; [0x0B]=category; records of 6 B `[id, ?, lo, hi, ?, ?]` from [0x0F] (max 8, the packet is cut at 0x40 B) | [2,0]; locked → [2,0x12]; bad magic/category → [2,4] | merges records into the RAM profile 0x400301e0. Category **2 = Camera Terminal** ids 2 (AE mode), 4 (exposure), 0x0B (zoom); **5 = Processing Unit** ids 2,3,5,7,8,0x0A,0x0B (map 0x400139c4); **6 = XU** ids 8, 0x12, 0x14, 0x1C; **0xA1 = LED** entries 3-6 (map 0x400139c0) | **cat 6 only: erase block 0x3F (0x3F0000-0x3FFFFF) and write the 0x78-B profile**. The settings at 0x3FE000-0x3FE015 are erased and not rewritten, so on the next boot transfer mode falls back to bulk, video modes/AE priority/AE speed to defaults (and the boot code rewrites them) | **NEVER** (cat 6) |
| B2 | USER_PROFILE_LOAD | [2]=category | [n·6+0x0E, 0, 12-B header from flash, [0x0B]=cat, [0x0D]=n·6, records] | reads 0x78 B at **flash 0x3F0000** and returns the records of that category; the reply is cut at 0x40 B (n ≤ 8) | read (fixed address) | read |
| B3 | USER_PROFILE_SAVE_DEFAULTS | – (not locked, RAM profile magic valid) | [2,0] / [2,2]; locked → [2,0x12]; bad RAM magic → [2,0x0C] stays | `Cx3Profile_CaptureCurrentState` (LED table + current UVC values into the RAM profile), then `Cx3Config_WriteProfileToFlash` | erase 0x3F + profile 0x3F0000 + settings 0x3FE000/001/00B/015 | OK-ask |
| B4 | USER_PROFILE_LOAD_DEFAULTS | – | [2,0]; flash profile invalid → pending | reads flash 0x3F0000, copies values into the UVC control tables, PLF flag, re-applies all controls to the ISP, LED state 4/5 | read | read (changes live image settings) |
| B5 | USER_PROFILE_CLEAR | – | [2,0] / [2,2] | "Erasing user profile sector": **erase block 0x3F** (profile and settings) | ERASE | **NEVER** |
| B6 | (not in Studio) | [2]=1 lock, 0 unlock, 2 query | [4,0,1,state] | UVC lock flag 0x4003322c: blocks UVC SET_CUR (CT/PU/XU, silently dropped) and HID B1/B3 | – | safe (RAM); `B6 02` read-only |
| B7 | TRANSFER_MODE | [2]=1 bulk, 0 iso, 2 query | [4,0,1,0] OK, [4,0,1,0xFF] write failed, query [4,0,1,mode] | capture state into the profile, write mode to 0x3FE000 via `Cx3Config_WriteProfileToFlash`, then **re-enumerate** (`Cx3UpdateUsbDescriptors`) | erase 0x3F + profile + settings | OK-ask |
| B8 | EXPOSURE_PRIORITY_SET | [2]=1, only while CT AE mode = 2 (auto); [3..10] each 0/1 (slots: [3]=540p30 … [10]=1080p60, see below) | [2,0]; bad → [2,4] | sets the AE-priority table 0x40032ba4 (flash 0x3FE00B). Per mode it becomes the ISP fps-mode byte (03.0A): 1 → 0, 0 → 4 (I: 0 = exposure priority, frame rate may drop; 4 = fixed frame rate) | erase 0x3F + profile + settings | OK-ask |
| B9 | EXPOSURE_PRIORITY_GET | [2]=1 | [0x0B,0,valid,8 slot bytes] (zeros unless AE mode = 2); else [2,4] | | – | read |
| BA | GET_MAX_PROFILES | – | [3,0,1] | one profile | – | read |
| BB | CX3_GET_FW_VERSION | – | [7,0,4,9,7,22,22] | CX3 version 4.9, build 22/7/22 (`glFwVersion` 0x400331a8) | – | read |
| BC | GET_CODEC | [2]=1 | [0x0B,0,1,codec slot bytes 1..8]; else [2,4] | video-mode/codec table 0x40032bb5 (flash 0x3FE001) | – | read |
| BD | SET_CODEC | [2]=1, [3..10] each < 6, not all 0 | [2,0]; bad → [2,4] | slots 3 and 6 forced 0, table set, profile/settings written; takes effect at the next enumeration | erase 0x3F + profile + settings | **NEVER** (can leave no usable video mode) |
| C1 | (not in Studio) | – | [0x0F,0, 12 B manufacturer data, board type 0xCB]; no "FW" magic → pending | reads 12 B at **flash 0x3E0000** ("FW" + serial) | read (fixed) | read (returns the serial: keep out of git) |
| C2 | MANUFACTURER_DATA_WRITE | [2..3]="FW", [2..13]=12 B written | [2,0] / [2,2]; no magic → pending | **erase block 0x3E and write 12 B** (USB serial) | ERASE+WRITE | **NEVER** |
| C3 | DMA_COMMIT_BUFFER_STATUS | – | [10,0, u16 @0x40034c38, u16 @0x40034c28, u32 @0x40032f48] | DMA/frame counters | – | read |
| C4 | CAMERA_CURRENT_STATUS | – | [0x10,0,2, streaming, streamed-once, W u16, H u16, fps, AE prio of current mode, 0, FourCC 4 B] | stream status | – | read |
| CC | ISP_GET_FW_VERSION | – | [0x20,0, ver hi, ver lo, bytes 4..0x20 of the ISP version block] | ISP version/date read from ISP memory 0x18001000 at boot (cached) | – | read |
| D1 | CX3_FLASH_ERASE_BOOTLOADER | [2]=1 | [2,0] / [2,2] | **64 KB erase of block 0 (0x000000-0x00FFFF) = start of the boot loader** | ERASE | **NEVER** (worst command in the firmware) |
| D1 | | [2]=2 | [2,3] | cold reset | – | reset |
| D1 | | other | → pending | nothing | – | |
| DD | ISP_REG_READ | [2]=category, [3]=byte | [3,0,value] (status 0 even if the I2C read failed) | 1-byte ISP category-register read over I2C 0x1F | – | read (ISP register reads have side effects only for 00.1C = INT clear) |
| EE | ISP_REG_WRITE | [2]=category, [3]=byte, [4]=value | [1] (only the length byte is written; status keeps the preset 0x0C) | 1-byte ISP category-register write; ISP write hooks run (mode changes, GPIO 0D.6D, boot category 0F) | – (ISP side effects) | **NEVER** |
| F1 | ISP_DISPLAY_COLOUR_BAR | [2]=0/1 | [2,0]; ISP error → pending | ISP colour-bar test pattern (0D.00) | – | safe-ish (RAM, image only), still a host write |
| F2 | SENSOR_DISPLAY_COLOUR_BAR | [2]=0/1 | [2,0]; ISP error → pending | sensor colour bars (0D.1D) | – | same |
| F3 | (not in Studio) | [2]=1, [3]='T' or 'N' | [2,0] / [2,2]; other [3] → [2,0x40] | GPIO 26 = 1, **4 KB erase at 0x3B000 and write "TM"/"NM"** (test-mode flag of an older layout; 0x3B000 is inside the 4.09 app image) | ERASE+WRITE (corrupts the app) | **NEVER** |
| F3 | | [2]=2 | [2,3] | cold reset | – | reset |
| F4 | (not in Studio) | – | [2,0] / [2,6] | ISP micro boot via HID: XRES pulse, wait INT, 0F.10 must be 1, 16 KB micro code from flash 0x60100 into ISP RAM 0x01000100, 0F.0C={1,0,1,0}, 0F.12=2, 0F.10 must become 4; sets the F5 permit flag 0x40032bc4 | read (fixed) | **NEVER** (ISP stops streaming; the micro boot is the ISP's own flash programmer) |
| F5 | (not in Studio) | needs F4 first, else [2,7] | [2,0x0C] while running, [4,0,ver] then [2,0] / [2,7] / [2,0x10] | **ISP 2M download over USB**: HID OUT EP 0x08 data → SPI to the ISP (GPIO 26 = 0) until ≥ 0x1FF000 B, 0F.10 must be 5, version 0A.02, ISP reset + start | – on the CX3 flash; **I: the ISP micro boot may program the ISP's own SPI flash** | **NEVER** |
| FB | CX3_FW_DOWNLOAD_START | – | success: `02 00` pushed with `CyU3PUsbSendEP0Data` after the OUT data stage (I: not a valid control-transfer phase), GET_REPORT buffer unchanged; erase error: GET_REPORT [2,0x0B] | LED state 3 (1 s blink); **erase 64 KB blocks 2..0x26 (0x20000-0x26FFFF)**, 100 ms before each; write offset := 0 | ERASE | **NEVER** |
| FF | (data) | [2..0x101] = 256 B | (none; ACK) | page-program 256 B at **0x20100 + offset**, offset += 0x100; first packet's bytes [2..3] held back and replaced by FF FF; no state or bound check | WRITE | **NEVER** |
| FA | CX3_FW_DOWNLOAD_END | – | `02 00` / `02 0B` pushed with SendEP0Data like FB (GET_REPORT buffer unchanged) | LED state 0; program marker 0x80503525 at 0x20000 and the 2 held bytes at 0x20100; cold reset | WRITE | **NEVER** |
| 00 | CAMERA_CURRENT_STATUS (alias) | – | [2,4] | **not handled by the CX3** (host-only alias in Studio's map) | – | harmless |
| any other | – | – | [2,4] | 10 ms sleep | – | harmless |

Slot order of the 9-byte tables (B8/B9/BC/BD and flash 0x3FE001/0x3FE00B): [0]=valid marker 1, [1] 540p30, [2] 540p60, [3] unused, [4] 720p30, [5] 720p60, [6] unused, [7] 1080p30, [8] 1080p60 (the HID packet carries [1..8] in bytes [3..10]). Codec values: 1 UYVY, 4 MJPEG, 5 both, other = off.

## Read-only subset (safe to send, still a HID output report: needs an explicit OK per SAFETY.md)
A2, B2, B6 02, B7 02, B9 01, BA, BB, BC 01, C1 (serial), C3, C4, CC, DD. None of these writes flash or changes state, except DD on 00.1C (clears the ISP interrupt factor, harmless when idle).

## Differences from earlier tables
- **A1 does not write flash** (RAM only); the never-list listed A1 with the flash writers. Studio's LED change is persisted only if a B3 follows.
- **B1 category 2 is the Camera Terminal**, not the Processing Unit (default record values: id 2 = 2 AE auto, id 4 = 156 = 15.6 ms exposure, id 0x0B = 1 zoom); cx3-firmware.md §5 said PU.
- **B1 category 6 erases the settings at 0x3FE000** and does not rewrite them: next boot resets transfer mode (bulk), codec table, AE priority, AE speed.
- **00 is not a CX3 tag** (Studio map alias): the camera answers [2,4].
- B6, C1, F3, F4, F5 exist only on the camera side (not in Studio's map). Tags in Studio's map not used by `CameraDeviceFacecam`: AA, B1, B2, B5, B8, B9, BA, BC, BD, C2, EE (legacy class or name only).
- EE never returns status 0 (only the length byte is set), so a Studio-style poller would treat it as pending.
- Invalid arguments to A1, AA, B4, C1, C2, D1, F1/F2 (on error), F3 leave the reply at "pending".
