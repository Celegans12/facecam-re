"""Disassemble the big-endian ISP images with capstone (ARM or Thumb, BE).
Usage: isp_dis.py <micro|main> addr count [t]   (t = Thumb)
micro: blob 0 = 0x01000100 (and ITCM copy 0x0 = blob 0x220); main: 0x27C00000 = blob 0x4000."""
import sys, capstone
B = open(__file__.replace('tools\\isp_dis.py', 'work\\isp\\isp_blob.bin').replace('tools/isp_dis.py', 'work/isp/isp_blob.bin'), 'rb').read()
img, a, n = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3])
thumb = len(sys.argv) > 4 and sys.argv[4] == 't'
if img == 'micro':
    off = a - 0x01000100 if a >= 0x01000000 else a + 0x220
else:
    off = a - 0x27C00000 + 0x4000
md = capstone.Cs(capstone.CS_ARCH_ARM, (capstone.CS_MODE_THUMB if thumb else capstone.CS_MODE_ARM) | capstone.CS_MODE_BIG_ENDIAN)
for i in md.disasm(B[off:off + n * 4], a):
    print('%08x: %-10s %-8s %s' % (i.address, i.bytes.hex(), i.mnemonic, i.op_str))
