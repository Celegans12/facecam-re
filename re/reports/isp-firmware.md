# Facecam ISP firmware (fw 4.09, "2M" blob) — static RE

Offline study, 2026-12-16. No USB device touched. Input: `work/4.09/trailer.bin` → ISP blob = file 0x40080..0x24307F (`work/isp/isp_blob.bin`, 0x203000 B), at CX3 flash 0x60100. Tags: **V** = verified from code/data (address given), **I** = inferred.

## 1. Summary
- The ISP is a **Fujitsu/Socionext Milbeaut "M-series" camera ISP** with an **ARM946E-S** core (MPU + TCM, ARMv5TE), running **big-endian BE-32** (CP15 B bit set as the first instruction), code mostly **Thumb** (~1100 Thumb vs ~270 ARM prologues). RTOS µITRON-like (SVC 6/7 = lock/unlock), RVCT/ARM compiler, RogueWave C++ runtime. V
- Host interface = the classic **Fujitsu M-xMO "category/byte" I2C protocol** (slave 0x1F, 16 categories × up to 0xA9 bytes, plus 8/16/32-bit **memory read/write** commands) + a GPIO interrupt line. V (both sides).
- Blob = **16 KB micro boot** (ISP flash programmer) + **main firmware** loaded at **0x27C00000** (entry 0x27C00040) + a **150-entry output-mode table** at blob 0x200000. V
- Sensor: **only the IMX462 driver is live**; IMX334 and a third sensor driver are compiled in but the module loop runs once (dead). IMX462 runs **4-lane RAW10, 891 Mbps/lane, HMAX 1100 (7.41 µs/line) in every mode; frame rate set only by VMAX (4500/2250/1125 = 30/60/120 fps)**. So sensor readout is ~8.1 ms per frame at any fps. V (tables), I (clock/datasheet maths).
- Output to the CX3 is MIPI CSI-2 (UYVY or JPEG); the ISP has its own **JPEG encoder** (0x60100000) with IJG quality scaling and a **size-driven quality back-off (×0.9 per frame)**. V
- Hidden/unused: a **120 fps** sensor mode and 120 fps output-mode entries (960×540, 1280×720) that the CX3 never requests; arbitrary ISP memory read/write over I2C; extra categories 0x10/0x11; IMX334 4K / large still modes; gyro (EIS) driver with no callers. Details in §8.

## 2. Blob structure (V)
| Blob offset | ISP address | Size | Content |
|---|---|---|---|
| 0x0000 | **0x01000100** | 0x3840 used (16 KB sent) | **Micro boot**. Word 0 = 0x00008000 (stack top); code at +4: `mrc p15,c1` / `orr #0x80` (BE-32) / `mcr`; PLL setup from strap reg 0x90003000; RVCT scatter-load (region table 0x010002F0): 0x359C B 0x01000320→**0x0 (ITCM)**, 0x84 B →0x4200, zero 0x310 B @0x4284; then `bl 0x50` (ITCM __rt_entry). FIQ vector (0x1C) is an inline byte-receive loop `ldrb sl,[r8]; strb sl,[sb]; add sb,#1; subs pc,lr,#4`. |
| 0x3840-0x3FFF | | | 0xFF fill |
| 0x4000 | **0x27C00000** | 0x40 | Main header: 0xFF, "Jul 14 2022", "14:50:21", **u32 @+0x16 = 0x0062A035** (copied into regs 00.00-00.03 by FUN_27c0dd4a = firmware version/ID), "TST2207141447" @+0x20 |
| 0x4040 | 0x27C00040 | | **Entry** (`isp_reset_entry`): BE-32, mode stacks, TCM region (c9) setup, scatter-load |
| 0x4040-0xC8573 | 0x27C00040-0x27CC4573 | 0xC4534 | RO: code + const data (IQ parameter blocks 0x27C30000-0x27C52000 with "T1280x720@420" labels, sensor tables, JPEG tables, C++ runtime) |
| 0xBB708 | 0x27CB7708 | 0x50 | RVCT region table (V): 0x27CC4574→**0x27D00000** 0xC2C0 (RW, contains ARM code e.g. switch helper copy 0x27D08F78); 0x27CD0834→0x01000000 0xC; 0x27CD0840→**0x00000000** 0x298 (vectors, ITCM); 0x27CD0AD8→**0x00004000** 0x3CC (**category register file**, TCM); ZI 0x27CC4574 len 0x17C7C |
| 0xD4AD8-0x1FFFFF | | | zeros (still downloaded) |
| 0x200000 | **0x27DFC000** | 0x3000 | **Output-mode table**: u16 count 0x96, then 150 × 16 B from +0x10 {size code, format, group (=3, matched against 01.08), width, height, fps, MIPI lanes n, param p} (§7; **corrected in Round 2 §R2.1**) |

- Load base proven by Thumb function-pointer voting (41 hits at blob 0x4000 = 0x27C00000, next best 6) and by the region table. Strings are referenced PC-relative (ADR), not by absolute pointers. V
- Download path (CX3 side, from tools/cx3_isp_cmds.py output and cx3-firmware.md): micro boot via I2C memory-write to 0x01000100; the "2M" stream = CX3 flash 0x64100..0x263500 (blob 0x4000 to 0x400 past the blob end) over SPI in 0x1400-B chunks (CS = CX3 GPIO 26). V
- **The ISP has its own serial NOR flash** (Round 2: settled, see §R2.2; the micro boot also handles Winbond 0xEF, GigaDevice 0xC8, 0xF8, SST 0xBF and EON 0x1C, not only Macronix): the micro boot contains a complete SPI-flash driver (controller at 0x13000000; JEDEC-ID check, Macronix 0xC2 QE-bit path, status write, page program), reads 0x30 B at flash 0 and 0x8C B at flash 0x1FF000, and if flash 0 lacks magic **0x53475954** writes a 0x30-byte boot header there (micro FUN_00001c36). A descriptor with entry **0x27C00040** and size **0x1FF000** is built in micro FUN_00000ccc. The CX3 normally only reads the version from ISP memory **0x18001000** (= flash 0x1000 mapped at 0x18000000 → main image header) and starts the firmware with 0F.12=1; the 2M download happens only when the versions differ. So: ROM boots from ISP flash, micro boot is the ISP-side flash programmer. 0F-category boot commands belong to the ISP boot ROM, not to this blob (main fw cat F has 1 byte).

## 3. Ghidra (V)
Scripts (re/ghidra): `IspSetup.java` (pre: blocks for RO 0x27C00000 read-only, rwload, ITCM 0/0x4000, 0x01000000, RW 0x27D00000 exec, RAM, mode table; names `__ARM_common_switch8` at 0x27C7686C/0x27D08F78), `IspPointers.java`, `FindIspPrologues.java` (ARM + Thumb prologues with TMode), `IspSwitchFix.java` (callfixup `switch8_r3`, decodes the 37 inline switch8 tables = 504 targets), `IspNameStats.java`, `DecompileAll.java`; micro boot: `IspMicroSetup.java`. Helpers: `tools/isp_base.py`, `isp_peek.py`, `isp_dis.py` (capstone BE, run with C:\tools\re-venv), `isp_xref.py` (BL/BLX scan), `isp_dat_resolve.py` (annotates literals).

Rebuild:
```
analyzeHeadless work\ghidra_isp facecam_isp -import work\isp\main_27c00000.bin -loader BinaryLoader -loader-baseAddr 0x27C00000 -processor ARM:BE:32:v5t -scriptPath re\ghidra -preScript IspSetup.java work\isp\isp_blob.bin -postScript IspPointers.java -postScript FindIspPrologues.java -postScript IspSwitchFix.java -postScript IspNameStats.java work\isp\isp_names.tsv -postScript DecompileAll.java work\isp\decomp
tools\isp_dat_resolve.py work\isp\decomp\main_27c00000.bin.c work\isp\decomp\main_annot.c
analyzeHeadless work\ghidra_isp facecam_isp_micro -import work\isp\microboot_01000100.bin -loader BinaryLoader -loader-baseAddr 0x01000100 -processor ARM:BE:32:v5t -scriptPath re\ghidra -preScript IspMicroSetup.java work\isp\isp_blob.bin -postScript FindIspPrologues.java -postScript DecompileAll.java work\isp\decomp_micro
```
Slices: `work/isp/microboot_01000100.bin` = blob[0:0x4000], `main_27c00000.bin` = blob[0x4000:0xD5000], `modetable_27dfc000.bin` = blob[0x200000:].
Result: **main 1878 functions, 1791 decompiled, 78 failed** (mostly switch functions where table bytes overlap mis-disassembled code); **44 % of RO bytes inside functions** (the rest is IQ/sensor/JPEG tables and strings). Only ~40 functions could be named from strings (the firmware has few strings: 979 in 850 KB). **Micro boot: 251 functions, 245 decompiled, 0 failures.** Known gap: `__ARM_common_switch8` switches still decompile as long goto chains; read case targets with `isp_dis.py`. **Round 2 fixed this** (root cause: the switch8 callfixup put Thumb callers into ARM mode): 1590 real functions, 1580/1 decompiled/failed, see §R2.4.

## 4. Chip identification
| Evidence | Address | |
|---|---|---|
| ARM946E-S: CP15 c6 c0-c7 (8 MPU regions), c2/c3 (cacheable/bufferable), c5 op2 2/3 (extended AP), c9 c1 (TCM region), c7 c0 4 (WFI, v5 style); no ARMv6 opcodes (rev/uxtb/ldrex/cps none) | MPU setup: micro 0x0100087C, main 0x27C23CAC (+ a copy in the RW code) | V |
| BE-32 (B bit) set at reset in both images | 0x01000104, 0x27C00040 | V |
| "FujitsuMilbeaut" (0x27CACF9C), "GNSOFujitsuFMSL" + "Power On Reset" log init (s_GNSOFujitsuFMSL @0x27C0ECBA; log buffer 0x27E00000, clock constant 67,200,000) | | V |
| Fujitsu M-series I2C category protocol, slave 0x1F | §6 | V |
| Peripheral map: 0x90000000 chip/clock/PLL (0x90000100-0x128, straps 0x90003000), **0x90001000/1100/1200 GPIO data/dir/func**, **0x70003000 I2C block** (ch0 = host slave, data reg +0x18; sensor masters at +0x20/+0x40/+0x60), 0x70006400 SPI master (gyro), **0x6000xxxx image pipeline** (most-used regs 0x600206xx, 0x60020Axx, 0x600205xx, 0x600098xx…), **0x60100000 JPEG encoder**, 0x6002C000/0x60150000/0x600E0000 output-path blocks, 0x13000000 serial-flash controller (micro boot), DRAM up to 0x28000000 (code at the top 4 MB) | decompile | V (addresses), I (roles except I2C/GPIO/JPEG/flash) |
| No chip-ID string or part number in either image | | V |

**Verdict:** Milbeaut-family Fujitsu/Socionext ISP with ARM946E-S, BE-32. **MBG967 neither proven nor refuted**: nothing in the blob names the part; it fits the e-con TANIA (CX3 + MBG967) lineage that the CX3 code (`CyCx3_Isp_*`) comes from (I). The protocol matches what Linux `m5mols` (Fujitsu M-5MOLS, also slave 0x1F) uses, which is a useful cross-reference.

## 5. Sensor (IMX462)
- Module table 0x27CA358C (0x40 B/module): module 0 = bus 0, **I2C 0x1A** (IMX462), init list 0x27CB22C0 (only "wait 50 ms"), mode list 0x27CB3048 (0x68 B/mode). `s_MODULE0_SENSOR_INIT` 0x27C4D2DA loops `iVar6 < 1`: **only module 0 is initialised**; module-1 init 0x27C5D7B4 (IMX334 driver, `IMX334_UPDATE` 0x27C5F1FC, `IMX334_Calc_Tv` 0x27C5F356) and module-2 init 0x27C60F64 are reachable only from that dead branch (BL 0x27C4D438/0x27C4D444). V
- Register writes go through FUN_27c4d75a (sensor I2C, 75 callers). Lists use {u16 addr, u8 val, pad}; 0xFFFD = delay (ms), 0xFFFF = end. V

| Mode | List | VMAX | HMAX | fps | Readout window (record) |
|---|---|---|---|---|---|
| 0 | 0x27CB22C8 | 4500 (0x1194) | 1100 | 30 | 1944×1098 sensor, crop 1896×1080 |
| 1 | 0x27CB255C | 2250 (0x08CA) | 1100 | 60 | same |
| 2 | 0x27CB27F0 | 1125 (0x0465) | 1100 | **120** | crop 1856×1044 |

Common registers (all three lists, V): 0x3005 ADBIT=0 + 0x3441/42 = 0x0A0A (**RAW10**), 0x3007 WINMODE=0 (1080p), 0x3009 FRSEL=0, 0x3405 REPETITION=0 + 0x3446-0x3455 = 77/67/47/37/3F/FF/3F/37 (the **891 Mbps/lane** timing set of the IMX290 family, I), 0x3407=3 + 0x3443=3 (**4 lanes**), 0x305C-0x305F + 0x3444/45 = 37.125 MHz INCK, 0x300A black level 0x3C, 0x3418/19 Y_OUT 1097. Record field 0x08D9EE20 = 148,500,000 (pixel clock). 1 H = 1100/148.5 MHz = 7.41 µs → active readout ≈ 1098 × 7.41 µs ≈ **8.1 ms in every mode** (I, datasheet-family maths).
- Stream on (`s_SENSOR_STREAM` 0x27C5F9C2): 0x3000=0 (standby off), **wait 50 ms**, 0x3002=0 (master start), **wait 150 ms** (FUN_27c0d328 takes µs). So every stream start costs ≥200 ms in the ISP alone. V
- Mode change `s_IMX462_MODE_CHG` 0x27C5F926 writes the whole 164-register list again (no partial VMAX update). V

## 6. Host command interface (ISP side)
I2C slave state machine **`s_W_0x_0x_0x` 0x27C5D158** (RX) / **`s_R_0x_0x_0x` 0x27C5D538** (TX, data register 0x70003018). Frame `[len, cmd, …]` (V):
| cmd | Frame | Action |
|---|---|---|
| 1 | `05 01 cat byte n` | read n bytes of category register; reply `[n+1, data…]`; reading **00.1C clears the host interrupt** |
| 2 | `len 02 cat byte data…` | write; bounds-checked against the category size, logged "W 0x%X/0x%X=0x%X", then the category hook runs |
| 3 / 5 / 7 | `00 cmd addr32 len16` | **memory read** 8/16/32-bit, any address |
| 4 / 6 / 8 | `00 cmd addr32 len16 data` | **memory write** 8/16/32-bit, any address (len 0 = 64 KB) |
| other | | error status 0xF0/0xF1/0xF4/0xFC |

Categories 0x10 and 0x11 are also accepted for reads via a RAM pointer table at 0x27CC0D50 (not in the main table). V

**Category table 0x27C7FBF0** (12 B: base, size, write hook) and register file in TCM 0x4000-0x43CB (V):
| Cat | Base | Size | Hook | Hook behaviour (V) | CX3 use (cx3-firmware.md) |
|---|---|---|---|---|---|
| 0 System | 0x4000 | 0x1D | 0x27C0DF02 | byte 0x0B (mode) → event 0x17 to task 1 (+FUN_27c4ddc0); byte 0x17 → mode bits → FUN_27c63c60, event 0x18 | 0B mode 1 stop/2 stream/9 still, 10 INT enable, 1C INT factor |
| 1 Output | 0x401E | 0x10 | 0x27C0E018 | byte 0x08 → clock reg 0x90000114 = 0x11807/0x10F07/0x10C07/… and FUN_27c56fbe(code 6/0xB/0xC/0xA) | 01 size code, 03 LDC enable, 07 format (3 UYVY, 0x0A JPEG), 08 |
| 2 Image | 0x402E | 0x24 | 0x27C0E0E4 (returns 0) | values polled | 01 zoom, 0C NR, 20 contrast, 21 saturation, 22 sharpness |
| 3 AE | 0x4052 | 0xA9 | 0x27C0E0E8 | only byte 0x21 (EV comp) applied at once (FUN_27c0dcf6); rest waits for apply byte 0D | 00 lock, 01 metering, 03 speed, 06 flicker, 0A fps mode, 14/15 shutter, 9A ISO |
| 4,5,7,8,9 | 0x40FB/0x40FE/0x41D4/0x41D5/0x41D6 | 3/0x42/1/1/0x7C | 0x27C0E10E-0x27C0E122 (stubs, return 0; Round 2 correction: every category has a hook) | | — |
| 6 AWB | 0x4140 | 0x93 | 0x27C0E116 (returns 0) | | 02 mode, 03, 0C apply, 92 K/100 |
| A | 0x4252 | 0xA9 | 0x27C0E126 | bytes 1,2,5,6 → FUN_27c63ca6/27c63ccc, events 0x72/0x1A/0x1B/0x71 | 0A.02 (boot check) |
| B JPEG/still | 0x42FC | 0x38 | 0x27C0E1A8 (stub) | | 00 still format, 01 still size, 0F max JPEG size |
| C Capture | 0x4334 | 0x0D | 0x27C0E1AC | byte 9 → event 0x10 | 09 capture ack |
| D Misc | 0x4344 | 0x78 | 0x27C0E1DA | 0x00, 0x01 (task 4 ev 0x6B), 0x0E, 0x19 (ev 0x71), 0x33 (ev 0x6E), 0x54-0x57, 0x60 (ev 0x70), **0x6D = GPIO 0x90001000 bit 2**, 0x6E-0x77 switch | 00 ISP colour bars, 1D sensor colour bars, 6F LED, 75 sensor reset release |
| E, F | 0x43BC/0x43CA | 8/1 | 0x27C0E576 / 0x27C0E57A (stubs) | | (0F.xx = ROM/micro boot, §R2.2) |

- Defaults (FUN_27c0dd4a, V): 00.0B=1, **00.10=0xFF** (all INT sources enabled), **01.01=0x48 (1080p60)**, 01.07=3 (UYVY), 0B.00=1, **0B.01=100** (Round 2 correction: 0B.01 is the **still size code** fed to the still lookup in `mode_params_from_catregs` 0x27C0D4F6, default 0x64 = 3840×2160; the CX3 writes 0x28. It is not the JPEG quality), 0B.0F-12 = 0x003FFC00 (JPEG size limit, BE)
- **Interrupt to the CX3** (`s_HostInt` 0x27C0DA92, V): if `00.10 & factor`, set 00.1C = factor and drive GPIO **0x9000102C bit 4** high; cleared by reading 00.1C (`s_HostInt_Clear` 0x27C0DA72). CX3 side = GPIO 44 rising edge.
- Write hooks post events with FUN_27c0eac8(task, event) → message to µITRON task (FUN_27c70400). Most image settings are just stored and picked up by the IQ tasks.

## 7. Image pipeline, output, latency
- **Output-mode table** 0x27DFC000 (looked up by FUN_27c0d38c with (size code, format)): the CX3's codes resolve exactly: 0x68 960×540@30, 0x24 @60, 0x21 1280×720@30, 0x25 @60, 0x28 1920×1080@30, 0x48 @60 (format 3) and the same codes under format 0x0A (JPEG). V. The table also lists 0x69/0x37 960×540@120, 0x65/0x66 1280×720@120, 3840×2160@12/15, and stills up to 5256×3936.
- **JPEG encoder at 0x60100000** (V): FUN_27c5c2ca configures it, FUN_27c5c23e writes Annex-K luma/chroma tables (0x27CACA6B/0x27CACAAB) scaled by the IJG quality curve (16.16 table 0x27CACAEC: 50/Q … ) into 0x60100100/0x60100140/0x60100180. When the coded size exceeds the limit `0x60100F24 × 512` (I: per frame, limit derived from 0B.0F = 0x1FFE00 written by the CX3), quality is multiplied by **0.9** (constant 0x3FECCCCCCCCCCCCD) and the tables are rewritten (FUN_27c5c2ca block ending at LAB_27c5c5e0). Frame size, not a fixed Q, drives the MJPEG stream. (Round 2: 0B.01 is not the quality; the starting quality source is still open.)
- **Output link**: MIPI CSI-2 to the CX3 (CX3 configures 4-lane CSI receive; JPEG frames are carried as a 1008×1040 YUV-sized frame, cx3-firmware.md). Output-block enables at 0x6000000C/0x6000320A/0x60000018 (FUN_27c556f2), 0x6002C018 (FUN_27c557d4), 0x60150018/0x600E0160 (FUN_27c557fc). V (writes), I (roles).
- **Frame buffering: resolved in Round 2 (§R2.1).** The field-6 candidate was wrong: n is the **MIPI CSI-2 lane count** (n−1 goes to 0x600E0002 bits 15:14). The pipeline is frame-store based: double-buffered RAW store + double-buffered YCC store in DRAM (+ a JPEG/aux pair). The CX3 itself has no frame buffer (cx3-firmware.md), so ISP buffering + JPEG + USB is the whole device latency.
- **Lowest-latency settings (I):** 60 fps (frame period 16.7 ms; readout is 8.1 ms in all modes, so 30 fps only adds waiting, not faster readout); UYVY avoids the JPEG encode stage but 1080p UYVY needs ~250 MB/s (USB 3 only); keep AE mode at fixed frame rate (03.0A = 4, CX3 per-mode flag) so exposure cannot stretch frames; avoid stream restarts (≥200 ms sensor delays + mode-list rewrite).
- AE: APEX-style (log strings "Base SV:%f", `IMX334_Calc_Tv`, gain "setAGainCode/setDGainCode"), "kando" (sensitivity) R/B calibration, flicker 50/60 via 03.06; AWB via cat 6. Still capture state machine "cyrus STT" (Zsl_Start, Cap_Start, full_Start, PreFlash) for the still path (00.0B=9). V (strings/code), algorithm details not traced.

## 8. Hidden / unused features
| Feature | Evidence | Status |
|---|---|---|
| **120 fps** IMX462 mode (VMAX 1125) + output entries 960×540@120 and 1280×720@120 (UYVY) | 0x27CB27F0, 0x27DFC060/70/C0/D0 | V present; never requested by the CX3 (only 0x68/0x24/0x21/0x25/0x28/0x48). Round 2 (§R2.5): size codes 0x69/0x37/0x65/0x66 switch the IMX462 to the 120 fps list (V, 0x27C69248-0x27C692E6); UYVY only, no MJPEG 120 entry. Not tested. |
| **ISP memory read/write over I2C** (cmd 3-8, any address) | 0x27C5D158 | V. Allows RAM patching of the running ISP firmware from the CX3 without touching flash (a mod path; the CX3 exposes only cmd 3 at 0x18001000 and cmd 4 for micro boot). |
| Extra read categories 0x10/0x11 | 0x27CC0D50 | V (content unknown) |
| IMX334 (4K) and a third sensor driver | 0x27C5D7B4, 0x27C60F64, `IMX334_MODE_CHG in Full_Start` | V dead (module count 1) |
| Gyro init/calibration (SPI 0x70006400), EIS | `s_Gyro_init` 0x27C54278 has no callers; `Gyro Calib` 0x27C53628 called only from 0x27C53A7E | V no live caller found |
| Large still modes 4128×3096, 5256×3936, 3264×2448… in the mode table | 0x27DFC0F0.. | V data; reachable only via still/IMX334 paths |
| ISP colour bars (0D.00), sensor colour bars (0D.1D), LED (0D.6F), GPIO (0D.6D) | cat D | V (CX3 HID F1/F2 use the first two) |
| Debug log ring at 0x27E00000 ("Power On Reset", every register write logged as "W 0x%X/0x%X=0x%X") | 0x27C0ECBA, 0x27C5D158 | V; readable with I2C memory read (I) |
| LDC (lens distortion correction) enable 01.03, "LDC Error" | | V |

## 9. Open items
1. ~~Count of frame buffers~~ done in Round 2 (§R2.1); still open: exact stage durations (needs a live timestamp read of the log ring or a glass-to-glass test).
2. Event dispatcher of task 1 (event 0x17 = mode change) to time the stop/size/start sequence inside the ISP.
3. Exact part number: compare with Intel's out-of-tree `m10mo` and Samsung `m7mu/m9mo` drivers (same protocol family) for category maps and chip IDs.
4. ~~Whether 0B.01 is the JPEG quality~~: no, it is the still size code (Round 2). The JPEG start quality source (param_1[8] of FUN_27c5c23e) is still open.

## Round 2 (2026-12-16, offline follow-up)

No USB device touched. Inputs: round-1 Ghidra project, new copy `work/ghidra_isp2` (switch fix), decompiles `work/isp/decomp2/main_annot.c` (main) and `work/isp/decomp_micro/micro_annot.c` (micro boot; ITCM addresses, ITCM 0x0 = blob 0x220), public M10MO/M9MO/JC driver sources (Intel/ASUS Moorefield kernel `m10mo.h`/`m10mo_fw.c`, Samsung `m9mo.c`, `jc_v4l2.c`) for the protocol cross-check. V = verified from code/data at the cited address, I = inferred.

### R2.1 Frame buffering and ISP latency (question 1)
**The ISP is frame-store based, not line-synchronous.** Streaming (00.0B = 2) runs the state "cyrus STT full_Start" `s_cyrus_STT_full_Start` 0x27C68DDC (00.0B value → event via the switch at 0x27C0DF2E: 1 → 0x17 stop, 2/10 → 0x13 = full_Start, 3/4/5/9 → 0x0E capture, 7 → 0x08 ZSL, 0xD → 0x16 "Direct"; V). It fixes these DRAM buffers (V, constants written at the start of full_Start):

| Store | Buffers (DRAM) | Toggled by | Role |
|---|---|---|---|
| RAW in | **2**: 0x20000000 / 0x2147CD80 (`DAT_27cc42a4[2]`) | event 0x22 handler in `FUN_27c6c626` (case at 0x27C6C626+, `DAT_27cc4254 ^= 1`): "write pointer" +0x36C → "last complete" +0x378 → "to process" +0x384 on events 0x28/0x29 | sensor RAW10 frame written to DRAM (stride ×5/4, V from the last-line address maths in the same handler) |
| YCC out | **2 pairs**: Y 0x24559B00 / 0x25639B00, C = Y + 0x240000 (0x24799B00 / 0x25879B00) (`DAT_27cc42ac/b4`) | `FUN_27c6bb86` (per processed frame, `DAT_27cc4258 ^= 1`, 64-bit frame counter `DAT_27cc42c8`) | processed image (2048-pixel stride × 1152 lines per plane, I) |
| Aux | **2** × 8 MB: 0x228F9B00 / 0x230F9B00 (`DAT_27cc42bc`) + six small per-frame buffers 0x241F9B00-0x244C9B00 and pairs at 0x27CB73C4/73CC/73D4/73DC | same toggle | I: JPEG bitstream / statistics / reduced images |

Per-frame sequence (V for the code paths, I for the hardware meaning of the event numbers): sensor → RAW store A[i]; event **0x22** (posted by `FUN_27c58b44` from status 0x60000018 bits 7/15 = input frame done) swaps A; events **0x28/0x29** hand the completed RAW frame to the processing pass and `FUN_27c6bb86` arms the next YCC buffer; the pass runs memory-to-memory (RAW DRAM → YCC DRAM); event **0x31** (`s_YO_Error` handler 0x27C582D6, block 0x6002C000 "YO/YI") = YCC frame done (state machine `FUN_27c6c566`). The **MIPI output block 0x600E0000** then DMA-reads a stored frame: `FUN_27c56c54` writes DRAM addresses to **0x600E0028 / 0x600E002C** (Y/C start), size/stride to 0x600E0024/26/34, lanes to 0x600E0002[15:14]; D-PHY timing 0x600E0154-015C from table 0x27CAC9A4 (`out_timing_set` 0x27C56FBE). So output of frame N can only start after its RAW frame is complete *and* its processing pass is complete; for MJPEG the encoder (0x60100000) adds a further memory-to-memory stage.

**Mode-table field meanings (corrects §2/§7):** record at 0x27DFC010 + 16·i = {+0 size code, +2 format (3 UYVY, 0x0A MJPEG, 2/4/8 still/reference formats), +4 group (3; the still lookup matches it against 01.08), +6 width, +8 height, +0xA fps, **+0xC n = MIPI lane count**, +0xE p}. `modetable_lookup` 0x27C0D38C stores n−1 at struct +8; full_Start copies it to the output struct (+0x9E0+0x20) and `FUN_27c56c54` writes it to **0x600E0002 bits 15:14** (n−1 ≥ 2 → 3 = 4 lanes; V). n = 4 for every video mode, 2 for 4K12 (code 0x64) and some big stills, 1 for thumbnails: matches the CX3's 4-lane CSI receiver. p goes to 0x600E0140[11:0] as max(p, D-PHY field) (I: output line/blanking timing); **0D.26-27 (u16) overrides p** when non-zero (`FUN_27c0d386` → `modetable_lookup`, V). **01.08** selects the MIPI byte clock + D-PHY timing set in `cat01_write_hook` 0x27C0E018 (V): 1 → 0x90000114 = 0x10F07/timing 11, 2 → 0x10C07/12, **3 → 0x11C0C/10 (what the CX3 writes)**, else 0x11807/6.

**ISP delay estimate (I; stage durations not measured).** Readout of the RAW frame = 1098 lines × 7.41 µs = **8.1 ms in every mode** (7.7 ms in the 120 fps crop). The processing pass must fit one frame period at 120 fps (same pipeline runs the 1856×1044 120 fps mode, with one feature flag struct +0xA5/+0x129 switched off for fps ≥ 120, full_Start), so ≈ 4-8 ms. Output transmission ≤ one frame period. From start of sensor readout of frame N:

| Mode | RAW store | Processing | JPEG stage | MIPI out of N starts | N fully at CX3 | ≈ frames |
|---|---|---|---|---|---|---|
| UYVY 1080p60 / 720p60 / 540p60 | 8.1 ms | 4-8 ms | — | ≈ 12-17 ms | ≈ 20-30 ms | 1.2-1.8 |
| MJPEG 1080p60 / 720p60 | 8.1 ms | 4-8 ms | ≤ 16.7 ms (I) | ≈ 15-30 ms | ≈ 17-33 ms (JPEG ≪ frame) | 1-2 |
| UYVY 540p120 / 720p120 | 7.7 ms | ≤ 8.3 ms | — | ≈ 10-16 ms | ≈ 15-24 ms | 1.8-2.9 (of 8.3 ms) |
| any 30 fps | 8.1 ms | 4-8 ms (+ up to 1 period if stages are VD-triggered, I) | MJPEG ≤ 33 ms | ≈ 12-40 ms | ≈ 25-60 ms | 1-2 |

Conclusion: the ISP holds **at least one full frame** (RAW store, plus the YCC store before output), so its contribution is ≈ 1-2 frame periods + 8 ms readout; 60 → 120 fps saves roughly a third. Measure before relying on the ranges (glass-to-glass, `tools/latency_flash.py`; or read the timestamped log ring at 0x27E00000 over I2C memory-read, which needs an OK because it is an ISP command).

### R2.2 Flash ownership and the reload path (question 2)
**The ISP's serial-flash controller 0x13000000 drives the ISP's own 2 MB SPI NOR, never the CX3's flash** (V by code + I by wiring, strong):
- The CX3's flash holds the CX3 boot image at 0 (Cypress "CY") and the ISP blob at 0x60100; the CX3 itself reads it in 0x1400-B chunks (GPIO 26 = 1) and pushes each chunk to the ISP over SPI (GPIO 26 = 0) (cx3-firmware.md §6). If the ISP's controller were on that chip, the micro boot's first action (below: **erase 0x1000-0x1FFFFF**) would erase the CX3 bootloader, app and the very ISP image the CX3 is still streaming, the ISP ROM could never find its "SGTY" header (CX3 offset 0 holds "CY"), and every boot would end in a reload. The shipping design only works with a separate ISP flash.
- The micro boot sends flash opcodes only through 0x13000000 (`FUN_00002a28` read-reg, `FUN_00002ae2` cmd/write-reg, `FUN_00002b78` page program 0x02, `FUN_00002c6e` fast read 0x0B, `FUN_00002d6c` quad read 0xEB; erase 0x20/0x52/0xD8/0xC7, WREN 0x06, WRSR 0x01, RDSR 0x05/0x35, unlock 0x98, RDID 0x9F) (V). The SPI port it receives the image on (0x70006000) is only configured (`FUN_00001f54`/`1fa4`: mode 0x4C rising / 0x44 falling latch, the M10MO `REG_SIO_MODE` values) and read by the FIQ byte loop at ITCM 0x1C (`ldrb`/`strb`) into DRAM 0x20000000; no opcode is ever written to it (V). The main firmware has no 0x13000000 access at all (V, decomp2 search).
- ISP-flash layout (V from micro boot + blob): **0x000000-0x000FFF boot header sector**, 0x30 B "SGTY" (0x53475954) + 'F' 1 'W' 1 + DRAM/PLL words + 0x62CC (built in `FUN_00001c36`); **0x001000-0x1FEFFF image** (= blob 0x4000-0x201FFF: main fw + mode table; ROM loads flash 0..0x1FEFFF to **0x27BFF000**, so flash 0x1000 lands at 0x27C00000, read via the 0x18000000 window: CX3's version read at 0x18001000 = image header); **0x1FF000-0x1FFFFF "GNSO" boot config** (0x8C B at blob 0x202000: DRAM timings, entry 0x27C00040, load address 0x27BFF000, size 0x1FF000).
- What "offset 0" is for the ISP: its own boot header. The micro boot rewrites it only if (JEDEC maker = **0xEF Winbond**) && (quad mode 2) && (status-1 ≠ 0x64) && (magic missing), then sets **status-1 = 0x64** (SEC=1, TB=1, BP0=1: bottom 4 KB write-protected on W25Q16-class parts, I from the Winbond datasheet) (V, `FUN_00001c36` + `FUN_00002814`). Other makers: QE bit set (0xC2 Macronix via SR bit 6; 0xEF/0xF8/0xC8 via SR2 bit 1; 0xBF SST global unlock 0x98; 0x1C EON), no header write.
- **When the CX3's reload flag 0x5FD00 ≠ 0** (or versions differ), exact sequence (V both sides): CX3 pulses XRES, waits INT, needs 0F.10 = 1 (ROM ready), writes the 16 KB micro boot to ISP 0x01000100 by I2C memory-write, 0F.0C = 0x01000100, 0F.12 = 2 (ROM jumps). Micro boot (`FUN_00001b7a` → `FUN_00001c36`): SFC init, JEDEC/QE, read header + GNSO block, [Winbond-only header repair + protect], **erase ISP flash 0x1000-0xFFFF (4 KB sectors) and 0x10000-0x1FFFFF (64 KB blocks)** (`FUN_00001980`), 0F.4A = 2 → DRAM init, status 0F.10 = 4 + INT. CX3 streams 0x1FF400 B over SPI; after 0x1FF000 B (`FUN_00001ef0`, pointer ≥ 0x201FF000) the micro boot patches the received GNSO block's DRAM fields from the header (`FUN_000019ce`, adjusting its checksum at 0x201FEFFE), programs flash 0x1000-0x1FFFFF in 256-B pages (`FUN_00001abe`), sums 2 MB of flash (`FUN_00001af0`, 16-bit sum into 0F.0A), sets 0F.10 = **5** + INT (`FUN_00001b2e`); if a 16-bit word reached through pointer 0x4268 equals 0x800 and header byte 0x25 is 0xFF, nothing is programmed and status **6** is reported (`FUN_00001b46`; I: compatibility guard). CX3 then clears 0x5FD00 (a CX3-flash write), resets the ISP, ROM boots the new image.
- **Safety answer:** the ISP micro boot cannot write the CX3's flash offset 0 (no wire/opcode path, V/I above). Its destructive scope is the ISP's own flash: every reload erases ISP flash 0x1000-0x1FFFFF first, so a failed download leaves the ISP blank until the next boot, when the CX3 sees a version mismatch and reloads from its own copy at 0x60100 (self-healing as long as the CX3 flash is intact, I). Remaining hazards: HID `EE` writes to category 0x0F while the ROM/micro boot is active can command **chip erase** (0F.06 = 2), sector/block erases or programs on the ISP flash (§R2.3 table) and could clear the boot header; recoverable by a CX3-driven reload only if the ISP ROM still accepts micro boot (I). Never send them.

### R2.3 Category/byte register map (question 3)
Category table 0x27C7FBF0 = 16 × {u32 base, u8 size + 3 pad, u32 hook}; every category has a hook (4-9, B, E, F are `return 0` stubs; corrects §6). Reads: any byte < size; 0x10/0x11 via RAM table 0x27CC0D50. Write path: `s_W_0x_0x_0x` 0x27C5D158 stores, logs, calls the hook. "ISP use" = functions that read/write the byte in decomp2 (`catregs_init_defaults` 0x27C0DD4A = default, `mode_params_from_catregs` 0x27C0D4F6 = read at every mode start, `catregs_update_from_iq` 0x27C0DACE = ISP writes status back, `catregs_save_slot/restore_slot` 0x27C0F6AC/0x27C0F84C = per-mode save). Full per-byte cross-reference: `tools/isp_catrefs.py` → `work/isp/isp_catreg_refs2.txt` (177 bytes referenced directly; bytes reached only through base pointers, e.g. 02.27/02.28, are missing from it). R = host reads, W = host writes, S = ISP writes status.

| Reg | Dir | Default | ISP side (V unless marked) | CX3 use |
|---|---|---|---|---|
| 00.00-02 | R | fw ID bytes from header 0x27C00016 | version | — |
| 00.0B | W | 1 | **system mode**: 1 stop (ev 0x17), 2 / 10 monitor = full_Start (ev 0x13), 3/4/5/9 capture variants (ev 0x0E), 7 ZSL (0x08), 8 (0x0F), 11/12 burst start/end (0x09/0x0A), 13 "Direct" (0x16) | 1 stop, 2 stream, 9 still |
| 00.10 | W | 0xFF | INT enable mask (`s_HostInt` 0x27C0DA92) | 0xED after AE/AWB INT |
| 00.15 | S | 0 | sensor-init status (`FUN_27c0e59e`) | read faked as 7 in CX3 RAM |
| 00.17 | W | 0 | mode bits (0→1, 1→2, 2→4, else &0x37) → `mode_bits_apply` 0x27C63C60 + ev 0x18 = **sensor re-init**, only while 00.0B = 1 | — |
| 00.18 | W | 0 | copied into the mode struct at mode start | — |
| 00.1C | R/S | 0 | INT factor; reading it clears the INT line (GPIO 0x9000102C bit 4) | read after every INT |
| 01.01 | W | 0x48 | **output size code** (mode table +0, and sensor-mode selector §R2.5) | 0x68/0x24/0x21/0x25/0x28/0x48 |
| 01.02, 03, 06, 0C, 0E, 0F | W | 1,0,0,0,0,0 | read at mode start; 01.03 = LDC enable | 01.03 LDC |
| 01.07 | W | 3 | **format**: 3 UYVY, 0x0A MJPEG (per-format buffer limit: 0x0A → 0x1FFE00; others 0x3FFC00/0x62700/0x7FF800/0xFFF00/0xC7D40) | 3 / 0x0A |
| 01.08 | W | 0 | **MIPI clock + D-PHY set** (hook) and still-lookup group | 3 |
| 02.01 | W | — | digital zoom (saved per mode) | CT zoom |
| 02.05, 06, 0A | W | — | read at mode start (I: image options) | — |
| 02.0B | S | — | IQ status | — |
| 02.0C | W | — | noise reduction on/off | XU 18 |
| 02.12 | W | 0 | 1 = lookup by size code only + 0x300000 buffer (alternate/IR path) | only with flag 0x40032e84 |
| 02.20 / 21 / 22 | W | — | contrast / saturation / sharpness (saved per mode) | PU 3/7/8 |
| 02.23 | W/S | — | read by `FUN_27c1e5d0` | — |
| 02.27, 02.28 | S | — | AE / AWB status (polled by the CX3; written through pointers, not in the direct-ref list) | polled |
| 03.00 | W | — | AE lock | XU 25 |
| 03.01 | W | — | AE metering (0 = manual) | XU 8 |
| 03.02-05, 07, 08, 0B | W | — | AE parameters copied at mode start | 03.03 AE speed |
| 03.06 | W | — | flicker 0/1/2 (0x11/0x12 PLF mode) (`FUN_27c0dcde/dcea`) | PU 5 |
| 03.09 | W/S | — | EV/ISO working value (`ae_apply_ev_comp` 0x27C0DCF6) | — |
| 03.0A | W | — | AE frame-rate mode (4 fixed, 0 variable) | from mode table |
| 03.0D | W | — | AE apply strobe (picked up by the AE task) | after every AE write |
| 03.0E, 10, 1E, 32, 3C, 3D, 52 | S | — | AE results (`catregs_update_from_iq`) | — |
| 03.12, 14-15 | W | — | shutter (50 µs units, 03.14 high) | XU 20 / CT 4 |
| 03.21 | W | — | EV compensation, applied at once by the hook | PU 2 (auto) |
| 03.22-25 / 26-29 | S | — | AE current / target value (u32) | XU 26 / 27 |
| 03.2A, 2E, 30, 61, 9A, A0-A8 | W | — | read at mode start; 03.9A = ISO in manual | PU 2 (manual) |
| 04, 05, 07, 08, 09 | — | — | only dumped by `debug_dump_create` (no live use found) | — |
| 06.00, 02, 03, 04 | W | 0,1,2,0x5A | AWB: 02 mode 1 auto / 2 manual, 03 preset | PU 0xA/0xB |
| 06.05, 06, 08, 0A | S | — | AWB results | — |
| 06.0C | W | — | AWB apply strobe (`FUN_27c0dd22`) | after WB writes |
| 06.10, 14 | W | — | read at mode start | — |
| 06.92 | W/S | — | WB temperature K/100 | PU 0xA |
| 0A.00 | W | 1 | copied per mode (`FUN_27c0da48`) | — |
| 0A.01 | W | 0xFF | hook: value table → `FUN_27c63ccc`, events 0x72/0x1A/0x1B/0x71 | — |
| 0A.02-04, 06 | W/S | — | hook (ev 0x1A/0x1B/0x71); written back by IQ | 0A.02-03 read as "checksum/version" |
| 0A.1A, 30, A0-A8 | W | — | per-mode parameters | — |
| 0B.00 | W | 1 | still format (still lookup) | 0 |
| 0B.01 | W | 0x64 | **still size code** (not JPEG quality) | 0x28 |
| 0B.0F-12 | W | 0x3FFC00 | JPEG frame-size limit (BE u32) | 0x1FFE00 in MJPEG |
| 0B.18, 2C, 2D | W | — | per-mode still parameters | — |
| 0B.37 | S | — | IQ status | — |
| 0C.09 | W | — | capture transfer ack → ev 0x10 | 1 after capture INT |
| 0C.0C | S | — | capture status | — |
| 0D.00 | W | — | ISP colour bars | HID F1 |
| 0D.02, 3F-46, 63 | W | — | read at mode start | — |
| 0D.07, 08, 36, 50 | S | — | ISP status words (`FUN_27c0e58a/590/596/59e`) | — |
| 0D.0C, 18, 33-3A, 54-57, 60-62 | W | — | hook cases (events 0x6B/0x6E/0x70/0x71, see §6) | — |
| 0D.1D | W | — | sensor colour bars | HID F2 |
| **0D.26-27** | W | 0 | **override of mode-table p** (output timing) | — |
| 0D.6D | W | — | GPIO 0x90001000 bit 2 | — |
| 0D.6E-77 | W | — | LED / sensor-reset / IR-LED switch cases | 6F LED, 75 sensor reset |
| 0E.02, 04, 06 | S | 0 | written by `FUN_27c0dd28` | — |
| 0F.00 (main fw) | — | — | 1 byte, stub hook | — |
| 0x10, 0x11 | R | — | read-only RAM tables (pointer table 0x27CC0D50) | — |

**Category 0x0F in the ROM/micro boot** (the "FlashROM-writer" category; micro boot table ITCM 0x34DC: only cat 0xF exists, 0xD4 B at TCM 0x4000, shadow 0x40D4; V, and **identical to the `REG_FLASH_*` map in Intel's M10MO driver**):
| 0F. | Meaning (micro boot function) |
|---|---|
| 00-03 | flash address (`REG_FLASH_ADD`) |
| 04-05 | byte count (`REG_FLASH_BYTE`) |
| 06 | erase: 1 = 4 KB sector 0x20, **2 = chip erase 0xC7**, 4 = 64 KB 0xD8, 8 = 32 KB 0x52 (`FUN_00001284`) |
| 07 | 1 = program from RAM (`REG_FLASH_WRITE`) |
| 09 | checksum/read request; 0A-0B = 16-bit sum (`REG_FLASH_CHECK/SUM`) |
| 0C-0F | start address (default 0x27C00040; CX3 writes 0x01000100) |
| 10 | status: 1 ROM ready, 3 DRAM error, 4 micro boot ready, 5 image programmed, 6 image rejected |
| 12 | 1 = DRAM init, load flash → DRAM and jump to 0F.0C; 2 = jump to 0F.0C at once; 3 = DRAM init only (`REG_CAM_START`) |
| 13 | SIO/port sub-mode used when the strap (0x90003000 bits 12:11) = 1 (I) |
| 14-17 / 18-1B | DRAM load address / size (0x1FF000) |
| 1C-21 | PLL dividers/multipliers |
| 48-49 / 4A / 4B | SDRAM config / RAM start (1 SRAM, 2 SDRAM init) / SIO mode 0x4C or 0x44 |
| 51 | reload GNSO config from flash 0x1FF000 |
| 52 / 53-54 / 55 | flash status register number (1/2) / value / operation 1 OR, 2 AND, 3 read (`FUN_000011f0`) |
| 58 | send this raw one-byte opcode to the flash (`FUN_000029ea`) |
| 57 | 1 = memory-map the flash at 0x18000000 (`REG_FW_READ`; the CX3's version read) |
| 5A | SFC clock/mode |
| 60-D3 | DRAM controller timing words |

### R2.4 Coverage and names (question 4)
Root cause of the round-1 gaps: Ghidra's `switch8_r3` callfixup sets TB from r12 and put Thumb callers into ARM mode, so case targets were decoded as ARM and overlapped Thumb code. New scripts (re/ghidra): `IspSwitchFix2.java` (fixup with TB = 1), `IspSwitchOverride.java` (jump-table overrides for all 36 switch8 sites), `IspMoreFunctions.java` (functions from call refs + raw BL scan, coverage stats), `IspDropDataFunctions.java` (removes 297 bogus functions in the data area 0x27C80000-0x27CC4573), `IspApplyNames2.java` (names from `re/isp_names2.tsv`), helpers `IspDecompSome.java`, `IspDiag.java`.

| | Round 1 | Round 2 |
|---|---|---|
| Functions | 1878 | **1590** (297 bogus data "functions" removed, 9 real ones added) |
| Decompiled / failed | 1791 / 78 | **1580 / 1** (the one failure is junk in the data area) |
| goto lines / C lines | 9378 / 139,965 | **1366 / 90,228** (switches are real `switch` statements) |
| Code region 0x27C00040-0x27C7FFFF in functions | 59.1 % | 59.2 % (rest = IQ parameter blocks 0x27C30000-0x27C52000) |
| Disassembled instruction bytes in functions | — | **97.3 %** |
| RO bytes in functions | 44.0 % | 38.6 % (lower on purpose: the removed "functions" were data) |

Rebuild (on a copy of the round-1 project):
```
analyzeHeadless work\ghidra_isp2 facecam_isp -process main_27c00000.bin -noanalysis -scriptPath re\ghidra -postScript IspSwitchFix2.java -postScript IspSwitchOverride.java -postScript IspMoreFunctions.java -postScript IspApplyNames2.java work\isp\isp_names2.tsv -postScript IspDropDataFunctions.java -postScript IspMoreFunctions.java dry -postScript DecompileAll.java work\isp\decomp2
python tools\isp_dat_resolve.py work\isp\decomp2\main_27c00000.bin.c work\isp\decomp2\main_annot.c
```
51 new names (`re/isp_names2.tsv`, each with V/I evidence), e.g. V: all 16 category hooks, `i2c_master_xfer` 0x27C4D75A (3 sensor I2C masters), `host_i2c_slave_init` 0x27C5D0A4, `rtos_post_event` 0x27C0EAC8, `log_printf` 0x27C0EEBE, `delay_us` 0x27C0D328, `modetable_lookup` 0x27C0D38C, `mode_params_from_catregs` 0x27C0D4F6, `catregs_init_defaults` 0x27C0DD4A, `catregs_save_slot/restore_slot` 0x27C0F6AC/0x27C0F84C, `debug_dump_create` 0x27C05AF4, `pipe_error_handler` 0x27C58476 ("PCH0..6 Error"), `mipi_out_set_datatype_mode` 0x27C555F0, `jpeg_config` 0x27C5C2CA, `jpeg_write_qtables` 0x27C5C23E, `imx462_set_gain` 0x27C5F6CC; I: `jpeg_rate_quality_calc` 0x27C5C4E8, `jpeg_frame_end_rate_ctrl` 0x27C5C57E, `out_timing_set` 0x27C56FBE, `out_resize_config` 0x27C56E0C, `out_path_config` 0x27C56770, `pipe_ctrl_phase` 0x27C55A00, `sensor_gain_split` 0x27C62AB6, `mode_bits_apply` 0x27C63C60. Named in this report (not yet in the tsv): `s_cyrus_STT_full_Start` state dispatcher `FUN_27c6348e` (events 6/7/0xE/0x11/0x13/0x16/0x17/0x18/0x20), per-frame YCC set-up `FUN_27c6bb86`, frame event handler `FUN_27c6c626`, frame state machine `FUN_27c6c566`, MIPI output programmer `FUN_27c56c54`, input-frame-done ISR `FUN_27c58b44`, sensor init `s_SENSOR_INIT` 0x27C62EB8. AE/AWB algorithm cores remain unnamed: they reach the register file through base pointers.

### R2.5 120 fps and hidden modes (question 6)
- **Sensor-mode choice is by size code alone** (V, full_Start 0x27C69248-0x27C692E6, single-sensor branch): 01.01 ∈ {0x28, 0x21, 0x68, 0x49, 0x29, other} → IMX462 list 0 (30 fps, VMAX 4500); {0x48, 0x25, 0x24, 0x08, 0x43} → list 1 (60 fps, VMAX 2250); **{0x66, 0x69, 0x37, 0x65} → list 2 (120 fps, VMAX 1125, crop 1856×1044)**.
- Output records (V, table 0x27DFC010): format 3: **0x69 → 960×540@120 (p 1000)**, 0x37 → 960×540@120 (p 300), **0x65 / 0x66 → 1280×720@120 (p 300)**, n = 4 lanes. Format 2 (reference) 0x69 → 1284×720@120. **Format 0x0A (MJPEG) has no 120 fps record**: 0x69/0x37 with 01.07 = 0x0A give 1284×720@30 / 1440×1080@30 output records while the sensor still runs 120 fps; 0x65/0x66 with 0x0A match nothing (struct keeps stale values). Do not combine them.
- **What the CX3 must send for 120 fps** (same sequence as `CyCx3_Isp_SetResolution` 0x40010D58, values only): 00.0B = 1 (stop) → 01.01 = **0x69** (540p120) or **0x66** (720p120, 1280 wide) or 0x65 → 01.07 = **3** → 01.08 = 3 → 03.0A = 4 (fixed-rate AE; exposure must stay ≤ 8.3 ms) → 00.0B = 2 (stream, ev 0x13). The CX3 4.09 image already has matching entries (0x40032720 = 0x69/3, 0x40032768 = 0x66/3, mod-design.md §1): this settles mod-design's open point "does the ISP switch the sensor to the 120 fps list" (yes, V statically).
- Path capacity (I): ISP side has a dedicated ≥ 120 fps branch in full_Start (feature flags +0xA5/+0x129 off), uses the same 4-lane MIPI clock set (01.08 = 3); 720p120 UYVY = 221 MB/s, below 1080p60 UYVY (249 MB/s) that already runs on the same link, so MIPI is not the limit; CX3 needs the 24-bit GPIF (mod-design §1.3). MJPEG 120 needs a new ISP output record (ISP firmware patch).
- Other hidden output modes (V data, I usefulness with the 2 MP IMX462 — larger ones are upscales or need the dead IMX334/third driver): UYVY 3840×2160@12/15 (0x64/0x88/0x43, 2 or 4 lanes), 4128×2322@9, 5256×3936@4, 5256×2952@6; 2:1 panoramic set (codes 0x01-0x06: 1920×960@30, 2688×1344@30, 2880×1440@18, 3840×1920@15, 5376×2688@8) in formats 3/4/8/0x0A; 640×360/480/640, 1440×1080, 1920×1280/1440; still formats 2/4/8 up to **5256×3936** (≈ 21 MP) and 4128×3096 (13 MP) — the sizes of the IMX230 (21 MP) / IMX258 (13 MP) sensors of Socionext's CX3 + MBG967 "TANIA" reference kit (I: the mode table is inherited from that reference design).

### R2.6 Chip identity (question 5)
- **Family: Fujitsu M-xMO (Milbeaut "M-series" camera ISP), M10MO-class ROM interface (V by match).** Public driver sources match our firmware exactly: Intel/ASUS `m10mo.h` (2014) "Category F_Flash" register numbers = our micro boot's 0F map (§R2.3); `m10mo_fw.c`: I2C 0x1F, flash window 0x18000000, SDRAM buffer 0x20000000, 2 MB image, `0x13000005 ← 0x7F` "flash controller" (our `FUN_00002a08` writes 0x13000005 = 0x7F), SIO mode 0x4C/0x44, GPIO port registers 0x90001000/1100/1200; Samsung `jc_v4l2.c` / `m9mo.c`: micro ("SIO loader") pushed to **0x01000100**, `0x27C000xx` addresses. These addresses identify the architecture, not one part.
- **Most likely part: Socionext MBG967 ("M-12MO")**, medium confidence (≈ 65 %, I): it is the M-series part Socionext sold with the Cypress CX3 for UVC cameras (PR 2017-07-19 "MBG967 IoT series", CX3 + MBG967 RDK = e-con/Cypress "TANIA" kit, Sony IMX230/IMX258, 21 MP stills, 4K2K, YUV + MJPEG), its MIPI-Tx is 4 lanes up to 1.5 Gbps (PR 2016-01-06), and our mode table carries the TANIA sensor sizes. Against: Socionext describes MBG967 as "dual ARM"; we see one ARM946E-S (a second core may be unused, I). Alternative: M10MO (≈ 20 %). No Facecam teardown or chip marking was found (2026-12-16 search); a board photo would settle it.

### R2.7 Corrections to earlier text (applied above)
mode-table field 6 is the MIPI lane count, not a buffer count; 0B.01 is the still size code, not JPEG quality; categories 4-9, B, E, F do have (stub) hooks; flash ownership settled (separate ISP flash, Winbond/other makers, not Macronix-only); round-1 coverage numbers superseded (§R2.4).

## Round 3 (2026-12-16, offline: RTOS, pipeline blocks, AE/AWB)

No USB device touched. Inputs: `work/isp/decomp2/main_annot.c` (round-2 decompile, Ghidra project `work/ghidra_isp2` unchanged), `tools/isp_dis.py` / `isp_peek.py`. New names: **`re/isp_names3.tsv`** (421 new + 4 renames of round-2 names, each with V/I evidence). V = verified at the cited address, I = inferred.

### R3.1 Kernel, tasks and interrupts (goal 1)
**OS: a small custom kernel, not µITRON** (V). No µITRON service calls or object IDs; the whole kernel is ~10 functions:

| Part | Address | Behaviour (V) |
|---|---|---|
| Task table | 0x27C7FBB8 | 7 × {entry, stack size}; stacks carved from 0x01000620 (on-chip SRAM) |
| `rtos_start` | 0x27C0E5C4 | builds 7 contexts (`rtos_task_init_context` 0x27C703C0, CPSR 0x5F ARM / 0x7F Thumb, i.e. tasks run in SYS mode), 32-entry mailbox per task (0x8C B each at 0x27CCB7E4), starts task 0 (`rtos_task_first_switch` 0x27C7042C) |
| States | 0x27CCB7C8[7] | 1 waiting, 2 ready, 4 running; current task 0x27CC0DE2 |
| `rtos_schedule` | 0x27C0E7AC | picks the **lowest-numbered ready task = highest priority**; from IRQ context it only sets the switch request 0x27CC0DE0 |
| Messages | `rtos_post_event` 0x27C0EAC8 (task side), `rtos_isr_send_message` 0x27C0EA60 (ISR side), `rtos_wait_message` 0x27C0E970 (**renamed**: round 2 called it `rtos_post_event_sync`; it is the blocking receive) | one u32 message = event number; no event flags, semaphores or timeouts; `rtos_sleep_ms` 0x27C0EBB4 = software timer + wait for message 1 |
| Lock | SVC 7 / SVC 6 | IRQ disable / restore (SWI handler ITCM 0x100; SVC 8-14 = cache/write-buffer maintenance) |
| Context switch | IRQ exit → 0x27C70498 (ARM) | IRQ vector (ITCM 0x50) reads the GIC IAR, calls handler table 0x27CC70A4[irq], writes EOI; if 0x27CC0DE0 ≠ 0xFF it saves the interrupted task and resumes the chosen one |
| Idle | `rtos_idle` 0x27C0E78C | WFI loop when nothing is ready |

**Tasks** (priority = index, 0 highest; V entry/stack from the table, roles V from code):

| # | Entry | Stack | Role | Woken by |
|---|---|---|---|---|
| 0 | `task0_host_cmd_main` 0x27C0D36C → `host_i2c_service` 0x27C5D69C | 1.5 KB | **host I2C command handling** (byte state machines `s_W_…`/`s_R_…`, register store, category hooks) | msg 2 from `host_i2c_isr` 0x27C5D706 (IRQ 0x83) |
| 1 | `sys_task_main` 0x27C63874 | 1.5 KB | **system / stream state task**: `host_if_init`, sensor init, then every pipeline event via `stt_event_dispatch` 0x27C6348E ("cyrus STT" states) and `full_start_event_handler` 0x27C6CC7E: sensor readout events, processing-pass kick, MIPI output, JPEG stream state machine, exposure writes, AF hand-offs | all ISRs (events 0x22-0x5B), category hooks, other tasks |
| 2 | `af_task0` 0x27C734FA | 1.5 KB | contrast **autofocus** for sensor module 0 (lens DAC `vcm_write_dac` 0x27C52ECE) | msgs 0x22/0x69/0x6A from task 1; posts 0x58 |
| 3 | `af_task1` 0x27C755CC | 1.5 KB | same for module 1 (dead second sensor) | posts 0x59 |
| 4 | 0x27C6DC14 (not a Ghidra function) | 1.5 KB | relay: msg 0x6B/0x6C from the cat-D hook → busy flag 0x27CC4368, posts 0 / 0x6D to task 1 | cat0D hook |
| 5 | `ae_task` 0x27C712AE (Ghidra label `s_POSIX_12ae` was a misread string) | **4 KB** | **auto exposure** (soft-float) | msg 99/100 from `aeawb_trigger_monitor` 0x27C6CBEE; posts 0x56/0x57 |
| 6 | `awb_task` 0x27C2250A | 1.5 KB | **auto white balance + colour matrix** | msg 0x66/0x67/0x68; posts 0x5A/0x5B |

On the Facecam the IMX462 module entry has lens-driver I2C byte 0xFF (0x27CA358C: `00 1A FF FF`), so the AF tasks have no lens to drive (I: idle). Sensor readout, the processing pass, MIPI output and JPEG encode are **hardware engines driven by ISRs + task 1**, not separate tasks. AE and AWB run in the two lowest-priority tasks.

**Interrupt controller: ARM GIC-style** (V): CPU interface 0xFFF90000 (CTLR, PMR 0xFF, BPR 7, IAR +0xC, EOIR +0x10), distributor 0xFFF91000 (set/clear-enable +0x100/+0x180, clear-pending +0x280, priority +0x400 all 0, targets +0x800, config +0xC00 = 0x55555555), 160 lines; `irq_set_handler` 0x27C0D02E, `gic_irq_enable` 0x27C0CFDE. Exceptions other than IRQ/SWI hang (ITCM 0xD8/0xDC/0xE0). Handlers installed in `host_if_init` 0x27C63600 / `tick_timer_init` 0x27C0F5A0:

| IRQ | Handler | Source (status register) | Events → task 1 | Meaning |
|---|---|---|---|---|
| 0x31 | `tick_timer_isr` 0x27C0F576 | timer 0xFFF70100 block | 0x55 | system tick (+ D-cache clean and bus sync 0x60068000 in `tick_cache_sync` 0x27C0F540) |
| 0x89 | `swtimer_isr` 0x27C0D260 | 64-bit timer 0x90002000 (67.2 MHz) | callbacks | software timers (sorted list 0x27CCB178); e.g. 0x27C6C61A posts 0x23 1 ms after event 0x26 |
| 0x83 | `host_i2c_isr` 0x27C5D706 | I2C slave 0x70003000 | msg 2 → task 0 | host command bytes |
| 0x84-0x86 | 0x27C4D71E/32/46 | sensor I2C masters | — | `i2c_master_xfer` completion |
| 0x73 | `sen_frame_end_isr` 0x27C58B44 | 0x60000018 bits 7/15, 5/13 | **0x22** | sensor frame fully received |
| 0x60 | `pipe_frame_isr` 0x27C58678 (code label) | MIPI RX 0x60002C00/2D00 +0xC; PCH0-6 0x60003000-0x3600 +0x12; 0x60008900; **0x60004200 +0x12 bit 11**; 0x60006000 +4/+6; 0x60005700; 0x60001100 | 0x24/0x25 (RX0 frame start/end, VD), 0x26/0x27 (RX1), **0x29** (PCH0+1 RAW written), **0x28** (PCH2), 0x2B (PCH4+5), 0x2C (PCH6), 0x2D/0x2E (RAW read DMA), **0x3B/0x3C (AE/AWB statistics DMA done; "AE Error" if 0x60004222 bit 15)**, 0x3D/0x3E (contrast evaluator 0x60006000 = AF), 0x31/0x32 | main pipeline ISR (V: disassembly 0x27C58A30-0x27C58AAC for 0x3B-0x3E) |
| 0x61 | `yo_pass_isr` 0x27C582D6 | YO 0x6002C004 | 0x2F/0x30, then **0x31/0x32** | processing pass finished, YCC frame stored; copies the Y histogram |
| 0x6A | `mipi_out_isr` 0x27C584C2 (code label) | 0x600E000A/8 | 0x35/0x36 (0x37/0x38) | frame sent to the CX3; next of 3 output descriptors armed |
| 0x63 | `jpeg_frame_end_rate_ctrl` 0x27C5C57E | 0x60100Fxx | **0x4B/0x4C** | JPEG encode done (or re-start with ×0.9 quality, R3.5) |
| 0x67/0x68 | `img6011_isr` 0x27C5C0E2 | 0x60110004 / 0x60120004 | 0x43-0x47 | image DMA/resize engines (still/thumbnail path) |
| 0x62 | `dma2d_isr` 0x27C5D030 | 0x600B000C | 0x4D-0x50 | 2-D copy engine |
| 0x6C | `xch_dma_isr` 0x27C54DD8 | 0x600C0010/12 | 0x48-0x4A | "XCH0" DMA |
| 0x6E | 0x27C5CB3C (label) | 0x60080000 | 0x42 | "SPR" unit |

**Second program at 0x27D00000** (V copy, I role): the 0xC2C0-B "RW" region that the reset code copies to 0x27D00000 is a separate program with its own start-up, MPU set-up (DRAM region at 0x20000000), GIC init and handler table (IRQs 0x2F and 0x75), WFI idle loop and C runtime; its application code (0x27D00800-0x27D06000) works on 16×16 blocks with a pool allocator. The main core never calls into it (only the copy in `isp_reset_entry` / 0x27C000C0 references it) and never sets GIC targets (`gic_set_target` 0x27C0D004 has no callers). I: firmware for a second ARM core (fits Socionext's "dual ARM" MBG967 description), started by hardware or not at all; no inter-core messages found.

### R3.2 Image pipeline blocks (goal 2)
Block bases from every literal 0x6000xxxx-0x601Fxxxx in the main image plus the decompile. Roles V where register contents prove them, otherwise I.

| Base | Role | Programmed by | Tag |
|---|---|---|---|
| 0x60000000 | sensor-input top: soft reset, lane count (+0x04), Bayer phase (+0x48), input-frame IRQ (+0x18) | `pipe_hw_init` 0x27C54EA0, `sen_input_path_select` 0x27C556F2, `mipi_rx_init` 0x27C5540A | V |
| 0x60002C00 / 0x60002D00 | **sensor-side MIPI CSI-2 receivers 0/1** (data type +0x12; **corrects round 2**: `mipi_out_set_datatype_mode` 0x27C555F0 is `mipi_rx_set_datatype`) | `mipi_rx_init`, `mipi_rx_set_datatype` | V |
| 0x60002E00 | input line counter | pipe_hw_init | V regs |
| 0x60001400 / 0x60001500 | input crop / line split for the two RAW write paths | `sen_crop_mode_set` 0x27C55896 | V regs, I role |
| 0x60008500, 0x60009000, 0x60009400 | two identical RAW pre-processing banks on the input side (defect / pre-filter, I) | `pipe_setup_60009` 0x27C58F2C | V regs, I role |
| 0x60003000/3100/3200/3600 | **PCH0/1/2/6: RAW → DRAM write DMA** (packed RAW10 = stride ×1.25, or knee-compressed / 16-bit) | `raw_wdma_ctrl` 0x27C55A00 (renamed from `pipe_ctrl_phase`) | V |
| 0x60003400/3500 + window 0x60008600 | PCH4/5: reduced-window dump to 0x27A72500.. (double-buffered) | `stat_raw_capture_config` 0x27C5800A | V regs, I use |
| 0x60008900 → SRAM 0x60015000 | **Bayer luminance histogram** (weights 77/75/75/29), copied to RAM 0x27CC7500 while the RAW frame is written | raw_wdma_ctrl; ISR 0x60 | V |
| 0x60005700 | **RAW read DMA of the processing pass** (stored RAW frame → pass) | `pass_start` 0x27C56366 | V |
| 0x60001100 | pass input timing / start (W×H, start bits) | pass_start | V regs |
| 0x60001B00 (+0x60002000/2200 offset adders) | **optical-black level** per channel (sensor black 0x3C ×4, gain-interpolated) | `black_level_set` 0x27C57D64 | V regs, I role (strong) |
| 0x60002400 (+ read DMA 0x60005400/5500) | **lens shading, grid type**; strength reduced with gain | `lsc_grid_config` 0x27C57146, `lsc_strength_by_gain` 0x27C58BE8 | V regs, I role |
| 0x60002440 + LUT banks 0x60011000/0x60011800 | **radial shading**, 1024-entry ping-pong LUT | `radial_shading_lut_load` 0x27C58D6A | V |
| 0x60002500 | **WB / digital gain** R, Gr, Gb, B (8.8) = per-mode WB gains × global digital gain from a 3/4-entry delay line (0x27CC2B68) | pass_start | V |
| 0x60002600 | two window rectangles (role open) | `pipe2600_*` 0x27C55662.. | I |
| 0x60002700 + DMA 0x60004200 | **AE/AWB block statistics**: grid origin, block size, up to 64×64 blocks, thresholds, clip 0xFF00, RGB→YCbCr matrix 38/75/15, −22/−42/64, 64/−54/−10 (BT.601 ×128); results DMA'd to 3 planes at 0x60004230/34/38 | `aewb_stats_config` 0x27C57362, `aewb_stats_geometry` 0x27C6EDFC | V |
| 0x60013000 / 0x60013400 | stats sub-window + 4 result words read by the CPU | aewb_stats_config, `stats_win_read` 0x27C5763A | V |
| 0x60006000-0x60006300 | 3-channel contrast/edge evaluator (AF; events 0x3D/0x3E) | `af_eval_config` 0x27C5764E | V regs, I role |
| 0x60009800 | **Bayer core of the pass ("B2R": NR + demosaic)**, ~200 fields from IQ tables, 8-pixel border | `iq_b2r_regs` 0x27C01360, `iq_apply_b2r` 0x27C02992 | V regs, I role |
| 0x60020000-0x60020C1A (+ LUTs 0x60022000/2600, 0x60023000, **0x60024000 512-point**, 0x60025400) | **RGB/YC processing**: colour matrix / YC sub-units 0x100-0xC00, **gamma** (512-point LUT, I strong), tone/gain-by-level LUT 0x60023000 (4.12) | `iq_apply_yc_blocks` 0x27C04F0A (16 sub-unit writers), `gamma_lut_load` 0x27C00486, `ytone_gain_lut_set` 0x27C57CBC | V regs, I roles |
| 0x6002C000 (+ histogram SRAM 0x6002F000) | **YO: YCbCr store of the pass to DRAM**, 128-bin Y histogram → RAM 0x27CC7400 | `out_path_config` 0x27C56770, ISR 0x61 | V |
| 0x6002D000 | small IQ parameter set | FUN_27c029a2 | V regs |
| 0x60080000 | "SPR" unit ("Giji SPR Error") | `spr_config` 0x27C5C928 | V regs, I role |
| 0x600B0000 | 2-D DMA / copy engine | `dma2d_*` 0x27C5CC04.. | V regs, I role |
| 0x600C0000 | "XCH0" DMA | `xch_dma_start` 0x27C54D28 | V |
| 0x600E0000 | **MIPI CSI-2 transmitter to the CX3**: DMA-reads a stored frame (0x600E0028/2C), lanes 0x600E0002[15:14], D-PHY 0x154-0x15C, built-in 8-colour test-pattern table 0x600E0044-0x7C | `mipi_out_set_frame` 0x27C56C54, `mipi_out_start` 0x27C56F2C, `out_timing_set` | V |
| 0x60100000 | JPEG encoder (memory-to-memory from the YCC store) | `jpeg_config`, `jpeg_stream_sm` 0x27C6B40A | V |
| 0x60110000 / 0x60120000 | two image DMA/resize engines (still/thumbnail) | `img6011_*` 0x27C5B738.. | V regs, I role |
| 0x60150000 | D-PHY Tx power/clock bit with MIPI-out enable | out_path_enable_c | I |
| 0x60050000 | "TFR" bus-transfer arbitration tables | `tfr_arbiter_init` 0x27C545DC | V regs, I role |
| 0x60066000-0x60079018 | ~16 DMA/bus engines reset at boot; 0x60068000 = sync channel kicked every tick | `dma_engines_reset` 0x27C6FE40 | V regs, I role |

Not referenced by the main firmware (V, literal scan): 0x60007xxx, 0x6000A-Fxxx, 0x60010xxx, 0x60030000-0x6004FFFF, 0x600A0000, 0x600D0000, 0x600F0000, 0x60130000, 0x60140000.

**Per-frame programming order (video, 00.0B = 2)** (V code order; R2.1 buffers):
1. `stt_full_start` 0x27C68DDC once: geometry → `mipi_rx_set_datatype` → input path / YO on / MIPI Tx off → `stat_raw_capture_config` → `pipe_setup_60009` → `raw_wdma_ctrl`(1) (PCH0/1/2/6, crop, histogram, input IRQ enable) → sensor mode list + stream on.
2. Sensor → MIPI RX → pre-processing banks → **PCH0/1 write RAW frame N to DRAM**; Bayer histogram in parallel.
3. **0x22** (`frame_event_handler` 0x27C6C626): swap RAW buffers, re-arm PCH0/1/2.
4. **0x28/0x29** (RAW write done) → `proc_pass_sm` 0x27C6C566 → **`proc_pass_kick` 0x27C6BB86**: toggle YCC buffers and stats base (0x40000000 / 0x40018000) → `iq_select_bank` 0x27C0038C (gain interpolation) → B2R 0x60009800 → black level → 16 YC sub-units 0x60020000 → tone LUT → SPR → radial + grid shading → **`aewb_stats_config`** → `out_path_config` (YO) → **`pass_start`** (RAW read DMA + WB/digital gain + start).
5. **0x2F/0x31** (YO done): YCC frame N in DRAM; MJPEG: `jpeg_stream_sm` starts the encoder now.
6. MIPI Tx reads the stored frame (or the JPEG bitstream); ISR 0x6A re-arms the next of three descriptors.

**Statistics sources** (V hardware/addresses): block grid (0x60002700/0x60004200 → SRAM 0x40000000 / 0x40018000 ping-pong, three planes) produced during the processing pass of frame N, event 0x3B when the DMA ends → AE and AWB; Bayer histogram (0x60008900 → 0x27CC7500, `hist_raw_reduce` 0x27C20EB2) on the input side; Y histogram (0x6002F000 → 0x27CC7400, `hist_y_reduce_avg` 0x27C20F5E, 10-frame average) at pass end; 4 sub-window words 0x60013400 (`stats_win_read`, used by AE input and flash/still metering).

### R3.3 AE (goal 3, task 5)
Trigger: event 0x3B → `aeawb_trigger_monitor` 0x27C6CBEE: if AE is idle (busy flag 0x27CC4392) copy frame counter, stats words and the AE input block (S+0x18F0, S+0x1F68 → 0x27CCC5A0/0x27CCC6B0 → work 0x27CCC628) and post msg 99 to task 5; **a statistics frame that arrives while AE is busy is dropped** (V).

| Reg | Default | Meaning (V unless marked) |
|---|---|---|
| 03.00 | 0 | AE lock: loop runs only when 0 |
| 03.01 | 1 | metering pattern (4-bit weight maps 0x27C81CFA + idx·0x100); **0 = manual exposure** |
| **03.02** | **18** | **AE target in % of full scale**; 03.26-29 = 03.02/100 × 65536 = **11796** (XU 27) = 18 % grey |
| 03.03 | 0 | AE speed 1-100 (0 or > 100 = 100 + extra fast step) |
| 03.06 | 2 | flicker: low nibble 1 = 50 Hz, 2 = 60 Hz, 4 = frame length snapped to 30/2^k fps; bit 4 (0x11/0x12) = never shorter than one flicker period |
| 03.09 | 0x80 | EV compensation (v−128)/63.75 EV, ±2 EV; set at once from 03.21 (`ae_apply_ev_comp`) |
| 03.0A | 4 | **program-line index** (forced 3 for 01.01 = 0x69) |
| 03.14-15 / 03.9A | 0x00A7 / 0x80 | manual shutter (50 µs units) / manual gain v/255 × 36 dB |
| 01.02 | 1 | min/max fps window (2 → 30, 3 → 15, 4 → 12, 5 → 10, 6 → 7.5, 7 → 3, 8 → 60; 1 = no lower limit), capped at the mode fps |
| 03.22-25 (R) | | **AE current** (XU 26) = metered mean / full scale, 16.16, clipped to 1.0. Live 11568 = 17.65 % vs target 18 %: converged |
| 03.10-11 / 03.0E-0F (R) | | current shutter (50 µs units) / current gain (I: 0.1 dB), reported with the delay of `exposure_delay_line` |

Loop per statistics frame (V structure/constants, I exact transfer function):
1. `ae_metering` 0x27C7099C: weighted block mean (16×32 nibble weight map, centre/spot variants) / (Σweights × (max code − black) × mean WB gain × block area) → **current** (16.16); then divided by 2^EVcomp.
2. `ae_filter_update` 0x27C710B2 → `ae_filter_step` 0x27C18090, **in dB**: first frame / reset → one jump of 20·log10(current/target); large overshoot → jump of 15·log10; otherwise a fixed **2nd-order Butterworth low-pass** on the dB error (b 0.155/0.310/0.155, a1 0.6202, a2 −0.2404) plus a speed-weighted correction k1 = (0.58 − 0.0032·(50 − s))² (0.18 at s = 1 … 0.55 at s = 100) (`ae_filter_set_speed` 0x27C17EAC); clamped to the program line's EV range.
3. `ae_program_line_exposure` 0x27C70CFE: EV → Tv from the **program line** (module table, IMX462 lines at 0x27CA3268, 12 rows {Ev, Tv, slope} 16.16), Sv = EV − Tv.
4. `imx462_tv_to_lines` 0x27C5FB5C: t = 2^−Tv, **flicker snap** (`flicker_quantize` 0x27C4E482: floor to 10 ms at 50 Hz / 8.33 ms at 60 Hz); lines = t × 148.5 MHz / 1100; frame length = max(mode VMAX, lines + 2) within the 01.02 window; SHS1 = VMAX − lines − 1.
5. `imx462_sv_to_gain` 0x27C5FF5A: dB = 6.02·(Sv − 4), **sensor gain cap 42 dB** in 0.3 dB codes (reg 0x3014), remainder → ISP digital gain (0x27CC3828 → delay line → 0x60002500).
6. Post 0x56 → task 1 `exposure_delay_line` 0x27C6C8C6 → `imx462_write_exposure` 0x27C5FA38 (REGHOLD 0x3001, VMAX 0x3018/19, SHS1 0x3020/21, GAIN 0x3014) immediately if a frame start (event 0x24) passed since the last write, else at the next one.

**Program lines (fixed vs variable frame rate)** (V data 0x27CA3268; shortest exposure on every line ≈ 65 µs):

| 03.0A | Longest exposure | Low light | Frame rate |
|---|---|---|---|
| 0 | 1/15 s (steps 1/120 → 1/30 → 1/24 → 1/17 → 1/15 with gain in between) | variable | a 30 fps mode drops to ~15 fps (VMAX stretched) |
| 1 | 1/30 s | then gain | fixed 30 |
| 2 | 1/7.5 s | variable | down to 7.5 fps |
| 3 | 1/120 s | gain only | fixed; forced for 540p120 |
| **4** (CX3 "fixed") | **1/60 s** | gain only below EV 8.4 | **fixed; exposure never exceeds 16.7 ms even at 30 fps** |

The live "shutter 16.65 ms" (device.md) is exactly the line-4 cap (333 × 50 µs), which confirms the CX3 runs 03.0A = 4.

### R3.4 AWB (goal 3, task 6)
| Part | Function | Behaviour | Tag |
|---|---|---|---|
| zone sums | `awb_zone_accumulate` 0x27C22312 | block grid → 16×16 zones (sums 0x27CD8F18, counts 0x27CD9F18), saturated blocks excluded | V |
| classify | `awb_zone_classify_row` 0x27C17124, `awb_zone_class_means` 0x27C11BB8 | zones → chromaticity, 2 classes + 9 illuminant buckets: **white-region method**, not plain grey-world | V structure, I meaning |
| estimate | `awb_estimate_white` 0x27C1027C | class choice, pluggable estimator and locus clamp (function pointers 0x27CDBE74 / 0x27CDBCA8) | V flow, I callbacks |
| smoothing | `awb_lpf_set` 0x27C13BF0 / `biquad_butterworth_design` 0x27C19E88 | 2nd-order Butterworth on the white point; 06.04 (default 0x5A) sets the rate (fs = 105 − v, I) | V maths, I units |
| gains | `awb_xy_to_rgb_gains` 0x27C10174, `wb_gains_normalize` | CIE xy → sensor RGB (3×3) → R = G/R, B = G/B, smallest gain = 1.0; optional per-unit calibration ("kando" R/B) | V |
| manual | `awb_mode_select` 0x27C22214 | 06.02 = 2: presets 06.03 = 0-7 from xy table 0x27CC25DC (6575, 6575, 5500, 5000, 3700, 3000, 2800, 2270 K); **06.03 = 8: Kelvin from 06.92 (K/100) via table 0x27CC2574, accepted 26-125 = 2600-12500 K** (2600-3000 K all map to the 3000 K point) | V |
| CCM | `awb_output_gains_ccm` 0x27C22094, `ccm_update` 0x27C2185A, `ccm_from_cct` 0x27C16898 | 3 WB gains + 3×3 CCM (12-bit, rows normalised to 0x200 = 1.0) + 4 clip levels | V |
| hand-off | msg 0x5A → task 1 | copies gains → S+0x580, CCM → S+0x58E, clips → S+0x586; applied with the next `proc_pass_kick` (WB gains into 0x60002500; CCM into the 0x60020000 sub-units, I) | V copies, I registers |

The UVC range 2800-12500 K is the host-side limit; the ISP accepts 2600-12500 K.

### R3.5 Latency per frame (goal 5)
- **AE/AWB are outside the video path** (V): frames never wait for them; they add no buffering. Stats of frame N (event 0x3B, end of its pass) → AE computes during frame N+1 → sensor write at the next frame start → new exposure on **frame N+2** (I, IMX290-family REGHOLD timing). The ISP digital gain goes through a matching 3/4-frame delay line (0x27CC2B68) so gain and exposure change on the same frame (V). This slows AE convergence only.
- **Variable frame rate** (03.0A = 0 or 2) can stretch a 30 fps frame to 66-133 ms in low light; the CX3's 03.0A = 4 prevents this (V tables).
- **MJPEG adds one memory-to-memory stage** (V, `jpeg_stream_sm` 0x27C6B40A): the encoder starts only after the pass has stored the whole YCC frame (event 0x2F), and output follows the JPEG-done event 0x4B. When a coded frame exceeds the size limit, `jpeg_frame_end_rate_ctrl` rewrites the tables at quality ×0.9 and sets the encoder start bits again (0x60100F00/0x60100F20 |= 0x4000) (V); I: this re-encodes the same frame, adding one encode time on oversize frames. UYVY has no such stage.
- **Two-pass modes** hold a RAW frame until the previous pass is done (state 8 → 10 in `proc_pass_sm`): delayed, not dropped (V).
- Unchanged from R2.1: processing starts only after the complete RAW frame is in DRAM; output only after the pass. The ISP delay estimate (≈ 8 ms readout + 1-2 frame periods) stands; still unmeasured.

### R3.6 Naming coverage (goal 4)
| | Round 2 | Round 3 |
|---|---|---|
| Functions in the decompile index | 1581 | 1581 |
| Named in `re/isp_names*.tsv` | 51 (3.2 %) | **470 (29.7 %)**: 51 + 419 of the 421 new names in `re/isp_names3.tsv`; the other 2 are code labels that are not Ghidra functions (`pipe_frame_isr`, `mipi_out_isr`) |
| + Ghidra string labels (`s_…`) not yet in a tsv | | 30 |

New names by area (prefix count): AE/AWB/AF/exposure/histogram 90, float/maths library 64 (`__aeabi_*`, `log`, `log10`, `pow`, `sqrt`, `atan2`, …), second-core program 62 (`core2_*`), IRQ/GIC/timers/RTOS/ISRs 42, other 167 (C runtime `memcpy`/`sprintf`/64-bit divides, pipeline block drivers and DMA, category getters/setters, logging). Renamed: `rtos_post_event_sync` → `rtos_wait_message`, `mipi_out_set_datatype_mode` → `mipi_rx_set_datatype`, `out_path_enable_a` → `sen_input_path_select`, `pipe_ctrl_phase` → `raw_wdma_ctrl`. Two pairs of float compare helpers (0x27C7A7B8 / 0x27C7A988) are byte-identical and named `__aeabi_cfcmp_a/_b`. Not applied to the Ghidra project yet (`IspApplyNames2.java` takes the tsv; run it on a copy `work/ghidra_isp3`). Still unnamed: the IQ parameter appliers 0x27C00000-0x27C05000 (only partly named), a register-indexed driver 0x27C06000-0x27C0CC00, sensor-module/OTP code 0x27C4D000-0x27C50000, most of the large STT state functions.

### R3.7 Corrections
`rtos_post_event_sync` is the blocking receive; `s_POSIX_12ae` is the AE task (no POSIX layer); tasks 2/3 are autofocus, not AE/AWB; `mipi_out_set_datatype_mode`, `out_path_enable_a`, `pipe_ctrl_phase` are input-side functions (renamed); events 0x3B/0x3C come from the statistics DMA 0x60004200, 0x3D/0x3E from the AF evaluator 0x60006000; the RW region at 0x27D00000 is a second program, not data. Open: who starts the second core; exact 0x60020000 sub-unit roles (CCM vs YC); measured stage times.

## Round 4 (2026-12-16, offline: second core, YC block, still path, data map)

No USB device touched. Inputs: `work/isp/decomp2/main_annot.c` (round-2 decompile), blob slices, new standalone Ghidra project **`work/ghidra_isp4` / `facecam_core2`** for the second-core program (new scripts `re/ghidra/IspCore2Setup.java`, `IspCore2Stats.java`; decompile `work/isp/decomp_core2/`), new names **`re/isp_names4.tsv`**. V = verified at the cited address, I = inferred.

### R4.1 Second-core program at 0x27D00000 (goal 1)
**Where and what (V):**
| Item | Value |
|---|---|
| Blob location | **blob 0xC8574-0xD4833** (= main-image load address 0x27CC4574, the "RW" entry of the RVCT region table 0x27CB7708), **0xC2C0 B**; slice `work/isp/core2_27d00000.bin` |
| Copied by | the main core's own scatter-load in `isp_reset_entry` (0x27CC4574 → 0x27D00000); nothing else in the main image references it (V, literal scan) |
| CPU / ISA | **a second ARM946E-S, BE-32** (same core type as the main CPU): reset code at 0x27D00000 is ARM `mrc p15,c1 / orr #0x80 (B bit) / mcr`, mode stacks in its own DTCM 0x4000-0x7800 (`mcr p15,c9,c1` region 0x4000), I+D TCM enable (c1 bits 16/18), ARM946 MPU/cache set-up `core2_mpu_cache_init` 0x27D06960 (region 3 = DRAM 0x20000000). Code 190 Thumb + 58 ARM functions; ARMv5TE only. Not a Cortex-A or DSP. |
| Own vectors | core2 scatter table 0x27D0BE80: copies 0x27D0C060 (0x244 B) → **its own ITCM at 0x0** (reset literal = 0x27D00000, IRQ handler at 0x50 reads GIC IAR 0xFFF9000C and calls table 0x27D0C0E0, SWI 6/7/8-14 lock + cache ops, the same FIQ byte-receive loop as the micro boot); ZI 0x27D0C060 len 0x5C0; heap 0x27D0C620-0x27D0D620 |
| Layout | 0x27D00000-0x5BD start-up, GIC, IPC, main loop (23 functions); **0x27D005BE-0x27D063E3 application (41 functions, 22.6 KB)**; 0x27D063E4-0x27D0BE7F C/C++ runtime (RogueWave `__rwstderr`, memcpy family, soft-float/double, 172 functions); 0x27D0BE80 region table; 0x27D0C060 vector image |

**How it is started and fed (V code, I hardware meaning):**
- **Inter-processor mailbox 0xFFF70000** (not a tick timer, corrects R3.1): 8 channels at 0xFFF70100 + n·0x80, message words at channel +0x40..+0x60. Main → core2: `core2_ipc_send` 0x27C0F5EC copies a 9-word job to 0x27CDBBB0 and 0xFFF70140-0xFFF70160, arms channel 0 (0xFFF70100: +0 = 1, +0x10 = 2, +4 = 4, +8 |= 1) → core2 IRQ **0x2F** (`core2_ipc_rx_isr` 0x27D001FC copies the 9 words into job slot 0x27D0C060 + n·0x24, sets the pending flag). Core2 → main: `core2_ipc_reply` 0x27D00182 arms channel 1 (0xFFF70180, same sequence with 4/8) → main IRQ **0x31** (`ipc_core2_done_isr` 0x27C0F576, ex-`tick_timer_isr`: acks 0xFFF70194, posts **event 0x55** to task 1, whose handlers `stt_*` only clear the **core2-busy word S+0x231C**, part of the "all engines idle → event 0x20" condition at 0x27C6CEB4+).
- **Release:** boot writes 0x90000120 = 0x01000000; `ipc_init_core2_release` 0x27C0F5A0 (ex-`tick_timer_init`, called from `host_if_init`) clears the 8 channels, installs IRQ 0x31, writes 0xFFF62004 low 6 bits = 1 and **clears 0x90000120 bit 24** (I: second-core reset/clock release; no other code touches that bit). Core2 then needs a boot path to its reset vector 0x27D00000 (I: boot ROM/high vectors or a remap register; not visible in this blob).
- **Core2 main loop** `core2_main_loop` 0x27D0024E (ex-`core2_irq_init`): GIC init (own distributor writes, no target programming), handlers IRQ 0x2F (IPC) and 0x75 (`core2_hw01010000_isr` 0x27D0053E, a core2-side engine at 0x01010000 with RAMs 0x01011000/0x01012000, loaded by the unreferenced `core2_hw01010000_load` 0x27D00470), then `WFI` until a job is pending → kick sync channel 0x60069000 (main uses 0x60068000) → for each job entry i < word 0: `core2_pd_job_run_plane`(param[1+i] 0x78-B struct, result[5+i] 0x38-B struct, plane 0/1/2) → `core2_ipc_reply`.
- **Does the shipping firmware use it? No (V):** `core2_ipc_send` 0x27C0F5EC has no BL callers, no pointer to it anywhere in the image, and is not even a Ghidra function; S+0x231C is only ever cleared. So the main core releases core2 (I) and listens for its replies, but never submits a job: if core2 runs, it sits in its WFI loop forever. No shared-memory protocol beyond the 9 IPC words exists.

**What it computes: a phase-detection AF (PDAF) pixel library (I, strong structural evidence):**
- Input = 0x78-B parameter struct (validated field by field by `core2_pd_param_check` 0x27D01952, error codes 3-0x21, 200, 0x6B): image window (W, H, x, y, w, h), data type 0x28-0x2F (MIPI CSI-2 RAW6-RAW20 data-type codes) or 0x3C, mode 0-3, a **16×16 (or W×H) phase-pixel pattern map with classes 1 and 2** (left/right shielded pixels), phase offsets, thresholds, and a work buffer (pointer +0x70, size +0x74) managed by its own **slot/pool allocator** (`core2_pool_*` 0x27D045C0-0x27D05F96; error 0x21 = work buffer exhausted).
- Steps: `core2_pd_pattern_load` 0x27D01EE8 (copy map with circular x/y phase) → `core2_pd_extract_lr_u8` / `core2_pd_split_lr_u16` 0x27D01098/0x27D0262A (class-1 pixels → L buffer, class-2 → R buffer) → `core2_pd_pair_offsets` 0x27D02868 (pair each L pixel with the nearest R pixel, cost dx + 3·dy; error 200 if counts differ) → `core2_pd_defect_mark_median3` 0x27D00A86 (median-of-3 defect flags on both lines) → **`core2_pd_sad_correlate` 0x27D06060: sum of absolute differences between L and R lines for 2N+1 shifts, minimum shift** → `core2_pd_subpixel_fit` 0x27D06122 (float fit around the minimum) and `core2_pd_contrast_confidence` 0x27D005BE (local mean/variance → reliability 0..1 via thresholds 0.0472 / 0.28). Planes: 0 = init, 1 = run, 2 = release (`core2_pd_dispatch` 0x27D0232C).
- This matches a sensor-vendor PDAF library for the TANIA reference sensors (IMX230 / IMX258 have PD pixels; I). **The IMX462 has no PD pixels and the Facecam has no lens driver** (module record lens byte 0xFF, R3.1), so the library is dead weight on this product.

**Coverage (V, standalone project):** **248 functions** (190 Thumb / 58 ARM, incl. 7 in its ITCM), **243 decompiled, 0 failures**, 81.5 % of the 0xC060-B image inside functions, 87.9 % disassembled; **115 named** (startup/HW 23/23, application 40/41, runtime 43/172, ITCM 4/7). In the main index (the same code mapped inside `ghidra_isp2`) 104 of 232 core2 functions are named. Rebuild:
```
analyzeHeadless work\ghidra_isp4 facecam_core2 -import work\isp\core2_27d00000.bin -loader BinaryLoader -loader-baseAddr 0x27D00000 -processor ARM:BE:32:v5t -scriptPath re\ghidra -preScript IspCore2Setup.java work\isp\isp_blob.bin -postScript FindIspPrologues.java -postScript IspSwitchFix2.java -postScript IspSwitchOverride.java -postScript IspApplyNames2.java <core2 rows of isp_names3+4> -postScript IspCore2Stats.java -postScript DecompileAll.java work\isp\decomp_core2
```

### R4.2 Colour/YC block 0x60020000 (goal 2)
The mode struct S is **0x27CC8940** (V, `mode_params_from_catregs(&DAT_27cc8940)`). At every mode start the host image bytes are copied (V, 0x27C0D4F6): **02.0C NR → S+0x2320, 02.20 contrast → S+0x2321, 02.21 saturation → S+0x2322, 02.22 sharpness → S+0x2323**, S+0x2324 = gamma set (always 0: 0x27C0D65C-66A writes only 0). Category 2 hooks are stubs, so **a PU contrast/saturation/sharpness change takes effect only at the next stream/capture start** (I from the code path; not tested). IQ banks (V): bank +0x20 = 7 gain points, +0x21 = 12 levels, +0x34+4k = sub-table k, +0x98 selector table; each applier blends two gain entries with weight/128 (`iq_gain_interp`); bank 0 video, bank 1 capture.

| Range | Role | Tag | Evidence |
|---|---|---|---|
| 0x60020000 bits 7:6 | pass/YO output enable (0x40 on, cleared at stop) | V | `out_path_config` 0x27C56770 |
| 0x60020100-106 | 4 × s10 pre-matrix offsets (IQ = 0) | V regs, I role | `yc100_offsets_apply` 0x27C04E30 |
| **0x60020280 / 284-286 / 282** | **WB gains R, Gr = Gb, B** from the AWB record S+0x580 | V | `out_path_config` |
| 0x60020288-28E | 4 clip levels (AWB record S+0x586) | V | same |
| 0x60020300 / 302-306 | nibble/byte parameter sets (IQ 7,7,7 / 3,1,3,1,4,0,1,144) | V regs, I role | 0x27C04D84, 0x27C04A0C |
| **0x60020400 ctrl, 402-412** | **AWB colour matrix, 9 coefficients, 0x200 = 1.0, per frame** from S+0x58E | V | `out_path_config` |
| **0x60020500-510** | static BT.601 RGB→YCbCr (77/150/29, −43/−85/128, 128/−107/−21) | V | `iq_regs_60020500` 0x27C0052E, data 0x27C300A2 |
| 0x60020520-54E | 16 gains (2048 = 1.0) + 16 packed nibble-pair boundaries | V regs, I hue-zone table | same |
| **0x60020560-6DC** | **12 slots of 3×3 matrix (12-bit, 1.0 = 0x400) + 6 × 10-bit offsets**; 6 identity, 6 real | V regs, I per-hue-zone colour matrices | same |
| 0x60020700 / 708 | gamma/tone control (0x4C0 / 0xC0, bit 11; 0x2000 in 1024-LUT mode) | V | `gamma_lut_load` 0x27C00486, `ytone_lut1024_load` 0x27C05A9C |
| **0x60020800-810** | **RGB→YCbCr matrix, 9-bit ×256 (BT.601); Cb/Cr rows × saturation/32** | V | `yc_rgb2ycc_matrix_apply` 0x27C04B74, `ycc_chroma_saturation_scale` 0x27C04B22 |
| 0x60020812 | two 6-bit fields (IQ 6,6 / 12,12) | V regs, I YC offset/clip | 0x27C02BC4 |
| 0x60020900-90E | mode bits + 4 gains + 3 bytes | V regs, I chroma processing | 0x27C02AA8 |
| **0x60020A00-A7F** | **edge enhancement (sharpness), two identical channels A00/A40**: zero-DC 5-tap high-pass kernel A04-A0C (centre A02 = −(4a+4b+4c+8d+4e)); **gain A0E/A4E = IQ × {0, 0.5, 1, 2, 4} for 02.22 = 0/1/2/3/4** (default 2 → ×1); params A10-A24/A50-A64; coring A26-A34/A66-A74, A80-A82 | V | `edge_hpf_kernel_apply` 0x27C04886, `edge_sharpness_gain_apply` 0x27C03D4C, 0x27C03FBE, 0x27C03332 |
| 0x60020AB0-AD2 | two 4-register sets, 13-bit fields | V regs, I edge/NR | 0x27C02E64 |
| 0x60020B00-B0C | enable + byte + 5/6-bit fields | V regs, I | 0x27C02D70 |
| 0x60020C04-C1A | enable, 4 bytes, 4 × 9-bit, 3 bytes | V regs, I chroma NR / false colour | 0x27C02C52 |
| 0x60022000 / 0x60022600 | 2 × 256 × u8 edge LUTs (bank 1 = capture) | V | `iq_lut_60022000` 0x27C03EBA |
| 0x60022400 / 0x60022A00 | 2 × 256 edge LUTs (A00/A40 bit 13) | V | `edge_lut_60022400_load` 0x27C03E30 |
| **0x60023000** | **Y tone LUT 256 × 4.12 (or 1024): curves 0x27C9AEDC × contrast slope 874…1174/1024 (table 0x27CC0BDC[02.20], step 30, index 5 = 1.0), pivot at the AE target 03.02** | V | `ytone_gain_lut_set` 0x27C57CBC, `contrast_tone_lut_apply` 0x27C75D88 |
| **0x60024000 (512) + 0x60025400 (128)** | **gamma**: 0x500-B sets at 0x27C30A50 (512 u16 + 128-B segment index); only set 0 used | V | 0x27C00486, `gamma_seg_index_build` 0x27C00424 |
| 0x6002D008-018 | small gain-blended set | V regs, I | 0x27C029A2 |

**Order inside the block (I from register order + data):** WB gains (0x280) → AWB CCM (0x400) → RGB→YCbCr + hue-zone matrices (0x500-0x6DC) → gamma/tone (0x700 + LUTs 0x60024000/0x60023000) → YCbCr matrix with saturation (0x800) → chroma (0x900) → edge enhancement (0xA00) → NR-type stages (0xAB0-0xC1A). **No scaler or crop in 0x60020000** (V): scaling and crop live in the YO block 0x6002C000 (0x6002C120-12A / 210-22C / 240-244 / 270-27E: two outputs with DRAM Y/Cb/Cr addresses, W, H; 4.12 steps C272/C276 = ((in−1)·4096 − 0x800 − 1)/out, phase 0x800, pre-decimation 2^n in C20E[1:0]; `yo_scale_ratio_calc` 0x27C56712, `yo_predecimate_level` 0x27C56732). The 02.0C NR byte's hardware consumer was not traced (S+0x2320 / S+0xAC).

### R4.3 Still path (goal 3)
- **Dispatch (V):** 00.0B = 9 → event 0x0E → `stt_event_dispatch` 0x27C6348E → **Cap_Start 0x27C65E76**, handler `stt_cap_event_handler` 0x27C67436, stop 0x27C67BAA. Other states: full_Start 0x13, Direct 0x16 (`stt_direct_start` 0x27C6D090 / handler 0x27C6D7D6), ZSL 0x07 (0x27C63DC8 / PreFlash 0x27C65188), 0x11 (0x27C67BE8 / 0x27C687DA), 0x06 (0x27C6CFA8 / 0x27C6D01C, MIPI test pattern), 0x18 sensor re-init (0x27C6347C).
- **Still lookup (V, `modetable_lookup` 0x27C0D44C-4E6):** 0B.01 0x28 → 0x28, 0x10 → 0x21, 0x2C → 0x70, 0x38 → 0x80, 0x39 → 0x81, 0x64/0x88 kept, anything else → 0x71; format from 0B.00: 0 → 3 (UYVY), 1 with 0x10 → 8, else 4; group = 01.08.
- **What the CX3's still is (V):** 0B.00 = 0, 0B.01 = 0x28 → record 0x27DFC080 = **1920×1080 UYVY** (the 1080p30 video record). S+0x18 = 7 when 0B.00 = 0 (else 0xC) and Cap_Start sets 0x27CC4210 = (S+0x18 ≠ 7); `jpeg_config` runs only when it is 1, so **the CX3's still is an uncompressed 1080p YCbCr frame, not a JPEG**, sent after 0C.09 (event 0x10 → `mipi_out_desc_select`). This matches the Windows still test (max 1080p).
- **Capture flow (V, 0x27C67436):** RAW done → `cap_pass_setup` 0x27C66F62 (IQ bank 1, WB/CCM into 6 pass records) → pass in up to **6 vertical strips** (`pass_strip_geometry_calc` 0x27C6DC80, YO resize per strip, event 0x31 per strip) → SPR 0x60080000 (mode 1/9) + 2-D DMA mode 8 (event 0x3F) → **0x60110000/0x60120000 only when 01.03 (LDC) is on** (events 0x40/0x47): they are the **LDC (lens-distortion) warp pair, not resizers** (corrects R3.2) → JPEG → event 0x4B → `jpeg_frame_publish`, host INT factor 8.
- **Other still sizes (V data, I feasibility):** 0x64 → 3840×2160@12 (2 lanes), 0x2C → 4128×3096 (record 0x70, 1 lane), 0x38 → 5256×3936; format 4/2 records 4128×3096, 5256×3936, 3264×2176. The only live sensor modes are the three IMX462 lists (≈ 1944×1098), so any of these would be a **YO upscale** (step < 0x1000; nothing rejects it, but the pre-decimation logic shows a downscale design) and 4:3 sizes need crop or stretch from a 16:9 frame. **No 12/21 MP path exists for this sensor**; the sizes are TANIA (IMX230/IMX258) leftovers. JPEG stills need 0B.00 ≠ 0, which the CX3 never sends.

### R4.4 Data regions (goal 5)
Every data byte of the RO/RW areas (~469 KB) and the blob tail is now assigned; ~89 % have a verified reader or verified structure (rest I).
| Address | Size | Content | Reader | Tag |
|---|---|---|---|---|
| 0x27C23DAA-0x27C2FFFF | 0xC256 | zero padding (aligns the IQ container) | — | V |
| **0x27C30000** | 0x9B54 | **IQ set 0**: 4 chunks {"1302", size, offset, **"M12Mo"**, type}: common chunk (0x1AFE; gamma records 0x500 B: 512 u16 for 0x60024000 + 128 for 0x60025400) + 3 gain banks (0x2ACA/0x2AC6/0x2AC6; 7 gain levels, 27 sub-tables, "T1280x720@420" labels) | `iq_tables_load`, `iq_select_bank`, `iq_gain_interp`, `gamma_lut_load`, `iq_apply_*` | V structure, I per-table meaning |
| 0x27C39B54 / 0x27C436A8 | 2 × 0x9B54 | IQ sets 1 and 2, byte-identical to set 0 (unused: the loader always takes 0x27C30000) | — | V |
| 0x27C7B13C / 0x27C7B284 | 41 × 8 B / 0x14 | **LDC radial table** (float r 0..1 → distortion 0..−0.23, barrel) + descriptor {ptr, 41, 0, 3840, 2160} | LDC set-up 0x27C06616 | V |
| 0x27C7B298-0x27C7F897 | ~0x4600 | u16 bowl-shaped 2-D grids 112 × 74 (no literal reference) | — | V structure, I (vignetting/LDC grid of another lens) |
| 0x27C7F898-0x27C7F9AB | ~0x114 | AKM compass + ICM-20948 DMP configuration tables | ICM-20948 driver | V/I |
| 0x27C7F9AC | 0x200 | ICM-20948 self-test code table (256 × u16) | `icm20948_selftest_check` | I strong |
| 0x27C7FBB8 / 0x27C7FBF0 | | task table / category table | R3 | V |
| 0x27C7FCB0-0x27C81483 | 0x17D4 | log level list + 0/1 enable matrix | `log_printf`, 0x27C0F2A0 | I |
| 0x27C81484 | 0x100 | 0x80 weight map | `awb_zone_class_means` | V data, I role |
| 0x27C81584-0x27C81924 | ~0x3A0 | AWB constants | 0x27C12808, 0x27C13AE4, 0x27C17940, 0x27C1A90C | I |
| 0x27C81CE4 / 0x27C81CFA | 0x16 / n × 0x100 | "end/graph/point/start" debug strings / AE metering weight maps 16×32 | debug parser / `ae_metering` | V |
| 0x27C829FA | ~0x864 | AF evaluator configuration sets | `af_eval_config`, 0x27C212E4 | V |
| 0x27C83298 / 0x27C8B058 / 0x27C92E18 | 3 × 0x7DC0 | **AWB tuning sets 0-2** (16.16 3×3 matrices, 4 × 0xA0 records, 0x1070 + 2 × 0x2EE0 grids, parameter rows; pointer tables 0x27C8B004 / 0x27C92DC4 / 0x27C9AB4C) | `awb_tuning_load` 0x27C211C8 | V layout, I meaning |
| 0x27C9ABA0-0x27C9AEDB | 0x33C | AWB preset/locus tables + pointer table 0x27C9AEB8 | 0x27C21C32, 0x27C21E34, `awb_mode_select` | V/I |
| 0x27C9AEDC-0x27CA3247 | ~0x836C | u16 4.12 gain/tone LUTs (tone curves for 0x60023000, unity runs, falling curve 0x27CA230D) | `lut_gain_q12`, 0x27C76340, `black_level_set` | V readers, I roles |
| 0x27CA3248 | 0x2F0 | AE program lines (IMX462 0x27CA3268) | `ae_program_line_exposure` | V |
| 0x27CA3538-0x27CA358B | 0x54 | mode → index maps + 16.16 constants | 0x27C23C6E, 0x27C23918 | I |
| 0x27CA358C | 0x40 (+ pointer array 0x27CA35D8) | sensor module record 0 (init, modes, program lines, **LSC grids at +0x3C**, float blocks) | all sensor code | V |
| 0x27CA35E0-0x27CA4ECF | 0x18F0 | per-module float blocks ("kando" sensitivity 0x27CA4090) | sensor/AE | I |
| 0x27CA4ED0-0x27CA909F | 5 × 0xB90 + 0x800 | default per-driver calibration tables (4.12 ramps), replaced by "360D" records | `cal360d_apply_*` | V readers, I role |
| 0x27CA90A0 | 0x100 | 32 doubles (module +0x48) | sensor code | I |
| **0x27CA91A0** | **0x37DD** | **InvenSense ICM-20948 DMP3 firmware image** | `gyro_load_dmp_image` → `icm20948_firmware_load` (DMP address 0x90) | V |
| 0x27CAC980 | 0x24 | q30 identity mounting matrix | `gyro_set_mounting_matrix` | V |
| 0x27CAC9A4 | ~0xC0 | D-PHY timing sets (12 B each) | `out_timing_set` | V |
| 0x27CACA64-0x27CACF9B | ~0x538 | **JPEG**: Annex-K luma/chroma quant 0x27CACA6B / 0x27CACAAB, IJG quality curve 0x27CACAEC, 2 × 0x190 tables 0x27CACC7C / 0x27CACE0C | `jpeg_*` | V |
| 0x27CACF9C | ~0xBE | "FujitsuMilbeaut", "MU3Host" + header template bytes | `jpeg_frame_publish` | V strings, I (APP/EXIF template) |
| 0x27CAD05A-0x27CB72A7 | ~0xA250 | **sensor register lists** {u16 addr, u8 val, pad} for ~12 driver variants (5 SMIA/CCS-style, IMX334, IMX462 init 0x27CB22C0 + modes 0x27CB22C8/255C/27F0 + mode table 0x27CB3048, 2 OmniVision-style, 1 Samsung S5K-style 0x6028/0x602A/0x6F12, 2 unclear); only the IMX462 is live | driver init/mode functions | V format, I attribution |
| 0x27CB72A8-0x27CB7509 | 0x262 | capture/still state tables (float pairs) | STT Zsl/Cap/PreFlash, `stt_full_start`, `proc_pass_kick` | V readers, I meaning |
| 0x27CB750A | 0x1FE | black-level / gain interpolation u16 table | `black_level_set` | V |
| 0x27CB7708 | 0x50 | RVCT region table | reset | V |
| **0x27CB7758-0x27CC0BC7** | 0x9470 | **lens shading grids: 10 × 0xED8 = 38 × 50 u16 (19×25 Bayer quads), 4.12 gains 0.89-3.44** | `lsc_grid_tables_load` 0x27C2272E | V |
| 0x27CC0BC8-0x27CC0C5B | 0x94 | contrast slope table 0x27CC0BDC (u16 874-1174/1024, indexed by 02.20) + AF lens-position steps (I) | ytone_gain_lut_set, AF 0x27C73CD2, 0x27C75CF0 | V (0x27CC0BDC) / I |
| 0x27CC0C5C-0x27CC0CDF | 0x84 | C runtime ctype table | C library | V |
| 0x27CC0D60-0x27CC4573 | 0x3814 | **main-image initialised RW data, used in place** (no region-table copy): fix16 exp2 0x27CC0E94, log2 16.16 0x27CC0F70, state-function table 0x27CC1F74, AWB parameter structs 0x27CC20D4 / 0x27CC2280 / 0x27CC242C, Kelvin 0x27CC2574, preset xy 0x27CC25DC, **IMX462 gain table 0x27CC2EA0 (241 doubles 0-72 dB, 0.3 dB)** + code table 0x27CC3628, digital gain 0x27CC3828, dma2d descriptors 0x27CC2C4C/2D4C | various | V |
| blob 0xC8574-0xD4833 | 0xC2C0 | second-core program (R4.1) | core2 | V |
| **blob 0x1C4000-0x1FFFFF (ISP 0x27DC0000)** | 240 KB | **"360D" per-unit calibration slot, all zeros in the shipped blob** → default tables used | `cal360d_parse_*` (6 parsers) | V zeros, I consequence |
| blob 0x200000 | 0x970 (of 0x3000) | output-mode table | R2 | V |
| blob 0x202000 | 0x8C + 0xFF fill | GNSO boot configuration | R2 | V |

Other findings from the data pass: the round-1 "gyro (EIS) driver" is an **InvenSense ICM-20948 + AKM compass driver** at 0x27C06000-0x27C0CC00 (bank select reg 0x7F, DMP memory 0x7E/0x7C/0x7D, power reg 6, DMP image above; V), all reached only from `gyro_init` 0x27C54278 (no callers, dead). **"M12Mo" in every IQ chunk header (12 hits, V) is the strongest chip evidence so far: M-12MO = Socionext MBG967** (raises R2.6 from ~65 % to high confidence, I: the tuning-tool chip tag).

### R4.5 Naming coverage (goal 4)
`re/isp_names4.tsv`: **272 rows** = 265 newly named index functions + 4 renames (`tick_timer_isr` → `ipc_core2_done_isr`, `tick_timer_init` → `ipc_init_core2_release`, `out_resize_config` → `mipi_out_desc_select`, `core2_irq_init` → `core2_main_loop`) + 3 code labels that are not Ghidra functions (`core2_ipc_send` 0x27C0F5EC, `ipc_ch_status_bit1` 0x27C0F678, `core2_hw01010000_isr` 0x27D0053E).

| | Round 3 | Round 4 |
|---|---|---|
| Index functions named (names2+3+4) | 470 / 1581 (29.7 %) | **735 / 1581 (46.5 %)** |
| New by area | | YC/edge/gamma/tone/still/STT 42; IQ writers, printf, debug dump 14; ICM-20948/gyro 74; sensor dispatch + "360D" calibration 37; sensor driver variants 54; AWB/LSC loaders 2; second core 42 |
| Second-core program | 62 runtime names | standalone project 115/248 named; application 40/41 |

Biggest unnamed areas left: second-core C/C++ runtime (129 functions, low value), parts of the IQ applier range, the large STT state bodies.

### R4.6 Corrections
`tick_timer_isr`/`tick_timer_init` are the inter-core mailbox (0xFFF70000) receive ISR / init, event 0x55 = "core2 job done", not a system tick; `core2_irq_init` is core2's main loop; `out_resize_config` selects MIPI-out descriptors; 0x60110000/0x60120000 are the LDC warp pair (only with 01.03), not resizers; the main image's RW data is used in place (the region table's RW copy is the second-core program); the dead gyro driver is an ICM-20948. Open: core2 boot path (what hardware jumps to 0x27D00000), the 02.0C NR consumer, exact roles of 0x60020300/0x900/0xAB0-0xC1A, whether PU changes apply mid-stream (needs a live test), stage timings (unmeasured).

## Micro boot (2026-12-16, offline finishing pass)
No USB device touched. Project copy `work/ghidra_micro` (from `work/ghidra_isp/facecam_isp_micro`), names `re/isp_micro_names.tsv` (244 rows, applied with `IspApplyNames2.java`), decompile `work/isp/decomp_micro_final`. **245/245 index functions named (100 %), 245 decompiled, 0 failures** (Ghidra's "251" counted 6 thunks). 124 names are the ITCM code (what runs); 118 are `*_lma` names for the dead load-address copies at 0x01000320+x (= ITCM x, never executed there); plus `micro_entry`, `micro_main` (RVCT `__rt_entry`), `rt_scatterload` 0x01000260 and a label `irq83_i2c_stub` 0x208. Evidence per name is in the tsv (V unless marked I).

**Memory map (V).** Load image 0x01000100-0x0100393F (on-chip SRAM; stack top word 0x8000). ITCM 0x0000-0x359B = code (blob 0x220+x), 0x34DC category table (only cat 0xF: register file 0x4000, shadow 0x40D4, 0xD4 B), 0x4200-0x4283 .data (protocol state 0x4200, flags 0x4260 {cmd pending, image done, catf pending, i2c tx, sio pending, port}, 0x4268 = pointer 0x2000001A, 0x426C JEDEC/mode bytes, 0x4274 SIO port state), 0x4284 rx buffer + IRQ table 0x42B4[0xA0], libspace 0x4534, heap top 0x6000. Peripherals: GIC 0xFFF90000/0xFFF91000, host I2C slave 0x70003000 (own address 0x1F), SIO/SPI slave 0x70006000 (data 0x70006005), serial-flash controller 0x13000000 (FIFOs +0x53/+0x93, sum +0x100), DMA 0xFFF40000, clocks/resets 0x90000100-0x128, straps 0x90003000, GPIO 0x90001000 (host INT = 0x9000102C bit 4, SIO CS level bit 5), SDRAM controller 0x60060000-0x60068000, SRAM-path controller 0x60070000-0x60078000, unknown 0xFFF62004 (low 6 bits = 0x28) and 0xFFFB8000 (7-bit level 0x76 + enable bit 7).

**Control flow (V, addresses = ITCM unless 0x01xxxxxx).**
1. `micro_entry` 0x01000104 (ROM jumps here after 0F.0C = 0x01000100, 0F.12 = 2): CP15 c1 |= 0x80 (BE-32); hold all modules (0x90000120/124/128 = 0xFFFFFFFF); PLL from strap 0x90003000 bits 10:8 (0x90000110 = 0x2F00 / 0x2300 / 0x1800 / 0x1100 / 0xD00), 0x90000108 = 1, delay, 0x90000100 = 0x5000000C, 0x9000010C = 1; release bit 17 (0x90000120 = 0xFFFDFFFF).
2. `rt_scatterload` 0x01000260: table 0x010002F0 → copy 0x359C B to ITCM 0, 0x84 B to 0x4200, zero 0x310 B at 0x4284; branch to `micro_main` 0x50.
3. `micro_main` 0x50 (`__rt_entry`): `rt_user_setup_stackheap` 0x430, `rt_lib_init` 0x44 → `micro_c_main` 0x1B7A.
4. `micro_c_main` 0x1B7A: `gic_init` 0x150; IRQ 0x83 → stub 0x208 → veneer 0x34C0 → `i2c_slave_isr` 0xBCE; `ctrl_fffb8000_set_level`(0x76) + enable; → `microboot_update_main` 0x1C36 (never returns).
5. `microboot_update_main` 0x1C36: (a) `sys_fff62004_init` 0x271C; (b) `sfc_init` 0x27A8 (0x13000005 = 0x7F); (c) `flash_detect_enable_quad` 0x2814 (RDID 0x9F; QE per maker, see §R2.2); (d) `flash_read_gnso_block` 0x2900 (flash 0x1FF000, 0x8C B → 0x01004100) and `flash_read_boot_header` 0x2910 (flash 0, 0x30 B → 0x01004200); (e) **Winbond only** (maker 0xEF, quad mode 2, SR1 ≠ 0x64): if header magic ≠ "SGTY" build a 0x30-B header at 0x01004800 (SGTY, 'F' 1 'W' 1, DRAM words, bytes 0x24-0x2D = 0xFF, 0x62CC), erase sector 0, program it; then WRSR SR1 = 0x64 (bottom 4 KB protected); (f) SWI 6 = enable IRQ (`swi_irq_mask_handler` 0x3450); (g) `catf_regs_init_defaults` 0xCCC; (h) `host_port_select_by_strap` 0x1BA8 (strap bits 12:11: 0 = I2C slave, 1 = 0F.13 decides + `catf_autoboot_request` 0xF30 sets 0F.12 = 1, ≥ 2 = SIO command port); (i) `sio_set_port_mode` 0x1EB8; (j) **`flash_erase_image_area` 0x1980: 0x1000-0xFFFF 4 KB sectors, 0x10000-0x1FFFFF 64 KB blocks**; (k) `dram_start_request` 0x19BA (0F.4A = 2 + pending).
6. Main loop (0x1C36 tail): while no SIO command pending: if any pending flag → `i2c_slave_service` 0xB5C + `catf_command_poll` 0x1284 (the first pass executes the self-requested 0F.4A = 2: `dram_ctl0_cfg` 0x2134, `dram_ctl1_go` 0x2154, `dram_timing_set` 0x2168, `dram_init_calibrate` 0x22A0 (error → 0F.10 = 3), `dram_ctl4_cfg` 0x2414, `dram_ctl8_start` 0x2470, then `sio_data_rx_start` 0x1E32 = FIQ byte loop into 0F.14 = 0x20000000; 0F.10 = 4 + INT); `sio_rx_image_done` 0x1EF0 (FIQ pointer ≥ 0x201FF000) once → **guard**: halfword at image +0x1A (`*(u16*)*0x4268`, = 0x0800 in fw 4.09) == 0x0800 **and** boot-header byte 0x25 == 0xFF → `status_report_rejected` 0x1B46 (0F.10 = 6 + INT, nothing programmed); else `gnso_patch_dram_fields` 0x19CE → `flash_program_image` 0x1ABE (flash 0x1000.., src 0F.14, 0F.18 = 0x1FF000 bytes, 256-B pages) → `flash_checksum_2mb` 0x1AF0 (0F.0A) → `status_report_programmed` 0x1B2E (0F.10 = 5 + INT). SIO command pending → `sio_cmd_execute` 0x32F2 + `sio_cmd_port_rearm` 0x1E8C + `catf_command_poll`.
7. `catf_command_poll` 0x1284 also serves every later host write: erase/program/checksum/status-register/XIP/raw-opcode (0F.06/07/09/55/57/58), RAM start (0F.4A), GNSO reload (0F.51 → `gnso_config_apply` 0xFA4), and **0F.12 cam start**: `pll_reprogram` 0xF60 (`clk_pll_set` 0x2080 + `clk_module_release` 0x2118: 0x90000120 = 0xFFFDBFFF, 0x124 = 0xFFFFFFFC), DRAM init, `flash_read_sum` 0x29A0 (flash 0 → 0F.14, 0F.18 bytes) and `jump_to_entry` 0xC5C (bx to 0F.0C).

Host protocol (V): `i2c_rx_byte_proto` 0x6EE / `i2c_tx_byte_proto` 0xA2E implement the full M-xMO I2C protocol (cmd 1/2 category read/write, 3-8 memory read/write 8/16/32-bit); `sio_cmd_execute` 0x32F2 is the same protocol over the SPI port (8-byte header {cmd, 24-bit size ≤ 0x400000, address}).

**Correction to §R2.2 (status 6 guard):** the "word reached through pointer 0x4268" is the received image's halfword at +0x1A (pointer initialised to 0x2000001A in .data). In fw 4.09 it is **0x0800** (header bytes `62 a0 35 | 08 00` after the version at +0x16), so the guard decides on the boot-header byte 0x25 alone: an image is refused only if header byte 0x25 is 0xFF, which is exactly what the micro boot's own Winbond header repair writes (bytes 0x24-0x2D = 0xFF). I: factory headers carry a board/revision byte there; a unit whose header was rebuilt by the micro boot would reject 0x0800-type images (status 6) on every later reload. We cannot read our unit's header (ISP flash 0), so this stays a hazard note, not a finding about our unit.

**Comparison with Intel's M10MO driver** (`m10mo.h` / `m10mo_fw.c`, Intel 2014, ASUS ZenFone 2 kernel; read 2026-12-16 from public mirrors github.com/kirananto/ZENFONE2 and github.com/BORETS24/Kernel-for-Asus-Zenfone-2):
| M10MO define (value) | Micro boot use | Match |
|---|---|---|
| `CATEGORY_FLASHROM` 0x0F "FlashROM-Writer Mode only" | only category in table 0x34DC | yes |
| `M10MO_BYTE_READ/WRITE` 0x01/0x02, `MEMORY_READ/WRITE_8/16/32BIT` 0x03-0x08 | `i2c_rx_byte_proto` cmd 1-8, `sio_cmd_execute` cmd 1-8 | yes |
| `REG_FLASH_ADD` 0x00 (32-bit) | 0F.00-03 flash address (erase / program / checksum start) | yes |
| `REG_FLASH_BYTE` 0x04 (16-bit; driver comment "64k sent as 0") | 0F.04-05 program size; **0 → 0x10000** in `catf_command_poll` | yes, incl. the 0 = 64 KB rule |
| `REG_FLASH_ERASE` 0x06: SECTOR 1, CHIP 2, BLOCK64K 4, BLOCK32K 8; driver polls until 0 | 1 → 0x20, 2 → 0xC7, 4 → 0xD8, 8 → 0x52; bit cleared when done | yes |
| `REG_FLASH_WRITE` 0x07 = 1 (`START_PRG`) | program from RAM | yes |
| `REG_FLASH_CHECK` 0x09: 2 = partial (with `REG_CHECK_SUM_SIZE`), 4 = full | 4 → 2 MB sum, 2 → 0F.5C bytes, 1 → abort | yes |
| `REG_FLASH_SUM` 0x0A (16-bit) | 0F.0A-0B | yes |
| `REG_CAM_START_ADD` 0x0C | 0F.0C-0F (default 0x27C00040) | yes |
| `REG_CAM_START` 0x12 | 0F.12 = 1/2/3 | yes |
| `REG_DATA_RAM_ADDR` 0x14 (driver writes `SDRAM_BUFFER_ADDRESS` 0x20000000) | 0F.14 default **0x20000000** (`catf_regs_init_defaults`), SIO receive destination | yes, same value |
| `REG_DATA_TRANS_SIZE` 0x18 | 0F.18 (default 0x1FF000) | yes |
| `REG_PLL_VALUES` 0x1C "2 dividers, 2 multipliers" (e.g. 0x00170141 for 24 MHz) | 0F.1C-21 → `pll_reprogram` | yes |
| `REG_SDRAM_CFG` 0x48 (driver writes 0x0608) | 0F.48-49 | yes (value not checked here) |
| `REG_RAM_START` 0x4A: SRAM 1, SDRAM 2; driver polls until it clears | 1 = SRAM path 0x6007xxxx, 2 = SDRAM init + SIO receive, 3 = clear | yes |
| `REG_SIO_MODE` 0x4B: RISING 0x4C, FALLING 0x44 | 0F.4B default 0x4C; `sio_slave_config_mode` 0x4C/0x44 | yes |
| `REG_FW_READ` 0x57: 1 read, 0 none (flash at 0x18000000) | 0F.57 → `sfc_xip_mode_set` (memory-mapped read) | yes |
| `REG_CHECK_SUM_SIZE` 0x5C (32-bit) | 0F.5C default 0x200000 | yes |
| `m10mo_fw.c`: `0x13000005 ← 0x7F` flash controller, `SDRAM_BUFFER_ADDRESS` 0x20000000, `M10MO_FLASH_READ_BASE_ADDR` 0x18000000, `FW_SIZE` 0x200000, port tables 0x90001000/1100/1200 | `sfc_hw_init` 0x2A08, 0F.14, XIP window, 2 MB checksum, GPIO block | yes |
| not in the driver | 0F.10 status (1/3/4/5/6), 0F.13 SIO sub-mode, 0F.51 GNSO reload, 0F.52-55 status-register op, 0F.58 raw opcode, 0F.5A SFC clock, 0F.60-D3 DRAM timings, Winbond header repair, status-6 guard | Elgato/Fujitsu additions or simply unused by Intel's driver |

Every flash register Intel's driver defines exists here at the same number with the same value semantics (19/19). Difference in procedure: the Intel driver erases block by block over I2C and programs either over SPI (`m10mo_sio_write`) or in 64-B I2C chunks; the Facecam's micro boot erases and programs by itself after one SPI stream, without host-driven 0F commands.

### Final ISP naming (main firmware, 2026-12-16)
Merged `re/isp_names2.tsv` + `isp_names3.tsv` + `isp_names4.tsv` (later round wins) into `work/isp/isp_names_final.tsv` (740 rows); applied to a copy of the Round-2 project, **`work/ghidra_isp_final`**, with `IspApplyNames2.java` (now turns rows inside a function or marked "not a Ghidra function"/"(label" into labels, so the function count stays 1581); decompile `work/isp/decomp_final` (+ `main_annot.c`). Result: **735 renamed + 5 labels, 0 created, 0 failed; 1580 decompiled / 1 failure (data junk, as before); 738 / 1581 index functions named = 46.7 %** (735 from the tsv files + `isp_reset_entry`, `__ARM_common_switch8`, `FIQ`); 15 more carry only Ghidra string labels (`s_…`). Per region: main code 628/1338, second-core copy at 0x27D00000 104/237, ITCM 6/6.
Conflicts (same address, different name), all resolved in favour of the later round, each already documented as a rename: 0x27C0E970 `rtos_post_event_sync` → `rtos_wait_message` (R3); 0x27C555F0 `mipi_out_set_datatype_mode` → `mipi_rx_set_datatype` (R3); 0x27C556F2 `out_path_enable_a` → `sen_input_path_select` (R3); 0x27C55A00 `pipe_ctrl_phase` → `raw_wdma_ctrl` (R3); 0x27C56E0C `out_resize_config` → `mipi_out_desc_select` (R4); 0x27C0F576 `tick_timer_isr` → `ipc_core2_done_isr` (R4); 0x27C0F5A0 `tick_timer_init` → `ipc_init_core2_release` (R4); 0x27D0024E `core2_irq_init` → `core2_main_loop` (R4). No name is used for two addresses. (`re/isp_names.tsv` does not exist; `work/isp/isp_names.tsv` is the round-1 Ghidra export, not a name list.)

### Open points closed (2026-12-16)
- **Second-core start (V, one step I):** the main core's RVCT region table 0x27CB7708 copies the core2 image to 0x27D00000 **and a 12-byte trampoline 0x27CD0834 → 0x01000000**: `ldr r1,[pc]; bx r1; .word 0x27D00000`. Clocks/resets: boot code sets 0x90000120 = 0x01000000 (everything released except **bit 24**; in `host_if_init` 0x27C63600 after `catregs_init_defaults`), and `ipc_init_core2_release` 0x27C0F5A0 sets 0xFFF62004 low 6 bits = 1 and **clears 0x90000120 bit 24**. So core2 leaves reset after the main core has placed its program and the trampoline; I: core2's reset fetch lands in the on-chip SRAM at 0x01000000 (the same RAM the ROM uses for the micro boot at 0x01000100) and the trampoline jumps to `core2_reset_entry` 0x27D00000. The micro boot keeps bit 24 set (0xFFFDFFFF / 0xFFFDBFFF), so core2 never runs during updates. Role of 0xFFF62004 (0x28 in the micro boot, 1 before core2 release) still unknown.
- **02.0C noise reduction (XU 18):** chain is CX3 XU 18 → ISP 02.0C (TCM 0x403A, default 1 from `catregs_init_defaults`) → `mode_params_from_catregs` → S+0x2320 (S = 0x27CC8940) → copied as a byte to **S+0xAC** in `proc_pass_kick` 0x27C6BB86 (strb at 0x27C6BCAE, every video pass) and to +0x1B4 / +0xAC in the capture paths (`cap_pass_setup` 0x27C66F62, `s_PreFlash_on` 0x27C65188, 0x27C64E9E, 0x27C68598). **No reader of those bytes was found** (typed byte reads at +0xAC/+0x1B4, pass-relative +0x80/+0x188, absolute 0x27CC89EC and base-0x27CC0000 + 0x89EC forms; the only hits are unrelated IQ/sensor tables). I: the NR switch is stored per pass but drives no register in this firmware (dead setting); a live A/B test with XU 18 (a SET_CUR, needs the user's OK) would settle it. The 0x60020AB0-0xC1A NR-type stages and the B2R block 0x60009800 take their values from IQ tables only.
