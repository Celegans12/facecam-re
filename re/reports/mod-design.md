# Facecam (MK.I, fw 4.09) firmware mod design

2026-12-16. **Offline design study: nothing was sent to the camera, nothing was flashed, no driver was installed.** Inputs: `fw/4.09/FW_Facecam_Base_4.09.bin` (sha256 `bf907aa4…4a43`), CX3 decompile `work/decomp/cx3_sram_40003000.bin.c`, names `re/cx3_names.tsv`, capstone disassembly, the ISP output-mode table (blob 0x200000), [cx3-firmware.md](cx3-firmware.md), [isp-firmware.md](isp-firmware.md), [host-software.md](host-software.md). Tags: **V** = read in code/data bytes (address given), **I** = inference, not tested.

Address conventions: "RAM" = CX3 SRAM address (what the code uses); "file" = offset in the update file; **flash = file − 0x80 + 0x20100**. The patch builder maps RAM → file through the CY sections (0x40003000 → file 0x2414, 0x40013000 → 0x1241C, 0x40023000 → 0x22424, 0x40030000 → 0x2F224). Every byte listed below is in a ready patch spec under `tools/patches/` and was checked (old bytes, disassembly of old/new) by `tools/fw_patch.py`.

## 0. Summary

| # | Mod | Spec | Bytes | Risk to boot | Status |
|---|---|---|---|---|---|
| 1 | **540p120 UYVY** (960×540 at 120 + 60 fps) | `mode_540p120.json` | 15 (1 descriptor template) | none (data only, used after enumeration) | design complete; **existing** firmware table/probe/ISP entries are used unchanged |
| 2 | 720p120 UYVY (1280×720 at 120 + 60 fps) | `mode_720p120_exp.json` | 24 | none at boot | experimental: line length 2560 B is not a multiple of 3 on the 24-bit GPIF (see 1.3) |
| 3 | 1080p > 60 fps | — | — | — | **not feasible** on this CX3 for UYVY (GPIF and USB bandwidth); MJPEG 1080p120 needs ISP changes |
| 4 | XU 21 GET_CUR fix | `xu21_getfix.json` | 1 instruction | none | ready (smallest code fix) |
| 5 | XU 28 SET_CUR fix | `xu28_setfix.json` | 14 instructions | none at boot | ready |
| 6 | Expose XU 16 (version) | `xu16_expose.json` | 2 | none | ready |
| 7 | No USB 2 self-flash-write | `usb2_noflash.json` | 2 branches | none | ready |
| 8 | Windows PU/CT controls: answer MIN/MAX/RES/DEF/INFO/LEN while the ISP restarts | `vc_gate_noncur.json` | 1 branch + 16 B cave | low | ready, needs the host-side test in 3.5 first |
| 9 | Selective suspend off (MS OS ext. property) | `msos_nosuspend.json` | 1 | none | ready (Windows caches it, see 3.5) |
| 10 | UVC header: clear PTS/SCR flags | `uvc_hdr_nopts.json` | 1 | none | ready (correctness, not latency) |
| 11 | DMA reset pause 100 → 5 ms | `dmareset_fast.json` | 1 instruction | none at boot | ready (glitch length, not steady latency) |
| 12 | **First flash test**: bcdDevice 0x0408 + HID BB version 4.8 + XU 21 fix | `first_test.json` | 3 patches | none | ready; flash only with the user's OK (section 5) |

Biggest latency lever on the CX3 side is the **frame rate** (120 fps halves every frame-period-bound stage); the CX3 itself adds < 1 ms (no frame store).

---

## 1. Higher frame rates over UVC

### 1.1 How a mode is selected (V)
1. Host PROBE/COMMIT (VS interface) → `Cx3UvcFillProbeCtrl` 0x4000fa94 / COMMIT path → `Cx3GetResConfig` 0x4000f810(format, bFrameIndex, dwFrameInterval, …).
2. For UYVY (format 1): `fps = 10,000,000 / dwFrameInterval` (literal 0x4000fa50 = 0x989680). Start entry = `glUncompModeTable` 0x400326d8 + (bFrameIndex − 1)·24; **check the fps byte (+2) of this entry and the next two**, take the first match (if none matches, the 4th entry is left in the output buffer: no validation).
3. The 24-byte entry drives everything: +3 ISP size code, +4 ISP fps-mode byte, +5 ISP format (3 UYVY, 0x0A JPEG), +6 index into `glMipiCfgTable` 0x400323e8, +7 lanes, +8 fifo delay, +0xA GPIF width, +0xC/+0xE H/V, +0x10 **mode id**, +0x14 frame bytes (`glExpectedFrameSize`).
4. Probe answer = 0x22-byte block from `0x400305ba + id·0x22` (bulk) or `0x40030cab + id·0x22` (iso) (`glTransferMode` 0x400331a4); bytes 2/3 (format/frame index) are overwritten with the request.
5. Short-frame rule (DMA callback 0x40005e88): **only for mode id < 6** a UYVY frame shorter than `glExpectedFrameSize` is dropped and causes a DMA reset.
6. `Cx3Config_ApplyAePriorityToFrameTables` 0x400036b4 overwrites the +4 byte of UYVY entries 1-9 from the 9-byte AE-priority table (flag 0 → 4, 1 → 0). **Slot [3] → entry 0x40032720 (540p120) and slot [6] → entry 0x40032768 (720p120)**: the "unused" slots 3 and 6 of the codec / AE-priority tables are the 120 fps modes (HID BD forces them to 0). V

UYVY table (V, dumped from 0x400326d8):

| bFrameIndex·24 | RAM | Mode | ISP code/fmt | MIPI cfg | GPIF | id | bytes |
|---|---|---|---|---|---|---|---|
| 1 | 0x400326d8 | 640×360@30 | 0x08/3 | 3 | 16 | 0 | 460,800 |
| 2 | 0x400326f0 | 960×540@30 | 0x68/3 | 8 | 24 | 1 | 1,036,800 |
| 3 | 0x40032708 | 960×540@60 | 0x24/3 | 3 | 24 | 2 | 1,036,800 |
| **4** | **0x40032720** | **960×540@120** | **0x69/3** | 8 | 24 | **3** | 1,036,800 |
| 5 | 0x40032738 | 1280×720@30 | 0x21/3 | 3 | 16 | 4 | 1,843,200 |
| 6 | 0x40032750 | 1280×720@60 | 0x25/3 | 8 | 16 | 5 | 1,843,200 |
| **7** | **0x40032768** | **1284×720@120** | **0x66/3** | 0 | 24 | **6** | 1,848,960 |
| 9 | 0x40032798 | 1920×1080@30 | 0x28/3 | 3 | 24 | 8 | 4,147,200 |
| 10 | 0x400327b0 | 1920×1080@60 | 0x48/3 | 9 | 24 | 9 | 4,147,200 |
(+ 1440×1080@30, 1920×1440@30, 2592×1944@19 … 4128×3096@7, 2880×1440@18, 1440×720@30: reference-design leftovers.)

Probe blocks for the 120 fps ids **already exist** (V): id 3 = 0x40030620 (bulk) / 0x40030d11 (iso): frame 2, interval 83,333, max frame 1,036,800, payload 57,344 / 46,080; id 6 = 0x40030686 / 0x40030d77: frame 5, 83,333, 1,848,960.

ISP side (V, ISP output-mode table at blob 0x200000, 16-B entries `{code, format, 3, W, H, fps, n, param}` big-endian): format 3 has **0x69 = 960×540@120** (entry 5) and **0x66 = 1280×720@120** (entry 12); format 2 (reference design) has 0x69 = 1284×720@120. The IMX462 120 fps list (VMAX 1125, 0x27CB27F0) exists (isp-firmware.md §5). ~~Open: whether the ISP switches the sensor to the 120 fps list~~ **settled statically (isp-firmware.md §R2.5, 2026-12-16): size codes 0x69/0x37/0x65/0x66 select IMX462 list 2 (120 fps) in full_Start 0x27C69248-0x27C692E6 (V)**; the first 540p120 test still confirms it live (frame count).

### 1.2 540p120 (spec `mode_540p120.json`, 15 bytes, data only)
Frame descriptors are copied verbatim from templates when both rates of a mode are enabled (`Cx3AddUncompressedFrameDescs` 0x40009744; our unit enables both, device.md). UYVY 540p 2-rate template **0x40031236** (file 0x3045A), shared by bulk and iso:

| Field | RAM | Old | New |
|---|---|---|---|
| dwMinBitRate | 0x4003123f | `00 e0 d4 0e` (248,832,000 = 30 fps) | `00 c0 a9 1d` (497,664,000 = 60 fps) |
| dwMaxBitRate | 0x40031243 | `00 c0 a9 1d` | `00 80 53 3b` (995,328,000 = 120 fps) |
| dwFrameInterval[0] | 0x40031250 | `0a 8b 02 00` (166,666) | `85 45 01 00` (83,333) |
| dwFrameInterval[1] | 0x40031254 | `15 16 05 00` (333,333) | `0a 8b 02 00` (166,666) |
dwDefaultFrameInterval stays 166,666 (60 fps), dwMaxVideoFrameBufferSize stays 1,036,800, wTotalLength unchanged (in-place, 30 fps is dropped for 540p only). A COMMIT with frame 2 + 83,333 then selects entry 0x40032720 (id 3, short-frame check active and consistent: 1,036,800 B), probe id 3, ISP code 0x69 fmt 3, fps-mode byte from AE-priority slot [3] (default 0 → 4 = fixed rate). `glFrameTimerPeriod` = 83,333 >> 10 = 81 ms (watchdog, fine). `Cx3_GetCurrentModeIndex` 0x400031d0 maps frame 2 / non-30 fps to slot "540p60" (codec/AE-priority lookups stay sane).

Bandwidth: 960·540·2·120 = **124.4 MB/s** = 15.6 KB per 125 µs (34 % of the iso budget 46,080 B/µframe = 368.6 MB/s); GPIF 24-bit with MIPI cfg 8 (VCO 704 MHz) is the same clock 720p60 already uses; same byte rate as 1080p30. DMA buffers (4 × 36,816 B iso) need no change.

Optional variant (not encoded): keep 30 fps and add 120 as a third interval → template grows 4 B: needs `Cx3CalcConfigDescLength` 0x40009bcc constants (0x22 per 2-rate frame) and the four RAM config buffers' sizes re-checked. In-place swap avoids all of that.

### 1.3 720p120 (spec `mode_720p120_exp.json`, experimental)
- The 720p frame descriptor uses bFrameIndex 4, whose fps search scans entries 4, 5, 6 → a 120 fps request would hit **entry 4 = 540p120** (wrong size). Renumbering the 720p frame to **5** makes the scan cover 0x40032738 / 0x40032750 / **0x40032768** (30/60/120), matching probe id 6 (frame 5) that Elgato/Cypress already prepared.
- Bytes: 2-rate template 0x40030511 bFrameIndex (0x40030514) 04→05, bit rates `00 00 bc 34 | 00 00 78 69` (884,736,000 / 1,769,472,000), intervals 83,333 / 166,666; 1-rate template 0x40030c8d bFrameIndex 04→05; mode entry 0x40032768 width (0x40032774) `04 05`→`00 05` (1284→1280) and bytes (0x4003277c) 1,848,960→1,843,200; probe id 6 dwMaxVideoFrameSize at 0x40030698 (bulk) and 0x40030d89 (iso) → 1,843,200; `Cx3_GetCurrentModeIndex` `cmp r4,#4` at **0x40003200** → `#5` (`04 00 54 e3`→`05 00 54 e3`).
- Bandwidth: 1280·720·2·120 = **221.2 MB/s** = 27,648 B per µframe (60 % of iso). GPIF: 16-bit at the CX3's ~100 MHz limit gives 198 MB/s → **must be 24-bit** (the entry is 24-bit, MIPI cfg 0: VCO 19.2·124/3 = 793.6 MHz, same as 1080p60's cfg 9 → ~99 MHz ×3 B = 298 MB/s, 74 % used).
- **Risk/unknown:** on the 24-bit bus the CX3 uses dataFormat RGB888 (`Cx3SetVideoResolution` 0x4000fc40) and a UYVY line of 1280 px = 2560 B is not a multiple of 3; the reference design therefore used 1284 px (2568 B = 856 × 3). Elgato's ISP format-3 entry 0x66 is 1280 wide. Mode id 6 skips the short-frame check, so frames are passed through whatever their length; the possible failure is a sheared image (last partial pixel per line). Fallback if that happens: ISP format 2 code 0x69 (1284×720@120) + a 1284-wide frame descriptor (needs entry +5 = 2 and descriptor width 1284; not encoded).
- AE: fps-mode byte from AE-priority slot [6] (default 4 = fixed rate). Max exposure at 120 fps is 8.3 ms.

### 1.4 1080p above 60 fps: not feasible on the CX3 (I, arithmetic)
- UYVY 1080p at 72 fps needs 298.6 MB/s = the 24-bit GPIF ceiling (~298 MB/s at ~99 MHz); 90 fps = 373 MB/s > GPIF and > the iso budget (368.6 MB/s); 120 fps = 498 MB/s. The sensor has only 30/60/120 VMAX lists anyway.
- MJPEG 1080p120: CSI carries a fixed 1008×1040×2 B container → 2.1 MB × 120 = 251 MB/s (same as 1080p60 UYVY, fits). But the ISP JPEG group (format 0x0A) has no 120 fps entry and its JPEG encoder throughput at 248 Mpx/s is unknown, and the 120 fps sensor list is a 1856×1044 crop (slight upscale). This is an ISP-side project (new output-table entry, possibly encoder clocks), not a CX3 patch. MJPEG 540p/720p at 120 fps likewise need ISP JPEG entries.

---

## 2. Latency on the CX3 side

| Item | Now (V) | Change | Expected gain | Evidence / spec |
|---|---|---|---|---|
| Frame rate | 60 fps max | 540p120 / 720p120 | **≈ 8-25 ms glass-to-glass (I)**: frame period 16.7 → 8.3 ms; stages that scale with it: mean exposure wait (½ frame), ISP frame stores (isp-firmware §R2.1: RAW store + YCC store, double-buffered; field "n" is the MIPI lane count, not a buffer count), host capture queue (1-2 frames). Sensor readout stays 8.1 ms | §1, `mode_540p120.json` |
| CX3 buffering | 4 × 36,816 B (iso) / 54,864 B (bulk), no frame store | none | < 1 ms available in total (0.59 ms iso at 1080p60); not worth touching | cx3-firmware §7.3 |
| Bulk vs iso | iso (flash 0x3FE000 = 0) | switching needs HID B7 (flash write, OK needed) | sub-ms; iso has reserved bandwidth, bulk can be faster on an idle bus. Measure, don't expect much | cx3-firmware §7 |
| Short/late UYVY frame | dropped + `CyCx3HandleDmaReset` 0x40008a00: GPIF off, flush, **sleep 10 + 100 ms**, restart | `dmareset_fast.json`: `mov r0,#0x64` at **0x40008af8** → `#5` | freeze per glitch ≈ 110 ms → ≈ 15 ms + next frame start (≤ 1 frame). No steady-state change | V |
| UVC PTS/SCR | header `0C 8C`: PTS+SCR flags set, values always 0 (`glUvcHeader` 0x4003046c) | `uvc_hdr_nopts.json`: byte 0x4003046d 0x8C → 0x80 (FID/EOF/STI bits are XOR/ORed at 0x40005f88/0x40005f94/0x40007330, so the base value can change) | correctness: hosts stop using a zero clock (Linux uvcvideo clock recovery); no direct latency gain | V |
| Real PTS/SCR | — | design: at the first buffer of a frame (PROD event, `CyCx3UvcAppDmaCallback` 0x40005e88) write PTS = device time in 48 MHz units (VC header dwClockFrequency) and SCR = {STC, 11-bit SOF}; needs a fine time source: ThreadX tick is 1 ms (too coarse) → use a spare CX3 complex-GPIO in timer mode (32-bit counter on the fast clock) and a code cave (≥ 40 B; e.g. the dead reference-design XU 3/CT ROI handlers after redirecting their dispatch entries) | lets the host (and us) measure device latency per frame; enables host-side jitter removal | design only |
| Stream start | ISP ≥ 200 ms fixed waits; selective suspend → resume restarts the ISP firmware (0x40009284-0x400093f8) | `msos_nosuspend.json` / host registry | faster camera open, fewer stalls (3.5); no steady-state change | V |
| LPM | disabled while streaming, U0 forced | — | already optimal | V |

---

## 3. Quality-of-life fixes

### 3.1 XU 21 GET_CUR bug (spec `xu21_getfix.json`, smallest code fix)
Handler `0x4000cca8` (XU sel 21 AE speed). GET_CUR (0x81): `bl CyCx3_Isp_AESpeedControl(0x40032374)` (updates the AE-speed table from the ISP), then **`ldr r3,[pc,#0x158]` at 0x4000cd24 loads literal 0x4000ce84 = 0x40032114 (PU saturation table)** and returns its u16. Fix: `ldr r3,[pc,#0x150]` → literal 0x4000ce7c = 0x40032374 (already used by the same function at 0x4000ccf4/0x4000cd14/…). Bytes at RAM 0x4000cd24 / file 0xC138 / flash 0x2C1B8: `58 31 9f e5` → `50 31 9f e5`. The old literal stays (only referenced here, V). Executes only on an XU 21 GET_CUR.

### 3.2 XU 28 SET_CUR bug (spec `xu28_setfix.json`)
Handler `0x4000d130`. SET_CUR (bRequest 1) at 0x4000d20c never calls `CyU3PUsbGetEP0Data`; it range-checks and stores the stale table byte [5]. New code 0x4000d210-0x4000d247 (replaces the debug print, same length, verified by disassembly):
```
4000d210 mov r0,#2 ; add r1,sp,#4 ; add r2,sp,#6 ; bl CyU3PUsbGetEP0Data(0x40024458)
4000d220 cmp r0,#0 ; bne 0x4000d24c            ; EP0 error -> err 4 + stall
4000d228 ldrb r0,[sp,#4] ; ldrb r3,[r4,#2] ; cmp r0,r3 ; bhi 0x4000d24c   ; > MAX -> err 4 + stall
4000d238 strb r0,[r4,#5] ; strb r0,[r4] ; bl Cfg_SetPlfMode(0x40003aa0) ; nop
4000d248 b 0x4000d298 (unchanged, returns 0 = handled)
```
Buffer = the saved-r1 slot (sp+4..7) of the handler's own frame (epilogue `add sp,#8; pop {r4,pc}` discards it). GET_LEN is 2, so hosts send 2 bytes. (Side note: GET_CUR/MIN/… of sel 28 send 2 bytes from sp+7, the second byte is stack garbage; harmless, not fixed.)

### 3.3 Expose XU 16 (spec `xu16_expose.json`)
SS VC template 0x40030533 (copied by `Cx3BuildSsConfigDesc` 0x40009ce4 from literal 0x40009fc0): XU descriptor at **0x40030579** (bLength 0x1D). `bNumControls` 0x4003058d `09`→`0a`; `bmControls` 0x40030591..94 `80 00 1e 0f` → `80 80 1e 0f` (byte 0x40030592 bit 7 = selector 16). Handler 0x4000bf80 already answers GET_LEN 0x29, GET_INFO 1 (GET only), GET_CUR 41 B (ISP version string + 4, 9 + build). The USB 2 stub config (0x40031bff) is untouched.

### 3.4 No USB 2 self-flash-write (spec `usb2_noflash.json`)
USB event CB 0x40006928, SET_CONFIGURATION case (V):
- HS: reads flash 0x3D0000, `add #1; cmp #0; bne 0x40006b88` at **0x40006b54**; fall-through = erase block 0x3D, write 0x00, `CyU3PCx3DeviceReset`. Patch `bne` → `b` (`0b 00 00 1a` → `0b 00 00 ea`).
- SS: `cmp r3,#0xff; beq 0x40006b88` at **0x40006af8**, fall-through = erase block 0x3D. Patch `beq` → `b` (`22 00 00 0a` → `22 00 00 ea`).
Effect: on a USB 2 link the camera stays in the HID-capable stub with no flash write and no reset/retry (re-plug instead).

### 3.5 Why PU/CT controls fail on Windows (ERROR_NOT_FOUND)
Static facts (V):
- PU/CT/XU handlers answer GET_MIN/MAX/RES/DEF from RAM tables, GET_INFO with a constant, GET_LEN with 2 bytes (checked: PU brightness 0x4000dd64, XU 8 0x4000a3b4, XU 21 0x4000cca8, XU 28 0x4000d130; dispatcher `UvcVc_RequestDispatch` 0x4000f320 passes (bRequest, interface)). Nothing wrong there.
- **But the setup callback stalls every VC class request while `glIspReady` (0x40032f38) == 0** (0x40007400-0x4000740c: `ldr sb,[glIspReady]; cmp sb,#0; beq 0x40007438` → isHandled = 0 → EP0 STALL).
- `glIspReady` is cleared in the **USB suspend path** (app thread, `str sb,[r8]` at 0x400092a8) and only set again after the resume path re-starts the ISP firmware (`CyCx3_Isp_Camera_Firmware_Start` 0x400093f8, then 0x40009404). Also cleared during ISP re-download (0x40005c6c, 0x400128ac).
- **Windows does selectively suspend this camera** (read on this PC, registry only: `HKLM\…\Enum\USB\VID_0FD9&PID_0078\<serial>\Device Parameters` DeviceSelectiveSuspended = 1; the usbvideo interface has SelectiveSuspendEnabled = 1 from the camera's own MS OS ext. property 0x40014e60).
- Hypothesis (I, strong): when an app opens the camera, the device resumes from selective suspend, the CX3 restarts the ISP, and usbvideo's first GET_INFO/GET_DEF/… of PU/CT arrive in that window → STALL → usbvideo drops the controls (cached) → ERROR_NOT_FOUND. XU BASICSUPPORT works because the tool queries it later. Same mechanism explains Linux "Failed to query (GET_DEF) UVC control" after autosuspend.
- Decisive read-only tests (no camera write): (a) run `uvcprobe std` while ffmpeg is streaming (device cannot suspend) vs. idle; (b) USBPcap capture of uvcprobe start: look for STALLed class requests on EP0; (c) host-side: set the usbvideo interface's `SelectiveSuspendEnabled` = 0 in Device Parameters (PC registry, needs the user's OK, reversible) and re-plug.
- Firmware fixes, in order of preference: `vc_gate_noncur.json` — 0x4000740c `beq 0x40007438` → `beq 0x40013060`; cave at **0x40013060** (the zeroed Ed25519 slot of the build's embedded header copy at 0x40013024; only byte 0x40013051 = board type is ever read, V): `cmp sl,#0x81; cmpne sl,#1; beq 0x40007438; b 0x40007410` → only GET_CUR/SET_CUR still stall while the ISP is down. **Before using it**: check statically that no handler's 0x82-0x87 path calls an `CyCx3_Isp_*`/I2C function (spot-checked four, all table-only). Alternative/extra: `msos_nosuspend.json` (0x40014ea8 `01`→`00`); Windows reads MS OS descriptors once per VID/PID/bcdDevice (`ExtPropDescSemaphore` = 1), so combine with a bcdDevice change, and the old registry value must be removed host-side.

### 3.6 Other small items (not encoded)
- Disable the dangerous service commands in our own builds (defence in depth): XU 19 SET → stall (redirect XU dispatch entry), HID `D1 01`, `AA 01`, `C2`, `F3 01` → reply [2,4]. Easy branch patches in `CyCx3_HandleUVCExtensionHIDRequests` 0x40004698 (D1 at 0x4000543c).
- XU 16/HID BB/bcdDevice as a "mod version" marker (first test uses bcdDevice 0x0408 and BB minor 8).

---

## 4. Recovery analysis

### 4.1 What the boot chain must look like
- **CX3 boot ROM** (AN76405 Rev *L, 2021-12-10; CYUSB306X datasheet Rev *N): reads the SPI flash **only at offset 0** ("only one firmware image … no redundant image"); image = 'C','Y', bImageCTL (bit 0 = 0 executable; bits 5:4 SPI clock: 00 10 MHz, 01 20 MHz, 10 30 MHz → our 0x1C = executable, 20 MHz), bImageType **0xB0 = image with checksum** (32-bit sum of section data words; mismatch → no jump). On SPI error, bad signature or bad image type the ROM **falls back to USB boot as 04B4:00F3 (USB 2.0)**. CX3 PMODE options: F11 USB, F1F I2C→USB, 1FF I2C, **0F1 SPI with USB fallback**: on the CX3 every SPI boot mode has the USB fallback. Checksum-failure fallback is not documented (may just hang).
- **Flash 0x0-0x1FFFF = Elgato second stage** (never in update files, never read by the app). It must itself be a valid CY image (the ROM boots it), then (I) check marker **0x80503525** (LE `25 35 50 80`) at 0x20000, parse the CY image at 0x20100 (5 sections: I-TCM 0x100 + SRAM 0x40003000-0x40035CFF, entry 0x4001FB84), probably verify its checksum (FX3 SDK `boot_fw` style, `CyFx3BootJumpToProgramEntry`), and jump. It must run from memory the app image does not overwrite (SDK boot_fw runs from a small region and loads around itself).
- **What the app assumes at entry (V):** nothing from the loader — `CyFxMain` 0x400096a0 does a full `CyU3PDeviceInit`, caches, IO matrix, ThreadX start; USB/SPI/I2C/GPIO are initialised by the app; the app reads flash only at fixed places (0x3D0000, 0x3E0000, 0x3F0000/0x3FE000, 0x5B100, 0x5FD00, 0x60100-0x2634FF). So the app image is position-independent with respect to flash: **the same CY image placed at flash 0 would be booted directly by the ROM** (useful for recovery, 4.3).
- **After an update** the OTA flag 0x5FD00 is erased (0xFF), so the next boot re-downloads the ISP firmware from flash (seconds of extra boot time, normal).

### 4.2 What a bad app looks like
| Case | Cause | Expected device state |
|---|---|---|
| A. Marker/app erased | XU 19 SET, HID `AA 01`, `FB` without `FA`, power loss mid-update | ROM boots the loader (block 0 intact, so **no** 04B4:00F3); behaviour = Elgato loader's (unknown). XU 19 is named SERVICE_MODE ("Erasing SPI_APP_START_ADDR and rebooting"), i.e. Elgato meant it as an entry into a service/update personality of the loader (I, medium). Studio has no handler for any such device (host-software §1.5) |
| B. Valid CY, checksum ok, code crashes before USB | bad code patch in boot path | loader jumps, CX3 hangs: **no USB at all**. Only hardware paths (4.3 #3/#4) help. This is the case to avoid: first tests must not touch code that runs before USB/HID is up |
| C. Enumerates, video broken | bad descriptor/mode patch | HID still works (SS config or the USB 2 stub, whose HID is the update channel) → software reflash |
| D. Block 0 erased | HID `D1 01` (Studio debug "Set to Bootloader Mode") | ROM finds no 'CY' → **04B4:00F3** (fallback, since CX3 SPI boot always has it). That Elgato ships this command strongly suggests 00F3 is their factory deep-recovery mode (I) |
| E. CY checksum wrong | builder bug | loader probably rejects (→ A) or jumps (→ B). fw_patch.py always recomputes and re-verifies it |

### 4.3 Recovery paths, ranked
1. **Software, via the running (patched) app's own HID update** (`00 FB`, 0x2430 × `00 FF`+256 B, `00 FA`; host-software §1.3) — reflash stock 4.09 (sha256 `bf907aa4…`). Works whenever the app enumerates with HID (cases C, and the USB 2 stub). The `first_test` marker (BB = 4.8) also makes **Elgato Studio offer the official 4.09 as an update** → rollback with Elgato's own tool. Needs: our flasher (not written yet; must fix Studio's tail bug and wait ≥ 20 s after FB, which erases inside the setup callback).
2. **Elgato loader service mode** (case A): unknown until observed; read-only descriptor dump would show what it enumerates as.
3. **ROM USB fallback 04B4:00F3, forced non-destructively**: hold the SPI flash's SO/CS during power-up (Cam Link 4K precedent, Mike Walters 2020: "if it doesn't read a valid image it will drop into a USB bootloader"; bladeRF uses a jumper). Then **RAM-load the stock 4.09 CY image** (`cx3_image.img` = file 0x80..0x34F30) with fx3load/pyfwup/cyusb/download_fx3 (vendor request 0xA0): the stock app runs from RAM, enumerates as 0FD9:0078 with HID → path 1 reflashes the app region. No flash programmer needed, loader untouched. Needs the case opened and a WinUSB/libusb driver on 04B4:00F3 (driver install = user OK). Do not use Cypress Control Center's "SPI flash" programming: it writes a whole image from offset 0 (would destroy the loader).
4. **SPI clip + CH341A**: CX3 RESET# low tri-states its I/Os (datasheet); read the full flash (≥ 4 MB: loader, serial 0x3E0000, profile 0x3F0000), keep it, write back only what is needed. Check the chip marking and VCC first (1.8 V vs 3.3 V parts; cheap CH341A boards can put 5 V on data lines → level shifter / 3.3 V mod). The ISP shares the CX3 SPI bus behind GPIO 26 (select); with the CX3 in reset make sure the ISP is not selected (measure). In-circuit clipping can fail (HD60 S Rev.4 report: knocked a capacitor off).
5. **PMODE strap**: changing 0F1 → F11 (USB boot always) = path 3 permanently; BGA/resistor rework, last resort.

**Before the first flash, verify:** (a) the patched file passes `fw_patch.py` (old bytes, checksum, header/size/sections unchanged; done); (b) the patches only touch code/data used after USB/HID are up (true for `first_test`); (c) the flasher reproduces Studio's packet stream byte for byte (except the fixed tail) in a dry run against a file, and can also flash stock; (d) camera on a direct USB 3 port, AC power, Studio and camera apps closed; (e) ideally a full SPI dump via path 4 first (the only way to get a copy of the loader; strongly recommended before any code patch that runs at boot, optional for `first_test`).

---

## 5. Safe first test (needs the user's explicit OK before step 2)

**Change:** `tools/patches/first_test.json` → `work/patched/FW_Facecam_first_test.bin` (sha256 `f02eefb0dd2dc93c746aa320255f372f8f164c137e511d945e31df93e4c3dae2`): bcdDevice 0x0409 → 0x0408 (0x40014eec), HID BB minor 9 → 8 (0x40006284 `mov r2,#8`; `glFwVersion` 0x400331a8 is read only by HID BB 0x400054e0 and a debug print), XU 21 GET fix. No code that runs before USB enumeration changes; descriptor length unchanged.

Preconditions: user OK for the flash; camera 0FD9:0078 on a direct USB 3 port; AC power; Studio/Camera Hub/OBS closed; flasher written and dry-run verified; read-only baseline (`usb_desc.py`, `uvc_desc.py`, ffmpeg 1080p60 frame count).

Steps:
1. Baseline (read-only) as above.
2. Flash with our HID flasher: `00 FB` (ignore the control-transfer timeout; wait 20 s; GET_REPORT must give `[2,0]`), 0x2430 × `00 FF` + 256 B payload (file 0x80 onward, correct tail), `00 FA`. Device resets; first boot re-downloads the ISP firmware (OTA flag erased) → allow up to 60 s.
3. Check (read-only): enumerates 0FD9:0078 with bcdDevice **0x0408**; descriptors otherwise identical to baseline; ffmpeg 1080p60 = 60 fps. With OK: HID BB → 4.8; XU 21 GET_CUR = AE speed (needs WinUSB/Linux).
4. Rollback (user OK): reflash the stock file with the same tool, or accept Studio's offered 4.09 update. Expect bcdDevice 0x0409 again.

Abort/escalation: no device after 60 s → one power cycle; comes up as 0x0077 stub on USB 3 → HID still there → reflash stock; nothing at all → stop, recovery paths 3/4 (case B; should not be possible with this patch set).

Next tests after a clean round trip: `mode_540p120` (frame count at 120 fps with ffmpeg, then glass-to-glass with `tools/latency_flash.py`), then `vc_gate_noncur` + `msos_nosuspend` after the host-side test of 3.5, then `xu28_setfix`/`xu16_expose`/`usb2_noflash`, then the experimental 720p120.

## 6. Patch builder
`tools/fw_patch.py` (see its docstring): `python -I tools/fw_patch.py fw/4.09/FW_Facecam_Base_4.09.bin tools/patches/<spec>.json` → `work/patched/FW_Facecam_<name>.bin` + `.txt` report. Spec addresses: `addr` (CX3 RAM), `file` or `flash`; `old` must match; `arm: true` prints old/new disassembly. Refuses header/ISP-blob/CY-header patches unless `--allow-header`/`--allow-isp`, overlapping patches and old-byte mismatches; recomputes the CY checksum; keeps the Elgato header (signature stale, unchecked); re-parses with `fw_parse.py`. `--selftest`: no-op gives a byte-identical file; every spec in `tools/patches/` applies and reverts to the stock file; mismatch is refused (all pass, 2026-12-16).
