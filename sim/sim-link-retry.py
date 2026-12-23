# link-retry: calls the slow main-loop slot (0x0293, every ~0.25 s on the adapter) again and again in different link states and
# notes when the stock training entry is reached. usage: python3 -I sim-link-retry.py IMAGE.bin 54|69   (image without it: fails)
import re, subprocess, sys, tempfile
TRAIN = {'54': 0x65e3, '69': 0x6637}[sys.argv[2]]
t = tempfile.mkdtemp(); b = bytearray(open(sys.argv[1], 'rb').read())
b[TRAIN] = 0x22                                             # training entry: just return (reaching it is what counts)
open(t + '/s.bin', 'wb').write(b); subprocess.run(['objcopy', '-I', 'binary', '-O', 'ihex', t + '/s.bin', t + '/s.ihx'], check=True)
DEAD = {'x2051': 0xf0, 'x241b': 0xef, 'x2409': 0xc3, 'x50c5': 6, 'i1f': 3, 'i4a': 0, 'i27': 0}
def cmds(st):
    return [f'set mem {"xram" if k[0] == "x" else "iram"} 0x{k[1:]} {v:#x}' for k, v in st.items()]
def run(script, start=None):
    """script = [(calls, {changes})...]; returns ([call numbers that trained], 0x5dd1, 0x5ddb, 0x5ddc, SP)"""
    c = [f'file "{t}/s.ihx"', 'fill xram 0 0xffff 0', 'fill iram 0 0xff 0', f'break {TRAIN:#x}', 'break 0x0296'] + cmds({**DEAD, **(start or {})})
    n = 0; rounds = {**DEAD, **(start or {})}['x50c5']     # every try fails again: 6 rounds, back to 'gave up'
    for calls, ch in script:
        c += cmds(ch)
        for _ in range(calls):
            n += 1; c += [f'set mem xram 0x50c5 {rounds}', 'set mem sfr 0x81 0x71', 'pc 0x0293', 'run']
    c += ['echo RESULT', 'dump xram 0x50c5 0x50c5', 'dump xram 0x5dd1 0x5dd1', 'dump xram 0x5ddb 0x5ddc', 'info reg', 'quit']
    p = subprocess.run(['prlimit', '--cpu=120', 's51', '-t', '8052', '-b', '-c', '-'], input='\n'.join(c) + '\n', capture_output=True, text=True, timeout=120)
    out = p.stdout + p.stderr; hits = []; n = 0
    for m in re.finditer(r'Stop at 0x([0-9a-f]+)', out):     # every call ends in exactly one stop
        n += 1
        if int(m[1], 16) == TRAIN: hits.append(n)
    assert n == sum(k for k, _ in script), f'{n} stops'
    r = out.split('RESULT')[-1]; g = lambda p_: [int(x, 16) for x in re.search(p_, r, re.M)[1].split()]
    return hits, g(r'^0x5dd1\s+((?:[0-9a-f]{2} ?)+)')[0], *g(r'^0x5ddb\s+([0-9a-f]{2} [0-9a-f]{2})'), g(r'^0x50c5\s+((?:[0-9a-f]{2} ?)+)')[0]
res = []
def check(name, got, want):
    res.append(got == want); print(f'{"PASS" if got == want else "FAIL"}  {name:58s} {got}' + ('' if got == want else f'  want {want}'))
check('gave up: tries at 5, 10, 20 s, then every 60 s (ticks)', run([(21 + 41 + 81 + 241 + 241, {})])[0], [21, 62, 143, 384, 625])
check('  and they are counted', run([(62, {})])[1], 2)
for name, st in (('link good', {'i27': 8}), ('training running', {'i4a': 9}), ('only 5 rounds so far', {'x50c5': 5}), ('no FRL wanted (TMDS / stream off)', {'i1f': 0}),
                 ('sink unplugged', {'x2051': 0xc0}), ('sink not ready', {'x241b': 0x4f})):
    check('never: ' + name, run([(90, {})], st)[0], [])
check('pulse 0.5 s: train 1 s after the sink is back', run([(5, {}), (2, {'x2409': 0xc0}), (8, {'x2409': 0xc3})])[0], [12])
check('pulse during the 60 s pause: does not wait for it', run([(150, {}), (2, {'x2409': 0xc0}), (8, {'x2409': 0xc3})])[0], [21, 62, 143, 157])
check('pulse, sink ready only 2 s later: waits for ready', run([(5, {}), (2, {'x2409': 0xc0}), (8, {'x2409': 0xc3, 'x241b': 0x4f}), (8, {'x241b': 0xef})])[0], [20])
check('other bits of 0x2409 (c3/43 toggling) are not a pulse', run([(6, {'x2409': 0x43 if i % 2 else 0xc3}) for i in range(3)])[0], [])
check('link comes back: everything reset', run([(150, {}), (1, {'i27': 8})])[2:4], (0, 0))
check('  next time it starts at 5 s again', run([(150, {}), (1, {'i27': 8}), (22, {'i27': 0})])[0], [21, 62, 143, 172])
check('counter saturates', run([(21, {})], {'x5dd1': 0xff})[1], 0xff)
check('new training starts from round 0', run([(21, {})])[4], 0)
print(f'{sum(res)}/{len(res)} pass'); sys.exit(sum(res) != len(res))
