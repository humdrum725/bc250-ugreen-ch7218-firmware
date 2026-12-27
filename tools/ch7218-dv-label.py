#!/usr/bin/env python3
"""Let the Dolby Vision label through on releases 07.00.01 to 07.00.03. Not needed from 07.00.04 on.

  sudo python3 ch7218-dv-label.py [--minutes 180]

Those releases make the adapter pick up FreeSync packets (type 0x83) from AMD graphics, so the packet that switches a TV to
Dolby Vision (type 0x81) never gets through. While this runs, it sets the adapter back to type 0x81 (register 0x2253) after
every picture start. The register is in memory only: stop the script and the next picture start brings the old choice back.
The TV doesn't get the FreeSync label meanwhile. Nothing is written to the adapter's flash."""
import argparse, glob, os, sys, time
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('--minutes', type=float, default=180); a = ap.parse_args()
WIN = 0xA0000; fd = None
for dev in sorted(glob.glob('/dev/drm_dp_aux*')):
    try: f = os.open(dev, os.O_RDWR)
    except OSError: continue
    try:
        if os.pread(f, 6, 0x503) == b'CH7218': fd = f; break
    except OSError: pass
    os.close(f)
if fd is None: sys.exit('No CH7218 adapter found (run as root, with the display on).')
os.pwrite(fd, b'Ch', 0xAFFFF); n = 0; end = time.time() + a.minutes * 60
print(f'{dev}: watching. Ctrl+C stops it.', flush=True)
try:
    while time.time() < end:
        try:
            if os.pread(fd, 1, WIN + 0x2253) == b'\x83':
                os.pwrite(fd, b'\x81', WIN + 0x2253); n += 1; print(time.strftime('%T'), 'set to Dolby Vision / HDR10+ packets', flush=True)
        except OSError:                    # adapter busy, unplugged or restarting: open the window again
            time.sleep(1)
            try: os.pwrite(fd, b'Ch', 0xAFFFF)
            except OSError: pass
        time.sleep(0.1)
except KeyboardInterrupt: pass
print('changes made:', n)
