"""Static map of CX3 -> Fujitsu ISP category-register traffic (offline, image only).

Usage: python -I tools/cx3_isp_cmds.py [work/4.09/cx3_sram_40003000.bin] [work/decomp/...functions.tsv]
Needs capstone (C:/tools/re-venv has it).

The CX3 app keeps one 8-byte descriptor per ISP register in SRAM .data:
    {category, byte, data[5], len}
FUN_40010a44(desc) writes it (I2C 0x3E: [len+4, 0x02, cat, byte, data..]); FUN_40010880(desc) reads it
([5, 0x01, cat, byte, len] then len+1 bytes into desc+2). Many writes are the same code inlined
(CyU3PI2cTransmitBytes 0x4001a194 called directly). This script lists, per function, every
descriptor it loads, the immediate bytes it stores into it, and the helper calls it makes, using a
simple linear register tracker (literal-pool loads, mov/add immediates, strb).
"""
import sys, struct
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
from capstone.arm import ARM_OP_REG, ARM_OP_IMM, ARM_OP_MEM

BASE = 0x40003000
IMG = sys.argv[1] if len(sys.argv) > 1 else 'work/4.09/cx3_sram_40003000.bin'
TSV = sys.argv[2] if len(sys.argv) > 2 else 'work/decomp/cx3_sram_40003000.bin.functions.tsv'
img = open(IMG, 'rb').read()

# descriptor tables: main table and the cat-0x0D template table used by FUN_40010b24
DESC_LO, DESC_HI = 0x400324AE, 0x40032646
TMPL_LO, TMPL_HI = 0x40017711, 0x40017711 + 8 * 11
HELPERS = {
    0x40010A44: 'WR', 0x40010880: 'RD', 0x40010B58: 'MEMWR', 0x40010C34: 'MEMRD',
    0x40010828: 'WAITINT', 0x40010970: 'WAITSTAT', 0x400109AC: 'POLLSTAT', 0x40010B24: 'TMPLWR',
    0x4001A194: 'I2C_TX', 0x40019E24: 'I2C_RX', 0x40011CF8: 'MICROBOOT', 0x40012688: 'DL2M',
    0x40010D58: 'SETRES', 0x40011C44: 'F11C44', 0x400125CC: 'F125CC',
}


def w32(a):
    o = a - BASE
    return struct.unpack_from('<I', img, o)[0] if 0 <= o <= len(img) - 4 else None


# second descriptor copy used only by the HID dispatcher FUN_40004698 (cases F3/F4/F5)
HID_DESC = (0x40030002, 0x4003000A, 0x40030012)

# meaning of each register as used by the CX3 code (V = verified from code/strings, I = inferred)
ANNOT = {
    (0x00, 0x0B): 'V system mode: 1 = stop (param mode), 2 = streaming (monitor), 9 = still capture (FUN_400110cc/40011128/40010f34)',
    (0x00, 0x10): 'V interrupt enable, written 0xED by FUN_4001162c after AWB/AE status INT',
    (0x00, 0x15): 'V sensor-connection value; FUN_40011f5c fakes 7 in RAM, never read from ISP',
    (0x00, 0x1C): 'V interrupt factor, read after GPIO 0x2C INT: 0 ROM-boot ready, 1 mode change/start done, 8 capture done',
    (0x01, 0x01): 'V monitor (output) size code from mode table byte 3 (0x68 960x540, 0x21 720p, 0x28 1080p30, 0x48 1080p60...); 0x28/0x29 for still',
    (0x01, 0x03): 'V "ldcEN" (lens distortion corr.), 0 when ISP FW version bytes 0x1b+0x1c > 0xA5, and before stills',
    (0x01, 0x07): 'V output format: 3 = uncompressed (UYVY), 0x0A = MJPEG',
    (0x01, 0x08): 'V from mode record byte 0 (0->3, 1->1, else 0); all records 0 -> 3. Meaning I',
    (0x02, 0x01): 'V zoom (CT zoom abs, low byte)',
    (0x02, 0x0C): 'V noise reduction on/off (XU 0x12, profile)',
    (0x02, 0x12): 'V written 0/1 only when flag 0x40032e84 set (alt. sensor/IR path). Meaning I',
    (0x02, 0x20): 'V contrast (PU 3)',
    (0x02, 0x21): 'V saturation (PU 7)',
    (0x02, 0x22): 'V sharpness (PU 8)',
    (0x02, 0x27): 'V AE status, polled until != 1 (3 ok, 2 err 0x84) - FUN_40011334 "AECheckStatus"',
    (0x02, 0x28): 'V AWB status, polled until != 1 - FUN_400115a0 "AwbCheckStatus"',
    (0x03, 0x00): 'V AE lock (XU 0x19)',
    (0x03, 0x01): 'V AE metering mode (XU 8); 0 = AE off (manual exposure, CT AE mode 4)',
    (0x03, 0x03): 'V AE speed (XU 0x15)',
    (0x03, 0x06): 'V power-line/flicker: 0 off, 1 50 Hz, 2 60 Hz; 0x11/0x12 when XU 0x1C PLF-mode = 1 (PU 5)',
    (0x03, 0x0A): 'V AE frame-rate code from mode record byte 4 (4 fixed / 0 when exposure-priority flag set, HID B8)',
    (0x03, 0x0D): 'V AE "apply" strobe, written 1 after every AE change',
    (0x03, 0x14): 'V shutter high byte (50 us units; UVC exposure abs x2, XU 0x14 direct)',
    (0x03, 0x15): 'V shutter low byte',
    (0x03, 0x21): 'V brightness / EV bias while AE auto (PU 2)',
    (0x03, 0x22): 'V AE current value byte (XU 0x1A reads 03.22-03.25)',
    (0x03, 0x23): 'V see 03.22', (0x03, 0x24): 'V see 03.22', (0x03, 0x25): 'V see 03.22',
    (0x03, 0x26): 'V AE target value byte (XU 0x1B reads 03.26-03.29)',
    (0x03, 0x27): 'V see 03.26', (0x03, 0x28): 'V see 03.26', (0x03, 0x29): 'V see 03.26',
    (0x03, 0x9A): 'V brightness = ISO/gain while AE manual (PU 2)',
    (0x06, 0x02): 'V AWB mode: 1 auto, 2 manual (PU 0xB / 0xA)',
    (0x06, 0x03): 'V written 8 before manual WB temperature (preset = colour temp). Meaning I',
    (0x06, 0x0C): 'V AWB "apply" strobe = 1',
    (0x06, 0x92): 'V WB temperature / 100 (PU 0xA)',
    (0x0A, 0x02): 'V 2-byte checksum of ISP firmware, read after 2M download and at boot (fail -> OTA)',
    (0x0B, 0x00): 'V still capture format (0 for fmt 1). Meaning I',
    (0x0B, 0x01): 'V still capture size code 0x28',
    (0x0B, 0x0F): 'V 4 bytes 00 FE 1F 00 in MJPEG mode (JPEG max size 0x1FFE00 = 2096640?) I',
    (0x0C, 0x09): 'V written 1 three times after capture INT (capture transfer start) I',
    (0x0D, 0x00): 'V ISP colour-bar / test output 0/1 used instead of 00.0B when colour bars on (HID F1)',
    (0x0D, 0x1D): 'V sensor colour bars 0/1 (HID F2)',
    (0x0D, 0x6F): 'V LED on/off (XU 0x0F "LED flash", HID A1 LED modes, blink timer)',
    (0x0D, 0x75): 'V template idx 10, written 1 at init: "ISP Sensor Reset Release"',
    (0x0F, 0x0C): 'V 4 bytes 01 00 01 00 = start address 0x01000100 of microboot',
    (0x0F, 0x10): 'V boot status: 1 ROM boot ready, 4 microboot running, 5 2M download received',
    (0x0F, 0x12): 'V boot command: 2 = run microboot, 1 = start camera firmware (from ISP flash)',
    (0x0F, 0x57): 'V 1 = map ISP flash for version read (mem read 0x18001000, 32 B), then 0',
}
FUNC_ROLE = {
    0x40011184: 'CyCx3_Isp_AEModeControl', 0x4001126C: 'CyCx3_Isp_ManualExposureControl',
    0x400113C0: 'CyCx3_Isp_AwbModeControl', 0x400114A4: 'CyCx3_Isp_MWBTempValue',
    0x40011730: 'CyCx3_Isp_ZoomControl', 0x400117A8: 'CyCx3_Isp_BrightnessControl',
    0x40011864: 'CyCx3_Isp_ContrastControl', 0x400118D4: 'PLF/flicker (PU 5)',
    0x40011930: 'CyCx3_Isp_SaturationControl', 0x400119A0: 'CyCx3_Isp_AESpeedControl',
    0x40011A10: 'AE current value (XU 0x1A)', 0x40011AA0: 'AE target value (XU 0x1B)',
    0x40011B30: 'CyCx3_Isp_SharpnessControl', 0x40011BA8: 'CyCx3_Isp_GetFirmwareVersion',
    0x40011C44: 'CyCx3_Isp_Camera_Firmware_Start', 0x40011CF8: 'ISP microboot download (I2C mem write)',
    0x40011E30: 'CyCx3_Isp_DisplaySensorColourBars', 0x40011EC4: 'CyCx3_Isp_DisplayIspColourBars',
    0x40011F74: 'AE lock (XU 0x19)', 0x40011FD0: 'CyCx3_Isp_XUAEMeteringModeCtrl',
    0x40012054: 'CyCx3_Isp_XUNoiseReductionCtrl', 0x40012118: 'LED (XU 0x0F)',
    0x40012160: 'OTA check (CX3 flash 0x64100 header vs ISP version, flag 0x5FD00, 0A.02)',
    0x40012338: 'ISP microboot sequence', 0x40012688: '2M ISP firmware download over SPI (CS GPIO 0x1A)',
    0x40010D58: 'Set resolution (stream mode)', 0x40010FFC: 'Still: set capture resolution',
    0x40010F34: 'Still: capture start', 0x40010F9C: 'Still: back to monitor',
    0x400110CC: 'stream stop', 0x40011128: 'stream start', 0x4001162C: 'AWB/AE INT status check',
    0x40011334: 'CyCx3_Isp_AECheckStatus', 0x400115A0: 'CyCx3_Isp_AwbCheckStatus',
    0x40009FFC: 'retain (re-apply) all PU/CT controls', 0x4000767C: 'ISP sensor reset release',
}


def desc(a):
    if a in HID_DESC:
        return img[a - BASE:a - BASE + 8]
    if DESC_LO <= a < DESC_HI and (a - DESC_LO) % 8 == 0 or TMPL_LO <= a < TMPL_HI and (a - TMPL_LO) % 8 == 0:
        r = img[a - BASE:a - BASE + 8]
        return r
    return None


def dname(a):
    r = desc(a)
    return 'desc@%08X{cat %02X byte %02X len %d}' % (a, r[0], r[1], r[7]) if r else '%08X' % a


def funcs():
    out = []
    if TSV.endswith('.c'):  # Ghidra C dump: '// ---- NAME @ addr' headers, size = gap to next one
        import re
        st = [(int(m.group(2), 16), m.group(1)) for m in re.finditer(r'^// ---- (\S+) @ ([0-9a-fA-F]{8})', open(TSV, encoding='utf-8', errors='replace').read(), re.M)]
        st = sorted(x for x in st if x[0] >= BASE)
        return [(a, n, min((st[i + 1][0] if i + 1 < len(st) else a + 0x400) - a, 0x2000)) for i, (a, n) in enumerate(st)]
    for line in open(TSV, encoding='utf-8'):
        p = line.rstrip('\n').split('\t')
        if len(p) < 3 or not p[0][:1].isdigit():
            continue
        a = int(p[0], 16)
        if a >= BASE:
            out.append((a, p[1], int(p[2])))
    return out


md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
md.detail = True


def analyse(fa, size):
    o = fa - BASE
    code = img[o:o + size + 4]  # body size from Ghidra; may include pool words (harmless)
    regs = {}
    ev = []
    for ins in md.disasm(code, fa):
        if ins.address >= fa + size:
            break
        ops = ins.operands
        m = ins.mnemonic
        try:
            if m == 'ldr' and ops[1].type == ARM_OP_MEM and ops[1].mem.base == 11 + 4 and ops[1].mem.index == 0:
                # pc-relative (capstone reg id for pc differs; handled below)
                pass
        except Exception:
            pass
        if m.startswith('ldr') and len(ops) == 2 and ops[1].type == ARM_OP_MEM and ins.reg_name(ops[1].mem.base) == 'pc' and m == 'ldr':
            lit = ins.address + 8 + ops[1].mem.disp
            regs[ins.reg_name(ops[0].reg)] = w32(lit)
            v = regs[ins.reg_name(ops[0].reg)]
            if v is not None and (desc(v) or DESC_LO - 0x10 <= v < DESC_HI):
                ev.append((ins.address, 'LOAD', dname(v)))
            continue
        if m in ('mov', 'mvn') and len(ops) == 2:
            d = ins.reg_name(ops[0].reg)
            if ops[1].type == ARM_OP_IMM:
                regs[d] = ops[1].imm & 0xFFFFFFFF if m == 'mov' else (~ops[1].imm) & 0xFFFFFFFF
            elif ops[1].type == ARM_OP_REG and ops[1].shift.type == 0:
                regs[d] = regs.get(ins.reg_name(ops[1].reg))
            else:
                regs[d] = None
            continue
        if m in ('add', 'sub') and len(ops) == 3 and ops[2].type == ARM_OP_IMM and ops[1].type == ARM_OP_REG:
            s = regs.get(ins.reg_name(ops[1].reg))
            regs[ins.reg_name(ops[0].reg)] = None if s is None else (s + (ops[2].imm if m == 'add' else -ops[2].imm)) & 0xFFFFFFFF
            continue
        if m in ('strb', 'strh', 'str') and ops[1].type == ARM_OP_MEM and ops[1].mem.index == 0:
            b = regs.get(ins.reg_name(ops[1].mem.base))
            if b is not None:
                tgt = (b + ops[1].mem.disp) & 0xFFFFFFFF
                for k in range(0, 8):
                    if desc(tgt - k) and k >= 2:
                        v = regs.get(ins.reg_name(ops[0].reg))
                        ev.append((ins.address, 'STORE', '%s data[%d] (%s) = %s' % (
                            dname(tgt - k), k - 2, m, '0x%X' % v if v is not None else 'reg ' + ins.reg_name(ops[0].reg))))
                        break
            continue
        if m in ('bl', 'blx') and ops and ops[0].type == ARM_OP_IMM:
            t = ops[0].imm
            if t in HELPERS:
                args = [regs.get('r%d' % i) for i in range(3)]
                a0 = args[0]
                s = HELPERS[t] + '(' + ', '.join(
                    (dname(x) if (x is not None and desc(x)) else ('0x%X' % x if x is not None else '?')) for x in args) + ')'
                ev.append((ins.address, 'CALL', s))
            for r in ('r0', 'r1', 'r2', 'r3', 'r12', 'lr'):
                regs[r] = None
            continue
        # anything else writing a register: forget it
        try:
            (rr, wr) = ins.regs_access()
            for r in wr:
                regs[ins.reg_name(r)] = None
        except Exception:
            pass
    return ev


def main():
    fs = funcs()
    print('# CX3 -> ISP category register map, generated by tools/cx3_isp_cmds.py')
    print('# descriptor table 0x%08X-0x%08X ({cat,byte,data[5],len}):' % (DESC_LO, DESC_HI))
    for a in range(DESC_LO, DESC_HI, 8):
        r = img[a - BASE:a - BASE + 8]
        print('#   %08X cat %02X byte %02X len %d init %-14s %s' % (a, r[0], r[1], r[7], r[2:2 + r[7]].hex(' '), ANNOT.get((r[0], r[1]), '')))
    for a in HID_DESC:
        r = img[a - BASE:a - BASE + 8]
        print('#   %08X cat %02X byte %02X len %d (HID-path copy)' % (a, r[0], r[1], r[7]))
    print('# template table 0x40017711 (FUN_40010b24):')
    for i in range(11):
        a = TMPL_LO + 8 * i
        r = img[a - BASE:a - BASE + 8]
        print('#   [%2d] %08X %s' % (i, a, r.hex(' ')))
    for fa, name, size in fs:
        ev = analyse(fa, size)
        if any(e[1] in ('LOAD', 'STORE') or (e[1] == 'CALL' and not e[2].startswith(('I2C_', 'F11C44', 'F125CC'))) for e in ev):
            print('\n== %s @ %08X  %s' % (name, fa, FUNC_ROLE.get(fa, '')))
            for a, k, s in ev:
                print('  %08X %-5s %s' % (a, k, s))


if __name__ == '__main__':
    main()
