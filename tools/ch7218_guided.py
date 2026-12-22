"""Screen-free guidance for ch7218-flash.py --guided: spoken instructions on a sound device that is not HDMI, and three
held keys, so the original firmware can be put back while the screen is black.

Keys (each must be HELD, so normal typing does nothing):  Ctrl 2 s = go on / check again,  Space 3 s = put the original
firmware back,  Escape 3 s = stop. They are read from the kernel's input devices, because the terminal can lose the
keyboard focus when the display goes away. Another key pressed during a hold cancels it (shortcuts do not count). Nothing else is looked at, nothing is stored, and the keyboard is
only read while the tool waits for you. Over SSH, type ok, revert or stop and Enter instead (what you type is not shown).
"""
import atexit, glob, json, os, pwd, select, shlex, struct, subprocess, sys, termios, time

VOICE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'voice')
GRIPS = '@grips'                                 # reserved device name: the Steam Controller's grip actuators
KEYS = {29: ('ok', 2.0), 97: ('ok', 2.0), 57: ('revert', 3.0), 1: ('stop', 3.0)}   # left Ctrl, right Ctrl, Space, Escape
# (not Enter: a held Enter repeats and answers the next question in the terminal; Ctrl alone types nothing)
WORDS = {'ok': 'ok', 'revert': 'revert', 'stop': 'stop'}
EVENT = struct.Struct('llHHi')
REPEAT = 60.0                                   # say the instructions again after this many seconds


def say(*a):
    """print that survives a terminal that went away together with the display"""
    try: print(*a, flush=True)
    except OSError: pass


def load_texts():
    t = {}
    for line in open(os.path.join(VOICE, 'clips.txt')):
        if not line.startswith('#') and ':' in line:
            k, v = line.split(':', 1); t[k.strip()] = v.strip()
    return t


# ---------- sound ----------
def grips():
    """the vendored Steam Controller player (tools/ch7218_grips.py), or None if it cannot be loaded. Detection in it
    is pure stdlib; numpy/ffmpeg are only needed once it actually plays."""
    import importlib.util
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ch7218_grips.py')
    try:
        spec = importlib.util.spec_from_file_location('ch7218_grips', p)
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
    except Exception:
        return None


def usable_sinks(sinks):
    """[(name, description)] of the real sound devices that do not depend on the adapter. HDMI/DisplayPort outputs go
    through it; virtual sinks (AC3 encoders, equalizers) usually end up in HDMI too, so only hardware counts."""
    out = []
    for s in sinks:
        p = s.get('properties', {})
        hdmi = (str(p.get('api.alsa.path', '')).startswith('hdmi') or 'hdmi' in s['name'].lower() or
                any(q.get('type') == 'HDMI' or 'hdmi' in q.get('name', '').lower() for q in s.get('ports', [])))
        if p.get('device.api') in ('alsa', 'bluez5') and not hdmi: out.append((s['name'], s.get('description', s['name'])))
    return out


class Voice:
    """plays the clips as the desktop user (root has no sound session)"""
    def __init__(self, device=None, command=None, grip_gain=1.0):
        self.device, self.command, self.proc, self.text = device, command, None, load_texts()
        self.grip_gain = grip_gain                   # loudness for the Steam Controller grips (0..4); HDMI/other sinks ignore it
        self.ui = None                               # set by ch7218-flash.py: the terminal screen (ch7218_ui.py)
        uid = int(os.environ.get('SUDO_UID') or os.environ.get('PKEXEC_UID') or 0)
        if not uid:
            uids = [int(d.split('/')[3]) for d in glob.glob('/run/user/*/pipewire-0')]
            uid = min([u for u in uids if u >= 1000], default=0)
        # No sound server is not fatal: a Steam Controller plays over HID without one (headless / SSH). Only the
        # HDMI/USB pw-play path needs the desktop session; sinks() simply won't offer those when pactl finds nothing.
        self.user = pwd.getpwuid(uid).pw_name if uid else None
        self.pre = ['runuser', '-u', self.user, '--', 'env', f'XDG_RUNTIME_DIR=/run/user/{uid}'] if (uid and os.geteuid() == 0) else []

    def sinks(self):
        r = subprocess.run(self.pre + ['pactl', '-f', 'json', 'list', 'sinks'], capture_output=True, text=True, timeout=10)
        out = usable_sinks(json.loads(r.stdout or '[]'))
        g = grips()
        if g and g.present(): out.append((GRIPS, 'Steam Controller (grips)'))
        return out

    def pick(self):
        """name of the device to use now: the chosen one, or another usable one if it went away"""
        if self.command: return 'your --audio-command'
        try: have = self.sinks()
        except (OSError, ValueError, subprocess.SubprocessError): return self.device
        names = [n for n, _ in have]
        return self.device if self.device in names else names[0] if names else None

    def play(self, clip):
        self.quiet()
        if self.ui: self.ui.show(clip, self.text[clip])
        else: say('\n' + self.text[clip])
        f, dev = os.path.join(VOICE, clip + '.opus'), self.pick()
        pre = self.pre
        if self.command: cmd = [w.replace('{file}', f) for w in shlex.split(self.command)]
        elif dev == GRIPS:
            cmd = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ch7218_grips.py'),
                   'play', f, '--gain', str(self.grip_gain)]
            pre = []                     # root opens the controller's HID node directly; no user sound session needed
        elif dev: cmd = ['pw-play', '--target', dev, f]
        else: return
        try:
            self.proc = subprocess.Popen(pre + cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL)
        except OSError as e: say(f'(sound failed: {e})')

    def quiet(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try: self.proc.wait(2)
            except subprocess.TimeoutExpired: self.proc.kill(); self.proc.wait()
        self.proc = None

    def finish(self):
        """let the current clip end"""
        if self.proc:
            try: self.proc.wait(40)
            except subprocess.TimeoutExpired: self.quiet()


# ---------- keys ----------
def is_keyboard(bits):
    """capabilities/key text from sysfs: has Ctrl, Space and Escape"""
    w = [int(x, 16) for x in bits.split()]
    return bool(w) and all(w[-1] >> k & 1 for k in (29, 57, 1))


class Holds:
    """turns key events into 'held long enough'. Uses the kernel's event times, so a hold is still seen correctly when
    the tool was busy (reading a dead adapter can block for a while)."""
    def __init__(self): self.down = {}

    def feed(self, dev, t, code, value):
        if code not in KEYS:
            if value == 1: self.down.clear()        # Ctrl+something is a shortcut, not a hold
            return None
        if value == 1: self.down[dev, code] = t
        elif value == 0:
            t0 = self.down.pop((dev, code), None)
            if t0 is not None and t - t0 >= KEYS[code][1]: return KEYS[code][0]
        return None                              # value 2 (repeat) of a key pressed before we looked does not count

    def check(self, now):
        for (_, code), t0 in self.down.items():
            if now - t0 >= KEYS[code][1]: return KEYS[code][0]
        return None

    def forget(self, dev):
        for k in [k for k in self.down if k[0] == dev]: del self.down[k]


class Keys:
    def __init__(self):
        self.fds, self.holds, self.t_scan, self.tty, self.line, self.saved = {}, Holds(), 0.0, True, b'', None
        atexit.register(self.unhush)

    def scan(self):
        self.t_scan = time.monotonic()
        for e in glob.glob('/sys/class/input/event*'):
            dev = '/dev/input/' + os.path.basename(e)
            if dev in self.fds.values(): continue
            try:
                if is_keyboard(open(e + '/device/capabilities/key').read()):
                    self.fds[os.open(dev, os.O_RDONLY | os.O_NONBLOCK)] = dev
            except (OSError, ValueError): pass

    def hush(self):
        """a held key repeats: without this every repeat of Enter scrolls the terminal by a line"""
        if self.saved is not None: return
        try:
            self.saved = termios.tcgetattr(0); t = termios.tcgetattr(0); t[3] &= ~termios.ECHO
            termios.tcsetattr(0, termios.TCSADRAIN, t)
        except (termios.error, OSError, ValueError): self.saved = None      # no terminal

    def unhush(self):
        if self.saved is None: return
        try: termios.tcsetattr(0, termios.TCSAFLUSH, self.saved)          # FLUSH: also drops the repeats that were typed
        except (termios.error, OSError): pass
        self.saved = None

    def close(self):
        self.unhush()
        for fd in self.fds: os.close(fd)
        self.fds = {}; self.holds = Holds()

    def release(self, seconds=20):
        """wait until the held key is let go, so it cannot answer whatever comes next"""
        end = time.monotonic() + seconds
        while self.holds.down and time.monotonic() < end: self.poll(0.1)

    def poll(self, seconds):
        """'ok' / 'revert' / 'stop' / None after at most `seconds`"""
        self.hush()
        if not self.fds or time.monotonic() - self.t_scan > 2: self.scan()
        watch = list(self.fds) + ([0] if self.tty else [])
        if not watch: time.sleep(seconds)
        for fd in select.select(watch, [], [], seconds)[0]:
            if fd == 0:
                try: b = os.read(0, 256)
                except OSError: b = b''
                if not b: self.tty = False; continue          # terminal gone: the held keys still work
                self.line += b
                *lines, self.line = self.line.split(b'\n')
                for l in lines:
                    w = WORDS.get(l.decode(errors='replace').strip().lower())
                    if w: return w
                continue
            try: b = os.read(fd, EVENT.size * 64)
            except BlockingIOError: continue
            except OSError:                                   # keyboard unplugged
                self.holds.forget(fd); os.close(fd); del self.fds[fd]; continue
            for i in range(0, len(b) - EVENT.size + 1, EVENT.size):
                s, us, typ, code, val = EVENT.unpack_from(b, i)
                if typ == 1:
                    r = self.holds.feed(fd, s + us / 1e6, code, val)
                    if r: return r
        return self.holds.check(time.time())

    def held(self):
        """(action, 0..1) of the key that is down right now, or (None, 0)"""
        now = time.time(); d = [(KEYS[c][0], (now - t0) / KEYS[c][1]) for (_, c), t0 in self.holds.down.items()]
        return max(d, key=lambda x: x[1]) if d else (None, 0)


# ---------- the guided run ----------
class Guide:
    """hw needs: present() -> bool, verify(version) -> 'good' | 'no_link' | 'old_version' | 'no_answer',
    flash_original() -> bool, original_version, new_version"""
    def __init__(self, voice, keys, hw, ui=None): self.v, self.k, self.hw, self.ui = voice, keys, hw, ui; self.v.ui = ui

    def key(self, accept):
        """one look at the keys; shows the hold bar, and says at once when a hold counted"""
        r = self.k.poll(0.05 if self.ui else 0.2)
        if r in accept:
            if self.ui: self.ui.got(r)
            self.v.quiet(); self.k.release(); return r
        if self.ui: a, f = self.k.held(); self.ui.hold(a if a in accept else None, f)
        return None

    def wait(self, clip, accept, watch_adapter=True):
        """say `clip` now and every minute until one of the accepted keys; 'removed' when the adapter is unplugged"""
        self.v.play(clip)
        t_say = t_look = time.monotonic(); gone = 0
        try:
            while True:
                r = self.key(accept)
                if r: return r
                now = time.monotonic()
                if now - t_say >= REPEAT: self.v.play(clip); t_say = time.monotonic()
                if watch_adapter and now - t_look >= 2:
                    gone = 0 if self.hw.present() else gone + 1
                    t_look = time.monotonic()
                    if gone >= 3: return 'removed'
        finally:
            self.v.quiet(); self.k.close()       # closing drops keys that are still held, so one hold counts once

    def sound_check(self):
        return self.wait('test', ('ok', 'stop'), watch_adapter=False) == 'ok'

    def wait_replug(self):
        """adapter unplugged: say it once, stay quiet, go on when it is back. False = the user stopped"""
        self.v.play('removed')
        t_look = time.monotonic()
        try:
            while True:
                r = self.key(('stop', 'ok'))
                if r: return r == 'ok'
                if time.monotonic() - t_look >= 2:
                    if self.hw.present(): return True
                    t_look = time.monotonic()
        finally: self.v.quiet(); self.k.close()

    def revert(self):
        """write the original firmware; False = the user stopped"""
        while True:
            self.v.play('reverting'); self.v.finish()
            if (self.ui.during(self.hw.flash_original, 45, 'writing') if self.ui else self.hw.flash_original()): return True
            if self.wait('revert_failed', ('revert', 'stop'), watch_adapter=False) == 'stop': return False

    def after_flash(self, original=False):
        """from 'the updater reported success' to the end. Returns 'new', 'original' or 'stopped'.
        original: the image just written already was the original firmware"""
        replug = True
        while True:
            if replug:
                # the adapter may come and go here, that is the point
                if self.wait('power_cycle', ('ok', 'stop'), watch_adapter=False) == 'stop': return self.stop()
            replug = False
            self.v.play('checking')
            want = self.hw.original_version if original else self.hw.new_version
            state = self.ui.during(lambda: self.hw.verify(want), 60, 'waiting for the adapter and the display link') if self.ui else self.hw.verify(want)
            if not self.ui: say('check: ' + state)
            clip = state + '_original' if original and state in ('good', 'no_link') else state
            accept = {'good': ('ok', 'revert', 'stop'), 'no_link': ('ok', 'revert', 'stop'),
                      'old_version': ('ok', 'revert', 'stop'), 'no_answer': ('ok', 'stop')}[state]
            r = self.wait(clip, accept, watch_adapter=state != 'no_answer')
            if r == 'stop': return self.stop()
            if r == 'removed':
                if not self.wait_replug(): return self.stop()
            elif r == 'revert':
                if not self.revert(): return self.stop()
                original = replug = True
            elif state == 'good':
                self.v.play('done'); self.v.finish()
                return 'original' if original else 'new'

    def stop(self):
        self.v.play('stopped'); self.v.finish()
        return 'stopped'
