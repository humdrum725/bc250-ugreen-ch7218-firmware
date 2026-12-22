#!/usr/bin/env python3
"""Offline test of tools/ch7218-flash.py (69 gate, recovery copy) and tools/ch7218_guided.py (--guided). No adapter, no
root, no sound; nothing is flashed.   python3 -I sim/test-flash-tool.py [FIRMWARE_DIR]
FIRMWARE_DIR: UGREEN's 54 and 69 images, default /usr/share/bc250-ch7218-fw/firmware (without them those tests are skipped)."""
import builtins, contextlib, importlib.util, io, os, sys, time
T = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools')
def load(name, f):
    s = importlib.util.spec_from_file_location(name, os.path.join(T, f)); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
F, G = load('flash', 'ch7218-flash.py'), load('guided', 'ch7218_guided.py')
bad = 0
def check(name, ok):
    global bad
    print(('PASS ' if ok else 'FAIL ') + name); bad += not ok

# ---- voice clips and sound devices
t = G.load_texts()
check('every text has its clip and every clip its text', set(t) == {f[:-5] for f in os.listdir(G.VOICE) if f.endswith('.opus')})
S = lambda name, api='alsa', path='', ports=(): {'name': name, 'description': name, 'ports': [{'name': p, 'type': y} for p, y in ports],
                                               'properties': {'device.api': api, 'api.alsa.path': path} if api else {}}
u = G.usable_sinks([S('alsa_output.pci-1.hdmi-surround71', path='hdmi:1', ports=[('hdmi-output-0', 'HDMI')]), S('ac3', api=None),
                    S('alsa_output.usb-DualSense', path='front:2'), S('bluez_output.X', api='bluez5'), S('alsa_output.pro-3', ports=[('p', 'HDMI')])])
check('HDMI and virtual outputs are not offered', [n for n, _ in u] == ['alsa_output.usb-DualSense', 'bluez_output.X'])

# ---- keys
check('keyboard recognized', G.is_keyboard('30000 0 0 e080ffdf01cfffff fffffffffffffffe') and not G.is_keyboard('8000 10000000000000 0') and not G.is_keyboard('0'))
h = G.Holds()
check('short press does nothing', h.feed(1, 10, 57, 1) is None and h.check(12) is None and h.feed(1, 12.5, 57, 0) is None and h.check(99) is None)
h.feed(1, 10, 57, 1); check('space held 3 s = revert', h.check(13) == 'revert')
h = G.Holds(); h.feed(1, 10, 29, 1); check('hold seen late, after a blocked read', h.feed(1, 12.1, 29, 0) == 'ok')
h = G.Holds(); check('repeat of an older press is ignored', h.feed(1, 10, 29, 2) is None and h.check(99) is None)
h.feed(1, 10, 30, 1); check('other keys are ignored', not h.down)
h.feed(1, 10, 28, 1); check('Enter is not a hold key', not h.down)
h.feed(1, 10, 29, 1); h.feed(1, 10.5, 46, 1); check('Ctrl+C held is a shortcut, not a hold', h.check(20) is None)
r, w = os.pipe(); os.set_blocking(r, False); k = G.Keys(); k.scan = lambda: None; k.tty = False; k.t_scan = time.monotonic() + 1e9; k.fds = {r: 'kbd'}
now = time.time(); ev = lambda ts, c, v: G.EVENT.pack(int(ts), int(ts % 1 * 1e6), 1, c, v)
os.write(w, ev(now - 5, 57, 1) + ev(now - 1, 57, 0)); check('kernel event stream decoded', k.poll(0) == 'revert')
os.write(w, ev(now, 1, 1)); os.close(w); check('keyboard unplugged while held: no trigger', [k.poll(0) for _ in range(2)] == [None, None] )

# ---- the tool goes on only after the key is let go
r, w = os.pipe(); os.set_blocking(r, False); k = G.Keys(); k.scan = lambda: None; k.tty = False; k.t_scan = time.monotonic() + 1e9; k.fds = {r: 'kbd'}
now = time.time(); os.write(w, ev(now - 3, 29, 1)); got = k.poll(0)
import threading; threading.Timer(0.6, lambda: os.write(w, ev(time.time(), 29, 0))).start(); t0 = time.monotonic(); k.release(5); d = time.monotonic() - t0
check('hold accepted, then waits for the release', got == 'ok' and 0.4 < d < 2 and not k.holds.down)

# ---- held keys must not scroll the terminal
import pty, termios
sys.stdout.flush(); pid, fd = pty.fork()
if pid == 0:
    kk = G.Keys(); kk.scan = lambda: setattr(kk, 't_scan', time.monotonic()); print('READY', flush=True); e = time.time() + 1.5; got = None
    while time.time() < e and not got: got = kk.poll(0.05)
    kk.close(); print('GOT', got, bool(termios.tcgetattr(0)[3] & termios.ECHO), flush=True); os._exit(0)
buf = b''
while b'READY' not in buf: buf += os.read(fd, 999)
time.sleep(.2); os.write(fd, b'\n' * 60 + b' ' * 60 + b'\n'); time.sleep(.3); os.write(fd, b'ok\n')
try:
    while b'GOT' not in buf or not buf.endswith(b'\n'): buf += os.read(fd, 999)
except OSError: pass
os.waitpid(pid, 0)
check('60 repeats of a held key: nothing printed, typed ok still works, echo restored', b'GOT ok True' in buf and buf.count(b'\n') <= 2)

# ---- the guided run: scripted keys and adapter
class Voice:
    def __init__(s): s.said = []
    def play(s, c): t[c]; s.said.append(c)
    def quiet(s): pass
    finish = quiet
class Keys:
    def __init__(s, *ks): s.ks = list(ks)
    def poll(s, sec):
        if not s.ks: raise AssertionError('script ran out')
        return s.ks.pop(0)
    def close(s): pass
    def release(s): pass
class HW:
    new_version, original_version = 1, 54
    def __init__(s, states, reverts=(), present=()): s.states, s.reverts, s.pres, s.asked, s.flashed = list(states), list(reverts), list(present), [], 0
    def verify(s, v): s.asked.append(v); return s.states.pop(0)
    def flash_original(s): s.flashed += 1; return s.reverts.pop(0)
    def present(s): return s.pres.pop(0) if s.pres else True
G.say = F.say = lambda *a: None
class Clock:                                    # every look at the clock takes 1 s: no real waiting
    n = 0.0
    def monotonic(s): s.n += 1; return s.n
    time = staticmethod(time.time); sleep = staticmethod(lambda s: None)
G.time = Clock()
def run(keys, hw, **kw):
    v = Voice(); return G.Guide(v, Keys(*keys), hw).after_flash(**kw), v.said, hw
r, s, _ = run(['ok', 'ok'], HW(['good'])); check('good flash', r == 'new' and s == ['power_cycle', 'checking', 'good', 'done'])
r, s, w_ = run(['ok', 'revert', 'ok', 'ok'], HW(['no_link', 'good'], [True]))
check('no link -> space -> original back, checked against the original version', r == 'original' and w_.asked == [1, 54] and w_.flashed == 1 and
      s == ['power_cycle', 'checking', 'no_link', 'reverting', 'power_cycle', 'checking', 'good_original', 'done'])
r, s, w_ = run(['ok', 'revert', 'ok', 'ok'], HW(['good', 'good'], [True])); check('link up but black screen -> space -> original back', r == 'original' and w_.flashed == 1)
r, s, w_ = run(['ok', 'revert', 'ok', 'ok', 'ok'], HW(['no_answer', 'good'])); check('dead adapter: no flash attempt, retry after replug', r == 'new' and w_.flashed == 0 and 'no_answer' in s)
r, s, w_ = run(['ok', 'revert', 'revert', 'ok', 'ok'], HW(['no_link', 'good'], [False, True])); check('failed revert can be retried', r == 'original' and w_.flashed == 2)
r, s, w_ = run(['ok', 'revert', 'stop'], HW(['no_link'], [False])); check('failed revert can be stopped', r == 'stopped' and s[-1] == 'stopped')
r, s, _ = run(['ok', 'ok', 'ok'], HW(['old_version', 'good'])); check('no power loss: told so, checked again', r == 'new' and 'old_version' in s)
r, s, _ = run(['ok'] + [None] * 60 + ['ok'], HW(['no_link', 'good'], present=[False] * 6 + [True])); check('unplugged: said once, resumes when back', r == 'new' and s.count('removed') == 1)
r, s, _ = run([None] * 200 + ['stop'], HW([])); check('instructions repeat', r == 'stopped' and s.count('power_cycle') >= 3)
r, s, w_ = run(['ok', 'ok'], HW(['good']), original=True); check('flashing stock itself', r == 'original' and w_.asked == [54])

# ---- Steam Controller grips offered as a non-HDMI device (vendored ch7218_grips.py)
gm = G.grips()
check('grips module loads with present()/play()/active()', gm is not None and all(hasattr(gm, n) for n in ('present', 'play', 'active', 'candidates')))
sub_run, sub_popen, real_grips = G.subprocess.run, G.subprocess.Popen, G.grips
G.subprocess.run = lambda *a, **k: type('R', (), {'stdout': '[]'})()      # pactl: no sinks
V = object.__new__(G.Voice); V.pre = ['runuser', 'x']; V.device = None; V.command = None; V.proc = None; V.ui = None; V.text = t; V.grip_gain = 2.0
G.grips = lambda: type('M', (), {'present': staticmethod(lambda: True)})()
check('controller offered when present and pactl has nothing', V.sinks() == [(G.GRIPS, 'Steam Controller (grips)')])
G.grips = lambda: type('M', (), {'present': staticmethod(lambda: False)})()
check('controller not offered when it is off', V.sinks() == [])
cap = {}
G.subprocess.Popen = lambda argv, **k: cap.setdefault('argv', argv) or type('P', (), {'poll': lambda s: None})()
V.device = G.GRIPS; V.pick = lambda: G.GRIPS; V.play('power_cycle')
G.subprocess.run, G.subprocess.Popen, G.grips = sub_run, sub_popen, real_grips
check('controller clip -> ch7218_grips.py play, as root (no runuser prefix, HDMI sink path skipped), --grip-gain passed',
      cap.get('argv', [None])[0] == sys.executable and os.path.basename(cap['argv'][1]) == 'ch7218_grips.py'
      and cap['argv'][2] == 'play' and cap['argv'][3].endswith('power_cycle.opus') and 'runuser' not in cap['argv']
      and cap['argv'][cap['argv'].index('--gain') + 1] == '2.0')

# ---- the terminal screen: every clip has a screen, every accepted key a label; a hold answers at once, before the release
U = load('ui', 'ch7218_ui.py'); check('every clip has a screen', set(U.SCREENS) == set(t))
class Rec:
    rich = True
    def __init__(s): s.log = []
    def show(s, c, x=''): s.log.append(c)
    def hold(s, a, f): s.log.append(('hold', a))
    def got(s, a): s.log.append(('got', a))
    def during(s, fn, sec, note): s.log.append('bar'); return fn()
class LateKeys(Keys):
    def held(s): return ('ok', .5)
    def release(s): rec.log.append('released')
rec = Rec(); vv = Voice(); vv.ui = None
r = G.Guide(vv, LateKeys(None, 'ok', 'ok'), HW(['good']), rec).after_flash(); i = rec.log.index(('got', 'ok'))
check('hold is confirmed on screen before the key is let go', r == 'new' and ('hold', 'ok') in rec.log[:i] and rec.log[i + 1] == 'released')
for clip, keys in (('good', ('ok', 'revert', 'stop')), ('no_link', ('ok', 'revert', 'stop')), ('old_version', ('ok', 'revert', 'stop')), ('no_answer', ('ok', 'stop')), ('revert_failed', ('revert', 'stop')), ('power_cycle', ('ok', 'stop'))):
    if set(U.SCREENS[clip][4]) != set(keys): check(f'keys on screen {clip}', False)
uu = U.UI('t', force=True); uu.color = False; got = []; uu.out = got.append
for c in U.SCREENS: uu.show(c)
fr = [x for x in got if '╭' in x]; wide = {len(l) for x in fr for l in x.replace('\x1b[H', '').replace('\x1b[J', '').replace('\x1b[K', '').split('\r\n') if l}
check('all screens drawn, every line equally wide', len(fr) >= len(U.SCREENS) and len(wide) == 1); uu.alt = False

# ---- the 69 gate
def gate(cur, sha, force, typed=None):
    asked = []
    def inp(q=''): asked.append(q); return typed or ''
    old, builtins.input = builtins.input, inp
    try:
        with contextlib.redirect_stdout(io.StringIO()): F.confirm_adapter(cur, sha, force)
        return 'go', asked
    except SystemExit as e: return str(e), asked
    finally: builtins.input = old
check('stock 54 and our releases: no extra question', all(gate(v, 'x', False) == ('go', []) for v in (1, 2, 54)))
check('unknown in-range version (e.g. 07.00.40): warns, needs I UNDERSTAND', gate(40, 'x', False)[0].startswith('cancelled') and gate(40, 'x', False, 'I UNDERSTAND')[0] == 'go')
r, q = gate(69, 'x', False, F.STATEMENT_69); check('69 without --force-69: refused, not even asked', r.startswith('STOP') and not q)
check('69 forced, statement typed (any case/spacing)', gate(69, 'x', True, ' hardware may differ  and 69 is not tested ')[0] == 'go')
check('69 forced, anything else: cancelled', all(gate(69, 'x', True, w).__getitem__(0).startswith('cancelled') for w in ('', 'y', 'FLASH', 'I UNDERSTAND')))
check('--force-69 does not open other versions', gate(70, 'x', True, F.STATEMENT_69)[0].startswith('cancelled') and gate(None, 'x', True, '')[0].startswith('cancelled'))
check('69 stock onto 69: no gate', gate(69, F.STOCK69_SHA, False) == ('go', []))

# ---- recovery copy and the whole tool, with a fake adapter
D = sys.argv[1] if len(sys.argv) > 1 else '/usr/share/bc250-ch7218-fw/firmware'
I = lambda v: os.path.join(D, f'CH7218A-IMG.G000.07.00.{v}.IMG')
if not (os.path.exists(I(54)) and os.path.exists(I(69))): print('SKIP: no firmware images in ' + D)
else:
    b54, b69 = open(I(54), 'rb').read(), open(I(69), 'rb').read()
    def rec(v, need):
        try: return F.recovery_copy(I(v), need)
        except SystemExit: return None
    check('recovery copy: 69 adapter takes only 69', rec(69, True) == b69 and rec(54, True) is None)
    check('recovery copy: 54 and modified 54', rec(54, False) == b54 and (not os.path.exists(I('54.nowatchdog-tmds')) or rec('54.nowatchdog-tmds', False) == b54))
    class Fwu(bytes): pass
    def tool(cur, args, answers, after=None):
        """run main() with everything that touches hardware replaced; returns (exit text, flashed images)"""
        flashed, run_ver = [], [cur]
        def fake_flash(fwu, dev, path, quiet=False): flashed.append(open(path, 'rb').read()); return True
        ans = iter(answers); null = os.open('/dev/null', os.O_RDONLY)
        saved = {n: getattr(F, n) for n in ('find_aux', 'version', 'flash', 'verify', 'FWU_SHA')}
        F.find_aux = lambda: ('/dev/fake', os.dup(null)); F.version = lambda f: cur; F.flash = fake_flash
        F.verify = lambda want: (after or 'good', want); F.FWU_SHA = F.sha(b'fwu')
        import tempfile
        with tempfile.NamedTemporaryFile() as fw:
            fw.write(b'fwu'); fw.flush()
            argv, sys.argv, ge, os.geteuid, inp, builtins.input = sys.argv, ['x', *args, '--flasher', fw.name], os.geteuid, lambda: 0, builtins.input, lambda q='': next(ans)
            try:
                with contextlib.redirect_stdout(io.StringIO()): F.main()
                out = 'end'
            except SystemExit as e: out = str(e.code)
            finally: sys.argv, os.geteuid, builtins.input = argv, ge, inp; [setattr(F, n, v) for n, v in saved.items()]; os.close(null)
        return out, flashed
    ST = F.STATEMENT_69
    check('54 -> 54 stock', tool(54, [I(54)], ['flash', '']) == ('0', [b54]))
    check('69 without force: nothing flashed', tool(69, [I(54), '--stock', I(69)], [])[1] == [])
    check('69 forced but 54 as recovery copy: nothing flashed', tool(69, [I(54), '--stock', I(54), '--force-69'], [ST])[1] == [])
    check('69 forced without --stock: nothing flashed', '69' in tool(69, [I(54), '--force-69'], [ST])[0] and tool(69, [I(54), '--force-69'], [ST])[1] == [])
    check('empty answers (a key still held) do not cancel, FLASH still needed', tool(54, [I(54)], ['', '', 'flash', '']) == ('0', [b54]) and tool(54, [I(54)], ['', 'x'])[1] == [])
    check('69 forced, typed statement but not FLASH: nothing flashed', tool(69, [I(54), '--stock', I(69), '--force-69'], [ST, 'no'])[1] == [])
    check('69 forced, both typed: flashed', tool(69, [I(54), '--stock', I(69), '--force-69'], [ST, 'FLASH', '']) == ('0', [b54]))
    check('69 forced, no link: 69 goes back, not 54', tool(69, [I(54), '--stock', I(69), '--force-69'], [ST, 'FLASH', '', 'y'], 'no_link')[1] == [b54, b69])
    class G2:
        class Voice:
            def __init__(s, *a): s.device = None
            def sinks(s): return []
    old, F.load_guided = F.load_guided, lambda n='': U if n == 'ch7218_ui' else G2
    r = tool(54, [I(69), '--stock', I(54), '--guided'], []); F.load_guided = old
    check('--guided without a non-HDMI device: refused before flashing', 'not HDMI' in r[0] and r[1] == [])
    # guided, end to end: no link after the flash, held space puts the original back
    for args, want, end in ((['--guided'], [b69, b54], '0'), (['--rehearse'], [], 'Rehearsal')):
        gd = load('g3', 'ch7218_guided.py'); v = Voice(); v.device = 'usb'; v.sinks = lambda: [('usb', 'USB')]; gd.say = lambda *a: None
        gd.Voice = lambda *a: v; gd.Keys = lambda: Keys('ok', 'ok', 'revert', 'ok', 'ok'); F.load_guided = lambda n='': U if n == 'ch7218_ui' else gd
        st = iter(['no_link', 'good']); sv = F.Hardware.verify; F.Hardware.verify = lambda s, w: next(st)
        r = tool(54, [I(69), '--stock', I(54)] + args, ['flash']); F.load_guided = old; F.Hardware.verify = sv
        check(f'{args[0]} end to end', r[1] == want and r[0].startswith(end))
print('ALL PASS' if not bad else f'{bad} FAILED'); sys.exit(bool(bad))
