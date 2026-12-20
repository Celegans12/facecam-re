# Elgato Facecam wiki

Working knowledge base for reverse engineering and modding our Elgato Facecam (firmware, features, USB latency). Read this page first. Safety rules: [../SAFETY.md](../SAFETY.md). Every finding, decision, dead end or verified result goes on the right page **and** gets one dated line in [log.md](log.md).

## Pages
| Page | What it holds |
|---|---|
| [device.md](device.md) | Our unit: USB IDs, descriptors, USB 2 stub mode, HID report descriptor, tools |
| [firmware.md](firmware.md) | Versions (4.06, 4.09), how updates are delivered, Elgato Studio and Camera Hub packages |
| [firmware-image.md](firmware-image.md) | 4.09 image layout: Elgato header, CX3 boot image, Fujitsu ISP blob, what the code strings show |
| [mods.md](mods.md) | Firmware mod designs, patch specs, status, recovery summary |
| [cx3-code.md](cx3-code.md) | CX3 code in Ghidra: key functions, **HID firmware-update protocol**, flash layout, rebuild steps |
| [hardware.md](hardware.md) | Chips (CX3, MBG967 ISP, IMX462), buses, flash, board facts inferred from firmware |
| [protocol.md](protocol.md) | UVC topology, Elgato extension unit, vendor HID tags, formats |
| [latency.md](latency.md) | Latency budget per stage, measured frame rates per mode, measurement tool |
| [prior-work.md](prior-work.md) | Other people's projects, PID/codename table |
| [coverage.md](coverage.md) | What has and has not been analysed, per component; ranked blind spots |
| [log.md](log.md) | Dated, append-only progress log |

## Current status (update this block)
- **2026-12-20: state at publication.** Every firmware layer we can obtain is decompiled and mapped: CX3 application (578 functions, 577 named), ISP main firmware (1,581 functions, 46.7 % named, behaviour of the host protocol, pipeline, AE/AWB and sensor driver understood), ISP micro boot (245/245 named), the unused second-core program, Elgato Studio 2.1 and Camera Hub 1.2.2 Facecam paths. 11 firmware patches built and verified offline. **Nothing has ever been written to the camera.**
- Live (read-only/normal-use) results: descriptors, every control and XU value while streaming, frame rate of all 12 modes (30 fps modes drop to 15 fps in low light), Windows still capture (no still pin; photos are video frames).
- **Open:** the Elgato loader at CX3 flash 0x0-0x1FFFF (only obtainable with an SPI-flash clip), glass-to-glass latency and the lit-scene control tests (`tools/lit_session.py`), board facts (flash parts, straps, UART pad). See [coverage.md](coverage.md).
- History of the work: [log.md](log.md).
