# Plan model: the numbers in transactions_scenes.org come from this script, including
# candidate scenes that were not built. The videos do not import it;
# each scene module has its own asserted model. Run: python3 plan_model.py

import itertools, heapq
# ---- 1 lost update / inconsistent retrieval
X=100
a=lambda v: round(v*1.01,2); b=lambda v: v+10
print("serial A,B", b(a(X)), " serial B,A", a(b(X)))
# interleaving of slide: A get, B get, A set, B set
ta=X; tb=X; X1=a(ta); X2=b(tb); print("interleaved: A writes", X1, "B overwrites ->", X2)
# with write lock: B waits until A commits
print("locked:", b(a(X)))
# inconsistent retrieval: X=Y=Z=100, B moves 10 from Y to Z; A sums X,Y,Z
acc=dict(X=100,Y=100,Z=100)
s=acc["X"]; s+=acc["Y"]          # A reads Y=100 before B
acc["Y"]-=10; acc["Z"]+=10       # B transfers
s+=acc["Z"]                      # A reads Z=110
print("inconsistent retrieval sum", s, "true", sum(acc.values()))
# ---- 2/3 message counts
n=2
print("2PC commit msgs", 3*n, " 3PC commit msgs", 5*n)
# ---- Ricart-Agrawala slide example: A sn7, C sn9, B released, n=3
msgs=[]
msgs+= [("A","B","WANT 7"),("A","C","WANT 7"),("C","A","WANT 9"),("C","B","WANT 9")]
# B released: clears both; C wanted with 9 > 7: clears A; A wanted with 7<9: queues C
msgs+= [("B","A","CLEAR"),("B","C","CLEAR"),("C","A","CLEAR")]
msgs+= [("A","C","CLEAR")]   # after A leaves
print("RA msgs", len(msgs), "= 2 entries * 2(n-1) =", 2*2*(3-1))
# ---- Chandy-Lamport bank example
# processes P1,P2,P3 balances, FIFO channels between every pair; events timed
bal={"P1":100,"P2":100,"P3":100}
D={("P1","P2"):1.0,("P1","P3"):1.5,("P2","P1"):2.0,("P2","P3"):1.0,("P3","P1"):1.0,("P3","P2"):1.0}
transfers=[(0.0,"P2","P1",20),(1.5,"P3","P1",30),(2.5,"P2","P3",10)]
INIT=("P1",1.0)
ev=[]; seq=itertools.count(); last={}
def send(t,s,d,m):
    arr=max(t+D[(s,d)], last.get((s,d),0)+0.01)   # FIFO
    last[(s,d)]=arr; heapq.heappush(ev,(arr,next(seq),"recv",s,d,m))
for t,s,d,v in transfers: heapq.heappush(ev,(t,next(seq),"xfer",s,d,v))
heapq.heappush(ev,(INIT[1],next(seq),"init",INIT[0],None,None))
rec={}; chan={}; done={}
procs=["P1","P2","P3"]
def record(t,p):
    rec[p]=bal[p]; print(f"t={t:.1f} {p} records {bal[p]}")
    for q in procs:
        if q!=p: send(t,p,q,"M")
    for q in procs:
        if q!=p: chan[(q,p)]=[]; done[(q,p)]=False
while ev:
    t,_,k,s,d,m=heapq.heappop(ev)
    if k=="xfer": bal[s]-=m; send(t,s,d,m); print(f"t={t:.1f} {s} sends {m} to {d}")
    elif k=="init": record(t,s)
    else:
        if m=="M":
            if d not in rec: record(t,d)
            done[(s,d)]=True; print(f"t={t:.1f} {d} gets marker from {s}")
        else:
            bal[d]+=m
            if d in rec and not done[(s,d)]: chan[(s,d)].append(m)
            print(f"t={t:.1f} {d} gets {m} from {s}" + ("  (recorded on channel)" if d in rec and not done[(s,d)] else ""))
tot=sum(rec.values())+sum(sum(v) for v in chan.values())
print("recorded", rec, {k:v for k,v in chan.items() if v}, "total", tot, "final", bal, sum(bal.values()))

# ---- cuts on the same run (no snapshot): state of each process at its cut time
def run_until(cut):
    b={"P1":100,"P2":100,"P3":100}; last={}; evs=[]
    for t,s,d,v in transfers:
        arr=max(t+D[(s,d)], last.get((s,d),0)+0.01); last[(s,d)]=arr
        evs.append((t,"send",s,v)); evs.append((arr,"recv",d,v))
    st={p:100 for p in procs}
    for t,k,p,v in sorted(evs):
        for q in procs:
            if t<=cut[q]:
                pass
        if t<=cut[p]: st[p]+= -v if k=="send" else v
    return st
for name,cut in [("no message crosses", {"P1":-0.5,"P2":-0.5,"P3":-0.5}),
                 ("cuts the 20 in flight", {"P1":1.0,"P2":1.0,"P3":1.0}),
                 ("implausible: P1 after receive, P2 before send", {"P1":2.2,"P2":-0.5,"P3":1.0})]:
    st=run_until(cut); print("cut", name, st, "sum", sum(st.values()))
