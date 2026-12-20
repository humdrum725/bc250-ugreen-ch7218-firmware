#!/usr/bin/env python3
"""ch7218-dsc: show or change how this firmware offers DSC to the GPU (needs the avr-receiver patch). Run as root.

  status    show receiver detection, DSC hidden flag, override, min-FRL count, SCDC status
  auto      firmware default: DSC offered (also behind AV receivers)
  autohide  hide DSC only when the HDMI sink is an AV receiver (EDID manufacturer DON, MJI, YMH, ONK, PIO)
  hide      never offer DSC (e.g. a TV without HDMI DSC)
  show      always offer DSC
  --no-minfrl   (with a mode) turn off the 8G x4 minimum for uncompressed output
Writes the override (XRAM 0x5ded) and the live flag (0x5dec) through the vendor window, then asks amdgpu to re-detect
the display so it re-reads the DSC caps (the screen blinks). The setting is lost when the adapter powers off.
Note: switching DSC on while a picture is up is the trigger for the "stuck HDMI clock"; the clock-watch patch recovers it.
Pauses a running ch7218-watch systemd service around the change (if there is one).
"""
import glob, os, subprocess, sys
mode = sys.argv[1] if len(sys.argv) > 1 else ''
if mode in ('-h', '--help', 'help'): print(__doc__); sys.exit(0)
if mode not in ('auto', 'autohide', 'hide', 'show', 'status'): sys.exit(__doc__)


def find_aux():
    for dev in sorted(glob.glob('/dev/drm_dp_aux*')):
        try: f = os.open(dev, os.O_RDWR)
        except OSError: continue
        try:
            if os.pread(f, 3, 0x500) == bytes.fromhex('2b02f0') and os.pread(f, 6, 0x503).startswith(b'CH7218'): return dev, f
        except OSError: pass
        os.close(f)
    sys.exit('no CH7218 adapter found (run as root)')


def connector(dev):
    try: return os.path.basename(os.path.realpath(f'/sys/class/drm_dp_aux_dev/{os.path.basename(dev)}/device')).split('-', 1)[1]
    except (OSError, IndexError): return None


svc = subprocess.run(['systemctl', 'is-active', '--quiet', 'ch7218-watch'], check=False).returncode == 0
if svc: subprocess.run(['systemctl', 'stop', 'ch7218-watch'], check=False)
try:
    dev, fd = find_aux()
    os.pwrite(fd, b'Ch', 0xAFFFF)
    rd = lambda a: os.pread(fd, 1, 0xA0000 + a)[0]
    if os.pread(fd, 1, 0x50b)[0] == 54: sys.exit('this adapter runs UGREEN stock 07.00.54: no DSC override there')
    if mode != 'status':
        ovr = {'auto': 0, 'autohide': 8, 'hide': 1, 'show': 2}[mode] | (4 if '--no-minfrl' in sys.argv else 0)
        live = 1 if mode == 'hide' else rd(0x5dee) if mode == 'autohide' else 0
        os.pwrite(fd, bytes([ovr]), 0xA5ded); os.pwrite(fd, bytes([live]), 0xA5dec)
    print(f'receiver detected {rd(0x5dee)}  DSC hidden {rd(0x5dec)}  override {rd(0x5ded):#04x}  min-FRL raises {rd(0x5def)}  '
          f'SCDC40 {rd(0x5df0):02x} Update0 {rd(0x5df1):02x} CED {rd(0x5df2)} FRL give-ups {rd(0x5df3)}')
    c = connector(dev)
    if mode != 'status' and c:
        for t in sorted(glob.glob(f'/sys/kernel/debug/dri/*/{c}/trigger_hotplug'))[:1]:
            open(t, 'w').write('1'); print('re-detect triggered: the screen will blink')
finally:
    if svc: subprocess.run(['systemctl', 'start', 'ch7218-watch'], check=False)
