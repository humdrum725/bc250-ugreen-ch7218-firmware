# Run each telemetry hook site from its stock address to the instruction after the hook; check the stock work it redoes
# (A, DPTR) and the counter it bumps. Also checks saturation at 0xff. usage: python3 -I sim-link-counters.py IMAGE.bin
import subprocess, sys, tempfile, time, re
img = sys.argv[1]; t = tempfile.mkdtemp()
subprocess.run(['objcopy', '-I', 'binary', '-O', 'ihex', img, t + '/s.ihx'], check=True)
CASES = [  # 54: name, start, stop, counter, preset, expect A, expect DPTR
    ('sink loss 0x1c45', 0x1c45, 0x1c49, 0x5dd4, 0x00, 0x00, 0x5054),
    ('FRL link-up 0x5fac', 0x5fac, 0x5fb1, 0x5dd7, 0x00, 0x10, 0x5079),
    ('stream off 0x25f8', 0x25f8, 0x25fc, 0x5dda, 0x00, 0x00, 0x5054),
    ('retrain entry 0x65e3', 0x65e3, 0x65e7, 0x5dd2, 0x00, 0x00, 0x50c6),
    ('lost-lock poll 0x6614', 0x6614, 0x6618, 0x5dd3, 0x00, 0x00, 0x50c5),
    ('locked poll 0x661e -> 0x1edc', 0x661e, 0x1edc, 0x5dd0, 0x00, None, 0x5dd0),
    ('locked poll holds at 60', 0x661e, 0x1edc, 0x5dd0, 0x3c, None, 0x5dd0),
    ('saturation (retrain at ff)', 0x65e3, 0x65e7, 0x5dd2, 0xff, 0x00, 0x50c6),
    ('saturation (sink loss at fe)', 0x1c45, 0x1c49, 0x5dd4, 0xfe, 0x00, 0x5054),
]
for name, a, stop, ctr, pre, ea, edp in CASES:
    p = subprocess.Popen(['prlimit', '--cpu=120', 's51', '-t', '8052', '-b', '-c', '-'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    cmds = [f'file "{t}/s.ihx"', 'fill xram 0 0xffff 0', f'set mem xram {ctr:#x} {pre}', 'set mem sfr 0x81 0x70',
            'set mem sfr 0xe0 0x5a', 'set mem sfr 0x82 0x34', 'set mem sfr 0x83 0x12', f'break {stop:#x}', f'pc {a:#x}', 'run']
    p.stdin.write('\n'.join(cmds) + '\n'); p.stdin.flush(); time.sleep(0.5)
    p.stdin.write(f'echo RESULT\ndump xram {ctr:#x} {ctr:#x}\ninfo reg\nquit\n'); p.stdin.flush()
    out = p.communicate(timeout=20)[0].split('RESULT')[-1]
    c = int(re.search(r'0x5dd[0-9a-f]\s+([0-9a-f]{2})', out)[1], 16)
    acc = int(re.search(r'ACC= 0x([0-9a-f]{2})', out)[1], 16); dp = int(re.search(r'DPTR= 0x([0-9a-f]{4})', out)[1], 16)
    sp = re.search(r'SP 0x([0-9a-f]{2})', out)[1] 
    want_c = 0x3c if (ctr == 0x5dd0 and pre >= 0x3c) else min(pre + 1, 0xff)
    ok = c == want_c and dp == edp and (ea is None or acc == ea) and sp == ('72' if stop == 0x1edc else '70')
    print(f'{"PASS" if ok else "FAIL"}  {name:30s} counter {pre:02x}->{c:02x} (want {want_c:02x})  A={acc:02x} DPTR={dp:04x} SP={sp}')
