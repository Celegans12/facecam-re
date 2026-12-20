# Reports

Long-form code studies. Each one states what was read, what is verified (V) and what is inferred (I).

| Report | Covers |
|---|---|
| [cx3-firmware.md](cx3-firmware.md) | CX3 application: SDK naming, threads, USB descriptors, UVC/XU and HID handlers, flash layout, ISP interface, video/DMA path, coverage audit |
| [isp-firmware.md](isp-firmware.md) | Fujitsu/Socionext ISP firmware: structure, CPU, kernel and tasks, pipeline blocks, AE/AWB, sensor driver, host register protocol, micro boot, second core |
| [host-software.md](host-software.md) | Elgato Studio 2.1: firmware update sequence and checks, every Facecam control it uses |
| [camerahub.md](camerahub.md) | Camera Hub 1.2.2: Facecam update path, no signature check, key scan |
| [hid-commands.md](hid-commands.md) | Authoritative vendor HID tag table (args, reply, effect, flash writes, danger) |
| [mod-design.md](mod-design.md) | Firmware mod designs (540p/720p120, latency, XU/USB 2/Windows-control fixes), recovery analysis, first-test plan; specs in `tools/patches/` |
