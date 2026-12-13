# Plan model: the numbers in nosql_scenes.org come from this script, including
# candidate scenes that were not built. The videos do not import it;
# each scene module has its own asserted model. Run: python3 plan_model.py

import random, math, hashlib, statistics

# --- rumour spreading: push, N = 16, each informed node contacts one random other node per round
N = 16
def push(seed, pull=False):
    rnd = random.Random(seed); inf = {0}; rounds = []; msgs = 0
    while len(inf) < N:
        new = set(inf)
        for v in sorted(inf):
            w = rnd.choice([u for u in range(N) if u != v]); msgs += 1; new.add(w)
        if pull:
            for v in range(N):
                if v not in inf:
                    w = rnd.choice([u for u in range(N) if u != v]); msgs += 1
                    if w in inf: new.add(v)
        inf = new; rounds.append(len(inf))
    return rounds, msgs
rs = [len(push(s)[0]) for s in range(2000)]
print("push rounds mean %.2f  log2N+lnN = %.2f" % (statistics.mean(rs), math.log2(N) + math.log(N)))
for s in range(40):
    r, m = push(s)
    if len(r) == 7: print("seed", s, r, "msgs", m); break
rp = [len(push(s, True)[0]) for s in range(2000)]
print("push-pull rounds mean %.2f" % statistics.mean(rp))

# --- sharding: order ids 101..112, three servers
keys = list(range(101, 113))
rng = {k: "S1" if k <= 104 else "S2" if k <= 108 else "S3" for k in keys}
def h(k): return int(hashlib.md5(str(k).encode()).hexdigest(), 16) % 3
hs = {k: "S%d" % (h(k) + 1) for k in keys}
print("range", rng); print("hash", hs)
print("hash load", {s: sum(1 for k in keys if hs[k] == s) for s in ("S1", "S2", "S3")})
q = range(102, 106)
print("range query 102..105: range ->", sorted({rng[k] for k in q}), " hash ->", sorted({hs[k] for k in q}))
new = range(113, 117)
print("new orders 113..116: range -> all S3; hash ->", [("S%d" % (h(k) + 1)) for k in new])

for salt in range(200):
    def h2(k): return int(hashlib.sha1(f"{salt}:{k}".encode()).hexdigest(), 16) % 3
    hs = {k: "S%d" % (h2(k) + 1) for k in keys}
    load = [sum(1 for k in keys if hs[k] == s) for s in ("S1", "S2", "S3")]
    qq = {hs[k] for k in range(103, 107)}
    nn = ["S%d" % (h2(k) + 1) for k in range(113, 117)]
    if load == [4, 4, 4] and len(qq) == 3 and len(set(nn)) == 3:
        print("salt", salt, hs, "query 103..106 ->", sorted(qq), "new ->", nn); break
for s in range(40):
    r, m = push(s, True)
    if len(r) == 4: print("push-pull seed", s, r, "msgs", m); break
