# Simulates rs-error-log. usage: python3 -I sim-rs-error-log.py IMAGE.bin 54|69 (an image without it must fail)
import subprocess, sys, tempfile, re
img, v = sys.argv[1], sys.argv[2]
A = {'54': dict(hk=0x1eed, ret=0x1ef0, rd3=0x67e0), '69': dict(hk=0x1d25, ret=0x1d28, rd3=0x6855)}[v]
t = tempfile.mkdtemp(); b = bytearray(open(img, 'rb').read()); b[0x0153] = 0x22
# rd3 stub: 0x0705/0x0706 <- XRAM 0x5dfd/0x5dfe, R7 <- 0x5dff (error), count calls in 0x5dfc
s = bytes.fromhex('905dfde0900705f0905dfee0900706f0905dffe0ff905dfce004f022')
b[A['rd3']:A['rd3'] + len(s)] = s
open(t + '/i.bin', 'wb').write(b); subprocess.run(['objcopy', '-I', 'binary', '-O', 'ihex', t + '/i.bin', t + '/i.ihx'], check=True)
def sim(setup):
    p = subprocess.Popen(['prlimit', '--cpu=120', 's51', '-t', '8052', '-b', '-c', '-'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    c = [f'file "{t}/i.ihx"', 'fill xram 0 0xffff 0'] + setup + [f'break {A["ret"]:#x}', 'set mem iram 0x71 0x34', 'set mem iram 0x72 0x12',
         'set mem sfr 0x81 0x72', f'pc {A["hk"]:#x}', 'run', 'echo RESULT', 'dump xram 0x0705 0x0706', 'dump xram 0x5df0 0x5dff', 'info reg', 'quit']
    p.stdin.write('\n'.join(c) + '\n'); p.stdin.flush(); out = p.communicate(timeout=60)[0]; res = out.split('RESULT')[-1]
    stop = int(re.findall(r'Stop at 0x([0-9a-f]+)', out)[-1], 16) if re.findall(r'Stop at 0x([0-9a-f]+)', out) else -1
    x = {}
    for m in re.finditer(r'0x([0-9a-f]{4})((?:\s+[0-9a-f]{2})+)', res):
        for i, bb in enumerate(m[2].split()): x[int(m[1], 16) + i] = int(bb, 16)
    acc = re.search(r'ACC=\s*0x([0-9a-f]{2})', res); dptr = re.search(r'DPTR=\s*0x([0-9a-f]{4})', res)
    sp = re.search(r'SP=\s*0x([0-9a-f]{2})', res) or re.search(r'SP\s*=?\s*0x([0-9a-f]{2})', res)
    return stop, x, int(acc[1], 16) if acc else None, int(dptr[1], 16) if dptr else None
ok = []
def rep(g, n, i): ok.append(g); print(f'{"PASS" if g else "FAIL"}  {n:44s} {i}')
for name, u0, rc, err, pre5, e5, e6, e7, e8, ecalls in (
        ('Update_0 01 (no RSED): untouched', 0x01, (0x12, 0x80), 0, 0, 0, 0, 0, 0, 0),
        ('Update_0 41: count + RS count read', 0x41, (0x12, 0x80), 0, 0, 1, 0x12, 0x80, 0, 1),
        ('Update_0 43 (RSED+CED): same, CED kept', 0x43, (0x34, 0x81), 0, 0, 1, 0x34, 0x81, 0, 1),
        ('RSED, read error: error count', 0x41, (0x12, 0x80), 1, 0, 1, 0, 0, 1, 1),
        ('RSED, counter saturates at ff', 0x41, (0x01, 0x80), 0, 0xff, 0xff, 0x01, 0x80, 0, 1)):
    stop, x, acc, dptr = sim([f'set mem xram 0x5df1 {u0:#x}', f'set mem xram 0x0705 {u0:#x}', f'set mem xram 0x5dfd {rc[0]:#x}',
                              f'set mem xram 0x5dfe {rc[1]:#x}', f'set mem xram 0x5dff {err}', f'set mem xram 0x5df5 {pre5:#x}'])
    g = (stop == A['ret'] and x[0x0705] == u0 and dptr in (0x0705, None) and x[0x5df5] == e5 and x[0x5df6] == e6 and x[0x5df7] == e7
         and x[0x5df8] == e8 and x[0x5dfc] == ecalls)
    rep(g, name, f'stop {stop:04x} 0705 {x[0x0705]:02x} n {x[0x5df5]} rs {x[0x5df6]:02x}{x[0x5df7]:02x} err {x[0x5df8]} calls {x[0x5dfc]} DPTR {dptr}')
print('all pass' if all(ok) else f'{ok.count(False)} FAIL')
