"""recover_check() of tools/ch7218-watch.py with a made-up clock and adapter: when does it re-detect? No hardware, no root.
usage: python3 -I sim/test-watch-recover.py [ch7218-watch.py]"""
import os, re, sys
src = open(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'ch7218-watch.py')).read()
f = re.search(r'^def recover_check\(\):\n(?:(?:[ \t].*)?\n)+', src, re.M)[0]
def run(secs, events, echo=False):
    """events {time: {register: value}}; returns the times of the re-detects. echo: each one shakes 0x2409 like a returning sink"""
    r = {0x5df3: 0, 0x514d: 0x1e, 0x5df0: 0, 0x2409: 0x43, 0x2051: 0xf0}; hits = []; now = [0.0]; later = {}
    class T: time = staticmethod(lambda: 1000 + now[0])
    class O:
        @staticmethod
        def write(h, b):
            hits.append(round(now[0]))
            if echo: later[now[0] + 1] = {0x2409: 0xc0}; later[now[0] + 2] = {0x2409: 0xc3}
    g = dict(time=T, os=O, rd=lambda a, k=1: bytes([r.get(a, 0)] * k), out=lambda m: None, drm=lambda: 'DP-1=connected', CONN='DP-1', hp=1, settle=0,
             gu_last=None, dead=None, recov=[])
    exec(f, g)
    for i in range(int(secs * 4)):
        now[0] = i / 4
        for e in (events, later):
            for t in [t for t in e if t <= now[0]]: r.update(e[t]) if e is later else r.update(events[t]); e.pop(t) if e is later else None
        if any(t <= now[0] for t in events): events = {t: v for t, v in events.items() if t > now[0]}
        g['recover_check']()
    return hits
bad = 0
def check(name, got, want):
    global bad; bad += got != want; print('PASS' if got == want else 'FAIL', name, got, '' if got == want else f'want {want}')
G = {5: {0x5df3: 1}}; back = {3000: {0x2409: 0xc0}, 3001: {0x2409: 0xc3}}
check('TV on another input for 48 min: one re-detect, no loop', run(2850, dict(G)), [50])
check('input comes back, firmware brings the link up after 2 s: nothing more', run(3100, {**G, **back, 3003: {0x5df0: 0x1e}}), [50])
check('input comes back, firmware does not manage: 3 tries, 8 s apart', run(3200, {**G, **back}), [50, 3009, 3017, 3025])
check('  a try that works ends it', run(3200, {**G, **back, 3011: {0x5df0: 0x1e}}), [50, 3009])
check('  its own echo does not start it again', run(3400, {**G, **back}, echo=True), [50, 3009, 3017, 3025])
check('short loss, link back after 20 s: nothing', run(200, {**G, 25: {0x5df0: 0x1e}}), [])
check('never gave up: nothing', run(300, {}), [])
sys.exit(bad)
