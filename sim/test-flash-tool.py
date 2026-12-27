#!/usr/bin/env python3
"""Offline test of tools/ch7218-flash.py (69 gate, recovery copy) and tools/ch7218_guided.py (--guided). No adapter, no
root, no sound; nothing is flashed.   python3 -I sim/test-flash-tool.py [FIRMWARE_DIR]
FIRMWARE_DIR: UGREEN's 54 and 69 images, default /usr/share/bc250-ch7218-fw/firmware (without them those tests are skipped)."""
import builtins, contextlib, importlib.util, io, os, sys, time, re, shutil, tempfile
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

# ---- which adapters get a question before the flash
def gate(cur, new=4, typed=None):
    asked, out = [], io.StringIO()
    def inp(q=''): asked.append(q); return typed or ''
    old, builtins.input = builtins.input, inp
    try:
        with contextlib.redirect_stdout(out): F.confirm_adapter(cur, new)
        return 'go', asked, out.getvalue()
    except SystemExit as e: return str(e), asked, out.getvalue()
    finally: builtins.input = old
check('stock 54 and our releases: no note, no question', all(gate(v) == ('go', [], '') for v in (1, 2, 3, 4, 54)))
r, q, o = gate(69); check('69: a note that it is confirmed to work, no question, no warning', r == 'go' and not q and 'confirmed to' in o and not re.search('WARN|STOP|risk|own risk', o))
check('69 onto 69: no note', gate(69, 69) == ('go', [], ''))
check('unknown version (07.00.40, 70, unreadable): needs I UNDERSTAND', all(gate(v)[0].startswith('cancelled') and gate(v, 4, ' i  understand ')[0] == 'go' for v in (40, 70, None)))

# ---- recovery copy and the whole tool, with a fake adapter
D = sys.argv[1] if len(sys.argv) > 1 else '/usr/share/bc250-ch7218-fw/firmware'
I = lambda v: os.path.join(D, f'CH7218A-IMG.G000.07.00.{v}.IMG')
if not (os.path.exists(I(54)) and os.path.exists(I(69))): print('SKIP: no firmware images in ' + D)
else:
    b54, b69 = open(I(54), 'rb').read(), open(I(69), 'rb').read()
    MOD = [v for v in ('54.nowatchdog-tmds', '54.nowatchdog-tmds+frl', '69.nowatchdog-tmds') if os.path.exists(I(v))]
    F.PKG = D.rstrip('/') + '/'
    def rec(path, cur):
        try:
            with contextlib.redirect_stdout(io.StringIO()): return F.recovery_copy(path, cur)
        except SystemExit: return None
    check('recovery copy found by itself: 69 for an adapter on 69, else 54', rec(None, 69) == b69 and all(rec(None, v) == b54 for v in (54, 3, None)))
    check('recovery copy given: 54 or 69 taken for any adapter', all(rec(I(v), c) == b for v, b in ((54, b54), (69, b69)) for c in (54, 69, 3)))
    check(f'recovery copy: original rebuilt from {len(MOD)} modified copies', MOD and all(rec(I(v), 69) == (b69 if v.startswith('69') else b54) for v in MOD))
    with tempfile.NamedTemporaryFile() as x:
        b = bytearray(b69); b[0x1000] ^= 1; n = int.from_bytes(b[:2], 'little'); b[n:n + 2] = (sum(b[2:n]) & 0xffff).to_bytes(2, 'little'); x.write(b); x.flush()
        check('recovery copy: any other change is refused, checksum right or not', rec(x.name, 69) is None and rec('/nonexistent', 54) is None)
    class Fwu(bytes): pass
    def tool(cur, args, answers, after=None):
        """run main() with everything that touches hardware replaced; returns (exit text, flashed images)"""
        flashed, run_ver = [], [cur]
        def fake_flash(fwu, dev, path, quiet=False): flashed.append(open(path, 'rb').read()); return True
        ans = iter(answers); null = os.open('/dev/null', os.O_RDONLY)
        saved = {n: getattr(F, n) for n in ('find_aux', 'version', 'flash', 'verify', 'FWU_SHA')}
        F.find_aux = lambda: ('/dev/fake', os.dup(null)); F.version = lambda f: cur; F.flash = fake_flash
        F.verify = lambda want: (after or 'good', want); F.FWU_SHA = F.sha(b'fwu')
        with tempfile.NamedTemporaryFile() as fw:
            fw.write(b'fwu'); fw.flush()
            argv, sys.argv, ge, os.geteuid, inp, builtins.input = sys.argv, ['x', *args, '--flasher', fw.name], os.geteuid, lambda: 0, builtins.input, lambda q='': next(ans)
            try:
                with contextlib.redirect_stdout(io.StringIO()): F.main()
                out = 'end'
            except SystemExit as e: out = str(e.code)
            finally: sys.argv, os.geteuid, builtins.input = argv, ge, inp; [setattr(F, n, v) for n, v in saved.items()]; os.close(null)
        return out, flashed
    check('54 -> 54 stock', tool(54, [I(54)], ['flash', '']) == ('0', [b54]))
    check('empty answers (a key still held) do not cancel, FLASH still needed', tool(54, [I(54)], ['', '', 'flash', '']) == ('0', [b54]) and tool(54, [I(54)], ['', 'x'])[1] == [])
    check('69 -> 54: one confirmation, no option needed', tool(69, [I(54)], ['FLASH', '']) == ('0', [b54]))
    check('69 -> 54: anything but FLASH flashes nothing', all(tool(69, [I(54)], [w])[1] == [] for w in ('no', 'y', 'I UNDERSTAND')))
    check('69 -> 54, no link: 69 goes back by itself', tool(69, [I(54)], ['FLASH', '', 'y'], 'no_link')[1] == [b54, b69])
    check('69 -> 54, no link, --stock 54: 54 goes back', tool(69, [I(54), '--stock', I(54)], ['FLASH', '', 'y'], 'no_link')[1] == [b54, b54])
    check('old instructions with --force-69 still work', tool(69, [I(54), '--stock', I(69), '--force-69'], ['FLASH', '']) == ('0', [b54]))
    check('unknown version: nothing without I UNDERSTAND', tool(40, [I(54)], ['FLASH'])[1] == [] and tool(40, [I(54)], ['I UNDERSTAND', 'FLASH', ''])[1] == [b54])
    check('an image and --release together, or neither: refused', tool(54, [I(54), '--release'], [])[1] == [] and tool(54, [], [])[1] == [])
    if not shutil.which('sdas8051'): print('SKIP: --release (needs sdas8051 from sdcc)')
    else:
        rel = [k for k, v in F.KNOWN.items() if v == f'release 07.00.{F.LATEST:02d}'][0]
        starts = [(c, ['--release'] + (['--base', I(b)] if b else [])) for c, b in ((54, None), (69, None), (3, None), (69, '54.nowatchdog-tmds')) if not b or b in MOD]
        res = [tool(c, a, ['FLASH', '']) for c, a in starts]
        check(f'--release from 54, 69, release 3 and a modified 54 as base: the listed release {F.LATEST} is flashed', all(o == '0' and [F.sha(x) for x in f] == [rel] for o, f in res))
        check('--release from 69, no link: 69 goes back', [F.sha(x) for x in tool(69, ['--release'], ['FLASH', '', 'y'], 'no_link')[1]] == [rel, F.STOCK69_SHA])
        check('--release with 69 as base: refused with the reason', 'built on 54' in tool(69, ['--release', '--base', I(69)], [])[0])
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
