# Open questions

If you know one of these, or can test it, please open an issue.

1. Why did Chrontel lower the buffer limit for the decoder reset from `0xA0` to `0x8C`? (summer 2025, between 09.09.14 and 09.09.22)
2. What makes the buffer level `0x205F` climb?
3. Does a decoder reset remove **visible** noise blocks, or only the error flag?
4. Which path do displays with noise blocks use, pass-through or decode? `0x22F4` and `0x5055` would tell.
5. Does the chip clear the old DSC settings (`0x2180`) by itself at a warm reboot?
6. What exactly does `0x2290` bit 0 do? My guess: fixed timing, or timing that follows the source.
7. Is there a rescue path in ROM when the flash image is bad?
8. Will a display answer again while the adapter uses its built-in EDID?
9. What do `0x24A7` and `0x24AA` bit 7 do?
10. Does a FreeSync-only display run VRR through the adapter, with the HDMI VRR bit off?
