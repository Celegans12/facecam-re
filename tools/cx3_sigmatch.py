"""Name CX3 image functions by matching Cypress FX3 SDK static libraries (offline).

For every FUNC symbol in the given .a archives (ELF ARM objects), take its code bytes, mask
relocated fields (BL/B offsets, literal-pool words, MOVW/MOVT) and search the flat CX3 image
(SRAM 0x40003000 + I-TCM 0x100) for a unique match. Then propagate: a BL/B inside a matched
function whose relocation names symbol S gives S's address (call-ref names), and ABS32 pool
words give data symbol addresses.
Run: tools/.venv/Scripts/python.exe -I tools/cx3_sigmatch.py OUT.tsv LIBDIR_OR_A [...]
"""
import sys, os, re, struct, glob, collections
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection
import io

SRAM = 0x40003000
img = open('work/4.09/cx3_sram_40003000.bin', 'rb').read()
itcm = open('work/4.09/cx3_00000100.bin', 'rb').read()
REGIONS = [(SRAM, img), (0x100, itcm)]

def ar_members(path):
    d = open(path, 'rb').read()
    if not d.startswith(b'!<arch>\n'):
        return
    p, longnames = 8, b''
    while p + 60 <= len(d):
        h = d[p:p+60]; name = h[:16].decode('latin1').strip(); size = int(h[48:58])
        body = d[p+60:p+60+size]
        if name == '//':
            longnames = body
        elif name not in ('/', '/SYM64/') and body[:4] == b'\x7fELF':
            if name.startswith('/') and name[1:].isdigit():
                o = int(name[1:]); name = longnames[o:longnames.index(b'\n', o)].decode().rstrip('/')
            yield name.rstrip('/'), body
        p += 60 + size + (size & 1)

def funcs_of(obj):
    e = ELFFile(io.BytesIO(obj))
    symtab = e.get_section_by_name('.symtab')
    if symtab is None: return []
    syms = list(symtab.iter_symbols())
    relocs = collections.defaultdict(list)  # section index -> [(off, type, symname)]
    for s in e.iter_sections():
        if isinstance(s, RelocationSection):
            tgt = s['sh_info']
            for r in s.iter_relocations():
                sym = syms[r['r_info_sym']]
                nm = sym.name
                if not nm and sym['st_shndx'] not in ('SHN_UNDEF', 'SHN_ABS'):
                    nm = '@sec:' + e.get_section(sym['st_shndx']).name
                relocs[tgt].append((r['r_offset'], r['r_info_type'], nm))
    out = []
    for sym in syms:
        if sym['st_info']['type'] != 'STT_FUNC' or not isinstance(sym['st_shndx'], int): continue
        sec = e.get_section(sym['st_shndx'])
        data = sec.data(); v = sym['st_value']; thumb = v & 1; v &= ~1
        size = sym['st_size'] or (len(data) - v)
        code = bytearray(data[v:v+size])
        mask = bytearray(b'\xff' * len(code))
        rl = []
        for off, typ, nm in relocs[sym['st_shndx']]:
            if not (v <= off < v + size): continue
            o = off - v
            if typ in (28, 29, 1):  # R_ARM_CALL, R_ARM_JUMP24, PC24 -> low 24 bits
                for k in range(3): mask[o+k] = 0
            elif typ == 2:  # ABS32
                for k in range(4): mask[o+k] = 0
            elif typ in (43, 44):  # MOVW/MOVT
                mask[o] = 0; mask[o+1] = 0; mask[o+2] &= 0xF0
            else:
                for k in range(4):
                    if o+k < len(mask): mask[o+k] = 0
            rl.append((o, typ, nm))
        out.append((sym.name, bytes(code), bytes(mask), rl, thumb, sym['st_info']['bind']))
    return out

def search(code, mask):
    # anchor on the longest fully-unmasked run
    best, cur, bs = (0, 0), 0, 0
    for i, m in enumerate(mask + b'\x00'):
        if m == 0xff:
            if cur == 0: bs = i
            cur += 1
        else:
            if cur > best[1]: best = (bs, cur)
            cur = 0
    a0, alen = best
    if alen < 8: return []
    key = code[a0:a0+min(alen, 32)]
    hits = []
    for base, buf in REGIONS:
        p = buf.find(key)
        while p >= 0:
            st = p - a0
            if st >= 0 and st % 2 == 0 and st + len(code) <= len(buf):
                ok = True
                for i in range(len(code)):
                    if (buf[st+i] ^ code[i]) & mask[i]: ok = False; break
                if ok: hits.append(base + st)
            p = buf.find(key, p + 1)
    return hits

def rd(addr):
    for base, buf in REGIONS:
        if base <= addr < base + len(buf) - 3: return struct.unpack_from('<I', buf, addr - base)[0]
    return None

def main():
    outp = sys.argv[1]
    libs = []
    for a in sys.argv[2:]:
        libs += sorted(glob.glob(os.path.join(a, '**', '*.a'), recursive=True)) if os.path.isdir(a) else [a]
    names = collections.defaultdict(set)    # addr -> {(name, src, method)}
    fnmatch = {}
    for lib in libs:
        for mem, obj in ar_members(lib):
            try: fs = funcs_of(obj)
            except Exception as ex: continue
            for name, code, mask, rl, thumb, bind in fs:
                if len(code) < 12: continue
                hits = search(code, mask)
                if len(hits) != 1: continue
                a = hits[0]
                src = os.path.relpath(lib).replace('\\', '/') + ':' + mem
                names[a].add((name, src, f'bytes{len(code)}'))
                fnmatch.setdefault((a, name), (code, rl, thumb, src))
    # propagate call/data refs from matched bodies
    for (a, name), (code, rl, thumb, src) in fnmatch.items():
        for o, typ, nm in rl:
            if not nm or nm.startswith('@sec:') or thumb: continue
            w = rd(a + o)
            if w is None: continue
            if typ in (28, 29, 1):
                off = w & 0xFFFFFF
                if off & 0x800000: off -= 1 << 24
                tgt = a + o + 8 + off * 4
                names[tgt].add((nm, f'call from {name}', 'callref'))
            elif typ == 2:
                names[w & ~1 if (w & 1) else w].add((nm, f'ref from {name}', 'dataref'))
    with open(outp, 'w') as f:
        f.write('address\tname\tmethod\tsource\talt_names\n')
        for a in sorted(names):
            s = names[a]
            byname = collections.Counter(n for n, _, _ in s)
            meths = sorted({m for _, _, m in s})
            best = max(byname, key=lambda n: (any(m.startswith('bytes') for nn, _, m in s if nn == n), byname[n]))
            alts = ','.join(sorted(set(byname) - {best}))
            srcs = sorted({src for n, src, _ in s if n == best})
            f.write(f'{a:08x}\t{best}\t{"/".join(meths)}\t{srcs[0]}\t{alts}\n')
    print(len(names), 'addresses named ->', outp)

main()
