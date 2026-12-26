# Known issues and open questions

- **Noise with DSC, not fixed.** Reported as blocks that stay on screen (issue #3). On my LG B4 behind a Denon receiver I have seen noise
  over the whole screen twice, with test build 07.00.45. No error flag was set, so the firmware has nothing to react to. A decoder reset and
  a restart of the HDMI side didn't clear it, a restart of the DisplayPort side did. A change of refresh rate usually does that.
- **The FreeSync label comes about 3 s after a picture starts** (07.00.04), because the adapter looks for Dolby Vision or HDR10+ first.
- **A Dolby Vision or HDR10+ packet that starts in the middle of a picture with VRR on is not picked up** until the next picture start.

- **Short black flashes on some monitors.** A Samsung G90XF drops its "receiver ready" signal for about 0.6 s now and
  then. On this monitor the cause is the adapter's own DSC decoder reset, which stock 07.00.54 also does without any
  error (tested by hand, see [research/DSC.md](../research/DSC.md)). sink-debounce keeps the link up through most of
  them, and since 07.00.04 dsc-peak-no-reset skips that reset when there is no error. An LG TV behind a receiver showed
  one such blip in a 6.5-hour idle test.
- **Stuck HDMI clock after a live DSC off -> on change.** Recovered by clock-watch in about 6 s (tested on one TV
  through one receiver). Which everyday actions trigger it (refresh-rate change, HDR toggle, game mode switches) is not
  mapped yet. If the picture does not come back, unplug the HDMI cable at the adapter for ~5 s. Reports welcome.
- **A few extra seconds to bring up DSC after a cold power-cycle or flash.** `sink-debounce` holds the pending clock
  request and lets the link settle rather than racing, so DSC/picture can take a couple seconds longer to appear. This is
  the trade that avoids the stuck clock above (clock-watch stays idle - no fault), not a regression.
- **The FRL rate after a retrain can differ** (for example 4L6 at first link-up, 4L10 after a re-detect). Both work;
  higher rates need more cable headroom.
- **"8b" with 4:2:2 on LG TVs** is a label only: the picture is 10 bit.
- **Some AV receivers stay silent after a live no-DSC -> DSC change** (seen on a Denon AVR-S760H until it restarts).
  That is why the firmware offers DSC from the first link-up behind receivers.
- **Untested here:** keepalive-1s-ddc (my displays always send a hot-plug pulse), dsc-pps-wait (a warm-reboot issue reported
  by others), VRR at exactly 60 Hz.
- **No recovery without AUX.** An adapter that does not answer on AUX after a flash cannot be reflashed from the PC.
  This has not happened on the test units.
- Hardware revisions: unknown (all test units are from one purchase and shipped with 07.00.54). Adapters that ship
  with 07.00.69 are untested here; the flash wrapper refuses them unless forced (FLASHING.md).
- Distributions other than CachyOS with MastaG's BC-250 kernel: untested.
