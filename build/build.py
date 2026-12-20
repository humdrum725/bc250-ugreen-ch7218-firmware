#!/usr/bin/env python3
"""CH7218 custom firmware builder (base: UGREEN 07.00.54).

usage:  python3 build.py --stock PATH/CH7218A-IMG.G000.07.00.54.IMG [--release N] [--out DIR] NAME [patch ...]
        (no patch names = the release set in build/release-patches.txt)

You supply the stock image yourself (see docs/BUILDING.md for where to get it). Nothing from it is stored in this repo.
Steps, each one checked; any failure stops the build:
 1. the stock image must have SHA-256 a0d2643f...0dcb80 (UGREEN 07.00.54); its code area is extracted and checked too
 2. codemap-07.00.54.txt (addresses only) + a small 8051 decoder give every instruction start and every jump target
 3. patches (patches/<name>.patch) are applied; each one states the original bytes it replaces and the build stops if they
    differ, so a patch can never land on the wrong code
 4. new code only goes into free space after the stock code end; patched bytes must cover whole instructions, no stock jump
    may land inside them, and every new jump must land on an instruction start or on patch code
 5. the release number N (1..53, default 1) goes into the version byte, so tools show 07.00.NN (below UGREEN's 54 on purpose:
    UGREEN's tools and the bc250-ch7218-fw package then treat stock 07.00.54 as newer, which keeps stock reflashable)
 6. the image is wrapped (length + 16-bit sum), parsed back and checked
Needs: Python 3.8+, sdas8051 + sdld (from SDCC).

Patch format:
  # comment
  at 1870 expect 14 put 00            replace raw bytes (hex address, original bytes, new bytes)
  hook 2b52 expect 70 03 put 00 00    the same as 'at'; marks a jump into patch code
  asm 6e64 <<                         assemble a block (sdas8051 syntax) at an address past the stock code end
    ...
  >>
"""
import argparse, hashlib, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
STOCK_SHA = 'a0d2643fed0c17b6b2cbdb27b5b77533745aa578e545217e9d13ad868a0dcb80'
CODE_SHA = 'eb9406aab1990a9e46e7bd35fb761d61585b6e7a1deae1a14f9c7d769acea859'
VERSION_AT = None            # set from the version patch (see patches/version.patch)
DATA_START = 0xf200          # the image's data area starts here; code + checksum must end before it
SWITCH_HELPER = 0x6d9a       # stock switch helper (07.00.54): inline table [hi lo case]... 00 00 [default hi lo] after its LCALL

# 8051 instruction lengths by opcode
LEN = [1] * 256
for op in range(256):
    lo = op & 0x0f
    if lo == 0x01: LEN[op] = 2                       # ajmp / acall
for op in (0x02, 0x10, 0x12, 0x20, 0x30, 0x43, 0x53, 0x63, 0x75, 0x85, 0x90, 0xb4, 0xb5, 0xb6, 0xb7, 0xd5) + \
        tuple(range(0xb8, 0xc0)):
    LEN[op] = 3
for op in (0x05, 0x15, 0x24, 0x25, 0x34, 0x35, 0x40, 0x42, 0x44, 0x45, 0x50, 0x52, 0x54, 0x55, 0x60, 0x62, 0x64, 0x65,
           0x70, 0x72, 0x74, 0x76, 0x77, 0x80, 0x82, 0x86, 0x87, 0x92, 0x94, 0x95, 0xa0, 0xa2, 0xa6, 0xa7, 0xb0, 0xb2,
           0xc0, 0xc2, 0xc5, 0xd0, 0xd2, 0xe5, 0xf5) + tuple(range(0x78, 0x80)) + tuple(range(0x88, 0x90)) + \
        tuple(range(0xa8, 0xb0)) + tuple(range(0xd8, 0xe0)):
    LEN[op] = 2
LEN[0xa5] = 1


# MastaG's bc250-ch7218-fw package also ships modified 07.00.54 images (TMDS watchdog edits). They are stock plus these
# bytes and a new checksum, so the original can be rebuilt from them and checked against STOCK_SHA. Anything else is
# refused. (code address: stock byte)
KNOWN_EDITS = {0x1a4c: 0x14,   # TMDS/SCDC watchdog budget ("nowatchdog-tmds")
               0x27be: 0x14}   # second watchdog budget ("nowatchdog-tmds+frl")


def to_stock(img):
    """Return (stock image, list of reverted addresses), or (None, []) if img is not stock or a known edit of it."""
    if hashlib.sha256(img).hexdigest() == STOCK_SHA: return img, []
    b = bytearray(img); n = int.from_bytes(b[:2], 'little'); done = []
    if not 0x100 < n < len(b) - 2: return None, []
    for ad, orig in KNOWN_EDITS.items():
        if ad + 2 < n and b[ad + 2] == 0x00: b[ad + 2] = orig; done.append(ad)
    b[n:n + 2] = (sum(b[2:n]) & 0xffff).to_bytes(2, 'little')
    return (bytes(b), done) if done and hashlib.sha256(b).hexdigest() == STOCK_SHA else (None, [])


def die(m):
    sys.exit('BUILD STOPPED: ' + m)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def rel(x):
    return x - 256 if x > 127 else x


def target(code, a):
    """jump/call target of the instruction at a, or None"""
    op = code[a]
    if op in (0x02, 0x12): return code[a + 1] << 8 | code[a + 2]
    if op & 0x0f == 0x01: return ((a + 2) & 0xf800) | (op >> 5) << 8 | code[a + 1]
    if op in (0x80, 0x40, 0x50, 0x60, 0x70) or 0xd8 <= op <= 0xdf: return (a + 2 + rel(code[a + 1])) & 0xffff
    if op in (0x10, 0x20, 0x30, 0xd5) or 0xb4 <= op <= 0xbf: return (a + 3 + rel(code[a + 2])) & 0xffff
    return None


def base_map(code, ranges):
    starts, data, refs = {}, set(), []
    for lo, hi, kind in ranges:
        if kind == 'data':
            data.update(range(lo, hi)); continue
        a = lo
        while a < hi:
            n = LEN[code[a]]
            starts[a] = a + n
            t = target(code, a)
            if t is not None: refs.append((a, t))
            if code[a] == 0x12 and t == SWITCH_HELPER:
                k = a + 3
                while code[k] or code[k + 1]:
                    refs.append((a, code[k] << 8 | code[k + 1])); k += 3
                refs.append((a, code[k + 2] << 8 | code[k + 3]))
            a += n
        if a != hi: die(f'codemap: decoding {lo:04x}-{hi:04x} ends at {a:04x}')
    return starts, data, refs


def assemble(work, src, name):
    s = os.path.join(work, name + '.asm'); open(s, 'w').write(src)
    for cmd in (['sdas8051', '-plosgff', s], ['sdld', '-i', os.path.join(work, name + '.ihx'), os.path.join(work, name + '.rel')]):
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode: die(f'{cmd[0]} failed on {name}:\n{r.stdout}{r.stderr}')
    mem = {}
    for l in open(os.path.join(work, name + '.ihx')):
        l = l.strip(); n, a, t = int(l[1:3], 16), int(l[3:7], 16), int(l[7:9], 16)
        if t == 0:
            for i in range(n): mem[a + i] = int(l[9 + 2 * i:11 + 2 * i], 16)
    return mem


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--stock', required=True, help='UGREEN CH7218A-IMG.G000.07.00.54.IMG')
    ap.add_argument('--release', type=int, default=1, help='release number 1..53 (shown as 07.00.NN)')
    ap.add_argument('--out', default=os.path.join(REPO, 'out'))
    ap.add_argument('--patches', default=os.path.join(REPO, 'patches'))
    ap.add_argument('name')
    ap.add_argument('patch', nargs='*', help='patch names; default: the release set in build/release-patches.txt')
    a = ap.parse_args()
    # names may arrive as one string (e.g. fish's (cat file) does not split at spaces): split on any whitespace
    a.patch = [w for p in a.patch for w in p.split()] or open(os.path.join(REPO, 'build', 'release-patches.txt')).read().split()
    if not a.patch: die('no patches given and build/release-patches.txt is empty: refusing to build a copy of stock')
    for p in a.patch:
        if not os.path.exists(os.path.join(a.patches, p + '.patch')): die(f'unknown patch "{p}" (no {p}.patch in {a.patches})')
    if not 1 <= a.release <= 53: die('--release must be 1..53 (it must stay below the stock 54)')
    img, reverted = to_stock(open(a.stock, 'rb').read())
    if img is None: die(f'{a.stock} is not UGREEN 07.00.54 and not a known modified copy of it; use the plain stock image '
                        '(UGREEN download, or CH7218A-IMG.G000.07.00.54.IMG from MastaG\'s package)')

    n0 = int.from_bytes(img[:2], 'little'); ref = img[2:n0]
    if sha(ref) != CODE_SHA: die('stock code area does not match')
    ranges = []
    for l in open(os.path.join(HERE, 'codemap-07.00.54.txt')):
        if l.strip() and not l.startswith('#'):
            lo, hi, k = l.split(); ranges.append((int(lo, 16), int(hi, 16), k))
    if ranges[-1][1] != len(ref): die('codemap does not cover the stock code')
    starts, data, refs = base_map(ref, ranges)
    report = []
    if reverted: report.append('stock: rebuilt from a modified copy (MastaG package edit at ' +
                               ', '.join(f'{x:04x}' for x in reverted) + ' undone)')
    report.append(f'stock: UGREEN 07.00.54, sha256 ok; code {len(ref):#x} bytes, {len(starts)} instructions mapped')
    v = subprocess.run(['sdas8051', '-h'], capture_output=True, text=True)
    report.append('tools: ' + ((v.stdout + v.stderr).strip().splitlines() or ['sdas8051 ?'])[0])
    work = tempfile.mkdtemp(prefix='ch7218-build-')
    code = bytearray(ref); end0 = len(code); touched = {}; spans = []; newrefs = []
    for p in a.patch:
        txt = open(os.path.join(a.patches, p + '.patch')).read()
        txt = txt.replace('@RELEASE@', f'{a.release:02x}')
        report.append(f'patch {p}  sha256 {sha(txt.encode())}')
        lines = iter(txt.splitlines())
        for line in lines:
            line = line.split('#')[0].strip()
            if not line: continue
            m = re.fullmatch(r'(at|hook)\s+([0-9a-fA-F]+)\s+expect\s+([0-9a-fA-F ]+?)\s+put\s+([0-9a-fA-F ]+)', line)
            if m:
                ad = int(m[2], 16); exp = bytes.fromhex(m[3]); new = bytes.fromhex(m[4])
                if len(exp) != len(new): die(f'{p}: expect/put length differ at {ad:04x}')
                if bytes(code[ad:ad + len(exp)]) != exp:
                    die(f'{p}: at {ad:04x} expected {exp.hex(" ")} found {bytes(code[ad:ad + len(exp)]).hex(" ")}')
                for i, b in enumerate(new):
                    if ad + i in touched: die(f'{p}: {ad + i:04x} already changed by {touched[ad + i]}')
                    touched[ad + i] = p; code[ad + i] = b
                spans.append((p, ad, len(new)))
                if len(new) == 3 and new[0] in (0x02, 0x12): newrefs.append((p, new[1] << 8 | new[2]))
                report.append(f'  {m[1]} {ad:04x}: {exp.hex(" ")} -> {new.hex(" ")}')
                continue
            m = re.fullmatch(r'asm\s+([0-9a-fA-F]+)\s*<<', line)
            if m:
                ad = int(m[1], 16); body = []
                for l2 in lines:
                    if l2.strip() == '>>': break
                    body.append(l2)
                if ad < end0: die(f'{p}: asm block at {ad:04x} is inside the stock code (end {end0:#x})')
                pm = assemble(work, '.module patch\n.area CSEG (ABS,CODE)\n.org 0x%04x\n%s\n' % (ad, '\n'.join(body)), f'p_{p}_{ad:04x}')
                for bl in body:
                    s = re.sub(r'^\w+:\s*', '', bl.split(';')[0].strip())
                    if s.split() and s.split()[0].lower() in ('ljmp', 'sjmp', 'ajmp', 'lcall', 'acall', 'jz', 'jnz', 'jc',
                                                              'jnc', 'jb', 'jnb', 'jbc', 'cjne', 'djnz'):
                        tg = s.split(None, 1)[1].split(',')[-1].strip() if len(s.split()) > 1 else ''
                        if re.fullmatch(r'0x[0-9a-fA-F]+', tg): newrefs.append((p, int(tg, 16)))
                for addr, b in sorted(pm.items()):
                    if addr < end0: die(f'{p}: asm byte at {addr:04x} is inside the stock code')
                    if addr in touched: die(f'{p}: {addr:04x} already changed by {touched[addr]}')
                    if addr >= len(code): code.extend(b'\x00' * (addr + 1 - len(code)))
                    touched[addr] = p; code[addr] = b
                report.append(f'  asm {ad:04x}-{max(pm):04x} ({len(pm)} bytes)')
                continue
            die(f'{p}: cannot parse line: {line}')
    for p, ad, n in spans:
        if all(x in data for x in range(ad, ad + n)): continue
        if ad not in starts: die(f'{p}: {ad:04x} is not the start of a stock instruction')
        e = ad
        while e < ad + n:
            if e not in starts: die(f'{p}: {ad:04x}+{n} cuts an instruction at {e:04x}')
            e = starts[e]
        if e != ad + n: die(f'{p}: {ad:04x}+{n} ends inside an instruction')
        inner = [f for f, t in refs if ad < t < ad + n]
        if inner: die(f'{p}: stock code jumps into the middle of {ad:04x}+{n} (from {inner[0]:04x})')
    for p, t in newrefs:
        if t >= len(code): die(f'{p}: jump target {t:04x} is past the code end')
        if t in touched: continue
        if t not in starts: die(f'{p}: jump target {t:04x} is not a stock instruction start')
        if any(sa < t < sa + sn for _, sa, sn in spans): die(f'{p}: jump target {t:04x} is inside replaced bytes')
    report.append(f'checks: patched bytes cover whole instructions; {len(newrefs)} new jumps land on instruction starts')
    if len(code) > end0:
        code += bytes(ref[end0 - 2:end0])   # the chip loads the code minus its last 2 bytes: pad stands in for the trailer
    n = len(code) + 2
    if n + 2 > DATA_START: die(f'code + checksum would end at {n + 2:#x}, past the data area {DATA_START:#x}')
    if len(code) > end0 and any(b not in (0x00, 0xff) for b in img[n0 + 2:n + 2]): die('the space for new code is not empty')
    new = bytearray(img)
    new[0:2] = n.to_bytes(2, 'little'); new[2:n] = code; new[n:n + 2] = (sum(code) & 0xffff).to_bytes(2, 'little')
    nn = int.from_bytes(new[:2], 'little')
    assert bytes(new[2:nn]) == bytes(code) and int.from_bytes(new[nn:nn + 2], 'little') == sum(new[2:nn]) & 0xffff
    os.makedirs(a.out, exist_ok=True); out = os.path.join(a.out, a.name)
    open(out + '.IMG', 'wb').write(new)
    open(out + '.bin', 'wb').write(code)   # code area only, for the simulators
    report.append(f'code length {end0:#x} -> {len(code):#x}; release 07.00.{a.release:02d}')
    report.append(f'IMG sha256 {sha(new)}')
    open(out + '.txt', 'w').write('\n'.join(report) + '\n'); print('\n'.join(report))


if __name__ == '__main__':
    main()
