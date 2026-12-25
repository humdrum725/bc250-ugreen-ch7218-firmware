# Other CH7218 firmware I compared

To understand the 07.00.54 code I compared it with other firmware for the same Chrontel chip family. None of it is in
this repo. Here is where each one comes from, so you can get it from the source and run the same analysis
([DECOMPILE.md](DECOMPILE.md)).

> **Never flash any of the USB-C firmware below onto the DP -> HDMI adapter.** It is for other products (USB-C docks and
> cables, image prefix `G607E`, product stamp "Plug,2L to HDMI" or "RecepC to HMI"). `tools/ch7218-flash.py` refuses
> them. Only UGREEN's `G000` images (product stamp "DP to HDMI") are for this adapter.

## For this adapter (UGREEN, image prefix G000)

| Version | Where | SHA-256 of the image |
|---|---|---|
| 07.00.54 | UGREEN's MediaFire tool download (see [BUILDING.md](BUILDING.md)) | `a0d2643fed0c17b6b2cbdb27b5b77533745aa578e545217e9d13ad868a0dcb80` |
| 07.00.69 | not on UGREEN's public download; UGREEN sent it to MastaG, whose bc250-ch7218-fw package includes it | `d9164ad45fc3219501828c422c7d1d62d8442459ea8066f805d2cb526483ed6d` |

07.00.69 is newer, but it no longer reports Adaptive-Sync (VRR) to the DisplayPort source. That is one reason this
project builds on 07.00.54.

## Not for this adapter

| Version | Product / where | SHA-256 of the image |
|---|---|---|
| 09.07.00 | `FW_Data.bin` inside UGREEN's own MediaFire zip; stamp "RecepC to HMI,Charge" (a USB-C product; likely the tool's sample) | `c327eb9aed6e679fb4bf2d5593bd5b5c592c51f93d1ea5962b109dcd376d4e96` |
| 09.09.08 | Antank S3 Max, official page https://antank.net/pages/s3-max-firmware-update (kit `S3_Max_Firmware_Upgrade_Kit_260917.zip`, SHA-256 `4fc70d02932ae0ec629c4165317692e2993c332b78d296a8d8b3f86fbd1fa4aa`); the image reports itself as 09.09.81 | `e2edeca9b73f604df7cc2b923e736e359dff9bd3ff23978bcd301314a3a6981b` |
| 09.08.51 | Savage Raven JumpGate Lite ("black screen" fix, 2025-12), official page https://savage-raven.com/pages/support-download (public Drive folder "CoreDrive Firmware") | `0c857390ad2ae6e1172cdc8809b0a1dcdd028632da5d21d8f5326d57f40149ac` |
| 09.08.62 | Savage Raven JumpGate Lite (VRR), same page | `e10096412daa4f75f13bcca719a8d1bfaaaddac240178b73b82536a7c62e11c0` |
| 09.09.57 | Savage Raven JumpGate Pro, same page | `4033ab1dac9ae89d2fd266eaa9a0e37bd5921ecac93d89fb7ad9f7afea75aae5` |
| 09.09.64 | Savage Raven JumpGate Pro, same page | `904b6bdb5313fed51355ddd06bd3bbdd3a3ec9e966591201697ab1c684cc2b7b` |
| 09.09.85 | Savage Raven JumpGate Pro (VRR), same page | `8155d4bddccb578946f521dd327e58a03d1225db474657447ac36747f8d57a3c` |

Vendors may replace files on their pages; the hashes tell you whether you have the same file I compared.

## What the comparison showed (summary in my own words)

- **FreeSync to HDMI:** the 09.09.64 firmware passes AMD's FreeSync information from the DisplayPort side on to the TV.
  The 07.00.54/69 firmware never sends it. That is where the idea for my `freesync-hdmi` patch comes from; my patch is
  written from scratch.
- **VRR gates:** several USB-C builds only enable VRR for specific GPUs (checked by chip ID), and some versions dropped
  the TMDS watchdog countdown that `tmds-watchdog-off` removes. 07.00.54 has no GPU check.
- **DSC capability bug:** the DPCD 0x060 read-back problem that `dsc-cap-read-fix` addresses is not only in 07.00.54 and
  07.00.69: older USB-C builds have it too (corrected; list in
  [research/PATCHES-VS-CHRONTEL.md](../research/PATCHES-VS-CHRONTEL.md)). Newer ones do not.
- **DSC PPS wait:** all versions have the same wait that `dsc-pps-wait` changes.

## Ghidra arguments

Extract the code with `ghidra/extract-code.py`, then run `ExportAll2.java` as in [DECOMPILE.md](DECOMPILE.md). The first
argument after the output folder is the address of the firmware's switch-table helper; the next four (SCDC read, SCDC
write, TMDS watchdog, quirk matcher) only add names and may be `0` when unknown. The data-range list is optional; without
it, a few tables may be shown as code.

| Version | Arguments after the output folder |
|---|---|
| 07.00.54 | `6d9a 67e6 67f8 1a3f 14b2 02c9-03da,03e6-03f5,0572-0581,07ab-07ba,1ff7-2466,38d6-38d9,3940-3981,39fd-3ac0,3ff6-4005,665a-6716,6a40-6a47,6ded-6def` |
| 07.00.69 | `6e0f 685b 686d 1870 12ed 02c9-03da,03e6-03f5,0572-0581,07ab-07ba,1e2f-230a,373c-373f,37a6-37e7,3863-3926,3e5c-3e6b,66cf-678b,6ab5-6abc,6e62-6e63` |
| 09.07.00 | `6331 0 0 0 0` |
| 09.08.51 | `6e4f 0 0 0 0` |
| 09.08.62 | `7992 0 0 0 0` |
| 09.09.08 (Antank) | `7781 0 0 0 0` |
| 09.09.57 | `7136 0 0 0 0` |
| 09.09.64 | `7187 0 0 0 0` |
| 09.09.85 | `7959 0 0 0 0` |
