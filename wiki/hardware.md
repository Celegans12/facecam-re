# Hardware

- Model: **Elgato Facecam (original, MK.I)**, model no. 10WAA9901, codename "Penna" (ElgatoDeviceCapabilities.json via lente / omarchy, 2026-11).
- **Sensor: Sony IMX462** (STARVIS, 2 MP 1/2.8") per the ISP firmware strings `IMX462_MODE_CHG`, `PIMX462_STREAM` (2026-12-16); `IMX334` (8 MP) code is also present, likely SDK leftover. Elgato only says "Sony STARVIS CMOS". Earlier guesses: still-image sizes 4128×3096 suggest ~12 MP (inference). IMX322 claim (Alibaba) unsourced.
- Lens: 8-element glass, f/2.4, 24 mm eq., 82° FOV, fixed focus. Power up to 304 mA.
- **USB controller: Cypress/Infineon CX3** (from Elgato Studio's update strings `CX3_FW_DOWNLOAD_*`, 2026-12-16). CX3 = FX3 core (ARM926EJ-S, 512 KB SRAM, USB 3 device) + MIPI CSI-2 receiver, no ISP of its own, so the sensor path is sensor → (ISP?) → CX3. The 2.37 MB firmware is much larger than a CX3 image (≤512 KB), so it probably bundles a second blob (ISP or sensor init). **Recovery lead:** FX3/CX3 BootROM can boot over USB (Cypress VID 04B4 PID 00F3) if SPI boot fails, depending on the PMODE strapping; unverified on our unit.
- **ISP: Fujitsu/Socionext Milbeaut-family, ARM946E-S core in big-endian BE-32, mostly Thumb code** (re/reports/isp-firmware.md, 2026-12-16): Fujitsu M-series category/byte I2C protocol at slave 0x1F + GPIO interrupt; JPEG encoder on chip. **Part (Round 2, 2026-12-16): Fujitsu M-xMO family with the M10MO-class boot ROM/flash-writer interface (V: our category-0x0F map, 0x13000005 flash-controller poke, 0x18000000 window, 0x20000000 SDRAM, micro boot at 0x01000100 all match public M10MO/M9MO drivers); most likely Socionext MBG967 "M-12MO" (≈65 %, I: the part Socionext sold with the CX3 for UVC cameras, TANIA kit sensor sizes in our mode table; against: MBG967 is "dual ARM").** No teardown photo found. **The ISP has its own 2 MB SPI NOR** (Round 2, settled: the CX3 streams the image to it; ISP flash layout 0x0 "SGTY" boot header sector (write-protected on Winbond parts), 0x1000-0x1FEFFF image, 0x1FF000 "GNSO" DRAM/boot config; the micro boot cannot reach the CX3 flash). DRAM 128 MB at 0x20000000-0x27FFFFFF (firmware at the top 4 MB). Details: re/reports/isp-firmware.md §R2.2/§R2.6.
- IMX462 runs 4-lane RAW10 891 Mbps/lane, HMAX 1100 (7.41 µs/line) in all modes; 30/60/120 fps by VMAX only (120 fps mode present but never requested by the CX3; the ISP picks it for output size codes 0x69/0x37/0x65/0x66, Round 2); only the IMX462 driver is live (IMX334 + a third driver are dead code).
- ISP → CX3 link: MIPI CSI-2, **lane count from the ISP mode table (4 for every video mode)**, byte clock/D-PHY set chosen by ISP register 01.08 (CX3 writes 3 → 0x90000114 = 0x11C0C); output block 0x600E0000 reads frames from DRAM (Round 2).
- CX3 SPI flash: holds CX3 boot image @0, ISP blob copy @0x60100 (file 0x40080), settings/profile sectors; >= 4 MB, part unknown. A second, separate 2 MB SPI NOR belongs to the ISP (above).
- USB-C orientation mux (MUX_SEL GPIO) in front of the CX3.
- Old note:, no teardown or FCC internal photos found (no radio → likely SDoC, no FCC ID). Descriptors (bulk burst 15, 48 MHz UVC clock) hint at a Cypress FX3 like the Cam Link 4K (FX3 + Lattice ECP5, single SPI flash): unconfirmed.
- Onboard flash stores settings (profile, LED, transfer mode).
- To do: identify chips from the firmware image; photos only if the user opens the case (warranty).

## Board facts inferred from the firmware (2026-12-16, no teardown)
| Item | Inference | Evidence |
|---|---|---|
| CX3 SPI flash | **≥ 4 MB (32 Mbit) serial NOR**, 64 KB block erase (0xD8) and 4 KB sector (0x20) used; part unknown | Firmware uses addresses up to 0x3FE000 (settings) and 0x3F0000 (profile); cx3-firmware.md |
| ISP SPI flash | **separate 2 MB (16 Mbit) serial NOR**, W25Q16-class preferred (Winbond header + write-protect path), also handles GigaDevice 0xC8, 0xF8, SST 0xBF, EON 0x1C, Macronix 0xC2 | ISP micro boot driver, GNSO/SGTY layout; isp-firmware.md R2.2 |
| CX3 boot mode | SPI boot (image at flash 0 = Elgato loader); CX3 datasheet: SPI boot falls back to USB boot (04B4:00F3) when no valid image is found | AN76405 / CYUSB306X datasheet via mod-design.md §4 |
| CX3 ↔ ISP | I2C 0x1F @ 400 kHz, IRQ GPIO 44, reset via CSI XRES, SPI 20 MHz shared with the CX3 flash (GPIO 26 chip select) | cx3-firmware.md §6 |
| USB-C | orientation mux on GPIO 22 (MUX_SEL) | cx3-firmware.md §2 |
| Debug UART | CX3 UART TX only, 115200 8N1 (likely GPIO 48), every app log line; pad location unknown | cx3-firmware.md |
| ISP | ARM946E-S, own DRAM (frame buffers at 0x20000000-0x26xxxxxx ⇒ ≥ 128 MB class), most likely Socionext MBG967 | isp-firmware.md |
Still needs the board: exact flash part numbers and voltage (1.8 vs 3.3 V, matters for a CH341A clip), PMODE strap level, UART TX pad, ISP marking.
