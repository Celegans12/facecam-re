"""Cross-reference ISP category-register bytes (TCM 0x4000-0x43CB) in work/isp/decomp2/main_annot.c.
Writes work/isp/isp_catreg_refs2.txt: per byte, functions that write (W) and read (R) it. Round 2, 2026-12-16."""
import re,collections,struct,sys
import os; root=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..')+'/'
D=open(root+'work/isp/decomp2/main_annot.c',encoding='utf-8',errors='replace').read().split('\n')
b=open(root+'work/isp/isp_blob.bin','rb').read()
o=0x27C7FBF0-0x27c00000+0x4000
cats=[(lambda t:(t[0],t[1]>>24,t[2]))(struct.unpack('>III',b[o+i*12:o+i*12+12])) for i in range(16)]
func=None
refs=collections.defaultdict(lambda: {'R':set(),'W':set()})
pat=re.compile(r'DAT_0000(4[0-3][0-9a-f]{2})')
asg=re.compile(r'\s*=[^=]')
for ln in D:
    if ln.startswith('// ---- '):
        func=ln.split()[2]; continue
    if 'DAT_00004' not in ln: continue
    for mm in pat.finditer(ln):
        a=int(mm.group(1),16)
        w = bool(asg.match(ln, mm.end()))
        refs[a]['W' if w else 'R'].add(func)
out=[]
for i,(base,size,hook) in enumerate(cats):
    out.append('# cat %02X base 0x%04X size 0x%X hook 0x%08X'%(i,base,size,hook))
    for off in range(size):
        a=base+off
        if a in refs:
            r=refs[a]
            out.append('%02X.%02X\tW:%s\tR:%s'%(i,off,','.join(sorted(r['W'])),','.join(sorted(r['R']))))
open(root+'work/isp/isp_catreg_refs2.txt','w').write('\n'.join(out)); print(len(out))
