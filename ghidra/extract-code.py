#!/usr/bin/env python3
"""extract-code: write the code area of a CH7218 firmware image as a plain binary (what Ghidra and the simulators load).
usage: python3 extract-code.py CH7218A-IMG.G000.07.00.54.IMG 07.00.54.bin
Image layout: 2-byte little-endian length N, code bytes 2..N-1, 16-bit sum at N, then a data area (not extracted)."""
import hashlib, sys
img = open(sys.argv[1], 'rb').read(); n = int.from_bytes(img[:2], 'little'); code = img[2:n]
if int.from_bytes(img[n:n + 2], 'little') != sum(code) & 0xffff: sys.exit('checksum mismatch: not a CH7218 image?')
open(sys.argv[2], 'wb').write(code)
print(f'{len(code):#x} code bytes -> {sys.argv[2]}  sha256 {hashlib.sha256(code).hexdigest()}')
if hashlib.sha256(img).hexdigest() == 'a0d2643fed0c17b6b2cbdb27b5b77533745aa578e545217e9d13ad868a0dcb80':
    print('this is UGREEN 07.00.54 (expected code sha256 eb9406aa...cea859)')
