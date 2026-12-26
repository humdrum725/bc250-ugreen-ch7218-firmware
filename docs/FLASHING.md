# Flashing

**Risk:** flashing can brick the adapter. Every image built here was flashed many times on the test adapters without a
brick, and every bad test build still answered on AUX so it could be reflashed. That is not a guarantee.

## The flasher

This repo does not contain one. `tools/ch7218-flash.py` runs UGREEN's own Linux updater `ch7218_fwu`, unmodified, which
MastaG's `bc250-ch7218-fw` package installs (`/usr/lib/bc250-ch7218-fw/ch7218_fwu`; on other distros copy it from that
package, or give `--flasher PATH`). Install it with `sudo pacman -S bc250-ch7218-fw` (MastaG's `bc250-cachyos`
repository, see [his README](https://github.com/MastaG/linux-cachyos-bc250#1-add-the-bc-250-package-repository)). The wrapper checks the updater's SHA-256 before running it:

    79a87d9d0f4def58a3792661c1055de26d8f9cf29f0537ab316d31826bc42788

MastaG's package note, which applies here too: it is not endorsed by UGREEN or Chrontel; if either company asks for a
file to be removed, it will be. I am waiting for UGREEN's reply about providing their tool publicly.

On Windows, UGREEN's own tool (in the same MediaFire zip) can flash any image too (AUX, Browse, Burn).

## Flash

    sudo python3 tools/ch7218-flash.py out/r1.IMG --stock /usr/share/bc250-ch7218-fw/firmware/CH7218A-IMG.G000.07.00.54.IMG

For your own patch selection (an image the wrapper does not know), add `--allow-self-built`; the build report
`out/NAME.txt` must sit next to the image. `--stock` can also point at UGREEN's download or MastaG's modified 54 copies.

It shows the adapter's current firmware and the image, asks you to type FLASH (any case), flashes, then asks you to
power-cycle the adapter and press Enter. Power cycle means: unplug the adapter from the BC-250,
unplug the HDMI cable from the adapter, wait 5 seconds, plug both back in. Unplugging both ends is simply
the sure way; the new firmware only starts once the chip has really been without power.

The lines between the FLASH prompt and the power-cycle prompt ("Open Device OK", "CT412 FW Update Success", the
"Verfily" spelling) come from UGREEN's updater, not from this project.

If the adapter reports the same version before and after (for example a re-flash of the same release), the version check cannot
tell the two apart; that is expected. It then checks for 60 s that the adapter answers, reports
the new version and gets a locked HDMI link. If not, it offers to flash the stock image back.

A new image only runs after that power cycle: the chip loads its image at power-on.

**While it is flashing, do not unplug the adapter or either cable, and do not interrupt the command** (no
Ctrl-C, no suspend). Only power-cycle when the tool tells you to, after it reports success. The wrapper refuses images
for other products (USB-C docks and cables use the same chip family but different firmware: see OTHER-FIRMWARE.md).

## Images the wrapper accepts

- UGREEN stock 07.00.54 and 07.00.69, and the releases listed in [RELEASES.md](RELEASES.md), recognized by SHA-256.
- Any image listed in the `SHA256SUMS` of MastaG's installed bc250-ch7218-fw package, including future versions of his
  package (it is read at run time).
- Your own build, with `--allow-self-built` and its build report next to it.

For `--stock` (the recovery copy) it takes UGREEN's 07.00.54 or MastaG's modified 54 copies; for those it restores the
original bytes and checks the stock SHA-256 before using it. UGREEN's 07.00.69 is accepted too (and required for an adapter
that runs 69, see below). Which firmware the adapter is running now (stock, MastaG's,
this project's) does not matter: the updater overwrites it.

## Adapters that run 07.00.69

No hardware difference is known between adapters that ship with 07.00.54 and with 07.00.69. My own test adapters all shipped
with 54, so **I have not run this firmware on one that shipped with 69.** The wrapper asks for an extra step there, mainly
to make sure that you have the right recovery copy:

    sudo python3 tools/ch7218-flash.py out/r1.IMG --force-69 --stock /usr/share/bc250-ch7218-fw/firmware/CH7218A-IMG.G000.07.00.69.IMG

- It shows a note and asks you to type `MY ADAPTER RUNS 69` (any case), and then FLASH.
- The recovery copy must be UGREEN's 07.00.69, which MastaG's package includes. 54 is refused as a recovery copy here,
  so that you can go back to exactly what the adapter came with.
- Keep using the 69 image as `--stock` later on. Once a release from here is on the adapter it reports 07.00.NN, and the
  wrapper can no longer tell that it came with 69.
- Please report how it went, good or bad ([REPORTING.md](REPORTING.md)).

If you only put 69 on a 54 adapter yourself, the same steps apply: the wrapper cannot tell the difference. Any other
version (not 54, 69 or one of my releases) needs the typed confirmation I UNDERSTAND. There is no way to turn a 69 image
into a 54 image, and none is needed: the 54 image is UGREEN's public download.

## Recovery

- **Back to stock:** flash UGREEN's 07.00.54 (`sudo python3 tools/ch7218-flash.py /usr/share/bc250-ch7218-fw/firmware/CH7218A-IMG.G000.07.00.54.IMG`).
  My release numbers stay below 54 on purpose, so UGREEN's tools and MastaG's package always see stock as newer.
- **Adapter answers but no picture:** reflash stock (the adapter must still answer on AUX; the wrapper checks that).
- **Adapter does not answer at all:** it cannot be reflashed over AUX. Try another power cycle, another port and cable.
  No recovery path without AUX is known yet.
- The adapter's flash **can** be read back over AUX (read-only) with `tools/ch7218-dump.py` - SPI fast-read `0x0B`
  through the controller the firmware exposes; UGREEN's updater uses the same read for its verify step. It returns a
  PARTIAL image (`0x0000-0xEFFF`; the per-unit area above is skipped) for inspection/comparison, not a flashable backup.
  The stock 07.00.54 IMG remains the recovery image to flash.

## Guided mode: works with a black screen (`--guided`)

If a new image gives no picture, you cannot read the instructions for undoing it. `--guided` speaks them:

    sudo python3 tools/ch7218-flash.py out/r1.IMG --stock /usr/share/bc250-ch7218-fw/firmware/CH7218A-IMG.G000.07.00.54.IMG --guided

**You need a sound device that is not HDMI**, because a broken adapter carries no HDMI sound either: a USB or Bluetooth
headset or speaker, a DualSense (built-in speaker), or a Steam Controller (2026) — it speaks the steps through its grip
actuators over HID (no sound server needed; set the level with `--grip-gain`, about 2 is clear). HDMI and virtual outputs
are not offered. When a Steam Controller is the only non-HDMI device, it is picked automatically.

The terminal shows the same steps with a bar that fills while you hold a key (`python3 tools/ch7218_ui.py` plays a demo that touches nothing).

1. Before anything is flashed there is a sound check, which you answer with a held key. That proves both work.
2. After the flash the voice tells you to power-cycle the adapter, then checks the version and the HDMI link.
3. It says what it found. Every instruction repeats each minute until you react.

| Hold | For | Does |
|---|---|---|
| Ctrl | 2 s | go on / check again / "yes, I have a picture" |
| Space | 3 s | put the recovery copy (UGREEN's original firmware) back |
| Escape | 3 s | stop, change nothing more |

The firmware is only put back when you hold Space; nothing happens by itself. The keys are read directly from the
keyboard, so they work without window focus. Pressing another key at the same time cancels the hold. Nothing else is looked at, only while the tool waits for you, and
nothing is stored. Over SSH, type `ok`, `revert` or `stop` and Enter (what you type is not shown).

**What it cannot do:** an adapter that does not answer on AUX cannot be reflashed. The voice then talks you through more
power cycles and checks again.

`--rehearse` instead of `--guided` runs every check including the sound and key check and then stops without flashing.
`--audio-device NAME` skips the question; `--audio-command 'CMD {file}'` uses your own player; `--grip-gain G` (0 to 4,
default 1) sets the loudness when a Steam Controller is the guided device.
**Status:** the flash and the guided power-cycle have been used on real hardware (a release flashed from stock with
`--guided`, using a Steam Controller as the audio device). The on-failure recovery path (hold Space to put the original
firmware back) is still only tested offline (`sim/test-flash-tool.py`) with a simulated adapter, not yet in a real failed flash.
