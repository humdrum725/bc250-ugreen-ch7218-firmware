#!/usr/bin/env python3
"""ch7218-watch: long-running logger for a CH7218 DP -> HDMI 2.1 adapter (UGREEN 85564 / 85596 and similar).

What it does (read-only on the adapter, except where noted):
  * finds the adapter by its DPCD identity (OUI 2b02f0 at 0x500, "CH7218" name at 0x503) on every /dev/drm_dp_aux*
  * every 0.3 s reads a fixed list of firmware variables through the vendor window (link state, SCDC lock, retrain
    counters, the HDMI clock, and the counters these patches add) plus a few plain DPCD registers; logs only changes,
    plus a heartbeat every 60 s
  * follows the kernel log (DRM/amdgpu/DP lines) when journalctl is available, and the connector status in sysfs
  * detects two problem states and writes an "event line" for each (see docs/LOGGING.md, "Event lines"):
      DSC-ERROR persistent / cleared   the DSC decoder reports a chunk-length error for >= 3 s with the link up
      recover dead-start / link-back   the adapter's FRL training gave up (needs this project's firmware)
  * with --recover it also asks amdgpu to re-detect the display while the link is dead (debugfs trigger_hotplug)
Writes to the adapter: the vendor unlock ("Ch" to DPCD 0xAFFFF, the same every vendor-window read needs, repeated once
a minute and after an AUX error) and a reset of one 8-bit keep-alive counter (0x5de7) before it saturates.
Never reads DPCD 0x050-0x05F, and never reads the chip's key-storage areas.

Needs root to open the AUX device (and debugfs for --recover); drops to the invoking user (SUDO_UID) or --user at once.
Kernel: CONFIG_DRM_DISPLAY_DP_AUX_CHARDEV=y (provides /dev/drm_dp_aux*).
Examples:
  sudo python3 ch7218-watch.py --minutes 30               one-off capture into ./ch7218-logs
  sudo python3 ch7218-watch.py --log-dir /var/log/ch7218-watch --recover     long-running (e.g. as a service)
Stop: Ctrl-C, or create the file STOP in the log directory.
"""
import argparse, glob, os, pwd, re, select, shutil, subprocess, sys, time

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--aux', help='AUX device (default: find the CH7218 automatically)')
ap.add_argument('--log-dir', default='ch7218-logs', help='log directory (default: ./ch7218-logs)')
ap.add_argument('--keep', type=int, default=72, help='hourly log files to keep (default 72)')
ap.add_argument('--minutes', type=float, help='stop after this many minutes (default: run until stopped)')
ap.add_argument('--user', help='user to run as after opening the devices (default: SUDO_UID, else stay)')
ap.add_argument('--recover', action='store_true', help='re-detect the display while the FRL link is dead (needs this project\'s firmware)')
a = ap.parse_args()


def find_aux():
    for dev in sorted(glob.glob('/dev/drm_dp_aux*')):
        try:
            f = os.open(dev, os.O_RDWR)
        except OSError:
            continue
        try:
            if os.pread(f, 3, 0x500) == bytes.fromhex('2b02f0') and os.pread(f, 6, 0x503).startswith(b'CH7218'):
                return dev, f
        except OSError:
            pass
        os.close(f)
    return None, None


if a.aux:
    AUX, fd = a.aux, os.open(a.aux, os.O_RDWR)
else:
    AUX, fd = find_aux()
if fd is None:
    sys.exit('no CH7218 adapter found on /dev/drm_dp_aux* (run as root; is the adapter connected?)')
# the DRM connector that owns this AUX device (for sysfs status and the debugfs re-detect)
CONN = None
try:
    CONN = os.path.basename(os.path.realpath(f'/sys/class/drm_dp_aux_dev/{os.path.basename(AUX)}/device'))
except OSError:
    pass
CONN_NAME = CONN.split('-', 1)[1] if CONN and '-' in CONN else None     # e.g. card1-DP-1 -> DP-1
hp = None
if a.recover and CONN_NAME:
    for c in sorted(glob.glob(f'/sys/kernel/debug/dri/*/{CONN_NAME}/trigger_hotplug')):
        try:
            hp = os.open(c, os.O_WRONLY); break
        except OSError:
            pass
os.makedirs(a.log_dir, exist_ok=True)
uid = gid = None
if a.user:
    pw = pwd.getpwnam(a.user); uid, gid = pw.pw_uid, pw.pw_gid
elif os.environ.get('SUDO_UID'):
    uid, gid = int(os.environ['SUDO_UID']), int(os.environ.get('SUDO_GID', os.environ['SUDO_UID']))
if uid is not None and os.geteuid() == 0:
    os.chown(a.log_dir, uid, gid)
    os.setgroups([]); os.setgid(gid); os.setuid(uid)
DIR = a.log_dir; STOP = os.path.join(DIR, 'STOP')
END = time.time() + a.minutes * 60 if a.minutes else None

# firmware variables (vendor window = DPCD 0xA0000 + XRAM address): name, address, length. See docs/LOGGING.md.
REGS = [('wd5079', 0x5079, 1), ('c5c6', 0x50c5, 2), ('scdc0705', 0x0705, 3), ('mask514d', 0x514d, 1),
        ('tmds5054', 0x5054, 1), ('pkt211b', 0x211b, 1), ('vrr24bb', 0x24bb, 1), ('tel5dd0', 0x5dd0, 11),
        ('hpd2051', 0x2051, 1), ('rx241b', 0x241b, 1), ('edid5063', 0x5063, 1), ('vrr5075', 0x5075, 3),
        ('ctl2290', 0x2290, 1), ('deb5de0', 0x5de0, 25), ('ls5df9', 0x5df9, 6), ('clk2298', 0x2298, 4),
        ('irq504e', 0x504e, 2), ('int2401', 0x2401, 1), ('int2409', 0x2409, 1), ('r2282', 0x2282, 1),
        ('dsc506b', 0x506b, 2), ('pps2180', 0x2180, 4), ('dsc2252', 0x2252, 1), ('ms5dc1', 0x5dc1, 3),
        ('ms5dca', 0x5dca, 6), ('cw5dc0', 0x5dc0, 1), ('cw5dc5', 0x5dc5, 3), ('cnt500e', 0x500e, 2),
        ('cnt506a', 0x506a, 1), ('keep5dff', 0x5dff, 1),
        ('st2056', 0x2056, 1), ('rng205f', 0x205f, 1), ('dsc50a1', 0x50a1, 7),
        ('r22d1', 0x22d1, 1),
        # release 4: skipped decoder resets, packet type sent on, VRR checks without a vendor packet, EDID check after a short drop
        ('pnr5dbb', 0x5dbb, 2), ('sel2253', 0x2253, 1), ('dv5ddf', 0x5ddf, 1), ('er5da0', 0x5da0, 4), ('er5db0', 0x5db0, 11), ('po5da4', 0x5da4, 1)]
# plain DPCD: downspread caps/ctrl, sink count + IRQ vector + lane status + port status, extended caps copy, DSC status
DPCD = [('dp003', 0x003, 1), ('dp107', 0x107, 1), ('dp200', 0x200, 6), ('dp2203', 0x2203, 1), ('dp20f', 0x20f, 1)]
cur = None; curname = None


def out(msg):
    global cur, curname
    name = time.strftime(os.path.join(DIR, 'watch-%Y%m%d-%H.log'))
    if name != curname:
        if cur: cur.close()
        cur = open(name, 'a', buffering=1); curname = name
        for old in sorted(glob.glob(os.path.join(DIR, 'watch-*.log')))[:-a.keep]: os.remove(old)
    cur.write(f'{time.strftime("%F %T")}.{int(time.time() * 1000) % 1000:03d} {msg}\n')


def unlock():
    try:
        if os.pread(fd, 3, 0x500) != bytes.fromhex('2b02f0'): return False
        os.pwrite(fd, b'Ch', 0xAFFFF); return True
    except OSError:
        return False


def rd(addr, n=1):
    try: return os.pread(fd, n, 0xA0000 + addr)
    except OSError: return None


def sample():
    try:
        return ' '.join([f'{n}={os.pread(fd, k, 0xA0000 + ad).hex()}' for n, ad, k in REGS] +
                        [f'{n}={os.pread(fd, k, ad).hex()}' for n, ad, k in DPCD])
    except OSError as e:
        return f'aux-error {e.errno}'


def drm():
    s = []
    for c in sorted(glob.glob('/sys/class/drm/card*-DP-*')):
        try: st = open(c + '/status').read().strip()
        except OSError: st = '?'
        s.append(f'{os.path.basename(c)}={st}')
    return ' '.join(s)


def identity():
    try:
        b = os.pread(fd, 12, 0x500)
        return (f'oui {b[:3].hex()} name {b[3:9].decode("ascii", "replace")} firmware 07.00.{b[11]:02d}'
                f'{" (stock version)" if b[11] == 54 else ""}')
    except OSError:
        return 'identity unreadable'


k = None
if shutil.which('journalctl'):
    k = subprocess.Popen(['journalctl', '-k', '-f', '-n', '0', '-o', 'short-iso'], stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, text=True, bufsize=1)
    os.set_blocking(k.stdout.fileno(), False)
unlock()
out(f'start {AUX} connector {CONN or "?"} {identity()} recover={"on" if hp is not None else "off"} '
    f'kernel-log={"journalctl" if k else "not available"} {drm()}')

settle = 0          # ignore window data until this time (after a re-unlock)
ka_last = None; ka_total = 0   # keep-alive count, folded from the 8-bit firmware counter 0x5de7


def ka_track():
    global ka_last, ka_total
    if time.time() < settle: ka_last = None; return
    b = rd(0x5de7)
    if b is None: return
    if ka_last is not None and b[0] >= ka_last: ka_total += b[0] - ka_last
    ka_last = b[0]
    if b[0] >= 0x80:            # fold it into ka_total and reset it before it saturates at ff
        try: os.pwrite(fd, b'\x00', 0xA5de7); ka_last = 0
        except OSError: pass


gu_last = None; dead = None


def recover_check():
    # FRL give-up counter 0x5df3 goes up -> "dead" episode. The firmware's own link-retry gets the first go: a re-detect restarts
    # its waiting time. Only if the link is still down 8 s after the sink came back (interrupt status 0x2409 bits 1:0 change, seen
    # when a receiver switched back to this input) we re-detect, at most 3 times per return; and once after 45 s without a return
    # (for firmware without link-retry). Ends when the link locks again (SCDC 0x40 mirror 0x5df0 has every lane of mask 0x514d).
    # Logs the sink's EDID manufacturer/product ID (not its serial number) so reports show which sink does what.
    global gu_last, dead
    now = time.time()
    if now < settle: gu_last = None; return
    g, m, l, i9, h = rd(0x5df3), rd(0x514d), rd(0x5df0), rd(0x2409), rd(0x2051)
    if None in (g, m, l, i9, h): return
    up = m[0] != 0 and (l[0] & m[0]) == m[0]
    if gu_last is not None and g[0] != gu_last and g[0] != 0 and dead is None:
        e = rd(0x5e08, 4)
        dead = dict(t0=now, last=0, tries=0, i9=i9[0], blips=0, ret=0, n=0)
        out(f'recover dead-start (FRL training gave up, count {g[0]}; sink EDID mfg/product {e.hex() if e else "?"}; '
            f'int2409 {i9[0]:02x})')
    gu_last = g[0]
    if dead is None: return
    if up:
        out(f'recover link-back after {now - dead["t0"]:.1f} s ({dead["tries"]} re-detects, {dead["blips"]} int2409 changes)')
        dead = None; return
    if hp is None: return
    reason = None
    if i9[0] != dead['i9']:
        if (i9[0] ^ dead['i9']) & 0x03:
            dead['blips'] += 1
            out(f'recover int2409 {dead["i9"]:02x}->{i9[0]:02x} while dead (sink HPD {"on" if h[0] & 0x20 else "off"})')
            if now - dead['last'] >= 5: dead['ret'] = now; dead['n'] = 0   # not the echo of our own re-detect
        dead['i9'] = i9[0]
    if dead['ret'] and dead['n'] < 3 and now - max(dead['ret'], dead['last']) >= 8:
        reason = f'still no link 8 s after the {"sink came back" if not dead["n"] else "last try"}'; dead['n'] += 1
    elif not dead['ret'] and not dead['tries'] and now - dead['t0'] >= 45: reason = 'once, 45 s without a link'
    if reason is None: return
    dead['last'] = now
    if f'{CONN}=connected' not in drm(): return
    try:
        os.write(hp, b'1'); dead['tries'] += 1
        out(f'recover hotplug ({reason}; try {dead["tries"]}, dead {now - dead["t0"]:.0f} s)')
    except OSError as e:
        out(f'recover hotplug failed: {e}')


dsc_err = None; dsc_n = 0


def dsc_check():
    # DPCD 0x20f bit 2 (DSC chunk-length error) shows for a poll or two during every link change: ignored. Persistent =
    # set for >= 3 s with the FRL link locked -> "DSC-ERROR persistent" (symptom: noise blocks; a re-detect fixes it).
    # Logged only, no action. Works on stock firmware too (uses the stock SCDC copy 0x0705 as well).
    global dsc_err, dsc_n
    now = time.time()
    if now < settle: return
    try: e = os.pread(fd, 1, 0x20f)[0] & 0x04
    except OSError: return
    m, l, s5 = rd(0x514d), rd(0x5df0), rd(0x0705)
    up = m is not None and m[0] != 0 and any(x is not None and (x[0] & m[0]) == m[0] for x in (l, s5))
    if e and up:
        if dsc_err is None: dsc_err = dict(t0=now, rep=False)
        elif not dsc_err['rep'] and now - dsc_err['t0'] >= 3:
            dsc_err['rep'] = True; dsc_n += 1
            p = rd(0x2180, 4); d = rd(0x506b, 2)
            out(f'DSC-ERROR persistent (0x20f chunk-length for {now - dsc_err["t0"]:.1f} s with the link up; episode {dsc_n}; '
                f'pps2180 {p.hex() if p else "?"} dsc506b {d.hex() if d else "?"}; {drm()})')
    elif dsc_err is not None:
        if dsc_err['rep']: out(f'DSC-ERROR cleared after {now - dsc_err["t0"]:.1f} s ({"bit clear" if not e else "link down"})')
        dsc_err = None


last = lastd = None; hb = 0; relock = False
# kernel lines from the display stack only (amdgpu / DRM core / DP+HDMI helpers); never network or USB lines
KLINE = re.compile(r'amdgpu|\[drm|\bdrm[:_]|\bdisplay\b|\b(?:DP|HDMI|eDP)-[A-Z]?-?\d|\bdp_|\bhdmi|\bedid\b|\bhpd\b|\bdsc\b|\bfrl\b|\bpcon\b', re.I)
try:
    while not os.path.exists(STOP) and (END is None or time.time() < END):
        s = sample()
        if s.startswith('aux-error'):
            relock = True
        elif relock and unlock():   # after an adapter power cycle the window returns garbage until re-unlocked
            relock = False; settle = time.time() + 10; out('re-unlock after AUX error'); s = sample()
        if s != last:
            out('adapter ' + s); last = s
        recover_check(); ka_track(); dsc_check()
        d = drm()
        if d != lastd: out('connector ' + d); lastd = d
        while k and select.select([k.stdout], [], [], 0)[0]:
            line = k.stdout.readline()
            if not line: break
            if KLINE.search(line): out('kernel ' + line.rstrip())
        if time.time() - hb >= 60:
            hb = time.time(); out(f'heartbeat unlock={unlock()} ka16={ka_total} dscerr={dsc_n} ' + s)
        time.sleep(0.3)
except KeyboardInterrupt:
    pass
if os.path.exists(STOP): os.remove(STOP)
out('stop')
if k: k.terminate()
