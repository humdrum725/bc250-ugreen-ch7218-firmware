"""Terminal screen for ch7218-flash.py --guided: steps, one instruction at a time, key caps with a bar that fills while you hold.
Plain ANSI, standard library only. Without a real UTF-8 terminal (pipe, log, TERM=dumb, very small window) it prints simple lines.
  python3 tools/ch7218_ui.py            shows every screen with made-up values (no root, no adapter, no sound)
"""
import atexit, os, re, shutil, sys, textwrap, threading, time

STEPS = ['Checks', 'Sound', 'Flash', 'Restart', 'Verify', 'Picture']
C = dict(dim='38;5;245', text='38;5;255', hot='1;38;5;204', ok='1;38;5;79', warn='1;38;5;221', bad='1;38;5;203', key='1;38;5;234;48;5;252', line='38;5;61', off='38;5;240')
# what each spoken clip looks like: step, color, title, lines, {action: label}
SCREENS = {
    'test': (1, 'hot', 'Can you hear the voice?', ['If the screen goes black later, the voice tells you what to do.', 'Too quiet? Turn the volume up now. It repeats every minute.'], {'ok': 'Yes, I can hear it', 'stop': 'Cancel'}),
    'power_cycle': (3, 'hot', 'Restart the adapter', ['1  Unplug the adapter from the computer', '2  Unplug the HDMI cable from the adapter', '3  Wait 5 seconds', '4  Plug both back in'], {'ok': 'Done, both are plugged in', 'stop': 'Stop'}),
    'checking': (4, 'hot', 'Checking the adapter', ['Version, answer and display link. Up to one minute.'], {}),
    'good': (5, 'ok', 'The adapter runs and the link is up', ['Do you have a picture?'], {'ok': 'Yes, I have a picture', 'revert': 'No, black: put the original back', 'stop': 'Stop'}),
    'no_link': (5, 'bad', 'The adapter answers, but there is no display link', ['You can check again, or go back to the original firmware.'], {'ok': 'Check again', 'revert': 'Put the original firmware back', 'stop': 'Stop'}),
    'old_version': (3, 'warn', 'The new firmware is not running yet', ['The adapter probably did not lose power.', 'Unplug both ends, wait 5 seconds, plug both back in.'], {'ok': 'Done, check again', 'revert': 'Put the original firmware back', 'stop': 'Stop'}),
    'no_answer': (3, 'bad', 'The adapter does not answer', ['It cannot be repaired until it does.', 'Unplug both ends, wait 10 seconds, plug both back in.'], {'ok': 'Done, check again', 'stop': 'Stop'}),
    'removed': (4, 'warn', 'The adapter is unplugged', ['Plug it back in and the check starts by itself.'], {'ok': 'Check now', 'stop': 'Stop'}),
    'reverting': (2, 'warn', 'Putting the original firmware back', ['About one minute. Do not unplug anything.'], {}),
    'revert_failed': (2, 'bad', 'Writing the original firmware failed', ['Do not unplug the adapter.'], {'revert': 'Try again', 'stop': 'Stop'}),
    'good_original': (5, 'ok', 'The original firmware is back, the link is up', ['Do you have a picture?'], {'ok': 'Yes, I have a picture', 'revert': 'No: write it again', 'stop': 'Stop'}),
    'no_link_original': (5, 'warn', 'The original is back, but there is no display link', ['Check the HDMI cable, and that the display is on.'], {'ok': 'Check again', 'revert': 'Write it again', 'stop': 'Stop'}),
    'done': (6, 'ok', 'All done', ['The adapter is working.'], {}), 'stopped': (5, 'warn', 'Stopped', ['Nothing more will be changed.'], {})}
CAPS = {'ok': ('Ctrl', 2.0), 'revert': ('Space', 3.0), 'stop': ('Esc', 3.0)}
W = 74
plain_len = lambda s: len(re.sub(r'\x1b\[[0-9;]*m', '', s))


class UI:
    def __init__(self, title='', force=None):
        self.title, self.step, self.t0 = title, 0, time.time(); self.cur = None; self.last = None; self.alt = False; self.lock = threading.RLock()
        size = shutil.get_terminal_size((80, 24))
        self.rich = force if force is not None else bool(sys.stdout.isatty() and 'utf' in (sys.stdout.encoding or '').lower() and
                                                      os.environ.get('TERM', 'dumb') != 'dumb' and size.columns >= W + 2 and size.lines >= 20)
        self.color = not os.environ.get('NO_COLOR')
        atexit.register(self.leave)

    def c(self, name, s): return f'\x1b[{C[name]}m{s}\x1b[0m' if self.color else s
    def out(self, s):
        try: sys.stdout.write(s); sys.stdout.flush()
        except (OSError, ValueError): pass                 # the terminal can go away with the display

    def enter(self):
        if self.rich and not self.alt: self.out('\x1b[?1049h\x1b[?25l'); self.alt = True; self.last = None
    def leave(self):
        if self.alt: self.out('\x1b[?25h\x1b[?1049l'); self.alt = False

    # ---- one screen
    def show(self, clip, text=''):
        step, color, title, lines, keys = SCREENS[clip]; self.panel(step, color, title, lines, keys, text or title)
    def panel(self, step, color, title, lines, keys=None, text=''):
        with self.lock: self.step, self.cur = step, dict(color=color, title=title, lines=lines, keys=keys or {}, bar=None, hold=None, note='', got=None)
        if not self.rich: self.out('\n' + (text or '\n'.join([title, *lines])) + '\n'); return
        self.enter(); self.draw()
    def bar(self, frac, note=''):
        if self.cur: self.cur['bar'], self.cur['note'] = frac, note; self.draw()
    def hold(self, action, frac):
        """called while keys are read: fills the bar of the key that is held right now"""
        if self.cur and self.cur['got'] is None: self.cur['hold'] = (action, max(0.0, min(1.0, frac))) if action else None; self.draw()
    def got(self, action):
        if self.cur: self.cur['got'] = action; self.draw()

    def draw(self):
        if not self.rich or not self.cur: return
        with self.lock:
            s, n = self.cur, len(STEPS); L = []; add = lambda t='': L.append('  ' + t)
            head = ''.join(self.c('ok' if i < self.step else 'hot' if i == self.step else 'off', ('✔ ' if i < self.step else '● ' if i == self.step else '○ ') + x) + ('' if i == n - 1 else '   ') for i, x in enumerate(STEPS))
            add(head); add(self.c('line', '─' * (W - 6))); add(); add(self.c(s['color'], '▌ ' + s['title'])); add()
            for l in s['lines']:
                for x in textwrap.wrap(l, W - 10) or ['']: add('  ' + self.c('text', x))
            add()
            if s['bar'] is not None:
                w = W - 18; f = int(w * s['bar'] + .5); add('  ' + self.c('hot', '█' * f) + self.c('off', '░' * (w - f)) + self.c('dim', f' {int(s["bar"] * 100):3d}%'))
                add('  ' + self.c('dim', '⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏'[int(time.time() * 8) % 10] + ' ' + s['note']))
            for a, label in s['keys'].items():
                cap, secs = CAPS[a]; g = s['got'] == a; on = s['hold'] and s['hold'][0] == a; f = 12 if g else int(12 * s['hold'][1] + .5) if on else 0
                line = self.c('key', f' {cap:^5} ') + ' ' + self.c('dim', f'hold {secs:.0f} s ') + self.c('ok' if g else 'hot' if on else 'off', '━' * f) + self.c('off', '─' * (12 - f)) + '  '
                add(line + (self.c('ok', '✔ got it, let go') if g else self.c('text' if a == 'ok' else 'dim', label))); add()
            while len(L) < 17: add()
            name = f' {self.title} '; top = self.c('line', '╭─') + self.c('hot', name) + self.c('line', '─' * (W - 2 - len(name)) + '╮')
            body = [self.c('line', '│') + x + ' ' * max(0, W - 1 - plain_len(x)) + self.c('line', '│') for x in L]
            frame = '\x1b[H' + '\r\n'.join('\x1b[K' + x for x in ['', top, *body, self.c('line', '╰' + '─' * (W - 1) + '╯')]) + '\x1b[J'
            if frame != self.last: self.last = frame; self.out(frame)

    # ---- helpers
    def during(self, fn, seconds, note):
        """run fn while a bar moves; the bar is an estimate and waits at 97 % until fn is really done"""
        if not self.rich: return fn()
        res = {}
        def go():
            try: res['v'] = fn()
            except BaseException as e: res['e'] = e
        t = threading.Thread(target=go); t.start(); t0 = time.time()
        while t.is_alive(): d = time.time() - t0; self.bar(min(.97, d / seconds), f'{note}  {int(d)} s'); t.join(.12)
        if 'e' in res: raise res['e']
        self.bar(1.0, 'finished'); time.sleep(.3); return res['v']
    def ask(self, q):
        """a typed answer below the box"""
        if self.rich: self.draw(); self.out('\x1b[?25h\r\n\r\n  ' + self.c('warn', q) + ' ')
        else: self.out(q + ' ')
        try: return ' '.join(input().upper().split())
        finally:
            self.last = None
            if self.rich: self.out('\x1b[?25l')
    def end(self, ok, lines):
        """back to the normal terminal; the result stays there to read"""
        self.leave(); m = ('✔ ' if ok else '! ') if self.rich else ''
        self.out('\n' + '\n'.join((self.c('ok' if ok else 'warn', m + lines[0]) if self.rich else lines[0],) + tuple('  ' + l for l in lines[1:])) + '\n\n')


def demo():
    u = UI('CH7218 adapter update   07.00.01 → 07.00.47'); q = 0.02 if '--fast' in sys.argv else 1.0
    def hold(a, dur):
        for i in range(21): u.hold(a, i / 20); time.sleep(dur / 20 * q)
        u.got(a); time.sleep(.7 * q)
    u.show('test'); time.sleep(1.5 * q); hold('ok', 2)
    u.panel(2, 'warn', 'Ready to write the firmware', ['Image: test image (made up)', 'If it fails: UGREEN 07.00.54 goes back on.', 'Takes about 40 seconds. Do not unplug anything while it runs.']); time.sleep(2 * q)
    u.panel(2, 'hot', 'Writing the firmware', ['Do not unplug anything.']); u.during(lambda: time.sleep(5 * q), 5 * q, 'UGREEN updater is running')
    u.show('power_cycle'); time.sleep(2 * q); hold('ok', 2); u.show('checking'); u.during(lambda: time.sleep(3 * q), 6 * q, 'waiting for the link'); u.show('no_link'); time.sleep(2 * q); u.hold('revert', .5); time.sleep(1 * q)
    u.show('good'); time.sleep(2 * q); hold('ok', 2); u.show('done'); time.sleep(1.5 * q); u.end(True, ['Demo finished. Nothing was touched.'])

if __name__ == '__main__': demo()
