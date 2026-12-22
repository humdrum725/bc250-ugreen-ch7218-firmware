"""ch7218_grips.py: play a sound file on a Steam Controller (2026)'s grip actuators, as a non-HDMI output for
ch7218-flash.py --guided. A CH7218 flash blacks out HDMI, so the spoken instructions need a device that does not go
through the adapter; the controller's grips carry speech well and the flasher already runs as root, which can open the
controller's /dev/hidraw node directly (no sound server needed).

Vendored from this project's grip-audio work (side-projects/grip-audio, 2026-12-10). Wire protocol and speech shaping
are the same as Kyty's src/libs/steamGripHaptics.cpp (MastaG, from RenHDrum's research):
  report 0x86 [0x86, op, channel, format]   grip PCM mode: op 2 on / 1 off; channels 2 and 5 = the grips; format 8 = 8 kHz
  report 0x89 [0x89, 61, 2, 61 mu-law samples]        puck (28DE:1304): 8 kHz mono to both grips
  report 0x88 [0x88, 31, 31 mu-law left, 31 right]    USB cable (28DE:1302): 8 kHz stereo (same sound both sides here)
PCM mode is re-sent every 3 s (Steam or a power cycle can switch it off) and switched off at the end.

  python3 ch7218_grips.py play FILE [--gain 0..4] [--node /dev/hidrawN]   stream FILE until it ends or SIGTERM/Ctrl+C
  python3 ch7218_grips.py detect                                          print the live controller node, or nothing
  python3 ch7218_grips.py off                                             switch every controller's grip mode off
Needs numpy (shaping/encode) and ffmpeg (decode). Importable: present(), active() for ch7218_guided.py.
"""
import glob, math, os, signal, subprocess, sys, time

VALVE, USB, PUCK = 0x28DE, 0x1302, 0x1304
RATE, FORMAT, REFRESH = 8000, 8, 3.0


# ---- device ----------------------------------------------------------------------------------------------------
def candidates():
    """[(node, pid)] of every Steam Controller (2026) grip-capable hidraw node (0x88 report in its descriptor)."""
    out = []
    for h in sorted(glob.glob('/sys/class/hidraw/hidraw*')):
        try:
            ue = open(h + '/device/uevent').read()
            desc = open(h + '/device/report_descriptor', 'rb').read()
        except OSError:
            continue
        for pid in (USB, PUCK):
            if f'HID_ID=0003:0000{VALVE:04X}:0000{pid:04X}' in ue and b'\x85\x88' in desc:
                out.append(('/dev/' + os.path.basename(h), pid))
    return out


def active():
    """(node, pid) of the controller that is actually switched on, or None. The puck has one node per pairing slot;
    only the slot with a controller sends input reports, so the live one is the node with traffic."""
    best, best_n = None, 0
    for node, pid in candidates():
        try:
            fd = os.open(node, os.O_RDONLY | os.O_NONBLOCK)
        except OSError:
            continue
        n, end = 0, time.monotonic() + 0.3
        while time.monotonic() < end:
            try:
                n += bool(os.read(fd, 128))
            except BlockingIOError:
                time.sleep(0.002)
        os.close(fd)
        if n > best_n:
            best, best_n = (node, pid), n
    return best


def present():
    """True when a switched-on controller is here to speak through."""
    return active() is not None


# ---- shaping (as Kyty's SpeechFilter: the grips are 20-30 dB weaker below ~1.1 kHz than at 1.2-2.6 kHz) ---------
class Biquad:
    def __init__(self, b, a):
        self.b0, self.b1, self.b2 = (x / a[0] for x in b)
        self.a1, self.a2 = a[1] / a[0], a[2] / a[0]
        self.x1 = self.x2 = self.y1 = self.y2 = 0.0

    @classmethod
    def highpass(cls, fs, f0, q=0.707):
        w = 2 * math.pi * f0 / fs; c = math.cos(w); al = math.sin(w) / (2 * q)
        return cls(((1 + c) / 2, -(1 + c), (1 + c) / 2), (1 + al, -2 * c, 1 - al))

    @classmethod
    def lowpass(cls, fs, f0, q=0.707):
        w = 2 * math.pi * f0 / fs; c = math.cos(w); al = math.sin(w) / (2 * q)
        return cls(((1 - c) / 2, 1 - c, (1 - c) / 2), (1 + al, -2 * c, 1 - al))

    @classmethod
    def highshelf(cls, fs, f0, db):
        A = 10 ** (db / 40); w = 2 * math.pi * f0 / fs; c = math.cos(w)
        sa = 2 * math.sqrt(A) * math.sin(w) / 2 * math.sqrt(2)
        return cls((A * ((A + 1) + (A - 1) * c + sa), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - sa)),
                   ((A + 1) - (A - 1) * c + sa, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - sa))

    def run(self, x):
        y = self.b0 * x + self.b1 * self.x1 + self.b2 * self.x2 - self.a1 * self.y1 - self.a2 * self.y2
        self.x2, self.x1, self.y2, self.y1 = self.x1, x, self.y1, y if math.isfinite(y) else 0.0
        return self.y1


class Shaper:
    """speech: HP 300 Hz x2, +12 dB shelf from 1.2 kHz, 4:1 compressor above -26 dBFS with make-up, LP 3.6 kHz."""
    def __init__(self, fs):
        self.chain = [Biquad.highpass(fs, 300), Biquad.highpass(fs, 300), Biquad.highshelf(fs, 1200, 12)]
        self.lp = Biquad.lowpass(fs, 0.45 * fs)
        self.att, self.rel, self.env = math.exp(-1 / (0.005 * fs)), math.exp(-1 / (0.150 * fs)), 0.0

    def run(self, block):
        import numpy as np
        out = np.empty(len(block))
        for i, x in enumerate(block.tolist()):
            for f in self.chain:
                x = f.run(x)
            lv = abs(x)
            self.env = self.att * self.env + (1 - self.att) * lv if lv > self.env else self.rel * self.env + (1 - self.rel) * lv
            g = (0.05 / self.env) ** 0.75 if self.env > 0.05 else 1.0
            out[i] = self.lp.run(x * g * 4.0)
        return out


def mulaw(x):
    """G.711 mu-law, vectorised; same bytes as Kyty's MulawEncode."""
    import numpy as np
    s = np.rint(np.clip(x, -1, 1) * 32767).astype(np.int32)
    sign = np.where(s < 0, 0x80, 0)
    s = np.minimum(np.abs(s), 32635) + 0x84
    exp = np.clip(np.floor(np.log2(s)).astype(np.int32) - 7, 0, 7)
    mant = (s >> (exp + 3)) & 0x0F
    return (~(sign | (exp << 4) | mant) & 0xFF).astype(np.uint8)


def src_file(path):
    """float32 mono blocks at 8 kHz, decoded by ffmpeg."""
    import numpy as np
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(RATE), '-f', 'f32le', '-'],
                         stdout=subprocess.PIPE)
    try:
        while (b := p.stdout.read(4 * 488)):
            yield np.frombuffer(b[:len(b) // 4 * 4], np.float32)
    finally:
        p.kill()
        try: p.wait(timeout=2)
        except Exception: pass


# ---- player ----------------------------------------------------------------------------------------------------
def play(path, gain=1.0, node=None):
    """Stream `path` to the controller grips until it ends or a signal arrives. Returns True if a controller played it."""
    import numpy as np
    gain = min(max(gain, 0.0), 4.0)
    found = (node, next((p for n, p in candidates() if n == node), PUCK)) if node else active()
    if not found:
        return False
    path_node, pid = found
    mono = pid == PUCK
    per = 61 if mono else 31
    try:
        fd = os.open(path_node, os.O_RDWR)
    except OSError:
        return False

    def write(b):
        try:
            os.write(fd, bytes(b) + bytes(64 - len(b)))
            return True
        except OSError:
            return False

    def mode(op):
        for ch in ((2,) if mono else (2, 5)):
            write([0x86, op, ch, FORMAT])

    stop = []
    old = {s: signal.signal(s, lambda *_: stop.append(1)) for s in (signal.SIGINT, signal.SIGTERM)}
    shaper = Shaper(RATE)
    period = per / RATE
    buf = np.zeros(0)
    mode(1); time.sleep(0.01); mode(2); last_on = time.monotonic()
    nxt = time.monotonic()
    try:
        for block in src_file(path):
            if stop:
                break
            buf = np.concatenate([buf, shaper.run(block.astype(np.float64)) * gain])
            while len(buf) >= per and not stop:
                chunk, buf = buf[:per], buf[per:]
                enc = mulaw(chunk).tolist()
                rep = [0x89, per, 2] + enc if mono else [0x88, per] + enc + enc
                now = time.monotonic()
                if now - last_on >= REFRESH:
                    mode(2); last_on = now
                if not write(rep):          # controller gone: stop now instead of playing out the rest to nothing
                    stop.append(1); break
                nxt += period
                d = nxt - time.monotonic()
                if d > 0:
                    time.sleep(d)
                elif d < -0.1:
                    nxt = time.monotonic()      # stalled: resync instead of bursting
        if not stop:
            time.sleep(0.12)                    # let the controller's ~80 ms buffer play out
    finally:
        mode(1)
        os.close(fd)
        for s, h in old.items():
            signal.signal(s, h)
    return True


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mode', choices=['play', 'detect', 'off'])
    ap.add_argument('path', nargs='?')
    ap.add_argument('--gain', type=float, default=1.0)
    ap.add_argument('--node')
    a = ap.parse_args()
    if a.mode == 'detect':
        f = active()
        if f:
            print(f'{f[0]} 28DE:{f[1]:04X} ({"puck" if f[1] == PUCK else "USB"})')
            sys.exit(0)
        sys.exit('no switched-on Steam Controller (2026) found')
    if a.mode == 'off':
        for node, pid in candidates():
            try:
                fd = os.open(node, os.O_RDWR)
            except OSError:
                continue
            for ch in (2, 5):
                for fmt in (8, 9, 0):
                    try: os.write(fd, bytes([0x86, 1, ch, fmt]) + bytes(60))
                    except OSError: pass
            os.close(fd)
        return
    if not a.path:
        ap.error('play needs a FILE')
    if not play(a.path, a.gain, a.node):
        sys.exit('no switched-on Steam Controller (2026) found (28DE:1304 puck or 28DE:1302 USB)')


if __name__ == '__main__':
    main()
