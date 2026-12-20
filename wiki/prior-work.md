# Prior work (searched 2026-12-16)

| Project | Date | What it gives us |
|---|---|---|
| [cali-sb/obtura](https://github.com/cali-sb/obtura) | 2026-10 | Our model (0x0078, fw 4.09): UVC/XU map, HID tags, lsusb -v, HID descriptor, pcapng captures |
| [crisesarmiento/omarchy-elgato-camerahub](https://github.com/crisesarmiento/omarchy-elgato-camerahub) | 2026-11 | Camera Hub 2.3.0 internals: PID table, HID tag names, SERVICE_MODE, DoFirmwareUpdate |
| [cotizcesar/lente](https://github.com/cotizcesar/lente) | 2026-11 | Elgato Studio DLL decompiled, PID/codename table |
| [PrivateGER/ElgatoCam](https://github.com/PrivateGER/ElgatoCam) | 2026-09 | Facecam 4K, firmware files in the MSI Media.cab |
| [schlarpc/elgato-cam-link-4k-firmware-re](https://github.com/schlarpc/elgato-cam-link-4k-firmware-re) | 2026-08 | Sibling device: FX3+ECP5, HID flash read/write/erase, unsigned updates |
| [schlarpc/elgato-key-light-mini-firmware-re](https://github.com/schlarpc/elgato-key-light-mini-firmware-re) | 2026-08 | **Elgato firmware container format** (our header), Ed25519/SHA-512 signature, key slots 1-3, `tools/elgato_fw.py` |
| [marysaka/fx3-tools-rs](https://github.com/marysaka/fx3-tools-rs) | 2021 | FX3 BootROM tool + Elgato HID flash read/write (cmd 0x55), vendor req 0xB0 |
| [ktemkin/camlink-re](https://github.com/ktemkin/camlink-re) | 2019-20 | Cam Link tools, custom FX3 firmware |
| [Zerithious/fx3-1.3.3-sdk](https://github.com/Zerithious/fx3-1.3.3-sdk) | 2017 | **FX3 SDK API source** (system/usb/dma/lpp/mipicsi) to name SDK functions in our CX3 image; libs with symbols in hantianjz/cy_fx3_sdk, Domesday86/DomesdayDuplicator |
| e-con Systems TANIA (CX3 + Socionext Milbeaut MBG967 RDK) | 2017 | Likely origin of the `CyCx3_Isp_*` code lineage; source not public |
| Kurokesu/imx462-* drivers, SAMS0N1TE/esp32p4-imx462 | 2026-11/12 | IMX462 register/mode tables |
| [Doug Brown HD60 S Ghidra](https://www.downtowndougbrown.com/2024/09/fixing-an-elgato-hd60-s-hdmi-capture-device-with-the-help-of-ghidra/) | 2024-09 | Elgato firmware RE method |
| facecam-ubuntu, joelpurra/uvcc | – | Linux control / quirk lists |

PID table (ElgatoDeviceCapabilities.json): Facecam 0x0078 (USB 2: **0x0077** = ours), Pro 0x0079, Neo 0x0081, 4K 0x0092/0x0091, MK.2 0x0094/0x0093, MK.2 Rev.2 0x00D7/0x00D6.
No Facecam custom firmware, firmware RE, dumps, flashers, fwupd plugin or latency measurement published (GitHub search 2026-12-16; nothing matches FW_Facecam, HID_Prod_Packet, SPI_BurnFirmwareStart, CyCx3_Isp). Cam Link 4K HID command set (0x01 stream, 0x02/03 read, 0x04 write, 0x05 erase, 0x06 poll, 0x09-0x0B I2C, 0x12 reset) differs from our Facecam update commands (0xFB/0xFF/0xFA); Camera Hub has DoFirmwareUpdateWithHID and ...WithXU. Bad CX3/FX3 images fall back to ROM boot 04B4:00F3 on the Cam Link.
