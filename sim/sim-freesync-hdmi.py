# freesync-hdmi: 0x27a0 stubbed to RET. usage: python3 -I sim-freesync-hdmi.py IMAGE.bin
import subprocess, sys, tempfile, re
dv = '--dv' in sys.argv   # image with freesync-hdmi-dv: every picture starts with 81 (vendor packets first)
img = sys.argv[1]; t = tempfile.mkdtemp()
b = bytearray(open(img, 'rb').read()); b[0x27a0] = 0x22; open(t + '/s.bin', 'wb').write(b)
subprocess.run(['objcopy', '-I', 'binary', '-O', 'ihex', t + '/s.bin', t + '/s.ihx'], check=True)
def run(name, sets, start, stop, checks):
    c = [f'file "{t}/s.ihx"', 'fill xram 0 0xffff 0', 'set mem sfr 0x81 0x70'] + sets + [f'break {stop:#x}', f'pc {start:#x}', 'run', 'echo RESULT']
    for a, n in checks: c.append(f'dump {"iram" if a < 0x100 else "xram"} {a:#x} {a + n - 1:#x}')
    c += ['info reg', 'quit']
    p = subprocess.run(['prlimit', '--cpu=120', 's51', '-t', '8052', '-b', '-c', '-'], input='\n'.join(c) + '\n', capture_output=True, text=True, timeout=30)
    res = p.stdout.split('RESULT')[-1]; st = int(re.findall(r'Stop at 0x([0-9a-f]+)', p.stdout)[-1], 16)
    sp = int(re.search(r'SP 0x([0-9a-f]{2})', res)[1], 16)
    got = []
    for a, n in checks:
        m = re.search(r'0x0*%x\s+((?:[0-9a-f]{2}\s+){%d})' % (a, n), res); got.append(m[1].split() if m else None)
    return st, sp, got
ok = True
def chk(name, cond, info):
    global ok; ok &= cond; print(('PASS' if cond else 'FAIL') + '  ' + name.ljust(40) + ' ' + info)
for oui, want in (('0x00 0x00 0x1a', '81' if dv else '83'), ('0x00 0x00 0x1b', '81'), ('0x00 0x01 0x1a', '81')):
    st, sp, g = run('src', [f'set mem xram 0x50f0 {oui}'], 0x25d6, 0x25d9, [(0x2253, 1), (0x0a, 1)])
    chk(f'source {oui} -> 2253={want}', st == 0x25d9 and sp == 0x70 and g[0] == [want] and g[1] == ['c8'], f'stop {st:04x} SP {sp:02x} 2253={g[0]} 0a={g[1]}')
base = ['set mem iram 0x08 0x10', 'set mem xram 0x211a 0x10', 'set mem xram 0x2113 0x83', 'set mem xram 0x2579 0x08',
        'set mem xram 0x2141 0x1a 0x00 0x00 0x00 0x00 0x07 0x30 0x78']
st, sp, g = run('on', base + ['set mem xram 0x24bb 0x0b'], 0x026d, 0x0270, [(0x2601, 8), (0x2609, 4), (0x24bb, 1), (0x2579, 1)])
g = [g[0] + g[1]] + g[2:]
slot = [int(x, 16) for x in g[0]]
chk('ON: slot, checksum, enables', st == 0x270 and sp == 0x70 and g[0][:3] == ['83', '01', '08'] and g[0][4:] == '1a 00 00 00 00 07 30 78'.split()
    and sum(slot) % 256 == 0 and g[1] == ['2b'] and g[2] == ['48'], f'slot {" ".join(g[0])} sum%256={sum(slot)%256} 24bb={g[1]} 2579={g[2]}')
st, sp, g = run('off-vrr', base + ['set mem xram 0x24bb 0x27', 'set mem xram 0x2579 0x48'], 0x026d, 0x0270, [(0x24bb, 1), (0x2579, 1)])
chk('OFF: VRR condition gone -> enables cleared', st == 0x270 and sp == 0x70 and g == [['07'], ['08']], f'24bb={g[0]} 2579={g[1]}')
st, sp, g = run('off-type', base + ['set mem xram 0x2113 0x81', 'set mem xram 0x24bb 0x2b', 'set mem xram 0x2579 0x48'], 0x026d, 0x0270, [(0x24bb, 1), (0x2579, 1)])
chk('OFF: packet type not 83 -> cleared', g == [['0b'], ['08']] and sp == 0x70, f'24bb={g[0]} 2579={g[1]}')
st, sp, g = run('off-valid', base + ['set mem xram 0x211a 0x00', 'set mem xram 0x24bb 0x2b', 'set mem xram 0x2579 0x48'], 0x026d, 0x0270, [(0x24bb, 1), (0x2579, 1)])
chk('OFF: capture not valid -> cleared', g == [['0b'], ['08']] and sp == 0x70, f'24bb={g[0]} 2579={g[1]}')
st, sp, g = run('tick', base[1:] + ['set mem iram 0x08 0x11', 'set mem xram 0x24bb 0x0b'], 0x026d, 0x0270, [(0x2601, 4), (0x24bb, 1)])
chk('tick gate (0x08=11): nothing written', g == [['00'] * 4, ['0b']] and sp == 0x70, f'slot {g[0]} 24bb={g[1]}')
st, sp, g = run('idle', base + ['set mem xram 0x24bb 0x03', 'set mem xram 0x2579 0x08'], 0x026d, 0x0270, [(0x24bb, 1), (0x2579, 1)])
chk('OFF already off: untouched', g == [['03'], ['08']] and sp == 0x70, f'24bb={g[0]} 2579={g[1]}')

pre = ['set mem xram 0x2601 0x83 0x01 0x08 0x00 0x1a 0x00 0x00 0x00', 'set mem xram 0x2609 0x00 0x07 0x30 0x78']
st, sp, g = run('same', base + pre + ['set mem xram 0x24bb 0x0b'], 0x026d, 0x0270, [(0x2601, 8), (0x24bb, 1), (0x2579, 1)])
chk('unchanged packet: no rewrite, re-enable', g[0][3] == '00' and g[1] == ['2b'] and g[2] == ['48'] and sp == 0x70, f'PB0 kept {g[0][3]} 24bb={g[1]} 2579={g[2]}')
st, sp, g = run('chg', base + pre + ['set mem xram 0x2148 0x90', 'set mem xram 0x24bb 0x2b', 'set mem xram 0x2579 0x48'], 0x026d, 0x0270, [(0x2601, 8), (0x2609, 4), (0x24bb, 1)])
sl = [int(x, 16) for x in g[0] + g[1]]
chk('changed max -> rewritten + checksum', g[1][3] == '90' and sum(sl) % 256 == 0 and g[2] == ['2b'] and sp == 0x70, f'slot {" ".join(g[0]+g[1])} 24bb={g[2]}')
st, sp, g = run('stale', base + ['set mem xram 0x2113 0x81', 'set mem xram 0x24bb 0x03', 'set mem xram 0x2579 0x48'], 0x026d, 0x0270, [(0x24bb, 1), (0x2579, 1)])
chk('OFF: 2579 b6 left after stream off -> cleared', g == [['03'], ['08']] and sp == 0x70, f'24bb={g[0]} 2579={g[1]}')
print('all pass' if ok else 'FAIL')
