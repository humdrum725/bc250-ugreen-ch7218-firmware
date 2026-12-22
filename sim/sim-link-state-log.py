# Simulates link-state-log. usage: python3 -I sim-link-state-log.py IMAGE.bin 54|69 (an image without it must fail)
# Runs from the call site with a break at the sink link function: the state bytes must be copied, the call counter must
# count (and wrap), IRAM/50c5 must be unchanged, and the stack must hold the caller's return address (call + 3).
import subprocess, sys, tempfile, re
img, v = sys.argv[1], sys.argv[2]
A = {'54': dict(call=0x1e4a, fn=0x1b79), '69': dict(call=0x1c82, fn=0x199d)}[v]
t = tempfile.mkdtemp(); b = bytearray(open(img, 'rb').read())
open(t + '/i.bin', 'wb').write(b); subprocess.run(['objcopy', '-I', 'binary', '-O', 'ihex', t + '/i.bin', t + '/i.ihx'], check=True)
def sim(setup):
    p = subprocess.Popen(['prlimit', '--cpu=120', 's51', '-t', '8052', '-b', '-c', '-'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    c = [f'file "{t}/i.ihx"', 'fill xram 0 0xffff 0'] + setup + [f'break {A["fn"]:#x}', 'set mem sfr 0x81 0x60', f'pc {A["call"]:#x}', 'run',
         'echo RESULT', 'dump xram 0x50c5 0x50c5', 'dump xram 0x5df0 0x5dff', 'dump iram 0x20 0x2f', 'dump iram 0x48 0x4f', 'dump iram 0x18 0x1f',
         'dump iram 0x60 0x63', 'info reg', 'quit']
    p.stdin.write('\n'.join(c) + '\n'); p.stdin.flush(); out = p.communicate(timeout=60)[0]; res = out.split('RESULT')[-1]
    st = re.findall(r'Stop at 0x([0-9a-f]+)', out); stop = int(st[-1], 16) if st else -1
    x, i = {}, {}
    for m in re.finditer(r'^\s*0x([0-9a-f]{2,4})((?:\s+[0-9a-f]{2})+)', res, re.M):
        a = int(m[1], 16); d = x if len(m[1]) == 4 else i
        for k, bb in enumerate(m[2].split()[:16]): d[a + k] = int(bb, 16)
    sp = re.search(r'SP\s*=?\s*0x([0-9a-f]{2})', res)
    return stop, x, i, int(sp[1], 16) if sp else None
ok = []
def rep(g, n, s): ok.append(g); print(f'{"PASS" if g else "FAIL"}  {n:46s} {s}')
for name, s4a, s1f, s27, s25, c5, pre in (
        ('idle after give-up (4a 0, rate 2c, 50c5 6)', 0x00, 0x2c, 0x00, 0x02, 0x06, 0x00),
        ('training (4a 0c, rate 2c, 50c5 2)', 0x0c, 0x2c, 0x00, 0x02, 0x02, 0x10),
        ('skip bit 0x3f set (27 = 80), rate 0', 0x00, 0x00, 0x80, 0x02, 0x00, 0x41),
        ('call counter wraps ff -> 00', 0x09, 0x1e, 0x5a, 0xa3, 0x01, 0xff)):
    stop, x, i, sp = sim([f'set mem iram 0x4a {s4a:#x}', f'set mem iram 0x1f {s1f:#x}', f'set mem iram 0x27 {s27:#x}',
                          f'set mem iram 0x25 {s25:#x}', f'set mem xram 0x50c5 {c5:#x}', f'set mem xram 0x5dfd {pre:#x}'])
    ra = A['call'] + 3
    g = (stop == A['fn'] and x.get(0x5df9) == s4a and x.get(0x5dfa) == s1f and x.get(0x5dfb) == s27 and x.get(0x5dfc) == c5
         and x.get(0x5dfd) == (pre + 1) & 0xff and x.get(0x5dfe) == s25 and i.get(0x4a) == s4a and i.get(0x1f) == s1f
         and i.get(0x27) == s27 and i.get(0x25) == s25 and x.get(0x50c5) == c5 and sp == 0x62
         and i.get(0x61) == ra & 0xff and i.get(0x62) == ra >> 8 and all(x.get(a, 0) == 0 for a in range(0x5df0, 0x5df9)))
    rep(g, name, f'stop {stop:04x} 5df9.. {" ".join(f"{x.get(a, -1):02x}" for a in range(0x5df9, 0x5dff))} SP {sp} ret {i.get(0x62, 0):02x}{i.get(0x61, 0):02x}')
print('all pass' if all(ok) else f'{ok.count(False)} FAIL')
