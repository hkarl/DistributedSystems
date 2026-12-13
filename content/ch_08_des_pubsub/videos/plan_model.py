# Plan model: the numbers in pubsub_scenes.org come from this script, including
# candidate scenes that were not built. The videos do not import it;
# each scene module has its own asserted model. Run: python3 plan_model.py

import fnmatch, math
# ---- CBCB on a tree, predicates = union of price intervals (name=HPI implied)
INF=math.inf
EDGES=[("S1","S2"),("S1","S3"),("S2","S4"),("S2","S5"),("S3","S6"),("S6","S7")]
nb={}
for a,b in EDGES: nb.setdefault(a,[]).append(b); nb.setdefault(b,[]).append(a)
def covers(P,iv):  # P list of intervals (lo,hi) open; iv covered if inside one
    return any(lo<=iv[0] and iv[1]<=hi for lo,hi in P)
table={n:{m:[] for m in nb[n]} for n in nb}   # table[n][m]: predicate for neighbour m
local={n:[] for n in nb}
msgs=[]
def announce(frm,to,iv,log):
    log.append(f"{frm}->{to}")
    t=table[to][frm]
    if covers(t,iv): log[-1]+=" (covered, stop)"; return
    t.append(iv)
    for m in nb[to]:
        if m!=frm:
            # does 'to' already announce something covering iv to m?
            others=[x for k,P in table[to].items() if k!=m for x in P]+local[to]
            prev=[x for x in others if x!=iv]
            if covers(prev,iv): log.append(f"{to}->{m} not sent (covered)"); continue
            announce(to,m,iv,log)
def subscribe(c,n,iv):
    log=[]
    prev=[x for P in table[n].values() for x in P]+local[n]
    local[n].append(iv)
    for m in nb[n]:
        others=[x for k,P in table[n].items() if k!=m for x in P]+local[n][:-1]
        if covers(others,iv): log.append(f"{n}->{m} not sent (covered)"); continue
        announce(n,m,iv,log)
    print(f"sub {c}@{n} {iv}: {len([l for l in log if 'not sent' not in l])} msgs:", "; ".join(log))
SUBS=[("c1","S4",(-INF,100)),("c2","S5",(-INF,50)),("c3","S6",(150,INF)),("c4","S7",(200,INF))]
for s in SUBS: subscribe(*s)
for n in sorted(table): print(n, {m:P for m,P in table[n].items()})
def sel(P,x): return any(lo<x<hi for lo,hi in P)
def publish(n,x):
    hops=[];notes=[]
    def go(node,frm):
        for c,cn,iv in SUBS:
            if cn==node and iv[0]<x<iv[1]: notes.append(f"notify {c}@{node}")
        for m in nb[node]:
            if m!=frm and sel(table[node][m],x): hops.append(f"{node}->{m}"); go(m,node)
    go(n,None)
    print(f"pub price={x}@{n}: {len(hops)} server msgs {hops} {notes}  (flooding: {len(nb)-1})")
for n,x in [("S5",180),("S6",30),("S4",120)]: publish(n,x)
# ---- flooding vs rendezvous
N=4; subs=8
for pubs in (6,100):
    print(f"N={N} subs={subs} pubs={pubs}: flood subs {subs*(N-1)}, flood pubs {pubs*(N-1)}")
# ---- redis
clients={"A":["test.1","control"],"B":["test.2","control"],"C":["test.*","*.","control"]}
for ch,msg in [("test.1","for 1"),("test.2","for 2"),("test.","for neither"),("control","KILL")]:
    print(ch, {c:sum(fnmatch.fnmatchcase(ch,p) for p in ps) for c,ps in clients.items()})
