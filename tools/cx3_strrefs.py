"""List CX3 strings with the functions whose literal pools point at them (offline).

A string's address = start of its NUL-delimited run in the flat SRAM image; a literal pool word
pointing anywhere inside the string counts. The owning function is the function (from Ghidra's
functions.tsv) whose range contains the pool word, else the nearest one before it.
Run: tools/.venv/Scripts/python.exe -I tools/cx3_strrefs.py [regex]
"""
import re, sys, struct, csv, bisect
B = 0x40003000
img = open('work/4.09/cx3_sram_40003000.bin', 'rb').read()
rows = sorted((int(r['address'], 16), int(r['size']), r['name'])
              for r in csv.DictReader(open('work/decomp/cx3_sram_40003000.bin.functions.tsv'), delimiter='\t'))
starts = [r[0] for r in rows]
pat = re.compile(sys.argv[1] if len(sys.argv) > 1 else '.', re.I)
strs = []
for m in re.finditer(rb'[\x20-\x7e\r\n\t]{5,}(?=\x00)', img):
    s = m.group().decode().strip()
    if len(s) >= 4: strs.append((B + m.start(), B + m.end(), s))
ptr = {}
for i in range(0, len(img), 4):
    w = struct.unpack_from('<I', img, i)[0]
    if B <= w < B + len(img): ptr.setdefault(w, []).append(B + i)
def owner(a):
    k = bisect.bisect_right(starts, a) - 1
    return rows[k][2] if k >= 0 else '?'
for a, e, s in strs:
    if not pat.search(s): continue
    users = sorted({owner(p) for w in range(a, e) for p in ptr.get(w, [])})
    print(f'{a:08x} {s[:72]!r} <- {", ".join(users) or "-"}')
