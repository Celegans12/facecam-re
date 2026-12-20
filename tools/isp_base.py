"""Find the load base of a big-endian ARM blob region: for each candidate base (4 KB aligned),
count distinct string starts that some aligned BE word points to.
Usage: isp_base.py blob start end"""
import sys, re, struct, collections
b = open(sys.argv[1], 'rb').read()
s0, s1 = int(sys.argv[2], 0), int(sys.argv[3], 0)
reg = b[s0:s1]
strs = sorted(set(m.start() for m in re.finditer(rb'[\x20-\x7e]{6,}\x00', reg)))
words = set(struct.unpack_from('>I', reg, i)[0] for i in range(0, len(reg) - 3, 4))
votes = collections.Counter()
for s in strs:
    for w in words:
        d = w - s
        if 0 <= d < 0xF0000000 and d & 0xfff == 0:
            votes[d] += 1
print(len(strs), 'strings')
for d, n in votes.most_common(6):
    print(hex(d), n, 'distinct strings hit (region offset 0 -> this address)')
