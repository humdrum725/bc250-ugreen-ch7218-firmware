#!/bin/bash
# simreply.sh IMG.bin ENTRY START COUNT IRAM20 -> prints XRAM 0x2208.. reply buffer after the routine returns
B=$1; E=$2; S=$3; C=$4; F=$5; T=$(mktemp -d)
objcopy -I binary -O ihex "$B" $T/i.ihx
(echo "file \"$T/i.ihx\""; echo 'fill xram 0 0xffff 0'; echo 'set mem xram 0x5140 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0';
if [ -n "$EXTRA" ]; then echo "$EXTRA"; fi; echo "set mem iram 0x31 $S"; echo "set mem iram 0x32 $C"; echo "set mem iram 0x20 $F";
 echo 'set mem iram 0x61 0xf0 0xff'; echo 'set mem sfr 0x81 0x62'; echo 'break 0xfff0'; echo "pc $E"; echo run; sleep 1;
 echo "dump xram 0x2208 0x221f"; echo 'info reg'; sleep 1; echo quit) | timeout 20 s51 -t 8052 -b -c - 2>&1 |
 grep -E "^0x22[01]|^SP" | sed 's/  */ /g'
rm -rf $T
