#!/usr/bin/env python3
"""dsc-bit0-reset simulator: runs the image's REAL main loop (0x01f3 on) with modelled DSC registers.
usage: sim-dsc-bit0-reset.py IMAGE.bin            an image without the patch must FAIL the bit-0 cases
       sim-dsc-bit0-reset.py IMAGE.bin --same BASE.bin SEED   random runs: same resets as BASE whenever bit 0 is off; never worse with it on
       sim-dsc-bit0-reset.py IMAGE.bin --check    patch routines in the emulator against s51
ASSUMED, not known: that one stock reset pulse clears error bit 0. NOT modelled: the picture, HDMI, DP, interrupts."""
import os, sys, random, re, subprocess, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from emu51 import CPU
IMG = open(sys.argv[1], 'rb').read(); HZ = 128; ok = []
class Sim:
    def __init__(s, img=IMG, fill=0):
        s.c = c = CPU(img); s.t = 0; s.dsc = 1; s.stream = 1; s.e = 0; s.peak = 0x6c; s.cure = True; s.pulses = []; s.low = False; s.w = 0xff; s.hang = 0; s.video = 1
        c.rd[0x0c05] = lambda a: 0xff; c.rd[0x0727] = lambda a: 2; c.rd[0x2409] = lambda a: 0xc3
        c.rd[0x204d] = lambda a: 0x40 if s.dsc else 0; c.rd[0x209f] = lambda a: 0x20 if s.stream else 0
        c.rd[0x2065] = lambda a: 0; c.rd[0x2056] = lambda a: 0x30 | s.e; c.rd[0x205f] = lambda a: s.peak; c.rd[0x22f4] = lambda a: 0xb3
        c.rd[0x22d1] = lambda a: s.w; c.wr[0x22d1] = s.pulse
        c.sfr[0x81] = 0x70; c.sfr[0xa8] = 0x87; c.pc = 0x01f3; c.r[0x22] = 0x40; c.r[9] = 0
        for a in (0x5dbd, 0x5dbe, 0x5dbf): c.x[a] = fill
    def pulse(s, a, v):
        if v == s.w ^ 6 and not s.low: s.low = True
        elif s.low and v == 0xff:
            s.low = False; s.pulses.append(round(s.t / HZ, 2))
            if s.cure: s.e = 0; s.peak = 0x6c
        s.w = v
    def run(s, sec, each=None):
        c = s.c; end = s.t + int(sec * HZ)
        while s.t < end and not s.hang:
            if each: each(s)
            c.sb(0x56, s.video); c.sb(0x01, 1); s.t += 1; lim = c.n + 400000; k = 0
            while True:
                c.step(); k += 1
                if c.pc == 0x01f3 and k > 5: break
                if c.n > lim: s.hang = c.pc; break
def rep(g, n, s): ok.append(bool(g) and not s.hang); x = s.c.x; print(f'{"PASS" if ok[-1] else "FAIL"}  {n:62s} resets {len(s.pulses)} {s.pulses[:7]} 50a2 {x[0x50a2]} 50a3 {x[0x50a3]} state {x[0x5dbd]:02x} {x[0x5dbe]:02x} {x[0x5dbf]:02x}', flush=True)
def cases():
    s = Sim(); s.run(60); rep(not s.pulses and not s.c.x[0x5dbf], 'healthy DSC for 60 s: no reset', s)
    for pk in (0x87, 0x8b, 0x8c):
        s = Sim(); s.run(3); s.e, s.peak = 1, pk; s.run(60); rep(len(s.pulses) == 1 and s.pulses[0] - 3 <= 1.05 and not s.e and s.c.x[0x5dbf] == 1, f'bit 0 with 0x205f {pk:02x} (the 12-22 cases): one reset within 1 s', s)
    s = Sim(); s.run(3); s.e, s.peak = 1, 0x97; s.run(20); rep(len(s.pulses) == 1 and s.pulses[0] - 3 <= .52 and s.c.x[0x5dbf] == 0, 'bit 0 with 0x205f 97: stock reset as before, not ours', s)
    s = Sim(); s.run(3); s.e = 2; s.run(20); rep(len(s.pulses) == 1 and s.pulses[0] - 3 <= .52 and s.c.x[0x5dbf] == 0, 'bit 1: stock reset as before, not ours', s)
    s = Sim(); s.run(3)
    for i in range(20): s.e = 1; s.run(.45); s.e = 0; s.run(.8)
    rep(not s.pulses, 'bit 0 for under 0.5 s, 20 times: no reset', s)
    s = Sim(); s.cure = False; s.run(3); s.e, s.peak = 1, 0x87; s.run(120); p = s.pulses; late = [b - a for a, b in zip(p[4:], p[5:])]
    rep(5 <= len(p) <= 9 and all(29 < d < 31 for d in late), 'reset never helps, 120 s: 5 tries, then one per 30 s', s)
    s.cure = True; s.run(31); n = len(s.pulses); g = not s.e; s.run(20); rep(g and len(s.pulses) == n and s.c.x[0x5dbe] == 0, '  ... then it helps: quiet, tries start over', s)
    s = Sim(); s.run(3)
    for i in range(8): s.e, s.peak = 1, 0x88; s.run(7)
    rep(len(s.pulses) == 8 and s.c.x[0x5dbf] == 8, 'error comes back every 7 s: one reset each time', s)
    s = Sim(); s.cure = False; s.run(3); s.e = 1; s.run(.4); 
    while s.c.x[0x5dbd] != 1 and s.t < 10 * HZ: s.run(1 / HZ)
    s.dsc = 0; s.run(2); z = s.c.x[0x5dbd] == 0 and not s.pulses; s.dsc = 1; t = s.t / HZ; s.run(5)
    rep(z and s.pulses and s.pulses[0] - t >= .49, 'DSC off after the first check, on again: counts from zero', s)
    s = Sim(); s.cure = False; s.run(3); s.e = 1; s.run(20); a = s.c.x[0x5dbe]; s.video = 0; s.run(1); s.cure = True; s.video = 1; s.c.sb(0x4f, 1); s.run(.05); g = s.c.x[0x5dbe] == 0; s.run(5)
    rep(a == 5 and g and not s.e, 'given up, then video off and a new stream: starts from zero', s)
    res = []
    for img in (IMG, None):
        q = Sim(img or open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out/base3.bin'), 'rb').read()); q.peak = 0xb7; q.run(1); n0 = len(q.pulses); q.e = 3; q.c.sb(0x4f, 1); q.run(6); res.append((q.pulses[n0:], q.c.x[0x50a1], q.c.x[0x50a7]))
    rep(res[0] == res[1] and res[0][0], 'stream start with errors: same resets as release 3', q)
    s = Sim(); s.stream = 0; s.e = 1; s.run(20); rep(not s.pulses, 'stream off with the bit set: nothing', s)
    s = Sim(); s.dsc = 0; s.e = 3; s.peak = 0xb7; s.run(20); rep(not s.pulses, 'no DSC (plain HDMI) with junk in the registers: nothing', s)
    s = Sim(fill=0xff); s.run(1); s.e = 1; s.run(5); rep(len(s.pulses) == 1 and s.c.x[0x5dbf] == 0xff, 'state bytes ff at the start: works, counter stays at ff', s)
    s = Sim(); s.cure = False; s.e = 1; s.run(60); rep(s.c.sfr[0x81] == 0x70 and s.w == 0xff and s.c.sfr[0xa8] == 0x87, 'stack balanced, 0x22d1 restored, interrupts untouched', s)
def same(base, seed):
    for k in range(seed, seed + 4):
        a, b = Sim(), Sim(open(base, 'rb').read()); worst = 0
        for zero in (1, 0):
            random.seed(k * 2 + zero); held = [0, 0]
            for i in range(160):
                e = random.choice((0, 0, 0, 2) if zero else (0, 0, 1, 1, 2, 3)); pk = random.choice((0x6c, 0x80, 0x8b, 0x8c, 0x8d, 0xb7)); d = random.random() > .1; cu = random.random() > .3; dt = random.choice((.1, .3, .5, 1, 3))
                for j, s in enumerate((a, b)): s.e, s.peak, s.dsc, s.cure = e, pk, d, cu; s.run(dt); held[j] += bool(s.e & 1) * dt
            if zero: g = a.pulses == b.pulses and a.c.x[0x5dbf] == 0; n = len(a.pulses)
        extra = len(a.pulses) - len(b.pulses)
        rep(g and n and held[0] <= held[1] and extra <= a.c.x[0x5dbf], f'random {k}: {n} resets same as base without bit 0; with it {extra} more', a)
def check():
    random.seed(3); bad = n = 0; t = tempfile.mkdtemp(); subprocess.run(['objcopy', '-I', 'binary', '-O', 'ihex', sys.argv[1], t + '/i.ihx'], check=True); jobs = []
    for pc in (0x7500, 0x7520):
        for i in range(12 if pc == 0x7500 else 60):
            jobs.append((pc, {0x204d: random.choice((0, 0x40, 0x40)), 0x209f: random.choice((0, 0x20)), 0x2056: 0x30 | random.choice((0, 1, 1, 1, 2, 3)), 0x5dbd: random.choice((0, 1, 2, 58, 59, 60, 255)), 0x5dbe: random.choice((0, 3, 4, 5)), 0x5dbf: random.choice((0, 7, 254, 255))}))
    for pc, x in jobs:
        cmd = [f'file "{t}/i.ihx"', 'fill xram 0 0xffff 0', 'fill iram 0 0xff 0'] + [f'set mem xram {a:#x} {v:#x}' for a, v in x.items()] + ['set mem iram 0x71 0xf0', 'set mem iram 0x72 0xff', 'set mem sfr 0x81 0x72', 'break 0xfff0', f'pc {pc:#x}', 'run', 'echo RESULT', 'dump iram 0 7', 'dump xram 0x5db8 0x5dbf', 'dump sfr 0xe0 0xe0', 'quit']
        o = subprocess.run(['prlimit', '--cpu=20', 's51', '-t', '8052', '-b', '-c', '-'], input='\n'.join(cmd) + '\n', capture_output=True, text=True, timeout=30).stdout.split('RESULT')[-1]
        c = CPU(IMG); c.pc = pc; c.sfr[0x81] = 0x72; c.r[0x71] = 0xf0; c.r[0x72] = 0xff
        for a, v in x.items(): c.x[a] = v
        while c.pc != 0xfff0 and c.n < 9999: c.step()
        L = {m[1]: bytes.fromhex(m[2].replace(' ', '')) for m in re.finditer(r'^0x([0-9a-f]+)\s+((?:[0-9a-f]{2} )+)', o, re.M)}; acc = re.search(r'ACC:\s+0b[01]+ 0x([0-9a-f]{2})', o)
        g = L.get('00') == bytes(c.r[:8]) and L.get('5db8') == bytes(c.x[0x5db8:0x5dc0]) and acc and int(acc[1], 16) == c.A; n += 1; bad += not g
        if not g and bad < 3: print('DIFF', hex(pc), x, L, acc and acc[1], hex(c.A), bytes(c.r[:8]).hex(), o[:300])
    ok.append(not bad); print(f'{"PASS" if not bad else "FAIL"}  emulator = s51 on {n - bad}/{n} runs of the patch routines')
if '--same' in sys.argv: same(sys.argv[3], int(sys.argv[4]))
elif '--check' in sys.argv: check()
else: cases()
print(f'{sum(ok)}/{len(ok)} pass'); sys.exit(not all(ok))
