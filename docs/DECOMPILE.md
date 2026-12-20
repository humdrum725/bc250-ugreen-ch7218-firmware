# Disassemble and decompile the stock firmware yourself

Nothing from UGREEN/Chrontel is in this repo. If you want to read the code my patches change, make your own listing:

1. Get `CH7218A-IMG.G000.07.00.54.IMG` and check its SHA-256 (see [BUILDING.md](BUILDING.md)).
2. Extract the code area: `python3 ghidra/extract-code.py CH7218A-IMG.G000.07.00.54.IMG 07.00.54.bin`
   (expected code SHA-256 `eb9406aab1990a9e46e7bd35fb761d61585b6e7a1deae1a14f9c7d769acea859`).
3. Install Ghidra (tested with 12.2) and run it headless with my export script:

       analyzeHeadless $PWD/proj ch7218-54 -import 07.00.54.bin -overwrite \
         -processor 8051:BE:16:default -loader BinaryLoader -loader-baseAddr 0 \
         -scriptPath $PWD/ghidra -postScript ExportAll2.java $PWD/out/07.00.54 \
         6d9a 67e6 67f8 1a3f 14b2 \
         02c9-03da,03e6-03f5,0572-0581,07ab-07ba,1ff7-2466,38d6-38d9,3940-3981,39fd-3ac0,3ff6-4005,665a-6716,6a40-6a47,6ded-6def

   The arguments after the output folder are: the switch-table helper, the SCDC read and write routines, the TMDS
   watchdog, the sink quirk matcher (all named in the output), and the data areas (so Ghidra does not decode tables as
   code). `ExportAll.java` is the simpler first-pass script (vectors + auto-analysis only).
   Ghidra refuses project or output paths that contain a folder starting with a dot (such as `~/.cache/...`).
4. Output in `out/07.00.54/`: `listing.asm` (every function as 8051 assembly with bytes), `decompiled.c` (Ghidra
   pseudo-C), `functions.tsv`.
5. Optional check that the listing is complete and correct: `python3 ghidra/reasm.py 07.00.54 out reasm` re-encodes
   every instruction from its text with sdas8051 and compares the result byte for byte with the image. It expects the
   code at `bin/07.00.54.bin` relative to the current folder.

Other versions (07.00.69 and the USB-C builds I compared), where to get them and their arguments:
[OTHER-FIRMWARE.md](OTHER-FIRMWARE.md).

Please don't publish the listings or the decompiled output: they are Chrontel/UGREEN code.
