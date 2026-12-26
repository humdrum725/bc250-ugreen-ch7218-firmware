# DSC in the CH7218

"Read in the code" and "measured" are kept apart below. Measured means a BC-250 at 4K120 on 07.00.54 or a build based on it.

## Pass through or decode
Read in the code (07.00.54):
- At 3840x2160 and 4096x2160 above 95 Hz, the adapter passes DSC through to the display if the display's EDID lists both FRL and DSC over FRL. Other sizes have their own rules.
- Otherwise it decodes DSC and sends the picture uncompressed, or as 4:2:0 if that is too much for the display.
- A stream with DSC 1.1 to a display on the LG entry of the firmware's display list is not passed through.
- XRAM `0x5055` says which path was taken: bit 4 = passed through, bits 0 and 6 = decoded and sent uncompressed, bits 2 and 5 = decoded and sent as 4:2:0, bits 3 and 7 = uncompressed input sent as 4:2:0.
- In 07.00.69, displays with the maker name "SAMSUNG" no longer get pass-through at 4K from 95 Hz.

Measured: `0x22F4` reads `B3` at 4K120 with DSC passed through. An LG OLED shows "DSC" in its own signal information.

The decoder block still follows the stream while it is passed through, and the firmware still resets it. That matters for the next part.

## Short black flashes: the adapter's own reset
**Measured on a Samsung Odyssey G90XF, stock 07.00.54, 4K120 HDR with DSC.** I pulsed the decoder reset (`0x22D1`, bits 1 and 2) by hand five times on a good picture. Each time the monitor dropped its "receiver ready" signal within 0.03 s and came back after 0.4 to 0.5 s, with a black flash on the screen. After the first pulse the stock firmware reset the decoder three more times by itself, with no error bit set.

**Why stock does that:** in pass-through, 07.00.54 resets the decoder when a buffer level (`0x205F`) goes above `0x8C`. No error is needed. Earlier versions use `0xA0`. The table is in [README.md](README.md).

So on this monitor the flashes come from the firmware. That corrects what KNOWN-ISSUES said before ("the cause is on the display side"). It does not prove that every flash on every display has this cause. A build without this reset is on trial here for the next release.

Losing the picture through an AV receiver with DSC **off** (4K120 4:2:2) is a different problem. It happens on stock firmware too.

## The error that stays (DPCD `0x20F` = `04`)
Measured here, on displays that get DSC passed through:
- 38 errors in three and a half days. 30 came 3 to 7 s after a signal start, 8 on a running picture.
- Most end within about 2 s, because the buffer level also goes over the limit and the firmware resets the decoder.
- Some stay: 25, 35 and 51 minutes in the longest cases.
- **The error does not always show.** In one case it was set for over 6 minutes while the picture looked clean. One `0x22D1` pulse cleared it.

Read in the code: no version clears error bit 0 (`0x2056` bit 0) while a passed-through picture is running.

Two things that are easy to mix up:
- Writing DPCD `0x20F` back only clears the status. It does not reset the decoder.
- Users with blocks of noise got rid of them with a full mode change or a new hot-plug. Whether a decoder reset also removes visible blocks has not been tested by me.
