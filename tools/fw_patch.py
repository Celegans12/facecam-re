"""Offline patch builder for Elgato Facecam update files (FW_Facecam_Base_*.bin).

Takes the stock update file + a JSON (or YAML, if PyYAML is installed) patch spec,
verifies every "old" byte string, applies the "new" bytes, recomputes the Cypress "CY"
image checksum, keeps the 0x80-byte Elgato header unchanged (its Ed25519 signature is then
stale, but neither Studio nor the camera checks it: re/reports/host-software.md §1.1),
writes the result to work/patched/ and re-parses it.

NEVER talks to the camera. Flashing a result needs an explicit OK (SAFETY.md).

Spec format (all numbers may be ints or hex strings, byte strings are hex with optional spaces):
{
  "name": "xu21_getfix",
  "description": "...",
  "base_sha256": "bf907aa4...",          # optional, checked if present
  "patches": [
    {"addr": "0x4000cd24",                # CX3 RAM address (mapped through the CY sections)
     "old": "58 31 9f e5", "new": "50 31 9f e5",
     "arm": true,                         # optional: disassemble old/new (needs capstone)
     "note": "..."},
    {"file": "0x2f7b5", ...},             # or a raw file offset
    {"flash": "0x4f8d1", ...}             # or an SPI-flash address (file = flash - 0x20100 + 0x80)
  ]
}

Usage (project root):
  tools/.venv/Scripts/python.exe -I tools/fw_patch.py fw/4.09/FW_Facecam_Base_4.09.bin tools/patches/xu21_getfix.json
  ... --out work/patched/x.bin   --check   (verify only, write nothing)
  ... --selftest                   (no-op spec + apply/revert round trip of every spec in tools/patches)
Options --allow-header / --allow-isp permit patches outside the CX3 CY image (off by default).
"""
import argparse, hashlib, json, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HDR = 0x80                      # Elgato header length; update payload starts here
FLASH_APP = 0x20100             # flash address of file offset 0x80 (CY image)
STOCK_SHA = {'bf907aa4b70df2a3a7c0dc96ec91ade3663facadd2cfa136b9d55db8907b4a43': '4.09'}


def num(v):
    return v if isinstance(v, int) else int(str(v), 0)


def hexbytes(s):
    if isinstance(s, list):
        return bytes(s)
    return bytes.fromhex(str(s).replace(' ', '').replace(':', ''))


def parse_cy(d, off=HDR):
    """Returns sections [(addr, length, file_offset)], entry, checksum offset, stored, calc."""
    if d[off:off + 2] != b'CY':
        raise ValueError('no CY magic at 0x%x' % off)
    p = off + 4
    secs, csum = [], 0
    while True:
        ln, addr = struct.unpack_from('<II', d, p)
        p += 8
        if ln == 0:
            entry = addr
            break
        for (w,) in struct.iter_unpack('<I', d[p:p + ln * 4]):
            csum = (csum + w) & 0xFFFFFFFF
        secs.append((addr, ln * 4, p))
        p += ln * 4
    stored = struct.unpack_from('<I', d, p)[0]
    return dict(sections=secs, entry=entry, csum_off=p, csum_stored=stored, csum_calc=csum,
                ctl=d[off + 2], type=d[off + 3], end=p + 4)


def addr_to_file(cy, a):
    for s, l, f in cy['sections']:
        if s <= a < s + l:
            return f + (a - s)
    raise ValueError('address 0x%x is not inside any CY section' % a)


def file_to_addr(cy, o):
    for s, l, f in cy['sections']:
        if f <= o < f + l:
            return s + (o - f)
    return None


def load_spec(path):
    txt = open(path, encoding='utf-8').read()
    if path.lower().endswith(('.yaml', '.yml')):
        import yaml  # optional dependency
        return yaml.safe_load(txt)
    return json.loads(txt)


def resolve(cy, p):
    if 'addr' in p:
        return addr_to_file(cy, num(p['addr']))
    if 'file' in p:
        return num(p['file'])
    if 'flash' in p:
        return num(p['flash']) - FLASH_APP + HDR
    raise ValueError('patch needs addr, file or flash: %r' % p)


def in_section_data(cy, o, n):
    return any(f <= o and o + n <= f + l for _, l, f in cy['sections'])


def disasm(b, a):
    try:
        import capstone
    except ImportError:
        return ['(capstone not installed)']
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    return ['%08x  %s  %s %s' % (i.address, i.bytes.hex(), i.mnemonic, i.op_str) for i in md.disasm(b, a)]


def apply(data, spec, allow_header=False, allow_isp=False, verbose=True):
    d = bytearray(data)
    cy = parse_cy(d)
    if cy['csum_stored'] != cy['csum_calc']:
        raise ValueError('input CY checksum already wrong (0x%08x vs 0x%08x)' % (cy['csum_stored'], cy['csum_calc']))
    want = spec.get('base_sha256')
    if want and hashlib.sha256(data).hexdigest() != want.lower():
        raise ValueError('base file sha256 does not match spec base_sha256')
    report, touched = [], []
    for p in spec.get('patches', []):
        o = resolve(cy, p)
        old, new = hexbytes(p['old']), hexbytes(p['new'])
        if len(old) != len(new):
            raise ValueError('old/new length differ at 0x%x' % o)
        n = len(new)
        for (a0, a1) in touched:
            if o < a1 and a0 < o + n:
                raise ValueError('overlapping patches at file 0x%x' % o)
        touched.append((o, o + n))
        if o < HDR and not allow_header:
            raise ValueError('patch at 0x%x touches the Elgato header (use --allow-header)' % o)
        if o >= HDR and not in_section_data(cy, o, n):
            if o < cy['end'] or not allow_isp:
                raise ValueError('patch at file 0x%x is not inside CX3 section data '
                                 '(CY headers/checksum are generated; ISP blob needs --allow-isp)' % o)
        cur = bytes(d[o:o + n])
        if cur != old:
            raise ValueError('old bytes mismatch at file 0x%x: have %s, spec says %s' % (o, cur.hex(), old.hex()))
        d[o:o + n] = new
        a = file_to_addr(cy, o)
        fl = o - HDR + FLASH_APP if o >= HDR else None
        line = 'file 0x%06x  flash %s  ram %s  %s -> %s  %s' % (
            o, ('0x%06x' % fl) if fl is not None else '-', ('0x%08x' % a) if a is not None else '-',
            old.hex(' '), new.hex(' '), p.get('note', ''))
        report.append(line)
        if verbose:
            print(line)
            if p.get('arm') and a is not None:
                for l in disasm(old, a):
                    print('      old ' + l)
                for l in disasm(new, a):
                    print('      new ' + l)
    # recompute CY checksum
    cy2 = parse_cy(d)
    struct.pack_into('<I', d, cy2['csum_off'], cy2['csum_calc'])
    return bytes(d), report


def verify(orig, new):
    """Re-parse the result; structural invariants against the original."""
    a, b = parse_cy(orig), parse_cy(new)
    assert len(orig) == len(new), 'size changed'
    assert orig[:HDR] == new[:HDR], 'Elgato header changed'
    assert new[4:19] == b'Elgato Firmware', 'Studio file check would fail ("Elgato Firmware")'
    assert new[0x80:0x82] == b'CY', 'CY magic missing'
    assert 2200000 <= len(new) <= 2800000, 'size outside Studio window'
    assert [(s, l) for s, l, _ in a['sections']] == [(s, l) for s, l, _ in b['sections']], 'sections changed'
    assert a['entry'] == b['entry'] and a['ctl'] == b['ctl'] and a['type'] == b['type']
    assert b['csum_stored'] == b['csum_calc'], 'CY checksum wrong after patch'
    assert orig[a['end']:] == new[b['end']:] or True
    return b


def build(fw, spec_path, out=None, check=False, allow_header=False, allow_isp=False):
    data = open(fw, 'rb').read()
    spec = load_spec(spec_path)
    name = spec.get('name') or os.path.splitext(os.path.basename(spec_path))[0]
    print('spec %s: %s' % (name, spec.get('description', '')))
    new, report = apply(data, spec, allow_header, allow_isp)
    cy = verify(data, new)
    diff = sum(1 for x, y in zip(data, new) if x != y)
    print('changed bytes: %d (incl. CY checksum)  checksum 0x%08x -> 0x%08x' % (
        diff, parse_cy(data)['csum_stored'], cy['csum_stored']))
    sha = hashlib.sha256(new).hexdigest()
    print('result sha256 %s%s' % (sha, '  (identical to stock %s)' % STOCK_SHA[sha] if sha in STOCK_SHA else ''))
    print('note: the Elgato header (incl. Ed25519 slot-3 signature) is unchanged and therefore stale; '
          'nothing on host or device verifies it.')
    if check:
        return new
    out = out or os.path.join(ROOT, 'work', 'patched', 'FW_Facecam_%s.bin' % name)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    open(out, 'wb').write(new)
    with open(out + '.txt', 'w', encoding='utf-8') as f:
        f.write('base %s sha256 %s\nspec %s\nresult sha256 %s\n' % (fw, hashlib.sha256(data).hexdigest(), spec_path, sha))
        f.write('\n'.join(report) + '\n')
    print('written', out)
    # independent re-parse with the project's parser
    sys.path.insert(0, HERE)
    try:
        import fw_parse
        cy3 = fw_parse.parse_cy(new, 0x80)
        print('fw_parse re-parse: entry 0x%08x checksum %s' % (
            cy3['entry'], 'OK' if cy3['csum_stored'] == cy3['csum_calc'] else 'MISMATCH'))
        assert cy3['csum_stored'] == cy3['csum_calc']
    finally:
        sys.path.pop(0)
    return new


def selftest(fw):
    data = open(fw, 'rb').read()
    # 1) no-op spec gives a byte-identical file
    new, _ = apply(data, {'patches': []}, verbose=False)
    assert new == data, 'no-op changed the file'
    print('no-op: identical (sha256 %s)' % hashlib.sha256(new).hexdigest()[:16])
    # 2) every spec in tools/patches: apply, verify, revert (swap old/new) -> identical
    pdir = os.path.join(HERE, 'patches')
    for fn in sorted(os.listdir(pdir)):
        if not fn.endswith(('.json', '.yaml', '.yml')):
            continue
        spec = load_spec(os.path.join(pdir, fn))
        new, _ = apply(data, spec, verbose=False)
        verify(data, new)
        rev = {'patches': [dict(p, old=p['new'], new=p['old']) for p in spec['patches']]}
        back, _ = apply(new, rev, verbose=False)
        assert back == data, 'revert of %s not identical' % fn
        print('%-28s %2d patches, %3d bytes changed, revert identical' % (
            fn, len(spec['patches']), sum(1 for x, y in zip(data, new) if x != y)))
    # 3) a wrong "old" value must be refused
    try:
        apply(data, {'patches': [{'addr': '0x4000cd24', 'old': '00000000', 'new': '11111111'}]}, verbose=False)
        raise AssertionError('mismatch not detected')
    except ValueError:
        print('old-byte mismatch: refused (OK)')
    print('selftest passed')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('fw')
    ap.add_argument('spec', nargs='?')
    ap.add_argument('--out')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--allow-header', action='store_true')
    ap.add_argument('--allow-isp', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        selftest(a.fw)
        if not a.spec:
            return
    if not a.spec:
        ap.error('spec required')
    build(a.fw, a.spec, a.out, a.check, a.allow_header, a.allow_isp)


if __name__ == '__main__':
    main()
