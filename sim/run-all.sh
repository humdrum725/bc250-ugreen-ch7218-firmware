#!/bin/sh
# Run every simulator against a built image's code area (out/NAME.bin from build/build.py), all at the same time.
# usage: sim/run-all.sh out/NAME.bin      needs: s51 (from SDCC/ucsim), objcopy (binutils), prlimit (util-linux), python3
# Each simulator runs the patched routines in an 8051 simulator from a stated start state and checks the result.
# A simulator run on an image WITHOUT its patch fails on purpose (that shows the test really checks the patch).
B=${1:?usage: run-all.sh out/NAME.bin}; D=$(dirname "$0"); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
A="avr-receiver link-state-log rs-error-log guards host-restart stream-retry clock-watch clock-request link-retry"
S="vrr-sink-range link-counters freesync-hdmi freesync-hdmi-dv dsc-peak-no-reset edid-refresh edid-refresh--p4 edid-refresh--p4more passthrough-off"
for s in $A; do python3 -I "$D/sim-$s.py" "$B" 54 > "$T/$s" 2>&1 & done
for s in $S; do
  x=; f=$s; case $s in freesync-hdmi) x=--dv;; edid-refresh--*) f=edid-refresh; x=${s#edid-refresh};; esac
  python3 -I "$D/sim-$f.py" "$B" $x > "$T/$s" 2>&1 &
done
python3 -I "$D/sim-watchdog.py" "$B" > "$T/watchdog" 2>&1 & wait
# sink-debounce is not in the default set since release 5. For a build that contains it, also run sim-sink-debounce.py
fail=0
for s in $A $S; do
  p=$(grep -c '^PASS' "$T/$s"); t=$(grep -cE '^(PASS|FAIL) ' "$T/$s"); echo "$s: $p/$t"
  [ "$p" = "$t" ] && [ "$t" != 0 ] || { fail=1; tail -3 "$T/$s"; }
done
echo "watchdog: $(sed 's/.*watchdog/watchdog/' "$T/watchdog")   (expected: 16 checks, 0x5079 00)"
grep -q 'rounds: 16 .*after: 00' "$T/watchdog" || fail=1
[ $fail = 0 ] && echo "ALL SIMULATORS PASS" || { echo "SOME SIMULATORS FAILED"; exit 1; }
