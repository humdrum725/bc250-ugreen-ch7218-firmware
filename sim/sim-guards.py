# Simulates retrain-guard, watchdog-recheck (+ its read wrapper), the keep-alive check and dsc-pps-wait. usage:
# python3 -I sim-guards.py IMAGE.bin 69|54 [stock]   ('stock' = image without these patches: the patched cases must FAIL)
import subprocess, sys, tempfile, re
img, v = sys.argv[1], sys.argv[2]
A = {'69': dict(rd1=0x685b, rd3=0x6855, rgin=0x1a5b, rgrt=0x1a5e, rgok=0x1a6d, wrin=0x6672, wrok=0x668c, wrlost=0x6676,
               rdin=0x665e, cd=0x263c, cdst=0x2642, cdsk=0x264b, wd=0x665a, wait=0x5163),
     '54': dict(rd1=0x67e6, rd3=0x67e0, rgin=0x1c37, rgrt=0x1c3a, rgok=0x1c42, wrin=0x6610, wrok=0x661e, wrlost=0x6614,
               rdin=0x6603, cd=0x27b1, cdst=0x27b7, cdsk=0x27c0, wd=0x65ff, wait=0x5307)}[v]
t = tempfile.mkdtemp()
def image(kind):
    b = bytearray(open(img, 'rb').read()); b[0x0153] = 0x22
    if kind == 'rg':   # 1-byte read: R7 = XRAM 0x5dfe, then 0x5dfe = 0x5dff
        s = bytes.fromhex('905dfee0ff905dffe0905dfef022'); b[A['rd1']:A['rd1'] + len(s)] = s
    if kind == 'wr':   # 3-byte read: 0x0705 = XRAM 0x5dff, R7 = XRAM 0x5dfd (error flag)
        s = bytes.fromhex('905dffe0900705f0905dfde0ff22'); b[A['rd3']:A['rd3'] + len(s)] = s
    if kind == 'ka':   # watchdog stub: count calls in 0x5dfc
        s = bytes.fromhex('905dfce004f022'); b[A['wd']:A['wd'] + len(s)] = s
    p = f'{t}/{kind}'; open(p + '.bin', 'wb').write(b)
    subprocess.run(['objcopy', '-I', 'binary', '-O', 'ihex', p + '.bin', p + '.ihx'], check=True); return p + '.ihx'
IMG = {k: image(k) for k in ('rg', 'wr', 'ka', 'pps')}
def sim(kind, setup, brk, pc, dump='0x5de0 0x5dff', runs=1):
    p = subprocess.Popen(['prlimit', '--cpu=120', 's51', '-t', '8052', '-b', '-c', '-'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    c = [f'file "{IMG[kind]}"', 'fill xram 0 0xffff 0'] + setup + [f'break {b:#x}' for b in brk]
    for i in range(runs):
        c += ['set mem iram 0x71 0x34', 'set mem iram 0x72 0x12', 'set mem sfr 0x81 0x72', f'pc {pc:#x}', 'run']
    c += ['echo RESULT', f'dump xram {dump}', 'dump iram 0x4b 0x4b', 'dump xram 0x24a9 0x24a9', 'info reg', 'quit']
    p.stdin.write('\n'.join(c) + '\n'); p.stdin.flush(); out = p.communicate(timeout=60)[0]; res = out.split('RESULT')[-1]
    stop = int(re.findall(r'Stop at 0x([0-9a-f]+)', out)[-1], 16); sp = int(re.search(r'SP 0x([0-9a-f]{2})', res)[1], 16)
    x = {}
    for m in re.finditer(r'0x([0-9a-f]{4})((?:\s+[0-9a-f]{2})+)', res):
        base = int(m[1], 16)
        for i, bb in enumerate(m[2].split()): x[base + i] = int(bb, 16)
    i4b = int(re.search(r'0x4b\s+([0-9a-f]{2})', res)[1], 16)
    regs = [int(q, 16) for q in re.search(r'R0 R1 R2 R3 R4 R5 R6 R7\s+((?:[0-9a-f]{2}\s+){8})', res)[1].split()]
    return stop, sp, x, i4b, regs
ok = []
def rep(good, name, info): ok.append(good); print(f'{"PASS" if good else "FAIL"}  {name:50s} {info}')
R = 0x1234
def rg(name, upd0, s1, s2, mask, estop, e3, e8):
    stop, sp, x, *_ = sim('rg', [f'set mem xram 0x5dfe {s1:#x}', f'set mem xram 0x5dff {s2:#x}', f'set mem xram 0x514d {mask:#x}',
        f'set mem sfr 0xe0 {upd0:#x}'], [A['rgrt'], A['rgok'], R], A['rgin'])
    esp = 0x70 if estop == R else 0x72
    rep(stop == estop and sp == esp and x[0x5de3] == e3 and x[0x5de8] == e8, 'rg ' + name, f'stop {stop:04x} SP {sp:02x} 5de3 {x[0x5de3]} 5de8 {x[0x5de8]}')
rg('FRL_start set -> stock ok', 0x10, 0x5e, 0x5e, 0x1e, A['rgok'], 0, 0)
rg('locked -> skip, 5de3', 0, 0x5e, 0x5e, 0x1e, R, 1, 0)
rg('lost 10 -> retrain', 0, 0x10, 0x10, 0x1e, A['rgrt'], 0, 0)
rg('lane lost 1c -> retrain', 0, 0x1c, 0x1c, 0x1e, A['rgrt'], 0, 0)
rg('0 then locked -> skip', 0, 0x00, 0x5e, 0x1e, R, 1, 0)
rg('0 twice -> retrain, 5de8', 0, 0x00, 0x00, 0x1e, A['rgrt'], 0, 1)
rg('3-lane mask 0e -> skip', 0, 0x0e, 0x0e, 0x0e, R, 1, 0)
rg('mask 0 -> retrain', 0, 0x5e, 0x5e, 0x00, A['rgrt'], 0, 0)
def regset(st, mask):
    return ([f'set mem sfr 0xe0 {mask:#x}', f'set mem iram 0x05 {mask:#x}', f'set mem iram 0x06 {st:#x}', 'set mem iram 0x07 0x55'] if v == '69'
            else [f'set mem sfr 0xe0 {mask:#x}', f'set mem iram 0x06 {mask:#x}', f'set mem iram 0x07 {st:#x}', 'set mem iram 0x05 0x55'])
def wr(name, st, err1, st2, err2, cnt6, estop, e4, e9, estat):
    stop, sp, x, i4b, regs = sim('wr', regset(st, 0x1e) + ['set mem xram 0x514d 0x1e', f'set mem xram 0x0705 {st:#x}', f'set mem xram 0x5dea {err1:#x}',
        f'set mem xram 0x5dff {st2:#x}', f'set mem xram 0x5dfd {err2:#x}', f'set mem xram 0x50c6 {cnt6:#x}'], [A['wrok'], A['wrlost']], A['wrin'])
    rok = True
    if estop == A['wrlost']: rok = (regs[6] == estat and regs[7] == (cnt6 & 7)) if v == '69' else regs[7] == estat
    rep(stop == estop and sp == 0x72 and x[0x5de4] == e4 and x[0x5de9] == e9 and rok, 'wr ' + name,
        f'stop {stop:04x} 5de4 {x[0x5de4]} 5de9 {x[0x5de9]} R6 {regs[6]:02x} R7 {regs[7]:02x}')
L, K = A['wrlost'], A['wrok']
wr('locked, clean read -> locked poll', 0x5e, 0, 0x5e, 0, 0x81, K, 0, 0, 0)
wr('lost, recheck locked -> locked, 5de4', 0x10, 0, 0x5e, 0, 0x81, K, 1, 0, 0)
wr('lost twice -> lost path, 5de9', 0x10, 0, 0x10, 0, 0x83, L, 0, 1, 0x10)
wr('stale 5e + read error, recheck error -> lost', 0x5e, 1, 0x5e, 1, 0x82, L, 0, 1, 0x5e)
wr('stale 5e + read error, recheck clean locked -> locked', 0x5e, 1, 0x5e, 0, 0x82, K, 1, 0, 0)
wr('lost, recheck read error -> lost', 0x10, 0, 0x5e, 1, 0x80, L, 0, 1, 0x5e)
def rd(name, err, e_a, e_b, b0):
    stop, sp, x, *_ = sim('wr', [f'set mem xram 0x5dfd {err:#x}', 'set mem xram 0x5dff 0x5e', f'set mem xram 0x5deb {b0:#x}'], [R], A['rdin'])
    rep(stop == R and sp == 0x70 and x[0x5dea] == e_a and x[0x5deb] == e_b, 'rd ' + name, f'stop {stop:04x} 5dea {x[0x5dea]} 5deb {x[0x5deb]}')
# rd: entered at the stock LCALL site (it calls the wrapper), returns to the caller's next instruction -> need break there
A['rdret'] = A['rdin'] + 3
def rd2(name, err, e_a, e_b, b0):
    stop, sp, x, *_ = sim('wr', [f'set mem xram 0x5dfd {err:#x}', 'set mem xram 0x5dff 0x5e', f'set mem xram 0x5deb {b0:#x}'], [A['rdret']], A['rdin'])
    rep(stop == A['rdret'] and sp == 0x72 and x[0x5dea] == e_a and x[0x5deb] == e_b, 'rd ' + name, f'stop {stop:04x} 5dea {x[0x5dea]} 5deb {x[0x5deb]}')
rd2('clean read -> flag 0', 0, 0, 0, 0)
rd2('error -> flag 1, count', 1, 1, 1, 0)
rd2('error count saturates', 1, 1, 0xff, 0xff)
def ka(name, wd, tick, ec, etick, e7, ecalls):
    stop, sp, x, *_ = sim('ka', [f'set mem xram 0x5079 {wd:#x}', f'set mem xram 0x5de6 {tick:#x}'], [A['cdst'], A['cdsk']], A['cd'])
    rep(stop == ec and x[0x5de6] == etick and x[0x5de7] == e7 and x[0x5dfc] == ecalls, 'ka ' + name,
        f'stop {stop:04x} 5de6 {x[0x5de6]} 5de7 {x[0x5de7]} calls {x[0x5dfc]}')
ka('window running -> stock check', 0x05, 0, A['cdst'], 0, 0, 0)
ka('window over, tick 3 -> skip', 0x00, 3, A['cdsk'], 4, 0, 0)
ka('window over, tick 7 -> one check', 0x00, 7, A['cdsk'], 0, 1, 1)
def pps(name, ver, bpc, ticks, e4b, e5, released):
    stop, sp, x, i4b, _ = sim('pps', [f'set mem xram 0x2180 {ver:#x}', f'set mem xram 0x2183 {bpc:#x}', 'set mem iram 0x4b 4'], [R], A['wait'], runs=ticks)
    rel = bool(x[0x24a9] & 0x08)
    rep(i4b == e4b and x[0x5de5] == e5 and rel == released, 'pps ' + name, f'0x4b {i4b} 5de5 {x[0x5de5]} released {rel}')
pps('valid-looking PPS, 1 tick -> still waiting', 0x11, 0x80, 1, 3, 1, False)
pps('valid-looking PPS, 4 ticks -> released', 0x11, 0x80, 4, 0, 4, True)
pps('no PPS, 4 ticks -> released (stock timeout)', 0x00, 0x00, 4, 0, 0, True)
print('all pass' if all(ok) else f'{ok.count(False)} FAIL')
