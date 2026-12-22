# Clock request during a "receiver ready" blip (the cause of the stuck HDMI clock after a live DSC off -> on change).
# Runs real passes of the main loop (0x022e .. 0x0273) with: a link event pending, the clock request flag 0x48 set, the HDMI
# clock off, FRL link up, 0x241b bit 7 low. Hardware waits (0x0153) and SCDC access are stubbed.
# Good = the pass reaches the clock programming (54: 0x27ca). Bad = the request is gone and the clock stays off.
# usage: python3 -I sim-clock-request.py IMAGE.bin [54|69]      release 07.00.01 must FAIL, stock must pass
import re, subprocess, sys, tempfile
PROG, CHK, W, SC, RD = {'54': (0x27ca, 0x1b89, 0x67f8, 0x67e0, 0x67e6),
                        '69': (0x265b, 0x19ad, 0x686d, 0x6855, 0x685b)}[(sys.argv[2:] or ['54'])[0]]
t = tempfile.mkdtemp(); b = bytearray(open(sys.argv[1], 'rb').read())
deb = b[CHK] == 0x02                                        # has sink-debounce
d = int.from_bytes(b[CHK + 1:CHK + 3], 'big') + 7; e = d - 7; req = deb and 0x48 in (b[d + 1], b[e + 1]) and 0x30 in (b[d], b[e])   # ... that looks at the request first
b[0x0153] = 0x22; b[SC] = b[W] = 0x22; b[RD:RD + 3] = bytes((0x7f, 0x10, 0x22))   # RET / MOV R7,#0x10; RET
open(t + '/s.bin', 'wb').write(b)
subprocess.run(['objcopy', '-I', 'binary', '-O', 'ihex', t + '/s.bin', t + '/s.ihx'], check=True)
def run(name, ready, delays, pend, clk, want_prog, want_keep, event=2):
    if req and pend and not clk & 0x80: delays = None              # must not wait at all
    c = [f'file "{t}/s.ihx"', 'fill xram 0 0xffff 0', 'fill iram 0 0xff 0', 'set mem sfr 0x81 0x71',
         f'set mem xram 0x241b {ready:#x}', 'set mem xram 0x2051 0xe0', f'set mem xram 0x2298 {clk:#x}',
         'set mem xram 0x24bb 0x0b', 'set mem xram 0x514d 0x1e', 'set mem xram 0x0705 0x5e', 'set mem xram 0x2667 1',
         f'set mem iram 0x09 {event}', 'set mem iram 0x20 0x02', f'set mem iram 0x29 {pend}', 'set mem iram 0x1f 3',
         f'break {PROG:#x}', 'break 0x0273']
    if deb and delays is not None:                             # the blip ends during the delays-th wait step
        c += ['break 0x0153', 'pc 0x022e'] + ['run'] * delays + ['set mem xram 0x241b 0xe7', 'delete 3', 'run']
    else:
        c += ['pc 0x022e', 'run']
    c += ['echo RESULT', 'dump xram 0x5dff 0x5dff', 'dump iram 0x29 0x29', 'dump xram 0x504e 0x504f', 'info reg', 'quit']
    p = subprocess.run(['prlimit', '--cpu=120', 's51', '-t', '8052', '-b', '-c', '-'], input='\n'.join(c) + '\n', capture_output=True, text=True, timeout=60)
    out = p.stdout + p.stderr; res = out.split('RESULT')[-1]
    stop = int(re.findall(r'Stop at 0x([0-9a-f]+)', out)[-1], 16)
    keep = int(re.search(r'0x5dff\s+([0-9a-f]{2})', res)[1], 16); flag = int(re.search(r'^0x29\s+([0-9a-f]{2})', res, re.M)[1], 16) & 1
    poll, tear = (int(x, 16) for x in re.search(r'0x504e\s+([0-9a-f]{2}) ([0-9a-f]{2})', res).groups())
    sp = int(re.search(r'SP 0x([0-9a-f]{2})', res)[1], 16)
    prog = stop == PROG
    ok = prog == want_prog and keep == (want_keep if req else 0) and (prog or sp == 0x71)
    print(f'{"PASS" if ok else "FAIL"}  {name:52s} clock {"programmed" if prog else "NOT programmed"}; flag {flag} 5dff {keep} polls {poll} teardowns {tear}')
    return ok
r = [run('no event: request goes through', 0xe7, None, 1, 0x40, True, 0, event=0),
     run('blip ends after 2 steps, request pending', 0x63, 2, 1, 0x40, True, 1),
     run('blip ends after 9 steps, request pending', 0x63, 9, 1, 0x40, True, 1),
     run('sink really gone, request pending', 0x63, None, 1, 0x40, True, 1),
     run('blip, clock on, request pending (mode change)', 0x63, 3, 1, 0xc0, True, 0),
     run('blip, nothing requested, clock on (normal picture)', 0x63, 3, 0, 0xc0, False, 0),
     run('blip, nothing requested, clock off', 0x63, 3, 0, 0x40, False, 0)]
print(f'{sum(r)}/{len(r)} pass')
