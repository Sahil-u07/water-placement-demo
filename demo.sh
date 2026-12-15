#!/usr/bin/env bash
# Runs the forced-split example end to end on one Linux machine.
# Usage: CONCORE=/path/to/concore ./demo.sh   (concore's dev branch)
# DELAY_MS=40 adds that much delay each way on loopback with tc netem (needs sudo; CI uses it).
set -euo pipefail

CONCORE=${CONCORE:?set CONCORE to a concore checkout (dev branch)}
CONCORE=$(cd "$CONCORE" && pwd)
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=$(mktemp -d)
cleanup() {
  pkill -f "relay_re[qp]_1.py|cpymax.py|pmpymax.py" 2>/dev/null || true
  [ -n "${DELAY_MS:-}" ] && sudo tc qdisc del dev lo root 2>/dev/null
  rm -rf "$WORK"
}
trap cleanup EXIT

if [ -n "${DELAY_MS:-}" ]; then
  sudo tc qdisc replace dev lo root netem delay "${DELAY_MS}ms"
  echo "network delay: ${DELAY_MS} ms each way on loopback"
fi

python3 "$HERE/water_place.py" "$HERE/examples/loop.graphml" "$HERE/examples" \
  "$HERE/examples/forced_split.json" "$WORK/out"

for site in cloud edge; do
  (cd "$CONCORE" && python3 mkconcore.py "$WORK/out/$site/study.graphml" "$WORK/out/$site/src" \
     "$WORK/run/$site" posix >"$WORK/mkconcore_$site.log" 2>&1) ||
    { cat "$WORK/mkconcore_$site.log"; exit 1; }
  (cd "$WORK/run/$site" && ./build >/dev/null && ./maxtime 20 >/dev/null)
done

# The reply side has to be listening before the request side starts.
(cd "$WORK/run/cloud" && ./run)
sleep 2
(cd "$WORK/run/edge" && ./run)

echo "waiting for 20 iterations..."
for _ in $(seq 60); do
  grep -q '^avg=' "$WORK/run/edge/CZ/concoreout.txt" 2>/dev/null && break
  sleep 1
done
sleep 2  # let the relays print their final lines

echo
echo "edge -> cloud address: $(grep -o 'tcp://[0-9.]*' "$WORK/run/edge/R1A/relay_req_1.py")"
echo "controller (edge/CZ): $(grep '^avg=' "$WORK/run/edge/CZ/concoreout.txt" || echo 'no result')"
echo "request relay (edge/R1A): $(grep -o 'funcall retry=[0-9]* gave_up=[0-9]*' "$WORK/run/edge/R1A/concoreout.txt" || echo 'no result')"
echo "reply relay (cloud/R1B): $(grep -o 'funbody retry=[0-9]* gave_up=[0-9]*' "$WORK/run/cloud/R1B/concoreout.txt" || echo 'no result')"

# retry= counts concore re-reading a half-written port file. After 5 tries on one read it uses the
# default value and sets concore.last_read_status to RETRIES_EXCEEDED; the relays count those reads as
# gave_up=. A node with retry under 5 never gave up. A missing line means it never finished.
# PZ isn't checked: it is still waiting for input when the run ends, so it never prints its count.
ok_retries() { n=$(grep -o "${2}retry=[0-9]*" "$1" | tail -1 | cut -d= -f2); [ -n "$n" ] && [ "$n" -lt 5 ]; }
grep -q '^avg=' "$WORK/run/edge/CZ/concoreout.txt" &&
  ok_retries "$WORK/run/edge/CZ/concoreout.txt" "" &&
  ok_retries "$WORK/run/edge/R1A/concoreout.txt" "funcall " &&
  ok_retries "$WORK/run/cloud/R1B/concoreout.txt" "funbody " &&
  grep -q 'funcall .*gave_up=0' "$WORK/run/edge/R1A/concoreout.txt" &&
  grep -q 'funbody .*gave_up=0' "$WORK/run/cloud/R1B/concoreout.txt" &&
  echo "PASS: the loop ran across both sites" || { echo "FAIL"; exit 1; }
