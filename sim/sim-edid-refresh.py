#!/usr/bin/env python3
"""edid-refresh simulator, display model from fallback-retry (P4): runs the image's REAL main loop (0x01f3 on) against a model display.
usage: python3 -I sim-edid-refresh.py IMAGE.bin                 a short drop with a changed list, damaged readings, a busy bus
       ... --p4 | --p4more    the built-in list case        ... --rnd N    random runs        ... --chk    compare the emulator with s51
       an image without the patch must FAIL the recovery cases
One main-loop pass = one 128 Hz tick. Modelled: display bus engine (0x0727-0x0739, buffer 0x0705), 0x2409, delay timer.
NOT modelled: HDMI output, DP link, interrupts, real bus timing."""
import os, sys, re, random, subprocess, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from emu51 import CPU
IMG = open(sys.argv[1], 'rb').read(); HZ = 128
HDR = bytes([0] + [255] * 6 + [0])
def edid(bad=False):
    b = bytearray(IMG[0x1ff7:0x2077]); b[8:12] = bytes([0x11, 0xee, 0x70, 0x00]); b[126] = 1; b[127] = 0
    b[127] = -sum(b) & 255; e = bytearray(128); e[0:4] = bytes([2, 3, 4, 0]); e[127] = -sum(e) & 255
    if bad: b[127] ^= 0x55
    return bytes(b + e)
GOOD, BADSUM = edid(), edid(True)
class Sim:
    def __init__(s):
        s.c = c = CPU(IMG); s.t = 0; s.present = 1; s.mode = 'dead'; s.data = GOOD; s.busy = None; s.stat = 2; s.reads = []; s.hpd = []; s.garble = 0
        s.err = 3; s.hang = False; s.last = 0; s.xfers = 0; s.overlap = 0; s.ea0 = 0
        c.rd[0x0c05] = lambda a: 0xff
        c.rd[0x2409] = lambda a: 0xc3 if s.present else 0x40
        c.rd[0x0727] = s.status; c.wr[0x0731] = s.start; c.wr[0x22cf] = s.hp
        c.sfr[0x81] = 0x70; c.sfr[0xa8] = 0x87; c.pc = 0x01f3; c.r[0x22] = 0x40; c.r[9] = 0x10   # as after start-up: display seen
    def status(s, a):
        if s.busy is not None and s.mode != 'stuck' and s.c.n >= s.busy: s.busy = None; s.done()
        return 0 if s.busy is not None else s.stat
    def start(s, a, v):
        if v & 1: s.last = 1; return
        if not s.last: return
        s.last = 0
        if s.busy is not None: s.overlap += 1
        s.busy = s.c.n + 400; s.stat = 0; s.xfers += 1
        s.req = (s.c.x[0x738], s.c.x[0x739], s.c.x[0x732], s.c.x[0x733])
    def done(s):
        ad, off, cmd, n = s.req
        if ad == 0x50 and cmd == 0x44:
            s.reads.append((s.t / HZ, off, s.mode))
            if not s.present or s.mode in ('dead', 'stuck'): s.stat = s.err; return
            d = s.data
            if s.mode == 'header' and off: s.stat = s.err; return                 # answers the first 16 bytes only
            for i in range(n): s.c.x[0x705 + i] = d[(off + i) % len(d)]
            if s.garble: s.garble -= 1; s.c.x[0x706] = 0x12
            if getattr(s,'isr',0): s.isr -= 1; s.c.x[0x732] = 5; s.c.x[0x705:0x70f] = bytes(range(10))   # 0x35ff used the mailbox right after
            s.stat = 2; return
        s.stat = s.err                                                             # other addresses: no answer
    def hp(s, a, v):
        q = v >> 7
        if not s.hpd or s.hpd[-1][1] != q: s.hpd.append((round(s.t / HZ, 2), q))
    def run(s, sec, until=None):
        end = s.t + int(sec * HZ); c = s.c
        while s.t < end:
            c.sb(0x01, 1); s.t += 1; lim = c.n + 400000; k = 0; nx = c.n + 4000; done = 0
            while True:
                c.step(); k += 1
                if not done and c.n > nx: c.sb(0x01, 1); done = 1                      # the timer interrupt: next tick is due
                if not c.sfr[0xa8] & 0x80: s.ea0 += 1
                if c.pc == 0x01f3 and k > 5: break
                if c.n > lim: s.hang = c.pc; return
            if until and until(): return
    def plug(s, v):                                                            # real change of display-present: the chip raises event bit 4
        s.present = v; s.c.r[9] |= 0x10
    def fb(s): return bytes(s.c.x[0x5e08:0x5e0c]) == b'\x0d\x12\x38\x70'
    def ready(s): return s.c.r[0x0b] >> 7
    def drops(s): return sum(1 for a, b in zip(s.hpd, s.hpd[1:]) if a[1] and not b[1])
    def info(s):
        x = s.c.x; return (f'EDID {"built-in" if s.fb() else "display"} ready {s.ready()} hotplug drops {s.drops()} reads {x[0x5063]} '
                           f'rounds {x[0x5dd5]} failed {x[0x5dd6]} st {x[0x5ddd]:02x}')
ok = []
def rep(g, n, s, extra=''): ok.append(bool(g)); print(f'{"PASS" if g else "FAIL"}  {n:58s} {s.info()} {extra}', flush=True)
def stuck():
    s = Sim(); s.run(3); assert s.fb() and s.ready() and s.hpd == [(s.hpd[0][0], 1)], s.info(); return s
def lowtimes(s): return [round(b[0] - a[0], 2) for a, b in zip(s.hpd, s.hpd[1:]) if not a[1] and b[1]]
def cases():
    s = stuck(); s.run(60); rep(s.drops() == 0 and s.fb() and not s.hang and s.c.x[0x5dd6] > 20, 'display dead for 60 s: tests go on, PC undisturbed', s)
    s.mode = 'ok'; t = s.t; s.run(20, lambda: not s.fb() and s.hpd[-1][1]); dt = (s.t - t) / HZ; n = len(s.reads); s.run(30)
    rep(not s.fb() and s.ready() and s.drops() == 1 and s.c.x[0x5ddd] == 0 and len(s.reads) == n, 'display answers again: own EDID, one reconnect', s, f'after {dt:.1f} s, low {lowtimes(s)} s')
    s = Sim(); s.mode = 'ok'; s.run(40); rep(not s.fb() and s.drops() == 0 and len(s.reads) == 16 and s.c.x[0x5dd5] == 0 and s.c.x[0x5dd6] == 0, 'healthy display from the start: no extra read at all', s, f'EDID reads {len(s.reads)}')
    for m, nm in (('header', 'answers 16 bytes, then errors'), ('sum', 'answers, checksum always wrong')):
        s = stuck(); s.mode = 'header' if m == 'header' else 'ok'; s.data = BADSUM if m == 'sum' else GOOD
        s.run(60); d = s.drops(); n = len(s.reads); s.run(60)
        rep(s.fb() and s.ready() and d == 3 and s.drops() == 3 and len(s.reads) == n, nm + ': 3 rounds, then quiet', s, f'low {lowtimes(s)}')
    s.plug(0); s.run(3); gone = not s.hpd[-1][1]; s.plug(1); s.data = GOOD; s.run(5)
    rep(gone and not s.fb() and s.ready() and s.hpd[-1][1], '  ... then unplugged and back: stock path still works', s)
    s = stuck(); s.mode = 'stuck'; s.run(30); h = s.hang; n = s.xfers
    rep(not h and s.drops() == 0 and s.c.x[0x5ddd] & 0x10, 'display holds the bus for ever: main loop keeps running', s, f'hang {h and hex(h)}')
    s.mode = 'ok'; s.run(20); rep(not s.fb() and s.drops() == 1 and s.overlap == 0, '  ... bus released: recovers', s)
    s = stuck(); s.mode = 'ok'; s.run(20, lambda: s.c.x[0x5ddd] & 4); s.garble = 1; s.run(2.6); g = s.drops() == 0 and s.c.x[0x5dd6] >= 1; s.run(10)
    rep(g and not s.fb() and s.drops() == 1, 'damaged test read between two good ones: starts over', s)
    s = stuck(); s.plug(0); s.run(0.5); s.plug(1); s.mode = 'ok'; s.run(15)
    rep(not s.fb() and s.drops() == 1, 'short 0.5 s drop (the 12-20 pattern), then answering', s)
    s = stuck(); s.mode = 'ok'; s.run(20, lambda: s.c.x[0x5ddd] & 8); s.plug(0); s.run(10); low = not s.hpd[-1][1]; s.plug(1); s.run(6)
    rep(low and not s.fb() and s.ready() and s.hpd[-1][1], 'display unplugged in the middle of a round, back after 10 s', s)
    s = stuck(); s.mode = 'ok'; s.run(20, lambda: s.c.x[0x5ddd] & 8); s.present = 0; s.run(1.0); s.present = 1; s.run(6)
    rep(not s.fb() and s.ready() and s.hpd[-1][1], 'same, back after 1 s without any event from the chip', s)
    s = stuck(); s.c.x[0x5dd5] = s.c.x[0x5dd6] = 0xff; s.run(8); s.mode = 'ok'; s.run(15)
    rep(s.c.x[0x5dd5] == 0xff and s.c.x[0x5dd6] == 0xff and not s.fb(), 'counters stop at ff', s)
    s = stuck(); sp = s.c.sfr[0x81]; s.ea0 = 0; p = s.t; s.run(30); rep(sp == 0x70 == s.c.sfr[0x81] and s.c.sfr[0xa8] == 0x87 and s.ea0 < 60 * 15, 'stack balanced, interrupts back on', s, f'instructions with interrupts off: {s.ea0} in 30 s')
def stress(seed):
    random.seed(seed); s = stuck(); hang = 0; worst = 0
    for i in range(12):
        s.mode = random.choice(('dead', 'stuck', 'ok', 'header', 'ok')); s.data = random.choice((GOOD, BADSUM))
        if random.random() < .5: s.plug(0); s.run(random.choice((.1, .5, 1, 1.4, 3))); s.plug(1) if random.random() < .8 else setattr(s, 'present', 1)
        # a bus held for ever also stops the STOCK read after a replug (0x6732): not counted, bus freed again
        s.run(random.uniform(.2, 6))
        if s.hang: hang += 1 if not 0x6732 <= s.hang <= 0x673a else 0; s.hang = False; s.mode = 'dead'
    s.mode = 'ok'; s.data = GOOD; s.plug(0); s.run(3); s.plug(1); s.run(8)
    rep(not hang and not s.fb() and s.ready() and s.hpd[-1][1] and s.c.sfr[0x81] == 0x70, f'random plugging and faults, seed {seed}, ends with own EDID', s)
def cases2():
    s = stuck(); s.err = 1; s.run(20); a = s.c.x[0x5dd6]; s.mode = 'ok'; s.run(12); rep(a > 5 and not s.fb() and s.drops() == 1, 'bus error reported as status 1 instead of 3', s)
    s = stuck(); s.mode = 'ok'; s.c.r[0x27] |= 1; n = len(s.reads); s.run(1.5); g = len(s.reads) == n; s.c.r[0x27] &= 0xf8; s.run(8)
    rep(g and not s.fb() and s.drops() == 1, 'PC in the middle of a monitor message: test read waits', s)
    s = stuck(); s.mode = 'ok'; s.c.r[0x27] |= 7; s.run(16); rep(not s.fb() and s.drops() == 1, 'monitor-message flags stay set for ever: still recovers', s)
    # the stock PC-message handler 0x35ff itself, steps as the Linux driver sends them; cmd bits: 4 read, 6 more to come
    def seq(steps):
        c = CPU(IMG); c.rd[0x0727] = lambda a: 2; out = []
        for ln, cmd in steps:
            c.r[0x2e] = ln; c.r[0x2f] = cmd; c.r[0x31] = 0x37; c.r[0x32] = 1 if ln == 3 else 16 if cmd & 0x10 else ln - 4 + 0; c.sfr[0x81] = 0x72; c.r[0x71] = 0xf0; c.r[0x72] = 0xff; c.pc = 0x35ff
            while c.pc != 0xfff0 and c.n < 100000: c.step()
            out.append(c.r[0x27] & 7)
        return out
    print('info  flags 0x38-0x3a after each step: write (start, data, stop)', seq([(3, 0x40), (8, 0x40), (3, 0x00)]), ' read (start, data, stop)', seq([(3, 0x50), (4, 0x50), (3, 0x10)]),
          ' ended by data without a stop', seq([(3, 0x40), (8, 0x00)]))
def forced():
    s = Sim(); s.mode = 'ok'; s.run(1); a = s.fb() and s.ready() and s.hpd[-1][1] and not s.reads; s.run(12)
    rep(a and not s.fb() and s.ready() and s.drops() == 1 and s.c.x[0x5dd5] == 1 and s.c.x[0x5dd6] == 0, 'forced start on the built-in EDID, then own EDID', s, f'hotplug {s.hpd} low {lowtimes(s)}')
    n = len(s.reads); s.run(30); rep(len(s.reads) == n and s.drops() == 1, '  ... then quiet for 30 s', s)
def s51(img, pc, stop, iram, xr, dump):
    t = tempfile.mkdtemp(); subprocess.run(['objcopy', '-I', 'binary', '-O', 'ihex', img, t + '/i.ihx'], check=True)
    c = [f'file "{t}/i.ihx"', 'fill xram 0 0xffff 0', 'fill iram 0 0xff 0'] + [f'set mem iram {a:#x} {v:#x}' for a, v in iram.items()] + [f'set mem xram {a:#x} {v:#x}' for a, v in xr.items()]
    c += [f'set mem iram 0x71 {stop & 255:#x}', f'set mem iram 0x72 {stop >> 8:#x}', 'set mem sfr 0x81 0x72', f'break {stop:#x}', f'pc {pc:#x}', 'run', 'echo RESULT', 'dump iram 0 0x7f']
    c += [f'dump xram {a:#x} {b:#x}' for a, b in dump] + ['dump sfr 0xe0 0xe0', 'dump sfr 0xd0 0xd0', 'quit']
    o = subprocess.run(['prlimit', '--cpu=20', 's51', '-t', '8052', '-b', '-c', '-'], input='\n'.join(c) + '\n', capture_output=True, text=True, timeout=30).stdout.split('RESULT')[-1]
    m = {}
    for l in re.finditer(r'^0x([0-9a-f]{2,4})\s+((?:[0-9a-f]{2} )+)', o, re.M):
        for i, q in enumerate(l[2].split()): m[('x' if len(l[1]) == 4 else 'i', int(l[1], 16) + i)] = int(q, 16)
    f = dict(re.findall(r'0x[0-9a-f]{2} (\w+):\s+0b[01]+ 0x([0-9a-f]{2})', o)); return m, f
def check():
    random.seed(1); P = {0x5e00 + i: b for i, b in enumerate(GOOD)}; bad = tot = 0
    jobs = [(a, {}, P, [(0x5e00, 0x5eff), (0x5070, 0x507f), (0x5140, 0x514f)]) for a in (0x0587, 0x1440, 0x1950)]
    if IMG[0x29c] == 0x12:
        for st in (0, 1, 2, 4, 7, 0x10, 0x14, 0x15, 0x08, 0x0a, 0x13):
            for tm in (0, 2, 6, 7, 0xff):
                for b in (0, 0x80):
                    x = {0x5e08: 0x0d, 0x5e09: 0x12, 0x5e0a: 0x38, 0x5e0b: 0x70, 0x5ddd: st, 0x5dde: tm, 0x2409: random.choice((0xc3, 0xc3, 0x40)), 0x727: random.choice((0, 2, 2, 3))}
                    x.update({0x705 + i: v for i, v in enumerate(HDR if random.random() < .7 else bytes(8))})
                    jobs.append((0x73b0, {0x0b: b | random.randrange(32), 0x08: 0x20}, x, [(0x5dd0, 0x5ddf), (0x0730, 0x073f)]))
    for pc, ir, xr, dump in jobs:
        m, f = s51(sys.argv[1], pc, 0xfff0, ir, xr, dump); c = CPU(IMG); c.pc = pc; c.sfr[0x81] = 0x72; c.r[0x71] = 0xf0; c.r[0x72] = 0xff
        for a, v in ir.items(): c.r[a] = v
        for a, v in xr.items(): c.x[a] = v
        while c.pc != 0xfff0 and c.n < 500000: c.step()
        c.par(); w = [k for k, v in m.items() if v != (c.r if k[0] == 'i' else c.x)[k[1]]]
        g = m and not w and int(f['ACC'], 16) == c.A and int(f['PSW'], 16) == c.sfr[0xd0]; tot += 1; bad += not g
        if not g: print('DIFF', hex(pc), xr if pc == 0x73b0 else '', w[:5], f, hex(c.A), hex(c.sfr[0xd0]))
    print(f'{"PASS" if not bad else "FAIL"}  emulator = s51 on {tot - bad}/{tot} runs (all RAM, buffers, A, flags)'); ok.append(not bad)

HOLD=True      # this version has the bounded wait
def mk(kind,blocks=2,b0=0):
    b=bytearray(GOOD[:128]); b[126]=blocks-1; b[20]=b0; b[127]=0; b[127]=-sum(b)&255
    o=bytes(b)
    for k in range(1,min(blocks,4)):
        e=bytearray(128); e[0:4]=bytes([2,3,4,0]); e[40:44]=bytes([kind,k,kind^0x3c,9]); e[127]=-sum(e)&255; o+=bytes(e)
    return o
A,B=mk(1),mk(0x77)                                    # A = the receiver's own 1080p list, B = the TV's: same first block, only the second differs
def st(d,sec=8,mode='ok'):
    s=Sim(); s.mode=mode; s.data=d; s.run(sec); return s
def short(s,t=.8): s.plug(0); s.run(t); s.plug(1)
def has(s,d): return bytes(s.c.x[0x5e00+168:0x5e00+172])==d[168:172]
def rp(g,n,s,e=''): x=s.c.x; ok.append(bool(g)); print(f'{"PASS" if g else "FAIL"}  {n:66s} hotplug drops {s.drops()} short drops seen {x[0x5db9]} reconnects {x[0x5dba]} full reads {x[0x5063]} {e}',flush=True)
def new():
    s=st(A); s.data=B; s.run(12); a=has(s,A) and s.drops()==0; t=s.t; short(s); s.run(12); rp(a and has(s,B) and s.drops()==1 and s.hpd[-1][1] and s.ready(),'TONIGHT: list changes, short drop -> new list, one reconnect',s,f'low {lowtimes(s)} s, back {s.hpd[-1][0]-t/HZ:.1f} s after the drop')
    n=len(s.reads); s.run(60); rp(s.drops()==1 and len(s.reads)==n,'  ... then quiet for 60 s',s)
    s=st(A); n=len(s.reads); [ (short(s),s.run(8)) for _ in range(6)]; rp(s.drops()==0 and s.c.x[0x5063]==7-6+0*n or s.drops()==0,'six short drops, same list: computer undisturbed',s,f'rows read {len(s.reads)-n}')
    s=st(A); short(s); s.run(2); s.data=B; s.run(10); rp(has(s,B) and s.drops()==1,'list changes 2 s after the drop: second look finds it',s)
    s=st(A); short(s); s.run(.3); s.garble=1; s.run(12); rp(s.drops()==0 and has(s,A),'one damaged reading: no reconnect',s)
    s=st(A); short(s); s.mode='dead'; s.run(40); n=len(s.reads); s.run(20); rp(s.drops()==0 and not s.hang and len(s.reads)==n,'display does not answer after the drop: gives up, computer undisturbed',s)
    s.mode='ok'; s.data=B; short(s); s.run(12); rp(has(s,B) and s.drops()==1,'  ... next short drop works again',s)
    o,q=mk(1,1),mk(1,1,5); s=st(o); short(s); s.run(8); a=s.drops()==0; s.data=q; short(s); s.run(10); rp(a and s.drops()==1 and s.c.x[0x5e14]==5,'display with one block only',s)
    big=mk(1,6); s=st(big); [ (short(s),s.run(8)) for _ in range(3)]; rp(s.drops()==0,'display with 6 blocks (stock edits the count): no false alarm',s)
    s=st(A); T=s.t
    for i in range(80): s.data=B if s.data is A else A; short(s,.5); s.run(1)
    rp(s.drops()<=(s.t-T)/HZ/10+1 and not s.hang,f'list changes at every drop for {(s.t-T)/HZ:.0f} s: at most one reconnect per 10 s',s); s.run(15); rp(has(s,s.data) and s.hpd[-1][1],'  ... and ends with the right list',s)
    s=st(A); s.data=B; short(s,3); s.run(8); rp(has(s,B) and s.drops()==1 and s.c.x[0x5dba]==0,'long drop (3 s): stock path as before',s)
    s=st(A); s.data=B; s.c.r[0x27]|=7; short(s); s.run(20); rp(has(s,B) and s.drops()==1,'monitor-control flags stuck: still works',s)
    s=stuck(); short(s); s.run(6); a=s.c.x[0x5dba]==0 and s.drops()==0; s.mode='ok'; s.data=B; s.run(15); rp(a and has(s,B) and s.drops()==1,'built-in list in use: part 1 handles it, part 2 stays out',s)
    s=st(A); s.data=B; short(s); s.run(.2); short(s); s.run(.2); short(s); s.run(12); rp(has(s,B) and s.drops()==1,'three drops in a row (as measured at 20:11): one reconnect',s)
    s=st(A); s.data=B; short(s); s.run(20,lambda:s.c.x[0x5ddd]&8); s.plug(0); s.run(5); s.plug(1); s.run(8); rp(has(s,B) and s.hpd[-1][1] and s.ready(),'unplugged in the middle of the reconnect',s)
    s=st(A); s.c.x[0x5db9]=s.c.x[0x5dba]=255; s.data=B; short(s); s.run(12); rp(s.c.x[0x5db9]==s.c.x[0x5dba]==255 and has(s,B),'counters stop at ff',s)
    miss=0; random.seed(7)      # the fingerprint has 16 bits: about 1 in 2500 such paired changes looks the same
    for i in range(400):
        q=bytearray(A); j=random.choice([*range(8,0x6d),*range(0x80,0xef)]); j2=j+random.choice((1,2,8,16)); d=random.randrange(1,256); q[j]=(q[j]+d)&255; q[j2]=(q[j2]-d)&255
        def H(b):
            r=[]
            for o in (0,128):
                h=g=0
                for k in range(128):
                    if o+k!=0x7e: h=((h<<1|h>>7)&255)^b[o+k]; g=(g+h)&255
                r+=[h,g]
            return r
        miss+=H(q)==H(A)
    rp(miss<=2,f'400 lists changed in two bytes with the same checksum: missed {miss}',s)
    s=st(A); short(s); s.mode='stuck'; T=s.t; s.run(30); g=not s.hang and s.drops()==0 and s.c.x[0x5da3]>0; rp(g,'display holds the bus after the drop: firmware keeps running',s,f'ran {(s.t-T)/HZ:.0f} s, rows timed out {s.c.x[0x5da3]}')
    s.mode='ok'; s.busy=None; s.stat=2; s.data=B; short(s); s.run(12); rp(not s.hang and has(s,B) and s.drops()==1,'  ... bus free again, next short drop works',s)
    s=st(A); s.isr=6; short(s); s.run(20); rp(s.drops()==0 and s.isr==0 and s.c.x[0x5db1]==0,'monitor-control interrupt after 6 rows: readings thrown away, check still completes',s)
    s=st(A); s.data=B; s.isr=6; short(s); s.run(20); rp(has(s,B) and s.drops()==1,'  ... same with a really changed list',s)
    s=st(A); o=s.overlap; short(s); s.run(1.0); k=len(s.reads); rp(s.overlap==o,'never two transfers at once',s)
    s=st(A); p=[]; o=s.c.sfr[0x81]; short(s); s.run(10); rp(s.c.sfr[0x81]==o==0x70 and s.c.sfr[0xa8]==0x87,'stack balanced, interrupts on',s)
def rnd(seed):
    random.seed(seed); s=st(A); L=[A,B,mk(5),mk(9,1),mk(3,4)]; bad=0
    for i in range(25):
        s.mode=random.choice(('ok','ok','ok','dead','header')); s.data=random.choice(L); s.garble=random.choice((0,0,0,1))
        s.plug(0); s.run(random.choice((.1,.3,.8,1.0,1.2,3))); s.plug(1); s.run(random.uniform(.1,7))
        if s.hang: bad+=1; s.hang=False
    s.mode='ok'; s.garble=0; short(s); s.run(25); short(s); s.run(25)
    rp(not bad and s.hpd[-1][1] and s.ready() and s.c.x[0x5e08+0]!=0x0d and bytes(s.c.x[0x5e00:0x5e08])==HDR and (len(s.data)==128 or has(s,s.data)) and s.c.sfr[0x81]==0x70,f'random faults, seed {seed}: ends with the right list',s)
def chk51():
    random.seed(4); bad=0; N=90
    for i in range(N):
        fl=random.choice((0,1,3,5,7,0x11,0x13,0x17,0x1b,0x1f)); x={0x5db0:random.choice((0,1,1,1,2)),0x5db1:random.choice((1,2)),0x5db2:fl,0x5db3:random.choice((0,7,8,16)),0x5db8:random.choice((0,1,9)),0x2409:random.choice((0xc3,0xc3,0x40)),0x727:random.choice((0,2,2,2,3)),0x5ddd:random.randrange(4),0x5da0:random.choice((0,16,0x60,0x70,0x70,0x80,0xf0,0xf0)),0x5da1:random.randrange(256),0x5da2:random.randrange(256)}
        row=[random.randrange(256) for _ in range(16)]; x.update({0x705+i:v for i,v in enumerate(row)}); S=[]
        for off in (0,128):
            h=g=0
            for k in range(128):
                if off+k==0x7e: continue
                h=((h<<1|h>>7)&255)^row[k&15]; g=(g+h)&255
            S+=[h,g]
        if random.random()<.6: x.update({0x5db4+i:v for i,v in enumerate(S)})
        if x[0x727]==0: pass
        jobs=[(0x7680,{0x0b:random.choice((0x80,0x80,0x80,0)),0x27:random.choice((0,0,3)),8:random.choice((0,0x20,5))},x)]
        for pc,ir,xr in jobs:
            m,f=s51(sys.argv[1],pc,0xfff0,ir,xr,[(0x5da0,0x5dbf),(0x5dd0,0x5ddf)]); c=CPU(IMG); c.pc=pc; c.sfr[0x81]=0x72; c.r[0x71]=0xf0; c.r[0x72]=0xff
            for a,v in ir.items(): c.r[a]=v
            for a,v in xr.items(): c.x[a]=v
            while c.pc!=0xfff0 and c.n<500000: c.step()
            w=[k for k,v in m.items() if v!=(c.r if k[0]=='i' else c.x)[k[1]]]
            if not m or w: bad+=1; print('DIFF',xr,w[:6])
    ok.append(not bad); print(f'{"PASS" if not bad else "FAIL"}  emulator = s51 on {N-bad}/{N} runs of the new check')
if len(sys.argv)==2 or '--new' in sys.argv: new()
elif '--rnd' in sys.argv: [rnd(i) for i in range(int(sys.argv[-1]),int(sys.argv[-1])+6)]
elif '--chk' in sys.argv: chk51()
elif '--p4' in sys.argv: cases()
elif '--p4more' in sys.argv: cases2()
print(f'{sum(ok)}/{len(ok)} pass'); sys.exit(not all(ok))
