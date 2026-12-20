> **Correction 2026-12-16 (CX3 study):** the camera erases 0x20000-0x26FFFF (blocks 2..0x26), not to 0x25FFFF, so the 0x3100-byte tail is written into erased flash. Only the last-packet off-by-0x80 bug stands.

# Elgato Studio 2.1.0.3791 vs. the original Facecam (0FD9:0078 "Penna")

Offline static analysis, 2026-12-16. Nothing was run (no Elgato binary, no USB traffic).
Inputs: `dl/elgato-studio-2.1.0.3791/msix/` (EGAVDeviceSupport.dll x64 native, managed `Elgato.*.dll` decompiled with ilspycmd 9 into `work/host/il/`), `fw/4.09/FW_Facecam_Base_4.09.bin`, our CX3 decompile (`work/decomp/`).
Ghidra 12.2 project `work/ghidra_host/egav`; scripts `re/ghidra/HostSeedDecompile.java` (string-seeded) and `re/ghidra/HostDecompAddrs.java` (address list/ranges + string regex file + caller list). Decompiled C in `work/host/decomp*` (not in git).
Addresses below are Ghidra VAs (image base 0x180000000). File offsets of strings are VA − 0x180001000.

Legend: **[V]** verified in code (decompiled and, where noted, checked in the disassembly); **[I]** inferred.

## 0. Two Facecam code paths in EGAVDeviceSupport.dll

| Layer | Class | Role |
|---|---|---|
| Studio camera framework | `CameraDeviceFacecam` (code 0x1802f0000-0x1802f8000) | Live controls shown in Studio: properties, LED, transfer mode, live ISO/shutter/WB, defaults. Own HID helper `SendHIDCommand` @ **0x1802f5f70** |
| Legacy EGAVDS support | `CFacecamSupport` / `CFacecamFWSupport` / `CFacecamSupportWindows` (0x1803b0000-0x1803c8000) | **Firmware update** (`CFacecamFWSupport::DoFirmwareUpdate` @ **0x1803b24e0**), version read, HID tag name table, extra commands (bootloader, colour bar, video modes, exposure priority, profile clear) |

[V] All `CFacecamSupport` **XU** getters/setters (selectors 8, 0x12-0x19, incl. `SetServiceMode` @ 0x1803badb0) have **no code or vtable references** (only their .pdata entry, Ghidra xrefs, `decomp5/callers.txt`). In Studio 2.1 they are dead code. Their HID methods are in the vtables (0x1806d2bb0.., 0x1806d4a98..).

## 1. Firmware update

### 1.1 File checks (what the host verifies)
`CFacecamFWSupport::FirmwareFileSafetyCheck` @ **0x1803b3000** [V]:
1. size must be in **[2,200,000 .. 2,800,000]** bytes (`600000 < size-2200000` → error "Firmware size not valid"). Ours: 2,371,712 → OK.
2. `file[4 .. 4+15]` must equal `"Elgato Firmware"` (the ID text of the Elgato header).
3. `file[0x80]=='C' || file[0x81]=='Y'` ("CY" CX3 boot image). Note the **OR**: one matching byte is enough (bug).

That is all. **No Ed25519/SHA-512 check anywhere in Studio** [V]:
- EGAVDeviceSupport.dll imports only CryptoAPI MD5 (`EplCrypto_MD5`), no BCrypt; it contains no SHA-512 IV/round constants and no Ed25519 constants (`d`, base point, `L`, ref10/donna limbs). Same for Elgato.MFComponents.dll, Elgato.Studio*.dll, Elgato.BaseClasses*.dll (script `work/host/scripts/consts.py`). The only hits are in EventTracking.dll (bundled OpenSSL for telemetry TLS) and RTK_IO_x64.dll (Realtek), both unrelated.
- Managed code: `DeviceUpdateManager.IsFileUsableAsync` checks **SHA-256 only if the manifest entry has a `sha256`** (`Elgato.BaseClasses.Core.DeviceUpdate/DeviceUpdateManager.cs`). `FirmwareDetails` has no sha256 field at all, and the live manifest's Facecam entry has none (only EDID assets do). So the firmware file is protected only by HTTPS to edge.elgato.com.
- No board-type, version or slot check of the header; no downgrade check in `CFacecamFWSupport` (the generic `CElgatoWebcamFWSupport` for newer models has one, string "Firmware downgrade to this version not allowed").

So neither the host (Studio) nor the camera (wiki/cx3-code.md) verifies the slot-3 signature. Its key is not in Studio; it must live elsewhere (Elgato's build or update server), or nothing checks it.

Offline signature test: `tools/fw_sigcheck.py` (pure-Python RFC 8032 verify with self-test). The only public Elgato key is the Key Light **slot-2** key `cce130fd…7c6b21e8` (schlarpc/elgato-key-light-mini-firmware-re `tools/elgato_fw.py`, 2026-08). Result on FW_Facecam_Base_4.09.bin: **does not verify** with SHA-512(hdr[0:64]‖payload) or with the raw message [V], as expected for slot 3. An Ed25519 public key cannot be recovered from one signature, so **the slot-3 key stays unknown**.

### 1.2 HID transport [V]
- `EGAVHID::WriteHID` @ 0x18034f660: allocates `OutputReportByteLength` bytes, zero-fills, `[0]=reportID` (always 0 for Facecam), copies the caller's vector to `[1..]`, then **`HidD_SetOutputReport`** (control SET_REPORT/Output on EP0). The Facecam has no report IDs and 1024-byte reports, so every packet is 1 + 1024 bytes and the wire data is the caller's vector, zero-padded to 1024.
- `EGAVHID::ReadHID` @ 0x18034ec20: `HidD_GetInputReport` (GET_REPORT/Input).
- Vtable `EGAVHID` @ 0x1806ce260: +0x18 ReadHID, +0x20 WriteHID, +0x28 SetFeature. `EGAVUVC` @ 0x1806ce448: +0x18 WriteUVC, +0x20 ReadUVC.

### 1.3 Exact update sequence (`CFacecamFWSupport::DoFirmwareUpdate` @ 0x1803b24e0, checked in the disassembly)
| Step | Host does | Wire data (1024 B, rest zero) |
|---|---|---|
| 0 | `vtbl+0x10(fwType)` gate (capability check, [I]), then the safety check above | – |
| 1 | WriteHID `{00 FB}` "CX3_FW_DOWNLOAD_START" | `00 FB` |
| 2 | **Fixed wait 40 × 500 ms = 20 s** (progress 0→40 %), no status poll | – |
| 3 | For each 256-byte chunk of the payload (file from **offset 0x80**): WriteHID `{00 FF <256 data>}` "CX3_FW_DOWNLOADING" | `00 FF d0..d255` |
| 4 | Remainder packet (see bug below) | `00 FF …` |
| 5 | WriteHID `{00 FA}` "CX3_FW_DOWNLOAD_END" | `00 FA` |
| 6 | 10 × 100 ms = 1 s, progress 100 % | – |

- **No GET_REPORT / ReadHID at all during the update** (4 WriteHID call sites only: 0x1803b26c4, 0x1803b2889, 0x1803b2929, 0x1803b29f5). Pacing comes only from the synchronous control transfers. Write errors are merged into the result but **do not stop the loop**.
- The 0x80-byte Elgato header is never sent (matches the CX3 side: data lands at flash 0x20100+n·0x100).
- **Packet count for 4.09:** payload 0x243000 B → 0x242F full packets (0x242F00 B) + 1 remainder packet = **0x2430 (9264) packets**; the device writes them to flash 0x20100 … **0x2631FF**.
- **Host bug in the remainder packet [V, disassembly 0x1803b28e0-0x1803b290c]:** `memset(buf+2,0,0x100); memcpy(buf+2, file + sent, (payloadLen - sent) - 0x80)` with `file` = start of the file (header not skipped) and the length reduced by 0x80. For 4.09 it copies **file[0x242F00..0x242F80) (all 0xFF) + 0x80 zero bytes** instead of the real last 256 payload bytes (`FF…FF C2 F2`, the last 2 bytes look like a checksum; not a plain byte/word sum or CRC-16 of the ISP blob, tested). If `payloadLen - sent < 0x80` the 32-bit length wraps (crash); `payloadLen` mod 256 = 0 for 4.09, so remaining = 0x100.
- **Erase/write mismatch [V host + V device decompile, consequence I]:** 0xFB erases only 0x20000-0x25FFFF (wiki/cx3-code.md), but the host streams 0x3100 more bytes, landing at **0x260000-0x2630FF unerased**. NOR programming can only clear bits, so that region ends up `old AND new`. The 4.09 payload there is not padding: it holds the tail of the ISP blob (from file 0x240081 on; looks like sensor mode tables). The flash contents after an official update therefore depend on what was there before (same version → identical; different version → possibly corrupted tail). Whether the ISP loader reads past 0x260000 is not yet known. Any custom flasher should erase 0x260000-0x26FFFF too (block 0x26) and send the correct tail.

### 1.4 Generic path (other Elgato webcams, not used for Facecam)
`CElgatoWebcamFWSupport::DoFirmwareUpdateWithHID` @ 0x1803a9f10 (Facecam MK.2/4K/Neo "Elgato firmware update spec"): report ID 1, `01 FB` "set device in update mode", 0x3FF-byte packets with 0x3FB data bytes (`[1]=FF [2]=FB …`), `01 FA` end, 200/500 ms waits. `DoFirmwareUpdateWithXU` / `…WithLegacyXU` stream over UVC XU with "FW Update %02d%%" progress. **Facecam Pro** (`CFacecamProFWSupport::DoFirmwareUpdate` @ 0x1803be0f0): writes its XU selector **1** ("SetServiceMode", 8-byte value printed as `%016x`) to switch the camera from UVC into an HID update personality, waits 1 s, opens HID, streams, sends `HID_FW_UPDATE_COMMAND::EndOfData`; if `GetServiceMode()` returns 0 "FW version or size wrong, device stays in UVC mode". The original Facecam does **not** use any of these.

### 1.5 Version read, bootloader/recovery
- **Version [V]:** `CFacecamFWSupport::UpdateDeviceInfo` @ 0x1803bbc90 sends HID `BB` (33-byte vector, read with `ReadHIDWithRetries`, timeout 250,000 µs), then `CC` (ISP version). `CameraDeviceFacecam` FUN_1802f4100: `BB` reply bytes [3],[4] = CX3 major, minor (host index; = device reply [2],[3]); then FUN_1802f42e0: `CC` reply [3],[4] (+ string from byte 0x11). The manifest/JSON version 1033 = 0x0409 with versionFormat 3 = major.minor. **No XU firmware-version read** is used by Studio for the Facecam (the CX3 XU handler has one, unused by the host).
- Manufacturer/product/serial strings: `HidD_Get*String` in `CFacecamSupportWindows::UpdateDeviceInfo` @ 0x1803c7770.
- **No bootloader or recovery detection [V]:** ElgatoDeviceCapabilities.json has no Cypress (VID 0x04B4/1204) or Facecam bootloader entry; no 04B4/00F3/DFU strings; managed code has no bootloader handling. Studio cannot rescue a Facecam that does not come up as 0x0078. The `0x0077` entry is only the USB 2 placeholder.
- `FirmwareUpdateCamera::ExecuteFirmwareUpdate` @ 0x1803117b0 waits for the device to disconnect and come back (timeouts table @ 0x1806c1980 = 600000, 5000, 120000, 5000 ms, meaning per field [I]); manifest `updateDurationSec` 120.

### 1.6 Dangerous "bootloader" commands (new) [V both sides]
| Tag | Host | CX3 handler (FUN_40004698, disassembly 0x4000543c-0x400054a0) |
|---|---|---|
| **D1** `CX3_FLASH_ERASE_BOOTLOADER` | `SetToBootloaderMode`: `CameraDeviceFacecam` FUN_1802f4980 and `CFacecamSupport::SetToBootloaderMode` @ 0x1803bafe0 send `D1 01`, then `D1 02` | `01`: **64 KB block erase (0xD8) of SPI block 0 = 0x000000-0x00FFFF** (r1=0, r3=0); `02`: wait, reply, `CyU3PCx3DeviceReset` |
| **AA** `CX3_FLASH_ERASE` | named only | `01`: erase 64 KB block 2 (0x20000-0x2FFFF: app marker + start of app); `02`: reset |

`D1 01` wipes the start of the flash the CX3 BootROM boots from, so the camera would come back as the bare Cypress ROM loader (04B4:00F3, [I]) and Studio cannot handle that. The debug UI string "(Cmd) Set to Bootloader Mode" (0x1806a98a0) is a property in a developer panel. **D1 and AA are on the never-send list in SAFETY.md.**

## 2. Controls

### 2.1 HID command format [V]
Host → device (WriteHID vector, report ID 0): `[0]=00 [1]=tag [2..]=args`. Device → host (GET_REPORT, host buffer incl. report-ID byte): `[0]=00? [1]=len [2]=status [3..]=data`; device writes `[0]=len,[1]=status,[2..]` (FUN_40004698).
`CameraDeviceFacecam::SendHIDCommand` @ 0x1802f5f70: write, sleep `delay` ms (200 for most, 20 for DD), then up to **5 reads (10 for B3)**; `status==0x0C` → "pending", sleep 30 ms and read again; `status==0` OK; other → fail; reply shorter than expected → fail ("Response for HID Command %d too short").

Tag → name, expected reply length: map built in FUN_1803b0210 [V]:

| Tag | Name | Reply | Host use (args) | CX3 behaviour |
|---|---|---|---|---|
| A1 | LED_CONTROL | 2 | `A1 idx on 00 00`, idx 3 = idle LED, 4 = streaming LED, on = FF/00 | LED table in RAM (idx ≤ 6) |
| A2 | READ_LED_STATUS | 5 | `A2 idx` → [3]==FF means on | |
| AA | CX3_FLASH_ERASE | 2 | not sent | erase block 2 / reset |
| B1 | USER_PROFILE_SET | 2 | not sent by CameraDeviceFacecam | profile with magic "elFc\0\x02" |
| B2 | USER_PROFILE_LOAD | 0x0F | legacy only | reads flash **0x3F0000** (0x78 B) |
| B3 | USER_PROFILE_SAVE_DEFAULTS | 2 | `B3` (FUN_1802f5b90) | writes current settings to flash (FUN_40003054) |
| B4 | USER_PROFILE_LOAD_DEFAULTS | 2 | `B4` right after B3 | loads from 0x3F0000 |
| B5 | USER_PROFILE_CLEAR | 2 | `CFacecamSupport::ClearProfile` | "Erasing user profile sector" (block 0x3F) |
| (B6) | – | – | **not in host map** | UVC command LOCK(1)/UNLOCK(0)/status(2) |
| B7 | TRANSFER_MODE | 4 | `B7 02` get → [4]; `B7 01` = **bulk**, `B7 00` = **iso** | stores to flash, re-enumerates ("Set transfer mode to bulk/iso") |
| B8 | EXPOSURE_PRIORITY_SET | 2 | legacy `B8 01 + 8 bytes` (each 0/1) | |
| B9 | EXPOSURE_PRIORITY_GET | 0x0B | legacy | |
| BA | GET_MAX_PROFILES | 3 | legacy | returns 1 |
| BB | CX3_GET_FW_VERSION | 7 | `BB` | 5 version bytes |
| BC/BD | GET_CODEC / SET_CODEC | 0x0B / 2 | legacy Get/SetVideoModes | BD writes flash |
| C2 | MANUFACTURER_DATA_WRITE | 2 | not sent | magic "FW", flash **0x3E0000** |
| C3 | DMA_COMMIT_BUFFER_STATUS | 10 | debug "(Cmd) Dump DMA Buffer State" | |
| C4 | CAMERA_CURRENT_STATUS | 5, or **16 if CX3 fw ≥ 3.52** | `C4` (FUN_1802f12a0) | 16-byte status |
| 00 | CAMERA_CURRENT_STATUS (alias) | 0x10 | – | |
| CC | ISP_GET_FW_VERSION | 0x20 | `CC` | |
| D1 | CX3_FLASH_ERASE_BOOTLOADER | 2 | `D1 01`, `D1 02` | **erase flash 0-0xFFFF**, reset |
| DD | ISP_REG_READ | 3 | `DD page reg` one byte per call, 16-bit = two calls (reg, reg+1, high byte first) | |
| EE | ISP_REG_WRITE | 1 | not sent by CameraDeviceFacecam | |
| F1/F2 | ISP/SENSOR_DISPLAY_COLOUR_BAR | 2 | `CFacecamSupport::SetColorBar`: `F1`/`F2` chosen by arg, + on/off | |
| FB/FF/FA | CX3_FW_DOWNLOAD_START / data / END | 2 | update only (1.3) | erase / write / commit + reset |
| C1, F3-F5, B6 | – | – | not in host map | device-side only (C1 reads 0x3E0000 manufacturer data) |

### 2.2 UVC Extension Unit (unit 3; host "unit type" 0x01060000) [V]
Selectors named in `CFacecamSupport` (log strings `XU_SELECTOR::*`):

| Sel | Name (host) | Size | Notes |
|---|---|---|---|
| 8 | EXPOSURE_METERING | 1 | **live** (CameraDeviceFacecam FUN_1802f6710, property 0x34 "AE Metering"; 1 centre-weighted, 2 average; "manual exposure" string) |
| 0x12 (18) | NOISE_REDUCTION | 1 | dead code in Studio |
| **0x13 (19)** | **SERVICE_MODE** | 1 | write only, `SetServiceMode` @ 0x1803badb0 **unreferenced**. Facecam Pro's analogue (its sel 1) switches the camera into HID update mode [I] → keep "never write" |
| 0x14 (20) | EXPOSURE_TIME | 4 | **live**, unit 50 µs (Pro: 100 µs); property 0x35 "Exposure Time (XU)" 500-100000 µs step 50 (FUN_1802f2c80/FUN_1802f7280) |
| 0x15 (21) | AUTO_EXPOSURE_SPEED | 2 | "%" ; dead code |
| 0x16 (22) | (GetShutterSpeed) | 2 | read, dead code |
| 0x17 (23) | (GetISO) | 2 | read, dead code |
| 0x18 (24) | (GetWhiteBalanceColorTemperature) | 2 | read, dead code |
| 0x19 (25) | AUTO_EXPOSURE_LOCK | 1 | dead code |

Selectors 21 and 25 are now named (AE speed, AE lock). 26-28 do not appear in the host. Studio never writes 19.

### 2.3 Other Studio properties for the Facecam [V]
- **Live readouts via ISP registers (HID DD)**, not XU: ISO (Live, 0x66) = `DD 03 0E/0F` → `ISO ≈ 100·e^(raw/200)` (constants 2.0, 200, 4.0, 3.125 in FUN_1802f1040; exact formula [I]); Exposure Time (Live, 0x67) = `DD 03 10/11` ×50 µs; White Balance (Live, 0x69) = `DD 06 06/07` (Kelvin). Matches obtura's captures.
- **Virtual ISO (0x49)** and **EV compensation (0x43, −30..+30)** both go through the UVC standard property id 0x14 (Brightness, 0-255): ISO table @ 0x1806ac208 maps brightness 0→100 … 255→6400; EV = round((b−128)/4.25) clamped ±30 (FUN_1802f0da0); EV only while auto-exposure is on (`SetVirtualEVCompensationValue` @ 0x1802f6ed0). `HandleAutoExposureModeTransition` @ 0x1802f3130 saves/restores these.
- **LED Mode (0x48):** 0 = off (`A1 04 00`, `A1 03 00`), 1 = on while streaming (`A1 04 FF`, `A1 03 00`), 2 = always on (`A1 04 FF`, `A1 03 FF`) (FUN_1802f09e0); read back with `A2 03`/`A2 04` (`GetLEDModeVirtualProperty` @ 0x1802f1910). Legacy `CFacecamSupport::SetLEDBlinking` uses `A1` with a blink interval (UI 1000/2000 ms).
- **USB Transfer Mode (0x3F):** property 0 = bulk (`B7 01`), 1 = isochronous (`B7 00`); get = `B7 02` (FUN_1802f2140/FUN_1802f6b00). Only offered when FUN_1802f7440 says the device supports it (version gate [I]).
- **Reset/defaults:** FUN_1802f4e90 sets brightness 0x80, EV 0, then FUN_1802f5b90 = `B3` (save defaults, 10 read retries) + `B4` (load defaults).
- `GetSupportedProperties` @ 0x1802f1f00 hides CT_FOCUS/CT_AUTO_FOCUS if the camera reports them ("device answered undeclared focus controls").
- Standard UVC controls otherwise go through Studio's generic camera layer (DirectShow/KS property IDs); not Facecam-specific.

## 3. Flash-stored settings (host + CX3)
- User profile: flash **0x3F0000** (block 0x3F, 0x78 B, magic "elFc\0\x02"); saved by `B3`, cleared by `B5`, loaded by `B2`/`B4`. Profile contents set via `B1` (legacy).
- Manufacturer data: flash **0x3E0000** (block 0x3E, magic "FW"), written by `C2` (never sent by Studio), read by `C1`.
- Transfer mode and codec (`B7`, `BD`) are written to the settings flash immediately.
- So the SPI flash is ≥ 4 MB: 0-0xFFFF boot (erased by D1), 0x20000.. app, 0x60100 ISP, 0x3E0000 manufacturer, 0x3F0000 profile.

## 4. Other Facecam-specific facts
- **ExcludedApps [V]** (FUN_180272e60 + JSON parser FUN_180274c30): the host process is identified by exe name: 0 = `EGAVApp.exe`, 1 = `EVHTestApp.exe`, 2 = `4KCaptureUtility.exe`, 3 = `"Camera Hub.exe "` (note the trailing space: it can never match a real file name, bug). If the id is listed in `excludedApps`, the device entry is skipped. Facecam `[2, 4]` = hidden from 4K Capture Utility (and app id 4, not assigned in this build). Elgato Studio itself has no id, so nothing is excluded for it.
- Capabilities: `requiredUSBSpeedMbps 5000`, `updateReappearanceIntervalSec 60`, `availableAudioInputs 0`; 0x0077 entry `hasVideoInterface false`.
- Debug/test panel strings (one per translation unit): "Facecam (UVC/HID)", "Service Mode", "(Cmd) Set to Bootloader Mode", "(Cmd) Clear User Profile", "(Cmd) Dump DMA Buffer State", "Profile: Dump Profile", "Color Bar Mode", "LED Blink Interval (ms)", "Manufacturer Info", "TestLEDSettings" (FUN_18028b0f0). Not reachable from the normal UI as far as seen [I].
- Latency-relevant: none in the host. No frame-rate/latency knobs; transfer mode bulk/iso is the only USB-level option. Status `C4` returns 16 B on fw ≥ 3.52 (fields unknown).

## 5. Open
- Who checks the slot-3 signature, if anyone (Camera Hub? Elgato's server?). Get Camera Hub's updater and grep it the same way.
- Does the ISP loader read past flash 0x260000 (does the update tail bug matter)?
- What exactly is at flash 0x000000-0x01FFFF (loader) and what the camera does after `D1 01` (ROM USB boot 04B4:00F3 expected).
- Meaning of `C4` 16-byte status fields; `FUN_1802f7440` support gate.
