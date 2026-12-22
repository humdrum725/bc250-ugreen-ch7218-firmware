# Simulates stream-retry. usage: python3 -I sim-stream-retry.py IMAGE.bin 54|69   (image WITHOUT it: must fail)
# Handler cases start at the wait check (54 0x257f / 69 0x2423); dispatcher cases start at the stock event dispatch
# (54 0x39f2 / 69 0x3858: clr a, xch a,0x2c, mov 0x25,a, lcall dispatcher). Return address 0x0273 on the stack (break).
# Break at the handler body (54 0x2586 / 69 0x242a) = the event is processed now.
import subprocess, sys, tempfile, re
img, v = sys.argv[1], sys.argv[2]
CHK, BODY, DISP = {'54': (0x257f, 0x2586, 0x39f2), '69': (0x2423, 0x242a, 0x3858)}[v]
t = tempfile.mkdtemp(); subprocess.run(['objcopy', '-I', 'binary', '-O', 'ihex', img, t + '/i.ihx'], check=True)
def sim(pc, w4b, e2c, cnt, mark=0):
    p = subprocess.Popen(['prlimit', '--cpu=120', 's51', '-t', '8052', '-b', '-c', '-'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    c = [f'file "{t}/i.ihx"', 'fill xram 0 0xffff 0', f'set mem xram 0x5dc3 {cnt:#x}', f'set mem xram 0x5dc4 {mark:#x}', f'set mem iram 0x4b {w4b:#x}',
         f'set mem iram 0x2c {e2c:#x}', 'set mem iram 0x25 0', 'set mem iram 0x71 0x73', 'set mem iram 0x72 0x02',
         'set mem sfr 0x81 0x72', 'break 0x0273', f'break {BODY:#x}', f'pc {pc:#x}', 'run', 'echo RESULT',
         'dump xram 0x5dc0 0x5dc7', 'dump iram 0x28 0x2f', 'dump iram 0x48 0x4f', 'quit']
    p.stdin.write('\n'.join(c) + '\n'); p.stdin.flush(); out = p.communicate(timeout=60)[0]; res = out.split('RESULT')[-1]
    stop = int(re.findall(r'Stop at 0x([0-9a-f]+)', out)[-1], 16)
    row = lambda a: [int(q, 16) for q in re.search(r'^' + a + r'\s+((?:[0-9a-f]{2} ){8})', res, re.M)[1].split()]
    x, i28, i48 = row('0x5dc0'), row('0x28'), row('0x48')
    return stop, x[3], i28[4], i48[3], x[4]    # stop, 0x5dc3, IRAM 0x2c, IRAM 0x4b, 0x5dc4
ok = []
def rep(g, n, i): ok.append(g); print(f'{"PASS" if g else "FAIL"}  {n:50s} {i}')
H = 'handler'; D = 'dispatcher'
cases = [  # name, start, 0x4b, 0x2c, counter, mark -> want stop, 0x2c, counter, mark
    ('handler, no wait, nothing put back: process', CHK, 0, 0x00, 0, 0, BODY, 0x00, 0, 0),
    ('handler, wait 3: put back + mark, no count yet', CHK, 3, 0x00, 0, 0, 0x0273, 0x08, 0, 1),
    ('handler, wait 1, other events pending kept', CHK, 1, 0x41, 5, 0, 0x0273, 0x49, 5, 1),
    ('handler, wait over, marked: process + count 1', CHK, 0, 0x00, 5, 1, BODY, 0x00, 6, 0),
    ('handler, counter saturates at ff', CHK, 0, 0x00, 0xff, 1, BODY, 0x00, 0xff, 0),
    ('dispatcher, stream event during wait -> kept', DISP, 2, 0x08, 0, 0, 0x0273, 0x08, 0, 1),
    ('dispatcher, plain event after wait -> no count', DISP, 0, 0x08, 1, 0, BODY, 0x00, 1, 0),
    ('dispatcher, other event only, wait 2 -> untouched', DISP, 2, 0x40, 0, 0, 0x0273, 0x00, 0, 0),
]
for name, pc, w, e, cn, mk, wstop, we, wc, wm in cases:
    stop, cnt, e2c, w4b, m = sim(pc, w, e, cn, mk)
    rep(stop == wstop and e2c == we and cnt == wc and m == wm and w4b == w, name,
        f'stop {stop:04x} 0x2c {e2c:02x} 5dc3 {cnt:02x} 5dc4 {m:02x} (want {wstop:04x} {we:02x} {wc:02x} {wm:02x})')
# full cycle through the dispatcher: wait 3 -> 2 -> 1 (event put back each pass) -> 0 (processed): exactly one count
c, m, e = 0, 0, 0x08
seq = []
for w in (3, 2, 1, 0):
    stop, c, e, _, m = sim(DISP, w, e, c, m); seq.append(f'{w}:{stop:04x}/{c}')
rep(stop == BODY and c == 1 and m == 0 and e == 0, 'cycle: 3 passes put back, then processed = 1 event', ' '.join(seq))
print(f'{sum(ok)}/{len(ok)} pass')
