# Inside the CH7218 firmware
What every function in the CH7218 (and CH7217A) adapter firmware does, worked out by reading the machine code.

| Files read | |
|---|---|
| CH7218 adapters | 07.00.40, 07.00.54, 07.00.69, 07.02.05, 07.08.19, 08.08.19 (USB-C) |
| CH7218 display emulators | 07.02.06, 07.02.07, 07.02.08 |
| CH7218 docks and hubs | 09.07.00, 09.08.51, 09.08.62, 09.08.65, 09.09.06, 09.09.14, 09.09.22, 09.09.28, 09.09.53, 09.09.57, 09.09.64, 09.09.81, 09.09.85, 09.09.89, 09.11.08 |
| CH7218 cable | 03.09.48 (a separate code base) |
| CH7217A adapters | C001, C002 |

- `functions.tsv`: address in each version, name, what it does
- `addresses.tsv`: chip registers and RAM, by firmware family
- `inner-ram-54.txt`: inner RAM and flag bits of 07.00.54
- `tools/`: the scripts

**How sure is this?** Every listed instruction was turned back into bytes and compared with the firmware: no difference in all 27 files.
`done` means the code shows the purpose. `mech` means every step is read, but the meaning of a chip register is a guess. A `?` in `addresses.tsv` means the same. Chrontel publishes no register map.

**Not here:** firmware, disassembly, and everything about HDCP and its keys.

**Use the tools:** dump your own adapter, make a listing with Ghidra (8051), save it as `notebook/VERSION-disassembly.txt` with `; ---- NAME @ CODE:xxxx` before each function, then run `build-db.py`, `cover.py`, `gaps.py` and `rebuild.py`.

## Decoder resets while a 4K120 DSC picture is passed through
| Version | Error bit 1 (0x2056) | Buffer level (0x205F) |
|---|---|---|
| 07.00.40, 07.02.05 to 07.02.08, 09.09.06, 09.09.14, 09.11.08 | reset | above 0xA0 |
| 07.00.54, 07.00.69, 07.08.19, 08.08.19, 09.08.51, 09.08.62, 09.08.65, 09.09.22 and later 09.09.x | reset | above 0x8C |
| 09.07.00 | reset | not checked |
| 03.09.48 | no | exactly 0xB7 |

No version clears error bit 0 while a passed-through picture is running. The limit changed between June 17, 2025 (09.09.14) and August 6, 2025 (09.09.22, file date).

## Version numbers mislead
- One dock vendor shipped four different versions (09.09.14, .28, .53, .81) under the same file name, "09.09.08". The real version is in the last two code bytes.
- 09.11.08 is not the newest. Its file is from June 2025 and its code is closest to 09.09.06.

## Write-ups
- [DSC.md](DSC.md): what the adapter does with DSC at 4K120, the short black flashes, and the DSC error that stays
- [69-VS-54.md](69-VS-54.md): what UGREEN's 07.00.69 changed
- [PATCHES-VS-CHRONTEL.md](PATCHES-VS-CHRONTEL.md): which of my fixes Chrontel has in other versions
- [LIMITS.md](LIMITS.md): modes above 4K120, and what the datasheet says about the chip
- [OPEN-QUESTIONS.md](OPEN-QUESTIONS.md): what I don't know. Answers are welcome in the issues.

These notes are my reading of the code plus tests on a few displays. If you find a mistake, please open an issue.
