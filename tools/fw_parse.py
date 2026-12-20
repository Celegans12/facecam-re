"""Offline parser for Elgato Facecam firmware files (FW_Facecam_Base_*.bin).

Layout found 2026-12-16 (fw 4.09): 0x80-byte Elgato header, then a Cypress FX3/CX3
boot image ("CY" + sections of {len_words, addr, data}, end record {0, entry}, checksum),
then whatever follows. Read-only, never talks to the camera.
Run: tools/.venv/Scripts/python.exe -I tools/fw_parse.py <fw.bin> [--extract outdir]
"""
import struct, sys, os, hashlib, math, collections

def entropy(b):
    if not b: return 0
    c = collections.Counter(b); n = len(b)
    return -sum(v/n*math.log2(v/n) for v in c.values())

def parse_cy(d, off):
    assert d[off:off+2] == b'CY', 'no CY magic'
    ctl, typ = d[off+2], d[off+3]
    p = off + 4; secs = []; csum = 0
    while True:
        ln, addr = struct.unpack_from('<II', d, p); p += 8
        if ln == 0:
            entry = addr; break
        data = d[p:p+ln*4]
        for (w,) in struct.iter_unpack('<I', data): csum = (csum + w) & 0xFFFFFFFF
        secs.append((addr, ln*4, p)); p += ln*4
    stored = struct.unpack_from('<I', d, p)[0]; p += 4
    return dict(ctl=ctl, type=typ, sections=secs, entry=entry, csum_stored=stored, csum_calc=csum, end=p)

def main():
    path = sys.argv[1]; d = open(path, 'rb').read()
    print(f'{path}: {len(d)} B sha256 {hashlib.sha256(d).hexdigest()}')
    h = d[:0x80]
    print('header magic', h[:4].hex(), 'text', h[4:0x2d].decode('ascii','backslashreplace'))
    print('header 0x2d..0x40 words:', h[0x2d:0x40].hex(' '))
    print('header 0x40..0x80 (64 B):', h[0x40:0x80].hex())
    cy = parse_cy(d, 0x80)
    print(f"CY image: ctl=0x{cy['ctl']:02x} type=0x{cy['type']:02x} entry=0x{cy['entry']:08x} checksum stored=0x{cy['csum_stored']:08x} calc=0x{cy['csum_calc']:08x} {'OK' if cy['csum_stored']==cy['csum_calc'] else 'MISMATCH'}")
    for a, l, p in cy['sections']:
        print(f'  section addr 0x{a:08x} len 0x{l:x} file 0x{p:x}')
    end = cy['end']; rest = d[end:]
    print(f'CY image ends at 0x{end:x} ({end-0x80} B); trailing {len(rest)} B')
    # coarse map of the rest
    blk = 0x10000
    for i in range(0, len(rest), blk):
        b = rest[i:i+blk]
        print(f'  +0x{end+i:06x}: ent {entropy(b):.2f} zero {b.count(0)/len(b):.2f} head {b[:16].hex()}')
    if '--extract' in sys.argv:
        out = sys.argv[sys.argv.index('--extract')+1]; os.makedirs(out, exist_ok=True)
        for a, l, p in cy['sections']:
            open(os.path.join(out, f'cx3_{a:08x}.bin'), 'wb').write(d[p:p+l])
        open(os.path.join(out, 'cx3_image.img'), 'wb').write(d[0x80:end])
        open(os.path.join(out, 'trailer.bin'), 'wb').write(rest)
        print('extracted to', out)

if __name__ == '__main__':
    main()
