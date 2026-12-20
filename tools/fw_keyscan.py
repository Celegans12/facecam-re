#!/usr/bin/env python3
# Usage: python -I tools/fw_keyscan.py "fwA.bin;fwB.bin" <binary> [binary ...]   (needs the cryptography package)
"""Brute-force: try every 32-byte window of the given binaries as an Ed25519 public key
for the slot-3 signatures of both Facecam firmware files.
digest message (SHA-512(hdr[0:64]||payload)) at every byte offset; raw message only at
4-byte aligned windows with >= 26 distinct byte values (high entropy)."""
import sys, hashlib, multiprocessing as mp
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature
FW = sys.argv[1].split(';')
def load(f):
    d = open(f,'rb').read(); n = int.from_bytes(d[54:58],'little'); o = int.from_bytes(d[58:62],'little')
    msg = d[0:64] + d[o:o+n]; return d[64:128], hashlib.sha512(msg).digest(), msg
SIGS = [load(f) for f in FW]
def work(args):
    path, lo, hi = args
    d = open(path,'rb').read(); hits = []
    for i in range(lo, min(hi, len(d)-31)):
        k = d[i:i+32]
        if k.count(k[0]) > 8: continue
        try: pk = Ed25519PublicKey.from_public_bytes(k)
        except Exception: continue
        raw = (i % 4 == 0) and len(set(k)) >= 26
        for fi,(sig,dig,msg) in enumerate(SIGS):
            for name,m in (('digest',dig),) + ((('raw',msg),) if raw else ()):
                try: pk.verify(sig, m); hits.append((path,hex(i),fi,name,k.hex()))
                except InvalidSignature: pass
                except Exception: pass
    return hits
if __name__ == '__main__':
    jobs = []
    for p in sys.argv[2:]:
        n = len(open(p,'rb').read()); step = 1<<18
        jobs += [(p, s, s+step+31) for s in range(0, n, step)]
    with mp.Pool(max(1, mp.cpu_count()-2)) as pool:
        tot = 0
        for h in pool.imap_unordered(work, jobs):
            tot += 1
            for x in h: print('HIT', x, flush=True)
    print('done', len(jobs), 'chunks')
