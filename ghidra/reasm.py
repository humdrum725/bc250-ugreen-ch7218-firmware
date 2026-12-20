#!/usr/bin/env python3
"""Rebuild a CH7218 image from the Ghidra listing with SDCC's 8051 assembler and compare byte for byte.
Instructions are re-encoded from their TEXT (Ghidra syntax -> sdas8051 syntax); every byte that is not an
instruction (data areas, switch table, padding, erased flash) is emitted as .db from the image.
usage: reasm.py <ver> <outdir> <workdir>"""
import re, sys, subprocess, os
ver, out, work = sys.argv[1:4]
img = open(f"bin/{ver}.bin", "rb").read()
ins = {}
for line in open(f"{out}/{ver}/listing.asm"):
    m = re.match(r"CODE:([0-9a-f]+)\s+([0-9a-f]+)\s+(.*)$", line.rstrip())
    if m: ins[int(m.group(1), 16)] = (len(m.group(2)) // 2, m.group(3))
SFR = {"A": "0xe0", "B": "0xf0", "DPL": "0x82", "DPH": "0x83", "SP": "0x81", "PSW": "0xd0"}
def conv(t):
    mn, _, ops = t.partition(" ")
    mn = mn.lower(); ops = ops.strip()
    if not ops: return mn
    parts = [p.strip() for p in ops.split(",")]
    res = []
    if len(parts) >= 2 and parts[0] == "A" and parts[1] == "A": parts[1] = "0xe0"   # e.g. ADD A,ACC (25 e0)
    for i, p in enumerate(parts):
        if p == "CY": p = "c"
        elif p == "/CY": p = "/c"
        elif p in ("A", "AB") and mn not in ("push", "pop"): p = p.lower()
        elif p in SFR and (mn in ("push", "pop") or p not in ("A", "AB")): p = SFR[p]
        elif re.fullmatch(r"R[0-7]|@R[01]|@DPTR|@A\+DPTR|@A\+PC|DPTR", p): p = p.lower()
        res.append(p)
    return f"{mn} " + ",".join(res)
lines = [".module reasm", ".area CSEG (ABS,CODE)"]
a, n = 0, len(img)
while a < n:
    if a in ins:
        lines.append(f".org 0x{a:04x}"); lines.append("  " + conv(ins[a][1])); a += ins[a][0]
    else:
        s = a
        while a < n and a not in ins and a - s < 16: a += 1
        lines.append(f".org 0x{s:04x}"); lines.append("  .db " + ",".join(f"0x{x:02x}" for x in img[s:a]))
os.makedirs(work, exist_ok=True)
src = f"{work}/{ver}.asm"; open(src, "w").write("\n".join(lines) + "\n")
r = subprocess.run(["sdas8051", "-plosgff", src], capture_output=True, text=True)
errs = (r.stdout + r.stderr).strip()
if r.returncode != 0 or errs:
    print("ASSEMBLER ERRORS:\n" + errs[:3000]); sys.exit(1)
subprocess.run(["sdld", "-i", f"{work}/{ver}.ihx", f"{work}/{ver}.rel"], check=True, capture_output=True)
data = bytearray(b"\xff" * n)
for l in open(f"{work}/{ver}.ihx"):
    l = l.strip(); cnt = int(l[1:3], 16); ad = int(l[3:7], 16); ty = int(l[7:9], 16)
    if ty == 0: data[ad:ad + cnt] = bytes.fromhex(l[9:9 + 2 * cnt])
open(f"{work}/{ver}.rebuilt.bin", "wb").write(data)
diff = [i for i in range(n) if data[i] != img[i]]
instr_bytes = sum(l for l, _ in ins.values())
print(f"{ver}: {len(ins)} instructions ({instr_bytes} bytes) re-encoded from text, {n - instr_bytes} bytes copied as data")
if not diff: print(f"  MATCH: rebuilt image is byte-identical ({n} bytes)")
else:
    print(f"  {len(diff)} bytes differ, first: " + ", ".join(f"{i:04x} {img[i]:02x}->{data[i]:02x}" for i in diff[:12]))
    for i in diff[:12]:
        k = max(x for x in ins if x <= i) if any(x <= i for x in ins) else None
        if k is not None and i < k + ins[k][0]: print(f"    {k:04x} {ins[k][1]}  ->  {conv(ins[k][1])}")
