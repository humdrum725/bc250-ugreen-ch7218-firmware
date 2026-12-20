# CH7218 custom firmware for the BC-250 (DP -> HDMI 2.1)

Patches, build tools, simulators and a logger for UGREEN's DisplayPort 1.4 -> HDMI 2.1 adapter (Chrontel CH7218,
UGREEN models 85564 / 85596), built against UGREEN's firmware **07.00.54**.

> **Scope: this is for the AMD BC-250 board with the amdgpu driver (Linux), and nothing else.** That is the only setup it
> was built and tested on. If you use anything else, you are on your own.
>
> **Software tested:** CachyOS with MastaG's BC-250 kernel
> ([linux-cachyos-bc250](https://github.com/MastaG/linux-cachyos-bc250)), which has the CH7218 support this relies on.
> Other distributions and kernels (Bazzite, SteamOS, stock kernels) are not tested and not supported here; their kernels
> may lack that support or the `/dev/drm_dp_aux*` device the tools need.

> **Warning:** flashing firmware can brick the adapter. Read [docs/FLASHING.md](docs/FLASHING.md) first, and keep
> UGREEN's stock image ready to flash back.

## Status

- Shared now, still in testing. I am still testing flapping (short black screens) with monitors and other
  displays, and will keep testing. I'm sharing it now rather than holding it back for that, because it is at the
  point where the initial goals are met: 4K120 HDR, DSC and VRR on the BC-250, straight into a TV and through an AV receiver.
- What has been tested, and on what, is listed per feature in [docs/FEATURES.md](docs/FEATURES.md). Known problems
  and open questions are in [docs/KNOWN-ISSUES.md](docs/KNOWN-ISSUES.md).
- Test hardware: three adapters bought from Amazon at around the same time. All of them came with 07.00.54 from the
  factory; none has been seen with 07.00.69 out of the box. Whether there are different hardware revisions is unknown.
  Displays: an LG OLED TV (direct and through a Denon AVR-S760H receiver) and a Samsung G90XF monitor.
- Your logs help: see [docs/REPORTING.md](docs/REPORTING.md).

## What is in here

| Folder | What |
|---|---|
| `patches/` | the firmware changes, one file per feature; each states the original bytes it replaces |
| `build/` | `build.py` (applies patches to the stock image you supply) and an address-only code map |
| `sim/` | 8051 simulations of every patched routine, plus `run-all.sh` |
| `tools/` | logger, report bundle, flash wrapper, DSC switch and test, unstick |
| `ghidra/` | scripts to disassemble/decompile the stock firmware yourself |
| `docs/` | how everything works |

**Not in here:** no UGREEN/Chrontel firmware, no ready-built images, no listings or decompiled vendor code, and no
flasher. You download UGREEN's image yourself (link and SHA-256 in [docs/BUILDING.md](docs/BUILDING.md)), and the
flash wrapper calls UGREEN's own updater, which you get from MastaG's package (see [docs/FLASHING.md](docs/FLASHING.md)).

## Quick start

0. Install the tools, including MastaG's `bc250-ch7218-fw` package (UGREEN's updater, needed to flash):
   [docs/BUILDING.md](docs/BUILDING.md) step 0.
1. Get the stock image and check its SHA-256: [docs/BUILDING.md](docs/BUILDING.md).
2. Build: `python3 build/build.py --stock CH7218A-IMG.G000.07.00.54.IMG --release 1 mybuild` (builds the release patch set)
3. Check: `sh sim/run-all.sh out/mybuild.bin`
4. Flash: `sudo python3 tools/ch7218-flash.py out/mybuild.IMG --stock CH7218A-IMG.G000.07.00.54.IMG --allow-self-built` (type FLASH, then follow the power-cycle steps it prints)
5. Log: `sudo python3 tools/ch7218-watch.py --minutes 60`, see [docs/LOGGING.md](docs/LOGGING.md).

## Docs

- [docs/FEATURES.md](docs/FEATURES.md): every patch, what it does, how it was tested
- [docs/BUILDING.md](docs/BUILDING.md): stock image, build, release numbers
- [docs/FLASHING.md](docs/FLASHING.md): flashing, recovery, risks
- [docs/TOOLS.md](docs/TOOLS.md): every tool: purpose, what it reads/writes, root or not, example output
- [docs/LOGGING.md](docs/LOGGING.md): logger fields and event lines
- [docs/REPORTING.md](docs/REPORTING.md): what to send when something goes wrong
- [docs/CHECK-YOUR-LINK.md](docs/CHECK-YOUR-LINK.md): see what the TV actually receives
- [docs/DECOMPILE.md](docs/DECOMPILE.md): do the disassembly/decompilation yourself
- [docs/OTHER-FIRMWARE.md](docs/OTHER-FIRMWARE.md): the other firmware I compared, where it comes from (never flash it)
- [docs/KNOWN-ISSUES.md](docs/KNOWN-ISSUES.md)
- [docs/RELEASES.md](docs/RELEASES.md): release numbers and changelog

## Credits and notes

- **MastaG** ([linux-cachyos-bc250](https://github.com/MastaG/linux-cachyos-bc250)): the BC-250 kernel with CH7218
  support, the `bc250-ch7218-fw` package that packages UGREEN's updater and images, and the TMDS watchdog edit that
  `patches/tmds-watchdog-off.patch` reproduces.
- A CH7218 report in MastaG's tracker, [DSC block artifacts after some warm reboots
  (#40)](https://github.com/MastaG/linux-cachyos-bc250/issues/40), led to the `dsc-pps-wait` patch.
- Related kernel change: [opt-in 10-bit 4K60 through a DP-to-HDMI FRL converter
  (#41)](https://github.com/MastaG/linux-cachyos-bc250/pull/41), my pull request to MastaG's kernel.
- A r/Bazzite post, ["My theory re: UGREEN adapter
  issues"](https://www.reddit.com/r/Bazzite/comments/1qdauwk/my_theory_re_ugreen_adapter_issues/), got me testing
  bandwidth and DSC. My tests agree with its point that the TV's DSC support matters.
- The UGREEN tool zip attached to Bazzite issue [#4532, "VRR doesn't work when using a UGREEN DisplayPort-to-HDMI
  cable"](https://github.com/ublue-os/bazzite/issues/4532) was my first copy of UGREEN's update package.
- **UGREEN** and **Chrontel** make the adapter and its firmware. This project is not endorsed by either company. If
  either asks for something to be removed, it will be. I am waiting for UGREEN's reply about providing their tool
  publicly.
- This was completed with significant and substantial amounts of AI usage, but also copious amounts of human
  curiosity, ingenuity, and troubleshooting. You have been warned.

## License

[MIT No Attribution (MIT-0)](LICENSE): use it in anything, including GPL and closed projects, firmware vendors' own
products included. Credit is appreciated, not required.

The license covers this project's own files only. UGREEN's and Chrontel's firmware, the images you build from it, and
UGREEN's updater stay theirs.
