# Plan model: the numbers in basics_scenes.org come from this script, including
# candidate scenes that were not built. Covers ch_01 to ch_03 (web_scenes.org, rpc_scenes.org) too. The videos do not import it;
# each scene module has its own asserted model. Run: python3 plan_model.py

"""Numbers for candidate scenes, chapters 1-3 (VS)."""
import json, hashlib, base64

# ---------- ch_01 A: server execution structures ----------
ARR = [0, 1, 2, 3, 4, 5]      # arrival times (units of 10 ms)
SVC = 4                       # each request: 4 units, mostly waiting for disk

def sequential():
    t, out = 0, []
    for a in ARR:
        t = max(t, a) + SVC; out.append(t - a)
    return out

def pool(k):
    free = [0] * k; out = []
    for a in ARR:
        i = min(range(k), key=lambda j: free[j])
        s = max(free[i], a); free[i] = s + SVC; out.append(free[i] - a)
    return out

def per_request(create=1):
    return [SVC + create for _ in ARR]

seq, p2, pr = sequential(), pool(2), per_request()
print("ch01 sequential", seq, sum(seq) / 6)
print("ch01 pool2     ", p2, sum(p2) / 6)
print("ch01 per-req   ", pr, sum(pr) / 6, "threads alive max", 5)
assert seq == [4, 7, 10, 13, 16, 19] and p2 == [4, 4, 6, 6, 8, 8]

# ---------- ch_01 B: retry and duplicates (bank transfer) ----------
bal = {"A": 500, "B": 200}
def transfer(b):
    b["A"] -= 100; b["B"] += 100
naive = dict(bal); transfer(naive); transfer(naive)      # reply lost, retried
print("ch01 naive retry", naive)
assert naive == {"A": 300, "B": 400}
hist, safe = {}, dict(bal)
for mid in (17, 17):                                    # same message id twice
    if mid not in hist:
        transfer(safe); hist[mid] = "ok, A=%d" % safe["A"]
    reply = hist[mid]
print("ch01 with history", safe, reply)
assert safe == {"A": 400, "B": 300}

# ---------- ch_01 C: stateful vs stateless file server ----------
CH = ["c0", "c1", "c2", "c3", "c4"]
pos = 0; got = []
for req in ["next", "next", "next(reply lost)", "next(retry)"]:
    got.append(CH[pos]); pos += 1
print("ch01 stateful reads", got, "-> client takes", got[-1], "as chunk 2")
assert got[-1] == "c3"

# ---------- ch_01 D: msgpack vs JSON vs protobuf ----------
def mp(o):
    if isinstance(o, bool): return b"\xc3" if o else b"\xc2"
    if isinstance(o, int) and 0 <= o < 128: return bytes([o])
    if isinstance(o, str):
        e = o.encode(); assert len(e) < 32; return bytes([0xa0 | len(e)]) + e
    if isinstance(o, list):
        assert len(o) < 16; return bytes([0x90 | len(o)]) + b"".join(mp(x) for x in o)
    if isinstance(o, dict):
        assert len(o) < 16
        return bytes([0x80 | len(o)]) + b"".join(mp(k) + mp(v) for k, v in o.items())
    raise TypeError(o)
obj = {"name": "Bob", "age": 42, "tags": ["a", "b"]}
m = mp(obj); j = json.dumps(obj, separators=(",", ":")).encode()
print("ch01 msgpack", m.hex(" "), len(m), "| json", len(j), j.decode())
# protobuf: message P {string name=1; int32 age=2; repeated string tags=3;}
pb = bytes([0x0a, 3]) + b"Bob" + bytes([0x10, 42]) + bytes([0x1a, 1]) + b"a" + bytes([0x1a, 1]) + b"b"
print("ch01 protobuf", pb.hex(" "), len(pb))
assert (len(m), len(j), len(pb)) == (25, 40, 13)

# ---------- ch_02 A: event loop ----------
# timer for 500 ms set at t=0; click at 450 ms runs a 200 ms handler
timer_due, click, handler = 500, 450, 200
timer_runs = max(timer_due, click + handler)
print("ch02 timer runs at", timer_runs, "ms instead of", timer_due)
assert timer_runs == 650

# ---------- ch_02 B: HTTP/1.1 vs HTTP/2 page load ----------
RTT, SETUP, TX = 50, 100, 10        # ms; setup = TCP + TLS 1.3 handshakes
PROC = [200, 0, 0, 0, 0, 0]         # resource 1 is slow (server side)
html = SETUP + RTT + TX             # 160 ms: HTML in hand
# HTTP/1.1, one connection, pipelined: replies in request order
t = html; done = []
first_ready = [html + RTT / 2 + p for p in PROC]  # request reaches server at +RTT/2
srv_t = html + RTT / 2
for p in PROC:
    srv_t = max(srv_t, html + RTT / 2) + p + TX   # server must answer in order
    done.append(srv_t + RTT / 2)
h11_pipe = max(done)
# HTTP/1.1, no pipelining, one connection: one request per round trip
t = html
for p in PROC: t += RTT + p + TX
h11_seq = t
# HTTP/1.1, 6 connections: 1 reused, 5 new ones need SETUP first
ends = [html + RTT + PROC[0] + TX] + [html + SETUP + RTT + p + TX for p in PROC[1:]]
h11_6 = max(ends)
# HTTP/2: one connection, all requests at once, frames interleaved
fast_done = html + RTT + 5 * TX
h2 = max(html + RTT + PROC[0] + TX, fast_done)
print("ch02 html", html, "| h1.1 seq", h11_seq, "| h1.1 pipelined", h11_pipe,
      "| h1.1 6 conns", h11_6, "fast ones at", ends[1:], "| h2", h2, "fast ones by", fast_done)
assert (html, h11_seq, h11_pipe, h11_6, h2, fast_done) == (160, 720, 470, 420, 420, 260)

# ---------- ch_02 C: polling vs WebSocket ----------
MSG = [3.0, 4.0, 11.0, 12.5, 24.0]      # s, within a 30 s window
T = 5.0; ONEWAY = 0.025
polls = [T * k for k in range(1, 7)]    # 5,10,...,30
lat = [min(p for p in polls if p >= m) - m for m in MSG]
print("ch02 polling: requests", len(polls), "empty", sum(1 for p in polls if not any(p - T < m <= p for m in MSG)),
      "latencies", lat, "mean", sum(lat) / len(lat))
assert len(polls) == 6 and lat == [2.0, 1.0, 4.0, 2.5, 1.0]
print("ch02 websocket: 1 upgrade + 5 pushes, latency", ONEWAY)
key = "dGhlIHNhbXBsZSBub25jZQ=="
acc = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
print("ch02 ws accept", acc); assert acc == "s3pPLMBiTxaQ9kYGzzhZRbK+xOo="

# ---------- ch_03 A: copy-and-restore ----------
a = 42; a += 1; a += 1; by_ref = a
x = y = 42; x += 1; y += 1; a = x; a = y; copy_restore = a
print("ch03 by reference", by_ref, "copy-restore", copy_restore)
assert (by_ref, copy_restore) == (44, 43)

# ---------- ch_03 B: JSON-RPC message for the stub walk-through ----------
req = {"jsonrpc": "2.0", "method": "add", "params": [3, 4], "id": 1}
rep = {"jsonrpc": "2.0", "result": 7, "id": 1}
print("ch03", json.dumps(req), "->", json.dumps(rep))

# ---------- ch_03 C: alternating bit with arbitrary delay ----------
# sender A, receiver B, 1-bit SN; messages never lost, may be delayed.
# events in order (from acks.tex, third MSC):
log = []
expect = 0; delivered = []
def recv(pkt, sn):
    global expect
    if sn == expect: delivered.append(pkt); expect ^= 1; log.append(f"B uses {pkt}"); return f"A{sn}"
    log.append(f"B drops {pkt} as duplicate"); return f"A{sn}"
recv("P1", 0)              # A0 #1 delayed for a long time
recv("P1", 0)              # retransmission after timeout -> duplicate, A0 #2 arrives
recv("P2", 1)              # A1 arrives
# A sends P3 (SN 0); P3 is delayed. Old A0 #1 arrives now -> A takes it as ACK for P3
recv("P4", 1)              # B still expects 0 -> drops P4 as duplicate of P2
recv("P3", 0)              # P3 finally arrives and is used
print("ch03 ABP delivered", delivered, "| log", log)
assert delivered == ["P1", "P2", "P3"]   # P4 lost although nothing was lost

# ---------- ch_03 D: scale up vs scale out ----------
STAGES = [10, 100, 10]                   # ms per request
def tput(ms, inst): return [1000 * i / m for m, i in zip(ms, inst)]
base = min(tput(STAGES, [1, 1, 1]))
up = min(tput([10, 50, 10], [1, 1, 1]))
out10 = tput(STAGES, [1, 10, 1]); out = min(out10)
print("ch03 throughput base", base, "scale up 2x", up, "scale out 10", out, out10)
assert (base, up, out) == (10, 20, 100)
