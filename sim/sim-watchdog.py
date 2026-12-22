# 54 FRL watchdog countdown: run the main-loop step 0x27b1..0x27c0 20 times with the check 0x65ff stubbed to count its
# calls (XRAM 0x5e00). Link-up sets 0x5079 = 0x10. usage: python3 -I sim-watchdog.py IMAGE.bin -> calls, final 0x5079
import subprocess, sys, tempfile, re
b = bytearray(open(sys.argv[1], 'rb').read())
b[0x65ff:0x65ff + 7] = bytes([0x90, 0x5e, 0x00, 0xe0, 0x04, 0xf0, 0x22])
t = tempfile.mkdtemp(); open(t + '/s.bin', 'wb').write(b)
subprocess.run(['objcopy', '-I', 'binary', '-O', 'ihex', t + '/s.bin', t + '/s.ihx'], check=True)
c = [f'file "{t}/s.ihx"', 'fill xram 0 0xffff 0', 'set mem xram 0x5079 0x10', 'set mem sfr 0x81 0x70', 'break 0x27c0']
for i in range(20): c += ['pc 0x27b1', 'run']
c += ['echo RESULT', 'dump xram 0x5e00 0x5e00', 'dump xram 0x5079 0x5079', 'quit']
o = subprocess.run(['prlimit', '--cpu=120', 's51', '-t', '8052', '-b', '-c', '-'], input='\n'.join(c) + '\n', capture_output=True, text=True, timeout=60).stdout.split('RESULT')[-1]
calls = int(re.search(r'0x5e00\s+([0-9a-f]{2})', o)[1], 16); w = int(re.search(r'0x5079\s+([0-9a-f]{2})', o)[1], 16)
print(f'{sys.argv[1].split("/")[-1]:32s} watchdog checks in 20 rounds: {calls:2d}  0x5079 after: {w:02x}')
