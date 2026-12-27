#!/usr/bin/env python3
"""Simulates passthrough-off. usage: python3 -I sim-passthrough-off.py IMAGE.bin [BASE.bin]
(an image WITHOUT the patch must fail; BASE = the same build without it, for the random comparison)
Runs the image's real signal handler (0x2579) with the register values logged in the 2:22 blackout on 2026-12-26."""
import os, sys, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from emu51 import CPU
IMG = open(sys.argv[1], 'rb').read(); ok = []
def run(dsc, pt, start=1, cnt=0, wait=0, fill=0, bank=0):
    c = CPU(IMG); rnd = random.Random(fill)
    if fill:
        for a in range(0x2000, 0x2700): c.x[a] = rnd.randrange(256)
        for a in list(range(0x24a0, 0x24e8)): c.x[a] = rnd.randrange(256)
    c.x[0x2051] = 0xe0 if start else 0; c.x[0x2252] = 0x43 if dsc else 0x03
    c.x[0x22f4] = 0xb3 if pt else 0x92; c.x[0x2680] = pt; c.x[0x2290] = 0x86 if pt else 0xc6; c.x[0x24bb] = 0x2f if pt else 0x2b
    c.x[0x500e], c.x[0x500f], c.x[0x5da4] = 0x22, 0x1f, cnt
    c.sb(0x3f, 0); c.sb(0x54, 0); c.r[0x4b] = wait; c.sfr[0x81] = 0x72; c.r[0x71], c.r[0x72] = 0x73, 0x02; c.pc = 0x2579
    n = 0
    while c.pc != 0x0273:
        c.step(); n += 1
        if n > 20000: return c, 'hang'
    return c, c.sfr[0x81]
def rep(n, g, i=''): ok.append(g); print(f'{"PASS" if g else "FAIL"}  {n:62s} {i}')
S = lambda c: f'22f4 {c.x[0x22f4]:02x} 2680 {c.x[0x2680]:02x} 24bb {c.x[0x24bb]:02x} 2290 {c.x[0x2290]:02x} count {c.x[0x5da4]:02x}'
c, r = run(0, 1); rep('2:22 case: uncompressed start, pass-through left on: turned off', r == 0x70 and c.x[0x22f4] == 0x92 and c.x[0x2680] == 0 and c.x[0x24bb] == 3 and c.x[0x2290] == 0xc7 and c.x[0x5da4] == 1 and c.x[0x500e] == 0x23, S(c))
good, _ = run(0, 0)
diff = [f'{a:04x}' for a in range(0x10000) if c.x[a] != good.x[a] and a != 0x5da4]
rep('... every register then equals a normal uncompressed start', not diff, ' '.join(diff[:8]))
c, r = run(0, 0); rep('normal uncompressed start: nothing extra', c.x[0x5da4] == 0 and r == 0x70 and c.x[0x24bb] == 3, S(c))
c, r = run(1, 1); rep('start with DSC on, pass-through on: left alone', c.x[0x22f4] == 0xb3 and c.x[0x2680] == 1 and c.x[0x5da4] == 0, S(c))
c, r = run(1, 0); rep('start with DSC on, pass-through off: left alone', c.x[0x22f4] == 0x92 and c.x[0x5da4] == 0, S(c))
c, r = run(0, 1, start=0); rep('signal ended: stock cleanup, not counted', c.x[0x22f4] == 0x92 and c.x[0x5da4] == 0 and c.x[0x500f] == 0x20, S(c))
c, r = run(0, 1, wait=3); rep('during the DSC wait: put back, nothing touched yet', c.x[0x22f4] == 0xb3 and c.x[0x5da4] == 0, S(c))
c, r = run(0, 1, cnt=0xff); rep('counter stays at ff', c.x[0x5da4] == 0xff and c.x[0x22f4] == 0x92, S(c))
if len(sys.argv) > 2:
    STK = open(sys.argv[2], 'rb').read()
    bad = 0
    for seed in range(1, 201):                      # random registers: same result as without the patch unless the case applies
        d, p, st = seed & 1, seed >> 1 & 1, 1 if seed & 12 else 0
        a, ra = run(d, p, st, fill=seed); keep = IMG; IMG = STK; b, rb = run(d, p, st, fill=seed); IMG = keep
        case = st and p and not d
        same = a.x == b.x and ra == rb
        bad += (same if case else not same) if a.x[0x5da4] or not case else 1
    rep('200 random register sets: differs from the base only in the bad case', bad == 0, f'{bad} wrong')
print(f'{sum(ok)}/{len(ok)} pass'); sys.exit(0 if all(ok) else 1)
