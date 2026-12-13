# Plan model: the numbers in consensus_scenes.org come from this script, including
# candidate scenes that were not built. The videos do not import it;
# each scene module has its own asserted model. Run: python3 plan_model.py

from collections import Counter
# ---------- TMR n=3, f=1 (figures/byzantine.tex) ----------
# per case: initial values, round-1 messages (src,dst)->v, round-2 relays (src,dst)->(about, v)
CASES = {
 "normal":   dict(init={"A":1,"B":0,"C":1}, faulty=None,
                  r1={("A","B"):1,("A","C"):1,("B","A"):0,("B","C"):0,("C","A"):1,("C","B"):1}),
 "C faulty": dict(init={"A":1,"B":1,"C":0}, faulty="C",
                  r1={("A","B"):1,("A","C"):1,("B","A"):1,("B","C"):1,("C","A"):0,("C","B"):0},
                  lie2={("C","A"):("B",0)}),
 "A faulty": dict(init={"A":None,"B":0,"C":0}, faulty="A",
                  r1={("A","B"):1,("A","C"):1,("B","A"):0,("B","C"):0,("C","A"):0,("C","B"):0},
                  lie2={("A","C"):("B",1)}),
 "B faulty": dict(init={"A":1,"B":None,"C":0}, faulty="B",
                  r1={("A","B"):1,("A","C"):1,("B","A"):1,("B","C"):0,("C","A"):0,("C","B"):0}),
}
P="ABC"
def run(c):
    r1=c["r1"]; r2={}
    for s in P:
        for d in P:
            if s==d: continue
            o=[x for x in P if x not in (s,d)][0]
            r2[(s,d)]=(o, r1[(o,s)])          # honest relay of what o told s
    r2.update(c.get("lie2",{}))
    return r1,r2
def view(c,p):
    r1,r2=run(c)
    return (c["init"][p], tuple(r1[(q,p)] for q in P if q!=p), tuple(r2[(q,p)] for q in P if q!=p))
for n,c in CASES.items(): print(n, run(c)[1])
assert view(CASES["C faulty"],"A")==view(CASES["B faulty"],"A")
assert view(CASES["A faulty"],"C")==view(CASES["B faulty"],"C")
assert view(CASES["C faulty"],"B")!=view(CASES["normal"],"B")
print("TMR: A cannot tell C-faulty from B-faulty; C cannot tell A-faulty from B-faulty")

# ---------- phase king, n=5, f=1, node 2 traitor (slide table) ----------
n,f=5,1; T=2; votes={1:7,3:3,4:3,5:2}
lies1={1:7,3:2,4:3,5:2}                  # traitor round-1a values; the slide shows ? for node 4, row 1b implies 3
lies2={1:2,3:5,4:3,5:3}
king_lies={1:1,3:2,4:3,5:4}
pref={i:{i:v} for i,v in votes.items()}
log=[]
for k,king in enumerate([1,2]):
    maj={};mult={}
    for i in votes:
        vec={j:(pref[j][j] if j!=T else (lies1 if k==0 else lies2)[i]) for j in range(1,n+1)}
        vec[i]=pref[i][i]
        cnt=Counter(vec.values()); m=max(cnt.values())
        maj[i]=max(v for v in cnt if cnt[v]==m); mult[i]=m
        pref[i]=dict(vec)
    log.append(("%da"%(k+1),{i:"".join(str(pref[i][j]) for j in range(1,n+1)) for i in votes},dict(maj),dict(mult)))
    for i in votes:
        km = maj[king] if king!=T else king_lies[i]
        newv = maj[i] if mult[i]>n/2+f else km
        pref[i][i]=newv
    log.append(("%db"%(k+1),{i:"".join(str(pref[i][j]) for j in range(1,n+1)) for i in votes}))
for l in log: print(l)
dec={i:pref[i][i] for i in votes}; print("decisions",dec)
assert set(dec.values())=={7}
