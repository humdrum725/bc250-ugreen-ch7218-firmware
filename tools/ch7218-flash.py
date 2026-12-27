#!/usr/bin/env python3
"""ch7218-flash: flash a firmware image to a CH7218 adapter, with checks before and after. Run as root.

  sudo python3 ch7218-flash.py --release                build the current release from UGREEN's 07.00.54 and flash it
  sudo python3 ch7218-flash.py IMAGE.IMG                flash an image: UGREEN's, MastaG's, a release or your own build
  ... --guided       spoken instructions + held keys: works with a black screen
  ... --rehearse     everything --guided does before the flash; flashes nothing

It does not matter what the adapter runs now: 07.00.54, 07.00.69, MastaG's copies of them or an earlier release. Every image is
complete and replaces what is there.

This repo does not contain a flasher. It runs UGREEN's own Linux updater `ch7218_fwu` (unmodified), which you get from
MastaG's bc250-ch7218-fw package (it installs /usr/lib/bc250-ch7218-fw/ch7218_fwu) - see docs/FLASHING.md. The updater's
SHA-256 is checked before it is run.

Steps:
 1. find the adapter (DPCD identity) and show its current firmware version
 2. check the image: valid CH7218 image structure (length, 16-bit sum), known image or one you built yourself
    (a self-built image needs --allow-self-built and must have been made by build/build.py: it carries its build report)
 3. have a recovery copy ready: UGREEN's own image, 07.00.69 for an adapter that runs 69, else 07.00.54. It is taken from
    MastaG's package, or give --stock PATH (SHA-256 checked). ch7218-dump.py can read the adapter's flash,
    but not all of it, so that copy cannot be flashed back. "Backup" therefore means: the known-good UGREEN image is ready to go back.
 4. ask, then flash (the updater always opens /dev/drm_dp_aux1, so it runs in a private mount namespace where
    /dev/drm_dp_aux1 is your adapter - the same method MastaG's wrapper uses)
 5. ask you to power-cycle the adapter (unplug it from the BC-250 and the HDMI cable from it, wait 5 s, plug both back)
    and press Enter
 6. check for 60 s: the adapter answers, reports the expected version, and the HDMI link comes up
 7. on failure: offer to flash the stock image back right away (works as long as the adapter still answers on AUX)
A new image only runs after the power cycle in step 5: the chip loads its image at power-on.
"""
import argparse, glob, hashlib, importlib.util, os, signal, subprocess, sys, tempfile, time
sys.dont_write_bytecode = True      # runs as root: leave no root-owned files next to the tools

FWU_SHA = '79a87d9d0f4def58a3792661c1055de26d8f9cf29f0537ab316d31826bc42788'   # UGREEN ch7218_fwu as packaged by MastaG
STOCK_SHA = 'a0d2643fed0c17b6b2cbdb27b5b77533745aa578e545217e9d13ad868a0dcb80'  # UGREEN CH7218A-IMG.G000.07.00.54.IMG
STOCK69_SHA = 'd9164ad45fc3219501828c422c7d1d62d8442459ea8066f805d2cb526483ed6d'   # UGREEN CH7218A-IMG.G000.07.00.69.IMG
KNOWN = {STOCK_SHA: 'UGREEN stock 07.00.54',     # release images are added here with each release (see docs/RELEASES.md)
         STOCK69_SHA: 'UGREEN stock 07.00.69',
         '0e04bfde6d39ae1b823c05a09f25e38485f61f423f211aa60fca8dbd8e4a5f25': 'release 07.00.01',
         'ab8b46566343a4601a821cd64e729807b5124332582421d9834f38eb4d48e769': 'release 07.00.02',
         '16ca51f5a0c7c5ef71769a573f7da65c752fa811a1bd6762e5d2078926fde039': 'release 07.00.03',
         '432014a4bf608aa1f7aef2238878e12509c8f8f1bfdd586db84625f00f8187cb': 'release 07.00.04'}
OUR_VERSIONS = {int(v.rsplit('.', 1)[1]) for v in KNOWN.values() if v.startswith('release 07.00.')}  # NN this project built
LATEST = max(OUR_VERSIONS)      # the release that build/release-patches.txt in this copy of the repo makes
PKG = '/usr/share/bc250-ch7218-fw/firmware/'      # MastaG's package: UGREEN's images and modified copies of them
sha = lambda b: hashlib.sha256(b).hexdigest()


# MastaG's bc250-ch7218-fw package also ships modified 07.00.54 and 07.00.69 images (TMDS watchdog edits). They are stock plus
# these bytes and a new checksum, so the original can be rebuilt from them and checked by SHA-256. Anything else is refused.
# (stock SHA-256: {code address: stock byte})
KNOWN_EDITS = {STOCK_SHA: {0x1a4c: 0x14,       # 54, TMDS/SCDC watchdog budget ("nowatchdog-tmds")
                           0x27be: 0x14},      # 54, second watchdog budget ("nowatchdog-tmds+frl")
               STOCK69_SHA: {0x1870: 0x14}}    # 69, TMDS/SCDC watchdog budget ("nowatchdog-tmds")


def to_stock(img):
    """Return (UGREEN's original 54 or 69 image, list of reverted addresses), or (None, []) if img is neither nor a known edit."""
    if sha(img) in KNOWN_EDITS: return img, []
    n = int.from_bytes(img[:2], 'little')
    if not 0x100 < n < len(img) - 2: return None, []
    for want, edits in KNOWN_EDITS.items():
        b = bytearray(img); done = []
        for ad, orig in edits.items():
            if ad + 2 < n and b[ad + 2] == 0x00: b[ad + 2] = orig; done.append(ad)
        b[n:n + 2] = (sum(b[2:n]) & 0xffff).to_bytes(2, 'little')
        if done and sha(b) == want: return bytes(b), done
    return None, []


MASTAG_SUMS = PKG + 'SHA256SUMS'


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


def say(*a):
    try: print(*a, flush=True)
    except OSError: pass      # the terminal can go away with the display; the flash must not die from a print


last_output = ''          # of UGREEN's updater; with the screen on it is shown only when something went wrong


def flash(fwu, dev, path, quiet=False):
    global last_output
    st = os.stat(dev)
    cmd = (f"mount -t tmpfs tmpfs /dev && mknod /dev/drm_dp_aux1 c {os.major(st.st_rdev)} {os.minor(st.st_rdev)} && "
           f"exec '{fwu}' -f '{os.path.abspath(path)}'")
    svc = subprocess.run(['systemctl', 'is-active', '--quiet', 'ch7218-watch'], check=False).returncode == 0
    if svc: subprocess.run(['systemctl', 'stop', 'ch7218-watch'], check=False)
    if not quiet: say('\nRunning UGREEN\'s updater: about 40 s with no output, do not unplug anything. Its messages appear below when it\n'
          'is done. They are UGREEN\'s own text, oddities included ("CT412" is the updater\'s name for the chip, "Verfily" is\n'
          'its spelling of "Verify", and "FW Version" is the version before flashing). Nothing is wrong when you see them.\n'
          '--- UGREEN updater output ---')
    try:
        r = subprocess.run(['unshare', '--mount', '--propagation', 'private', 'sh', '-c', cmd], capture_output=True, text=True)
    finally:
        if svc: subprocess.run(['systemctl', 'start', 'ch7218-watch'], check=False)
    last_output = out = (r.stdout + r.stderr).strip()
    if not quiet: say(out); say('--- end of UGREEN updater output ---')
    return r.returncode == 0 and 'Success' in out


def look():
    """(firmware version or None, HDMI link locked) of the adapter right now"""
    dev, f = find_aux()
    if f is None: return None, False
    try:
        v = version(f)
        os.pwrite(f, b'Ch', 0xAFFFF)
        m = os.pread(f, 1, 0xA514d)[0]; l = os.pread(f, 1, 0xA0705)[0]
        return v, m != 0 and (l & m) == m
    except OSError: return v, False
    finally: os.close(f)


def verify(want, seconds=60):
    """'good', 'no_link', 'old_version' or 'no_answer', and the version last seen"""
    t0 = time.time(); state, seen = 'no_answer', None
    while time.time() - t0 < seconds:
        seen, link = look()
        state = ('no_answer' if seen is None else 'old_version' if want is not None and seen != want else
                 'good' if link else 'no_link')
        if state == 'good': break
        time.sleep(2)
    return state, seen


def image_version(img):
    i = img.find(b'CH7218Dp')
    return img[i + 8] if i >= 0 else None


def flash_bytes(fwu, img, quiet=False):
    """flash an image that is only in memory (the recovery copy); True on success"""
    fd, tmp = tempfile.mkstemp(suffix='.IMG'); os.write(fd, img); os.close(fd)
    try:
        dev, f = find_aux()
        if f is None: say('the adapter does not answer'); return False
        os.close(f)
        return flash(fwu, dev, tmp, quiet)
    finally: os.unlink(tmp)


def recovery_copy(path, cur):
    """UGREEN's original image that goes back if the new one fails. No path: from MastaG's package, 69 for an adapter on 69, else 54"""
    given = path is not None
    path = path or f'{PKG}CH7218A-IMG.G000.07.00.{69 if cur == 69 else 54}.IMG'
    if not os.path.exists(path):
        sys.exit(f'{path} not found. ' + ('' if given else 'Install MastaG\'s bc250-ch7218-fw package, or ') +
                 'give --stock PATH to UGREEN\'s 07.00.54 or 07.00.69 (the recovery copy).')
    stock, reverted = to_stock(open(path, 'rb').read())
    if stock is None: sys.exit(f'{path} is not UGREEN 07.00.54 or 07.00.69 (nor a known modified copy of one)')
    print(f'recovery copy: UGREEN {vname(image_version(stock))}' + (', rebuilt from a modified copy' if reverted else '') + ' (verified by sha256)')
    return stock


def build_release(base, out):
    """build the current release from UGREEN's 07.00.54, as the user who called sudo; returns the image path. The adapter's own
    version does not matter: the image is complete and replaces whatever is on it, 69 included."""
    base = base or PKG + 'CH7218A-IMG.G000.07.00.54.IMG'
    if not os.path.exists(base): sys.exit(f'{base} not found: install MastaG\'s bc250-ch7218-fw package or give --base PATH to UGREEN\'s 07.00.54')
    b54, _ = to_stock(open(base, 'rb').read())
    if b54 is None or sha(b54) != STOCK_SHA: sys.exit(f'{base} is not UGREEN 07.00.54 (nor a known modified copy). Releases are built on 54, also for an adapter on 69.')
    src = os.path.join(out, 'stock54.IMG'); open(src, 'wb').write(b54); os.chmod(src, 0o644)
    cmd = [sys.executable, '-I', os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'build', 'build.py'),
           '--stock', src, '--release', str(LATEST), '--out', out, 'release']
    kw = {}
    if os.geteuid() == 0 and os.environ.get('SUDO_UID', '0') != '0':      # no need to run the build as root
        uid, gid = int(os.environ['SUDO_UID']), int(os.environ.get('SUDO_GID', os.environ['SUDO_UID']))
        os.chown(out, uid, gid); kw = dict(user=uid, group=gid, extra_groups=[])
    r = subprocess.run(cmd, capture_output=True, text=True, **kw); path = os.path.join(out, 'release.IMG')
    if r.returncode or not os.path.exists(path):
        sys.exit('the build failed, nothing was flashed:\n' + (r.stdout + r.stderr).strip()[-1500:] +
                 ('\n(sdas8051 and sdld come with the package sdcc)' if 'sdas8051' in r.stdout + r.stderr else ''))
    h = sha(open(path, 'rb').read())
    if KNOWN.get(h) != f'release 07.00.{LATEST:02d}':
        sys.exit(f'the build does not have the checksum of release {LATEST} (it has {h}), nothing was flashed. Changed patch files?')
    print(f'built release 07.00.{LATEST:02d} from UGREEN 07.00.54: checksum matches')
    return path


def confirm_adapter(cur, new):
    """a note for 07.00.69; a typed confirmation only for versions nobody has tried"""
    if cur == 54 or cur in OUR_VERSIONS: return
    if cur == 69:
        if new != 69:
            print('Your adapter runs 07.00.69 (UGREEN\'s own or MastaG\'s copy with the TMDS fix). That is fine: this has been confirmed to\n'
                  f'work on an adapter that came with 69. The new image is complete, so it replaces 69 in one step. Going back to 69\n'
                  'works the same way.')
        return
    print(f'NOTE: this adapter reports {vname(cur)}, which is not a version this project knows (docs/FLASHING.md).')
    if ask('Type I UNDERSTAND to go on (any case): ') != 'I UNDERSTAND': sys.exit('cancelled: nothing was flashed')


def ask(q): return ' '.join(input(q).upper().split())
def vname(v): return 'an unknown firmware version' if v is None else f'07.00.{v:02d}'


def load_guided(name='ch7218_guided'):
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), name + '.py')
    spec = importlib.util.spec_from_file_location(name, p); m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m); return m


def setup_guided(a, title=''):
    """choose the sound device and prove that sound and keys work BEFORE anything is flashed"""
    g = load_guided()
    try: voice = g.Voice(a.audio_device, a.audio_command, a.grip_gain)
    except RuntimeError as e: sys.exit(f'--guided: {e}')
    if not a.audio_command:
        try: have = voice.sinks()
        except (OSError, ValueError, subprocess.SubprocessError) as e: sys.exit(f'--guided: cannot list the sound devices ({e})')
        if not have:
            sys.exit('--guided needs a sound device that is not HDMI, because a broken adapter carries no HDMI sound. Connect a\n'
                     'USB or Bluetooth headset or speaker, or a DualSense (its built-in speaker), and start again.')
        if a.audio_device and a.audio_device not in [n for n, _ in have]:
            sys.exit('--audio-device: not a usable device. Usable:\n' + '\n'.join(f'  {n}   ({d})' for n, d in have))
        if not voice.device:
            for i, (n, d) in enumerate(have, 1): print(f'  {i}. {d}   [{n}]')
            c = '1' if len(have) == 1 else input('Sound device for the instructions (number): ').strip()
            if not c.isdigit() or not 1 <= int(c) <= len(have): sys.exit('cancelled: nothing was flashed')
            voice.device = have[int(c) - 1][0]
    if voice.device == g.GRIPS:                  # the controller player needs these; fail loudly now, not silently mid-flash
        import shutil
        try: import numpy  # noqa: F401
        except Exception: sys.exit('--guided: the Steam Controller audio needs numpy (not installed); install it or pick another device. Nothing was flashed.')
        if not shutil.which('ffmpeg'): sys.exit('--guided: the Steam Controller audio needs ffmpeg (not found); install it or pick another device. Nothing was flashed.')
    ui = load_guided('ch7218_ui').UI(title)
    if not ui.rich: ui = None; print('Hold Ctrl for 2 seconds to go on, Escape for 3 seconds to cancel. Over SSH: type ok or stop, then Enter (not shown).')
    guide = g.Guide(voice, g.Keys(), None, ui)
    if not guide.sound_check():
        if ui: ui.leave()
        sys.exit('cancelled: nothing was flashed')
    return guide


class Hardware:
    """what the guided run needs from the adapter"""
    def __init__(self, fwu, original, new_version, quiet=False):
        self.fwu, self.original, self.new_version, self.quiet = fwu, original, new_version, quiet
        self.original_version = image_version(original)
    def present(self):
        dev, f = find_aux()
        if f is None: return False
        os.close(f); return True
    def verify(self, want): return verify(want)[0]
    def flash_original(self): return flash_bytes(self.fwu, self.original, self.quiet)


def flush_input():
    """drop what held keys left in the terminal, so it cannot answer a later question"""
    try:
        import termios
        termios.tcflush(0, termios.TCIFLUSH)
    except Exception: pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('image', nargs='?')
    ap.add_argument('--release', action='store_true', help=f'build release 07.00.{LATEST:02d} from UGREEN\'s 07.00.54 and flash it (instead of an image)')
    ap.add_argument('--base', metavar='PATH', help='UGREEN 07.00.54 for --release (default: from MastaG\'s package)')
    ap.add_argument('--stock', metavar='PATH', help='recovery copy, UGREEN 07.00.54 or 07.00.69 (default: from MastaG\'s package, 69 for an adapter on 69)')
    ap.add_argument('--flasher', help='path to ch7218_fwu')
    ap.add_argument('--allow-self-built', action='store_true', help='accept an image built by build/build.py that is not listed')
    ap.add_argument('--force-69', action='store_true', help=argparse.SUPPRESS)      # no longer needed; old instructions still work
    ap.add_argument('--guided', action='store_true', help='spoken instructions and held keys, usable with a black screen')
    ap.add_argument('--rehearse', action='store_true', help='all checks plus the --guided sound and key check, then stop: flashes nothing')
    ap.add_argument('--audio-device', metavar='SINK', help='sound device for --guided (pactl name; default: asks)')
    ap.add_argument('--audio-command', metavar='CMD', help='own player for --guided, run as your user; {file} is the sound file (Ogg Opus)')
    ap.add_argument('--grip-gain', type=float, default=1.0, metavar='G', help='loudness 0..4 for a Steam Controller used as the --guided device (default 1; ~2 is a good clear level)')
    a = ap.parse_args()
    if bool(a.image) == a.release: ap.error('give an image or --release')
    if os.geteuid() != 0: sys.exit('run as root')

    fwu = a.flasher or next((p for p in ('/usr/lib/bc250-ch7218-fw/ch7218_fwu',) if os.path.exists(p)), None)
    if not fwu:
        from shutil import which
        fwu = which('ch7218_fwu')
    if not fwu: sys.exit('ch7218_fwu not found: install MastaG\'s bc250-ch7218-fw package or give --flasher (docs/FLASHING.md)')
    if sha(open(fwu, 'rb').read()) != FWU_SHA: sys.exit(f'{fwu} is not the known UGREEN updater (SHA-256 mismatch)')
    if a.release:
        tmp = tempfile.TemporaryDirectory(prefix='ch7218-'); a.image = build_release(a.base, tmp.name)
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
    new_ver = image_version(img)
    dev, fd = find_aux()
    if fd is None: sys.exit('no CH7218 adapter found')
    cur = version(fd); os.close(fd)
    print(f'adapter {dev}: {vname(cur)}{" (UGREEN's image or a modified copy, e.g. from MastaG)" if cur in (54, 69) else ""}')
    print(f'image: {name}\n  sha256 {h}')
    confirm_adapter(cur, new_ver)
    stock = None if h == (STOCK69_SHA if cur == 69 else STOCK_SHA) else recovery_copy(a.stock, cur)
    guide = None
    if a.guided or a.rehearse:
        guide = setup_guided(a, f'CH7218 adapter update   {vname(cur)} → {vname(new_ver)}')
        flush_input()
        guide.hw = Hardware(fwu, stock or img, new_ver, bool(guide.ui))
    ui = guide.ui if guide else None
    if a.rehearse:
        if ui: ui.leave()
        sys.exit('Rehearsal done: every check passed. Nothing was flashed.')
    if ui: ui.panel(2, 'warn', 'Ready to write the firmware', [f'New: {name}, {vname(new_ver)}', f'If it fails: UGREEN {vname(image_version(stock or img))} goes back on.',
                                                              'It takes about 40 seconds. Do not unplug anything while it runs.'])
    question = 'Type FLASH to continue (any case), anything else cancels:'
    while not (ans := ui.ask(question) if ui else ask(f'Change {vname(cur)} to {vname(new_ver)}? ' + question + ' ')): pass     # an empty line is not an answer
    if ans != 'FLASH':
        if ui: ui.leave()
        sys.exit('cancelled: nothing was flashed')
    if guide: signal.signal(signal.SIGHUP, signal.SIG_IGN)      # keep going if the terminal window dies with the display
    if ui: ui.panel(2, 'hot', 'Writing the firmware', ['Do not unplug the adapter or a cable.'])
    if not (ui.during(lambda: flash(fwu, dev, a.image, True), 45, 'UGREEN\'s updater is running') if ui else flash(fwu, dev, a.image)):
        if ui: ui.leave(); print(last_output)
        sys.exit('the updater reported a failure: the old firmware is still running; do not power-cycle, retry or ask for help')
    if guide:
        r = guide.after_flash(original=stock is None or stock == img)
        flush_input()
        tell = (lambda t: ui.end(r != 'stopped', [t])) if ui else say
        tell({'new': f'OK: {vname(new_ver)} runs, the HDMI link is locked and you confirmed the picture.',
             'original': 'The original UGREEN firmware is on the adapter and you confirmed the picture.',
             'stopped': 'Stopped. See docs/FLASHING.md "Recovery" for the next steps.'}[r])
        sys.exit(0 if r != 'stopped' else 1)
    input('\nFlashed. Now power-cycle the adapter:\n'
          '  1. unplug the adapter from the BC-250\n'
          '  2. unplug the HDMI cable from the adapter\n'
          '  3. wait 5 seconds\n'
          '  4. plug both back in\n'
          'then press Enter...')
    state, seen = verify(new_ver)
    if state == 'good':
        print(f'OK: adapter answers, firmware {vname(seen)}, HDMI link locked. Check that you have a picture.'); sys.exit(0)
    print('PROBLEM: after 60 s ' + {'no_answer': 'the adapter does not answer.',
          'old_version': f'the adapter reports {vname(seen)}, not {vname(new_ver)}: it probably did not lose power.',
          'no_link': f'firmware {vname(seen)}, no locked HDMI link.'}[state])
    if stock is None: sys.exit('the image was stock already; check the cables and the display, then retry')
    if state == 'no_answer':
        sys.exit('The adapter does not answer on AUX, so it cannot be reflashed from here. Try another power cycle and another '
                 'port/cable; then run this tool again with the stock image.')
    if input(f'Flash UGREEN stock {vname(image_version(stock))} back now? [y/N] ').strip().lower() == 'y':
        if flash_bytes(fwu, stock): print('Stock flashed. Power-cycle the adapter again:\n'
                     '  1. unplug the adapter from the BC-250\n'
                     '  2. unplug the HDMI cable from the adapter\n'
                     '  3. wait 5 seconds\n'
                     '  4. plug both back in')
        else: print('Reflash failed; see docs/FLASHING.md "Recovery".')


if __name__ == '__main__': main()
