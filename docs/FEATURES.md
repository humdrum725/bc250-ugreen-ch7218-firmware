# Features (patches)

Every patch is a text file in `patches/`. It states the original bytes at each address it changes, so the build stops
if it is applied to anything but UGREEN 07.00.54. New code goes into free space after the stock code. The release set
is `build/release-patches.txt` (order matters only for placement; the build checks overlaps).

Test status uses these words:
- **hardware**: running on the test adapters and its effect was seen on real displays (which ones is stated)
- **simulated**: the patched routine passes its 8051 simulation (`sim/`), every patch has one unless noted
- **running**: in the release set on the test adapters, nothing bad seen, but its benefit was not measured separately
- **untested**: the situation it is for has not happened on the test setup

| Patch | What it does | Status |
|---|---|---|
| tmds-watchdog-off | MastaG's one-byte edit: the TMDS/SCDC watchdog no longer counts down (fixes black picture after equipment was off) | hardware (MastaG's tests, and mine) |
| version | release number in the version byte, shown as 07.00.NN (below stock 54 on purpose) | hardware |
| dsc-cap-read-fix | DSC capability (DPCD 0x060) no longer reads back 0 after a flag is set, so the GPU keeps DSC across re-detects | hardware |
| vrr-low-limit | HDMI VRR from the lowest rate the display names in its EDID (stock: only above 60 Hz). Replaces vrr-60hz, which started at 59 Hz | hardware: LG B4 (lowest rate 40 Hz) behind a Denon receiver, 4K at 50 Hz: the TV shows VRR and a changing rate |
| link-counters | logger counters: locked/lost polls, retrains, link-ups | hardware (logging) |
| vrr-sink-range | advertise VRR to the GPU only when the HDMI sink's EDID has a VRR range; clears a stale range on each EDID read | simulated; running (LG: VRR 40-120 Hz) |
| sink-debounce | ignore short "receiver ready" blips instead of tearing the link down | hardware: Samsung G90XF (fewer black flashes); the blips themselves still happen, see KNOWN-ISSUES |
| retrain-guard | don't retrain an FRL link that SCDC still reports as locked | simulated; running |
| watchdog-recheck | confirm a lost lock before the watchdog retrains; a failed SCDC read never counts as "locked" | simulated; running |
| avr-receiver | AV-receiver detection, DSC from the first link-up, 8G x4 minimum for uncompressed output, SCDC telemetry, FRL give-up counter | hardware: Denon AVR-S760H -> LG |
| rs-error-log | logs the sink's Reed-Solomon error count when it changes | hardware (logging) |
| link-state-log | logs FRL state at every call of the sink link function | hardware (logging) |
| keepalive-1s-ddc | after the stock watchdog window, check the link once a second (before: every ~8 s); skips a check while a monitor-control transfer is waiting. Replaces slow-keepalive | simulated; running |
| dsc-pps-wait | always wait the full time for a new DSC PPS (stock may end early on a stale buffer) | simulated; untested (aimed at a warm-reboot problem reported by others) |
| freesync-hdmi-dv | every picture starts with vendor packets (Dolby Vision, HDR10+). Only with VRR on and no such packet for about 3 s, AMD's FreeSync packet is sent on instead. Replaces freesync-hdmi, which blocked the Dolby Vision label | hardware: LG B4 behind a Denon receiver switches to Dolby Vision by itself, and the FreeSync packet is back about 3 s after a normal picture starts |
| host-restart | restart the firmware in memory on a host command (tools/ch7218-unstick.py), plus a main-loop snapshot for the logger | hardware (restart works; it does not fix the stuck clock) |
| stream-retry | retry a stream event that arrives during the DSC-enable wait | hardware: harmless, but not what fixes the stuck clock; kept as a defensive change |
| clock-watch | recover the "stuck HDMI clock" after a live DSC off -> on change: re-request the clock if it stays off ~6 s while the link is locked | hardware: LG via Denon, recovered on the first try; see KNOWN-ISSUES |
| link-retry | restart FRL training after it gave up, so the picture returns without a re-detect by the PC | hardware: an AV receiver's input switch |
| dsc-peak-no-reset | no DSC decoder reset when only a peak value is high and no error is set. Each of those resets is a short black flash on some monitors | hardware: Samsung G90XF, 32 hours at 4K120 without a flash |
| edid-refresh | read the display's mode list again after a short signal drop, and reconnect the PC only if it changed. While the built-in list is in use, keep asking the display for its own | hardware: with the TV off, a Denon receiver offered 1080p only; after the TV came back the adapter read the new list and 4K120 returned |
| passthrough-off | when an uncompressed signal starts and DSC pass-through is still on from the signal before, run the stock "signal ended" cleanup first | simulator with the register values of a logged black screen (LG B4, 120 Hz with DSC to 60 Hz without, the TV had no picture). The TV stayed black for 37 s after that state ended, which this does not explain. Hardware: setting the bits by hand blacks out a good 4K60 picture within 2 s; with the patch, a new 4K60 signal clears them, 5 of 5. Not yet seen to act on a fault that came by itself |

## The stuck HDMI clock (what clock-watch fixes)

Trigger: DSC is switched on while a picture is up (for example a no-DSC mode followed by a DSC mode). With my patch set
the adapter could then keep its HDMI clock off: the link stays locked and the TV connected, but the TV shows "no signal".
Unplugging the HDMI cable at the adapter for a few seconds brought it back. UGREEN's stock 07.00.54 did not get stuck in
the same test: its link in the no-DSC phase was unstable (the sink kept reconnecting), and each reconnect made the
firmware request the clock again. My sink-debounce/retrain-guard/receiver changes keep that phase stable, so the stock
firmware's accidental retry no longer happens; the clock request it does send is consumed while the clock is off.
clock-watch notices the state and requests the clock directly. Which of my patches removes the accidental retry has not
been isolated yet (one-patch-at-a-time builds are planned).

## Design rules

- The build refuses anything but UGREEN 07.00.54 (SHA-256) and checks every patched byte against the original.
- Every feature has a counter or flag the logger reads, so its effect is visible in logs.
- The firmware's interrupt path is avoided; changes hook the main loop or existing calls.
- The chip's key-storage areas are never read, dumped or published.
