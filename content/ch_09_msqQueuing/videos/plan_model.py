# Plan model: the numbers in mq_scenes.org come from this script, including
# candidate scenes that were not built. The videos do not import it;
# each scene module has its own asserted model. Run: python3 plan_model.py

import heapq, itertools
# ---------- LCR ring (slide variant: every node sends largest so far every round)
RING = [17, 22, 5, 12, 7, 19, 9, 13]          # anticlockwise order, as figure
def lcr_slide(ids):
    n = len(ids); best = ids[:]; out = [ids[:]]; msgs = n; r = 0
    while True:
        r += 1
        inc = [out[-1][(i - 1) % n] for i in range(n)]
        if any(inc[i] == ids[i] and ids[i] == max(ids) for i in range(n)):
            return r, msgs, out
        best = [max(best[i], inc[i]) for i in range(n)]
        out.append(best[:]); msgs += n
def lcr_classic(ids):
    n = len(ids); msgs = n; cur = {i: ids[i] for i in range(n)}; r = 0
    while True:
        r += 1; nxt = {}
        for i, v in cur.items():
            j = (i + 1) % n
            if v == ids[j]: return r, msgs
            if v > ids[j]: nxt[j] = v
        msgs += len(nxt); cur = nxt
print("LCR slide variant", lcr_slide(RING)[:2], "classic", lcr_classic(RING))
for k, row in enumerate(lcr_slide(RING)[2]): print("  step", k, row)

# ---------- echo with extinction on the figure's graph
UID = {1: 17, 2: 22, 3: 12, 4: 19, 5: 9, 6: 5, 7: 8, 8: 13}
EDGES = [(1,2),(1,3),(2,3),(3,4),(4,5),(4,6),(5,6),(5,7),(6,7),(6,8)]
NB = {n: sorted([b for a, b in EDGES if a == n] + [a for a, b in EDGES if b == n]) for n in UID}
def echo(wake, delay=lambda a, b: 1.0, log=False):
    st = {n: dict(wave=None, parent=None, need=0, done=False) for n in UID}
    q = []; cnt = itertools.count(); msgs = {"INVITE": 0, "NACK": 0, "DONE": 0}
    trace = []
    def send(t, a, b, kind, w):
        msgs[kind] += 1; trace.append((t, a, b, kind, w))
        heapq.heappush(q, (t + delay(a, b), next(cnt), "msg", a, b, kind, w))
    def start(t, n, w, parent):
        s = st[n]; s.update(wave=w, parent=parent, done=False)
        targets = [m for m in NB[n] if m != parent]; s["need"] = len(targets)
        for m in targets: send(t, n, m, "INVITE", w)
        if not targets: finish(t, n)
    def finish(t, n):
        s = st[n]; s["done"] = True
        if s["parent"] is None: trace.append((t, n, None, "LEADER", s["wave"]))
        else: send(t, n, s["parent"], "DONE", s["wave"])
    for n, t in wake.items(): heapq.heappush(q, (t, next(cnt), "wake", n))
    leader = None
    while q:
        ev = heapq.heappop(q); t = ev[0]
        if ev[2] == "wake":
            n = ev[3]
            if st[n]["wave"] is None: start(t, n, UID[n], None)
            continue
        _, _, _, a, b, kind, w = ev; s = st[b]
        if kind == "INVITE":
            if s["wave"] is None and w < UID[b]: start(t, b, UID[b], None)   # wakes, own wave bigger
            elif s["wave"] is None or w > s["wave"]: start(t, b, w, a)      # join bigger wave
            elif w == s["wave"]: send(t, b, a, "NACK", w)
            # smaller: ignore
        else:
            if w == s["wave"] and not s["done"]:
                s["need"] -= 1
                if s["need"] == 0: finish(t, b)
    leaders = [x for x in trace if x[3] == "LEADER"]
    tree = {n: st[n]["parent"] for n in UID}
    return leaders, msgs, tree, trace
leaders, msgs, tree, trace = echo({7: 0.0, 4: 0.5, 8: 0.8})
print("echo leader", leaders, msgs, sum(msgs.values()))
print(" tree (child->parent, by UID):", {UID[c]: (UID[p] if p else None) for c, p in tree.items()})
for x in trace: print("  %.1f %s->%s %s %s" % (x[0], UID[x[1]], UID[x[2]] if x[2] else "-", x[3], x[4]))

# ---------- chosen echo run
SLOW = {frozenset((5, 7)): 1.5}                  # edge 9-8 slower: final tree as on slide "Result"
L, M, T, TR = echo({4: 0.0, 7: 0.5}, lambda a, b: SLOW.get(frozenset((a, b)), 1.0))
assert L[0][4] == 22 and sum(M.values()) == 47
assert {UID[c]: (UID[p] if p else None) for c, p in T.items()} == {17: 22, 22: None, 12: 22, 19: 12, 9: 19, 5: 19, 13: 5, 8: 5}
print("chosen run", M, {UID[c]: (UID[p] if p else None) for c, p in T.items()})
waves = {}
for t, a, b, k, w in TR:
    if k == "INVITE": waves.setdefault(w, []).append(t)
print(" waves first/last invite:", {w: (min(v), max(v), len(v)) for w, v in waves.items()})

# ---------- Kafka consumer groups (figure page 4)
PARTS = ["P0", "P1", "P2", "P3"]
GROUPS = {"A": {"C1": ["P0", "P3"], "C2": ["P1", "P2"]},
          "B": {"C3": ["P0"], "C4": ["P3"], "C5": ["P1"], "C6": ["P2"]}}
recs = [(f"r{i}", PARTS[i % 4]) for i in range(8)]
def deliver(groups):
    out = {}
    for r, p in recs:
        for g, mem in groups.items():
            c = [c for c, ps in mem.items() if p in ps]; assert len(c) == 1
            out.setdefault(c[0], []).append(r)
    return out
print("groups:", deliver(GROUPS))
reb = dict(GROUPS); reb["A"] = {"C1": PARTS[:]}
print("C2 left A:", deliver(reb)["C1"])

# ---------- offset commit
LOG = list(range(10)); committed = 4; batch = [4, 5, 6]
amo_processed = [4]; amo_restart = 7
alo_processed = [4, 5]; alo_restart = 4
print("at-most-once lost:", [x for x in batch if x not in amo_processed and x < amo_restart])
print("at-least-once twice:", [x for x in alo_processed if x >= alo_restart])

# ---------- Kafka replication: leader B1, followers B2, B3; acks=all
logs = {"B1": [], "B2": [], "B3": []}; isr = ["B1", "B2", "B3"]; hw = []
def hwm(): return min(len(logs[b]) for b in isr)
for m in ["m1", "m2"]:
    for b in logs: logs[b].append(m)
hw.append(("m1,m2 all", hwm()))
logs["B1"].append("m3"); logs["B2"].append("m3"); hw.append(("m3, B3 lags", hwm()))
isr.remove("B3"); hw.append(("B3 out of ISR", hwm()))
logs["B1"].append("m4"); logs["B2"].append("m4"); hw.append(("m4", hwm()))
logs["B1"].append("m5"); hw.append(("m5 only on leader", hwm()))
print("replication HW:", hw, logs)
electable = [b for b in isr if b != "B1"]
print("electable after B1 fails:", electable, "lost uncommitted:", logs["B1"][hwm():])

# ---------- RabbitMQ topic exchange (figure)
def match(pat, key):
    p, k = pat.split("."), key.split(".")
    if "#" in p: raise ValueError
    return len(p) == len(k) and all(a == "*" or a == b for a, b in zip(p, k))
BIND = {"Q1": ["*.key1.*"], "Q2": ["topic1.*.*", "topic2.notkey.*"]}
KEYS = ["topic1.key1.a", "topic2.key1.b", "topic2.notkey.c", "topic1.x.d", "topic3.y.e", "topic2.notkey.f"]
rr = {"Q2": ["C2", "C3"]}; idx = 0; route = []
for k in KEYS:
    qs = [q for q, ps in BIND.items() if any(match(p, k) for p in ps)]
    dest = []
    for q in qs:
        if q == "Q1": dest.append("C1")
        else: dest.append(rr["Q2"][idx % 2]); idx += 1
    route.append((k, qs, dest))
for r in route: print("  rabbit", r)
