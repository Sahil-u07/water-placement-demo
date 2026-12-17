# water-placement-demo

[![demo](https://github.com/Sahil-u07/water-placement-demo/actions/workflows/demo.yml/badge.svg)](https://github.com/Sahil-u07/water-placement-demo/actions/workflows/demo.yml)

A small experiment for [WATER](https://github.com/healthyinc/WATER) (GSoC 2027 idea #7 at Alaska). You give it a concore study and a `sites.json` that says where some nodes must run. It writes one sub-study per site, and concore's `mkconcore.py` builds and runs each of them as is.

## Why

To split a concore loop across two machines today, you write a request relay and a reply relay yourself, wire them into two graphs, and type the other machine's IP into the request side. In concore's own example, line 11 of `0mq/funcall_distributed.py` is:

```python
    address="tcp://192.168.0.107:" + PORT_IN_F1, # Put the IP address which will Reply
```

This tool writes both relays and both graphs, and takes the address from `sites.json`:

```python
# out/edge/src/relay_req_1.py, line 9
    address="tcp://127.0.0.2:" + PORT_IN1_R1A,
```

## How it places nodes

concore studies are closed loops, and their nodes exchange data every step, so the tool keeps each loop on one site. It splits a loop only when pins force it, for example a controller that has to stay on the edge and a plant model that has to run in the cloud. Unpinned nodes go to their loop's pinned site.

The example loop is `CZ -> U -> PZ -> Y -> CZ`. With `CZ` pinned to the edge and `PZ` to the cloud, the tool writes this:

```mermaid
flowchart LR
  subgraph edge["edge site"]
    CZ["CZ controller"] -- U --> R1A["R1A request relay"]
    R1A -- Y --> CZ
  end
  subgraph cloud["cloud site"]
    R1B["R1B reply relay"] -- U --> PZ["PZ plant"]
    PZ -- Y --> R1B
  end
  R1A -- "ZeroMQ to the cloud host" --> R1B
  R1B -- reply --> R1A
```

With only `PZ` pinned (`keep_together.json`), the whole loop goes to the cloud and no relays are generated.

## Run it

You need a checkout of concore's `dev` branch next to this repo.

```
git clone -b dev https://github.com/ControlCore-Project/concore ../concore
pip install -r ../concore/requirements.txt pytest
python -m pytest -q
CONCORE=../concore ./demo.sh
```

`demo.sh` places the example study, builds both sites with `mkconcore.py`, starts the cloud side and then the edge side, and checks that the controller finished 20 iterations. concore re-reads a half-written port file up to 5 times, then uses a default value and sets `concore.last_read_status` to `RETRIES_EXCEEDED`. The relays count those reads as `gave_up`, and the demo fails if either relay gave up even once. It also prints each node's `retry` count, but that is a running total for the whole run, so it doesn't fail on it. The controller and plant are concore's examples, unchanged, so they aren't checked for `gave_up`. The cloud site is at `127.0.0.2`, so if the edge relay connects, its address came from `sites.json` and not from a `localhost` default.

![demo.sh output on Linux](docs/demo-run-linux.svg)

To place a study without running it:

```
python water_place.py examples/loop.graphml examples examples/forced_split.json out
python water_place.py examples/loop.graphml examples examples/keep_together.json out2
```

## What a split costs

CI runs the demo on every push, once as is and once with 40 ms of delay each way on the link (`DELAY_MS=40`, using `tc netem`). Seconds per iteration in the first seven runs with the delay step (#6 to #12):

| CI run | no delay | 40 ms each way | added by the delay |
|---|---|---|---|
| #6 | 0.129 | 0.167 | 37 ms |
| #7 | 0.094 | 0.168 | 74 ms |
| #8 | 0.093 | 0.169 | 76 ms |
| #9 | 0.094 | 0.169 | 75 ms |
| #10 | 0.096 | 0.169 | 72 ms |
| #11 | 0.093 | 0.167 | 74 ms |
| #12 | 0.094 | 0.170 | 76 ms |

In six of the seven runs the delay added 72 to 76 ms per iteration, a little under the 80 ms network round trip the tool prints as its estimate. Run #6 is low because its run without delay was slow (0.129 s, against the usual 0.093 to 0.096 s).

## Two real sites

`two-site/bulk.py` measures the same two costs between two real machines, with plain ZeroMQ and no concore: the round trip a loop pays every iteration, and the time to send 1, 10 and 50 MB one way, which a bulk hand-off pays once. One end was my PC on hostel Wi-Fi in Jaipur, the other an Azure B2ats_v2 VM in Central India. Seven runs on 16 and 17 December 2026 (full log in `two-site/results.log`):

| Run (IST) | round trip, median (min to max) | 50 MB one way |
|---|---|---|
| Wed 01:36 | 39.5 ms (38.2 to 46.6) | 5.3 s, 9.4 MB/s |
| Wed 03:00 | 41.9 ms (37.9 to 96.0) | 6.1 s, 8.2 MB/s |
| Wed 03:01 | 37.3 ms (36.5 to 51.1) | 5.2 s, 9.7 MB/s |
| Wed 13:25 | 36.4 ms (35.3 to 38.5) | 6.0 s, 8.3 MB/s |
| Wed 15:00 | 37.5 ms (36.7 to 66.6) | 6.6 s, 7.5 MB/s |
| Thu 20:19 | 46.3 ms (37.6 to 84.4) | 4.8 s, 10.3 MB/s |
| Thu 21:00 | 37.6 ms (37.0 to 39.0) | 5.3 s, 9.5 MB/s |

The median round trip stayed between 36 and 46 ms, with single round trips up to 96 ms. Throughput was 7.5 to 10.3 MB/s, lowest in the afternoon. On this link a loop split across the two sites pays about 40 ms every iteration, so 100 iterations cost about as much as sending 30 to 40 MB once. A tight loop belongs on one site, while a hand-off of tens of MB is cheap to move.

This is one link from one home connection, and it doesn't run concore across the two machines. To repeat it, run `python3 bulk.py serve` on a machine with TCP port 9221 open, then `python bulk.py <its IP>` on the other.

## What it writes

For `forced_split.json`:

```
out/
  edge/
    study.graphml     CZ, R1A, IN1:  CZ -U-> R1A -Y-> CZ,  IN1 -0x2405_Z1-> R1A
    src/cpymax.py
    src/relay_req_1.py
  cloud/
    study.graphml     PZ, R1B, OUT1: R1B -U-> PZ -Y-> R1B,  R1B -0x2405_Z1-> OUT1
    src/pmpymax.py
    src/relay_rep_1.py
```

The `0x2405_Z1` edge label tells `mkconcore.py` to wire ZeroMQ port 9221, named `Z1`, into the relay. `IN1` and `OUT1` are empty nodes that only mark the ZeroMQ end. A second split loop gets `R2A`, `R2B` and port 9222.

## Input

`sites.json`:

```json
{
  "default_site": "edge",
  "sites": {"edge": {"host": "127.0.0.1"}, "cloud": {"host": "127.0.0.2"}},
  "latency_ms": 40,
  "pins": {"CZ": "edge", "PZ": "cloud"}
}
```

`latency_ms` is optional and only used for the printed estimate.

The output folder has to be empty or new, so delete `out` before running the same command again. The tool stops with an error before writing anything if the config pins a node that isn't in the study, names a site that isn't in `sites`, leaves a site without a host, or a node's script is missing from the source folder. It also stops if two nodes share a name, an edge has no label, or a node name clashes with the names it gives relays (`R1A`, `IN1`, `OUT1` and so on). Each of these checks has a test in `test_water_place.py`.

## Limits

- A loop can only be cut as one edge out and one edge back, which is the shape concore's own relay pair handles. A one-way edge between sites, such as a batch hand-off, raises `NotImplementedError`.
- The relay on the side that sends first is the request side. The tool treats the source of the first cut edge as that side.
- One host per site, no discovery, no firewalls, no failure handling.
- Placement uses pins and loop membership only. It ignores capacity.
- Tested on Linux only.

The relay scripts in `templates/` are adapted from concore's `0mq/funcall_zmq2.py` and `0mq/funbody_distributed.py`. `examples/cpymax.py` and `examples/pmpymax.py` are copied from concore's `0mq/`. Those files are under concore's LGPL-2.1 license (`LICENSE-concore`).
