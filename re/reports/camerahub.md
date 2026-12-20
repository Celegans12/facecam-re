# Elgato Camera Hub 1.2.2.432 vs. the original Facecam (0FD9:0078 "Penna")

Offline static analysis, 2026-12-16. Nothing was run (no Elgato binary, no USB traffic, no device touched).
Inputs: `dl/camerahub-1.2.2/msi/` (MSI extracted earlier; `ExeFile` = `Camera Hub.exe`, 13.1 MB x64, Qt 5), `fw/4.09/FW_Facecam_Base_4.09.bin`, `fw/old/FW_Facecam_Base_camerahub-1.2.2.bin` (= the MSI's `FW_Facecam_Base.bin`, SHA-256 `e32b3cf1…8727f`, fw 4.06).
Baseline: Elgato Studio 2.1 (re/reports/host-software.md).
Ghidra 12.2 project `work/ghidra_camerahub` (ExeFile, image base 0x140000000; addresses below are VAs). Scripts: `re/ghidra/HostDecompAddrs.java` (string-seeded/address decompile), new `re/ghidra/HostRefsTo.java` (references to a list of addresses). Decompiled C in `work/camerahub/decomp*` (not in git). Strings: `work/camerahub/exe_strs.txt`.

Legend: **[V]** read in decompiled code / disassembly / data; **[I]** inferred.

## 0. Where the Facecam code lives

| Binary | Facecam role |
|---|---|
| **`Camera Hub.exe` (ExeFile)** | **Everything.** Statically links the EGAV library: `CFacecamSupport` / `CFacecamSupportWindows` (HID + XU, firmware update), `EGAVDeviceFacecam` (KVC property layer), `EGAVHID` (HidD_* transport), plus the app logic `EVHAppLogic::EVHALFacecam`, `EVHALFirmwareUpdate`, Qt UI `EVHFacecamDeviceSettings`, `EVHFirmwareUpdateDialog/Controller`. Imports `HID.DLL` directly (HidD_SetOutputReport/GetInputReport, no Get/SetFeature). [V] |
| `CCUVC.X64.DLL` | Cam Link 4K / capture-card vendor library (`CCUVC_*` API: EDID, HDR, `CCUVC_DOWNLOAD_OUR_FIRMWARE`, `CCUVC_DOWNLOAD_BOOT_LOADER_FIRMWARE`, `CCUVC_RECOVER_GOOD_FIRMWARE`). **No Facecam, CX3, Cypress or 0FD9:0078 reference.** [V strings + imports] |
| `libcrypto_1_1_x64.dll` / `libssl_1_1_x64.dll` | Stock OpenSSL 1.1.1 (has ref10 Ed25519 and SHA-512). **Imported only by libssl; libssl is loaded at run time by Qt5Network for TLS.** The exe imports neither, contains no `EVP_`/`libcrypto`/`ED25519` string. [V] |
| `ElgatoDeviceCapabilities.json` | Facecam entry (see §4.1); names the bundled firmware `FW_Facecam_Base.bin`. |

Camera Hub uses the **older EGAV layer** (`EGAVDeviceFacecam` + `CFacecamSupport`), not Studio's `CameraDeviceFacecam`/`CFacecamFWSupport` split: firmware update, safety check and version read are all methods of `CFacecamSupport` here. CFacecamSupport vtable @ **0x140aa7348** (COL ptr at 0x140aa7340): +0x08 `type<=1` (0x1405b5d30), +0x10 **`type==0`** (0x1405b5d40, Base firmware only), +0x18 device version (0x1405b5d50), +0x20 file version (0x1405b60a0), +0x28 `DoFirmwareUpdate` (0x1405b6200), … +0x40 `Init` (0x1405b4510). [V]

## 1. Firmware update path

### 1.1 Where the file comes from [V]
- Normal path: the file named in `ElgatoDeviceCapabilities.json` (`FW_Facecam_Base.bin`, version 1030 = 0x0406, versionFormat 3) next to the exe. **No firmware download**: the only update URL is the app self-update check `https://gc-updates.elgato.com/windows/echw-update/final/app-version-check.json.php`. (The app installer download is checked with Crypt32 `CryptQueryObject`/`CryptMsgGetParam` (Authenticode) and Qt `QSslCertificate` public-key/extension checks [I: purpose not traced].) No "downgrade" string or check exists.
- **Hidden manual file selection:** `onUpdateFirmwareClicked` FUN_14067ad00: a mouse handler (0x14067b784-0x14067b79a) stores bit 26 of `QGuiApplication::keyboardModifiers()` (= `Qt::ControlModifier`) at `this+0x34`; on click, if that flag is set **and Ctrl is still held** (0x14067ad56-0x14067ad71), the app shows a firmware-type chooser (if the device has several types), then a `QFileDialog` "Select Firmware" (filter "Firmware (*.bin *.img)" / "*.bin *.img *.bit"), and starts the update with **any file the user picks** (FUN_140685020(dialog, path, type)). Without Ctrl: normal bundled-file dialog (FUN_1406850a0). So **Ctrl+click "Update Firmware" = flash an arbitrary file** in the official app.
- File version shown/compared: FUN_1405b60a0 reads the whole file, runs the safety check, then returns `version = (file[0x2E] << 8) | file[0x30]` (low bytes of header major/minor), format 3. [V]

### 1.2 File checks: `CFacecamSupport::FirmwareFileSafetyCheck` FUN_1405b5df0 [V]
Identical to Studio's:
1. `size − 2,200,000 < 600,001` → size in **[2,200,000 .. 2,800,000]**, else "Firmware size not valid" (−0x11).
2. 15 bytes at `file+4` (copied into a zeroed 32-B buffer, `strlen` must be 15) == `"Elgato Firmware"` (std::string DAT_140bcf938, length DAT_140bcf948 = 15), else "Firmware header not containing token %s!" (−8).
3. `file[0x80]=='C' || file[0x81]=='Y'` (the same **OR** bug), else "Firmware buffer is not starting with token 'CY'!" (−8).

### 1.3 Ed25519 / SHA-512: not verified anywhere [V]
- `tools/`-style constant scan (`work/host/scripts/consts.py`: SHA-512 IV/K0, SHA-256 K0, Ed25519 d / base-point y / L, ref10 and donna limbs) over all DLLs and the exe: **ExeFile and CCUVC.X64.DLL: no hits.** Hits only in libcrypto (OpenSSL), Qt5Core (QCryptographicHash), Qt5WebEngineCore (BoringSSL), NDI and mc_dec_hevc (unrelated).
- The exe imports no hash/crypto API apart from Crypt32 Authenticode helpers; it does not import `QCryptographicHash`; libcrypto is reached only through Qt's TLS.
- The update streams the payload from file offset 0x80; the 64-byte signature at 0x40 is never read (only header bytes 4-18, 0x2E, 0x30, 0x80/0x81 are used).
- **Public-key search (brute force):** new `tools/fw_keyscan.py` tried every 32-byte window of ExeFile, CCUVC.X64.DLL, ElgatoDeviceCapabilities.json, libcrypto, libssl, Qt5Core, Qt5Network and the EDID blobs as an Ed25519 public key against the slot-3 signatures of **both** files (`FW_Facecam_Base_4.09.bin`, `FW_Facecam_Base_camerahub-1.2.2.bin`), message = SHA-512(file[0:64] ‖ payload) at every byte offset, and the raw message file[0:64] ‖ payload at every 4-aligned high-entropy window. Positive control (synthetic key/signature planted in a blob) found. **Result: no key verifies either file.** `tools/fw_sigcheck.py` with the Key Light slot-2 key: both files `False` (digest and raw). [V]
- Conclusion: like Studio, Camera Hub does not check the slot-3 signature and ships no slot-3 key. **No Elgato host app or the camera verifies it**; the signature is protection only for whatever server-side or build-side tooling uses it (I).

### 1.4 HID update sequence: `CFacecamSupport::DoFirmwareUpdate` FUN_1405b6200 [V]
Byte-for-byte the same algorithm as Studio's `CFacecamFWSupport::DoFirmwareUpdate`:

| Step | Camera Hub |
|---|---|
| gate | `vtbl+0x10(fwType)` = 0x1405b5d40: only type 0 (Base). Then safety check (§1.2). Sets "updating" flag `this+0x150` (LOCK), takes mutex `this+0x188` |
| 1 | WriteHID `{00 FB}` (u16 0xFB00 LE) "CX3_FW_DOWNLOAD_START". **If this write fails, the data phase is skipped** |
| 2 | **40 × Sleep(500) = 20 s**, progress counter `this+0x14C` 0→40, no status read |
| 3 | buffer 0x102 B, `[1]=FF`; while `sent+0x100 < payloadLen`: copy 256 B from `file+0x80+sent`, WriteHID (vtbl+0x20 of EGAVHID); errors stored but **loop never stops** |
| 4 | remainder: `memset(buf+2,0,0x100); memcpy(buf+2, file + sent, (payloadLen − sent) − 0x80)` with `file` = start of file (local_338 = param_4): **the same off-by-0x80 last-packet bug**. For both 4.06 and 4.09 (payload 0x243000) it sends file[0x242F00..0x242F80) + 0x80 zero bytes instead of the real tail |
| 5 | WriteHID `{00 FA}` (u16 64000 = 0xFA00) "CX3_FW_DOWNLOAD_END" |
| 6 | progress 90, 10 × Sleep(100), progress 100 |

- **No read-back, no GET_REPORT, no version check** inside the update; 4 WriteHID call sites only. [V]
- Transport `EGAVHID::WriteHID` FUN_140654740: zero-filled `OutputReportByteLength` buffer, `[0]=0`, vector from `[1]`, `HidD_SetOutputReport` (same as Studio). `EGAVHID::ReadHID` FUN_140654470 = `HidD_GetInputReport`. [V]
- App side: `EVHALFirmwareUpdate::ExecuteFirmwareUpdate` FUN_1406e5880 checks the firmware interface and `FUN_14074e2a0(path)` (file check [I: exists]), then runs the update on a detached thread (FUN_1406e46d0); the lambda FUN_1406e5210 runs a progress thread, maps the result to notifications 0x1C (success)/0x1D, and waits for the device to come back (capabilities `updateReappearanceIntervalSec` 60, `updateDurationSec` 120). Afterwards only `UpdateFirmwareInfo` re-reads the version (no explicit success comparison found, I).
- Effect checked on both files [V]: real last packet = 0xFE × FF + 2 bytes (4.06: `D7 70`, 4.09: `C2 F2`); the host sends file[0x242F00..0x242F80) (all FF) + 0x80 zeros instead, so the camera gets 0x80 zero bytes where the payload has FF…FF + the 2-byte trailer (flash 0x263180-0x2631FF; NOR after erase = FF, programming zeros clears them). Whether the CX3/ISP loader reads that trailer is still open (host-software.md §5).

### 1.5 Version, device info [V]
`CFacecamSupport::UpdateDeviceInfo` FUN_1405bc230 (called from `CFacecamSupportWindows::UpdateDeviceInfo` FUN_1405b3410): **`BB`** (wait 200 ms, `ReadHIDWithRetries`) → version = reply[3]<<8 | reply[4] stored at `this+0x128` (format 3) and string "maj.min" with build from [5..7]; then **`CC`** (ISP version, 200 ms); then **`C1` MANUFACTURER_DATA_READ** (200 ms) → 12 bytes stored as "Manufacturer Info" (serial). App: `EVHALFacecam::UpdateFirmwareInfo` FUN_1406d8c90 reads the KVC keys "Facecam Device Info" and "Facecam Manufacturer Info" and formats `"CX3 %s / ISP %s"`.
`ReadHIDWithRetries` FUN_1405b7130: repeat GET_REPORT while status = pending (−0x13 ↔ device 0x0C), Sleep(30), until a time budget (per call; e.g. 800 ms for C4); timeout → "timed out after %lld ms".

### 1.6 Bootloader / recovery [V]
- No `04B4`, `00F3`, Cypress, CyUSB, FX3 RAM-download, DFU or WinUSB/libusb string or import in ExeFile or CCUVC; capabilities JSON has no Cypress entry. Device matching uses only `usb#vid_%04x&pid_%04x` + JSON list (special cases `vid_0fd9&pid_0068/0075`, `vid_1164&pid_f5f0` for capture cards). **Camera Hub cannot see or rescue a Facecam in ROM-loader mode.**
- `CFacecamSupport::SetToBootloaderMode` FUN_1405ba8f0 sends **`D1 01`** then **`D1 02`** (same as Studio; `D1 01` erases flash 0-0xFFFF). Reachable only through the KVC property "(Cmd) Set to Bootloader Mode" (EGAV key DAT_140c25ce0, setter `EGAVDeviceFacecam::SetToBootloaderMode` FUN_140537420, property table FUN_140533fc0). **No app code uses that key**: the EGAV key is referenced only by its initializer and the table builder; the app-level "Facecam"-prefixed copy (DAT_140c01488) only by its initializer/destructor (`HostRefsTo`, refs2/refs3). No property-page/debug UI found. So it is latent, not reachable from the UI (I for "no generic KVC UI").

## 2. HID protocol vs. Studio

### 2.1 Tag map (`CFacecamSupport::Init` FUN_1405b4510) [V]
Same tags and reply lengths as Studio's map, except:
| Tag | Camera Hub | Studio 2.1 |
|---|---|---|
| **C1** | named **`MANUFACTURER_DATA_READ`**, reply 0x0F, **sent at every device init** (§1.5) | not in map |
| BC / BD | **absent** (no GET/SET_CODEC) | GET_CODEC / SET_CODEC (legacy) |
| 00 | alias CAMERA_CURRENT_STATUS, 0x10 (same) | same |
Other entries (A1 2, A2 5, AA 2, B1 2, B2 0x0F, B3/B4/B5 2, B7 4, B8 2, B9 0x0B, BA 3, BB 7, C2 2, C3 10, C4 5, CC 0x20, D1 2, DD 3, EE 1, F1/F2 2, FB/FA 2) identical. **No new tag**: Camera Hub sends nothing Studio's map does not know, B6/F3/F4/F5 absent in both.

### 2.2 Tags Camera Hub actually sends (reachable from the app) [V unless noted]
| When | Wire data | Function |
|---|---|---|
| device init | `BB`, `CC`, `C1` (each: write, 200 ms, poll) | FUN_1405bc230 |
| live polling (`EVHALFacecam::PollFacecam` FUN_1406d7730) | `C4` status via "Is Streaming"; ISO / shutter / white balance via `DD` reads (keys "Live: ISO", "Live: Shutter Speed", "Live: White Balance") [I: DD regs as in Studio, not re-traced] | |
| status | `C4` if CX3 version < 0x334 (3.52), else tag `00`-alias 16-B read (FUN_1405ba4e0, budget 800 ms) | |
| startup defaults | **`B2`** reads (per category) = flash profile → `Facecam_OverrideUVCDefaults` FUN_1406c2fb0 ("Read UVC defaults from flash", `EGAVDeviceFacecam::GetFlashProfile` FUN_140536bb0 → FUN_1405b99e0/FUN_1405b96f0/FUN_1405b9140) | read only |
| LED mode change | `A1 04 FF/00 pp pp`, `A1 03 …` (mode 0 off, 1 streaming, 2 always), read-back `A2` ("Penna HID: Invalid LED command" for others) | FUN_1405b7910 |
| "Save defaults" / reset | **`B3` then `B4`** (`SaveDefaultsToDevice` FUN_1405b8810, via key "Profile: Save Defaults" from `EVHALFacecam` vtable slot 0x1406d8bd0, called by `ResetToFactoryDefaults` FUN_1406d82c0 and FUN_1406d8c60). B3 writes flash (erase 0x3F + profile + settings) | |
| USB transfer mode | **`B7 00`** (iso) / **`B7 01`** (bulk), read `B7 02` (`EGAVDeviceFacecam::Set/GetDeviceUSBPipeMode` FUN_140537020/FUN_140536e60; pipe mode 1 = iso, 2 = bulk). Offered only if the CX3 version string ≥ "3.00" (`SupportsUSBPipeModeSwitching` FUN_140537190, memcmp with DAT_140a993d8 "3.00"). B7 writes flash and re-enumerates | |
| firmware update | `FB`, 0x2430 × `FF`+256 B, `FA` (§1.4) | |

Present but **not reachable from the app** (KVC keys unused by EVH code, V by reference scan): `F1`/`F2` colour bar, `C3` DMA state, `B5` clear profile, `B8`/`B9` exposure priority, `BA`, `D1` bootloader, LED blink interval, profile dump, noise reduction, service mode, "Live: Gain", "Exposure metering" (key-level). AA, C2, EE, B1 have names only.

### 2.3 UVC XU (unit 3, host unit type 0x01060000) [V]
`CFacecamSupport` XU code exists only for selectors **8** (EXPOSURE_METERING, set/get), **0x12** (NOISE_REDUCTION, set), **0x13 (SERVICE_MODE, set, FUN_1405bdcd0, 1 byte)**, **0x14** (EXPOSURE_TIME, 4 B, 50 µs units, set/get). **No code for selectors 21 (AE speed), 22-24, 25 (AE lock) or 28**: Camera Hub never touches them (Studio at least named 21-25). Selector 19 SET is wired only to the unused "Service Mode" KVC key (EGAV key DAT_140c25e00 → FUN_140537e30 → FUN_1405bdcd0); no app reference (§1.6). The XU methods are live in this build only through `EGAVDeviceFacecam` (unlike Studio, where they are dead code), and the app uses only "Exposure Absolute" (XU 0x14: `EVHALFacecam::GetExposure` FUN_1406d53f0 / FUN_1406d8750, "Exposure has extreme value: %lld usec, will try again").

## 3. Camera Hub-only behaviour and settings

- **Auto USB transfer mode** [V]: `EVHALFacecam::GetUSBAutoModeForHardware` FUN_1406d6950 → **bulk**, unless FUN_1406d7110 detects a Microsoft Surface (registry `SystemProductName`/`SystemSKU`, "IsSurfaceDeviceWithIsocPreferred") → **isochronous**. The user's choice is stored in app settings (`applogic.Facecam.StoredUSBTransferMode`); setting "Auto" resolves through this function and then writes B7 (FUN_1406d8980). Whether Camera Hub re-applies B7 automatically on every connect was not resolved (virtual call chain) [open]. If it does, merely starting Camera Hub can write the camera's settings flash.
- **Flash profile → UVC defaults** [V]: on start the app reads the camera's user profile (B2) and overrides the UVC defaults shown in the UI ("Facecam Defaults"); "Property %d not returned in Facecam Flash Profile!" if a field is missing. FlashProfile fields include AE mode (==2 → auto), exposure (log2 scale), PU values, power-line (0/1/2 → −2/0/1), LED flag, exposure ×50 µs (FUN_140536bb0).
- **Reset to factory defaults** = apply "Facecam Defaults" profile then `B3`+`B4` (flash write).
- **Webcam-in-use detection** (registry `CapabilityAccessManager\ConsentStore\webcam\NonPackaged`, "Webcam is used by %s"), toggled by debug setting `dbg.facecam.enableWebcamInUseDetection` in `AppSettings.json`; the only Facecam `dbg.` key.
- **FPS watchdog**: "Low Frame Rate: %f, Target: %f" / "Frame Rate Normal again" (EVHALWebcam::CheckFPSStatistic) [V strings].
- UI (EVHFacecamDeviceSettings): LED mode, firmware version ("CX3 x / ISP y"), Update Firmware (+ hidden Ctrl+click), USB transfer mode, exposure absolute, ISO/EV via standard UVC, snapshot. No XU 21/25/28, no 120 fps, no latency setting.
- Command-line switches: `--background`, `--quit`, `--pre-uninstall` only.

## 4. Data files
### 4.1 ElgatoDeviceCapabilities.json (Camera Hub 1.2.2) [V]
Facecam: `{"comment":"Penna","name":"Facecam","bus":1,"vendorID":4057,"productID":120,"excludedApps":[2],"availableAudioInputs":0,"updateReappearanceIntervalSec":60,"firmwareBase":{"fileName":"FW_Facecam_Base.bin","version":1030,"versionFormat":3,"versionHint":"4.06","updateDurationSec":120,"hiddenFirmwareUpdate":false}}`.
Differences to Studio's file: **no USB-2 `0x0077` placeholder entry, no `requiredUSBSpeedMbps`**; no Facecam Pro/MK.2/Neo entries (the exe has Facecam Pro classes, data-driven elsewhere [I]). No Cypress/bootloader entries.

## 5. Summary vs. Studio 2.1
| Item | Camera Hub 1.2.2 | Studio 2.1 |
|---|---|---|
| Facecam code | `Camera Hub.exe` (static EGAV) | `EGAVDeviceSupport.dll` |
| File checks | size 2.2-2.8 MB, "Elgato Firmware", 'C'‖'Y' (OR bug) | identical |
| Signature / SHA | none; no key in any shipped binary (brute force) | none |
| Update packets | 00 FB, 20 s, 0x2430 × 00 FF+256, 00 FA, 1 s | identical |
| Last-packet bug | **yes** (same memcpy from file start, length − 0x80) | yes |
| Read-back / verify | none | none |
| Manual file | **Ctrl+click Update Firmware → any .bin/.img** | (manifest only) |
| Version read | BB, CC, **C1** | BB, CC |
| CODEC tags | absent | BC/BD named |
| XU | 8, 0x12, 0x13, 0x14 (19 only via unused key) | 8, 0x12-0x19 named, 18/19/21-25 dead |
| Bootloader D1 | code present, unreachable | code present, debug panel |
| Recovery (04B4:00F3) | none | none |

## 6. Open
- Does Camera Hub send `B7` automatically on device arrival (auto transfer mode)? Trace the caller of `EVHALFacecam` vtable slot +0x20 (0x1406d8980).
- Exact polling interval of `PollFacecam` and the DD registers it reads (assumed identical to Studio).
- Purpose of the `QSslCertificate` public-key/extension checks (update-server pinning?).
