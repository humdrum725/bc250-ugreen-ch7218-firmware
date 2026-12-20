#!/usr/bin/env python3
"""ch7218-dsc-test: reproduce the "stuck HDMI clock" and check that the picture comes back. Run as root.

The GPU is told to drop DSC (amdgpu debugfs dsc_clock_en = 2, plus a re-detect), the output runs without DSC for 18 s,
then DSC is allowed again (dsc_clock_en = 0, re-detect) and the adapter is watched for 30 s. The screen goes black
twice. Verdict:
  adapter OK   = sink ready (0x2051 bit 4, 0x241b bit 3) and the HDMI clock enabled (0x2298 bit 7) at the end
  picture      = you answer the question at the end (the adapter's bits alone do not prove a picture)
On stock 07.00.54 the picture comes back by itself. Without the clock-watch patch some of my builds stay stuck: then
unplug the HDMI cable at the adapter for ~5 s. Needs an amdgpu kernel with debugfs mounted (/sys/kernel/debug).
Pauses a running ch7218-watch systemd service while it reads the adapter.
"""
import glob, os, subprocess, sys, time
if len(sys.argv) > 1 and sys.argv[1] in ('-h', '--help', 'help'): print(__doc__); sys.exit(0)


def find_aux():
    for dev in sorted(glob.glob('/dev/drm_dp_aux*')):
        try: f = os.open(dev, os.O_RDWR)
        except OSError: continue
        try:
            if os.pread(f, 3, 0x500) == bytes.fromhex('2b02f0') and os.pread(f, 6, 0x503).startswith(b'CH7218'): return dev, f
        except OSError: pass
        os.close(f)
    sys.exit('no CH7218 adapter found (run as root)')


dev, fd = find_aux()
conn = os.path.basename(os.path.realpath(f'/sys/class/drm_dp_aux_dev/{os.path.basename(dev)}/device')).split('-', 1)[1]
D = (glob.glob(f'/sys/kernel/debug/dri/*/{conn}/dsc_clock_en') or [None])[0]
if not D: sys.exit(f'no amdgpu debugfs dsc_clock_en for {conn} (is debugfs mounted?)')
H = os.path.join(os.path.dirname(D), 'trigger_hotplug')
svc = subprocess.run(['systemctl', 'is-active', '--quiet', 'ch7218-watch'], check=False).returncode == 0
if svc: subprocess.run(['systemctl', 'stop', 'ch7218-watch'], check=False)


def st():
    for _ in range(3):
        try:
            os.pwrite(fd, b'Ch', 0xAFFFF)
            g = lambda a, n=1: os.pread(fd, n, 0xA0000 + a)
            return dict(hpd=g(0x2051)[0], rx=g(0x241b)[0], clk=g(0x2298, 4).hex(), scdc=g(0x0705)[0], cw=g(0x5dc5)[0])
        except OSError:
            time.sleep(1)
    return None


def show(t, s):
    print(f' +{t:4.0f}s ' + (f'sink {s["hpd"]:02x}/{s["rx"]:02x} clock {s["clk"]} scdc {s["scdc"]:02x}' if s else 'adapter not answering'))


try:
    ver = os.pread(fd, 1, 0x50b)[0]
    print(f'{dev} ({conn}): firmware 07.00.{ver:02d}{" (stock version)" if ver == 54 else ""}')
    if input('The screen will go black twice for ~50 s. Continue? [y/N] ').strip().lower() != 'y': sys.exit('cancelled')
    open(D, 'w').write('2'); open(H, 'w').write('1'); t0 = time.time(); print('DSC off')
    while time.time() - t0 < 18: time.sleep(3); show(time.time() - t0, st())
    open(D, 'w').write('0'); open(H, 'w').write('1'); t0 = time.time(); print('DSC on')
    s = None
    while time.time() - t0 < 30: time.sleep(3); s = st(); show(time.time() - t0, s)
    ok = s and s['hpd'] & 0x10 and s['rx'] & 0x08 and s['clk'][0] in '89abcdef'
    pic = input('Do you have a picture now? [y/n] ').strip().lower() == 'y'
    print('RESULT:', 'PASS' if ok and pic else 'FAIL', f'(adapter {"OK" if ok else "not ready"}, picture {"yes" if pic else "no"})')
    if not pic: print('Recovery: unplug the HDMI cable at the adapter for ~5 s, then plug it back in.')
finally:
    try: open(D, 'w').write('0')
    except OSError: pass
    if svc: subprocess.run(['systemctl', 'start', 'ch7218-watch'], check=False)
