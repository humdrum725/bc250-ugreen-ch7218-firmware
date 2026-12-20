#!/usr/bin/env python3
"""ch7218-report: build ONE plain-text file to attach to an issue. Run as root (for the firmware identity and amdgpu debugfs).

  sudo python3 ch7218-report.py --log-dir ch7218-logs [--around "2026-01-31 21:15"] [--minutes 20] [-o report.txt]

Collects: distro name/version, kernel version, amdgpu module parameters that matter here, adapter firmware identity, the
DP connector state (link settings, output bpc, DSC), the sink's identity from its EDID (manufacturer, product code, model
name and the HDMI/VRR blocks; serial numbers and the manufacture date are removed), every event line from the logger, and
the logger window around the time you give (default: the last 20 minutes). It then asks what you saw and what you did.
Privacy: the host name and your user name are replaced, IPv4/IPv6/MAC addresses are masked. Read the file before posting.
"""
import argparse, glob, os, platform, pwd, re, socket, subprocess, sys, time

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--log-dir', default='ch7218-logs', help='ch7218-watch log directory')
ap.add_argument('--around', help='time of the problem, "YYYY-MM-DD HH:MM" (default: now)')
ap.add_argument('--minutes', type=float, default=20, help='logger window before (and 5 min after) that time')
ap.add_argument('-o', '--output', default=time.strftime('ch7218-report-%Y%m%d-%H%M.txt'))
ap.add_argument('--no-questions', action='store_true', help='do not ask what you saw')
a = ap.parse_args()
L = []
sec = lambda t: L.append(f'\n===== {t}')


def rd(p):
    try: return open(p).read().strip()
    except OSError: return None


sec('system')
osr = dict(re.findall(r'^(\w+)="?([^"\n]*)"?$', rd('/etc/os-release') or '', re.M))
L.append(f'distro: {osr.get("NAME", "?")} {osr.get("VERSION", osr.get("VERSION_ID", ""))}'.rstrip())
L.append(f'kernel: {platform.release()}')
for p in sorted(glob.glob('/sys/module/amdgpu/parameters/*')):
    n = os.path.basename(p)
    if re.search(r'ch7218|pcon|hdmi|dsc|freesync|^dcfeaturemask$|^dcdebugmask$|^dc$', n):   # display-related only
        L.append(f'amdgpu.{n} = {rd(p)}')

sec('adapter')
conn = None
for dev in sorted(glob.glob('/dev/drm_dp_aux*')):
    try: f = os.open(dev, os.O_RDONLY)
    except OSError: continue
    try:
        b = os.pread(f, 12, 0x500)
        if b[:3] == bytes.fromhex('2b02f0') and b[3:9].startswith(b'CH7218'):
            L.append(f'{dev}: {b[3:9].decode("ascii", "replace")} firmware 07.00.{b[11]:02d}'
                     f'{" (stock version)" if b[11] == 54 else " (custom)"}')
            conn = os.path.basename(os.path.realpath(f'/sys/class/drm_dp_aux_dev/{os.path.basename(dev)}/device'))
    except OSError:
        pass
    os.close(f)
if not conn: L.append('no CH7218 adapter found (not connected, or not run as root)')

sec('connector')
if conn:
    c = conn.split('-', 1)[1]
    L.append(f'{conn}: status {rd(f"/sys/class/drm/{conn}/status")}, enabled {rd(f"/sys/class/drm/{conn}/enabled")}')
    for n in ('link_settings', 'output_bpc', 'dsc_clock_en', 'dsc_slice_width', 'dp_dsc_fec_support'):
        for p in glob.glob(f'/sys/kernel/debug/dri/*/{c}/{n}')[:1]:
            L.append(f'{n}: ' + (rd(p) or '?').replace('\n', ' | '))

sec('sink EDID (identity only)')
ed = None
if conn:
    try: ed = open(f'/sys/class/drm/{conn}/edid', 'rb').read()
    except OSError: pass
if ed and len(ed) >= 128:
    m = ed[8] << 8 | ed[9]
    mfg = ''.join(chr(((m >> s) & 0x1f) + 64) for s in (10, 5, 0))
    L.append(f'manufacturer {mfg}  product {ed[11] << 8 | ed[10]:04x}  EDID {ed[18]}.{ed[19]}  extensions {ed[126]}')
    for i in range(54, 126, 18):
        d = ed[i:i + 18]
        if d[0] == 0 and d[1] == 0 and d[3] == 0xfc:
            L.append('model name: ' + d[5:].split(b'\n')[0].decode('ascii', 'replace').strip())
        if d[0] == 0 and d[1] == 0 and d[3] == 0xfd:
            L.append(f'range limits: {d[5]}-{d[6]} Hz vertical')
    for x in range(1, min(ed[126], 3) + 1):
        blk = ed[128 * x:128 * x + 128]
        if len(blk) < 4 or blk[0] != 0x02: continue
        i, end = 4, blk[2]
        while i < end:
            tag, n = blk[i] >> 5, blk[i] & 0x1f
            if tag == 3 and n >= 3:
                oui = blk[i + 3] << 16 | blk[i + 2] << 8 | blk[i + 1]
                name = {0x000c03: 'HDMI 1.4 VSDB', 0xc45dd8: 'HDMI Forum VSDB', 0x00001a: 'AMD FreeSync VSDB'}.get(oui, f'VSDB {oui:06x}')
                L.append(f'{name}: ' + blk[i + 1:i + 1 + n].hex(' '))
            i += n + 1
else:
    L.append('no EDID readable')

sec('logger event lines (all files)')
files = sorted(glob.glob(os.path.join(a.log_dir, 'watch-*.log')))
EV = re.compile(r' (start |stop|recover |DSC-ERROR|re-unlock|connector )')
for fn in files:
    for line in open(fn, errors='replace'):
        if EV.search(line): L.append(line.rstrip())
if not files: L.append(f'no logs in {a.log_dir}')

sec('logger window')
t0 = time.mktime(time.strptime(a.around, '%Y-%m-%d %H:%M')) if a.around else time.time()
lo, hi = time.strftime('%F %T', time.localtime(t0 - a.minutes * 60)), time.strftime('%F %T', time.localtime(t0 + 300))
L.append(f'{lo} .. {hi}')
for fn in files:
    for line in open(fn, errors='replace'):
        if lo <= line[:19] <= hi: L.append(line.rstrip())

if not a.no_questions and sys.stdin.isatty():
    sec('what you saw / did')
    for q in ('When did it happen (time)?', 'What did you see (black screen, blink, noise, no signal, no sound) and for how long?',
              'What were you doing (game, desktop, mode change, HDR/VRR toggle, TV/receiver power or input switch, reboot)?',
              'What brought it back (nothing needed, re-plug, power cycle, other)?',
              'Display chain (e.g. adapter -> receiver model -> TV model), cable lengths/types:'):
        L.append(f'{q} {input(q + " ")}')

txt = '\n'.join(L) + '\n'
host = socket.gethostname()
users = {os.environ.get('SUDO_USER'), os.environ.get('USER')}
try: users.add(pwd.getpwuid(int(os.environ.get('SUDO_UID', os.getuid()))).pw_name)
except (KeyError, ValueError): pass
for u in sorted(x for x in users if x and x != 'root'):
    txt = re.sub(rf'\b{re.escape(u)}\b', '<user>', txt, flags=re.I)
for hn in {host, host.split('.')[0], socket.getfqdn()}:
    if hn and hn not in ('localhost', 'localhost.localdomain'):
        txt = re.sub(rf'\b{re.escape(hn)}(\.[A-Za-z0-9-]+)*\b', '<host>', txt, flags=re.I)
txt = re.sub(r'(?<![0-9A-Za-z:])(?:[0-9a-fA-F]{0,4}:){2,6}(?:\d{1,3}\.){3}\d{1,3}\b(?:%[\w.-]+)?', '<ipv6>', txt)   # IPv4-mapped IPv6
txt = re.sub(r'\b(?:\d{1,3}\.){3}\d{1,3}\b', '<ip>', txt)
txt = re.sub(r'\b(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}\b', '<mac>', txt)
txt = re.sub(r'\b(?:[0-9a-fA-F]{1,4}:){4,7}[0-9a-fA-F]{1,4}\b(?:%[\w.-]+)?', '<ipv6>', txt)
txt = re.sub(r'(?<![0-9A-Za-z:])(?:[0-9a-fA-F]{1,4}:){1,7}:(?:[0-9a-fA-F]{1,4}(?::[0-9a-fA-F]{1,4}){0,6})?(?:%[\w.-]+)?(?![0-9A-Za-z:])', '<ipv6>', txt)
txt = re.sub(r'(?<![0-9A-Za-z:])::(?:[0-9a-fA-F]{1,4}(?::[0-9a-fA-F]{1,4}){0,6})(?:%[\w.-]+)?(?![0-9A-Za-z:])', '<ipv6>', txt)
open(a.output, 'w').write('# CH7218 report - read it before posting\n' + txt)
if os.environ.get('SUDO_UID'): os.chown(a.output, int(os.environ['SUDO_UID']), int(os.environ.get('SUDO_GID', 0)))
print(f'wrote {a.output} ({len(txt)} bytes)')
