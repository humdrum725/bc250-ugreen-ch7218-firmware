# Simulates avr-receiver: DSC capability reply, receiver rule, minimum FRL rate, SCDC mirrors, FRL give-up counter. usage: python3 -I sim-avr-receiver.py IMAGE.bin 54|69   (run on an image WITHOUT it: must fail)
import subprocess, sys, tempfile, re
img, v = sys.argv[1], sys.argv[2]
A = {'54': dict(dsc=0x2b4b, dsc_ret=0x2bf7, dsc_60=0x2b4e, dsc_x=0x2b5c, quirk=0x1440, quirk_ret=0x1444, rate=0x6133,
                wd=0x6606, wd_ret=0x6609, upd=0x1ee3, rd1=0x67e6, giveup=0x60c2),
     '69': dict(dsc=0x29cf, dsc_ret=0x2a7b, dsc_60=0x29d2, dsc_x=0x29e0, quirk=0x127b, quirk_ret=0x127f, rate=0x6165,
                wd=0x6668, wd_ret=0x666b, upd=0x1d1b, rd1=0x685b, giveup=0x60f4)}[v]
t = tempfile.mkdtemp(); b = bytearray(open(img, 'rb').read()); b[0x0153] = 0x22
s = bytes.fromhex('905dfee0ff22'); b[A['rd1']:A['rd1'] + len(s)] = s      # 1-byte SCDC read stub: R7 = XRAM 0x5dfe
open(t + '/i.bin', 'wb').write(b); subprocess.run(['objcopy', '-I', 'binary', '-O', 'ihex', t + '/i.bin', t + '/i.ihx'], check=True)
R = 0x1234
def sim(setup, brk, pc):
    p = subprocess.Popen(['prlimit', '--cpu=120', 's51', '-t', '8052', '-b', '-c', '-'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    c = [f'file "{t}/i.ihx"', 'fill xram 0 0xffff 0'] + setup + [f'break {x:#x}' for x in brk]
    c += ['set mem iram 0x71 0x34', 'set mem iram 0x72 0x12', 'set mem sfr 0x81 0x72', f'pc {pc:#x}', 'run', 'echo RESULT',
          'dump xram 0x5de0 0x5dff', 'dump iram 0x1f 0x1f', 'dump iram 0x4a 0x4a', 'info reg', 'quit']
    p.stdin.write('\n'.join(c) + '\n'); p.stdin.flush(); out = p.communicate(timeout=60)[0]; res = out.split('RESULT')[-1]
    stop = int(re.findall(r'Stop at 0x([0-9a-f]+)', out)[-1], 16)
    x = {}
    for m in re.finditer(r'0x([0-9a-f]{4})((?:\s+[0-9a-f]{2})+)', res):
        for i, bb in enumerate(m[2].split()): x[int(m[1], 16) + i] = int(bb, 16)
    i4a = int(re.search(r'0x4a\s+([0-9a-f]{2})', res)[1], 16)
    regs = [int(q, 16) for q in re.search(r'R0 R1 R2 R3 R4 R5 R6 R7\s+((?:[0-9a-f]{2}\s+){8})', res)[1].split()]
    dptr = int(re.search(r'DPTR=\s*0x([0-9a-f]{4})', res)[1], 16) if re.search(r'DPTR=\s*0x([0-9a-f]{4})', res) else None
    acc = int(re.search(r'ACC=\s*0x([0-9a-f]{2})', res)[1], 16) if re.search(r'ACC=\s*0x([0-9a-f]{2})', res) else None
    return stop, x, i4a, regs, dptr, acc
ok = []
def rep(g, n, i): ok.append(g); print(f'{"PASS" if g else "FAIL"}  {n:52s} {i}')
# DSC capability: DPCD reply
for hid, r6, estop, er3 in ((1, 0x60, A['dsc_ret'], 0), (1, 0x61, A['dsc_ret'], 0), (1, 0x67, A['dsc_ret'], 0), (1, 0x6f, A['dsc_ret'], 0),
                            (0, 0x60, A['dsc_60'], 0xab), (0, 0x61, A['dsc_x'], 0xab), (0, 0x67, A['dsc_x'], 0xab)):
    stop, x, _, regs, *_ = sim([f'set mem xram 0x5dec {hid}', f'set mem iram 0x06 {r6:#x}', 'set mem iram 0x03 0xab'],
                               [A['dsc_ret'], A['dsc_60'], A['dsc_x']], A['dsc'])
    rep(stop == estop and regs[3] == er3, f'dsc dpcd 0x{r6:03x} hidden={hid}', f'stop {stop:04x} R3 {regs[3]:02x}')
# DSC capability: receiver rule
for name, mfg, ovr, e_ee, e_ec, e_f4 in (('Denon DON (default: show)', 0x11ee, 0, 1, 0, 0), ('Marantz MJI (default: show)', 0x3549, 0, 1, 0, 0),
                                         ('Yamaha YMH, auto-hide bit3', 0x65a8, 8, 1, 1, 1), ('Denon, auto-hide bit3', 0x11ee, 8, 1, 1, 1),
                                         ('Onkyo ONK, auto-hide + force show', 0x3dcb, 0xa, 1, 0, 0), ('Pioneer PIO, auto-hide + force hide', 0x412f, 9, 1, 1, 1),
                                         ('Samsung, auto-hide bit3 (not AVR)', 0x4c2d, 8, 0, 0, 0), ('Samsung SAM (not AVR)', 0x4c2d, 0, 0, 0, 0),
                                         ('LG GSM (not AVR)', 0x1e6d, 0, 0, 0, 0), ('no EDID 0000', 0x0000, 0, 0, 0, 0),
                                         ('Denon, override force show', 0x11ee, 2, 1, 0, 0), ('Samsung, override force hide', 0x4c2d, 1, 0, 1, 1)):
    stop, x, _, regs, dptr, acc = sim([f'set mem xram 0x5e08 {mfg >> 8:#x}', f'set mem xram 0x5e09 {mfg & 0xff:#x}', f'set mem xram 0x5ded {ovr}'],
                                      [A['quirk_ret']], A['quirk'])
    rep(stop == A['quirk_ret'] and x[0x5dee] == e_ee and x[0x5dec] == e_ec and x[0x5df4] == e_f4 and dptr in (0x507a, None) and acc in (0, None),
        'dsc ' + name, f'stop {stop:04x} avr {x[0x5dee]} hide {x[0x5dec]} n {x[0x5df4]} DPTR {dptr} A {acc}')
# minimum FRL: min FRL: table (54 0x665a / 69 0x66cf) [3..6] = 37 4a 5d 6f; 0x2449 picks the index
for name, v2449, c204d, c2252, ovr, e7, ecnt in (('uncompressed pick 3 -> 4', 0x25, 0, 0, 0, 4, 1), ('uncompressed pick 4 stays 4', 0x40, 0, 0, 0, 4, 0),
                                                 ('uncompressed pick 6 stays 6', 0x6f, 0, 0, 0, 6, 0), ('DSC input (204d b6) keeps 3', 0x25, 0x40, 0, 0, 3, 0),
                                                 ('DSC stream (2252 b6) keeps 3', 0x25, 0, 0x40, 0, 3, 0), ('override bit2 keeps 3', 0x25, 0, 0, 4, 3, 0)):
    stop, x, _, regs, *_ = sim([f'set mem xram 0x2449 {v2449:#x}', f'set mem xram 0x204d {c204d:#x}', f'set mem xram 0x2252 {c2252:#x}', f'set mem xram 0x5ded {ovr}'],
                               [A['rate'] + 3], A['rate'])
    rep(stop == A['rate'] + 3 and regs[7] == e7 and x[0x5def] == ecnt, 'minfrl ' + name, f'R7 {regs[7]} raised {x[0x5def]}')
# SCDC: SCDC mirrors
stop, x, _, regs, dptr, _ = sim(['set mem xram 0x0705 0x5e'], [A['wd_ret']], A['wd'])
rep(stop == A['wd_ret'] and x[0x5df0] == 0x5e and dptr in (0x0705, None), 'scdc watchdog 0x40 mirror', f'stop {stop:04x} 5df0 {x[0x5df0]:02x} DPTR {dptr}')
for val, ecnt in ((0x01, 0), (0x03, 1), (0x00, 0)):
    stop, x, _, regs, *_ = sim([f'set mem xram 0x5dfe {val:#x}'], [A['upd'] + 3], A['upd'])
    rep(stop == A['upd'] + 3 and x[0x5df1] == val and x[0x5df2] == ecnt and regs[7] == val, f'scdc Update_0 = {val:02x}', f'5df1 {x[0x5df1]:02x} CED {x[0x5df2]} R7 {regs[7]:02x}')
# give-up: give-up counter (entered by jump inside a called routine: returns to the caller)
stop, x, i4a, *_ = sim(['set mem iram 0x4a 0x09'], [R], A['giveup'])
rep(stop == R and i4a == 0 and x[0x5df3] == 1, 'giveup FRL gave up -> idle + count', f'stop {stop:04x} 0x4a {i4a} 5df3 {x[0x5df3]}')
print('all pass' if all(ok) else f'{ok.count(False)} FAIL')
