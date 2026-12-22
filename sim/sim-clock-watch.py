# Simulates the clock-watch patch. usage: python3 -I sim-clock-watch.py IMAGE.bin 54|69   (image WITHOUT it: must fail)
# Starts at the main-loop call 0x027a with the stock callee stubbed to RET, return address 0x027d on the stack (break).
import subprocess, sys, tempfile, re
img, v = sys.argv[1], sys.argv[2]
CALLEE = {'54': 0x4120, '69': 0x3f86}[v]
t = tempfile.mkdtemp(); b = bytearray(open(img, 'rb').read()); b[CALLEE] = 0x22
open(t + '/i.bin', 'wb').write(b); subprocess.run(['objcopy', '-I', 'binary', '-O', 'ihex', t + '/i.bin', t + '/i.ihx'], check=True)
def sim(x2298=0x40, x24bb=0x2f, x2051=0xe0, mask=0x1e, lock=0x5e, frl=0x05, i0a=0, hi=0, lo=0, tries=0, tot=0):
    p = subprocess.Popen(['prlimit', '--cpu=120', 's51', '-t', '8052', '-b', '-c', '-'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    c = [f'file "{t}/i.ihx"', 'fill xram 0 0xffff 0']
    for a, val in ((0x2298, x2298), (0x24bb, x24bb), (0x2051, x2051), (0x514d, mask), (0x0705, lock), (0x5dc6, hi), (0x5dc7, lo), (0x5dc0, tries), (0x5dc5, tot)):
        c.append(f'set mem xram {a:#x} {val:#x}')
    c += [f'set mem iram 0x0a {i0a:#x}', f'set mem iram 0x1f {frl:#x}', 'set mem iram 0x29 0', 'set mem sfr 0xf0 0x5a', 'set mem iram 0x71 0x7d', 'set mem iram 0x72 0x02',
          'set mem sfr 0x81 0x72', 'break 0x027d', 'pc 0x027a', 'run', 'echo RESULT', 'dump xram 0x5dc0 0x5dc7', 'dump iram 0x08 0x0f',
          'dump iram 0x28 0x2f', 'dump sfr 0xf0 0xf0', 'dump sfr 0x81 0x81', 'quit']
    p.stdin.write('\n'.join(c) + '\n'); p.stdin.flush(); out = p.communicate(timeout=60)[0]; res = out.split('RESULT')[-1]
    stop = int(re.findall(r'Stop at 0x([0-9a-f]+)', out)[-1], 16)
    row = lambda a: [int(q, 16) for q in re.search(r'^' + a + r'\s+((?:[0-9a-f]{2} ){8})', res, re.M)[1].split()]
    x, i08, i28 = row('0x5dc0'), row('0x08'), row('0x28')
    sf = {m[1]: int(m[2], 16) for m in re.finditer(r'0x[0-9a-f]{2} (\w+):\s+0b[01]+ 0x([0-9a-f]{2})', res)}
    return dict(stop=stop, tries=x[0], tot=x[5], hi=x[6], lo=x[7], i0a=i08[2], f48=i28[1] & 1, B=sf.get('B'), SP=sf.get('SP'))
ok = []
def rep(g, n, r): ok.append(g); print(f'{"PASS" if g else "FAIL"}  {n:48s} ' + ' '.join(f'{k} {v:02x}' if isinstance(v, int) else f'{k} {v}' for k, v in r.items()))
def case(name, want, **kw):
    r = sim(**kw); g = r['stop'] == 0x027d and r['B'] == 0x5a and r['SP'] == 0x72 and all(r[k] == v for k, v in want.items()); rep(g, name, r)
RESET = dict(tries=0, hi=0, lo=0, i0a=0, f48=0)
case('healthy (clock on): episode reset', RESET, x2298=0xc0, hi=2, lo=0x40, tries=2)
case('stuck, below threshold: count a pass', dict(hi=0, lo=0x41, tries=0, i0a=0, f48=0), lo=0x40)
case('stuck, carry into high byte', dict(hi=1, lo=0x00, i0a=0, f48=0), hi=0, lo=0xff)
case('stuck, threshold, try 1: re-arm + flag 0x48', dict(hi=0, lo=0x00, tries=1, tot=1, i0a=0x10, f48=1), hi=2, lo=0xff)
case('stuck, threshold, try 2: re-arm + flag 0x48', dict(hi=0, lo=0x00, tries=2, tot=2, i0a=0x10, f48=1), hi=2, lo=0xff, tries=1, tot=1)
case('stuck, threshold, try 3: re-arm + flag 0x48', dict(hi=0, lo=0x00, tries=3, tot=3, i0a=0x10, f48=1), hi=2, lo=0xff, tries=2, tot=2)
case('stuck, threshold, 3 tries used: no action', dict(hi=0, tries=3, tot=7, i0a=0, f48=0), hi=2, lo=0xff, tries=3, tot=7)
case('total counter saturates at ff', dict(tries=1, tot=0xff, i0a=0x10, f48=1), hi=2, lo=0xff, tot=0xff)
case('no stream (24bb = 0): reset, no action', RESET, x24bb=0, hi=2, lo=0xff, tries=1)
case('no sink HPD: reset, no action', RESET, x2051=0xc0, hi=2, lo=0xff, tries=1)
case('FRL not locked: reset, no action', RESET, lock=0x00, hi=2, lo=0xff, tries=1)
case('no lane mask: reset, no action', RESET, mask=0, hi=2, lo=0xff, tries=1)
case('TMDS / no FRL rate (0x1f = 0): reset, no action', RESET, frl=0, hi=2, lo=0xff, tries=1)
case('stock evaluation pending: wait, keep counters', dict(hi=2, lo=0xff, tries=1, i0a=5, f48=0), i0a=5, hi=2, lo=0xff, tries=1)
print(f'{sum(ok)}/{len(ok)} pass')
