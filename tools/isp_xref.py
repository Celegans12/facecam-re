"""Find Thumb BL/BLX and ARM BL call sites to given targets in the ISP main image (0x27C00000 = blob 0x4000).
Usage: isp_xref.py target_hex [target_hex ...]"""
import sys, struct
B = open(__file__.replace('tools\\isp_xref.py', 'work\\isp\\isp_blob.bin').replace('tools/isp_xref.py', 'work/isp/isp_blob.bin'), 'rb').read()
BASE, LO, HI = 0x27C00000, 0x4000, 0xC8574
tg = set(int(t, 16) & ~1 for t in sys.argv[1:])
for o in range(LO, HI - 4, 2):
    h1, h2 = struct.unpack_from('>HH', B, o)
    a = o - LO + BASE
    if h1 >> 11 == 0x1E and (h2 >> 11) in (0x1F, 0x1D):
        off = ((h1 & 0x7FF) << 12) | ((h2 & 0x7FF) << 1)
        if off & 0x400000: off -= 0x800000
        t = a + 4 + off
        if h2 >> 11 == 0x1D: t &= ~3
        if t in tg: print('thumb %s %08x -> %08x' % ('bl ' if h2 >> 11 == 0x1F else 'blx', a, t))
    if o % 4 == 0:
        w = struct.unpack_from('>I', B, o)[0]
        if (w >> 24) == 0xEB:
            off = w & 0xFFFFFF
            if off & 0x800000: off -= 0x1000000
            t = a + 8 + off * 4
            if t in tg: print('arm bl %08x -> %08x' % (a, t))
