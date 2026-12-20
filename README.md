<div align="center">

# Elgato Facecam: reverse engineering

**How the Facecam's firmware is built, how it updates itself, what the camera can really do, and how to get video out of it faster.**

![firmware](https://img.shields.io/badge/firmware-4.09-blue)
![controller](https://img.shields.io/badge/USB-Cypress%20CX3-informational)
![ISP](https://img.shields.io/badge/ISP-Fujitsu%20Milbeaut%20ARM946-informational)
![sensor](https://img.shields.io/badge/sensor-Sony%20IMX462-informational)
![coverage](https://img.shields.io/badge/CX3%20functions-577%2F578%20named-brightgreen)
![ISP](https://img.shields.io/badge/ISP%20functions-1%2C581%20%2B%20245%2C%2046.7%25%20%2B%20100%25%20named-green)
![patches](https://img.shields.io/badge/patches-11%20built%2C%200%20flashed-yellow)
![camera writes](https://img.shields.io/badge/camera%20writes-none-lightgrey)

[Findings](FINDINGS.md) · [Wiki](wiki/README.md) · [Reports](re/reports/README.md) · [Mods](wiki/mods.md) · [HID commands](re/reports/hid-commands.md) · [Coverage](wiki/coverage.md) · [Tools](tools/README.md) · [Safety](SAFETY.md) · [Glossary](GLOSSARY.md) · [Log](wiki/log.md)

</div>

---

## At a glance

| | |
|---|---|
| **Camera** | Elgato Facecam, original model (MK.I, model 10WAA9901, codename "Penna"). USB `0FD9:0078`; on a USB 2 link it shows a placeholder device `0FD9:0077` |
| **Chips** | Cypress **CX3** USB 3 bridge (ARM926, ThreadX, FX3 SDK) · **Fujitsu/Socionext Milbeaut** image signal processor (MBG967 "M-12MO" (tuning tables say M12Mo); ARM946E-S, big-endian Thumb; I2C-controlled; own 2 MB SPI flash, reflashed by the CX3 only on version mismatch) · **Sony IMX462** 2 MP STARVIS sensor · SPI flash |
| **Firmware** | 4.09, Elgato's latest (2.37 MB `FW_Facecam_Base_4.09.bin` from Elgato's update feed) |
| **Video** | UVC 1.10: UYVY and MJPEG at 1920×1080, 1280×720 and 960×540, 60 or 30 fps; isochronous or bulk (stored in flash) |
| **Code read** | Update container; CX3 application (578 functions, 577 named, FX3 SDK 1.3.4); ISP main firmware (1,878 functions) and micro boot (251); Elgato Studio's native device library; firmware 4.06 for comparison |
| **Write-ups** | 6 reports ([CX3](re/reports/cx3-firmware.md), [ISP](re/reports/isp-firmware.md), [host](re/reports/host-software.md), [Camera Hub](re/reports/camerahub.md), [HID commands](re/reports/hid-commands.md), [mod design](re/reports/mod-design.md)), 13 wiki pages, a [coverage map](wiki/coverage.md) |
| **ISP internals** | Custom 7-task kernel, every pipeline block mapped, AE (18 % grey target, 1/60 s cap) and AWB (white-region search) traced; 470 ISP functions named |
| **Live (read-only)** | Descriptors, every control and XU value while streaming, 60.0 fps delivery; the XU 21 firmware bug confirmed on the camera |
| **State** | Every firmware layer decompiled and mapped; 11 patches built and verified offline. **Nothing has been written to the camera.** Open: the loader (needs an SPI clip) and glass-to-glass latency |

## Contents

- [Goals](#goals)
- [The camera in one picture](#the-camera-in-one-picture)
- [Headline findings](#headline-findings)
- [Latency at a glance](#latency-at-a-glance)
- [Mods](#mods)
- [How to read this repo](#how-to-read-this-repo)
- [Reproducing the firmware side](#reproducing-the-firmware-side)
- [Roadmap](#roadmap)
- [Safety](#safety)
- [Credits](#credits)

## Goals

1. **Understand the whole device**: update format, CX3 controller code, ISP firmware, sensor driver, USB/UVC/HID protocol.
2. **Lower USB latency** from sensor to the PC.
3. **Unlock or improve features** that exist in the code but are hidden or limited.
4. **Run our own code** on the camera, with a proven way back to stock.

## The camera in one picture

```mermaid
flowchart LR
  S["Sony IMX462<br/>2 MP STARVIS<br/>4 lanes RAW10<br/>30 / 60 / 120 fps modes"] -- "MIPI" --> ISP["Fujitsu Milbeaut ISP<br/>ARM946E-S, BE Thumb<br/>AE / AWB / NR / JPEG"]
  ISP -- "MIPI CSI-2" --> CX3["Cypress CX3<br/>ARM926 + ThreadX<br/>UVC + HID"]
  CX3 -- "USB 3 (iso or bulk)" --> PC["PC<br/>UVC driver · Elgato Studio"]
  F[("SPI flash<br/>0x00000 bootloader<br/>0x20000 app marker<br/>0x20100 CX3 app<br/>0x60100 ISP firmware<br/>profile sector")] -- "boot" --> CX3
  CX3 -- "I2C 0x1F: category registers<br/>SPI: micro boot + 2 MB firmware<br/>(on version mismatch)" --> ISP
  ISP --- IF[("ISP SPI flash 2 MB<br/>SGTY header · firmware · GNSO config")]
  PC -- "HID SET_REPORT 0xFB / 0xFF / 0xFA<br/>(erase / write / commit)" --> CX3
```

- **Two processors.** The CX3 boots from SPI flash, starts the ISP (16 KB micro boot, then the 2 MB firmware when versions differ) and controls it over I2C with Fujitsu's category/byte register protocol.
- **The update file** is a 0x80-byte Elgato container (Ed25519 signature, key slot 3) around a straight image of flash from 0x20100.
- **Updates go over HID** on interface 2 with three commands. The camera writes what it receives; it has no code to check a signature.

## Headline findings

| Area | Finding | Source |
|---|---|---|
| **Identity** | Our unit is the original Facecam; `0FD9:0077` is a deliberate USB 2 placeholder, not a recovery mode (Elgato's own device list says so) | [device](wiki/device.md) |
| **Chips** | Cypress CX3 (from `CX3_FW_DOWNLOAD_*` strings), Fujitsu ISP (strings "Fujitsu", "FMSL"), Sony IMX462 (ISP sensor driver) | [hardware](wiki/hardware.md) |
| **Update container** | `CE 00` magic, board 203, version 4.9.0 build 100, payload 0x243000, **Ed25519 signature slot 3** over SHA-512(header[0:64] ‖ payload) | [firmware-image](wiki/firmware-image.md) |
| **Signature** | Only the host app can check it: the header never reaches the camera, and neither CX3 nor ISP code contains SHA-512/Ed25519 constants | [firmware-image](wiki/firmware-image.md) |
| **Update protocol** | HID SET_REPORT: `0xFB` erases 0x20000-0x25FFFF, `0xFF` writes 256 B pages at 0x20100+, `0xFA` writes marker `0x80503525` and resets | [cx3-code](wiki/cx3-code.md) |
| **Recovery lead** | Flash 0x0-0x1FFFF holds a separate bootloader that updates never touch; it is in no update file (4.06 and 4.09 checked) and no USB command can read it | [cx3-code](wiki/cx3-code.md) |
| **Nobody checks the signature** | Elgato Studio checks only size, "Elgato Firmware" and `C` **or** `Y` at 0x80 (an OR bug); the camera checks nothing | [host-software](re/reports/host-software.md) |
| **Dangerous commands** | HID `D1 01` erases the bootloader's first 64 KB; XU 19 `SERVICE_MODE` SET and HID `AA 01` erase the app marker; `C2`/`F3`/profile tags write flash; on a USB 2 port the firmware writes flash by itself | [cx3-firmware](re/reports/cx3-firmware.md) |
| **Elgato's updater bug** | The last update packet is built from the wrong offset (0x80 bytes of the tail lost) | [host-software](re/reports/host-software.md) |
| **Hidden 120 fps** | The IMX462 driver has a 120 fps mode and the ISP has 960×540 / 1280×720 @120 output entries; the CX3 never asks for them | [isp-firmware](re/reports/isp-firmware.md) |
| **ISP memory access** | The ISP's I2C protocol has arbitrary memory read/write commands (3-8): RAM patching without touching flash is possible in principle | [isp-firmware](re/reports/isp-firmware.md) |
| **Hidden version control** | XU selector 16 (not advertised) returns ISP + CX3 versions; XU 21/28 have GET/SET bugs; XU 22-24 are not implemented | [protocol](wiki/protocol.md) |
| **Controls** | XU unit 3 `{a8e5782b-…}` with selectors 8, 18-21, 25-28; selector 19 is named `SERVICE_MODE` by Elgato | [protocol](wiki/protocol.md) |
| **Windows controls** | Controls fail while the camera idles and work while it streams: the CX3 stalls requests until its ISP has restarted after USB selective suspend (verified on camera) | [device](wiki/device.md) |
| **Stills** | Still-image sizes (3840×2160 UYVY, 4128×3096 MJPEG) exceed the 2 MP sensor: they are upscaled | [device](wiki/device.md) |
| **Prior work** | No published Facecam firmware RE; the container format comes from Elgato Key Light RE | [prior-work](wiki/prior-work.md) |

Everything we know, one subsystem after another, is in **[FINDINGS.md](FINDINGS.md)**.

## Latency at a glance

| Path | Now | Notes | Status |
|---|---|---|---|
| USB 3, UYVY 1080p60 (iso) | Exactly 60.0 fps delivered (**measured**, 180 frames in 3.000 s) | Uncompressed, no encoder in the CX3 path | Glass-to-glass measurement planned |
| USB 3, MJPEG | Not measured | JPEG encoding happens before the CX3 | Planned |
| CX3 | < 1 ms (estimated) | 4 DMA buffers of 37-55 KB, no frame store; UVC PTS/SCR always zero | Code read |
| Sensor readout | ≈ 8.1 ms per frame in every mode (estimated) | IMX462 4-lane RAW10, HMAX 1100 | Code read |
| ISP (frame-buffered in DRAM) | ≈ 20-30 ms UYVY 60p, 17-33 ms MJPEG 60p, 15-24 ms UYVY 120p (estimated) | Two RAW + two Y/C frame buffers; output starts after full readout + one processing pass | Code read |
| Glass-to-glass | Tool ready (`tools/latency_flash.py`, flash method) | Needs the camera aimed at the monitor | Planned |
| 120 fps (hidden) | ≈ 8-25 ms less than 60 fps (estimated) | Sensor + ISP support it; 540p120 is a 15-byte CX3 patch | Built, not flashed |

## Mods

All built and checked offline with [`tools/fw_patch.py`](tools/fw_patch.py) (verifies old bytes, recomputes the CY checksum, keeps the header; selftest passes). **None has been flashed**; the first test and its rollback are planned in [mod-design §5](re/reports/mod-design.md).

| Patch | Bytes | What it does |
|---|---|---|
| `mode_540p120` | 15 | Offers 960×540 at 120 fps (mode already in CX3 and ISP tables) |
| `mode_720p120_exp` | 24 | Experimental 1280×720 at 120 fps (24-bit bus, line-size risk) |
| `dmareset_fast` | 3 | Short-frame recovery 110 ms → ~15 ms |
| `uvc_hdr_nopts` | 2 | Stop flagging PTS/SCR that are always zero |
| `xu21_getfix`, `xu28_setfix`, `xu16_expose` | 2 / 50 / 5 | Fix the AE-speed GET bug and the PLF SET bug; advertise the version control |
| `usb2_noflash` | 3 | No flash self-write on USB 2 ports |
| `vc_gate_noncur`, `msos_nosuspend` | 20 / 2 | Controls usable while idle; no selective suspend |
| `first_test` | 4 | Version 4.8 + XU 21 fix: smallest reversible first flash |

Recovery, best first: reflash stock over the same HID path → Elgato's loader → force the CX3 ROM USB boot (04B4:00F3) and RAM-load the stock app → SPI clip + CH341A ([mods](wiki/mods.md)).

## How to read this repo

| Where | What |
|---|---|
| [FINDINGS.md](FINDINGS.md) | One-page summary of every result |
| [wiki/](wiki/README.md) | Working knowledge base: device, firmware image, CX3 code, protocol, hardware, latency, prior work, log |
| [re/reports/](re/reports/README.md) | Long-form studies: CX3 firmware, ISP firmware, host software, HID command table, mod design |
| [wiki/mods.md](wiki/mods.md) · [wiki/coverage.md](wiki/coverage.md) | Patch status and recovery · what is and is not analysed |
| [re/ghidra/](re/ghidra/) | Ghidra headless scripts (setup, function discovery, naming, decompile) |
| [tools/](tools/README.md) | Read-only device tools, offline parsers, patch builder and specs, latency and live-test tools |
| [SAFETY.md](SAFETY.md) | What we do and never do to the camera |

## Reproducing the firmware side

Nothing from Elgato is in this repo. To rebuild the analysis:

```powershell
# 1. firmware (URL from Elgato's update feed)
curl.exe -L -o fw\4.09\FW_Facecam_Base_4.09.bin https://edge.elgato.com/egc/es_content/assets/Facecam/firmware/FW_Facecam_Base_4.09.bin
# 2. split it: Elgato header, CX3 sections, ISP blob
tools\.venv\Scripts\python.exe -I tools\fw_parse.py fw\4.09\FW_Facecam_Base_4.09.bin --extract work\4.09
# 3. Ghidra: see wiki/cx3-code.md for the analyzeHeadless line
```

Expected SHA-256 of the 4.09 file: `bf907aa4b70df2a3a7c0dc96ec91ade3663facadd2cfa136b9d55db8907b4a43`.

## Roadmap

- [x] Identify model, chips, firmware version and update path
- [x] Decode the update container and the HID update protocol
- [x] Decompile the CX3 application
- [x] Name all CX3 SDK functions; map every UVC/XU/HID command
- [x] Decompile the ISP firmware; IMX462 modes
- [x] Host side: exact update sequence (slot-3 key not in any Elgato binary)
- [x] Read-only XU range sweep on the camera; frame rate of all 12 modes; still-capture test
- [x] Camera Hub 1.2.2 studied; ISP rounds 3-4 (kernel, pipeline, AE/AWB, second core, micro boot)
- [x] Live control readout; idle-stall cause found
- [x] 120 fps and latency mod design, offline patch builder (11 specs)
- [x] Coverage audit: every CX3 function classified; authoritative HID table
- [x] ISP frame buffering, flash ownership, full register map, chip family
- [ ] Glass-to-glass latency (tool ready; needs the camera aimed at the monitor)
- [ ] Loader dump with an SPI clip (no software path exists); recovery proven
- [ ] First on-camera change (only with a proven way back)

## Safety

One camera, no proven recovery yet. Read-only by default; flash writes, HID commands and XU SET requests need an explicit OK. Full rules: [SAFETY.md](SAFETY.md).

## Credits

- [schlarpc](https://github.com/schlarpc): Elgato firmware container format (Key Light RE) and Cam Link 4K firmware RE.
- [cali-sb/obtura](https://github.com/cali-sb/obtura): Facecam XU and HID map from USB captures.
- [crisesarmiento/omarchy-elgato-camerahub](https://github.com/crisesarmiento/omarchy-elgato-camerahub), [cotizcesar/lente](https://github.com/cotizcesar/lente): Camera Hub / Elgato Studio internals and PID tables.
- Cypress FX3 SDK mirrors used for function naming: see [prior-work](wiki/prior-work.md).

Elgato, Facecam and Camera Hub are trademarks of Corsair. This is independent research on our own device. No Elgato firmware, software or decompiled code is in this repository; the tools rebuild everything from Elgato's public downloads.
