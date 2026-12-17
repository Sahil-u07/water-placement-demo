# Times a one-way bulk hand-off between two sites, next to the round trip a loop pays.
# On the cloud VM:  python3 bulk.py serve
# On the edge PC:   python3 bulk.py <cloud IP>
import os, statistics, sys, time
import zmq

PORT = 9221  # same port the relay uses, so run this when the demo isn't running
sock = zmq.Context().socket(zmq.REP if sys.argv[1] == "serve" else zmq.REQ)

if sys.argv[1] == "serve":
    sock.bind(f"tcp://0.0.0.0:{PORT}")
    print(f"listening on {PORT}")
    while True:
        sock.recv()
        sock.send(b"ok")

sock.setsockopt(zmq.RCVTIMEO, 120_000)  # give up after 2 minutes if the VM stops answering
sock.connect(f"tcp://{sys.argv[1]}:{PORT}")

def timed(payload):
    t = time.perf_counter()
    sock.send(payload)
    sock.recv()
    return time.perf_counter() - t

timed(b"x")  # first send also opens the TCP connection; keep it out of the numbers
rtts = [timed(b"x") * 1000 for _ in range(20)]
print(f"round trip ms: median {statistics.median(rtts):.1f}, min {min(rtts):.1f}, max {max(rtts):.1f}")

print("MB,seconds (median of 3),MB/s")
for mb in (1, 10, 50):
    data = os.urandom(mb * 2**20)
    secs = statistics.median(timed(data) for _ in range(3))
    print(f"{mb},{secs:.3f},{mb / secs:.1f}")
