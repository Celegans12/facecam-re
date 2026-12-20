"""One-off merge of the three analysis name lists into re/cx3_app_names.tsv (2026-12-16).
Precedence A (flash/HID/ISP) > C (system/video) > B (UVC), with overrides below.
Rows whose evidence says 'true entry 0x...' are moved to that address."""
import csv, re, sys
SP = sys.argv[1]
src = {}
for tag in 'ABC':
    for r in csv.DictReader(open(f'{SP}/names{tag}.tsv', encoding='utf-8'), delimiter='\t'):
        a = int(r['address'], 16)
        m = re.search(r'true entry (0x[0-9a-fA-F]+)', r['evidence'])
        if m: a = int(m.group(1), 16)
        src.setdefault(a, {})[tag] = (r['name'], r['kind'], r['evidence'].replace('\t', ' '))
def pick(a, d):
    if 'B' in d and (0x40003a90 <= a <= 0x40003ac4 or a in (0x40011710,0x40011718,0x40011720,0x40011728,0x400117a0,
        0x40011ba0,0x40011fc8,0x40012118) or 0x400120d8 <= a <= 0x40012110): return 'B'
    if 'C' in d and (0x40009744 <= a <= 0x4000fc40 or a >= 0x40030000): return 'C'
    for t in 'ACB':
        if t in d: return t
out = []
for a in sorted(src):
    d = src[a]; t = pick(a, d); n, k, e = d[t]
    others = [d[x][0] for x in d if x != t and d[x][0] != n]
    if others: e += ' (alt: ' + ', '.join(others) + ')'
    out.append((a, n, k, e))
names = [n for _, n, _, _ in out]
dup = {n for n in names if names.count(n) > 1}
with open('re/cx3_app_names.tsv', 'w', encoding='utf-8', newline='\n') as f:
    f.write('address\tname\tkind\tevidence\n')
    for a, n, k, e in out:
        if n in dup: n = f'{n}_{a:08x}'
        f.write(f'{a:08x}\t{n}\t{k}\t{e}\n')
print(len(out), 'rows; dup names fixed:', sorted(dup))
