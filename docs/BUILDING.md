# Building

## 0. Check you have the tools

Tested on CachyOS with MastaG's BC-250 kernel and his `bc250-ch7218-fw` package (it provides UGREEN's updater and a copy
of the stock image). Packages (Arch/CachyOS names):

| Needed for | Package | Check |
|---|---|---|
| everything | `python` (3.8 or newer) | `python3 --version` |
| building | `sdcc` (provides `sdas8051`, `sdld`) | `sdas8051 -h` |
| simulators | `sdcc` (provides `s51`), `binutils` (`objcopy`) | `s51 -v`, `objcopy --version` |
| unpacking UGREEN's download (a RAR) | `unrar` or `7zip` | `unrar` / `7z` |
| flashing | MastaG's `bc250-ch7218-fw` | `ls /usr/lib/bc250-ch7218-fw/ch7218_fwu` |
| logging, flashing, DSC tools | a kernel with `/dev/drm_dp_aux*` (MastaG's has it) | `ls /dev/drm_dp_aux*` |

    sudo pacman -S --needed python sdcc binutils unrar bc250-ch7218-fw

`bc250-ch7218-fw` comes from MastaG's `bc250-cachyos` pacman repository. If you run his BC-250 kernel you already have
that repository; otherwise add it first, as described in his README ([add the BC-250 package
repository](https://github.com/MastaG/linux-cachyos-bc250#1-add-the-bc-250-package-repository)). The package installs UGREEN's updater (`/usr/lib/bc250-ch7218-fw/ch7218_fwu`), which the flash
wrapper needs, and a copy of UGREEN's stock image that you can use for step 1.

Ghidra is only needed for [DECOMPILE.md](DECOMPILE.md).

## 1. Get UGREEN's stock image (07.00.54)

You need `CH7218A-IMG.G000.07.00.54.IMG` with this SHA-256:

    a0d2643fed0c17b6b2cbdb27b5b77533745aa578e545217e9d13ad868a0dcb80

Where it comes from: UGREEN's "CH7218 Firmware Update Tool" download on MediaFire
(https://www.mediafire.com/file/ibuw3ezvcefcpwn/85564&85996-CH7218+Firmware+Update+Tool.zip.rar/file).
UGREEN's manual for the DP134 (85564) / DP135 (85596) links that file and calls 07.00.54 the latest firmware for HDR/VRR
problems (https://m.media-amazon.com/images/I/81ks1w+SzEL.pdf). MastaG's bc250-ch7218-fw package also installs it as
`/usr/share/bc250-ch7218-fw/firmware/CH7218A-IMG.G000.07.00.54.IMG`. The hash is what matters: any copy with it works.

MastaG's modified 54 images (`...07.00.54.nowatchdog-tmds.IMG`, `...nowatchdog-tmds+frl.IMG`) also work as `--stock`:
they are stock plus one or two watchdog bytes, so the builder undoes those bytes, checks the result against the stock
SHA-256 above, and says so in its output. Any other modified image, and every 07.00.69 image, is refused. The release
already contains MastaG's TMDS watchdog edit (`tmds-watchdog-off`), so starting from his modified copy gives the same
image.

    sha256sum CH7218A-IMG.G000.07.00.54.IMG

The zip also has a `FW_Data.bin` (version 09.07.00, "RecepC to HMI,Charge"): that is for a different product. Do not use it.

## 2. Build

    python3 build/build.py --stock CH7218A-IMG.G000.07.00.54.IMG --release 1 mybuild

With no patch names it builds the release set from `build/release-patches.txt` (one name per line). To build your own
selection, list the names after the build name, e.g. `... mybuild tmds-watchdog-off version clock-watch`.

Output: `out/mybuild.IMG` (to flash), `out/mybuild.bin` (code area, for the simulators), `out/mybuild.txt` (build report
with every change and the image SHA-256). Any failed check stops the build with `BUILD STOPPED: ...` and writes nothing.

What build.py checks: the stock image hash; that every patch finds the original bytes it expects; that replaced bytes are
whole instructions and no stock jump lands inside them (using `build/codemap-07.00.54.txt`, a list of code/data address
ranges, and a small 8051 decoder); that every new jump lands on an instruction start; that new code fits before the
image's data area. Then it fixes the length header and checksum and parses the result back.

You can build any subset of patches, but some depend on others: `rs-error-log` needs `avr-receiver`;
`slow-keepalive` works through `watchdog-recheck`. The release set is tested together.

## 3. Simulate

    sh sim/run-all.sh out/mybuild.bin

Every simulator runs its patched routines in the 8051 simulator from a known start state and checks the result. A
simulator run on an image without its patch fails on purpose.

## Reproducible

The same stock image, patch files and `--release` number always give the same image. The build report lists the SHA-256
of every patch file used.
