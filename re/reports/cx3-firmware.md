# CX3 application firmware 4.09: full static analysis

2026-12-16. Offline only: flat SRAM image `work/4.09/cx3_sram_40003000.bin` (base 0x40003000) + I-TCM `cx3_00000100.bin` (base 0x100), Ghidra 12.2 project `work/ghidra/facecam_cx3`, capstone disassembly, Cypress FX3 SDK 1.3.4 libraries and source (`dl/fx3sdk/`, not in git). **Nothing was sent to the camera.** "Verified" (V) = read in code or data bytes; "inferred" (I) = interpretation, not tested. Several descriptor and control facts were cross-checked against our read-only descriptor dump (dumps/, 2026-12-16) and match.

## 0. Summary of key findings

| # | Finding | Status |
|---|---|---|
| 1 | 577 of 578 decompiled functions named: 404 FX3 SDK 1.3.4 / ThreadX / libgcc functions by byte signature (378 direct matches + call-target propagation), 173 app functions by strings and behaviour | V (SDK), V/I (app) |
| 2 | **HID 0xFB erases 64 KB blocks 2..0x26 = 0x20000-0x26FFFF** (loop end `cmp r8,#0x26` at 0x40004174), not ..0x25FFFF as the wiki said. The 0x243000-byte image written from 0x20100 ends at 0x263100, inside the erased range: the open question is closed | V |
| 3 | **HID vendor 0xD1 01 erases flash block 0 (0x000000-0x00FFFF) = the bootloader** (0x4000543c → 0x400054a0 `bl SpiFlash_EraseBlockOrReadStatus(1, 0)`). The most dangerous command in the firmware | V |
| 4 | **XU selector 19 SERVICE_MODE: any SET_CUR value erases 64 KB at 0x20000 (app marker + first 64 KB of app) and cold-resets** (0x4000c150). Same effect as HID AA 01. What the bootloader does then is unknown | V (erase), I (recovery) |
| 5 | **No arbitrary-address read** of CX3 memory or SPI flash exists in HID or UVC. Only fixed reads: HID B2 (profile 0x3F0000, 0x78 B), C1 (manufacturer data/serial 0x3E0000, 12 B). No read-only flash/bootloader dump path in the app | V |
| 6 | HID DD reads any ISP category register (1 B, I2C); HID EE writes any ISP register (dangerous). ISP memory-read primitive (I2C cmd 0x03) exists but only for fixed 0x18001000 | V |
| 7 | XU 21 = AE speed (0..100, def 60), 25 = AE lock, 28 = "PLF mode" RAM flag (SET ignores the data stage: bug). XU 16 (not advertised) = GET-only 41-byte FW version (ISP string + CX3 4.09 + date): safe read | V |
| 8 | No firmware update over XU; no signature/checksum check in the CX3 (0xFF/0xFA have no state check, no bounds check) | V |
| 9 | Plugging into USB 2 makes the firmware **erase/write flash 0x3D0000** itself (one-shot HS→SS retry flag, then cold reset) | V |
| 10 | Video: CSI-2 4 lanes → GPIF 16/24 bit → MANUAL_MANY_TO_ONE DMA, **4 buffers** of 54,864 B (bulk) / 36,816 B (iso) + 12 B UVC header. No frame buffer in the CX3: it adds < 1 ms at 1080p60 (I, from sizes). PTS/SCR flagged but always 0. Latency is in the ISP + host | V (config), I (timing) |
| 11 | Only one app thread (`30:UVC_app_thread`, prio 8, 4 KB). Debug UART TX-only 115200, all levels printed; no UART console | V |
| 12 | Settings/profile writes always erase the whole 64 KB block 0x3F (no wear levelling, no power-fail protection) | V |

### Corrections to the wiki
- cx3-code.md: 0xFB erases 0x20000-**0x26FFFF** (blocks 2..0x26), not 0x25FFFF.
- SAFETY.md never-rule text "0xFB (erases flash 0x20000-0x25FFFF)" should read 0x26FFFF.
- Add to never-rules: HID vendor D1 01 (erases bootloader block 0), AA 01 (erases app block), C2 (rewrites serial block 0x3E), F3 01 (writes into 0x3B000 = inside the 4.09 app image), B5/B1(cat 6)/B3/B7/B8/BD (rewrite block 0x3F), EE (ISP register write), F4/F5 (ISP reboot/download over USB). Avoid USB 2 ports when not needed (flash 0x3D0000 self-write).

## 1. Function naming and coverage

| Method | Count | Evidence |
|---|---|---|
| Byte signature vs FX3 SDK **1.3.4** `fx3_release` libs (`libcyfxapi.a`, `libcyu3lpp.a`, `libcyu3mipicsi.a`, `libcyu3threadx.a`) + libgcc | 378 functions | `tools/cx3_sigmatch.py`: relocation-masked function bytes, unique match in the image. 1.3.4 gives the most matches (582 refs vs 538 for 1.3.5, 463 for 1.3.3), so the app was built with SDK 1.3.4. Objects are armcc-built (`cyu3isr_armcc.o`), consistent with "ThreadX ARM9/RVDS" |
| Call/data-reference propagation | 50 functions + 28 labels | BL targets and literal-pool words of matched functions, named from the relocation symbol |
| App functions by strings/behaviour | 173 functions + 82 labels | debug strings (Cypress reference-design names like `CyCx3UvcAppDmaCallback`, `CyCx3_Isp_*`), call patterns, register use; inferred ones say so in the evidence column |
| Split pieces folded back | 42 | Ghidra had split functions at inner pushes / pre-push `cmp`/`ldr`; `kind=merge` rows in the TSV |
| Unnamed | 1 | 0x4000ff20 (bit-range helper next to `CyU3PToolChainInit`) |

**Coverage: 577 / 578 decompiled functions named (99.8 %).** Function count went from 460 to 578 because ~110 UVC control handlers and other functions only reached through jump tables were not created by auto-analysis (now found by `SplitAtPrologues.java`).

Files:
- `tools/cx3_sigmatch.py` (SDK matcher), `tools/cx3_names_build.py` (merges `work/sig_all.tsv` + `re/cx3_app_names.tsv` → `re/cx3_names.tsv`), `tools/cx3_merge_names.py` (one-off merge of the three analysis lists).
- `re/cx3_names.tsv` (745 rows: address, name, kind func/label/merge, evidence), `re/cx3_app_names.tsv` (hand names).
- Ghidra scripts: `re/ghidra/ApplyNames.java` (creates/renames/merges, evidence as comment), `SplitAtPrologues.java`, `FixSplits.java`.
- Rebuild: `analyzeHeadless work/ghidra facecam_cx3 -process cx3_sram_40003000.bin -noanalysis -scriptPath re/ghidra -postScript ApplyNames.java re/cx3_names.tsv -postScript DecompileAll.java work/decomp` (after the original import + `SplitAtPrologues` + `FixSplits` once).

Address map (approximate): app code 0x40003000-0x40010000 and 0x40010800-0x40012cc0 (ISP layer); `cyfxtx.c` (memory/DMA buffer helpers, built with the app) 0x4000fef8-0x400107f0; ThreadX/libgcc 0x40012968-0x40013030; strings/rodata 0x40013000-0x40018000; SDK libraries 0x40018000-0x4002Bxxx; RAM data/descriptors 0x40030000+; I-TCM 0x100-0x2480 (ISRs, ThreadX context switch).

## 2. Application map: threads, init, USB descriptors, USB-C mux

### 2.1 Threads and RTOS objects

| Thread | Created by | Entry | Prio / preempt | Stack | Slice | Notes |
|---|---|---|---|---|---|---|
| `30:UVC_app_thread` | `CyFxApplicationDefine` 0x400095c4 | `CyCx3UvcAppThreadEntry` 0x40008dc0 | 8 / 8 | 0x1000 (CyU3PMemAlloc) | none, autostart | **only app thread** (V) |
| `01_DMA_THREAD`, `02_SYSTEM_THREAD`, `03_PIB_THREAD`, `04_UIB_THREAD`, `05_LPP_THREAD`, `06_SIB_THREAD`, `07_DEBUG_THREAD`, `System Timer Thread` | FX3 SDK 1.3.4 | SDK | SDK defaults | | | names in image (V); SIB unused on CX3 |

Event-flag groups (all created in `CyFxApplicationDefine`, V):

| Group | Bit | Set by | Consumer / meaning |
|---|---|---|---|
| `glAppEvent` 0x40034c3c | 0x01 | `CyCx3UvcAppProgressTimer` 0x40005d60, `CyCx3UvcAppFrameStartTimer` 0x40005dd0, DMA cb (short frame / commit fail) | DMA reset: `CyCx3HandleDmaReset` 0x40008a00 |
| | 0x02 | USB event SUSPEND (0x40006928) | sensor XSHUTDOWN, `CyU3PMipicsiSleep`, `CyU3PSysEnterSuspendMode`, wake, ISP restart |
| | 0x04 | HID class handler `Hid_ClassRequestHandler` 0x40003fb0 (unknown cmd) | `CyCx3_HandleUVCExtensionHIDRequests` 0x40004698 HID_Prod_Packet (section 4/6) |
| | 0x08 | thread itself after 0x10/0x20/0x40 | sends VC interrupt status packet (EP 0x82/0x86): `01 03 00 <sel> 00` + 0x1b value bytes, commit 0x14 B |
| | 0x10/0x20/0x40 | **no setter found** (I: dead code) | AE status (sel 2) / AWB (sel 1) / AWB (sel 4) to host |
| `glStillEvent` 0x4003317c | 0x80 | DMA cons-event at frame end while still capture active; still failure | still capture in setup CB |
| `glIspIntrEvent` 0x40034cc0 | 0x01 | `CyCx3GpioIntrCB` 0x40005d98 on GPIO 44 | ISP "INTR high" waits (`Isp_GetIntrEvent` 0x40010800) |
| `glHidOutEvent` 0x40034ac4 | 0x04 | `Cx3HidOutDmaCB` 0x40005db4 (EP 0x08 OUT data) | HID vendor path (section 4/6) |

Timers (V): `glProgressTimer` 0x400331bc, cb 0x40005d60, one-shot; period `glFrameTimerPeriod` (initial 200 ms, then `dwFrameInterval>>10` ms = 162 ms @60 fps, 325 ms @30 fps, 500 ms for stills); armed at the first buffer of each frame, stopped at frame end; expiry = DMA reset. `glFrameStartTimer` 0x400331e8, cb 0x40005dd0, 1000 ms; re-armed after every DMA reset, stopped by the next produced buffer; expiry = DMA reset (flag 2, "DMA Reset not proper").

Main loop (0x40008dc0): `_txe_event_flags_get(glAppEvent, 0x7f, OR_CLEAR, wait 0)` (polling, no wait), then LED request `glLedState` 0x40032f59 (1 = re-send LED reg, 2..5 = behaviour table entries) via `Cx3LedStateApply` 0x40008d3c → ISP register write `CyCx3_Isp_LedFlashControl` 0x40012118 (the tally LED is driven through the ISP over I2C, not a CX3 GPIO; V). At SuperSpeed it first applies the flash profile ("Apply profile behavior": "elFc" v2 block → UVC control shadow values, section 4/B).

### 2.2 Boot / init sequence (V unless marked)

| # | Function | Action |
|---|---|---|
| 1 | `CyFxMain` 0x400096a0 | `CyU3PDeviceInit` (SYS_CLK 403 MHz setting, CPU/DMA/MMIO div 2, clkSrc 3), I-cache on / D-cache off, IO matrix: UART, I2C, SPI on, simple GPIO mask hi = 0x43000 (GPIO 44, 45, 50), `_tx_initialize_kernel_enter` |
| 2 | `CyFxApplicationDefine` | app thread + 4 event groups |
| 3 | `CyCx3UvcAppDebugInit` 0x40008988 | UART **115200 8N1, TX only (rxEnable 0)**, `CyU3PDebugInit(UART socket, level 10)` → every app print (levels 2/4/5/8) goes out |
| 4 | `CyCx3UvcAppInit` 0x400083b8 | `CyU3PMipicsiInitializeI2c(400 kHz)`; `CyU3PGpioInit` (int cb 0x40005d98) |
| 5 | | GPIO 41, 42 = inputs (override); `Cx3SpiInit` 20 MHz; GPIO 26 output **high**; 10 ms; GPIO 44 input, rising-edge interrupt (ISP INT) |
| 6 | | `CyU3PMipicsiInitializePIB`, `CyU3PUsbStart`, setup CB 0x40006c4c (fast enum), event CB 0x40006928, LPM CB 0x40005d58 (always accept) |
| 7 | `Cx3Config_LoadSettingsFromFlash` 0x40003768 | load settings: profile 0x3F0000 (0x78 B, magic "elFc" 00 02), transfer mode 0x3FE000, video modes 0x3FE001 (9 B), AE priority 0x3FE00B (9 B), AE speed 0x3FE015; repairs bad values and rewrites the profile (section 4/6) |
| 8 | `Cx3SetUsbDescriptorsAndDma` 0x400076e0 | descriptors (2.3), serial from flash 0x3E0000, endpoints, DMA channels (7.2) |
| 9 | `Cx3GpifLoadAndRegisterCB` 0x40008264 | `CyU3PMipicsiGpifLoad(24-bit, 0xD650 bulk / 0x8FD0 iso)`, `CyU3PDmaSocketRegisterCallback(GpifCB)`, GPIF disabled |
| 10 | | `CyU3PMipicsiInit`, `CyU3PMipicsiSetPhyTimeDelay(1, 0x0C)`, version 4.9 build **22/7/22** printed with BoardType (0xCB from the header copy at 0x4001304c) |
| 11 | | 20 ms; XRES=1, XSHUTDOWN=0 (sensor/ISP out of reset); 10 ms; ISP boot: `Isp_CheckFlashFwVersionNeedsOta` 0x40012160 check → `CyCx3_Isp_Camera_Firmware_Start` 0x40011c44(1)` start ISP firmware (sets `glIspReady`), else "ISP Firmware update starting" + micro boot + 2M download (section 4/6) |
| 12 | `CyCx3IspSensorResetRelease` 0x4000767c | ISP category-register write (table 0x40017711 entry 10); LED state 4 |
| 13 | | GPIO 22 (**MUX_SEL**) output low; frame-start timer created; **sleep 1000 ms** |
| 14 | | `CyU3PUsbControlUsb2Support(0)` (USB 2 disabled), `CyU3PConnectState(1, SS)`, 50 ms, poll ≤100×5 ms for a USB3 link-fail/compliance event; mux decision (2.4) |
| 15 | | 10 ms; progress timer created (200 ms, inactive) → "App init complete" |

Boot cost before USB connect: ≥1.04 s of fixed sleeps plus ISP firmware start (I: total enumeration delay well above 1 s).

### 2.3 USB descriptors in the image

#### Device-level (static, V)
| Descriptor | Addr | Content |
|---|---|---|
| SS device | 0x40014ee0 | bcdUSB 3.00, class EF/02/01 (IAD), EP0 512 (2^9), **VID 0FD9 PID 0078 bcdDevice 0x0409**, iManufacturer 1, iProduct 2, iSerial 11, 1 config |
| HS device (USB 2 stub) | 0x40014ece | bcdUSB 2.10, EF/02/01, EP0 64, **PID 0077, bcdDevice 0x0000**, iProduct **10**, no serial |
| BOS | 0x40014e39 | USB 2.0 ext (LPM, bmAttributes 2) + SS capability (speeds 0x000E, functionality 3 = SS, U1/U2 exit 0) |
| Device qualifier | 0x40014f64 | 02.00, EF/02/01, 64, 1 config |
| FS config | 0x40015019 | 9-byte config with **0 interfaces** (full speed unusable) |
| MS OS string (idx 0xEE) | 0x40014f00 | "MSFT100", vendor code 0x05 |
| MS OS ext. properties | 0x40014e60 | request bmRequestType 0xC1, bRequest 5 / wIndex 5, wLength 10 or 0x4C; one property `SelectiveSuspendEnabled` = DWORD 1 |

Strings: 0 LANGID 0x0409, 1 "Elgato", 2 "Elgato Facecam", 3 "USB-3.0", 4 "USB-2.1", 5 "USB-1.1", 6 "CX3 SNI - Front Camera", 7 "CX3 SNI - Rear Camera", 8 "CX3 HID Interface", 9 "CX3 SNI - IR Camera", 10 "USB3-REQUIRED-FOR-FACECAM", 11 serial (template "FW06K1A00001" at 0x40030484, overwritten with 12 ASCII bytes from **flash 0x3E0000** when they start with "FW"). Strings 7 and 9 are never referenced by a descriptor (leftover from a 3-camera Cypress/SNI reference design; the code still configures EP 0x86/0x87 for a "rear camera", I).

#### USB 2 stub configuration (0x40031bff, 0xAF B, V; matches device.md)
IAD (iFunction 10) → IF0 VC (CT bmControls 2A 22 02, PU 5B 15, XU unit 3 same GUID but bNumControls 6, bmControls F4 FF 01, int EP 0x82 64 B) → IF1 VS: input header claims **bNumFormats 2, wTotalLength 0x285 but no format/frame descriptors follow** (= why Windows usbvideo fails with code 10; deliberate), bulk EP 0x83 512 B → IF2 HID (report desc 0x22 B), **interrupt OUT EP 0x08** 1024 B. iConfiguration 4 "USB-2.1", 174 mA. So in USB 2 mode the only usable function is HID (the update channel).

#### SuperSpeed configuration (built at runtime, V)
`Cx3BuildSsConfigDesc` 0x40009ce4 assembles it into one of four RAM buffers (bulk 0x40030ac6/0x40031cd0, iso 0x4003127a/0x400313f8; "Both" = both codecs) from templates:

| Part | Template | Content |
|---|---|---|
| Header | 0x40030533 (0x87 B) | config (3 IF, iConfiguration 3, bus powered, bMaxPower 0x26 = 304 mA in SS 8 mA units), IAD IF0-1 (iFunction 2), IF0 VC: header UVC 1.10, wTotalLength 0x51, clock **48 MHz**; CT id 1 bmControls `0A 02 00` (AE mode, exposure time abs, zoom abs); PU id 2 wMaxMultiplier 0x4000, bmControls `5B 14 00` (brightness, contrast, saturation, sharpness, WB temp, power-line freq, WB temp auto); **XU id 3** GUID a8e5782b-36e6-4fa1-87f8-83e32b323124, 9 controls, bmControls `80 00 1E 0F` = selectors **8, 18, 19, 20, 21, 25, 26, 27, 28**; OT id 4 (source 3); int EP 0x82 64 B, bInterval 1 + SS companion + CS EP (wMaxTransferSize 64); IF1 VS alt 0 (bNumEndpoints patched: 1 bulk / 0 iso) |
| VS input header | 0x400315e2 | EP 0x83, bTerminalLink 4, **still method 2**, trigger supported; patched bNumFormats/wTotalLength (0x0F long when both codecs) |
| Format 1 | 0x400313dd | **Uncompressed, GUID "UYVY"** 16 bpp, then frames, then still (0x400311b7) **3840×2160** + colour matching (BT.709 primaries/transfer, matrix 4) |
| Format 2 | 0x40030c82 | **MJPEG**, fixed-size flag, then frames, then still 4128×3096 and 4128×2322 + colour matching |
| Bulk tail | 0x40031229 | EP 0x83 bulk 1024, SS comp bMaxBurst 15 (16) |
| Iso tail | 0x400304fb | IF1 alt 1, EP 0x83 **iso async 1024, bMaxBurst 15 (16), Mult 2 (3 packets) → 46,080 B per 125 µs** (368.6 MB/s) |
| HID | 0x40031ec1 | IAD IF2, HID IF2 class 3/0/0, report desc 0x22 B, int **IN EP 0x89** 1024 B, bInterval 0x51, SS comp 1024 B/interval |

Frames (from templates; wTotalLength formula in `Cx3CalcConfigDescLength` 0x40009bcc):

| Format | bFrameIndex | Size | dwMaxVideoFrameBufferSize | Rates | Template (2-rate / 1-rate) |
|---|---|---|---|---|---|
| UYVY | **9** | 1920×1080 | 4,147,200 | 60 (default), 30 | 0x40031cae / 0x40030c20 |
| UYVY | **4** | 1280×720 | 1,843,200 | 60, 30 | 0x40030511 / 0x40030c8d |
| UYVY | **2** | 960×540 | 1,036,800 | 60, 30 | 0x40031236 / 0x400304dd |
| MJPEG | 1 | 960×540 | 1,036,800 | 60, 30 | 0x40030c3e / 0x400311c7 |
| MJPEG | 2 | 1280×720 | 1,843,200 | 60, 30 | 0x400311e5 / 0x40031ee8 |
| MJPEG | 3 | 1920×1080 | 4,147,200 | 60, 30 | 0x40031258 / 0x400304bf |

UYVY frame indices are not renumbered: they are the 1-based index into the internal mode table (7.1), so the host sees 9/4/2 (matches our device dump).

Which frames exist is configurable (flash 0x3FE001, `glVideoModeEnables` 0x40032bb5, written by HID BC, section 4): byte 0 = marker 1; pairs (1,2)=540p, (4,5)=720p, (7,8)=1080p; first byte of a pair = 30 fps, second = 60 fps; value 1 = UYVY, 4 = MJPEG, 5 = both, other = off (tables 0x40014ff0 / 0x40015044). If only 60 fps is enabled the 1-rate template is patched to 166,666 (0x40014e35) and the 60 fps bit rate. Factory default (when invalid) `01 05 05 00 05 05 00 05 05` = everything. Changing it or the transfer mode re-enumerates via `Cx3UpdateUsbDescriptors` 0x400082e0 (disconnect, destroy DMA channels, rebuild, GPIF reload, 500 ms, reconnect).

### 2.4 USB-C orientation mux (V)
- GPIO 22 = MUX_SEL (output). Boot: MUX_SEL = 0, USB 2 PHY disabled, connect at SS only.
- Event CB: `USB3_LNKFAIL` (0x14) and `SS_COMP_ENTRY` (0x15) set `glUsb3LinkEventSeen` 0x40032cd0 and clear `glSsLinkOk` 0x40030028 (init 1).
- After connect the init waits up to ~550 ms. If `glSsLinkOk` is still 1 → "Super speed enumeration with MUX_SEL low". Else: disconnect, **MUX_SEL = 1**, enable USB 2 support, reconnect (SS + HS fallback). There is no second flip; if the flipped side also fails the host gets the USB 2 stub.
- **HS one-shot retry with a flash write** (SET_CONFIGURATION event, 0x40006928 case 5, V): at HS it reads flash byte 0x3D0000; if it is 0xFF it **erases the 64 KB sector 0x3D0000, writes 0x00 and cold-resets** (`CyU3PCx3DeviceReset(0,1)`) to retry SuperSpeed once; if the byte is already 0x00 it stays in stub mode. At SS, if the byte is not 0xFF the sector is erased again. So plugging into a USB 2 port makes the firmware itself erase/write SPI flash at 0x3D0000 (one 64 KB erase per USB2-then-USB3 cycle).

Flash addresses seen from this side (see section 5): 0x3D0000 HS-retry flag, 0x3E0000 serial/manufacturer data (12 B "FW…"), 0x3F0000 profile "elFc" (0x78 B), 0x3FE000-0x3FE015 settings; plus a 2-byte test read at 0x5B100. Implies a ≥4 MB SPI flash.


## 3. UVC controls: Camera Terminal, Processing Unit, Elgato XU

All static (offline disassembly with capstone + Ghidra decompile of fw 4.09 CX3 image). "Verified" = read in the code/data; "inferred" = interpretation. Live cross-check: dumps/uvc_desc_20261216.txt (our camera's descriptors) matches the bmControls below.

### Request path (verified)
| Step | Address | What |
|---|---|---|
| USB setup callback | `CyCx3UvcAppUSBSetupCB` 0x40006c4c | class request (bmRequestType&0x60==0x20): wIndex low byte 1 = VS probe/commit (handled inline); wIndex low byte **0 = VC** -> 0x400073f8: only if `glIspBootDone` (0x40032f38) != 0 -> `UvcVc_RequestDispatch(wIndex, wValue, bRequest)` (call at 0x4000741c). Interface 2 -> HID handler `Hid_ClassRequestHandler` 0x40003fb0. |
| Dispatcher | **0x4000f320 UvcVc_RequestDispatch** | 1) if bRequest==SET_CUR and `glUvcLockFlag` (0x4003322c)==1: prints "UVC Locked!!" and returns 0 (= handled, **the SET is silently dropped, the data stage is never read**). 2) switch on unit = wIndex>>8: unit 1 CT (table CS-2, 19 entries), unit 2 PU (CS-1, 11), unit 3 XU (CS-3, 26), unit 0 + CS 2 = VC_REQUEST_ERROR_CODE (0x4000a17c). Unknown CS -> error code 6 (invalid control), return 0x40 (stall). Handlers get (bRequest, interface#); unknown bRequest -> error 7. |
| Lock | 0x4003322c set/cleared by HID vendor packet dispatcher `CyCx3_HandleUVCExtensionHIDRequests` 0x40004698 ("UVC command LOCK!/UNLOCK!") | Lock blocks **only SET_CUR on the VC interface (CT, PU, XU)**; GETs and VS probe/commit still work. |
| Error codes | 0x4003333a `glUvcRequestErrorCode` | 2 wrong state (manual exposure while AE auto), 4 out of range, 6 invalid control, 7 invalid request; cleared after a VC_REQUEST_ERROR_CODE read. |
| Return convention | handlers | 0 = handled, 1 = handled after SET (setup CB then reports "not handled", harmless after EP0 data was taken), 0x40 = stall. |
| ISP access | 0x40010880 `CyCx3_Isp_CategoryReg_I2c_Read`, 0x40010a44 `..._Write` | Every control is an 8-byte descriptor {category, byte, wr, rd, .., len} in table 0x400324a6..; most SETs end with an "apply" write cat 3 byte 0x0D = 1 (AE) or cat 6 byte 0x0C = 1 (AWB). I2C framing (slave 0x3E write, `[0x3E, len+4, 2, cat, byte, data…]`, seen in 0x4001162c) belongs to the ISP-interface section. |
| Interface-1 tables | handlers | Each handler keeps two value tables, picked by `interface != 0` (remnant of Cypress "FrontCam/RearCam" reference design). Only the interface-0 table is reachable (VC requests go only to interface 0). |

Value tables: byte controls = `{cur, min, max, res, def, setbuf}` (u8); word controls = same with u16; exposure = u32. GET_INFO = 3 (GET+SET) unless noted, GET_LEN as listed. GET_MIN/MAX/RES/DEF come from the tables (constants below are the initial values in the image, verified).

### Descriptors (verified; live dump agrees)
Config descriptor template **0x40030533** (`CfgDesc_BuildConfig` 0x40009ce4 copies its 0x87-byte VC part into the SS/HS config buffers 0x40031cd0 / 0x40030ac6 / 0x4003127a / 0x400313f8 and appends the VS formats). The static buffers contain an older XU bitmap (`80 00 fe 01` = sel 8,18-25) that is overwritten at runtime. The USB 2 stub config 0x40031bff carries a different (reference-design) VC set.
| Entity | Bytes | Advertised |
|---|---|---|
| CT id 1 (0x4003055a) | bControlSize 3, bmControls `0a 02 00` | D1 AE mode, D3 exposure time abs, D9 zoom abs |
| PU id 2 (0x4003056c) | bControlSize 3, bmControls `5b 14 00`, wMaxMultiplier 0x4000 | brightness, contrast, saturation, sharpness, WB temperature, power-line frequency, WB temp auto |
| XU id 3 (0x4003057a) | GUID a8e5782b-…-83e32b323124, bNumControls 9, src 2, bControlSize 4, bmControls `80 00 1e 0f` | **sel 8, 18, 19, 20, 21, 25, 26, 27, 28** (= obtura / Camera Hub list) |
| Stub config 0x40031bff (USB 2 "USB3-REQUIRED") | CT `2a 22 02`, PU `5b 15 00`, XU size 3 `f4 ff 01` (n=6) | CT adds focus abs/auto, roll; PU adds backlight; XU sel 3,5-17 (reference design) |

**The dispatcher handles more XU selectors than are advertised:** 3, 6, 7, 9-16 are reachable with raw control transfers (Windows KS may refuse unadvertised ones; libusb/WinUSB would not).

### Camera Terminal (unit 1)
| CS | Name | Handler | LEN | Range / default (table) | SET effect |
|---|---|---|---|---|---|
| 2 | AE mode | 0x4000c828 | 1 | table 0x40031f32: cur 2, MIN 2, MAX 4, RES 6 (bitmap: auto 2 + shutter-priority 4), DEF 2 | only 2 or 4 accepted (else err 4); stores and calls `UvcApplyAllControls` (0x40009ffc) which pushes everything to the ISP (`CyCx3_Isp_AEModeControl`, cat3 byte1). GET_CUR reads the ISP (cat3 byte1: 0 -> 4 shutter prio, else 2 auto). |
| 4 | Exposure time abs (100 µs) | 0x4000ca1c (r2=0) | 4 | table 0x400320fc: 1..2500, res 1, def 156 (15.6 ms) | rejected with err 2 (wrong state) while AE mode = auto; else range check, stores v (CT) and 2v (XU table), `CyCx3_Isp_ManualExposureControl` writes cat3 bytes 0x15/0x14 (u16 in **50 µs units**) + apply. GET_INFO 0x0F while AE auto (disabled+autoupdate), else 3. GET_CUR in manual reads ISP and divides by 2. |
| 6 | Focus abs | 0x4000d2bc | 2 | table 0x400323b8: 0..37 | ISP call is a stub (0x40011710 returns 0): no effect (fixed-focus lens). Not advertised. |
| 8 | Focus auto | 0x4000d4f0 | 1 | table 0x400323c4: 0..1 def 1 | stub 0x40011718; not advertised. |
| 0x0B | Zoom abs | 0x4000e8a4 | 2 | table 0x40032386: 1..31, res 1, def 1 | `CyCx3_Isp_ZoomControl` cat2 byte1 (digital zoom in the ISP). |
| 0x0F | Roll abs | 0x4000eb34 | 2 | table 0x4003219e | stub 0x400117a0; not advertised. |
| 0x14 | Region of interest | 0x4000d710 | (struct) | — | copies the ROI rectangle into RAM; ISP calls are stubs; not advertised. |

### Processing Unit (unit 2)
| CS | Name | Handler | LEN | Range/def | ISP register (cat, byte) |
|---|---|---|---|---|---|
| 1 | Backlight comp | 0x4000dae8 | 2 | 0..1 def 0 (0x40032120) | stub 0x40011ba0 (no effect); not advertised |
| 2 | Brightness | 0x4000dd64 | 2 | **0..255 def 128** (0x400321d6), range-checked | `CyCx3_Isp_BrightnessControl`: AE auto -> (3,0x21) (EV comp.); AE mode 4 -> (3,0x9A) (= manual ISO in Camera Hub), apply (3,0x0D). GET_CUR returns the cached value. |
| 3 | Contrast | 0x4000dfa4 | 2 | 0..10 def 3 (0x40031fee) | (2,0x20) |
| 5 | Power-line frequency | 0x4000e1b8 | 1 | 0..2 def 2 (0x400321fb) | (3,0x06) + apply. If XU sel 28 "PLF mode" = 1: 1 -> 0x11, 2 -> 0x12 (inferred: flicker-detect variants); GET maps 1/0x11 -> 1, 2/0x12 -> 2, else 0 |
| 7 | Saturation | 0x4000e3ec | 2 | 0..63 def 35 (0x40032114) | (2,0x21) |
| 8 | Sharpness | 0x4000e618 | 2 | 0..4 def 2 (0x40031f44) | (2,0x22) |
| 0x0A | WB temperature | 0x4000f00c | 2 | 2800..12500 step 100 def 5000 (0x4003204e) | `CyCx3_Isp_MWBTempValue`: (6,0x92)=K/100 (ISP accepts 2500..12500), (6,0x03)=8, (6,0x02)=2 manual, apply (6,0x0C); only meaningful when WB auto off |
| 0x0B | WB temp auto | 0x4000edc0 | 1 | 0..1 def 1 (0x40031f56) | `CyCx3_Isp_AwbModeControl` (6,0x02) 1 auto/2 manual, apply (6,0x0C) |
| 4, 6, 9 | gain, hue, gamma | — | — | — | not handled (err 6, stall) |

### Elgato extension unit (unit 3) — every selector the code handles
Common pattern (verified for each): GET_LEN 1, GET_INFO 3, MIN/MAX/RES/DEF from the table, GET_CUR reads the ISP (or a stub), SET_CUR reads 1 byte from EP0 then calls the ISP setter **without range check** unless noted.
| Sel | Adv. | Name (debug strings) | Handler | LEN | Table cur/min/max/res/def | What SET does / notes |
|---|---|---|---|---|---|---|
| 3 | no | ROI / AF area ("XU ROI", "center weighed / custom area mode") | 0x4000af34 | struct | — | RAM only; ISP calls stubbed |
| 6 | no | JPEG Q | 0x4000a1d8 | 1 | 88/0/100/1/88 (0x4003228a) | stub 0x40011fc8: value only stored, never used elsewhere (verified: 0x4003228a referenced only here) |
| 7 | no | Flicker detection mode | 0x4000a5d4 | 1 | 2/0/4/1/2 | stub |
| **8** | yes | **AE metering mode** | 0x4000a3b4 | 1 | 1/0/2/1/1 (0x400320e8) | ISP (3,0x01) + apply (3,0x0D). Camera Hub: 1 centre-weighted, 2 average |
| 9 | no | AWB lock | 0x4000a818 | 1 | 0/0/1/1/0 | stub |
| 10 | no | CAF scan range | 0x4000aa5c | 1 | 2/0/4/1/2 | stub |
| 11 | no | MF preset lens position | 0x4000aca0 | 1 | 2/1/5/1/2 | stub |
| 12 | no | AF mode select | 0x4000b700 | 1 | 6/0/6/0/6 | stub |
| 13 | no | AWB preset | 0x4000b944 | 1 | 9/0/9/1/9 | stub, then re-reads AWB mode into the PU table |
| 14 | no | CAF lock | 0x4000bb18 | 1 | 1/1/4/0/1 | stub |
| 15 | no | "LED flash" | 0x4000bd30 | 1 | 0/0/100/5/0 (0x40032198) | ISP (0x0D,0x6F) = (v!=0) (real ISP write; meaning on the Facecam unknown) |
| 16 | no | **FW version** (GET only) | 0x4000bf80 | **41 (0x29)** | — | GET_CUR: bytes 0-31 = ISP firmware version string read at boot from ISP (0x0F,0x57) into 0x400333ec; [32]=4, [33]=9 (CX3 fw 4.09), [34..36]="Jul", [37]=0, [38..40]=0x16,0x14,0x12 (22,20,18: build date/time fields, inferred). GET_INFO = 1 (GET only). MIN/MAX/RES/DEF = zero buffers. **Read-only and useful for us (gives the ISP version).** |
| 17 | — | (not handled) | — | — | — | err 6 |
| **18** | yes | **Noise reduction** | 0x4000c398 | 1 | 0/0/1/1/0 (0x40032000) | ISP (2,0x0C) = 1 if v==1 else 0 |
| **19** | yes | **SERVICE_MODE** ("Service Mode Status") | **0x4000c150** | 1 | 0/0/1/1/0 (0x400320ee) | see below — **erases flash 0x20000-0x2FFFF and reboots, for any value** |
| **20** | yes | **Exposure time (50 µs units)** | 0x4000ca1c (r2=1) | 4 | 312/1/5000/1/312 (0x400320b0; 15.6 ms, 50 µs..250 ms) | same handler as CT exposure; err 2 if AE auto; writes ISP (3,0x15/0x14) + apply |
| **21** | yes | **AE speed** | 0x4000cca8 | 2 | 60/0/100/1/60 (0x40032374) | range-checked; stores in config RAM 0x40030001 (`Cfg_SetAeSpeed`; saved to flash only when the profile is written, `Cx3Config_WriteProfileToFlash` 0x40003054) and ISP (3,0x03). **Bug:** GET_CUR updates the AE-speed table from the ISP but returns the PU *saturation* current value (0x40032114). |
| 22-24 | — | (not handled) | — | — | — | err 6 |
| **25** | yes | **AE lock** | 0x4000c5d4 | 1 | 0/0/1/1/0 (0x40031f3e) | ISP (3,0x00) + apply (3,0x0D) |
| **26** | yes | **AE current value** (GET only) | 0x4000ce98 | 4 | zeros | GET_CUR = u32 from ISP (3,0x22..0x25) (live AE statistic; obtura "live brightness"). SET: "not support Setting", stall |
| **27** | yes | **AE target value** (GET only) | 0x4000cfe4 | 4 | zeros | GET_CUR = u32 from ISP (3,0x26..0x29) (obtura sees constant 11796). SET stalls |
| **28** | yes | **PLF mode** | 0x4000d130 | 2 (value in byte 0) | 0/0/1/1/0 (0x40031f0c) | RAM byte 0x40032bb4 only (changes how PU power-line frequency maps to the ISP, see PU CS 5). **Bug: SET_CUR never reads the EP0 data stage**; it stores the stale table[5] byte (0x40031f0c+5, also written by the HID dispatcher/profile code `Cx3Profile_CaptureCurrentState` 0x4000453c/`CyCx3_HandleUVCExtensionHIDRequests` 0x40004698/`CyCx3UvcAppThreadEntry` 0x40008dc0). GET_CUR/LEN send 2 bytes. |

So of the "unknown" selectors: **21 = AE speed** (0..100, default 60), **25 = AE lock** (0/1), **28 = PLF mode** (0/1, RAM flag). None of them writes flash directly; 21 is persisted only via the HID profile save.

### Selector 19 SERVICE_MODE in detail (verified, 0x4000c150-0x4000c318)
- GET_CUR always returns 0 (handler writes 0 into the table first), MIN 0, MAX 1, RES 1, DEF 0, INFO 3, LEN 1.
- SET_CUR: reads 1 byte from EP0 (value **not checked**), prints "Erasing SPI_APP_START_ADDR and rebooting", calls `SpiFlash_EraseSectorChecked(1, 2, &st, 0)` (0x40003bd8 -> 0x40003ad8): SPI WREN (0x06), then **0xD8 64 KB block erase at address 2<<16 = 0x20000**, then `SpiFlash_WaitIdle` (0x40003df8), `tx_thread_sleep(10)`, `CyU3PCx3DeviceReset(0, 1)` (cold reset).
- Effect: flash 0x20000-0x2FFFF is erased: the app-valid marker 0x80503525 at 0x20000 and the first 0xFF00 bytes of the CX3 application image at 0x20100. The ISP blob (0x60100+) and the bootloader (0-0x1FFFF) are not touched. After the reset only the boot code at 0-0x1FFFF can run; we infer it then enters the "service" (update) mode that Camera Hub uses to reflash (Elgato's update recovery path). Whether that bootloader enumerates and accepts the HID update protocol is **not verified** (we have no copy of it) — so writing selector 19 is a one-way trip unless the bootloader works: keep the never-write rule.
- The UVC lock (HID LOCK) blocks it; nothing else does (no magic value, no length check beyond the SDK's).
- No "DoFirmwareUpdateWithXU" path exists in the CX3 code: no XU selector writes flash except 19 (erase). The CX3 update itself is the HID SET_REPORT protocol (`Hid_ClassRequestHandler` 0x40003fb0).

### Helper/ISP functions named
ISP setters with their debug names: 0x40011184 AEModeControl, 0x4001126c ManualExposureControl, 0x400113c0 AwbModeControl, 0x400114a4 MWBTempValue, 0x40011730 ZoomControl, 0x400117a8 BrightnessControl, 0x40011864 ContrastControl, 0x40011930 SaturationControl, 0x400119a0 AESpeedControl, 0x40011b30 SharpnessControl, 0x40011fd0 XUAEMeteringModeCtrl, 0x40012054 XUNoiseReductionCtrl (strings "[CyCx3_Isp_…] start"); inferred: 0x400118d4 PLF, 0x40011a10/0x40011aa0 AE current/target, 0x40011f74 AE lock, 0x40012118 LED flash, 0x40011ba8 GetFirmwareVersion. Fifteen 8-byte stubs (`mov r0,#0; bx lr`) at 0x40011710-0x40011728, 0x400117a0, 0x40011ba0, 0x40011fc8, 0x400120d8-0x40012110 = the controls the Fujitsu ISP build does not implement (focus, ROI, roll, backlight, JPEG Q, AWB lock/preset, CAF, AF mode, XU flicker). A string "[CyCx3_Isp_XUNowExpTimeControl]" exists with no code reference (dead).
`UvcApplyAllControls` (0x40009ffc, "Retaining … controls- FrontCam") re-sends brightness, contrast, PLF, saturation, sharpness, AWB mode, MWB temp (if WB manual), AE mode, manual exposure (if not auto), zoom, AE lock, AE metering (if auto), noise reduction; called on AE-mode SET and by 0x4000a124 at stream start (with an AE 2->4 toggle workaround). Not re-sent: AE speed, LED flash, JPEG Q.

### Latency-relevant notes (inferred)
- Every control is a synchronous I2C transaction to the ISP from the EP0 callback context; no streaming impact. Exposure is limited to 250 ms (CT) / 5000×50 µs.
- Read-only things we can safely query live: XU 16 (ISP + CX3 version), 26, 27 GET_CUR; all GET_MIN/MAX/RES/DEF/INFO/LEN.

## 4. HID interface (interface 2)

### HID interface (interface 2): class request handler `Hid_ClassRequestHandler` @0x40003fb0

Verified from decompile + disassembly. Called from the USB setup callback with (bmRequestType-ish type, bRequest, wIndex, wValue).

| Request | Condition | Action |
|---|---|---|
| GET_DESCRIPTOR | type 0 (std), bRequest 6, wValue 0x2200 | sends the 0x22-byte (34 B) HID report descriptor at 0x40013980: usage page 0xFF00, usage 1, one 1024-byte input report (usage 1) and one 1024-byte output report (usage 2), **no report IDs** |
| GET_REPORT (1) | class, wIndex 2 | zero 0x40 B, copy `gHidReplyBuf` (0x40034be5) with length = its byte 0, send 0x40 B |
| GET_IDLE/GET_PROTOCOL/SET_IDLE/SET_PROTOCOL (2,3,10,11) | | ACK only |
| SET_REPORT (9) | class, wIndex 2 | read up to 0x400 B from EP0, copy 0x102 B to `gHidSetReportBuf` 0x40032bca; **command = byte [1]** (byte [0] is never checked) |
| other | | "HID Class command not supported", stall |

Reply format (GET_REPORT): `[0]=length of valid bytes, [1]=status, [2..]=data`. Status codes seen: 0 ok, 2 flash read error / generic fail, 3 "reset requested", 4 bad parameter / unknown vendor command, 6 ISP micro boot failed, 7 ISP download failed, 0x0B flash erase/write failed, **0x0C = queued (vendor command handed to the app thread; poll again)**, 0x10 ISP start failed, 0x12 UVC locked, 0x40 bad argument (F3).

#### Firmware update commands (SET_REPORT byte [1]), all executed directly in the USB setup callback
| Cmd | Verified behaviour |
|---|---|
| **0xFB** | `gLedState`=3; erases **64 KB blocks 2..0x26 inclusive = flash 0x020000-0x26FFFF** (loop `r8 = r6+1; erase(r8); cmp r8,#0x26` at 0x40004110-0x4000417c, 100 ms sleep before each block); on error reply [2,0x0B]; on success clears write offset `gHidFwWriteOffset`, "SPI_BurnFirmwareStart". **Correction to wiki: the erase ends at 0x26FFFF, not 0x25FFFF.** |
| **0xFF** | ACK, then page-program 256 B (report bytes [2..0x101]) at flash **0x20100 + offset**, offset += 0x100 on success. First packet (offset 0): bytes [2],[3] saved to 0x40032bc8 and replaced by FF FF. On error: log, 100 µs busy wait, reset DMA channel 0x40034aec, flush EP 0x08, NAK EP 0x08 for 300 ms. **No state check (works without a prior 0xFB) and no upper bound on the offset.** |
| **0xFA** | `gLedState`=0; program marker **0x80503525** (LE bytes 25 35 50 80) at flash 0x20000, then the 2 held bytes at 0x20100; reply [2,0] or [2,0x0B]; sleep 100 ticks; `CyU3PCx3DeviceReset(0,1)`. No state check, no checksum, no signature check. |
| any other | 0x40 B of the raw report copied to `gHidProdPacket` 0x40034ba5, reply preset [2,0x0C], event flag 4 set on group 0x40034c3c -> app thread (`CyCx3UvcAppThreadEntry` 0x40008dc0) calls `CyCx3_HandleUVCExtensionHIDRequests` @0x40004698 |

Notes:
- Image length 0x243000 written from 0x20100 ends at **0x263100**, inside the erased range (ends 0x26FFFF). The open "image runs past the erase" question is resolved: it does not.
- Offset starts at 0 at boot (BSS) and only grows, so the update path cannot reach flash below 0x20100. Theoretically, >15,871 0xFF packets without 0xFB would wrap a 4 MB part's 24-bit address space back to 0 (bootloader); never do that.
- The SET_REPORT data stage is 1024 B; only the first 0x102 B are used.

### Vendor command dispatcher `CyCx3_HandleUVCExtensionHIDRequests` @0x40004698 ("HID_Prod_Packet")

Runs in the UVC app thread (event 4). Packet = `gHidProdPacket` (byte [1] = command, [2..] args). Reply in `gHidReplyBuf` (read with GET_REPORT). Flash addresses below are absolute SPI-flash addresses. Locked = `gUvcLocked` (0x4003322c) == 1.

| Cmd | Args | Reply | Effect | Flash | Mem read |
|---|---|---|---|---|---|
| 0xA1 | [2]=LED entry idx 0..6, [3..5]=3 bytes | [2,0] | set `gLedTable` entry (RAM only, persisted later via B3); idx 0 bit7 of [3] -> LED state 2 else 1; idx 3/4 -> state 4/5 depending on 0x40032f4c | - | - |
| 0xA2 | [2]=idx (0,2..6; 1 rejected) | [5,0,b1,b2,b3] | read LED entry | - | RAM table |
| 0xAA | [2]=1 | [2,0] / [2,2] | **erase 64 KB block 2 = 0x20000-0x2FFFF** (app marker + first 64 KB of app) -> app invalid; next boot falls to the loader | **ERASE** | - |
| 0xAA | [2]=2 | [2,3] | device reset | - | - |
| 0xB1 | not locked; [2..7]="elFc\0\x02", [0xb]=category, records 6 B each from [0xf] | [2,0] / [2,0x12] | merge profile records into RAM profile `gUserProfile`; category 6 (XU set) also **erases block 0x3F and writes the 0x78-B profile to 0x3F0000** (settings at 0x3FE000 are not rewritten here) | WRITE (cat 6) | - |
| 0xB2 | [2]=category | [n*6+0xE, 0, 12-B header..., [0xb]=cat, [0xd]=n*6, records] | **reads profile 0x78 B from flash 0x3F0000**, returns header + records of that category | read (fixed) | - |
| 0xB3 | not locked, RAM profile valid | [2,0] / [2,2] / [2,0x12] | capture current state into profile, **erase 0x3F0000 block and write profile + settings** | WRITE | - |
| 0xB4 | - | [2,0] | read profile from 0x3F0000 and apply (UVC control values, LED table), re-apply PU/CT controls to the ISP (`CyCx3RetainUvcControls` 0x40009ffc) | read (fixed) | - |
| 0xB5 | - | [2,0] | "Erasing user profile sector...": **erase block 0x3F (0x3F0000-0x3FFFFF)** incl. settings | **ERASE** | - |
| 0xB6 | [2]=1 lock, 0 unlock, 2 query | [4,0,1,state] | UVC lock: when locked every UVC request with bRequest SET_CUR is dropped ("UVC Locked!!", `UvcVc_RequestDispatch` 0x4000f320), and HID B1/B3 refuse with 0x12 | - | - |
| 0xB7 | [2]=1 bulk, 0 iso, 2 query | [4,0,1,0 / 0xFF / mode] | set transfer mode (0x3FE000), **rewrite settings sector**, then re-enumerate (`Cx3UpdateUsbDescriptors` 0x400082e0) | WRITE | - |
| 0xB8 | [2]=1, AE mode == 2, [3..10] each 0/1 | [2,0] | set AE-priority table (9 B, 0x3FE00B), **rewrite settings sector** | WRITE | - |
| 0xB9 | [2]=1 | [0xB,0,9 B table] (zeros unless AE mode 2) | get AE-priority table | - | RAM |
| 0xBA | - | [3,0,1] | number of profiles = 1 | - | - |
| 0xBB | - | [7,0, 4, 9, 7, 22, 22] | CX3 firmware version 4.9 + build date 22/7/22 (`gCx3FwVersion` 0x400331a8, set by `Cx3SetFwVersionInfo` 0x40006278) | - | RAM |
| 0xBC | [2]=1 | [0xB,0,1, codec[1..8]] | get codec table (0x3FE001) | - | RAM |
| 0xBD | [2]=1, [3..10] each <6, not all 0 | [2,0] / [2,4] | set codec table (slots 3 and 6 forced 0), **rewrite settings sector** | WRITE | - |
| 0xC1 | - | [0xF,0, 12 B, board type 0xCB] | **reads 12 B from flash 0x3E0000** (manufacturer data = "FW"+serial); returns nothing if magic "FW" missing | read (fixed) | - |
| 0xC2 | [2..3]="FW", [2..13]=12 B | [2,0] | **erase block 0x3E (0x3E0000-0x3EFFFF) and write 12 B manufacturer data/serial** | **ERASE+WRITE** | - |
| 0xC3 | - | [10,0, 2 B @0x40034c38, 2 B @0x40034c28, 4 B @0x40032f48] | DMA/stream counters ("DMA buffer state") | - | RAM (fixed) |
| 0xC4 | - | [0x10,0,2, streaming, streamed-once, W16, H16, fps, AE prio, 0, FourCC] | streaming status, polled by Camera Hub | - | RAM |
| 0xCC | - | [0x20,0, ver major, ver minor, bytes 4..0x20 of `gIspFwVersionInfo`] | ISP firmware version/date/time (read from ISP memory 0x18001000 at boot) | - | RAM |
| 0xD1 | [2]=1 | [2,0] / [2,2] | **erase 64 KB block 0 = flash 0x000000-0x00FFFF (start of the boot loader!)** (disasm 0x40005440: r0=1, r1=0, r3=0, `bl SpiFlash_EraseBlockOrReadStatus`) | **ERASE BOOTLOADER** | - |
| 0xD1 | [2]=2 | [2,3] | device reset | - | - |
| 0xDD | [2]=category, [3]=byte | [3,0,value] | ISP category register read, 1 byte (I2C) | - | ISP reg |
| 0xEE | [2]=category, [3]=byte, [4]=value | [1] | ISP category register write, 1 byte | - | (ISP write) |
| 0xF1 | [2]=0/1 | [2,0] | ISP colour bars on/off (`CyCx3_Isp_DisplayIspColourBars`) | - | - |
| 0xF2 | [2]=0/1 | [2,0] | sensor colour bars (`CyCx3_Isp_DisplaySensorColourBars`, reg 0x0D/0x1D) | - | - |
| 0xF3 | [2]=1, [3]='T' or 'N' | [2,0] / [2,0x40] | GPIO26=1, **4 KB erase at flash 0x3B000 and write "TM"/"NM"** (factory test-mode flag) | **ERASE+WRITE** | - |
| 0xF3 | [2]=2 | [2,3] | device reset | - | - |
| 0xF4 | - | [2,0] / [2,6] | ISP micro boot via HID: toggle XRES, wait INT, check 0x0F/0x10==1, load 16 KB microcode from flash 0x60100, start (0x0F/0x0C={1,0,1,0}, 0x0F/0x12=2), wait for 0x0F/0x10==4; sets 0x40032bc4=1 | read (fixed) | - |
| 0xF5 | requires F4 first | [2,0x0C] while streaming, [4,0,ver] then [2,0] / [2,7] / [2,0x10] | **ISP 2M download over USB**: GPIO26=0, takes buffers from DMA channel 0x40034aec (EP 0x08 OUT, event 4 on 0x40034ac4, 10 s timeout) and sends them to the ISP over SPI until >= 0x1FF000 B; checks 0x0F/0x10==5, reads 0x0A/0x02 (version) into reply, resets ISP, `CyCx3_Isp_Camera_Firmware_Start` | - | - |
| default | | [2,4] | 10-tick sleep | - | - |

Flags:
- **No arbitrary-address CX3 memory read or arbitrary flash read exists** in either HID handler. Read-only flash paths are fixed: **B2 (0x3F0000, 0x78 B profile)** and **C1 (0x3E0000, 12 B manufacturer/serial)**. F4/B4 read flash internally but return nothing. RAM status reads (BB, C3, C4, CC, A2, B9, BC) are fixed addresses.
- **DD** reads any ISP category register (256 categories x 256 bytes, 1 B each) over I2C: read-only, the closest thing to a memory probe, but only ISP registers. The ISP memory read primitive `Isp_I2cMemoryRead` (cmd 0x03, 32-bit address) exists but is only called with the fixed address 0x18001000 (not reachable from the host).
- **EE** writes any ISP category register (category 0x0F = boot/flash control on Fujitsu ISPs): treat as dangerous.
- **Erase/write commands:** FB/FF/FA (app area), AA 01 (block 2), **D1 01 (block 0 = boot loader)**, F3 01 (4 KB at 0x3B000), C2 (block 0x3E, serial), B5 (block 0x3F), B1 cat 6 / B3 / B7 / B8 / BD (block 0x3F rewrite). D1 01 is the most dangerous command in the firmware: it destroys the first 64 KB of the loader; whether the CX3 BootROM would then fall back to USB boot (VID 04B4) depends on the PMODE strapping (unknown, inferred possible) - do not test.
- **F3 inconsistency (inferred):** flash 0x3B000 lies inside the current CX3 app image (image offset 0x1AF00 -> RAM 0x4001BB64, SDK DMA code). `Cx3_InitDevice` (`Cx3SetUsbDescriptorsAndDma` 0x400076e0) reads 2 B at **0x5B100 = 0x3B000 + 0x20100** and ignores them, so F3 looks like a legacy factory command written for an older layout; using it on fw 4.09 would corrupt the app image.


## 5. Flash layout


| Flash range | Content | Evidence |
|---|---|---|
| 0x000000-0x01FFFF | boot loader (not in the update file) | the app never reads it; **only HID D1 01 erases block 0**; the update path starts at 0x20000 (inferred: loader checks 0x20000 marker) |
| 0x020000 (4 B) | app-valid marker 0x80503525 (LE) | written last by 0xFA; erased by FB / AA 01 |
| 0x020100-0x054FAF | CX3 "CY" boot image (0x34EB0 B; sections 0x100, 0x40003000, 0x40013000, 0x40023000, 0x40030000, entry 0x4001FB84) | 0xFF writes; file layout |
| 0x05B100 (2 B) | factory test flag? read at init, unused | `Cx3SetUsbDescriptorsAndDma` 0x400076e0 |
| 0x05FD00 (1 B) | **ISP OTA flag**: != 0 forces ISP firmware reload at boot; written 0 after a successful 2M download. 0xFF after every CX3 update (erased area) | `Isp_CheckFlashFwVersionNeedsOta` 0x40012160, `Isp_WriteOtaFlag` 0x400125cc |
| 0x060100-0x0640FF | ISP micro-boot code, 16 KB (big-endian ARM), copied to ISP RAM 0x01000100 over I2C | `CyCx3_ISP_Micro_Code_Init` 0x40011cf8 |
| 0x064100 (0x20 B) | ISP firmware header: [1..] "Jul 14 2022", [0xd..] "14:50:21", [0x18..0x19] version | 0x40012160 compares 0x1D bytes with the running ISP's version block |
| 0x064100-0x2634FF | ISP "2M" firmware streamed to the ISP over SPI in 0x1400-B chunks (0x1FF400 B; last 0x400 B past the image end are erased 0xFF) | `Isp_Download2MFirmware` 0x40012688 |
| 0x263100-0x26FFFF | erased by 0xFB, unused | |
| 0x3E0000 (12 B) | **manufacturer data**: "FW" + 10 chars = USB serial number (copied as UTF-16 into the serial string descriptor 0x40030484; image default "FW06K1A00001") | init `Cx3SetUsbDescriptorsAndDma` 0x400076e0, HID C1/C2 |
| 0x3F0000 (0x78 B) | **user profile "elFc"** (see below) | `Cx3Config_WriteProfileToFlash`, HID B1-B5 |
| 0x3FE000 (1 B) | transfer mode: 1 bulk, 0 iso (invalid -> 1) | |
| 0x3FE001 (9 B) | codec table: [0]=1 valid, [1..8] codec per mode slot (values 0-5; default 05 05 00 05 05 00 05 05) | |
| 0x3FE00B (9 B) | AE-priority table: [0]=1 valid, [1..8] 0/1 per mode slot (default 1,0,0,1,0,0,1,0 pattern: [1]=[4]=[7]=1) | |
| 0x3FE015 (1 B) | AE speed (<=100, else reset to 0x3C) | |

Mode slots (both 9-B tables, `Cx3_GetCurrentModeAePriority`): [1] 540p30, [2] 540p60, [4] 720p30, [5] 720p60, [7] 1080p30, [8] 1080p60; [3],[6] unused. Mode index 0-5 = UYVY, 6-11 = MJPEG (`Cx3_GetCurrentModeIndex`).

Every write of profile/settings erases the whole 64 KB block 0x3F (no wear levelling, no power-fail protection: a power loss between erase and rewrite leaves defaults, which `Cx3Config_LoadSettingsFromFlash` regenerates).

#### User profile record format (0x78 B, verified from default 0x40030037 and code)
Header 12 B: "elFc", 0x00, 0x02 (version, checked), 0x00, 0x0C, 00 00 00 0x66. Then 18 records x 6 B: `[category, id, v0, v1, v2, 0xDD]`. Defaults: category 0xA1 = LED entries 3-6 (entry 5 = FF 1000 ms, entry 6 = FF 500 ms, i.e. blink periods), category 2 ids 2/4/0x0B (Processing Unit values), category 5 ids 2,3,5,7,8,0x0A,0x0B, category 6 ids 8, 0x12, 0x14, 0x1C (= XU selectors 8 metering, 18 noise reduction, 20 shutter, **28**). So XU selector 28 is a persisted profile value.


Additional flash use seen from the USB side (section 2): **0x3D0000** = HS-retry flag (erased/written by the firmware itself on USB 2 enumeration, see 2.4). Implies a >= 4 MB SPI NOR. The app never reads 0x000000-0x01FFFF; the only code that touches it is HID D1 01 (erase block 0). What the bootloader checks (marker 0x80503525 at 0x20000, inferred) and whether it has a USB/HID recovery mode is unknown: no copy of it exists in any file we have.

## 6. ISP interface


| Item | Detail |
|---|---|
| Control bus | **I2C, 7-bit address 0x1F** (write 0x3E / read 0x3F), 400 kHz (`CyU3PMipicsiInitializeI2c(1)`), 3 retries per transfer |
| Register read | write `[05, 01, cat, byte, n]`, then read n+1 B: `[count, data...]` (`CyCx3_Isp_CategoryReg_I2c_Read` 0x40010880). Fujitsu M-series category protocol |
| Register write | write `[n+4, 02, cat, byte, data(n)]` (`CyCx3_Isp_CategoryReg_I2c_Write` 0x40010a44) |
| Memory write | `[00, 04, addr32 BE, len16 BE, data]`, up to 0x400 B (`Isp_I2cMemoryWrite` 0x40010b58) |
| Memory read | `[00, 03, addr32 BE, len16 BE]` then read len (`Isp_I2cMemoryRead` 0x40010c34); used only for the version block at 0x18001000 |
| Register descriptors | 8-B structs `{cat, byte, data[5], len}` at 0x400324a6-0x40032646 (e.g. 0x00/0x0B system mode, 0x00/0x10 INT enable, 0x00/0x1C INT factor, 0x01/0x01 resolution ID, 0x03/0x0D AE apply, 0x0F/0x10 boot status, 0x0F/0x0C boot params, 0x0F/0x12 camera start, 0x0F/0x57 ROM read enable, 0x0A/0x02 version, 0x0D/* test patterns) |
| Interrupt | ISP INTR = **GPIO 44**, input, rising-edge interrupt; callback `Gpio_IntrCallback_IspIntr` 0x40005d98 sets event 1 on 0x40034cc0; waits use `Isp_WaitInterrupt` + INT factor 0x00/0x1C |
| Reset | `CyU3PMipicsiSetSensorControl(CY_U3P_CSI_IO_XRES=2, 0 -> 1)` resets the ISP; XSHUTDOWN (4) driven 0 at init |
| SPI bus | shared CX3 SPI master, 20 MHz, mode 0, 8-bit words, SSN controlled by firmware (`Cx3SpiInit` 0x400062a8). **GPIO 26** (output, default 1) selects the target: 1 = SPI NOR flash, 0 = ISP (set to 0 only around ISP transfers) |
| Boot sequence (normal) | `Cx3_AppInit` 0x400083b8: XRES high, `CyCx3_Isp_GetFirmwareVersion` (I2C read ISP mem 0x18001000), `Isp_CheckFlashFwVersionNeedsOta`: if flash header 0x64100 == running ISP version and 0x0A/0x02 readable and OTA flag 0x5FD00 == 0 -> `CyCx3_Isp_Camera_Firmware_Start` only (ISP boots from its own storage, inferred). Otherwise "ISP Firmware update starting": `CyCx3_ISP_Micro_Code_boot` + `Isp_Download2MFirmware` |
| Micro boot | XRES pulse, INT factor 0, 0x0F/0x10 must read 1 (ROM boot), 16 KB from flash 0x60100 read in 1 KB pieces and written to ISP memory **0x01000100 over I2C**, then 0x0F/0x0C = {1,0,1,0}, 0x0F/0x12 = 2, wait INT (7 s, 3 retries), 0x0F/0x10 must read 4 |
| 2M download | flash 0x64100..0x2634FF read in 0x1400-B chunks (GPIO26=1), each sent raw to the ISP over SPI (GPIO26=0); then wait INT, 0x0F/0x10 must be 5, version 0x0A/0x02 read, OTA flag cleared, ISP reset, camera start (0x0F/0x12=1, wait INT factor 1). Same protocol over USB in HID F4/F5 |
| Sensor I2C | the CX3 never addresses the sensor (IMX462) directly; all sensor access goes through ISP registers (0x0D test patterns, "Category_I2C_SensorRead" message refers to ISP reads) |
| Other GPIOs | 41, 42 inputs (no pull/drive; role unknown), 22 output (USB-C mux select, section 2.4) |

## 7. Video path and latency

### 7.1 MIPI CSI-2 / GPIF / mode tables (V for values, I for clock maths)

Per-mode table entries (24 B): +2 fps, +3 ISP resolution command, +4 ISP fps command, +6 index into `glMipiCfgTable`, +7 lanes, +8 fifo delay, +0xA GPIF bus width, +0xC H, +0xE V, +0x10 mode id, +0x14 frame bytes. `Cx3SetVideoResolution` 0x4000fc40 (on VS COMMIT) sets the GPIF width, patches the chosen `CyU3PMipicsiCfg_t` (dataFormat = **RGB888 (3) for a 24-bit bus**, YUV422_8_2 (0x26) for 16-bit; numDataLanes; fifoDelay), calls `CyU3PMipicsiSetIntfParams`, then ISP mode commands `CyCx3_Isp_SetResolution` 0x40010d58(isp_res, fmt, isp_fps)` (section 4/6), sets the frame watchdog and `glExpectedFrameSize`.

Modes reachable through the descriptors:

| UVC mode | Table entry | ISP res/fps cmd | MIPI cfg | Lanes | GPIF | CSI H×V | Bytes |
|---|---|---|---|---|---|---|---|
| UYVY 1080p30 (idx 9) | 0x40032798 | 0x28 / 0x00 | [3] | 4 | 24 | 1920×1080 | 4,147,200 |
| UYVY 1080p60 (idx 10, picked by fps search) | 0x400327b0 | 0x48 / 0x04 | [9] | 4 | 24 | 1920×1080 | 4,147,200 |
| UYVY 720p30 / 60 (idx 4 / 5) | 0x40032738 / 0x40032750 | 0x21 / 0x25 | [3] / [8] | 4 | **16** | 1280×720 | 1,843,200 |
| UYVY 540p30 / 60 (idx 2 / 3) | 0x400326f0 / 0x40032708 | 0x68 / 0x24 | [8] / [3] | 4 | 24 | 960×540 | 1,036,800 |
| MJPEG 540p30/60 | 0x40032648 / 0x40032660 | 0x68 / 0x24 | [2] | 4 | 24 | 960×540 | 1,036,800 |
| MJPEG 720p30/60 | 0x40032678 / 0x40032690 | 0x21 / 0x25 | [2] | 4 | 24 | 1280×720 | 1,843,200 |
| MJPEG 1080p30/60 | 0x400326a8 / 0x400326c0 | 0x28 / 0x48 | [2] | 4 | 24 | **1008×1040** container | 2,096,640 |

MJPEG travels over CSI as a fixed-geometry container (1080p: 1008×1040×2 B), the JPEG is shorter; frames end early (partial last buffer is normal for MJPEG). The UYVY table holds 19 modes (640×360 to 4128×3096, 7-120 fps) from the reference design; only 6 are reachable.

`glMipiCfgTable` 0x400323e8 (18 B `CyU3PMipicsiCfg_t`; REFCLK assumed 19.2 MHz, VCO = REFCLK·(fbd+1)/(prd+1), I):

| Idx | fmt (stored) | prd | fbd | frs | rx/par div | VCO | hRes field | fifo |
|---|---|---|---|---|---|---|---|---|
| 2 | YUV422_8_2 | 2 | 105 | 1 | 1/1 (÷4) | 678 MHz | 84 | 256 |
| 3 | YUV422_8_1 | 2 | 86 | 1 | 1/1 | 557 MHz | 70 | 256 |
| 8 | YUV422_8_2 | 2 | 109 | 1 | 1/1 | 704 MHz | 88 | 256 |
| 9 | RGB888 | 2 | 123 | 1 | 1/1 | 794 MHz | 123 | 10 |
| -1 (still MJPEG), 10 (still) | RGB888 | 2 | 122 / 86 | 1 | 1/1 | 787 / 557 MHz | 2592 | 0 |
(Format, lanes and fifo are overwritten per mode at run time; `hResolution` holds small values the app prints as "PCLK", so it is not a pixel count here.)

GPIF: `CyU3PMipicsiGpifLoad` 0x400061b4 (app-linked copy of the SDK routine) with bus width 24 (`Cx3SetGpifBusWidth` switches 16/24 per mode) and DMA data size 0xD650 (bulk) / 0x8FD0 (iso) → GPIF data counter = size/3−1 or size/2−1. GPIF SM start `CyU3PGpifSMSwitch(0x101,0,0x101,0,2)`. PHY delay `CyU3PMipicsiSetPhyTimeDelay(1, 0x0C)`.

### 7.2 DMA and frame handling (V)

| Channel | Type | Size × count | Sockets | Header/footer | Callback |
|---|---|---|---|---|---|
| `glChHandleUvcStream` 0x40033094 | MANUAL_MANY_TO_ONE (7) | **0xD660 (54,880) bulk / 0x8FE0 (36,832) iso × 2 per producer = 4 buffers** | PIB 0x100, 0x101 → UIB 0x303 (EP 0x83) (0x307 = EP 0x87 rear-cam path) | prodHeader 12, prodFooter 4 | `CyCx3UvcAppDmaCallback` 0x40005e88, PROD+CONS events |
| `glChHandleVcIntFC` 0x40032dd4 | MANUAL_OUT | 0x20 × 1 | CPU → 0x302 (EP 0x82) | | — |
| `glChHandleVcIntRC` 0x40032e8c | MANUAL_OUT | 0x20 × 1 | CPU → 0x306 (EP 0x86) | | — |
| `glChHandleHidOut` 0x40034aec | MANUAL_IN | 0x400 × 4 | 0x408 (EP 0x08) → CPU | | 0x40005db4 |

Endpoints: 0x82/0x86 interrupt 64 B; 0x83/0x87 **bulk 1024 burst 16** (transfer mode 1) or **iso 1024 burst 15 mult 3** (mode 0); 0x08 / 0x89 interrupt 1024 B; burst mode enabled on 0x83/0x87. Payload per buffer: 54,864 B (bulk) / 36,816 B (iso) + 12 B UVC header.

Per-buffer path (`CyCx3UvcAppDmaCallback`):
1. PROD event: stop frame-start timer; at the first buffer of a frame arm the progress timer. For each full buffer: prepend the 12-byte header `glUvcHeader` 0x4003046c = `0C 8C …` (EOH|SCR|PTS flags set, **PTS and SCR stay 0: never written anywhere**), commit.
2. Short buffer = end of frame: if mode id < 6 (UYVY) and bytes received < `glExpectedFrameSize` → **drop the frame and request a DMA reset**; else set EOF (bit 1) in this header, toggle FID for the next frame, commit.
3. CONS event of the last buffer: stop progress timer, `CyU3PGpifControlSWInput` 1→0 (re-arms GPIF for the next frame), still-capture handshake (STI bit 0x20 toggled in the header around a still).
4. Socket callback `CyCx3UvcAppGpifCB` 0x40005e14: GPIF partial-buffer events 9/10 → `CyU3PDmaMultiChannelSetWrapUp` on socket 0/1.

Streaming start/stop (V): iso: SET_INTERFACE IF1 alt 1 → `CyCx3UvcApplnStart` 0x40006358 (alt 0 → stop); bulk: VS COMMIT starts the stream directly; CLEAR_FEATURE(ENDPOINT_HALT) on 0x83 stops it ("Stopping FRONT CAM Video Streaming"). Start: NAK EPs, (re)create the channel, SetXfer infinite, un-NAK, **LPM disabled and U0 forced** during streaming (`CyU3PUsbSetLinkPowerState(0)`), `CyU3PMipicsiWakeup`, ISP stream on (`Isp_EnterMonitorMode` 0x40011128), first start restores UVC controls (`CyCx3RetainUvcControls` 0x40009ffc), GPIF SM switch. Stop: GPIF off, ISP stream off, `CyU3PMipicsiSleep`, timers off, channel reset, EP flush, LPM re-enabled.

DMA reset (`CyCx3HandleDmaReset` 0x40008a00): GPIF disable, NAK, channel reset, flush, **sleep 10 + 100 ms**, restart if fewer than 50 consecutive commit failures, re-arm 1 s timer. Every short/late frame therefore costs ≥110 ms of black/frozen video.

Probe/commit (setup CB, IF1): GET_CUR/MIN/MAX/DEF via `Cx3UvcFillProbeCtrl` 0x4000fa94 (0x22-byte probe from per-mode tables 0x400305ba bulk / 0x40030cab iso), GET_LEN 0x22, GET_INFO 3. COMMIT waits ≤601×5 ms for `glIspReady` ("ISP ROM Boot Timed out" otherwise), checks the sensor (`Isp_SetCat00Reg15Data` 0x40011f5c), then `Cx3SetVideoResolution`. Still probe/commit (CS 3/4) 11 B, still trigger (CS 5) runs a full stop → still mode → one frame → video mode restart cycle.

### 7.3 Latency contributors

| Item | Value | Effect |
|---|---|---|
| CX3 buffering | 4 × 54,864 B (bulk) / 4 × 36,816 B (iso) | 1080p60 UYVY (248.8 MB/s): **0.88 ms bulk / 0.59 ms iso total**, one buffer = 0.22 / 0.15 ms; 720p60 1.98 / 1.33 ms; 540p60 3.5 / 2.4 ms; 30 fps doubles. **No frame buffer in the CX3**: data streams line-by-line from CSI to USB; the CX3 adds well under 1 ms (V for sizes, I for timing). |
| USB | iso: 46,080 B/125 µs ceiling (368.6 MB/s, 1080p60 uses 68 %); bulk burst 16 | host-controller scheduling dominates |
| Frame end | partial buffer committed immediately on GPIF wrap-up | no extra frame of delay |
| Timestamps | PTS/SCR fields present but zero | the host cannot measure device-side latency from UVC headers; it stamps on arrival |
| Error recovery | short UYVY frame → DMA reset ≥110 ms | visible hiccups, not steady-state latency |
| LPM | disabled while streaming, U0 forced | avoids U1/U2 exit latency |
| Remaining latency | sensor exposure + **ISP (Fujitsu) pipeline** + host | the CX3 is not the bottleneck; look at the ISP blob and host stack |


## 8. Security-relevant and hidden behaviour


| Item | Finding |
|---|---|
| Debug UART | 115200 8N1, **TX only** (RX disabled, so no console/command input over UART), debug level 10 = all app messages (USB events, HID packets "the HID_Prod_Packet is 0x%x", ISP register traffic "[CX3->ISP] REG:{…}", timings). CX3 UART TX pin (GPIO 48 on CX3, I). Useful read-only tap if the board exposes it. |
| Unused camera functions | strings "Rear Camera", "IR Camera", EP 0x86/0x87 and VC int channel for the rear camera configured but never described; `Cx3SetVideoResolution` takes "Rear Cam"/"IR Cam" parameters. Dead reference-design paths (I). |
| Unreachable modes | 13 extra sensor modes in `glUncompModeTable` (up to 4128×3096@7, 960×540@120, 1284×720@120, 1440×1080@30); only reachable if a host sends a frame index the descriptors do not list (COMMIT uses the index directly: (idx−1)×24 with no bounds check beyond the fps search; **a COMMIT with an out-of-table index would read past the table**, I, untested, do not try). |
| Self flash writes | HS-retry flag sector 0x3D0000 erased/written on USB 2/USB 3 enumeration (2.4); profile/settings rewritten at boot when invalid (`Cx3Config_LoadSettingsFromFlash` 0x40003768). |
| MS OS descriptor | only `SelectiveSuspendEnabled`; no WinUSB compat-ID (no driver auto-binding to a vendor interface). |
| Suspend | full suspend path (sensor shutdown, MIPI sleep, `CyU3PSysEnterSuspendMode(8 = USB wake)`), ISP firmware restarted on resume. |
| Error handler | `CyCx3AppErrorHandler` 0x40006334 loops forever (sleep 100) → device hangs until power cycle, no watchdog reset seen. |
| Flash-destroying commands | HID D1 01 (bootloader block 0), AA 01 / XU 19 SET (app block 2), FB/FF/FA (update), C2 (serial), F3 01 (0x3B000), B5 and profile/settings writers (block 0x3F); none needs authentication or a magic value; only the UVC lock (HID B6) blocks XU SETs and B1/B3 |
| No authentication | no signature, hash or checksum check in the CX3 for CX3 or ISP code. In `Isp_Download2MFirmware` 0x40012688 the string "ISP firmware update signature failed" is printed only when writing the OTA flag (0x5FD00) fails (misleading message, V). After the 2M download the CX3 requires ISP status (0x0F,0x10)==5 and logs "[ISP][OTA] Checksum:{..}" from ISP register reads, so the **ISP itself** may verify a checksum of what it received (I) |
| ISP register access | HID DD (read) and EE (write) reach any ISP category register; F4/F5 can reboot the ISP and load an arbitrary 2M image over USB (code execution on the ISP without touching flash, I: useful later for ISP research, high risk) |
| Bugs | XU 21 GET_CUR returns saturation; XU 28 SET ignores the data stage; VS COMMIT frame index not bounds-checked (I) |

## 9. Ghidra hygiene notes
- True entries hidden by `SplitAtPrologues` (function starts with `ldr` before `push`): **0x40005e88** (DMA cb; Ghidra 0x40005e8c) and **0x40006c4c** (setup CB; Ghidra 0x40006c54); 0x40006358+0x40006364 and 0x40008264+0x40008278 are one function each.
- All 40 remaining unnamed SDK-area functions (0x448, 0x160c-0x1a4c, 0x2270, 0x2308, 0x4001ae1c … 0x40025dcc) are continuations that lie inside the byte-signature range of the preceding named SDK function (e.g. `CyU3PDmaChannelCreate` sig 1616 B at 0x4001b0fc contains 0x4001b10c). Named `<parent>_cont` in namesC.tsv; better fix: in FixSplits merge any function that starts inside `[a, a+N)` of a `bytesN` signature match.
- Done in this pass: `SplitAtPrologues.java` creates functions at every `stmdb sp!,{..,lr}` not yet an entry (skipping ones reached by fall-through); `FixSplits.java` and the `merge` rows in `re/cx3_names.tsv` fold the bad splits back. True entries applied: 0x40005e88, 0x40006c4c, 0x4000ce98, 0x4000cfe4, 0x4000d130, 0x4000d2bc, 0x4000dd64, 0x4000dfa4, 0x4000e8a4.

## 10. Open questions / next steps
- Bootloader (flash 0-0x1FFFF): behaviour unknown; the app has no way to read it. Only a hardware SPI-flash read (clip on the flash chip, power off) would give a copy. Recovery path still unproven, so XU 19, AA, D1 and the update commands stay forbidden.
- Safe live checks (read-only, allowed by SAFETY.md): XU selector 16 GET_CUR (41 B version), XU 26/27 GET_CUR, GET_MIN/MAX/DEF of all advertised controls to confirm the tables above.
- Latency: CX3 is not the bottleneck; next target is the ISP blob (Fujitsu, big-endian ARM) pipeline and frame buffering, and a glass-to-glass measurement.

## 11. Audit (2026-12-16): coverage pass
Offline, nothing sent to the camera. Goal: every one of the 578 functions classified and every app function explained somewhere; all data tables listed; flash-writer list checked against SAFETY.md. Index: **`re/cx3_func_classes.tsv`** (address, name, size, class, subsystem, described-in-reports). Authoritative HID table: **[hid-commands.md](hid-commands.md)**.

### 11.1 Classification of the 578 functions (V)
| Class | Count | Where |
|---|---|---|
| FX3 SDK 1.3.4 library | 258 | 0x400183e0-0x4002a1c4 (USB/UIB, DMA, PIB/GPIF, LPP: I2C/SPI/UART/GPIO, MIPI-CSI, system/cache/MMU, VIC) |
| SDK ISRs / vectors (I-TCM) | 40 (+7 ThreadX context-switch) | 0x100-0x2448 |
| SDK `cyfxtx.c` (heap, DMA buffer pool) | 14 | 0x4000fef8-0x400107f0; `FUN_4000ff20` = DMA-buffer bitmap set/clear helper (only callers `CyU3PDmaBufferAlloc`/`Free`; I: `cyfxtx.c` static helper) |
| ThreadX kernel | 83 | 0x40012968-0x40012bd0, 0x4002a1c4-0x4002fdf0 |
| libc / libgcc | 7 | memcpy, memset, strcpy, strlen, `__udivsi3`, `__aeabi_*` |
| **Application** | **169** (incl. 15 ISP stubs) | 0x40003000-0x4000fef8, 0x40010800-0x40012968 |

Application by subsystem: ISP interface 60 (45 + 15 stubs), UVC VC (CT/PU dispatch + apply) 19, UVC XU 19, UVC VS probe/commit/format 14, settings/profile 13, flash driver 11, USB descriptors 7, VS streaming/DMA 7, boot/init 6, still capture 4, HID 3, USB setup/events/LPM 3, LED 1, error handler 1, debug UART 1. After this pass **all 169 are described** (the 39 that were only named before are covered below).

**The "0 % coverage" hole 0x4000b000-0x4000f000 is closed**: it is the UVC CT/PU/XU handler block (0x4000a1d8-0x4000f320, reached only through the dispatcher's jump tables), now 85-92 % inside functions; the rest is literal pools. Per-4 KB coverage is ≥ 83 % everywhere in code; 0x40013000-0x400183e0 is rodata (93 % strings), 0x40030000+ is data/BSS.

### 11.2 App functions that were named but not explained (studied now, V unless marked)
| Function | Behaviour |
|---|---|
| `Cx3Config_SetTransferModeAndSave` 0x40003144 | 0x40030000 := mode, `Cx3Config_WriteProfileToFlash` (HID B7) |
| `Cx3_SetStreamingActive`, `Cx3_GetStreamingActive`, `Cx3_GetStreamedOnceFlag` 0x40003178-0x400031c0 | flags 0x40032bc0 / 0x40032bb0 (HID C4 bytes 3/4) |
| `Cx3_GetCurrentResolution`, `Cx3_GetCurrentFourcc`, `Cx3_GetCurrentFps` 0x400032a4-0x40003420 | HID C4 fields from the current mode index |
| `Cx3Config_Get/SetCodecTable` 0x4000350c/0x4000355c | 8 B at 0x40032bb5 (HID BC/BD) |
| `Cx3Config_GetAePriorityTable` / `SetAePriorityAndSave` 0x400035ac/0x4000363c | 9 B at 0x40032ba4 (zeros returned unless CT AE mode = 2); save = full profile write (HID B9/B8) |
| `Cx3Config_ApplyAePriorityToFrameTables` 0x400036b4 | per mode slot: priority 1 → 0, 0 → 4, written into byte +4 (**ISP fps-mode command, 03.0A**) of the MJPEG (0x40032648) and UYVY (0x400326d8) mode entries. Called from `Cx3GetResConfig` on every probe/commit and at boot. I: 0 = exposure priority (frame rate may drop, the "30 fps = 15-30 fps" behaviour), 4 = fixed rate. Default: the 30 fps slots get 1 (→ 0), the 60 fps slots 0 (→ 4) |
| `Cx3Config_InitTransferMode` 0x40003a44 | returns the mode; runs `LoadSettingsFromFlash` first if settings were never loaded (HID B7 02) |
| `Cfg_GetPlfMode`, `Cfg_SetPlfMode`, `Cfg_GetAeSpeed` | RAM accessors (0x40032bb4, 0x40030001) |
| `SpiFlash_Erase4kWrite2Verify` 0x40003bf0 | GPIO 26 = 1, 4 KB sector erase (0x20) at addr, poll WIP ≤ 90 × 10 ms, program 2 B, read back and compare. **Only caller: HID F3 01** (0x3B000) |
| `SpiFlash_WritePages`, `SpiFlash_ReadPages`, `SpiFlash_Write`, `SpiFlash_Read` | 0x02 page program / 0x03 read in 256-B pieces, 24-bit address; `Write`/`Read` are len≠0 wrappers |
| `SpiFlash_WaitReady2` 0x400124fc | duplicate of `SpiFlash_WaitReady` linked with the ISP OTA code |
| `Isp_SpiWriteData` 0x40004510 | `CyU3PSpiTransmitWords` to the ISP (GPIO 26 = 0), used by HID F5 and the 2M download |
| `CyCx3UvcApplnStop` 0x40006754 | LED state 4; GPIF off; ISP → parameter mode (00.0B = 1) unless arg ≠ 0; MIPI sleep; both frame timers off; NAK/flush/reset EP 0x83, 0x87, 0x85 and both multichannels; optional STALL on them; LPM re-enabled; streaming flag 0 |
| `Isp_EnterParameterMode` 0x400110cc | 00.0B = 1 (stop), wait INT factor 1 |
| `Cx3AddUncompressedFrameDescs`, `Cx3AddMjpegFrameDescs`, `Cx3SetFrameSlot` | append 2-rate (0x22 B) or 1-rate (0x1E B) frame descriptors per enabled slot; slot byte 1/4/5 → (UYVY, MJPEG) enable via tables 0x40014ff0 / 0x40015044 |
| `Cx3GetResConfig` 0x4000f810 | fps = 10^7 / interval; SuperSpeed + front camera only: re-applies AE priority, then UYVY: walks `glUncompModeTable` from (frame−1) until an entry with that fps (max 3 steps); MJPEG: picks one of 6 entries and sets mode id 0x15-0x1A |
| `Cx3SetStillResolution`, `Isp_StillCapture*` | see 11.3 |
| `Isp_WaitIntrCheckFactor`, `Isp_WaitIntrRetryCheckFactor` | wait for GPIO 44 event (timeout ms), read 00.1C, compare with the expected factor |
| `Isp_WriteCat0DTableReg` 0x40010b24 | writes one entry of the 11-entry cat-0x0D table 0x40017711 (0D.6D-0D.77); **only call: index 10 = 0D.75 := 1** (sensor reset release) |
| `CyCx3_Isp_AECheckStatus`, `CyCx3_Isp_AwbCheckStatus` | poll 02.27 / 02.28 every 5 ms (≤ 200 tries) until ≠ 1; 3 = OK. **Dead**: only reached from app-event bits 0x10/0x40, which nothing sets |
| ISP stubs `Isp_Roi_Stub1`, `Isp_AwbLock_Stub` … `Isp_AwbPreset_Stub` | `mov r0,#0; bx lr` (unimplemented controls, §3) |

### 11.3 Still-image capture (method 2), V
Trigger: VS control CS 5 (STILL_IMAGE_TRIGGER) SET_CUR, handled **inside the EP0 setup callback** (`CyCx3UvcAppUSBSetupCB` 0x40006c4c): the trigger value is read but **not checked** (any value fires).
1. Progress timer off, sleep 50 ms, still flags 0x40030478 = 1, wait ≤ 1 s for the end of the current frame (`glStillEvent` 0x80), `CyCx3UvcApplnStop(0)`.
2. `Cx3SetStillResolution(still format, still frame, video frame)`: `glExpectedFrameSize` = 0 (disables the short-frame drop), GPIF 24 bit, MIPI config 0x40032478/0x4003249c (UYVY) or 0x400323d6 (MJPEG), then `Isp_StillCaptureSetup`: 01.03 = 0 (LDC off), **01.01 = 0x28**, 01.07 = 3, 01.08 = 0, 03.0A = 0, 0B.00 = 0 (UYVY only), **0B.01 = 0x28**; frame watchdog 500 ms. **The still frame index from the host is never used** (`Isp_StillCaptureSetup` ignores r1): the ISP is always asked for size code 0x28 = 1920×1080 (ISP mode table), whatever still size the host picked (descriptors offer 3840×2160 UYVY, 4128×3096 / 4128×2322 MJPEG). I: the "upscaled stills" are really 1080p captures in a larger declared frame; what the host receives is not verified.
3. STI bit (0x20) toggled in the UVC header, stream restarted on EP 0x83 (0x87 for the dead rear camera), `Isp_StillCaptureStart`: 00.0B = 9 (capture), wait INT factor 8 (1 s), 0C.09 = 1 three times (capture ack).
4. Wait ≤ 1 s for the still frame, `Isp_StillCaptureFinish`: 01.01 = 0x29, stream stop, 00.0B = 2 (monitor), stop again; STI cleared; `Cx3SetVideoResolution` back to the video mode; restart.
- EP0 is blocked for ≥ 50 ms + up to ~2-3 s (two 1 s waits + ISP mode changes). Video stops and restarts twice (each ISP restart costs ≥ 200 ms, isp-firmware.md §5).
- Still probe/commit (CS 3/4): SET_CUR stores format (0x40030025) and frame (0x40030026); GET_CUR/MIN/MAX return 11 B. **GET_LEN, GET_INFO, GET_DEF and GET_RES return "handled" without sending data** (the host's request times out, I).

### 11.4 LED control (V)
- The LED is driven by the ISP: cat 0D byte 0x6F = on/off (`CyCx3_Isp_LedFlashControl` 0x40012118, ISP hook writes GPIO 0x90001000). No CX3 GPIO.
- Table `glLedBehaviorTable` 0x4003049e, 7 × `{id, flags (bit 7 = on), period ms u16}`; defaults: 0-3 off, 4 = on, 5 = blink 1000 ms, 6 = blink 500 ms.
- `glLedState` 0x40032f59 requests: 1 = re-send the LED register; 2 → entry 0; **3 → entry 5 (set by HID FB: blinks 1 s during a firmware update)**; **4 → entry 3 (idle, set by `ApplnStop` and at boot)**; **5 → entry 4 (streaming, set by `ApplnStart`)**; 0 = FA. Entries 1, 2 and **6 (500 ms blink) are never selected** (dead).
- Blinking: `Cx3LedStateApply` 0x40008d3c toggles the LED and then sleeps `period` ms in the app thread; the state is not cleared, so the main loop re-enters it. **While the LED blinks, HID vendor commands and the DMA-reset/suspend events wait up to one period** (1 s during an update).
- Steady on/off: one ISP write, state cleared. So the LED costs one I2C transaction per stream start/stop.

### 11.5 Main loop, timers, watchdog, error handler (V)
- **Main loop busy-polls**: `_txe_event_flags_get(glAppEvent, 0x7F, OR_CLEAR, wait 0)` in a tight loop with no sleep when idle (prio 8 thread). I: the CPU never idles in WFI; lower-priority work (none found) would starve.
- Timers: `glProgressTimer` (frame watchdog: 200 ms initial, then frame interval/1024 ms, 500 ms in still mode) and `glFrameStartTimer` (1 s). Both only request a DMA reset. A third ThreadX timer is the SDK's `CyU3PUibLnkErrClrTimerCb`/`StatusTimerCb`.
- **No hardware watchdog**: `CyU3PSysWatchDogConfigure` is not linked (absent from the image); the SDK WDT ISR at 0x15c4 is the stock handler and nothing enables the WDT.
- `CyCx3AppErrorHandler` 0x40006334 (prints "Entering Error Handler, code will get stuck here", sleeps forever) is called only from init: `Cx3SetGpifBusWidth` (PIB/GPIF errors), `Cx3SetUsbDescriptorsAndDma` (descriptor/endpoint/DMA setup errors), `Cx3GpifLoadAndRegisterCB`, `CyCx3UvcAppInit`. A failure there hangs the camera until power-cycle (no USB device, LED stays as set).
- HID F4/F5, still capture and the DMA reset use fixed sleeps; no other timeouts.

### 11.6 USB: suspend/resume, LPM, MS OS descriptors, setup-callback details (V)
- Event callback `CyCx3UvcAppUSBEventCB` 0x40006928: CONNECT/DISCONNECT/RESET (0/1/4) → LPM off, and if streaming the full stop sequence; **SUSPEND (2)** → app event 2 + suspend flag 0x40032f54; RESUME (3) → only logged; SET_CONFIGURATION (5) → USB 2 retry flag 0x3D0000 (§2.4) and LPM enable at SS; SETINTF (7) → iso stream start/stop; EP_UNDERRUN (0x12) logged; USB3_LNKFAIL / SS_COMP_ENTRY (0x14/0x15) → mux flags.
- Suspend handling in the app thread (event 2): HID reply buffer := `[02, 08]`, `glIspReady` = 0, XSHUTDOWN 1, **XRES 0 (ISP held in reset)**, MIPI sleep, XSHUTDOWN 0, then while the suspend flag is set: `CyU3PSysEnterSuspendMode(8 = USB wake, …)` repeated while the link stays in U3. Wake: MIPI wake, XRES 1, **full ISP firmware start** (`CyCx3_Isp_Camera_Firmware_Start(0)`), `glIspReady` = 1, reply `[02, 00]`. So resume costs an ISP boot. Any EP0 setup packet clears the suspend flag (and stops the progress timer), which ends the suspend loop.
- LPM: `CyCx3UvcAppLPMRqtCB` always accepts U1/U2; LPM is disabled and U0 forced while streaming. **Every standard device-to-host request (bmRequestType 0x80) at SuperSpeed forces U0** first.
- MS OS 1.0: GET_DESCRIPTOR string 0xEE → "MSFT100" vendor code 5; any request with bmRequestType 0xC1, wIndex 5, wLength 10 or 0x4C (bRequest not checked) → extended properties (`SelectiveSuspendEnabled` = 1). No compat-ID (wIndex 4) answer → no WinUSB auto-binding.
- Interface GET_STATUS → 2 zero bytes; SET/CLEAR_FEATURE (interface, FUNCTION_SUSPEND) → ACK only while streaming, else STALL.
- VS probe/commit: SET_CUR probe stores only format, frame and interval (no negotiation); GET_CUR/MIN/MAX/DEF all return the same per-mode table entry; GET_LEN 0x22, GET_INFO 3; GET_RES unhandled (stall). COMMIT waits ≤ 601 × 5 ms for `glIspReady`, checks ISP 00.15 bit 1, sets the resolution, and in bulk mode restarts the stream at once.
- `CyU3PUsbLoadBootloaderDescs` (SDK, called from `CyU3PUsbStart`) supports taking over a USB connection left up by an FX3 boot-loader ("no re-enumeration" hand-off). I: hint that the Elgato loader at 0-0x1FFFF is built on Cypress's boot library; unproven.

### 11.7 Complete list of flash writers (V, all call sites of erase/program primitives)
| # | Trigger | Code | Flash |
|---|---|---|---|
| 1 | HID FB / FF / FA | `Hid_ClassRequestHandler` | erase blocks 2-0x26; program 0x20100+; marker 0x20000 + 2 B at 0x20100 |
| 2 | HID AA 01 / D1 01 | dispatcher 0x400054a0 | erase block 2 / block 0 |
| 3 | HID B1 (category 6) | dispatcher | erase block 0x3F, program profile 0x3F0000 (settings lost) |
| 4 | HID B3, B7 00/01, B8 01, BD 01 | `Cx3Config_WriteProfileToFlash` | erase block 0x3F, program profile + 0x3FE000/001/00B/015 |
| 5 | HID B5 | `Cx3Config_EraseProfileSector` | erase block 0x3F |
| 6 | HID C2 | dispatcher | erase block 0x3E, program 12 B |
| 7 | HID F3 01 | `SpiFlash_Erase4kWrite2Verify` | 4 KB erase 0x3B000, program 2 B |
| 8 | UVC XU 19 SET_CUR | `UvcXu19_ServiceMode` | erase block 2 + reset |
| 9 | SET_CONFIGURATION at high speed (USB 2 port) / at SS after that | `CyCx3UvcAppUSBEventCB` | erase block 0x3D, program 1 B 0x00, reset / erase block 0x3D |
| 10 | **Boot, settings invalid** (blank 0x3F, profile version ≠ 2, transfer mode > 1, codec table invalid or all off, AE-priority byte > 1, AE speed > 100) | `Cx3Config_LoadSettingsFromFlash` | full profile write (#4) |
| 11 | **Boot, profile migration** (profile valid but record 6/0x14 inconsistent with CT exposure ×2, or record 6/0x1C missing) or blank/invalid profile | `Cx3SetUsbDescriptorsAndDma` 0x400076e0 | full profile write (#4) |
| 12 | **Boot, ISP OTA** (flash ISP header ≠ running ISP version, or OTA flag 0x5FD00 ≠ 0) after a successful 2M download | `Isp_WriteOtaFlag` 0x400125cc | program 1 B 0x00 at 0x5FD00 (no erase) |

Compared with SAFETY.md: items 1-9 are covered. **Not in SAFETY.md: the three boot-time self-writes (10-12)** — they need no host action, but they mean a camera with a damaged settings block rewrites block 0x3F at every boot until valid, and any CX3 update (which leaves 0x5FD00 = 0xFF) triggers an ISP reflash + flag write at the next boot. **A1 is listed in SAFETY.md as a flash writer but only writes RAM** (persisted only by a later B3). HID F4/F5 write no CX3 flash, but drive the ISP's own flash programmer (I). No other code path calls `SpiFlash_EraseBlockOrReadStatus(1, …)`, `SpiFlash_WritePages`, `SpiFlash_Write`, `SpiFlash_Erase4kWrite2Verify` or `Isp_WriteOtaFlag`.

### 11.8 Data map of the image (V unless marked)
| Address | Size | Content |
|---|---|---|
| 0x4001301c | 8 | marker `11 FE 22 DC 33 BA 44 98` (I: lets Elgato's build tool find the header copy) |
| 0x40013024 | 0x40 | **embedded Elgato header template** (CE 00, v1, "Elgato Firmware - (c) Elgato Systems GmbH", board 0xCB, 4.9.0 build 100, size/signature empty). Board type read at +0x35 by HID C1 and the boot banner |
| 0x40013068-0x4001397f, 0x400139ec-0x40014e34, 0x40015068-0x40017710, 0x40017769-0x40018157 | ~19.9 KB | debug/format strings (93 % of rodata) |
| 0x40013980 | 0x22 | HID report descriptor |
| 0x400139c0 / 0x400139c4 | 4 / 10 | HID B1 record-index maps (LED ids 3-6 → records 0-3; PU ids 2-0x0B → records 7-13, 0x12 = not stored) |
| 0x400139d0 | 0x1C | `CyCx3GpifConfig` → state data 0x40030304, positions 0x4003026a, 6 transition functions 0x4003025e, 0x4C register values 0x400300b0 |
| 0x40014e35-0x40015067 | 0x233 | USB descriptors and strings (§2.3), 60-fps interval patch 0x40014e35, frame-slot maps 0x40014ff0 / 0x40015044 |
| 0x40017711 | 0x58 | 11 cat-0x0D ISP register descriptors (0D.6D-0D.77); only 0D.75 used |
| 0x40018158-0x400183df | 0x288 | SDK constants: GPIF SM data, endpoint memory/config tables (0x4001828c/90), USB event table (0x400182b4), FX3/CX3 part-ID feature table (0x400182d8), MMU/TLB entries (I) |
| 0x40030000 | 0x37 | config block: transfer mode, AE speed, ISP version/boot register descriptors (0A.02, 0F.0C, 0F.12 at 0x40030002+), still format/frame 0x40030025/26, `glSsLinkOk` |
| 0x40030037 | 0x78 | default "elFc" profile (categories 0xA1 LED, 2 CT, 5 PU, 6 XU) |
| 0x400300b0 | 0x130 | GPIF register values; 0x4003025e-0x40030447 GPIF II transition/position/state tables (CSI→GPIF state machine) |
| 0x400301e0 | 0x78 | RAM profile |
| 0x4003046c-0x400304ba | | UVC header (12 B), still/timer block, serial string descriptor (0x1A), LED table (28 B) |
| 0x400304bf-0x40031f0b | ~6.7 KB | descriptor templates, four SS config buffers, HS stub config, probe/commit tables (0x400305ba bulk, 0x40030cab iso, 0x22 B per mode) |
| 0x40031f0c-0x400323c7 | | UVC control value tables (cur/min/max/res/def/set, §3) |
| 0x400323e8 | 11 × 18 | `glMipiCfgTable` |
| 0x400324a6 | 53 × 8 | **ISP register descriptor table** {cat, byte, data[5], len}: 00.00 02.22 0B.01 0F.57 03.15 03.26 06.03 03.28 0F.12 02.0C 02.01 0A.02 03.9A 01.08 03.25 02.20 06.02 06.0C 06.92 00.1C 0F.10 0C.09 02.12 00.0B 02.28 01.07 01.01 03.21 02.21 00.15 03.00 0D.6F 0D.1D 0F.12 0B.00 00.10 03.01 03.14 03.0A 03.22 03.23 03.24 0D.00 0F.0C 0B.0F 01.03 03.27 03.29 03.06 03.0D 02.27 03.03 00.00 |
| 0x40032648 / 0x400326d8 | 6 × 24 / 19 × 24 | MJPEG / UYVY mode tables (§7.1) |
| 0x400328a0-0x40032b40 | | SDK and ThreadX globals (labels in cx3_names.tsv) |
| 0x40032ba4-0x40035cff | | app globals and **BSS** (all zero in the image: HID buffers, DMA handles, event groups, timers, version buffers). This is the "0x40033000+" region: runtime state, not code or tables |
| 0x40035d00-0x40037fff | | not in the image: BSS tail / SDK stacks (I) |
| 0x40038000-0x4003ffff | 32 KB | ThreadX byte pool (`CyU3PMemInit`): thread stacks, `CyU3PMemAlloc` |
| 0x40040000- | | DMA buffer pool (`CyU3PDmaBufferInit`): the 4 video buffers, HID OUT buffers |

No unexplained data region remains; the only inferred items are the 8-byte header marker and the SDK constant-table roles.

### 11.9 Dead or unused code with features
- XU 3, 6, 7, 9-15, CT focus/roll/ROI, PU backlight: handlers present, ISP calls stubbed (§3). XU 15 (LED via 0D.6F) and XU 16 (version) are real.
- App events 0x10/0x20/0x40 (AE/AWB status interrupt reporting over the VC interrupt endpoint): consumer code and `Isp_WaitIntrFactorAndAck` present, never triggered.
- Rear/IR camera: EP 0x86/0x87, `glChHandleVcIntRC`, still trigger branch for 0x87, `glChHandleUvcStream2`.
- LED entries 1, 2, 6; cat-0D table entries 0-9 (incl. 0D.6D GPIO, 0D.70-0D.77).
- `CyCx3_Isp_AECheckStatus`/`AwbCheckStatus`; string `[CyCx3_Isp_XUNowExpTimeControl]` without code.
- 13 unreachable UYVY modes (up to 4128×3096, 120 fps) in `glUncompModeTable`; HID F3 (legacy test-mode flag at an address now inside the app).

### 11.10 Corrections from this pass
- §5 profile format: **category 2 = Camera Terminal** (ids 2 AE mode, 4 exposure, 0x0B zoom), not Processing Unit; category 5 = PU.
- §8: stills are not "upscaled" by design: the CX3 always requests ISP still size 0x28 (1920×1080) and ignores the host's still frame index (I for what reaches the host).
- §2.1 LED: states 3/4/5 map to table entries 5/3/4 (update blink / idle / streaming).
- HID B1 category 6 also wipes the settings at 0x3FE000 (next boot: bulk, default codecs/AE priority/AE speed).
