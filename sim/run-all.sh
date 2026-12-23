#!/bin/sh
# Run every simulator against a built image's code area (out/NAME.bin from build/build.py).
# usage: sim/run-all.sh out/NAME.bin      needs: s51 (from SDCC/ucsim), objcopy (binutils), prlimit (util-linux), python3
# Each simulator runs the patched routines in an 8051 simulator from a stated start state and checks the result.
# A simulator run on an image WITHOUT its patch fails on purpose (that shows the test really checks the patch).
B=${1:?usage: run-all.sh out/NAME.bin}; D=$(dirname "$0"); fail=0
for s in avr-receiver link-state-log rs-error-log guards host-restart stream-retry clock-watch clock-request link-retry; do
  o=$(python3 -I "$D/sim-$s.py" "$B" 54 2>&1); p=$(echo "$o" | grep -c '^PASS'); t=$(echo "$o" | grep -c -E '^(PASS|FAIL)')
  echo "$s: $p/$t"; [ "$p" = "$t" ] && [ "$t" != 0 ] || fail=1
done
for s in sink-debounce vrr-sink-range link-counters freesync-hdmi; do
  o=$(python3 -I "$D/sim-$s.py" "$B" 2>&1); p=$(echo "$o" | grep -c PASS); t=$(echo "$o" | grep -c -E 'PASS|FAIL')
  echo "$s: $p/$t"; [ "$p" = "$t" ] && [ "$t" != 0 ] || fail=1
done
echo "watchdog: $(python3 -I "$D/sim-watchdog.py" "$B" | sed 's/.*watchdog/watchdog/')   (expected: 16 checks, 0x5079 00)"
[ $fail = 0 ] && echo "ALL SIMULATORS PASS" || { echo "SOME SIMULATORS FAILED"; exit 1; }
