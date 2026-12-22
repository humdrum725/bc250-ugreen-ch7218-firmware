# Simulates host-restart (code word + main-loop snapshot). usage: python3 -I sim-host-restart.py IMAGE.bin 54|69   (image WITHOUT it: must fail)
# Starts at the main-loop call 0x0270 with the stock callee stubbed to RET, the return address 0x0273 on the stack.
import subprocess, sys, tempfile, re
img, v = sys.argv[1], sys.argv[2]
CALLEE = {'54': 0x1f9f, '69': 0x1dd7}[v]
t = tempfile.mkdtemp(); b = bytearray(open(img, 'rb').read()); b[CALLEE] = 0x22          # stock main-loop callee -> RET
open(t + '/i.bin', 'wb').write(b); subprocess.run(['objcopy', '-I', 'binary', '-O', 'ihex', t + '/i.bin', t + '/i.ihx'], check=True)
def sim(c8, c9):
    p = subprocess.Popen(['prlimit', '--cpu=120', 's51', '-t', '8052', '-b', '-c', '-'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    c = [f'file "{t}/i.ihx"', 'fill xram 0 0xffff 0', f'set mem xram 0x5dc8 {c8:#x}', f'set mem xram 0x5dc9 {c9:#x}',
         'set mem sfr 0xa8 0x87', 'set mem sfr 0x88 0x55', 'set mem sfr 0xd0 0x08',
         'set mem iram 0x71 0x73', 'set mem iram 0x72 0x02', 'set mem sfr 0x81 0x72',   # return address 0x0273
         'break 0x0000', 'break 0x0273', 'pc 0x0270', 'run', 'echo RESULT', 'dump xram 0x5dc8 0x5dc9',
         'dump sfr 0xa8 0xa8', 'dump sfr 0x88 0x88', 'dump sfr 0xd0 0xd0', 'dump sfr 0x81 0x81', 'quit']
    p.stdin.write('\n'.join(c) + '\n'); p.stdin.flush(); out = p.communicate(timeout=60)[0]; res = out.split('RESULT')[-1]
    stop = int(re.findall(r'Stop at 0x([0-9a-f]+)', out)[-1], 16)
    x = {}
    m = re.search(r'0x5dc8\s+([0-9a-f]{2}) ([0-9a-f]{2})', res)
    if m: x['5dc8'], x['5dc9'] = int(m[1], 16), int(m[2], 16)
    for m in re.finditer(r'0x[0-9a-f]{2} (\w+):\s+0b[01]+ 0x([0-9a-f]{2})', res): x[m[1]] = int(m[2], 16)
    return stop, [x.get(k) for k in ('5dc8', '5dc9', 'IE', 'TCON', 'PSW', 'SP')]
ok = []
def rep(g, n, i): ok.append(g); print(f'{"PASS" if g else "FAIL"}  {n:44s} {i}')
for name, c8, c9, restart in (('no code word', 0, 0, False), ('first byte only', 0x52, 0, False), ('second byte only', 0, 0xad, False),
                              ('swapped bytes', 0xad, 0x52, False), ('near miss 0x52/0xac', 0x52, 0xac, False), ('code word 0x52/0xad', 0x52, 0xad, True)):
    stop, v_ = sim(c8, c9)
    x8, x9, ie, tcon, psw, sp = (v_ + [None] * 6)[:6]
    if restart: g = stop == 0x0000 and x8 == 0 and x9 == 0 and ie == 0 and tcon == 0 and psw == 0 and sp == 0x07
    else: g = stop == 0x0273 and x8 == c8 and x9 == c9 and ie == 0x87
    rep(g, name, f'stop {stop:04x} 5dc8 {x8:02x} 5dc9 {x9:02x} IE {ie:02x} TCON {tcon:02x} PSW {psw:02x} SP {sp:02x}')
print(f'{sum(ok)}/{len(ok)} pass')
# ---- snapshot test: IRAM sources -> XRAM 0x5dca-0x5dcf, 0x5dc1; 0x5dc2 counts passes; IRAM unchanged
SRC = {0x09: 0x5dca, 0x25: 0x5dcb, 0x4a: 0x5dcc, 0x1f: 0x5dcd, 0x3f: 0x5dce, 0x51: 0x5dcf, 0x2c: 0x5dc1}
def snap(cnt):
    vals = {a: 0x11 + i * 0x13 for i, a in enumerate(SRC)}
    p = subprocess.Popen(['prlimit', '--cpu=120', 's51', '-t', '8052', '-b', '-c', '-'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    c = [f'file "{t}/i.ihx"', 'fill xram 0 0xffff 0', f'set mem xram 0x5dc2 {cnt:#x}'] + [f'set mem iram {a:#x} {v:#x}' for a, v in vals.items()]
    c += ['set mem iram 0x71 0x73', 'set mem iram 0x72 0x02', 'set mem sfr 0x81 0x72', 'break 0x0273', 'break 0x0000', 'pc 0x0270', 'run',
          'echo RESULT', 'dump xram 0x5dc0 0x5dcf', 'dump iram 0x00 0x5f', 'quit']
    p.stdin.write('\n'.join(c) + '\n'); p.stdin.flush(); out = p.communicate(timeout=60)[0]; res = out.split('RESULT')[-1]
    stop = int(re.findall(r'Stop at 0x([0-9a-f]+)', out)[-1], 16)
    xr = [None] * 16
    for m in re.finditer(r'^0x(5dc[08])\s+((?:[0-9a-f]{2} ){8})', res, re.M):
        base = int(m[1], 16) - 0x5dc0
        for i, q in enumerate(m[2].split()): xr[base + i] = int(q, 16)
    ir = {}
    for m in re.finditer(r'^0x([0-5][08])\s+((?:[0-9a-f]{2} ){8})', res, re.M):
        for i, q in enumerate(m[2].split()): ir[int(m[1], 16) + i] = int(q, 16)
    return stop, vals, xr, ir
for cnt, ecnt in ((0x41, 0x42), (0xff, 0x00)):
    stop, vals, xr, ir = snap(cnt)
    got = {a: xr[x - 0x5dc0] for a, x in SRC.items()}
    g = stop == 0x0273 and all(got[a] == vals[a] for a in SRC) and xr[2] == ecnt and all(ir.get(a) == v for a, v in vals.items())
    rep(g, f'snapshot + pass counter {cnt:02x}->{ecnt:02x}', 'copied ' + ' '.join(f'{a:02x}>{got[a]:02x}' for a in SRC) + f' cnt {xr[2]:02x} iram kept {all(ir.get(a) == v for a, v in vals.items())}')
print(f'{sum(ok)}/{len(ok)} pass (total)')
