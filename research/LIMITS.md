# Limits

## Modes above 4K120
Nothing above 4K120 has been tested by me. Chrontel's brief datasheet lists 8K60, 4K120, 4K144 and 4K240 on the HDMI side, without saying which need DSC.

The DisplayPort input is the tighter side: about 25.9 Gbps against 48 Gbps on HDMI. Estimates at 10 bits per pixel with DSC:

| Mode | Pixel clock | Needs | Fits in 25.9 Gbps |
|---|---|---|---|
| 4K165 | 1629 MHz | 16.3 Gbps | yes |
| 8K60 | 2376 MHz | 23.8 Gbps | only just |
| 4K240 | about 2400 MHz | about 24 Gbps | only just |

**The BC-250 stops earlier.** Its display clock is capped at 1200 MHz in the Linux driver, and 4K120 already needs 1188 MHz. DSC does not lower the pixel clock. Other AMD chips combine two pipes for more; the driver has no support for that on this chip. This is from reading the driver source.

## The chip
From Chrontel's public CH7218A brief datasheet (rev 1.5) and layout guide (AN-B054):
- The flash is inside the chip, so a flash clip cannot rescue it.
- DSC 1.2a with 1, 2, 4 or 8 slices, decoded or passed through.
- There is a serial port on pins 45 and 46. The guide says that it can read the chip's registers. Whether it can write the flash is not stated.
- There is no public register map. That is why some rows in `functions.tsv` and `addresses.tsv` are marked as guesses.

**In practice, recovery only works over DisplayPort:** I opened one adapter. Its two metal shells and the plug did not survive, so do not count on a wired rescue.
