#!/usr/bin/env python3
"""ch7218-flash: flash a firmware image to a CH7218 adapter, with checks before and after. Run as root.

  sudo python3 ch7218-flash.py IMAGE.IMG [--stock PATH/CH7218A-IMG.G000.07.00.54.IMG] [--flasher PATH/ch7218_fwu]

This repo does not contain a flasher. It runs UGREEN's own Linux updater `ch7218_fwu` (unmodified), which you get from
MastaG's bc250-ch7218-fw package (it installs /usr/lib/bc250-ch7218-fw/ch7218_fwu) - see docs/FLASHING.md. The updater's
SHA-256 is checked before it is run.

Steps:
 1. find the adapter (DPCD identity) and show its current firmware version
 2. check the image: valid CH7218 image structure (length, 16-bit sum), known image or one you built yourself
    (a self-built image needs --allow-self-built and must have been made by build/build.py: it carries its build report)
 3. keep a recovery copy: you must give the UGREEN stock image (--stock, SHA-256 checked) unless the image IS stock.
    The adapter's flash cannot be read back over AUX, so "backup" means: the known-good stock image is ready to go back.
 4. ask, then flash (the updater always opens /dev/drm_dp_aux1, so it runs in a private mount namespace where
    /dev/drm_dp_aux1 is your adapter - the same method MastaG's wrapper uses)
 5. ask you to power-cycle the adapter (unplug it from the BC-250 and the HDMI cable from it, wait 5 s, plug both back)
    and press Enter
 6. check for 60 s: the adapter answers, reports the expected version, and the HDMI link comes up
 7. on failure: offer to flash the stock image back right away (works as long as the adapter still answers on AUX)
A new image only runs after the power cycle in step 5: the chip loads its image at power-on.
"""
import argparse, glob, hashlib, os, subprocess, sys, tempfile, time

FWU_SHA = '79a87d9d0f4def58a3792661c1055de26d8f9cf29f0537ab316d31826bc42788'   # UGREEN ch7218_fwu as packaged by MastaG
STOCK_SHA = 'a0d2643fed0c17b6b2cbdb27b5b77533745aa578e545217e9d13ad868a0dcb80'  # UGREEN CH7218A-IMG.G000.07.00.54.IMG
KNOWN = {STOCK_SHA: 'UGREEN stock 07.00.54',     # release images are added here with each release (see docs/RELEASES.md)
         '0e04bfde6d39ae1b823c05a09f25e38485f61f423f211aa60fca8dbd8e4a5f25': 'release 07.00.01'}
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument('image')
ap.add_argument('--stock', help='UGREEN CH7218A-IMG.G000.07.00.54.IMG (recovery copy)')
ap.add_argument('--flasher', help='path to ch7218_fwu')
ap.add_argument('--allow-self-built', action='store_true', help='accept an image built by build/build.py that is not listed')
a = ap.parse_args()
sha = lambda b: hashlib.sha256(b).hexdigest()
if os.geteuid() != 0: sys.exit('run as root')


# MastaG's bc250-ch7218-fw package also ships modified 07.00.54 images (TMDS watchdog edits). They are stock plus these
# bytes and a new checksum, so the original can be rebuilt from them and checked against STOCK_SHA. Anything else is
# refused. (code address: stock byte)
KNOWN_EDITS = {0x1a4c: 0x14,   # TMDS/SCDC watchdog budget ("nowatchdog-tmds")
               0x27be: 0x14}   # second watchdog budget ("nowatchdog-tmds+frl")


def to_stock(img):
    """Return (stock image, list of reverted addresses), or (None, []) if img is not stock or a known edit of it."""
    if hashlib.sha256(img).hexdigest() == STOCK_SHA: return img, []
    b = bytearray(img); n = int.from_bytes(b[:2], 'little'); done = []
    if not 0x100 < n < len(b) - 2: return None, []
    for ad, orig in KNOWN_EDITS.items():
        if ad + 2 < n and b[ad + 2] == 0x00: b[ad + 2] = orig; done.append(ad)
    b[n:n + 2] = (sum(b[2:n]) & 0xffff).to_bytes(2, 'little')
    return (bytes(b), done) if done and hashlib.sha256(b).hexdigest() == STOCK_SHA else (None, [])


MASTAG_SUMS = '/usr/share/bc250-ch7218-fw/firmware/SHA256SUMS'


def find_aux():
    for dev in sorted(glob.glob('/dev/drm_dp_aux*')):
        try: f = os.open(dev, os.O_RDWR)
        except OSError: continue
        try:
            if os.pread(f, 3, 0x500) == bytes.fromhex('2b02f0') and os.pread(f, 6, 0x503).startswith(b'CH7218'): return dev, f
        except OSError: pass
        os.close(f)
    return None, None


def version(f):
    try: return os.pread(f, 1, 0x50b)[0]
    except OSError: return None


def check_image(b):
    n = int.from_bytes(b[:2], 'little')
    if not 0x100 < n < len(b) - 2: return 'bad length header'
    if int.from_bytes(b[n:n + 2], 'little') != sum(b[2:n]) & 0xffff: return 'bad checksum'
    if b'Plug,2L to HDMI' in b or b'RecepC to HMI' in b:
        return 'this is firmware for a USB-C product (dock/cable), NOT for this DP adapter - never flash it'
    if b'DP to HDMI,' not in b: return 'no "DP to HDMI" product stamp'
    i = b.find(b'CH7218Dp')
    if i < 0: return 'no CH7218 version string'
    return None


def flash(dev, path):
    st = os.stat(dev)
    cmd = (f"mount -t tmpfs tmpfs /dev && mknod /dev/drm_dp_aux1 c {os.major(st.st_rdev)} {os.minor(st.st_rdev)} && "
           f"exec '{fwu}' -f '{os.path.abspath(path)}'")
    svc = subprocess.run(['systemctl', 'is-active', '--quiet', 'ch7218-watch'], check=False).returncode == 0
    if svc: subprocess.run(['systemctl', 'stop', 'ch7218-watch'], check=False)
    print('\nRunning UGREEN\'s updater: about 40 s with no output, do not unplug anything. Its messages appear below when it\n'
          'is done. They are UGREEN\'s own text, oddities included ("CT412" is the updater\'s name for the chip, "Verfily" is\n'
          'its spelling of "Verify", and "FW Version" is the version before flashing). Nothing is wrong when you see them.\n'
          '--- UGREEN updater output ---', flush=True)
    try:
        r = subprocess.run(['unshare', '--mount', '--propagation', 'private', 'sh', '-c', cmd], capture_output=True, text=True)
    finally:
        if svc: subprocess.run(['systemctl', 'start', 'ch7218-watch'], check=False)
    out = (r.stdout + r.stderr).strip()
    print(out)
    print('--- end of UGREEN updater output ---')
    return r.returncode == 0 and 'Success' in out


fwu = a.flasher or next((p for p in ('/usr/lib/bc250-ch7218-fw/ch7218_fwu',) if os.path.exists(p)), None)
if not fwu:
    from shutil import which
    fwu = which('ch7218_fwu')
if not fwu: sys.exit('ch7218_fwu not found: install MastaG\'s bc250-ch7218-fw package or give --flasher (docs/FLASHING.md)')
if sha(open(fwu, 'rb').read()) != FWU_SHA: sys.exit(f'{fwu} is not the known UGREEN updater (SHA-256 mismatch)')
img = open(a.image, 'rb').read(); h = sha(img)
err = check_image(img)
if err: sys.exit(f'{a.image}: not a valid CH7218 image ({err})')
name = KNOWN.get(h)
if not name and os.path.exists(MASTAG_SUMS):   # any image MastaG's installed package lists, current or future versions
    for line in open(MASTAG_SUMS):
        f = line.split()
        if len(f) == 2 and f[0] == h: name = f'MastaG package image {f[1]}'
if not name:
    rep = os.path.splitext(a.image)[0] + '.txt'
    if not a.allow_self_built: sys.exit(f'{a.image} is not a known image (sha256 {h}); for your own build use --allow-self-built')
    if not os.path.exists(rep) or h not in open(rep).read(): sys.exit(f'self-built image without its build report {rep}')
    name = 'self-built (' + os.path.basename(a.image) + ')'
new_ver = img[img.find(b'CH7218Dp') + 8] if img.find(b'CH7218Dp') >= 0 else None
stock = None
if h != STOCK_SHA:
    if not a.stock: sys.exit('give --stock PATH to UGREEN 07.00.54 (the recovery copy) before flashing anything else')
    stock, reverted = to_stock(open(a.stock, 'rb').read())
    if stock is None: sys.exit(f'{a.stock} is not UGREEN 07.00.54 (nor a known modified copy of it)')
    if reverted: print('recovery copy: rebuilt UGREEN stock from a modified copy (verified by sha256)')
dev, fd = find_aux()
if fd is None: sys.exit('no CH7218 adapter found')
cur = version(fd)
print(f'adapter {dev}: firmware 07.00.{cur:02d}{" (stock version: the UGREEN image or a modified copy, e.g. from MastaG)" if cur == 54 else ""}')
print(f'image: {name}\n  sha256 {h}')
if cur not in [54] + list(range(1, 54)):
    print(f'NOTE: this adapter reports 07.00.{cur:02d}. All tested units shipped with 07.00.54; yours may be a different '
          'hardware revision that nothing here was tested on (docs/FLASHING.md).')
    if input('Type I UNDERSTAND to go on (any case): ').strip().upper() != 'I UNDERSTAND': sys.exit('cancelled: nothing was flashed')
if input('Flash it? Type FLASH to continue (any case): ').strip().upper() != 'FLASH': sys.exit('cancelled: nothing was flashed')
if not flash(dev, a.image): sys.exit('the updater reported a failure: the old firmware is still running; do not power-cycle, retry or ask for help')
input('\nFlashed. Now power-cycle the adapter:\n'
      '  1. unplug the adapter from the BC-250\n'
      '  2. unplug the HDMI cable from the adapter\n'
      '  3. wait 5 seconds\n'
      '  4. plug both back in\n'
      'then press Enter...')
t0 = time.time(); ok = False; seen = None
while time.time() - t0 < 60:
    dev2, f2 = find_aux()
    if f2 is not None:
        v = version(f2)
        try:
            os.pwrite(f2, b'Ch', 0xAFFFF)
            m = os.pread(f2, 1, 0xA514d)[0]; l = os.pread(f2, 1, 0xA0705)[0]
            link = m != 0 and (l & m) == m
        except OSError:
            link = False
        seen = v
        if v is not None and (new_ver is None or v == new_ver % 256) and link:
            ok = True; break
        os.close(f2)
    time.sleep(2)
if ok:
    print(f'OK: adapter answers, firmware 07.00.{seen:02d}, HDMI link locked. Check that you have a picture.'); sys.exit(0)
print(f'PROBLEM: after 60 s {"the adapter does not answer" if seen is None else f"firmware 07.00.{seen:02d}, no locked HDMI link"}.')
if stock is None: sys.exit('the image was stock already; check the cables and the display, then retry')
if seen is None:
    sys.exit('The adapter does not answer on AUX, so it cannot be reflashed from here. Try another power cycle and another '
             'port/cable; then run this tool again with the stock image.')
if input('Flash UGREEN stock 07.00.54 back now? [y/N] ').strip().lower() == 'y':
    fd_t, tmp = tempfile.mkstemp(suffix='.IMG'); os.write(fd_t, stock); os.close(fd_t)
    dev, fd = find_aux()
    try:
        ok = bool(dev) and flash(dev, tmp)
    finally:
        os.unlink(tmp)
    if ok: print('Stock flashed. Power-cycle the adapter again:\n'
                 '  1. unplug the adapter from the BC-250\n'
                 '  2. unplug the HDMI cable from the adapter\n'
                 '  3. wait 5 seconds\n'
                 '  4. plug both back in')
    else: print('Reflash failed; see docs/FLASHING.md "Recovery".')
