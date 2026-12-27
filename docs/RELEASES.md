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
3. Hardware test on a real adapter, top to bottom as a user would: from UGREEN stock and from the previous release
   (the two realistic upgrade paths - build, flash with the wrapper, power cycle, link check, picture). The
   MastaG-modified-54 round is optional; flashes have been reliable, so from-stock + previous-release is the standard set.
4. `tools/ch7218-flash.py`: add the new image's SHA-256 to `KNOWN` and keep every older release in it, so people can
   still flash or recognize them.
5. This file: a new section with the base, the patch list, what changed, and the image SHA-256.
6. If a tool changed: `python3 -I sim/test-flash-tool.py` passes.
7. Review the full change, then tag `v07.00.NN`. No images are attached: everyone builds their own and compares the
   hash with the one listed here.

## 07.00.01 (first public release)
Base UGREEN 07.00.54. Patches: tmds-watchdog-off version dsc-cap-read-fix vrr-60hz link-counters vrr-sink-range
sink-debounce retrain-guard watchdog-recheck avr-receiver rs-error-log link-state-log slow-keepalive dsc-pps-wait
freesync-hdmi host-restart stream-retry clock-watch.
Image SHA-256 (`build.py --release 1`, which builds the set in `build/release-patches.txt`):
`0e04bfde6d39ae1b823c05a09f25e38485f61f423f211aa60fca8dbd8e4a5f25`

## 07.00.02
Base UGREEN 07.00.54. Same patch set as 07.00.01. One patch changed: **sink-debounce** is revised so that, while a clock
request is pending and the HDMI clock is off (right after a mode evaluation), the blip is no longer waited out — the stock
teardown runs, which keeps the request and retrains the link at a rate chosen for the new mode (counter 0x5dff / logger
field `keep5dff`). This fixes a stuck clock ("no signal") after a live DSC off -> on change, seen through an AV receiver.
Image SHA-256 (`build.py --release 2`):
`ab8b46566343a4601a821cd64e729807b5124332582421d9834f38eb4d48e769`

## 07.00.03
Base UGREEN 07.00.54. Adds one patch to the 07.00.02 set and revises one:
- **link-retry** (new): after FRL training gives up (6 rounds), restart it - about 1 s after a short re-connect pulse
  (e.g. an AV receiver switching back to this input), otherwise at 5/10/20 then every 60 s - so the picture returns
  without a PC re-detect. Only in the exact gave-up state; a working link, TMDS, a sleeping sink or a running train never
  match (counter 0x5dd1 / logger field `tel5dd0`).
- **vrr-sink-range** (revised): when the sink has no usable HF-VSDB range (VRRmin == 0, e.g. FreeSync only via the AMD
  VSDB), fall back to stock behavior (advertise when the strap is set) instead of gating VRR off - so AMD-VSDB-only
  displays keep the VRR they get on stock 07.00.54.
Image SHA-256 (`build.py --release 3`):
`16ca51f5a0c7c5ef71769a573f7da65c752fa811a1bd6762e5d2078926fde039`
Hardware-validated: link-retry (an AV-receiver input-switch), vrr-sink-range (an AMD-VSDB-only display), the
sink-debounce stuck-clock fix (carried from release 2), and flashing from stock and from release 2.

Note: because the sink-debounce patch changed, building `--release 1` from this tree no longer reproduces 07.00.01. To
rebuild an earlier release, check out its tag (e.g. `v07.00.01`), which carries that release's patch sources. Each tag
reproduces its own listed SHA-256.

## 07.00.04
Base UGREEN 07.00.54. Patches: tmds-watchdog-off version dsc-cap-read-fix link-counters vrr-sink-range sink-debounce
retrain-guard watchdog-recheck avr-receiver rs-error-log link-state-log dsc-pps-wait freesync-hdmi-dv host-restart
stream-retry clock-watch link-retry dsc-peak-no-reset keepalive-1s-ddc vrr-low-limit edid-refresh passthrough-off.

| Patch | Fixes | Source of the problem |
|---|---|---|
| freesync-hdmi-dv (replaces freesync-hdmi) | the TV never switched to Dolby Vision on AMD graphics | my freesync-hdmi in 07.00.01 to 07.00.03 took the only packet slot |
| passthrough-off (new) | black screen when 4K120 with DSC is replaced by 4K60 without a gap | stock: DSC pass-through goes off only when the old signal ends |
| edid-refresh (new) | stuck on a receiver's 1080p list or the adapter's built-in list | stock: display drops under about 1.1 s are ignored |
| dsc-peak-no-reset (new) | short black flashes at 4K120 | stock: DSC decoder reset on a high level without an error |
| keepalive-1s-ddc (replaces slow-keepalive) | a lost link was noticed late | stock stops checking; my slow-keepalive checked every 8 s |
| vrr-low-limit (replaces vrr-60hz) | no VRR below 59 Hz | stock: above 60 Hz only; my vrr-60hz: fixed 59 Hz |

**Flash tool:** `--release` builds and flashes in one step, from any earlier firmware. Adapters on 07.00.69 need no extra option.

Image SHA-256 (`build.py --release 4`):
`432014a4bf608aa1f7aef2238878e12509c8f8f1bfdd586db84625f00f8187cb`
Tested on hardware as test build 07.00.53 (everything except passthrough-off) and 07.00.52 (the same as this release apart from
the version byte and the checksum). With 07.00.53, setting the pass-through bits by hand during a normal 4K60 picture made the TV
lose it within 2 s. With 07.00.52, a new 4K60 signal with those bits set was cleaned up and shown, 5 of 5 times. On 07.00.53: Dolby Vision profile 8.1 at 4K60
with DD+ Atmos (Kodi, LG B4 behind a Denon AVR-S760H), a TV switched off and on behind the receiver, and 4K120 HDR with DSC.
Dolby Vision also needs a kernel patch and a player: see [the README](../README.md#dolby-vision).
vrr-low-limit, on 07.00.52: 4K at 50 Hz HDR10 with a 45 fps window, the LG B4 shows VRR and a changing rate; the signal held
for 30 s with VRR off on the PC and 45 s with it on. No kernel change was needed. The flash was from test build 07.00.45, not from stock or release 3.
The final image was flashed with `ch7218-flash.py --release --guided` on 2026-12-27, from 07.00.52: version 07.00.04 read back, link and
4K60 HDR picture good. An upgrade from stock or release 3 to this release has not been tried; every image is complete and replaces what is there.
