# Check what your display actually receives

## LG TVs (hidden signal info box)
On LG TVs that have it: press the **green** button on the remote rapidly, about 10 times (the exact count is a guess;
somewhere around the 8th press it takes). A box opens with the resolution, color format and bit depth, the FRL link
(for example `4L6` = 4 lanes at 6 Gbps, `4L10` = 4 lanes at 10 Gbps), HDR, DSC and VRR. It sometimes first shows a short
box with only "120 Hz / VRR" or "FreeSync"; press again for the full details.

Typical values on the BC-250 at 4K120 HDR: `RGB 10b 4L6 HDR10 DSC`, or without DSC `YCbCr422 8b 4L8 HDR10`
(the "8b" label appears with 4:2:2 even though the GPU sends 10 bit; a gradient test showed a real 10-bit picture).

## On the PC
- `cat /sys/kernel/debug/dri/*/DP-1/link_settings` (as root): DP link rate/lanes.
- `cat /sys/kernel/debug/dri/*/DP-1/dsc_clock_en`: 1 = DSC in use.
- The logger's `scdc0705` (stock) or deb5de0 byte 16 (my builds): `5e` = all FRL lanes locked.
