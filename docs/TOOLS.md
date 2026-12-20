# Tools

All tools are Python 3 (standard library only) or POSIX sh. Tools that touch the adapter need root to open
`/dev/drm_dp_aux*` and find the adapter themselves (DPCD 0x500 = OUI 2b02f0, 0x503 = "CH7218"). Adapter firmware
variables are read through the firmware's vendor window: write "Ch" to DPCD 0xAFFFF once, then DPCD 0xA0000 + address
reads XRAM. None of the tools read DPCD 0x050-0x05F (reading it hides DSC until the next power-up) or the chip's
key-storage areas. Tools that use the adapter pause a running `ch7218-watch` systemd service while they work.

| Tool | Root | Reads | Writes | Screen blinks |
|---|---|---|---|---|
| build/build.py | no | stock image, patches, codemap | out/NAME.IMG/.bin/.txt | - |
| sim/run-all.sh | no | out/NAME.bin | temp files | - |
| tools/ch7218-watch.py | yes (open only) | adapter state, kernel log, sysfs | its log dir; vendor unlock; resets one counter (0x5de7) | only with --recover |
| tools/ch7218-report.py | yes | logs, EDID, sysfs, debugfs, adapter version | one report file | no |
| tools/ch7218-flash.py | yes | image, adapter version/link | adapter flash (via UGREEN's updater) | yes |
| tools/ch7218-dsc.py | yes | adapter | XRAM 0x5dec-0x5ded (lost at power-off) | yes (re-detect) |
| tools/ch7218-dsc-test.py | yes | adapter | amdgpu debugfs dsc_clock_en | yes, twice |
| tools/ch7218-unstick.py | yes | adapter | XRAM 0x5020 or 0x5dc8-0x5dc9 | yes (re-detect) |
| ghidra/extract-code.py | no | stock image | a .bin | - |

## build/build.py
Applies patches to the stock image. See [BUILDING.md](BUILDING.md). Example output (last lines):

    checks: patched bytes cover whole instructions; 60 new jumps land on instruction starts
    code length 0x6df0 -> 0x72f4; release 07.00.01
    IMG sha256 ...

## sim/run-all.sh and sim/sim-*.py
Each `sim-NAME.py` loads the code area into the `s51` 8051 simulator, stubs out hardware waits, sets a start state
(registers, XRAM), runs the patched routine until it returns, and checks registers and XRAM against the expected result.
Simulators that take `54|69` also carry the addresses for 07.00.69, which I used as a comparison line; releases are
07.00.54 only and `run-all.sh` uses 54. `run-all.sh` runs all of them; `sim-watchdog.py` prints a count instead of PASS/FAIL (16 checks, 0x5079 00 expected).

## tools/ch7218-watch.py (logger)
`sudo python3 tools/ch7218-watch.py [--log-dir DIR] [--minutes N] [--recover] [--user NAME]`. Polls the adapter every
0.3 s and logs changes, a heartbeat each minute, kernel DRM lines (if journalctl exists) and connector changes, into
hourly files `watch-YYYYMMDD-HH.log` (72 kept). Drops root right after opening the devices. `--recover` lets it ask
amdgpu to re-detect while the FRL link is dead after a firmware give-up. Fields and event lines: [LOGGING.md](LOGGING.md).
To run it as a service, a unit like this works (adjust paths and user):

    [Service]
    ExecStart=/usr/bin/python3 -I /opt/ch7218/tools/ch7218-watch.py --log-dir /var/log/ch7218-watch --user youruser
    Restart=on-failure

## tools/ch7218-report.py
Builds one text file for an issue: system, adapter version, connector/DSC state, the sink's EDID identity (no serial,
no date), all event lines, the log window around the time you give, and your answers to five questions. Masks host
name, user name, IP and MAC addresses. Read it before posting. See [REPORTING.md](REPORTING.md).

## tools/ch7218-flash.py
Flash with checks and a guided power cycle. See [FLASHING.md](FLASHING.md).

## tools/ch7218-dsc.py
`status | auto | autohide | hide | show [--no-minfrl]` (needs avr-receiver). Changes whether the adapter offers DSC to
the GPU, then re-detects. Lost at adapter power-off. Example:

    receiver detected 1  DSC hidden 0  override 0x00  min-FRL raises 0  SCDC40 5e Update0 00 CED 0 FRL give-ups 0

## tools/ch7218-dsc-test.py
Reproduces the "stuck HDMI clock" trigger (DSC off for 18 s, then on) and asks whether you have a picture at the end.

## tools/ch7218-unstick.py
`retrain` (UGREEN's own command, works on stock too) or `restart` (needs host-restart) or `status`.

## ghidra/
See [DECOMPILE.md](DECOMPILE.md).
