# VRR gate check: base 0x007 and extended 0x2207/0x2210/0x2214 answers for strap x sink VRR range cases (uses simreply.sh in this folder).
import subprocess, sys, re, os
img = sys.argv[1]; H = os.path.dirname(os.path.abspath(__file__))
CASES = [  # name, strap IRAM20, 5075 VRRmin, 5076, 5077, expect VRR advertised
    ('G90XF 48-165, strap set', 0x10, 0x30, 0x00, 0xa5, True),
    ('no HF block (AMD-VSDB-only, all zero) -> stock fallback', 0x10, 0x00, 0x00, 0x00, True),
    ('VRRmin 0 with max set (any VRRmin 0) -> stock fallback', 0x10, 0x00, 0x00, 0xa5, True),
    ('48-59 (max < 60)', 0x10, 0x30, 0x00, 0x3b, False),
    ('48-60 (max = 60)', 0x10, 0x30, 0x00, 0x3c, True),
    ('40-256 (10-bit max)', 0x10, 0x28, 0x40, 0x00, True),
    ('G90XF range, strap clear', 0x00, 0x30, 0x00, 0xa5, False),
]
def reply(entry, start, n, iram20, extra):
    o = subprocess.run([f'{H}/simreply.sh', img, hex(entry), hex(start), str(n), hex(iram20)], capture_output=True, text=True,
                       env=dict(os.environ, EXTRA=extra)).stdout
    return ''.join(re.findall(r'0x22[0-1][0-9a-f] ((?:[0-9a-f]{2} ){8})', o)).split()
bad = 0
for name, s, mn, h, l, want in CASES:
    ex = f'set mem xram 0x5075 {mn} {h} {l}'
    b = reply(0x2a9d, 0x00, 16, s, ex); e = reply(0x2e70, 0x00, 16, s, ex); e2 = reply(0x2e70, 0x10, 16, s, ex)
    got = (b[7], e[7], e2[0], e2[4]); exp = ('c1', 'c1', 'fa', '15') if want else ('81', '81', '48', '00')
    ok = got == exp; bad += not ok
    print(f'{"PASS" if ok else "FAIL"}  {name:28s} 0x007={got[0]} 0x2207={got[1]} 0x2210={got[2]} 0x2214={got[3]}  (want {" ".join(exp)})')
sys.exit(bad)
