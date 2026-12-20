"""Annotate the ISP decompile: replace DAT_27cxxxxx literal names by DAT_27cxxxxx/*=value*/.
Usage: isp_dat_resolve.py in.c out.c"""
import sys, re, struct
sys.path.insert(0, __file__.rsplit('\\', 1)[0].rsplit('/', 1)[0])
from isp_peek import word
src = open(sys.argv[1], encoding='utf-8', errors='replace').read()
cache = {}
def rep(m):
    a = int(m.group(1), 16)
    if a not in cache:
        try: cache[a] = '%08x' % word(a)
        except Exception: cache[a] = None
    v = cache[a]
    return m.group(0) if v is None or a & 3 else '%s/*=%s*/' % (m.group(0), v)
out = re.sub(r'\bDAT_(27c[0-9a-f]{5})\b', rep, src)
open(sys.argv[2], 'w', encoding='utf-8').write(out)
print(len(cache), 'literals resolved')
