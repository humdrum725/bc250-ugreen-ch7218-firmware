"""Small 8051 emulator (all opcodes) with hooks for XRAM reads/writes. Checked against s51 by sim-fallback-retry.py --check."""
class CPU:
    def __init__(s, code):
        s.c = bytes(code) + bytes(65536 - len(code)); s.r = bytearray(256); s.sfr = bytearray(256); s.x = bytearray(65536)
        s.pc = 0; s.n = 0; s.rd = {}; s.wr = {}; s.sfr[0x81] = 7
    def d(s, a): 
        if a < 128: return s.r[a]
        if a == 0xd0: s.par()
        return s.sfr[a]
    def sd(s, a, v):
        if a < 128: s.r[a] = v & 255
        else: s.sfr[a] = v & 255
    def par(s): s.sfr[0xd0] = s.sfr[0xd0] & 0xfe | bin(s.sfr[0xe0]).count('1') & 1
    def b(s, a):
        return s.d(0x20 + (a >> 3) if a < 128 else a & 0xf8) >> (a & 7) & 1
    def sb(s, a, v):
        q = 0x20 + (a >> 3) if a < 128 else a & 0xf8; o = s.d(q); m = 1 << (a & 7); s.sd(q, o | m if v else o & ~m)
    def R(s, i): return (s.sfr[0xd0] & 0x18) + i
    @property
    def A(s): return s.sfr[0xe0]
    @A.setter
    def A(s, v): s.sfr[0xe0] = v & 255
    @property
    def dptr(s): return s.sfr[0x83] << 8 | s.sfr[0x82]
    @dptr.setter
    def dptr(s, v): s.sfr[0x83] = v >> 8 & 255; s.sfr[0x82] = v & 255
    def cy(s): return s.sfr[0xd0] >> 7
    def scy(s, v): s.sfr[0xd0] = s.sfr[0xd0] & 0x7f | (0x80 if v else 0)
    def push(s, v): s.sfr[0x81] = s.sfr[0x81] + 1 & 255; s.r[s.sfr[0x81]] = v & 255
    def pop(s): v = s.r[s.sfr[0x81]]; s.sfr[0x81] = s.sfr[0x81] - 1 & 255; return v
    def call(s, t): s.push(s.pc & 255); s.push(s.pc >> 8); s.pc = t
    def xr(s, a): f = s.rd.get(a); return (f(a) & 255) if f else s.x[a]
    def xw(s, a, v):
        s.x[a] = v; f = s.wr.get(a)
        if f: f(a, v)
    def add(s, v, c):
        a = s.A; t = a + v + c; p = s.sfr[0xd0] & 0x3b
        if t > 255: p |= 0x80
        if (a & 15) + (v & 15) + c > 15: p |= 0x40
        if ~(a ^ v) & (a ^ t) & 0x80: p |= 4
        s.sfr[0xd0] = p; s.A = t
    def sub(s, v):
        c = s.cy(); a = s.A; t = a - v - c; p = s.sfr[0xd0] & 0x3b
        if t < 0: p |= 0x80
        if (a & 15) - (v & 15) - c < 0: p |= 0x40
        if (a ^ v) & (a ^ t) & 0x80: p |= 4
        s.sfr[0xd0] = p; s.A = t
    def step(s):
        s.n += 1; c = s.c; pc = s.pc; o = c[pc]; s.pc = pc + 1 & 65535; lo = o & 15; hi = o >> 4
        def f(): v = c[s.pc]; s.pc = s.pc + 1 & 65535; return v
        def rel(v): s.pc = s.pc + (v - 256 if v > 127 else v) & 65535
        def cj(l, v):
            r = f(); s.scy(l < v)
            if l != v: rel(r)
        if lo == 1:
            v = f(); t = s.pc & 0xf800 | (o >> 5) << 8 | v
            if o & 16: s.call(t)
            else: s.pc = t
            return
        if lo >= 4 and o not in (0x14,0x04,0x84,0xa4,0xa5,0xc4,0xd4,0xe4,0xf4,0x94,0xb4,0x24,0x34,0x44,0x54,0x64,0x74) and hi in (2,3,4,5,6,9) or o in (0x94,0x24,0x34,0x44,0x54,0x64):
            v = f() if lo == 4 else s.d(f()) if lo == 5 else s.r[s.r[s.R(lo - 6)]] if lo < 8 else s.r[s.R(lo - 8)]
            if hi == 2: s.add(v, 0)
            elif hi == 3: s.add(v, s.cy())
            elif hi == 4: s.A |= v
            elif hi == 5: s.A &= v
            elif hi == 6: s.A ^= v
            else: s.sub(v)
            return
        if lo >= 5 and o != 0xa5:
            if lo == 5: kind = 'd'
            else: kind = 'i'; p = s.r[s.R(lo - 6)] if lo < 8 else s.R(lo - 8)
            if hi in (0, 1):
                k = 1 if hi == 0 else -1
                if kind == 'd': a = f(); s.sd(a, s.d(a) + k)
                else: s.r[p] = s.r[p] + k & 255
                return
            if hi == 7:
                if kind == 'd': a = f(); s.sd(a, f())
                else: s.r[p] = f()
                return
            if hi == 8:
                if kind == 'd': a = f(); q = f(); s.sd(q, s.d(a))
                else: s.sd(f(), s.r[p])
                return
            if hi == 0xa: s.r[p] = s.d(f()); return
            if hi == 0xb:
                if kind == 'd': v = s.d(f()); cj(s.A, v)
                else: v = f(); cj(s.r[p], v)
                return
            if hi == 0xc:
                if kind == 'd': a = f(); t = s.d(a); s.sd(a, s.A); s.A = t
                else: t = s.r[p]; s.r[p] = s.A; s.A = t
                return
            if hi == 0xd:
                if kind == 'd':
                    a = f(); r = f(); v = s.d(a) - 1 & 255; s.sd(a, v)
                    if v: rel(r)
                elif lo < 8: t = s.r[p]; s.r[p] = t & 0xf0 | s.A & 15; s.A = s.A & 0xf0 | t & 15
                else:
                    r = f(); s.r[p] = s.r[p] - 1 & 255
                    if s.r[p]: rel(r)
                return
            if hi == 0xe: s.A = s.d(f()) if kind == 'd' else s.r[p]; return
            if hi == 0xf:
                if kind == 'd': s.sd(f(), s.A)
                else: s.r[p] = s.A
                return
        if o == 0x00: return
        if o == 0x02: h = f(); s.pc = h << 8 | f()
        elif o == 0x12: h = f(); t = h << 8 | f(); s.call(t)
        elif o in (0x22, 0x32): h = s.pop(); s.pc = h << 8 | s.pop()
        elif o == 0x03: s.A = s.A >> 1 | s.A << 7
        elif o == 0x13: k = s.cy(); s.scy(s.A & 1); s.A = s.A >> 1 | k << 7
        elif o == 0x23: s.A = s.A << 1 | s.A >> 7
        elif o == 0x33: k = s.cy(); s.scy(s.A >> 7); s.A = s.A << 1 | k
        elif o == 0x04: s.A += 1
        elif o == 0x14: s.A -= 1
        elif o in (0x10, 0x20, 0x30):
            a = f(); r = f(); v = s.b(a)
            if o == 0x10 and v: s.sb(a, 0)
            if v == (o != 0x30): rel(r)
        elif o in (0x40, 0x50, 0x60, 0x70, 0x80):
            r = f()
            if {0x40: s.cy(), 0x50: not s.cy(), 0x60: s.A == 0, 0x70: s.A != 0, 0x80: 1}[o]: rel(r)
        elif o in (0x42, 0x52, 0x62): a = f(); v = s.d(a); s.sd(a, v | s.A if o == 0x42 else v & s.A if o == 0x52 else v ^ s.A)
        elif o in (0x43, 0x53, 0x63): a = f(); i = f(); v = s.d(a); s.sd(a, v | i if o == 0x43 else v & i if o == 0x53 else v ^ i)
        elif o == 0x72: s.scy(s.cy() | s.b(f()))
        elif o == 0x82: s.scy(s.cy() & s.b(f()))
        elif o == 0xa0: s.scy(s.cy() | 1 - s.b(f()))
        elif o == 0xb0: s.scy(s.cy() & 1 - s.b(f()))
        elif o == 0x92: s.sb(f(), s.cy())
        elif o == 0xa2: s.scy(s.b(f()))
        elif o == 0xb2: a = f(); s.sb(a, 1 - s.b(a))
        elif o == 0xb3: s.scy(1 - s.cy())
        elif o == 0xc2: s.sb(f(), 0)
        elif o == 0xc3: s.scy(0)
        elif o == 0xd2: s.sb(f(), 1)
        elif o == 0xd3: s.scy(1)
        elif o == 0x73: s.pc = s.A + s.dptr & 65535
        elif o == 0x83: s.A = c[s.A + s.pc & 65535]
        elif o == 0x93: s.A = c[s.A + s.dptr & 65535]
        elif o == 0x74: s.A = f()
        elif o == 0x84:
            v = s.sfr[0xf0]; p = s.sfr[0xd0] & 0x7b
            if v: q, m = divmod(s.A, v); s.A = q; s.sfr[0xf0] = m
            else: p |= 4
            s.sfr[0xd0] = p
        elif o == 0xa4: t = s.A * s.sfr[0xf0]; s.A = t; s.sfr[0xf0] = t >> 8; s.sfr[0xd0] = s.sfr[0xd0] & 0x7b | (4 if t > 255 else 0)
        elif o == 0x90: h = f(); s.dptr = h << 8 | f()
        elif o == 0xa3: s.dptr = s.dptr + 1
        elif o == 0xb4: v = f(); cj(s.A, v)
        elif o == 0xc0: s.push(s.d(f()))
        elif o == 0xd0: a = f(); s.sd(a, s.pop())
        elif o == 0xc4: s.A = s.A << 4 | s.A >> 4
        elif o == 0xd4:
            a = s.A; k = s.cy()
            if a & 15 > 9 or s.sfr[0xd0] & 0x40: a += 6
            if a > 0x9f or k: a += 0x60
            s.scy(k or a > 255); s.A = a
        elif o == 0xe0: s.A = s.xr(s.dptr)
        elif o == 0xf0: s.xw(s.dptr, s.A)
        elif o in (0xe2, 0xe3): s.A = s.xr(s.sfr[0xa0] << 8 | s.r[s.R(lo - 2)])
        elif o in (0xf2, 0xf3): s.xw(s.sfr[0xa0] << 8 | s.r[s.R(lo - 2)], s.A)
        elif o == 0xe4: s.A = 0
        elif o == 0xf4: s.A = ~s.A
        else: raise RuntimeError(f'opcode {o:02x} at {pc:04x}')
