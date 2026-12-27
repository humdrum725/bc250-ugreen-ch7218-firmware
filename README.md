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
  factory. An adapter that came with 07.00.69 has run release 3, so those work too.
  Displays: an LG OLED TV (direct and through a Denon AVR-S760H receiver) and a Samsung G90XF monitor.
- Your logs help: see [docs/REPORTING.md](docs/REPORTING.md).

## Dolby Vision

It takes three parts, and all three have to be there:

| Part | What it does | Where |
|---|---|---|
| This firmware, **07.00.04** or newer | passes the Dolby Vision packet on to the TV. 07.00.01 to 07.00.03 block it on AMD graphics | [docs/RELEASES.md](docs/RELEASES.md) |
| A kernel with the Dolby Vision patch, started with `amdgpu.dv_pcon=1` | sends the packet to the adapter and leaves the picture unchanged | [pull request 52](https://github.com/MastaG/linux-cachyos-bc250/pull/52), for MastaG's kernel |
| A player that prepares the Dolby Vision picture | Kodi with CroqueMr's Dolby Vision work | [kodi-bc250](https://github.com/humdrum725/kodi-bc250) |

If you stay on an older release, `sudo python3 tools/ch7218-dv-label.py` lets the packet through while it runs.

## What is in here

| Folder | What |
|---|---|
| `patches/` | the firmware changes, one file per feature; each states the original bytes it replaces |
| `build/` | `build.py` (applies patches to the stock image you supply) and an address-only code map |
| `sim/` | 8051 simulations of every patched routine, plus `run-all.sh` |
| `tools/` | logger, report bundle, flash wrapper, DSC switch and test, unstick |
| `ghidra/` | scripts to disassemble/decompile the stock firmware yourself |
| `docs/` | how everything works |
| `research/` | what every function in the stock firmware does, in my own words, and what I found about DSC, 07.00.69 and other versions |

**Not in here:** no UGREEN/Chrontel firmware, no ready-built images, no listings or decompiled vendor code, and no
flasher. You download UGREEN's image yourself (link and SHA-256 in [docs/BUILDING.md](docs/BUILDING.md)), and the
flash wrapper calls UGREEN's own updater, which you get from MastaG's package (see [docs/FLASHING.md](docs/FLASHING.md)).

## Quick start: everything in one place

You need three things: MastaG's `bc250-ch7218-fw` package (UGREEN's updater, which does the flashing, plus a copy of
UGREEN's stock image), the build tools, and this repo. All commands below assume they sit where these steps put them.

1. **MastaG's package repository.** If you run his BC-250 kernel you already have it. Otherwise add it as his README
   describes: [add the BC-250 package repository](https://github.com/MastaG/linux-cachyos-bc250#1-add-the-bc-250-package-repository).
2. **Install the package and the tools:**

       sudo pacman -S --needed git python sdcc binutils bc250-ch7218-fw

   This puts UGREEN's updater at `/usr/lib/bc250-ch7218-fw/ch7218_fwu` and UGREEN's stock image at
   `/usr/share/bc250-ch7218-fw/firmware/CH7218A-IMG.G000.07.00.54.IMG`.
3. **Get this repo** (or download the "Source code" zip from the release page and unpack it):

       git clone https://github.com/humdrum725/bc250-ugreen-ch7218-firmware
       cd bc250-ugreen-ch7218-firmware

4. **Build and flash release 4** (read [docs/FLASHING.md](docs/FLASHING.md) first):

       sudo python3 tools/ch7218-flash.py --release

   It builds the release from UGREEN's 07.00.54, checks its SHA-256, and asks once before it writes anything: type FLASH, then
   follow the power-cycle steps it prints. It doesn't matter whether the adapter runs 07.00.54, 07.00.69, MastaG's copy of either
   or an earlier release. Add `--guided` for spoken instructions if the screen stays black (needs a sound device that is not
   HDMI: a USB/BT headset, a DualSense, or a Steam Controller's grips).
5. **Optional, build it yourself and check it in the simulator** (needs `s51` from `sdcc`):

       python3 build/build.py --stock /usr/share/bc250-ch7218-fw/firmware/CH7218A-IMG.G000.07.00.54.IMG --release 4 r4
       sh sim/run-all.sh out/r4.bin
       sudo python3 tools/ch7218-flash.py out/r4.IMG
6. **Optional, log the link:** `sudo python3 tools/ch7218-watch.py --minutes 60`, see [docs/LOGGING.md](docs/LOGGING.md).

To go back to stock at any time: `sudo python3 tools/ch7218-flash.py /usr/share/bc250-ch7218-fw/firmware/CH7218A-IMG.G000.07.00.54.IMG`.
Details for every step, other distributions and UGREEN's own download: [docs/BUILDING.md](docs/BUILDING.md).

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
- [research/README.md](research/README.md): inside the CH7218 firmware: function and register tables for 27 versions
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
- Dolby Vision: the kernel patch builds on work by CroqueMr and Bryan Hoban (dangerouslaser); see [pull request 52](https://github.com/MastaG/linux-cachyos-bc250/pull/52).
- A r/Bazzite post, ["My theory re: UGREEN adapter
  issues"](https://www.reddit.com/r/Bazzite/comments/1qdauwk/my_theory_re_ugreen_adapter_issues/), got me testing
  bandwidth and DSC. My tests agree with its point that the TV's DSC support matters.
- The UGREEN tool zip attached to Bazzite issue [#4532, "VRR doesn't work when using a UGREEN DisplayPort-to-HDMI
  cable"](https://github.com/ublue-os/bazzite/issues/4532) was my first copy of UGREEN's update package.
- **Cralant** tested this firmware on a different-design CH7218 DP-to-HDMI adapter (flashing UGREEN stock 07.00.54, then
  this project's image) - the first confirmation it runs beyond my own units.
- **kamicane** independently validated the `vrr-60hz` change on a 60 Hz-max display through an adapter on 07.00.69 (a
  different base firmware), confirmed 59.94 Hz works, and demonstrated reading the flash back over AUX - scripts and the
  07.00.69 analysis: https://github.com/kamicane/ch7218-60hz-vrr
- Chrontel's [CH7218A brief datasheet, rev
  1.5](http://chrontel.com/upFiles/images/US/By%20Product/CH7218/Datasheets/CH7218A%20Brief%20Datasheet_Rev%201.5.pdf)
  (PDF on Chrontel's site): features, block diagram and pinout. It has no register descriptions.
- **UGREEN** and **Chrontel** make the adapter and its firmware. This project is independent, not endorsed by either, and
  would gladly collaborate with either. It ships only its own patches and tools - you build the firmware yourself from the
  image already on your adapter - and redistributes none of UGREEN's or Chrontel's firmware. UGREEN's support team have
  let me know they are not able to provide their firmware.
- This was completed with significant and substantial amounts of AI usage, but also copious amounts of human
  curiosity, ingenuity, and troubleshooting. You have been warned.

## License

[MIT No Attribution (MIT-0)](LICENSE): use it in anything, including GPL and closed projects, firmware vendors' own
products included. Credit is appreciated, not required.

The license covers this project's own files only. UGREEN's and Chrontel's firmware, the images you build from it, and
UGREEN's updater stay theirs.
