#!/usr/bin/env python3
"""ch7218-dump: read a CH7218 adapter's SPI firmware flash back over AUX (READ-ONLY). Run as root.

  sudo python3 ch7218-dump.py OUT.bin [--start 0] [--length 0xF000] [--verify] [--node /dev/drm_dp_auxN]
  python3 ch7218-dump.py OUT.bin --dry-run        print the AUX operations for one chunk; touches no hardware

The adapter loads its firmware from the SPI flash inside the chip at power-on, through a SPI controller the firmware
exposes in XRAM page 0x0500. This drives that controller's fast-read (opcode 0x0B) over the DisplayPort AUX
vendor window to read the flash out, 16 bytes at a time (method from UGREEN's updater `ch7218_fwu`,
`CH7218_FW_Read_Flash`, reported by an end user; see docs/FLASHING.md "Recovery").

It only READS. It never writes the flash, never erases, and never sets the "switch to fw2" register (0x2240) that
erase/program need - so the picture stays up and nothing on the adapter changes. The vendor window is opened with the
same two-byte "Ch" unlock every read tool uses; DPCD 0x050-0x05F is never touched.

Default range 0x0000-0xEFFF (61440 bytes). 0xF000-0xFFDF is skipped on purpose: it may hold per-unit data, so it is not
read or shared (the updater also skips it when it erases/verifies). The result is a PARTIAL image (60 KB, not a 64 KB
.IMG): it is for inspecting and comparing firmware, NOT for flashing. To recover an adapter, flash a known-good stock
.IMG with `ch7218_fwu` (that writer rewrites only 0x0000-0xEFFF and preserves the per-unit area) - not this dump.

--verify reads the whole range a second time and checks the two passes match. Needs root (the AUX node is root-only).
If the logger (ch7218-watch) is running it is paused for the dump and restarted after, because AUX is single-reader.
STATUS: the read method is proven on one end user's adapter; also checked on our own UGREEN adapter: equal to the flashed image, picture stayed on.
"""
import argparse, glob, hashlib, os, subprocess, sys, time

OUI = bytes.fromhex('2b02f0')
# SPI fast-read controller, XRAM page 0x0500 (addresses are XRAM; reached at DPCD 0xA0000 + addr after the "Ch" unlock)
CMD, CFG, LEN, GO, OUTBUF, SPICHK = 0x0520, 0x052a, 0x052c, 0x052b, 0x0510, 0x0307


def find_aux(node=None):
    for dev in ([node] if node else sorted(glob.glob('/dev/drm_dp_aux*'))):
        try:
            fd = os.open(dev, os.O_RDWR)
        except OSError:
            continue
        try:
            if os.pread(fd, 3, 0x500) == OUI and os.pread(fd, 6, 0x503) == b'CH7218':
                return dev, fd
        except OSError:
            pass
        os.close(fd)
    return None, None


def chunk_ops(addr, n):
    """the AUX writes (xram addr, bytes) then the read, to fetch n bytes of flash at `addr`. Pure data; no I/O."""
    return ([(CMD, bytes([0x0B, (addr >> 16) & 0xff, (addr >> 8) & 0xff, addr & 0xff, 0x00])),  # 0B + 24-bit addr + dummy
             (CFG, b'\x50'),
             (LEN, bytes([n & 0xff, (n >> 8) & 0xff])),            # little-endian length
             (GO, b'\x05'), (GO, b'\x04')],                        # arm, then start
            (OUTBUF, n))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('out')
    ap.add_argument('--start', type=lambda s: int(s, 0), default=0x0000)
    ap.add_argument('--length', type=lambda s: int(s, 0), default=0xF000)
    ap.add_argument('--verify', action='store_true')
    ap.add_argument('--node')
    ap.add_argument('--dry-run', action='store_true', help='print the AUX ops for one chunk and exit; no hardware')
    a = ap.parse_args()

    if a.start < 0 or a.length <= 0 or a.start + a.length > 0xF000:
        sys.exit('range must stay within 0x0000-0xEFFF (0xF000-0xFFFF is the per-unit area and is never read)')

    if a.dry_run:
        writes, (ra, rn) = chunk_ops(a.start, min(16, a.length))
        print('unlock: AUX write b"Ch" -> DPCD 0xAFFFF')
        print(f'SPI-path check: AUX read 1 @ DPCD 0x{0xA0000 + SPICHK:05x} (xram 0x{SPICHK:04x}); bit 0 must be 0')
        for xa, b in writes:
            print(f'  AUX write {b.hex():10s} -> DPCD 0x{0xA0000 + xa:05x} (xram 0x{xa:04x})')
        print(f'  AUX read  {rn} bytes <- DPCD 0x{0xA0000 + ra:05x} (xram 0x{ra:04x})')
        print('then address += chunk, repeat. READ-ONLY: 0x2240/fw2 switch and erase/program are never issued.')
        return

    if os.geteuid() != 0:
        sys.exit('run as root (the AUX node is root-only)')
    dev, fd = find_aux(a.node)
    if fd is None:
        sys.exit('no CH7218 adapter found on /dev/drm_dp_aux*')

    watching = subprocess.run(['systemctl', 'is-active', '--quiet', 'ch7218-watch']).returncode == 0
    if watching:
        subprocess.run(['systemctl', 'stop', 'ch7218-watch'], check=False)
    try:
        if os.pwrite(fd, b'Ch', 0xAFFFF) != 2:                         # vendor-window unlock
            sys.exit('vendor-window unlock write was short (AUX problem); nothing on the adapter was changed')
        chk = os.pread(fd, 1, 0xA0000 + SPICHK)                        # 0x0307 bit 0 set = EEPROM path, not SPI
        if not chk:
            sys.exit('could not read 0x0307 (empty AUX read); is the adapter responding?')
        if chk[0] & 1:
            sys.exit('0x0307 bit 0 is set: this unit uses the EEPROM path; this tool only does SPI fast-read')

        def do_chunk(addr, n):
            writes, (ra, rn) = chunk_ops(addr, n)
            for xa, b in writes:
                if os.pwrite(fd, b, 0xA0000 + xa) != len(b):
                    sys.exit(f'short AUX write at xram 0x{xa:04x} (addr 0x{addr:04x}); link may be unstable, nothing written')
            time.sleep(0.001)                                         # let the fast-read complete before fetching
            chunk = os.pread(fd, rn, 0xA0000 + ra)
            if len(chunk) != rn:
                sys.exit(f'short AUX read at addr 0x{addr:04x}: got {len(chunk)} of {rn} bytes; link may be unstable, nothing written')
            return chunk

        def dump():
            out = bytearray(); addr = a.start; end = a.start + a.length
            while addr < end:
                out += do_chunk(addr, min(16, end - addr)); addr += 16
                if addr % 0x1000 == 0 or addr >= end:
                    print(f'\r  read 0x{min(addr, end):04x} / 0x{end:04x}', end='', flush=True)
            print(); return bytes(out)

        print(f'reading flash 0x{a.start:04x}-0x{a.start + a.length - 1:04x} from {dev} (READ-ONLY)...')
        data = dump()
        if a.verify:
            print('verify pass...')
            if dump() != data:
                sys.exit('the two read passes DIFFER: the link may be unstable; nothing was written')
            print('verify: two passes identical')
    finally:
        os.close(fd)
        if watching:
            subprocess.run(['systemctl', 'start', 'ch7218-watch'], check=False)

    tmp = a.out + '.part'
    with open(tmp, 'wb') as f:
        f.write(data)
    os.replace(tmp, a.out)                                            # atomic: no truncated .bin if the disk fills
    h = hashlib.sha256(data).hexdigest()
    with open(a.out + '.sha256', 'w') as f:
        f.write(f'{h}  {os.path.basename(a.out)}\n')
    v = data.find(b'CH7218Dp'); ver = data[v + 8] if 0 <= v and v + 8 < len(data) else None
    print(f'wrote {a.out} ({len(data)} bytes), sha256 {h}')
    if ver is not None:
        print(f'  identity: CH7218Dp, version byte 0x{ver:02x} = 07.00.{ver:02d}')
    print('  NOTE: partial image (0xF000-0xFFDF not read) - for inspection/comparison only.')
    print('        Not flashable; to recover, flash a stock .IMG with ch7218_fwu.')


if __name__ == '__main__':
    main()
