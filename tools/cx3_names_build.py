"""Build re/cx3_names.tsv (input of re/ghidra/ApplyNames.java) from
work/sig_all.tsv (tools/cx3_sigmatch.py output: FX3 SDK 1.3.4 library matches) and the
hand-made re/cx3_app_names.tsv (app functions/data named from strings and code).
Columns: address, name, kind (func|label), evidence.
Run: tools/.venv/Scripts/python.exe -I tools/cx3_names_build.py"""
import csv, os
out = {}
for r in csv.DictReader(open('work/sig_all.tsv'), delimiter='\t'):
    n, m = r['name'], r['method']
    if n.startswith(('__switch$$', '.', '$')) or not n: continue
    kind = 'func' if ('bytes' in m or 'callref' in m) else 'label'
    src = r['source'].split('/')[-1] if 'bytes' in m else r['source']
    out[int(r['address'], 16)] = (n, kind, f'SDK1.3.4 {m.split("/")[0]} {src}')
if os.path.exists('re/cx3_app_names.tsv'):
    for r in csv.DictReader(open('re/cx3_app_names.tsv', encoding='utf-8'), delimiter='\t'):
        out[int(r['address'], 16)] = (r['name'], r['kind'], r['evidence'])
with open('re/cx3_names.tsv', 'w', encoding='utf-8', newline='\n') as f:
    f.write('address\tname\tkind\tevidence\n')
    for a in sorted(out):
        n, k, e = out[a]; f.write(f'{a:08x}\t{n}\t{k}\t{e}\n')
print(len(out), 'names')
