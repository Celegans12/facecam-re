# What we know about the Elgato Facecam

Every result of the project, one subsystem at a time; each bullet links to its evidence. Firmware 4.09. Bullets marked
**(verified on camera)** or **(measured)** were observed on our unit with read-only queries; everything else was read in
code or data. Nothing has been written to the camera. Safety rules: [SAFETY.md](SAFETY.md); terms: [GLOSSARY.md](GLOSSARY.md).

**Contents:** [Identity](#identity) · [Hardware](#hardware) · [Firmware file](#firmware-file) · [CX3 application](#cx3-application) ·
[ISP firmware](#isp-firmware) · [USB, UVC and HID](#usb-uvc-and-hid) · [Host software](#host-software) · [Latency](#latency) · [Mods](#mods) · [Open questions](#open-questions)

---

## Identity
- Original Facecam (MK.I, model 10WAA9901, codename "Penna"), USB `0FD9:0078`, bcdDevice 0x0409 = firmware 4.09, the latest **(verified on camera)** ([device](wiki/device.md)).
- On a USB 2 link it enumerates as `0FD9:0077` "USB3-REQUIRED-FOR-FACECAM": a stub UVC tree plus vendor HID. Elgato's device list calls it a placeholder "only to show that USB 3 is required"; it is built into the normal firmware, not a bootloader **(verified on camera)** ([device](wiki/device.md), [firmware](wiki/firmware.md)).
- PID table of the Facecam family: Pro 0x0079, Neo 0x0081, 4K 0x0092/0x0091, MK.2 0x0094/0x0093, MK.2 Rev.2 0x00D7/0x00D6 ([prior-work](wiki/prior-work.md)).

## Hardware
- **USB controller: Cypress CX3** (Elgato Studio's `CX3_FW_DOWNLOAD_*` strings; "CY" boot image; ThreadX ARM9 = FX3 SDK) ([hardware](wiki/hardware.md)).
- **ISP: Fujitsu Milbeaut family**, ARM946E-S core, big-endian BE-32, mostly Thumb; build 2022-07-14 (4.06: 2022-02-15). Exact part not identifiable from the code ([isp-firmware](re/reports/isp-firmware.md)).
- **Sensor: Sony IMX462** (2 MP STARVIS): 4 lanes RAW10 ~891 Mbps/lane, HMAX 1100, VMAX 4500/2250/1125 = 30/60/120 fps, readout ≈ 8.1 ms in every mode (est.). IMX334 and a third sensor driver are compiled in but dead ([isp-firmware](re/reports/isp-firmware.md)).
- CX3 ↔ ISP: I2C 0x1F at 400 kHz (Fujitsu category/byte registers), interrupt GPIO 44, reset via CSI XRES, SPI at 20 MHz shared with the flash (GPIO 26 selects); MIPI CSI-2 4 lanes into a 16/24-bit GPIF ([cx3-firmware](re/reports/cx3-firmware.md)).
- USB-C orientation mux driven by the CX3 ("MUX_SEL"); onboard SPI flash holds both firmwares and the settings.

## Firmware file
- Delivered only through Elgato's apps; URL from the update feed: `edge.elgato.com/egc/es_content/assets/Facecam/firmware/FW_Facecam_Base_4.09.bin` (2,371,712 B, MD5 = ETag) ([firmware](wiki/firmware.md)).
- Layout: 0x80 Elgato container header → CX3 "CY" boot image (216,752 B, unencrypted, checksum OK, entry 0x4001FB84) → 0xFF pad → ISP firmware at file 0x40080 (~2 MB) → zero pad ([firmware-image](wiki/firmware-image.md)).
- Container: magic 0x00CE, header v1, board 203, version 4.9.0 build 100, payload 0x243000 at 0x80, **Ed25519 signature, key slot 3**, over SHA-512(header[0:64] ‖ payload) (format from Elgato Key Light RE) ([firmware-image](wiki/firmware-image.md)).

## CX3 application
- Decompiled in Ghidra: **578 functions, 577 named** (312 FX3 SDK 1.3.4, 90 ThreadX, 7 libc, 169 app), every app function described; one app thread; the main loop polls without sleeping; no hardware watchdog ([cx3-firmware](re/reports/cx3-firmware.md), [coverage](wiki/coverage.md)).
- Boot: releases ISP/sensor reset, loads the 16 KB ISP micro boot from flash 0x60100, then the 2 MB ISP firmware over SPI.
- Settings in flash: user profile, transfer mode (iso/bulk), codec, AE priority/speed, LED behaviour, manufacturer data.
- **Firmware update over HID** (SET_REPORT, interface 2): `0xFB` erase 64 KB blocks 0x20000-0x26FFFF; `0xFF` write 256 B at 0x20100 + n·0x100 (first 2 bytes held back); `0xFA` write marker 0x80503525 at 0x20000 + held bytes, then reset ([cx3-code](wiki/cx3-code.md)).
- **No signature check on the camera**: the header stays on the host and no SHA-512/SHA-256/Ed25519 constants exist in CX3 or ISP code ([firmware-image](wiki/firmware-image.md)).
- Flash map: 0x00000-0x1FFFF Elgato loader (not in any update, unreadable over USB) · 0x20000 app marker · 0x20100 CX3 app · 0x5FD00 ISP reload flag · 0x60100 ISP micro boot · 0x64100-0x2634FF ISP firmware · 0x3B000 (F3 target) · 0x3D0000 USB 2 retry flag · 0x3E0000 manufacturer data/serial · 0x3F0000 user profile, 0x3FE000 settings ([cx3-firmware](re/reports/cx3-firmware.md)).
- **12 flash-writing paths**, 9 host-triggered (HID `FB/FF/FA`, `D1` erases the loader's first 64 KB, `AA`, `C2`, `F3`, `B1/B3/B5/B7/B8/BD`, XU 19 SET) and 3 automatic (settings repair and profile migration at boot, ISP flag after an update); plus a self-write at 0x3D0000 on every USB 2 enumeration ([hid-commands](re/reports/hid-commands.md)).
- No command reads flash or CX3 memory at a chosen address; only fixed reads (`B2` profile, `C1` serial) and `DD` (any ISP register).
- Stills: the CX3 always asks the ISP for size code 0x28 (1080p) whatever still size the host picks, though it advertises 4K/12 MP stills; a still blocks EP0 up to ~3 s.

## ISP firmware
- Three parts: 16 KB micro boot (runs at 0x01000100, 251 functions), main firmware at 0x27C00000 (1,590 real functions after cleanup, 97.3 % of instructions in functions, 1 decompile failure; entry 0x27C00040), 150-entry output-mode table ([isp-firmware](re/reports/isp-firmware.md)).
- **The ISP has its own 2 MB SPI flash** (SGTY header @0, firmware 0x1000-0x1FEFFF, GNSO config @0x1FF000); the micro boot can only write that flash, never the CX3's. The CX3 pushes a new image only when the 0x5FD00 flag is set (after a CX3 update) or versions differ; a failed reload repairs itself from the CX3's copy on the next boot (inferred).
- **Frame-buffered pipeline:** sensor RAW into two DRAM buffers, one processing pass into two Y/C buffer pairs, MIPI output reads the finished frame. Estimated ISP delay: 20-30 ms UYVY 60p, 17-33 ms MJPEG 60p, 15-24 ms UYVY 120p. The mode-table 4/2/1 field is the MIPI lane count.
- **OS:** a small custom kernel, not µITRON: 7 tasks (0 host commands, 1 system/stream, 2-3 AF idle, 4 relay, 5 AE, 6 AWB + colour matrix), one 32-entry message box each, GIC-style interrupts. An unused second-core program sits at 0x27D00000. 470 of 1,581 functions named (29.7 %) ([isp-firmware](re/reports/isp-firmware.md) Round 3).
- **AE:** target 03.02 = 18 % grey (0.18 × 65536 = 11796 = XU 27; the live 11568 = 17.65 %, i.e. settled); second-order smoothing in dB, speed setting scales the gain; flicker rounds to 10 / 8.33 ms; sensor gain to 42 dB, then digital gain. At 60 fps exposure is capped at 1/60 s (live shutter 16.65 ms). **Measured: in low light every 30 fps mode drops to ≈ 15 fps** (variable frame rate), so the static claim that the cap also applies at 30 fps was wrong ([latency](wiki/latency.md)).
- **AWB:** white-region search (not grey-world), outputs WB gains + a 3×3 colour matrix; ISP range 2600-12500 K (2800 K floor is host-side).
- **Latency:** AE/AWB are off the video path (new exposure lands on frame N+2 with matched digital-gain delay); MJPEG encodes only after the whole frame is in DRAM, and an oversized frame is re-encoded at 0.9× quality (one extra encode).
- **Second ARM946E-S core** (program at 0x27D00000, 248 functions): a phase-detection autofocus library from the reference design, never started on the Facecam (its sender has no callers; IMX462 has no PDAF pixels). Also dead: an InvenSense ICM-20948 gyro driver with its 14 KB firmware, ~11 other sensor drivers ([isp-firmware](re/reports/isp-firmware.md) Round 4).
- **Colour/YC block 0x60020000:** WB gains → AWB CCM → colour conversion / per-hue matrices → 512-point gamma and tone curve → saturation → sharpening. Sharpness 0-4 = gain ×0/0.5/1/2/4; contrast = tone-curve slope 874-1174/1024; contrast/saturation/sharpness are copied only at stream start (static, live check pending). Lens-distortion correction pair at 0x60110000/0x60120000; scaler/crop at 0x6002C000.
- **Stills:** the CX3's still request (size code 0x28, format 0) yields an uncompressed 1920×1080 UYVY frame; the 4128×3096 / 5256×3936 entries are reference-kit leftovers. Per-unit calibration slot ("360D" @0x27DC0000) is empty: default tuning tables. ISP functions named: 738 / 1,581 (46.7 %); micro boot 245 / 245 named, its flash/boot register protocol matches Intel's public M10MO driver in all 19 defines. Second core is released by clearing bit 24 of 0x90000120 (trampoline at 0x01000000). XU 18 noise reduction lands in ISP 02.0C → pass context, never read afterwards: probably a dead setting (live A/B pending).
- Chip: Fujitsu M-series camera ISP (boot interface identical to the public M10MO/M9MO drivers); **Socionext MBG967 ("M-12MO")**: every image-tuning table header carries "M12Mo" (Round 4), on top of the CX3 + MBG967 reference-kit match.
- 120 fps recipe: 00.0B=1 · 01.01=0x69 (540p) or 0x66/0x65 (720p) · 01.07=3 (UYVY) · 01.08=3 · 03.0A=4 · 00.0B=2; no 120 fps MJPEG entry. Corrections: 0B.01 = still size code, 01.08 = MIPI clock select.
- Host protocol over I2C: command 1/2 = category register read/write (16 categories + 0x10/0x11), **commands 3-8 = arbitrary memory read/write** (the CX3 only uses fixed addresses).
- Output-mode table covers every size code the CX3 sends (540p/720p/1080p × 30/60, UYVY and MJPEG) **plus 960×540 and 1280×720 at 120 fps**, never requested by the CX3; still modes to 5256×3936.
- JPEG: standard tables with quality scaling, ×0.9 back-off when a frame is too large. Stream start costs ≥ 200 ms of fixed waits.

## USB, UVC and HID
- UVC 1.10, 48 MHz clock; IT 1 → PU 2 → XU 3 `{a8e5782b-36e6-4fa1-87f8-83e32b323124}` → OT 4 **(verified on camera)** ([device](wiki/device.md)).
- CT: AE mode, exposure, zoom. PU: brightness (= ISO in manual), contrast, saturation, sharpness, WB temperature (+auto), power-line frequency. Live while streaming: brightness 128, contrast 5, saturation 32, sharpness 2, WB 5000 K auto, zoom 1, exposure −6 auto **(verified on camera)**.
- XU selectors 8 metering, 18 NR, **19 SERVICE_MODE (SET erases the app marker and resets)**, 20 shutter (50 µs), 21 AE speed, 25 AE lock, 26/27 AE current/target, 28 PLF flag; hidden 16 = version; 22-24 unhandled. Live ranges and values match the code; shutter 16.65 ms; **XU 21 returns the saturation value (firmware bug, verified on camera)** ([protocol](wiki/protocol.md), [device](wiki/device.md)).
- Formats: UYVY and MJPEG, 1920×1080 / 1280×720 / 960×540 at 60 or 30 fps; stills up to 3840×2160 UYVY and 4128×3096 MJPEG (upscaled) **(verified on camera)**.
- Iso alt setting: 1024 B × burst 15 × mult 3 per 125 µs. Vendor HID: 1024-byte reports, IN EP 0x89 **(verified on camera)**.
- On Windows the controls fail while the camera is idle and work while it streams **(verified on camera)**: the CX3 stalls control requests until its ISP has restarted after USB selective suspend.

## Host software
- Elgato Studio 2.1.0.3791 (MSIX, signed by Corsair): device list `ElgatoDeviceCapabilities.json`, update feed `gc-updates.elgato.com`, update code in `EGAVDeviceSupport.dll` ([firmware](wiki/firmware.md)).
- **Nobody verifies the Ed25519 signature**: Studio checks size 2.2-2.8 MB, "Elgato Firmware" and `C` *or* `Y` at 0x80; no SHA-512/Ed25519 code in any Elgato binary; the slot-3 key is nowhere ([host-software](re/reports/host-software.md)).
- Update: `00 FB`, 20 s wait, 0x2430 × (`00 FF` + 256 B from file 0x80), `00 FA`, 1 s; no read-back; the last packet is built from the wrong offset (0x80 tail bytes lost).
- Version read: HID `BB` (CX3) and `CC` (ISP). Studio has no recovery path for a camera that does not re-enumerate as 0x0078.
- **Camera Hub 1.2.2** (older app): same checks (incl. the OR bug), no signature code, no key in any shipped binary (brute-force key scan of every 32-byte window: none verifies 4.06 or 4.09), same update sequence and last-packet bug; Ctrl+click on "Update Firmware" flashes any file; reads `BB`/`CC`/`C1`/`B2` at connect; `D1` bootloader mode and XU 19 present but unreachable; no Cypress ROM-loader recovery ([camerahub](re/reports/camerahub.md)).
- Older firmware 4.06 (Camera Hub 1.2.2): same layout, no loader; 4.06→4.09 = codec/AE-speed persistence + PLF handling ([firmware](wiki/firmware.md)).

## Latency
- 1080p60 UYVY delivers 59.5-60.0 fps over iso (occasional 2-frame gaps), every other 60 fps mode 59.98-59.99 fps, and **every 30 fps mode only ≈ 15 fps in low light** **(measured)**; first frame ~150 ms after open. CX3 adds < 1 ms (4 DMA buffers, no frame store); UVC PTS/SCR always zero; a short frame triggers a ≥ 110 ms DMA reset. ISP buffering and glass-to-glass: in progress ([latency](wiki/latency.md)).

## Mods
- Designs and an offline patch builder (`tools/fw_patch.py`, selftest passes) with 11 verified patch specs: 540p120 (15 bytes), experimental 720p120, faster DMA-reset recovery, PTS flag fix, XU 21/28 bug fixes, XU 16 exposure, no USB 2 self-flash, control gate and selective-suspend fixes, plus a 3-change first test (version 4.8 + XU 21 fix) ([mods](wiki/mods.md), [mod-design](re/reports/mod-design.md)). **Nothing flashed.**
- Recovery ranking: stock reflash through the HID path → Elgato loader (unknown) → force CX3 ROM USB boot (04B4:00F3) and RAM-load the stock app → SPI clip + CH341A (also the only way to dump the loader).

## Open questions
- The loader at flash 0-0x1FFFF: needs an SPI clip dump (also gives a full backup before any write).
- Glass-to-glass latency: tool ready, needs the camera aimed at the monitor.
- Hardware: flash part, boot straps, UART pad (needs the board).
