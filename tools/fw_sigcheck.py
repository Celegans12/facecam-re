#!/usr/bin/env python3
"""Offline Ed25519 check of an Elgato firmware container (pure Python, RFC 8032 verify).

Signed message (schlarpc/elgato-key-light-mini-firmware-re tools/elgato_fw.py):
    msg = SHA-512(file[0:64] || payload)   (64-byte digest is the Ed25519 message)
    sig = file[64:128]
Usage: fw_sigcheck.py <file> [pubkey_hex ...]   (default: known Key Light slot-2 key)
Also tries the raw (un-hashed) message variant.
"""
import hashlib, struct, sys

p = 2**255 - 19
L = 2**252 + 27742317777372353535851937790883648493
d = -121665 * pow(121666, p - 2, p) % p
I = pow(2, (p - 1) // 4, p)

def inv(x): return pow(x, p - 2, p)

def xrecover(y):
    xx = (y * y - 1) * inv(d * y * y + 1)
    x = pow(xx, (p + 3) // 8, p)
    if (x * x - xx) % p: x = x * I % p
    if (x * x - xx) % p: return None
    return x

By = 4 * inv(5) % p
Bx = xrecover(By)
if Bx & 1: Bx = p - Bx
B = (Bx, By, 1, Bx * By % p)

def add(P, Q):
    x1, y1, z1, t1 = P; x2, y2, z2, t2 = Q
    a = (y1 - x1) * (y2 - x2) % p; b = (y1 + x1) * (y2 + x2) % p
    c = t1 * 2 * d * t2 % p; dd = z1 * 2 * z2 % p
    e, f, g, h = b - a, dd - c, dd + c, b + a
    return (e * f % p, g * h % p, f * g % p, e * h % p)

def mul(s, P):
    Q = (0, 1, 1, 0)
    while s:
        if s & 1: Q = add(Q, P)
        P = add(P, P); s >>= 1
    return Q

def enc(P):
    x, y, z, _ = P; zi = inv(z); x = x * zi % p; y = y * zi % p
    return (y | ((x & 1) << 255)).to_bytes(32, 'little')

def dec(b):
    y = int.from_bytes(b, 'little'); s = y >> 255; y &= (1 << 255) - 1
    if y >= p: return None
    x = xrecover(y)
    if x is None or (x == 0 and s): return None
    if (x & 1) != s: x = p - x
    return (x, y, 1, x * y % p)

def verify(pub, msg, sig):
    A = dec(pub); R = dec(sig[:32]); S = int.from_bytes(sig[32:], 'little')
    if A is None or R is None or S >= L: return False
    h = int.from_bytes(hashlib.sha512(sig[:32] + pub + msg).digest(), 'little') % L
    return enc(mul(S, B)) == enc(add(R, mul(h, A)))

KNOWN = {'keylight-slot2': 'cce130fdefb4f2b335baed0c8a54323288c37ab51f1622c8b33cb78e7c6b21e8'}

def main():
    data = open(sys.argv[1], 'rb').read()
    size, off = struct.unpack_from('<II', data, 54)
    slot = struct.unpack_from('<H', data, 62)[0]
    sig = data[64:128]
    raw = data[:64] + data[off:off + size]
    digest = hashlib.sha512(raw).digest()
    print(f'slot={slot} payload off=0x{off:x} size=0x{size:x} sha512={digest.hex()[:32]}...')
    keys = {f'arg{i}': k for i, k in enumerate(sys.argv[2:])} or KNOWN
    # sanity self-test (RFC 8032 test 1)
    assert verify(bytes.fromhex('d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a'), b'',
                  bytes.fromhex('e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b'))
    for name, k in keys.items():
        pk = bytes.fromhex(k)
        print(name, 'digest-msg:', verify(pk, digest, sig), ' raw-msg:', verify(pk, raw, sig))

if __name__ == '__main__':
    main()
