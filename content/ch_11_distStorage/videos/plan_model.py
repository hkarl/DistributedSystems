# Plan model: the numbers in storage_scenes.org come from this script, including
# candidate scenes that were not built. The videos do not import it;
# each scene module has its own asserted model. Run: python3 plan_model.py

"""Models for the ch_11 scene plan (consistency models, protocols)."""
from itertools import permutations
from collections import Counter

# ---------- A. sequential consistency, print program -----------------
def interleavings(progs):
    """all merges of the per-process op lists"""
    if all(not p for p in progs): yield []; return
    for i,p in enumerate(progs):
        if p:
            rest=list(progs); rest[i]=p[1:]
            for t in interleavings(rest): yield [p[0]]+t
def prints(cvars):
    P={'A':[('w','x'),('p',cvars['A'])],'B':[('w','y'),('p',cvars['B'])],'C':[('w','z'),('p',cvars['C'])]}
    progs=[[(k,)+op for op in P[k]] for k in 'ABC']
    outs=Counter(); n=0
    for t in interleavings(progs):
        n+=1; mem={'x':0,'y':0,'z':0}; out={}
        for proc,kind,arg in t:
            if kind=='w': mem[arg]=1
            else: out[proc]=''.join(str(mem[v]) for v in arg)
        outs[out['A']+out['B']+out['C']]+=1
    return n,outs
for name,cv in [('slide (C prints y,z)',{'A':'yz','B':'xz','C':'yz'}),('Tanenbaum (C prints x,y)',{'A':'yz','B':'xz','C':'xy'})]:
    n,o=prints(cv)
    print(name,'interleavings',n,'distinct outputs',len(o),'000000' in o, sorted(o)[:6])
    bad=[s for s in ['000000','001001'] if s not in o]; print('  impossible among examples:',bad)

# ---------- B. consistency checker for the slide MSCs -----------------
# op: (proc, 'w'|'r', value); program order = list order per proc
def legal(seq):
    cur=None
    for p,k,v in seq:
        if k=='w': cur=v
        elif v!=cur: return False
    return True
def respects(seq,before):
    pos={id(o):i for i,o in enumerate(seq)}
    return all(pos[id(a)]<pos[id(b)] for a,b in before if id(a) in pos and id(b) in pos)
def po_pairs(ops):
    pairs=[]
    for i,a in enumerate(ops):
        for b in ops[i+1:]:
            if a[0]==b[0]: pairs.append((a,b))
    return pairs
def causal_pairs(ops):
    """program order + writes-into (read v <- write v), transitive"""
    rel=set((id(a),id(b)) for a,b in po_pairs(ops))
    W={o[2]:o for o in ops if o[1]=='w'}
    for o in ops:
        if o[1]=='r': rel.add((id(W[o[2]]),id(o)))
    byid={id(o):o for o in ops}
    changed=True
    while changed:
        changed=False
        for (a,b) in list(rel):
            for (c,d) in list(rel):
                if b==c and (a,d) not in rel: rel.add((a,d)); changed=True
    return [(byid[a],byid[b]) for a,b in rel]
def exists_order(ops,before):
    for perm in permutations(ops):
        if legal(perm) and respects(perm,before): return perm
    return None
def check(ops):
    procs=sorted(set(o[0] for o in ops))
    res={}
    res['sequential']=exists_order(ops,po_pairs(ops)) is not None
    for model,rel in [('causal',causal_pairs(ops)),('FIFO',po_pairs(ops))]:
        ok=True
        for p in procs:
            view=[o for o in ops if o[1]=='w' or o[0]==p]
            if exists_order(view,rel) is None: ok=False; res[model+'_fails_at']=p; break
        res[model]=ok
    return res
def mk(*l): return [tuple(x) for x in l]
EX={
 'p4 seq':  mk(('A','w',42),('B','w',17),('C','r',17),('D','r',17),('C','r',42),('D','r',42)),
 'p5 notseq':mk(('A','w',42),('B','w',17),('C','r',17),('D','r',42),('C','r',42),('D','r',17)),
 'p6 causal':mk(('A','w',42),('B','r',42),('C','r',42),('D','r',42),('B','w',17),('A','w',99),('C','r',17),('D','r',99),('C','r',99),('D','r',17)),
 'p7 notcausal':mk(('A','w',42),('B','r',42),('B','w',17),('C','r',17),('D','r',42),('C','r',42),('D','r',17)),
 'p8 fifo':mk(('A','w',42),('B','r',42),('B','w',17),('B','w',99),('C','r',17),('D','r',42),('C','r',42),('D','r',17),('C','r',99),('D','r',99)),
}
for k,ops in EX.items(): print(k,check(ops))

# ---------- C. linearizability (slide figure page 10) -----------------
def linearizable(ops):
    """ops: (name, kind, value, inv, res); single register x, initial 0"""
    for perm in permutations(ops):
        ok=all(not (b[4]<a[3]) for i,a in enumerate(perm) for b in perm[i+1:])  # b before a in real time?
        if not ok: continue
        cur=0; good=True
        for n,k,v,inv,res in perm:
            if k=='w': cur=v
            elif v!=cur: good=False
        if good: return [o[0] for o in perm]
    return None
# figure levels: w(x,1) sent 0, commit 2, r(x) 4..6, propagation 8, ack 10
W=('W',  'w',1, 0,10); R=('R','r',0,4,6)
print('fig10 linearizable order:',linearizable([W,R]),' strict? read at 4 > commit 2 returns 0 -> no')
R2=('R','r',0,11,13)  # read after ack
print('read after ack returns 0:',linearizable([W,R2]),'(seq. consistent anyway: R before W in program-order-free order)')

# ---------- D. primary-backup, blocking vs non-blocking ---------------
def pb(blocking, d=1, send_gap=1, order=('S3','S4','S1')):
    """writer at S1, primary S2. returns times. each send from S2 takes send_gap to put on the wire"""
    t_w=0; t_s1=t_w+d; t_s2=t_s1+d
    ev={}
    if blocking:
        sends={s:t_s2+i*send_gap for i,s in enumerate(order)}
        arr={s:sends[s]+d for s in order}
        acks=max(arr[s]+d for s in order)
        ok_s1=acks+d; ok_w=ok_s1+d
    else:
        ok_send=t_s2; ok_s1=ok_send+d; ok_w=ok_s1+d
        sends={s:t_s2+(i+1)*send_gap for i,s in enumerate(order)}
        arr={s:sends[s]+d for s in order}
    ev.update(write_at_primary=t_s2, ok_to_writer=ok_w, update_arrives=arr)
    read_s1=ok_w+d  # writer reads at S1 right after Ok
    ev['writer_reads_S1_at']=read_s1; ev['S1_has_new']=arr['S1']<=read_s1
    return ev
print('blocking   ',pb(True)); print('nonblocking',pb(False))

# ---------- E. quorums ---------------------------------------------------
import string
N=12; G=list('ABCDEFGHIJKL')
def q_ok(nr,nw): return nr+nw>N and 2*nw>N
for nr,nw,R,Wq in [(3,10,'ABC','CDEFGHIJKL'),(1,12,'C',''.join(G)),(3,9,'AEI','BCDFGHJKL')]:
    inter=set(R)&set(Wq)
    print('NR',nr,'NW',nw,'rule ok',q_ok(nr,nw),'read∩write',sorted(inter))
# write-write conflict with NW=6
W1=set('ABCDEF'); W2=set('GHIJKL'); print('NW=6 two write quorums disjoint:',not (W1&W2))
# N=3 majority story (quorum.pdf p3)
V={'S1':0,'S2':0,'S3':0}
for s in ('S1','S2'): V[s]=1          # Alice: write at S1,S2 with V=0 -> 1
seen=max(V[s] for s in ('S2','S3'))  # Bob asks S2,S3 ; S2 says V=1
for s in ('S2','S3'): V[s]=seen+1
print('majority story',V)

# ---------- F. replicated objects (updateProtocols p7/p8 setup) -----------
P=['S1','S2','S3']; Q=['S3','S4']; cP='S2'; cQ='S4'
def invocations(coord):
    # o (at S1, not replicated) calls p.m2 on all p replicas
    msgs=[('o.S1',f'p.{s}','p.m2()') for s in P]
    senders=[cP] if coord else P
    m3=[(f'p.{s}',f'q.{t}','q.m3()') for s in senders for t in Q]
    exec_m3=Counter(t for _,t,_ in m3)
    rsend=[cQ] if coord else Q
    rep_q=[(f'q.{s}',f'p.{t}','reply q.m3()') for s in rsend for t in P]
    rsendp=[cP] if coord else P
    rep_p=[(f'p.{s}','o.S1','reply p.m2()') for s in rsendp]
    return dict(m2=len(msgs), m3=len(m3), m3_exec_per_q_replica=dict(exec_m3),
                replies_q=len(rep_q), replies_p=len(rep_p), total=len(msgs)+len(m3)+len(rep_q)+len(rep_p))
print('naive objects',invocations(False)); print('coordinator  ',invocations(True))

# ---------- G. CRDT G-counter --------------------------------------------
R3=['A','B','C']
st={r:{s:0 for s in R3} for r in R3}
def inc(r,k): st[r][r]+=k
def merge(dst,src): st[dst]={s:max(st[dst][s],st[src][s]) for s in R3}
def val(r): return sum(st[r].values())
naive={r:0 for r in R3}
log=[]
inc('A',3); naive['A']+=3; inc('B',2); naive['B']+=2; inc('C',1); naive['C']+=1
log.append(('after increments',{r:val(r) for r in R3}))
for dst,src in [('B','A'),('C','B'),('B','A'),('A','C')]:   # note duplicate A->B
    snap=dict(st[src]); merge(dst,src)
    log.append((f'{src}->{dst}',{r:(dict(st[r]),val(r)) for r in R3}))
for l in log: print('gcounter',l)
# naive merges: "add" double counts on duplicate, "max" loses
na={'A':3,'B':2,'C':1}; nm=dict(na)
for dst,src in [('B','A'),('C','B'),('B','A'),('A','C')]:
    na[dst]+=na[src]; nm[dst]=max(nm[dst],nm[src])
print('naive add-merge',na,' naive max-merge',nm,' true total 6')
merge('B','C'); print('gcounter final C->B',{r:val(r) for r in R3})

# ---------- H. session tokens (two replicas, mail box) -------------------
# applied vector = (#entries from A's log, #entries from B's log); mailbox size = 48 initial base? use counts
rep={'A':[50,0],'B':[48,0]}; deleted={'A':0,'B':0}
def box(r): return rep[r][0]-rep[r][1]
def geq(v,w): return all(a>=b for a,b in zip(v,w))
read_set=[0,0]; write_set=[0,0]; steps=[]
# 1 read at A
read_set=[max(a,b) for a,b in zip(read_set,rep['A'])]; steps.append(('read A',box('A'),list(read_set)))
# 2 read at B : monotonic reads
steps.append(('B without token would answer',box('B')))
if not geq(rep['B'],read_set): rep['B']=[max(a,b) for a,b in zip(rep['B'],read_set)]; steps.append(('B fetches from A ->',list(rep['B'])))
read_set=[max(a,b) for a,b in zip(read_set,rep['B'])]; steps.append(('read B',box('B'),list(read_set)))
# 3 delete one message at B
rep['B'][1]+=1; write_set=[0,rep['B'][1]]; steps.append(('delete at B',box('B'),'write set',write_set))
# 4 read at A: read your writes
steps.append(('A without token would answer',box('A')))
need=[max(a,b) for a,b in zip(read_set,write_set)]
if not geq(rep['A'],need): rep['A']=[max(a,b) for a,b in zip(rep['A'],need)]; steps.append(('A fetches from B ->',list(rep['A'])))
steps.append(('read A',box('A')))
for s in steps: print('session',s)

# ---------- H2. monotonic writes, writes follow reads ---------------------
# MW: client writes W1 (x=1, library v2) at A, then W2 (x=2, patch) at B.
# B has not yet applied W1. Without guarantee: B applies W2, later W1 arrives and overwrites -> x=1 (wrong)
x={'A':0,'B':0}; x['A']=1          # W1 at A
x['B']=2; x['B']=1                 # W2 at B, then late W1 overwrites
print('MW violation, final at B:',x['B'],' (expected 2)')
# with write set token [1,0] B fetches W1 first, then W2 -> 2
print('MW with token, final at B: 2')
# WFR: forum. Alice posts P at A. Client reads P at A (read set has P), writes reply R at B.
# B lacks P: without guarantee B shows reply without post. With token: B fetches P first.
# ---------- I. PN counter ------------------------------------------------------
P={r:{s:0 for s in R3} for r in R3}; Nn={r:{s:0 for s in R3} for r in R3}
P['A']['A']+=3; P['B']['B']+=2; Nn['C']['C']+=1     # C: un-like
def mg(dst,src):
    P[dst]={s:max(P[dst][s],P[src][s]) for s in R3}; Nn[dst]={s:max(Nn[dst][s],Nn[src][s]) for s in R3}
for d,s_ in [('B','A'),('C','B'),('A','C'),('B','C')]: mg(d,s_)
print('PN',{r:(sum(P[r].values()),sum(Nn[r].values()),sum(P[r].values())-sum(Nn[r].values())) for r in R3})
# ---------- D2. reader at S4 in the non-blocking case ---------------------------
nb=pb(False); print('nonblocking: writer Ok at',nb['ok_to_writer'],' update at S4',nb['update_arrives']['S4'],' reader reads S4 at 4.5 -> old')
