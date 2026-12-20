# Firmware

Sources researched 2026-12-16 (dates per source). Nothing downloaded or flashed yet.

## Versions (Elgato help 4406041241997, created 2021-07-29, updated 2026-12-14)
| Version | Needs Camera Hub | Notes |
|---|---|---|
| 2.33 | – | settings-save fix |
| 2.52 | 1.1 | shutter no longer resets to 1/125 |
| 4.06 | 1.2.2 | bulk/iso transfer-mode choice, colour/AE/anti-flicker, M1 + Surface fixes |
| **4.09** | 1.5.1 | latest; MJPEG fallback, ISP hot-pixel fix |

- bcdDevice in normal mode = 0x0409 (= fw 4.09, per obtura lsusb). Our unit's version: unknown until it runs on USB 3 (stub reports 0x0000).

## Elgato Studio 2.1.0.3791 (installed by the user 2026-12-16)
- MSIX package, Authenticode **valid, Corsair Memory, Inc.**, SHA-256 `0af4c626…470a`; unpacked (zip) to `dl/elgato-studio-2.1.0.3791/msix/` (not run from there).
- `ElgatoDeviceCapabilities.json` entries: **"Facecam (USB 2.0)" PID 119 (0x77), comment "Penna (USB 2.0): enumerates without a video interface, only to show that USB 3 is required"**, `hasVideoInterface: false`. "Facecam" PID 120 (0x78): `requiredUSBSpeedMbps 5000`, `firmwareBase` = `FW_Facecam_Base.bin`, version 1033 (= 0x0409 = "4.09", versionFormat 3), update 120 s, not hidden. So our stub is **not** a bootloader mode: it is a deliberate USB 2 placeholder.
- No firmware files inside the package: they are fetched on demand. Update feed `https://gc-updates.elgato.com/windows/estw-update/final/device-update-check.json.php?...` (cached by the app as `TempState/device-asset-manifest.json`, copy in `dl/`): Facecam → **`https://edge.elgato.com/egc/es_content/assets/Facecam/firmware/FW_Facecam_Base_4.09.bin`**, 2,371,712 B, Last-Modified 2026-08-26, ETag `35a6d6c5c81b2fcd1e3a9c86bc1d5436` (HEAD only, not downloaded yet).
- Update code lives in native `EGAVDeviceSupport.dll` (`FirmwareUpdateCamera::ExecuteFirmwareUpdate`) with log strings **`Facecam: Firmware update - CX3_FW_DOWNLOAD_START / CX3_FW_DOWNLOADING / CX3_FW_DOWNLOAD_END`** → controller is a **Cypress/Infineon CX3** (CYUSB306x: MIPI CSI-2 → USB 3, ARM926EJ-S, FX3 family). See hardware.md.
- App log (LocalState/Logs): Studio saw "Facecam (USB 2.0)", session failed ("device became unavailable during initialization"); the app then crashed in UI code (COM 0x8001010E, Sentry minidump), unrelated to the camera.

## Delivery (Camera Hub era)
- Only through **Camera Hub** (Ctrl+click the Facecam settings button → "Update Firmware…"); LED blinks blue while updating. Camera Hub is end of life; newer models use Elgato Studio.
- Installers (not downloaded): `https://edge.elgato.com/egc/windows/echw/<ver>/CameraHub_<ver>.<build>_x64.msi` (1.0.0.211, 1.1.0.268, 1.2.0.387, 1.2.1.392, 1.2.2.432 …). Update feed: `gc-updates.elgato.com`.
- Firmware files sit **in the clear inside the MSI's Media.cab** next to `ElgatoDeviceCapabilities.json`; `7z` extracts them without running anything (Facecam 4K: `FW_Facecam_4K_Base.bin`, PrivateGER/ElgatoCam, 2026-09). Original Facecam file name not published yet.

## Transport / signing: unknown
- Likely the vendor HID interface (1024 B reports). Camera Hub has `DoFirmwareUpdate` and "bootloader mode" symbols (omarchy-elgato-camerahub notes, 2026-11).
- Sibling Cam Link 4K (FX3 + ECP5): HID reads/writes/erases the whole single SPI flash, **no signature/encryption**, only a "CY" header + 32-bit sum (schlarpc/elgato-cam-link-4k-firmware-re, 2026-08). Same may hold here: unverified.
- Open question: is our USB 2 stub (bcdDevice 0, HID OUT-only EP 0x08) the bootloader/recovery personality? To settle read-only.

## Plan
1. With the user's OK: download Camera Hub MSI (latest that still ships Facecam fw), check signature, extract offline with 7z into `dl/` / `fw/`, never run it.
2. Identify the image format (FX3 "CY" boot image? ISP blob?), load into Ghidra.

## Older image: 4.06 from Camera Hub 1.2.2 (2026-12-16)
- `CameraHub_1.2.2.432_x64.msi` (107 MB, Corsair signature valid, SHA-256 `2e069cd9…b979`) downloaded with the user's OK, unpacked offline with 7-Zip (never run) into `dl/camerahub-1.2.2/`. Older Camera Hub MSIs and every other firmware URL guess on edge.elgato.com return 403.
- Bundled `FW_Facecam_Base.bin` = **4.06** (header v4.6.0 build 100, board 203, slot 3, same 0x243000 payload), SHA-256 `e32b3cf1…727f`, copy in `fw/old/`. CX3 image 215,488 B, entry 0x4001FD78, checksum OK; ISP built **2022-02-15 13:26:56** (4.09: 2022-07-14).
- Same layout, **no bootloader** in this file either: the 0x0-0x1FFFF loader is not distributed in any update we can get.
- 4.06 → 4.09 string diff: CX3 adds "Check AEspeed Failed", "Check codec setting Failed", profile write logging and PLF mode in the flicker handler (codec/MJPEG and AE speed persisted in the profile = the "MJPEG fallback" change); drops separate PLF-mode check and some Set Cur logs. ISP: only 3 debug strings removed (calibration/debug prints). So 4.09 is a small CX3-side update plus an ISP rebuild.
