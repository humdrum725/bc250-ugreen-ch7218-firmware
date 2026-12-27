# Tools

All tools are Python 3 (standard library only, except `ch7218_grips.py`, which needs numpy and ffmpeg) or POSIX sh. Tools that touch the adapter need root to open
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
| tools/ch7218-dump.py | yes | adapter SPI flash over AUX (read-only) | nothing on the adapter; one .bin + .sha256 | - |
| tools/ch7218-flash.py | yes | image, adapter version/link; with --guided: held Ctrl/Space/Escape | adapter flash (via UGREEN's updater) | yes |
| tools/ch7218_grips.py | for --guided (root); stand-alone as your user | Steam Controller (2026) HID nodes | plays the voice clips on the controller grips | - |
| tools/ch7218-dsc.py | yes | adapter | XRAM 0x5dec-0x5ded (lost at power-off) | yes (re-detect) |
| tools/ch7218-dsc-test.py | yes | adapter | amdgpu debugfs dsc_clock_en | yes, twice |
| tools/ch7218-unstick.py | yes | adapter | XRAM 0x5020 or 0x5dc8-0x5dc9 | yes (re-detect) |
| tools/ch7218-dv-label.py | yes | adapter packet type (0x2253) | sets it to Dolby Vision / HDR10+ while it runs; only for 07.00.01 to 07.00.03 | no |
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
amdgpu to re-detect if the FRL link is still dead 8 s after the display came back (at most 3 times), and once after 45 s
without a sign of the display; link-retry in the firmware goes first. Test: `sim/test-watch-recover.py`. Fields and event lines: [LOGGING.md](LOGGING.md).
To run it as a service, a unit like this works (adjust paths and user):

    [Service]
    ExecStart=/usr/bin/python3 -I /opt/ch7218/tools/ch7218-watch.py --log-dir /var/log/ch7218-watch --user youruser
    Restart=on-failure

## tools/ch7218-report.py
Builds one text file for an issue: system, adapter version, connector/DSC state, the sink's EDID identity (no serial,
no date), all event lines, the log window around the time you give, and your answers to five questions. Masks host
name, user name, IP and MAC addresses. Read it before posting. See [REPORTING.md](REPORTING.md).

## tools/ch7218-dump.py
Reads the adapter's SPI firmware flash back over AUX, **read-only** (SPI fast-read `0x0B` through the controller the
firmware exposes in XRAM page `0x0500`; method from `ch7218_fwu`'s `CH7218_FW_Read_Flash`, reported by an end user).
`sudo python3 tools/ch7218-dump.py OUT.bin [--start 0 --length 0xF000 --verify]`; `--dry-run` prints the exact AUX
sequence without touching hardware. Default range `0x0000-0xEFFF` (`0xF000-0xFFDF`, the per-unit area, is never read),
so the image is **partial** (60 KB, not a 64 KB `.IMG`) - for inspecting and comparing firmware, **not for flashing**. To
recover an adapter, flash a known-good stock `.IMG` with `ch7218_fwu` (it rewrites only `0x0000-0xEFFF` and preserves the
per-unit area), not this dump. It never erases or writes the flash and never sets the fw2 switch (`0x2240`); it pauses `ch7218-watch` for
the read. **Status: the read method is proven on one end user's adapter; also checked on our own UGREEN adapter: equal to the flashed image, picture stayed on.**

## tools/ch7218-flash.py
Flash with checks and a guided power cycle. `--guided`: spoken instructions and held keys for a black screen (module
`ch7218_guided.py`, clips in `voice/`; a Steam Controller (2026) can be the non-HDMI audio device through
`ch7218_grips.py`, loudness `--grip-gain`); `--rehearse`: the same checks without flashing; `--release`: build the current
release and flash it, from any earlier firmware, 07.00.69 included. See [FLASHING.md](FLASHING.md).

## tools/ch7218_grips.py
Plays the `--guided` voice clips on a Steam Controller (2026)'s grip actuators (8 kHz mono mu-law over HID, with speech
shaping — the same wire protocol as Kyty's `steamGripHaptics.cpp`, from RenHDrum's research). A non-HDMI output that
survives the adapter going black, and the flasher's root can open the controller's HID node directly. Needs numpy and
ffmpeg. Used automatically by `ch7218-flash.py --guided` when a controller is the chosen device; stand-alone:
`python3 ch7218_grips.py play FILE [--gain 0..4]`, `detect`, or `off`.

## sim/test-flash-tool.py
`python3 -I sim/test-flash-tool.py`. Tests the flash wrapper offline with a simulated adapter, keyboard and voice.

## build/make-voice.py
Makes the clips again from `tools/voice/clips.txt` (Piper, voice en_US-ljspeech-high, trained on the public-domain LJ
Speech recordings). Only needed after changing the text.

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
