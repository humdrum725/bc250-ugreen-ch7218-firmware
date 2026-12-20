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

If the adapter reports 07.00.01 before and after (for example a re-flash of the same release), the version check cannot
tell the two apart; that is expected. It then checks for 60 s that the adapter answers, reports
the new version and gets a locked HDMI link. If not, it offers to flash the stock image back.

A new image only runs after that power cycle: the chip loads its image at power-on.

**While it is flashing, do not unplug the adapter or either cable, and do not interrupt the command** (no
Ctrl-C, no suspend). Only power-cycle when the tool tells you to, after it reports success. The wrapper refuses images
for other products (USB-C docks and cables use the same chip family but different firmware: see OTHER-FIRMWARE.md).

## Images the wrapper accepts

- UGREEN stock 07.00.54 and the releases listed in [RELEASES.md](RELEASES.md), recognized by SHA-256.
- Any image listed in the `SHA256SUMS` of MastaG's installed bc250-ch7218-fw package, including future versions of his
  package (it is read at run time).
- Your own build, with `--allow-self-built` and its build report next to it.

For `--stock` (the recovery copy) it takes UGREEN's 07.00.54 or MastaG's modified 54 copies; for those it restores the
original bytes and checks the stock SHA-256 before using it. Which firmware the adapter is running now (stock, MastaG's,
this project's) does not matter: the updater overwrites it.

## If your adapter did not come with 07.00.54

All test adapters shipped with 07.00.54. If yours reports 07.00.69 (or anything else) before you ever flashed it, it may
be a newer hardware revision, and nothing here has been tested on such a unit. Going back to 54 is UGREEN's own
downgrade path (flash their public 07.00.54 image with their updater), and my builds need 54 as the base. Do that at a
higher risk than described above. The wrapper asks for an extra confirmation in that case.
There is no way to turn a 69 image into a 54 image, and none is needed: the 54 image is UGREEN's public download.

## Recovery

- **Back to stock:** flash UGREEN's 07.00.54 (`sudo python3 tools/ch7218-flash.py /usr/share/bc250-ch7218-fw/firmware/CH7218A-IMG.G000.07.00.54.IMG`).
  My release numbers stay below 54 on purpose, so UGREEN's tools and MastaG's package always see stock as newer.
- **Adapter answers but no picture:** reflash stock (the adapter must still answer on AUX; the wrapper checks that).
- **Adapter does not answer at all:** it cannot be reflashed over AUX. Try another power cycle, another port and cable.
  No recovery path without AUX is known yet.
- The adapter's flash cannot be read back over AUX, so there is no "backup" of what is on it: the stock image is the
  backup.

## Planned for an early update

An opt-in guided mode that does not need the screen: spoken instructions on a non-HDMI audio device (because a broken
adapter carries no HDMI audio, e.g. a USB/Bluetooth headset or a game controller with a speaker) and a keyboard
trigger to flash stock back, repeated until you act or remove the adapter.
