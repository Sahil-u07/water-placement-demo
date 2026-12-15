#!/usr/bin/env bash
# Runs one site of the forced-split example on this machine, for a real two-machine run.
# Usage: CONCORE=~/concore DEMO=~/water-placement-demo CLOUD_IP=<VM public IP> ./two_site.sh cloud|edge
# Start "cloud" on the VM first, then "edge" on the PC.
set -euo pipefail
SITE=${1:?cloud or edge}
CONCORE=$(cd "${CONCORE:?}" && pwd); DEMO=$(cd "${DEMO:?}" && pwd)
WORK=$HOME/water-run-$SITE
if [ "$SITE" = cloud ]; then MINE="relay_re[p]_1.py|pmpymax.py"; else MINE="relay_re[q]_1.py|cpymax.py"; fi
pkill -f "$MINE" 2>/dev/null || true  # stop only this site's leftovers
rm -rf "$WORK"; mkdir -p "$WORK"
sed "s/127.0.0.2/${CLOUD_IP:?}/" "$DEMO/examples/forced_split.json" > "$WORK/sites.json"
python3 "$DEMO/water_place.py" "$DEMO/examples/loop.graphml" "$DEMO/examples" "$WORK/sites.json" "$WORK/out"
(cd "$CONCORE" && python3 mkconcore.py "$WORK/out/$SITE/study.graphml" "$WORK/out/$SITE/src" "$WORK/run/$SITE" posix >"$WORK/mkconcore.log")
cd "$WORK/run/$SITE" && ./build >/dev/null && ./maxtime 20 >/dev/null && ./run
if [ "$SITE" = cloud ]; then echo "cloud side listening on 9221; now start edge"; exit 0; fi
echo "address used: $(grep -o 'tcp://[0-9.]*' R1A/relay_req_1.py)"
for _ in $(seq 120); do grep -q '^avg=' CZ/concoreout.txt 2>/dev/null && break; sleep 1; done
grep '^avg=' CZ/concoreout.txt || { echo "no result after 120 s"; exit 1; }
grep -o 'funcall retry=[0-9]*' R1A/concoreout.txt || true
