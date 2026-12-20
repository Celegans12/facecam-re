# Glossary

| Term | Meaning |
|---|---|
| **Penna** | Elgato's codename for the original Facecam (PID 0x0078; USB 2 placeholder 0x0077) |
| **CX3** | Cypress (Infineon) CYUSB306x: MIPI CSI-2 → USB 3 bridge, ARM926EJ-S core, 512 KB SRAM, member of the FX3 family |
| **FX3 SDK** | Cypress' firmware kit for FX3/CX3: ThreadX RTOS plus `CyU3P*` API (DMA, USB, GPIF, I2C, SPI) |
| **"CY" image** | Cypress boot image: `CY` + control/type bytes, sections {length in words, address, data}, end record with entry point, 32-bit word checksum |
| **ISP** | Image signal processor; here a Fujitsu part running big-endian ARM firmware that the CX3 loads at boot |
| **Micro boot** | First 16 KB stage the CX3 sends to the ISP's ROM loader (from flash 0x60100), before the 2 MB main ISP firmware |
| **IMX462** | Sony STARVIS 2 MP, 1/2.8" CMOS sensor |
| **UVC** | USB Video Class. **CT** camera terminal, **PU** processing unit, **XU** extension unit (vendor controls, here unit 3) |
| **HID report** | 1024-byte vendor reports on interface 2 (usage page 0xFF00): Elgato's settings and firmware-update channel |
| **Elgato container** | 0x80-byte header in Elgato firmware files: magic 0x00CE, board, version, payload size/offset, signature slot, Ed25519 signature |
| **Slot 3** | Which Elgato signing key signed the file (Key Light files use slot 2) |
| **Elgato Studio** | Elgato's current Windows app (successor of Camera Hub); `EGAVDeviceSupport.dll` holds the device and update code |
| **Iso / bulk** | USB transfer types for the video stream; the Facecam stores its choice in flash |
