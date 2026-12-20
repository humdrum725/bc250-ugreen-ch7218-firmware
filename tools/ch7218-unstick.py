#!/usr/bin/env python3
"""ch7218-unstick: try to bring a stuck adapter back without unplugging it. Run as root.

  retrain   UGREEN's own vendor command (XRAM 0x5020 = 0xa4): the stock main loop answers 0xa0 and restarts FRL training
            from scratch. Works on stock firmware and on these builds.
  restart   needs the host-restart patch: two-step code word (0x5dc9 = 0xad, then 0x5dc8 = 0x52); the firmware restarts the
            image already in memory (it does NOT load a newly flashed image: that only happens at power-on).
  status    show the two mailboxes.
Afterwards asks amdgpu to re-detect the display (the screen blinks). Touches only XRAM 0x5020 and 0x5dc8-0x5dc9.
Pauses a running ch7218-watch systemd service around it (if there is one).
"""
import glob, os, subprocess, sys, time
mode = sys.argv[1] if len(sys.argv) > 1 else ''
if mode in ('-h', '--help', 'help'): print(__doc__); sys.exit(0)
if mode not in ('retrain', 'restart', 'status'): sys.exit(__doc__)


def find_aux():
    for dev in sorted(glob.glob('/dev/drm_dp_aux*')):
        try: f = os.open(dev, os.O_RDWR)
        except OSError: continue
        try:
            if os.pread(f, 3, 0x500) == bytes.fromhex('2b02f0') and os.pread(f, 6, 0x503).startswith(b'CH7218'): return dev, f
        except OSError: pass
        os.close(f)
    sys.exit('no CH7218 adapter found (run as root)')


svc = subprocess.run(['systemctl', 'is-active', '--quiet', 'ch7218-watch'], check=False).returncode == 0
if svc: subprocess.run(['systemctl', 'stop', 'ch7218-watch'], check=False)
try:
    dev, fd = find_aux()
    os.pwrite(fd, b'Ch', 0xAFFFF)
    rd = lambda a: os.pread(fd, 1, 0xA0000 + a)[0]
    before = f'5020={rd(0x5020):02x} 5dc8={rd(0x5dc8):02x} 5dc9={rd(0x5dc9):02x}'
    if mode == 'retrain':
        os.pwrite(fd, b'\xa4', 0xA5020); time.sleep(1.0); r = rd(0x5020)
        print(f'retrain: 0x5020 -> {r:02x} ({"taken by the firmware" if r == 0xa0 else "NOT taken"})')
    elif mode == 'restart':
        if os.pread(fd, 1, 0x50b)[0] == 54: sys.exit('stock 07.00.54 has no restart command; use retrain')
        os.pwrite(fd, b'\xad', 0xA5dc9); os.pwrite(fd, b'\x52', 0xA5dc8); time.sleep(2.0)
        try:
            os.pwrite(fd, b'Ch', 0xAFFFF); c8 = rd(0x5dc8)
            print(f'restart: before {before}; after 5dc8={c8:02x} ({"code word taken" if c8 == 0 else "NOT taken (firmware without host-restart?)"})')
        except OSError as e:
            print(f'restart: adapter not answering yet after 2 s ({e}): restart in progress')
    else:
        print('status:', before)
    if mode != 'status':
        time.sleep(1.0)
        try: c = os.path.basename(os.path.realpath(f'/sys/class/drm_dp_aux_dev/{os.path.basename(dev)}/device')).split('-', 1)[1]
        except (OSError, IndexError): c = None
        for t in sorted(glob.glob(f'/sys/kernel/debug/dri/*/{c}/trigger_hotplug'))[:1] if c else []:
            open(t, 'w').write('1'); print('re-detect triggered: the screen will blink')
finally:
    if svc: subprocess.run(['systemctl', 'start', 'ch7218-watch'], check=False)
