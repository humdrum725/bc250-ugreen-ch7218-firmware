# sink-debounce: 0x0153 (hardware-timer delay) stubbed to RET. Cases: ready, real loss (stays low), blip (goes high
# after the 3rd delay). usage: python3 -I sim-sink-debounce.py IMAGE.bin
import subprocess, sys, tempfile, time, re
img = sys.argv[1]; t = tempfile.mkdtemp()
b = bytearray(open(img, 'rb').read()); b[0x0153] = 0x22; open(t + '/s.bin', 'wb').write(b)
subprocess.run(['objcopy', '-I', 'binary', '-O', 'ihex', t + '/s.bin', t + '/s.ihx'], check=True)
def run(name, v241b, blip_after, estop, exp):
    p = subprocess.Popen(['prlimit', '--cpu=120', 's51', '-t', '8052', '-b', '-c', '-'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    c = [f'file "{t}/s.ihx"', 'fill xram 0 0xffff 0', f'set mem xram 0x241b {v241b:#x}', 'set mem sfr 0x81 0x70', 'set mem iram 0x29 0',   # no clock request pending
        
         'break 0x1b93', 'break 0x1c45']
    if blip_after:
        c += ['break 0x0153'] + ['pc 0x1b89', 'run'] + ['run'] * (blip_after - 1) + ['set mem xram 0x241b 0xef', 'delete 3', 'run']
    else:
        c += ['pc 0x1b89', 'run']
    p.stdin.write('\n'.join(c) + '\necho RESULT\ndump xram 0x5de0 0x5de2\ninfo reg\nquit\n'); p.stdin.flush()
    out = p.communicate(timeout=30)[0]; res = out.split('RESULT')[-1]
    stop = int(re.findall(r'Stop at 0x([0-9a-f]+)', out)[-1], 16); sp = int(re.search(r'SP 0x([0-9a-f]{2})', res)[1], 16)
    m = re.search(r'0x5de0\s+([0-9a-f]{2})\s+([0-9a-f]{2})\s+([0-9a-f]{2})', res); got = tuple(int(x, 16) for x in m.groups())
    ok = stop == estop and sp == 0x70 and got == exp
    print(f'{"PASS" if ok else "FAIL"}  {name:34s} stop {stop:04x} SP {sp:02x} 5de0..5de2 = {got} (want {exp})')
    return ok
r = [run('ready (241b ef) -> 0x1b93', 0xef, 0, 0x1b93, (0, 0, 0)),
     run('real loss (stays 0e) -> 0x1c45', 0x0e, 0, 0x1c45, (0, 30, 1)),
     run('blip (high after 3 delays) -> 1b93', 0x0e, 3, 0x1b93, (1, 2, 0))]
print('all pass' if all(r) else 'FAIL')
