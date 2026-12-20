# Releases

## Numbering
The adapter reports its firmware as 07.00.NN. UGREEN's stock is 07.00.54. My releases use NN = 01, 02, 03 ... (set by
`build.py --release N`) and always stay below 54, so UGREEN's tools and MastaG's package treat stock as newer and you can
always go back. Each release lists the SHA-256 of its image (built from the stock image with the listed patches), and
the flash wrapper's list of known images is updated with it.

## Making a release (checklist)

Every new release goes through all of these before it is tagged:

1. Patch changes: each changed patch has its simulator updated and `sh sim/run-all.sh` passes.
2. `build/release-patches.txt` lists the new set; build with `--release N` (N = previous + 1, never 54 or higher).
3. Hardware test on a real adapter, top to bottom as a user would: from UGREEN stock, from MastaG's modified 54, and
   from the previous release (build, flash with the wrapper, power cycle, link check, picture).
4. `tools/ch7218-flash.py`: add the new image's SHA-256 to `KNOWN` and keep every older release in it, so people can
   still flash or recognize them.
5. This file: a new section with the base, the patch list, what changed, and the image SHA-256.
6. Review the full change, then tag `v07.00.NN`. No images are attached: everyone builds their own and compares the
   hash with the one listed here.

## 07.00.01 (first public release)
Base UGREEN 07.00.54. Patches: tmds-watchdog-off version dsc-cap-read-fix vrr-60hz link-counters vrr-sink-range
sink-debounce retrain-guard watchdog-recheck avr-receiver rs-error-log link-state-log slow-keepalive dsc-pps-wait
freesync-hdmi host-restart stream-retry clock-watch.
Image SHA-256 (`build.py --release 1`, which builds the set in `build/release-patches.txt`):
`0e04bfde6d39ae1b823c05a09f25e38485f61f423f211aa60fca8dbd8e4a5f25`
