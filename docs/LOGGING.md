# Logger fields and event lines

Every logger line starts with a timestamp. `adapter ...` lines are written whenever any field changes, `heartbeat ...`
once a minute, `connector ...` when a DRM connector changes, `kernel ...` for DRM/amdgpu kernel lines.
On stock firmware the fields my patches add read 0.

## Event lines: what to grep for

| Line | Meaning |
|---|---|
| `start ... firmware 07.00.NN` | logger started; adapter firmware version |
| `DSC-ERROR persistent` / `DSC-ERROR cleared` | DSC chunk-length error (DPCD 0x20f bit 2) for >= 3 s with the link up (noise blocks; a re-detect fixes it) |
| `recover dead-start` / `recover hotplug` / `recover link-back` | FRL training gave up; re-detects (with --recover); link back |
| `re-unlock after AUX error` | adapter stopped answering (power cycle, unplug) and is back |
| `cw5dc5` first byte rising | clock-watch recovered a stuck HDMI clock |
| `rx241b` ef -> 4e/4f/6f and back | the HDMI sink dropped its "ready" bit (a sink-side blip) |
| `hpd2051` f0 -> e0 with `clk2298` starting 40 | stuck HDMI clock (should recover within ~6 s with clock-watch) |

## Adapter fields (firmware variables, XRAM address in the name)

| Field | Bytes | Meaning |
|---|---|---|
| wd5079 | 1 | FRL watchdog countdown (0x10 at link-up, 00 = stopped) |
| c5c6 | 2 | 0x50c5 training attempts / 0x50c6 retrain state |
| scdc0705 | 3 | firmware's SCDC read buffer (often SCDC 0x40 status: 5e = 4 lanes locked + ready; shared, use 0x5df0 on my builds) |
| mask514d | 1 | lane-lock mask for the current lane count (1e = 4 lanes) |
| tmds5054 | 1 | TMDS/SCDC watchdog state |
| pkt211b | 1 | source packet flags |
| vrr24bb | 1 | HDMI packet enables (0 = stream off) |
| tel5dd0 | 11 | link-counters: locked polls, retrains, lost polls, sink losses, link-ups, last SCDC |
| hpd2051 | 1 | sink state: bit 5 hot-plug, bit 4 ready (f0 = normal) |
| rx241b | 1 | sink receiver status (ef = normal) |
| edid5063 | 1 | EDID state |
| vrr5075 | 3 | sink VRR range from its EDID |
| st2056 | 1 | DSC decoder status: bit 0 = the error the PC sees as DPCD `0x20F` = `04`, bit 1 = the error the firmware resets by itself |
| rng205f | 1 | value the firmware compares with `0x8c` to decide on a DSC decoder reset |
| dsc50a1 | 7 | counters `0x50a1`-`0x50a7`; on 07.00.54: `50a1`/`50a7` resets at stream start, `50a2` resets for bit 1, `50a3` resets for `0x205f` |
| r22d1 | 1 | DSC decoder reset control (bits 1-2). A reset is much shorter than the 0.3 s between samples, so it usually won't show here; use the `dsc50a1` counters to see that one happened |
| pnr5dbb | 2 | dsc-peak-no-reset: high value seen now, decoder resets skipped |
| sel2253 | 1 | packet type sent on: 81 = vendor (Dolby Vision, HDR10+), 83 = FreeSync |
| dv5ddf | 1 | freesync-hdmi-dv: checks in a row with VRR and without a vendor packet (24 = switch to FreeSync) |
| er5da0 | 4 | edid-refresh: row offset, fingerprint of the reading so far (2 bytes), rows that timed out |
| er5db0 | 11 | edid-refresh: timer, passes left, flags, tries, fingerprint of the list in use (4 bytes), hold-off, short drops seen, reconnects |
| po5da4 | 1 | passthrough-off: uncompressed signals that started with DSC pass-through still on (each one was a black screen before) |
| ctl2290 | 1 | HDMI transmitter control |
| deb5de0 | 25 | 0x5de0-0x5df8: sink-debounce, retrain-guard, watchdog-recheck, dsc-pps-wait, keepalive-1s-ddc, avr-receiver and rs-error-log counters (byte map below) |
| ls5df9 | 6 | link-state-log: FRL state, FRL rate, skip flag, attempts, call counter, gate |
| clk2298 | 4 | HDMI-side clock; first byte bit 7 = enabled (c0... normal, 40... off) |
| irq504e | 2 | sink-check entries, sink-loss teardowns |
| int2401, int2409 | 1 each | interrupt status |
| r2282 | 1 | mode setup |
| dsc506b | 2 | DSC enables / disables |
| pps2180 | 4 | start of the DSC PPS buffer |
| dsc2252 | 1 | bit 6 = DSC stream on (the adapter passes DSC through; it does not decode it) |
| ms5dc1 | 3 | host-restart snapshot: event byte, main-loop pass counter (frozen = main loop hung), stream-retry counter |
| ms5dca | 6 | snapshot: pending events, last event, FRL state, FRL rate, link-poll countdown, second event byte |
| cw5dc0 | 1 | clock-watch tries in the current episode (0-3) |
| cw5dc5 | 3 | clock-watch total recoveries, stuck-pass counter (2 bytes) |
| cnt500e | 2 | stock stream-up / stream-off counts |
| cnt506a | 1 | stock mode evaluations |

Byte map of deb5de0 (0x5de0 + n): 0 blips ignored, 1 last wait steps, 2 teardowns after wait, 3 retrains skipped (still
locked), 4 watchdog rechecks that recovered, 5 PPS-wait early-valid ticks, 6 keep-alive tick, 7 keep-alive checks,
8 retrain-guard double-zero reads, 9 watchdog loss confirmed, 10 last SCDC read failed, 11 SCDC read errors,
12 DSC hidden, 13 DSC override, 14 receiver detected, 15 min-FRL raises, 16 SCDC 0x40 as read by the watchdog,
17 last SCDC Update_0, 18 Update_0 with character errors, 19 FRL give-ups, 20 EDID reads that hid DSC,
21 RSED updates, 22-23 RS correction count, 24 RS read errors.

## Plain DPCD fields

| Field | Meaning |
|---|---|
| dp003 | MAX_DOWNSPREAD advertised |
| dp107 | DOWNSPREAD_CTRL set by the GPU |
| dp200 | sink count, IRQ vector, lane status, align status, sink status |
| dp2203 | extended-caps copy of MAX_DOWNSPREAD |
| dp20f | DSC status (bit 2 = chunk-length error, the only one the adapter reports) |

The heartbeat also shows `ka16` (keep-alive checks since the logger started; the logger folds the 8-bit firmware
counter 0x5de7 into it and resets that counter, the only adapter write besides the unlock) and `dscerr` (DSC-ERROR
episodes since start).
