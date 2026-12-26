#!/usr/bin/env python3
"""dsc-peak-no-reset simulator (model and emulator: model-dsc-check.py, emu51.py).
usage: IMAGE.bin | IMAGE.bin --same BASE.bin SEED | IMAGE.bin --check        release 3 must FAIL the no-error cases
NOT modelled: the picture, and what the decoder does if a high value without error is left alone."""
import sys, os, random, importlib.util, re, subprocess, tempfile
D = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, D); av = sys.argv; sys.argv = [av[0], av[1], '--none']
sp = importlib.util.spec_from_file_location('b', D + '/model-dsc-check.py'); b = importlib.util.module_from_spec(sp)
src = open(D + '/model-dsc-check.py').read().split("if '--same' in sys.argv")[0]; exec(compile(src, 'model', 'exec'), b.__dict__)
Sim, HZ, IMG, CPU = b.Sim, b.HZ, b.IMG, b.CPU; ok = []; ALL = IMG[0x2867] == 0x12
def rep(g, n, s): ok.append(bool(g) and not s.hang); x = s.c.x; print(f'{"PASS" if ok[-1] else "FAIL"}  {n:64s} resets {len(s.pulses)} {s.pulses[:7]} 50a2 {x[0x50a2]} 50a3 {x[0x50a3]} skipped {x[0x5dbc]}', flush=True)
def cases():
    s = Sim(); s.run(60); rep(not s.pulses and not s.c.x[0x5dbc], 'healthy, value 6c, 60 s', s)
    for v in (0x8d, 0xa2, 0xb7):
        s = Sim(); s.run(3); s.peak = v; s.run(60); rep(not s.pulses and s.c.x[0x5dbc] == 1, f'value {v:02x} for 60 s, no error: no reset, counted once', s)
    s = Sim(); s.run(3); s.peak = 0x8c; s.run(10); rep(not s.pulses and not s.c.x[0x5dbc], 'value 8c exactly: stock does nothing, not counted', s)
    for e, nm in ((1, 'bit 0'), (2, 'bit 1'), (3, 'both bits')):
        s = Sim(); s.run(3); s.e, s.peak = e, 0xb7; s.run(20); rep(len(set(s.pulses)) == 1 and s.pulses[0] <= 3.52, f'value b7 with {nm}: reset within 0.5 s as before', s)
    s = Sim(); s.run(3); s.peak = 0xa2; s.run(10); s.e = 1; s.run(5); rep(len(s.pulses) == 1 and s.pulses[0] - 13 <= .52, 'value a2 left alone for 10 s, then error bit 0: reset', s)
    s = Sim(); s.run(3); s.e = 1; s.peak = 0x87; s.run(20); rep(len(s.pulses) == (1 if ALL else 0), 'bit 0 with value 87: as without this patch' + (' (dsc-bit0-reset is in)' if ALL else ''), s)
    # the measured burst, 2026-12-23 21:49:45: after a reset the value climbs from 68 to a2 in 0.5 s, three times in a row, no error bit
    s = Sim(); climbs = [3]; s.run(3); s.peak = 0x68; t = [s.t]; n = [0]
    def each(q):
        if len(q.pulses) != n[0]: n[0] = len(q.pulses); t[0] = q.t; climbs[0] -= 1; q.peak = 0x68
        if climbs[0] > 0: q.peak = max(q.peak, min(0xa2, 0x68 + int((q.t - t[0]) / HZ * 116)))
    s.run(30, each); rep(not s.pulses, 'replay of the measured burst: no extra reset (stock: 3)', s)
    s = Sim(); s.run(3)
    for i in range(6): s.peak = 0x90; s.run(2); s.peak = 0x6c; s.run(2)
    rep(not s.pulses and s.c.x[0x5dbc] == 6, 'six separate climbs: counted six times', s)
    s = Sim(); s.c.x[0x5dbc] = 0xff; s.run(1); s.peak = 0x99; s.run(5); rep(not s.pulses and s.c.x[0x5dbc] == 0xff, 'counter stays at ff', s)
    r = []
    for img in (IMG, open(D + '/out/base3.bin', 'rb').read()):
        q = Sim(img); q.run(1); n0 = len(q.pulses); q.peak = 0xb7; q.e = 3; q.c.sb(0x4f, 1); q.run(.9); r.append((q.pulses[n0:], q.c.x[0x50a1], q.c.x[0x50a7]))
    rep(r[0] == r[1] and r[0][0], 'stream start: same resets as release 3', q)
    s = Sim(); s.dsc = 0; s.peak = 0xb7; s.run(10); rep(not s.pulses and not s.c.x[0x5dbc], 'no DSC, junk value: nothing', s)
    s = Sim(); s.peak = 0xa0; s.run(30); rep(s.c.sfr[0x81] == 0x70 and s.w == 0xff and s.c.sfr[0xa8] == 0x87, 'stack balanced, 0x22d1 untouched, interrupts untouched', s)
def same(base, seed):
    for k in range(seed, seed + 4):
        a, q = Sim(), Sim(open(base, 'rb').read()); random.seed(k)
        for i in range(160):
            e = random.choice((0, 0, 1, 2, 3)); pk = random.choice((0x6c, 0x80, 0x8c) if not e else (0x6c, 0x8c, 0x8d, 0xb7)); d = random.random() > .1; cu = random.random() > .3; dt = random.choice((.1, .3, .5, 1, 3))
            for s in (a, q):
                if s.e and not cu: pk2 = pk
                s.e, s.peak, s.dsc, s.cure = e, pk, d, cu; s.run(dt)
        g = a.pulses == q.pulses; n = len(a.pulses)
        for s in (a, q): s.dsc = 1; s.cure = True; s.e = 0; s.peak = 0x6c; s.run(1)
        g = g and a.pulses == q.pulses; n = len(a.pulses)
        for i in range(60):
            for s in (a, q): s.e, s.peak = 0, 0x9a; s.run(.7)
        rep(g and n and len(a.pulses) == n and len(q.pulses) > n and a.c.x[0x5dbc] <= 60, f'random {k}: {n} resets identical; then 60 climbs without error: +0 (release 3: +{len(q.pulses) - n})', a)
def check():
    random.seed(5); bad = n = 0; t = tempfile.mkdtemp(); subprocess.run(['objcopy', '-I', 'binary', '-O', 'ihex', av[1], t + '/i.ihx'], check=True)
    for i in range(50):
        x = {0x205f: random.choice((0, 0x6c, 0x8b, 0x8c, 0x8d, 0xa2, 0xb7, 0xff)), 0x2056: 0x30 | random.choice((0, 0, 0, 1, 2, 3)), 0x5dbb: random.choice((0, 1)), 0x5dbc: random.choice((0, 5, 254, 255))}
        cmd = [f'file "{t}/i.ihx"', 'fill xram 0 0xffff 0', 'fill iram 0 0xff 0'] + [f'set mem xram {a:#x} {v:#x}' for a, v in x.items()] + ['set mem iram 0x71 0xf0', 'set mem iram 0x72 0xff', 'set mem sfr 0x81 0x72', 'break 0xfff0', 'pc 0x7580', 'run', 'echo RESULT', 'dump iram 0 7', 'dump xram 0x5db8 0x5dbf', 'dump sfr 0xe0 0xe0', 'quit']
        o = subprocess.run(['prlimit', '--cpu=20', 's51', '-t', '8052', '-b', '-c', '-'], input='\n'.join(cmd) + '\n', capture_output=True, text=True, timeout=30).stdout.split('RESULT')[-1]
        c = CPU(IMG); c.pc = 0x7580; c.sfr[0x81] = 0x72; c.r[0x71] = 0xf0; c.r[0x72] = 0xff
        for a, v in x.items(): c.x[a] = v
        while c.pc != 0xfff0 and c.n < 9999: c.step()
        L = {m[1]: bytes.fromhex(m[2].replace(' ', '')) for m in re.finditer(r'^0x([0-9a-f]+)\s+((?:[0-9a-f]{2} )+)', o, re.M)}; acc = re.search(r'ACC:\s+0b[01]+ 0x([0-9a-f]{2})', o)
        g = L.get('00') == bytes(c.r[:8]) and L.get('5db8') == bytes(c.x[0x5db8:0x5dc0]) and acc and int(acc[1], 16) == c.A; n += 1; bad += not g
    ok.append(not bad); print(f'{"PASS" if not bad else "FAIL"}  emulator = s51 on {n - bad}/{n} runs')
if '--same' in av: same(av[3], int(av[4]))
elif '--check' in av: check()
else: cases()
print(f'{sum(ok)}/{len(ok)} pass'); sys.exit(not all(ok))
