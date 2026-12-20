"""Read big-endian words/bytes from the ISP main image by address (0x27C00000 base, RW at 0x27D00000).
Usage: isp_peek.py addr [count] [w|b|s]"""
import sys, struct
B = open(__file__.replace('tools\\isp_peek.py', 'work\\isp\\isp_blob.bin').replace('tools/isp_peek.py', 'work/isp/isp_blob.bin'), 'rb').read()
def off(a):
    if 0x27D00000 <= a < 0x27D0C2C0: return a - 0x27D00000 + 0xC8574
    if 0x27DFC000 <= a < 0x27E00000: return a - 0x27DFC000 + 0x200000
    if 0x27C00000 <= a < 0x27CD1000: return a - 0x27C00000 + 0x4000
    if 0x01000100 <= a < 0x01004100: return a - 0x01000100
    raise ValueError(hex(a))
def word(a): return struct.unpack_from('>I', B, off(a))[0]
if __name__ == '__main__':
    a = int(sys.argv[1], 16); n = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    mode = sys.argv[3] if len(sys.argv) > 3 else 'w'
    if mode == 'w':
        for i in range(n): print('%08x: %08x' % (a + 4 * i, word(a + 4 * i)))
    elif mode == 'b':
        o = off(a); print(B[o:o + n].hex(' '))
    else:
        o = off(a); print(B[o:o + n])
