"""Replication-protocol videos for ch_11: primary-backup with blocking and non-blocking
writes, replicated objects with and without coordinators, quorums (version numbers, the
12-replica grid), session guarantees via tokens, and state-based CRDT counters.

Scene plan: storage_scenes.org (scenes 4-9; 6 and 7 are one video). Writes orange, reads
blue, acknowledgements green, a violation red. Times, message counts, versions, vectors and
counter values come from the small models below and are asserted.

Render (480p while scenes change; -qh only for the final version):
    manim -ql replication.py PrimaryBackupWrite ReplicatedInvocations QuorumVersions SessionTokens GCounterGossip
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/replication/480p15
"""
from manim import *

from collections import Counter
from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent.parent.parent / "ch_07_mcast_ncs" / "videos"))
sys.path.append(str(Path(__file__).parent.parent.parent / "ch_09_msqQueuing" / "videos"))
from spacetime import SpaceTimeScene
from graphscene import *

WR, RD, OKC, BADC = HPIORANGE, HPIBLUE, HPIGREEN, HPIRED


# =====================================================================
# Models
# =====================================================================

def primary_backup(blocking, d=1.0, gap=1.0, order=("S3", "S4", "S1")):
    """Writer at S1, primary S2; the primary puts one update on the wire per time unit"""
    t_s2 = 2 * d
    if blocking:
        sends = {s: t_s2 + i * gap for i, s in enumerate(order)}
    else:
        sends = {s: t_s2 + (i + 1) * gap for i, s in enumerate(order)}
    arrive = {s: sends[s] + d for s in order}
    acks = {s: arrive[s] + d for s in order}
    ok_send = max(acks.values()) if blocking else t_s2
    ok_writer = ok_send + 2 * d
    return dict(t_s2=t_s2, sends=sends, arrive=arrive, acks=acks, ok_send=ok_send, ok_writer=ok_writer)


PB_BLOCK, PB_NONBLOCK = primary_backup(True), primary_backup(False)
assert PB_BLOCK["ok_writer"] == 8 and PB_BLOCK["arrive"] == {"S3": 3, "S4": 4, "S1": 5}
assert PB_NONBLOCK["ok_writer"] == 4 and PB_NONBLOCK["arrive"] == {"S3": 4, "S4": 5, "S1": 6}
WRITER_READ = (PB_NONBLOCK["ok_writer"], PB_NONBLOCK["ok_writer"] + 1)     # sent, arrives at S1
READER_READ = (3.5, 4.5)                                                   # sent, arrives at S4
assert WRITER_READ[1] < PB_NONBLOCK["arrive"]["S1"]      # S1 still has the old value
assert PB_NONBLOCK["ok_writer"] < READER_READ[1] < PB_NONBLOCK["arrive"]["S4"]

# replicated objects (updateProtocols.pdf pages 7, 8)
P_REPS, Q_REPS, P_COORD, Q_COORD = ["S1", "S2", "S3"], ["S3", "S4"], "S2", "S4"


def invocations(coord):
    m2 = [("S1", s) for s in P_REPS]
    m3 = [(s, t) for s in ([P_COORD] if coord else P_REPS) for t in Q_REPS]
    rq = [(s, t) for s in ([Q_COORD] if coord else Q_REPS) for t in P_REPS]
    rp = [(s, "S1") for s in ([P_COORD] if coord else P_REPS)]
    runs = Counter(t for _, t in m3)
    return dict(m2=m2, m3=m3, rq=rq, rp=rp, runs=dict(runs), total=len(m2) + len(m3) + len(rq) + len(rp))


INV_NAIVE, INV_COORD = invocations(False), invocations(True)
assert INV_NAIVE["total"] == 18 and INV_NAIVE["runs"] == {"S3": 3, "S4": 3}
assert INV_COORD["total"] == 9 and INV_COORD["runs"] == {"S3": 1, "S4": 1}

# quorums, N = 3 (quorum.pdf pages 2, 3)
QV_ONCE = {"S1": (1, "a"), "S2": (1, "b"), "S3": (0, "–")}
QV_MAJ = {"S1": (1, "a"), "S2": (2, "b"), "S3": (2, "b")}
# 12 replicas (quorum.pdf pages 4-6, Tanenbaum's figure); read quorum red, write quorum blue
GRID = "ABCDEFGHIJKL"
N = len(GRID)
QUORUMS = [   # (N_R, N_W, read set, write set, note)
    (None, 6, "", "ABCDEF", "GHIJKL"),
    (3, 9, "AEI", "BCDFGHJKL", None),
    (3, 10, "ABC", "CDEFGHIJKL", None),
    (1, 12, "C", GRID, None),
]
assert not set("ABCDEF") & set("GHIJKL")
assert not set("AEI") & set("BCDFGHJKL") and 3 + 9 == N
assert set("ABC") & set("CDEFGHIJKL") == {"C"} and 3 + 10 > N and 2 * 10 > N
assert all(len(q[3]) == q[1] for q in QUORUMS) and all(q[0] is None or len(q[2]) == q[0] for q in QUORUMS)


# session tokens: applied vector = (entries of A's log, entries of B's log)
def vmax(a, b):
    return [max(x, y) for x, y in zip(a, b)]


def geq(a, b):
    return all(x >= y for x, y in zip(a, b))


MAIL = dict(A=[50, 0], B=[48, 0])
assert not geq(MAIL["B"], MAIL["A"])                 # monotonic reads: B must catch up
MAIL_AFTER_DELETE_B = [50, 1]
assert not geq(MAIL["A"], [0, 1])                     # read your writes: A must catch up


# G-counter / PN-counter
REPS = ["A", "B", "C"]
GOSSIP = [("A", "B"), ("B", "C"), ("A", "B"), ("C", "A"), ("C", "B")]


def gcounter(incs):
    st = {r: {s: 0 for s in REPS} for r in REPS}
    for r, k in incs.items():
        st[r][r] += k
    steps = []
    for src, dst in GOSSIP:
        sent = dict(st[src])
        st[dst] = {s: max(st[dst][s], sent[s]) for s in REPS}
        steps.append((src, dst, sent, {r: dict(st[r]) for r in REPS}))
    return steps, st


G_INC = {"A": 3, "B": 2, "C": 1}
G_STEPS, G_FINAL = gcounter(G_INC)
assert [sum(G_STEPS[i][3]["B"].values()) for i in (0, 2)] == [5, 5]        # duplicate changes nothing
assert all(sum(G_FINAL[r].values()) == 6 for r in REPS)
NAIVE_ADD, NAIVE_MAX = dict(G_INC), dict(G_INC)
for s, d in GOSSIP:
    NAIVE_ADD[d] += NAIVE_ADD[s]
    NAIVE_MAX[d] = max(NAIVE_MAX[d], NAIVE_MAX[s])
PN_P_STEPS, PN_P = gcounter({"A": 3, "B": 2})
PN_N_STEPS, PN_N = gcounter({"C": 1})
assert all(sum(PN_P[r].values()) - sum(PN_N[r].values()) == 4 for r in REPS)


def vec(d):
    return "[" + ", ".join(str(d[r]) for r in REPS) + "]"


# =====================================================================
# Scene 4: primary-backup, blocking and non-blocking writes
# =====================================================================

class PrimaryBackupWrite(SpaceTimeScene):
    """A non-blocking write lets the writer go on before its own copy has the update"""
    procs = ["Writer", "S1", "S2", "S3", "S4", "Reader"]
    top, step = 2.4, 0.86
    left, right = -4.6, 6.4
    speed = 1.15
    line_label = 24
    msg_size = 16
    tag_size = 16

    def script(self):
        self.title_mob = self.title("Primary-backup: blocking or non-blocking write?")
        self.caption("The writer works with S1; S2 is the primary for x; S3 and S4 are backups. x is 0 everywhere", 5)
        self.setup_lines(animate=True)
        self.finish_caption()
        self.blocking()
        self.caption("Now the primary answers at once, before the backups have the update", 4)
        self.clear_diagram(keep=[self.title_mob])
        self.setup_lines()
        self.finish_caption()
        self.nonblocking()
        self.wait(0.5)

    def setup_lines(self, animate=False):
        self.lines(animate=animate)
        p = self.label("primary", 16, color=BADC).next_to([self.left, self.y("S2"), 0], LEFT, 0.15).shift(DOWN * 0.24)
        self.add(p)

    def store(self, name, value="x = 1", color=WR):
        self.play_in_sim(FadeIn(self.event(name, "send", color=color, text=value, size=16)), duration=0.3)

    def interval(self, name, t0, t1, text, color):
        x0, x1 = self.msc.x(t0), self.msc.x(t1)
        bar = Rectangle(width=x1 - x0, height=0.2, stroke_color=color, stroke_width=2,
                        fill_color=color, fill_opacity=0.25).move_to([(x0 + x1) / 2, self.y(name), 0])
        t = self.label(text, 18, color=color).next_to(bar, DOWN if name == "Reader" else UP, 0.05)
        return VGroup(bar, t)

    def updates(self, m, acts):
        for s, t in m["sends"].items():
            acts.append((t, lambda s=s: self.send("S2", s, "update", 1.0, color=WR)))
            acts.append((m["arrive"][s], lambda s=s: self.store(s)))
            acts.append((m["arrive"][s], lambda s=s: self.send(s, "S2", "ack", 1.0, color=OKC)))

    def blocking(self):
        m = PB_BLOCK
        acts = [(0.0, lambda: self.send("Writer", "S1", "w(x,1)", 1.0, color=WR, tag="w(x,1)")),
                (1.0, lambda: self.send("S1", "S2", "w(x,1)", 1.0, color=WR)),
                (m["t_s2"], lambda: self.store("S2"))]
        self.updates(m, acts)
        acts += [(m["ok_send"], lambda: self.send("S2", "S1", "ok", 1.0, color=OKC)),
                 (m["ok_send"] + 1, lambda: self.send("S1", "Writer", "ok", 1.0, color=OKC, tag="ok"))]
        self.caption("Blocking: the primary sends the update to every backup and waits for all acknowledgements", 5)
        self.timeline(acts)
        self.finish_caption()
        bar = self.interval("Writer", 0, m["ok_writer"], f"write: 0 to {m['ok_writer']:g}", WR)
        self.caption(f"Only then the writer gets its ok, at t = {m['ok_writer']:g}. By now every copy has x = 1", 5)
        self.play(FadeIn(bar))
        self.finish_caption()
        self.caption("Any later read, at any copy, returns 1. Safe, but the writer waited long", 4)
        self.finish_caption()

    def nonblocking(self):
        m = PB_NONBLOCK
        acts = [(0.0, lambda: self.send("Writer", "S1", "w(x,1)", 1.0, color=WR, tag="w(x,1)")),
                (1.0, lambda: self.send("S1", "S2", "w(x,1)", 1.0, color=WR)),
                (m["t_s2"], lambda: self.store("S2")),
                (m["ok_send"], lambda: self.send("S2", "S1", "ok", 1.0, color=OKC)),
                (m["ok_send"] + 1, lambda: self.send("S1", "Writer", "ok", 1.0, color=OKC, tag="ok"))]
        self.updates(m, acts)
        rs, ra = READER_READ
        ws, wa = WRITER_READ
        acts += [(rs, lambda: self.send("Reader", "S4", "r(x)", 1.0, color=RD)),
                 (ra, lambda: self.send("S4", "Reader", "0", 1.0, color=RD, tag="x = 0", tag_side=-1)),
                 (ra + 1.0, self.pause_reader),
                 (ws, lambda: self.send("Writer", "S1", "r(x)", 1.0, color=RD)),
                 (wa, lambda: self.send("S1", "Writer", "0", 1.0, color=RD, tag="x = 0", tag_at=0.5))]
        self.caption(f"The writer has its ok at t = {m['ok_writer']:g}; the updates are still on their way", 4.5)
        self.timeline(acts)
        self.finish_caption()
        wb = self.interval("Writer", 0, m["ok_writer"], "write", WR)
        rb = self.interval("Writer", ws, wa + 1.0, "own read: 0", BADC)
        self.caption("The writer itself reads x at S1, its own copy. The update reaches S1 only at t = 6", 4.5)
        self.play(FadeIn(wb), FadeIn(rb))
        self.finish_caption()
        self.caption("It reads 0 after its own write of 1: no order keeps its own program order", 4.5)
        self.finish_caption()
        self.caption("Not even sequentially consistent. Unless S1 waits for the update before it answers", 4.5)
        self.finish_caption()

    def pause_reader(self):
        rs, ra = READER_READ
        rb = self.interval("Reader", rs, ra + 1.0, "read: 0", RD)
        self.caption("Meanwhile a reader at S4 gets 0, although the write has already ended: not linearizable", 5.5)
        self.play(FadeIn(rb))
        self.finish_caption()


# =====================================================================
# Scene 5: replicated objects, with and without coordinators
# =====================================================================

SRV_X = {"S1": -3.7, "S2": -1.3, "S3": 1.1, "S4": 3.5}
OBJ_POS = {"o1": ("S1", 1.35), "p1": ("S1", 0.1), "p2": ("S2", 0.1), "p3": ("S3", 0.1),
           "q3": ("S3", -1.35), "q4": ("S4", -1.35)}
P_BOX = {"S1": "p1", "S2": "p2", "S3": "p3"}
Q_BOX = {"S3": "q3", "S4": "q4"}


class ReplicatedInvocations(GraphScene):
    """Every replica calling on its own repeats each call; coordinators send it once"""
    msg_size = 17
    msg_time = 1.0

    def script(self):
        self.title_mob = self.title("Replicated objects: who sends the calls?")
        self.caption("Object o runs on S1 only. p is replicated on S1, S2, S3; q on S3 and S4", 4.5)
        self.layout()
        self.finish_caption()
        self.caption("The caller calls o.m1(); it calls p.m2(), which in turn calls q.m3()", 4)
        self.finish_caption()
        self.one_run(coord=False)
        self.caption("Better: each replicated object has a coordinator among its replicas", 4)
        self.reset()
        coord_l = VGroup(*[self.label("coordinator", 17, color=BADC).next_to(self.nodes[n], DOWN, 0.1) for n in ("p2", "q4")])
        self.play(self.nodes["p2"][0].animate.set_stroke(BADC, 5), self.nodes["q4"][0].animate.set_stroke(BADC, 5),
                  FadeIn(coord_l))
        self.finish_caption()
        self.caption("All replicas execute the call; only the coordinator sends calls and replies on", 4)
        self.finish_caption()
        self.one_run(coord=True)
        self.wait(0.5)

    def layout(self):
        self.setup_graph()
        mobs = []
        for s, x in SRV_X.items():
            fr = RoundedRectangle(corner_radius=0.12, width=1.9, height=4.4, color=GREY_D, stroke_width=2).move_to([x, 0.0, 0])
            mobs += [fr, self.label(s, 22, color=GREY_B).next_to(fr, UP, 0.08)]
        for name, (s, y) in OBJ_POS.items():
            mobs.append(self.box(name, (SRV_X[s], y), text=name[0], width=1.0, height=0.6, size=24, color=GREY_B))
        mobs.append(self.box("Caller", (-6.1, 1.35), size=20, color=GREY_B))
        self.cnt = 0
        self.runs = {"q3": 0, "q4": 0}
        self.panel = self.panel_mob()
        mobs.append(self.panel)
        self.play(*[FadeIn(m) for m in mobs])

    def panel_mob(self):
        g = VGroup(self.label(f"messages: {self.cnt}", 22, color=GREY_A),
                   self.label("q.m3 runs", 22, color=GREY_A),
                   self.label(f"at S3: {self.runs['q3']}", 22, color=GREY_A),
                   self.label(f"at S4: {self.runs['q4']}", 22, color=GREY_A))
        return g.arrange(DOWN, aligned_edge=LEFT, buff=0.16).move_to([5.0, 0.4, 0], aligned_edge=LEFT)

    def update_panel(self):
        self.play_in_sim(Transform(self.panel, self.panel_mob()), duration=0.2)

    def reset(self):
        self.cnt = 0
        self.runs = {"q3": 0, "q4": 0}
        self.play(Transform(self.panel, self.panel_mob()))

    def msg(self, color, text, src, dst, after=0.0, on_arrive=None, count=True):
        def arrive(fl):
            if count:
                self.cnt += 1
            if on_arrive:
                on_arrive(fl)
            if count or on_arrive:
                self.update_panel()
        self.send(color, text, src, dst, after=after, on_arrive=arrive)

    def one_run(self, coord):
        inv = INV_COORD if coord else INV_NAIVE
        self.msg(WR, "o.m1()", "Caller", "o1", count=False)
        self.run()
        self.caption("o calls p.m2() at all three replicas of p", 3)
        for k, (_, s) in enumerate(inv["m2"]):
            self.msg(WR, "m2", "o1", P_BOX[s], after=0.1 * k)
        self.run()
        self.finish_caption()

        def ran(fl):
            self.runs[fl.dst] += 1
            self.play_in_sim(Indicate(self.nodes[fl.dst][0], color=WR, scale_factor=1.2), duration=0.4)
        if coord:
            self.caption("Only the coordinator of p, on S2, calls q.m3(): once at each replica of q", 4)
        else:
            self.caption("Each replica of p calls q.m3() itself, at both replicas of q", 3.5)
        for k, (s, t) in enumerate(inv["m3"]):
            self.msg(WR, "m3", P_BOX[s], Q_BOX[t], after=0.18 * k, on_arrive=ran)
        self.run()
        self.finish_caption()
        assert self.runs == {Q_BOX[t]: n for t, n in inv["runs"].items()}
        if not coord:
            self.caption("So q.m3() runs three times at each replica of q: an update would be applied three times", 5)
            self.finish_caption()
        self.caption("The replies go back to all replicas of p" if not coord
                     else "q's coordinator on S4 sends the reply to all replicas of p", 3.5)
        for k, (s, t) in enumerate(inv["rq"]):
            self.msg(OKC, "r", Q_BOX[s], P_BOX[t], after=0.15 * k)
        self.run()
        self.finish_caption()
        for k, (s, _) in enumerate(inv["rp"]):
            self.msg(OKC, "r", P_BOX[s], "o1", after=0.15 * k)
        self.run()
        self.msg(OKC, "reply", "o1", "Caller", count=False)
        self.run()
        assert self.cnt == inv["total"]
        if coord:
            self.caption(f"{inv['total']} messages instead of {INV_NAIVE['total']}, and q.m3() runs once per replica", 4.5)
        else:
            self.caption(f"{inv['total']} messages between the objects for one call of o.m1()", 4)
        self.play(Indicate(self.panel, color=HPIYELLOW, scale_factor=1.05))
        self.finish_caption()


# =====================================================================
# Scene 6 (+7): quorums: version numbers and the 12-replica grid
# =====================================================================

QS_POS = {"S1": (-0.6, 1.7), "S2": (-0.6, 0.1), "S3": (-0.6, -1.5)}


class QuorumVersions(GraphScene):
    """Writing at a majority makes sure the next writer meets the newest version"""
    auto_subscripts = True
    msg_size = 17
    msg_time = 1.2

    def script(self):
        self.title_mob = self.title("Quorums: where to write, where to read?")
        self.caption("Three replicas of x, each with a version number V. Two writers: Alice and Bob", 4.5)
        self.layout3()
        self.finish_caption()
        self.write_once()
        self.caption("Second try: each writer writes at a majority, here two of three replicas", 4)
        self.clear_all()
        self.layout3()
        self.finish_caption()
        self.majority()
        self.caption("Generally: N replicas; each write goes to a write quorum, each read to a read quorum", 4.5)
        self.clear_all()
        self.grid_layout()
        self.finish_caption()
        for q in QUORUMS:
            self.grid_case(*q)
        self.wait(0.5)

    # ---------- N = 3 ----------
    def layout3(self):
        self.setup_graph()
        self.state = {}
        mobs = []
        for s, p in QS_POS.items():
            mobs.append(self.box(s, p, width=1.1, height=0.6, size=22))
            self.state[s] = (0, "–")
            st = self.state_mob(s)
            self.state_lbl = getattr(self, "state_lbl", {})
            self.state_lbl[s] = st
            mobs.append(st)
        mobs.append(self.box("Alice", (-5.3, 0.1), size=22, height=0.6, color=WR))
        mobs.append(self.box("Bob", (5.3, 0.1), size=22, height=0.6, color=HPITEAL))
        self.play(*[FadeIn(m) for m in mobs])

    def state_mob(self, s, color=GREY_A):
        v, x = self.state[s]
        return self.label(f"V = {v}, x = {x}", 22, color=color).next_to(self.nodes[s], RIGHT, 0.25)

    def set_state(self, s, v, x, color=GREY_A, sim=True):
        self.state[s] = (v, x)
        a = Transform(self.state_lbl[s], self.state_mob(s, color))
        if sim:
            self.play_in_sim(a, duration=0.3)
        else:
            self.play(a)

    def write(self, who, color, servers, have, value, refuse=()):
        """writer -> servers: "write, have V"; each answers ok (and stores V+1) or its newer V"""
        answers = {}

        def got(fl):
            s = fl.dst
            v = self.state[s][0]
            if v > have or s in refuse:
                answers[s] = v
                self.send(BADC, f"V(x) = {v}", s, who)
            else:
                answers[s] = "ok"
                self.send(OKC, "ok", s, who)
        for k, s in enumerate(servers):
            self.send(color, [f"write {value}", f"have V = {have}"], who, s, after=0.1 * k, on_arrive=got)
        self.run()
        return answers

    def write_once(self):
        self.caption("Write only once? Alice writes at S1: she knows version 0, so S1 stores version 1", 5)
        a = self.write("Alice", WR, ["S1"], 0, "a")
        self.set_state("S1", 1, "a", color=WR, sim=False)
        self.finish_caption()
        self.caption("Bob writes at S2. S2 also has version 0, so it accepts: version 1 again", 4.5)
        b = self.write("Bob", HPITEAL, ["S2"], 0, "b")
        self.set_state("S2", 1, "b", color=HPITEAL, sim=False)
        self.finish_caption()
        assert {s: self.state[s] for s in QS_POS} == QV_ONCE
        self.caption("Two different values with version 1, and neither writer noticed the other", 4.5)
        self.play(Indicate(self.state_lbl["S1"], color=BADC), Indicate(self.state_lbl["S2"], color=BADC))
        self.finish_caption()

    def majority(self):
        self.caption("Alice writes at S1 and S2: both store version 1", 3.5)
        self.write("Alice", WR, ["S1", "S2"], 0, "a")
        self.set_state("S1", 1, "a", color=WR, sim=False)
        self.set_state("S2", 1, "a", color=WR, sim=False)
        self.finish_caption()
        self.caption("Bob picks a different majority: S2 and S3. He still believes in version 0", 4)
        ans = self.write("Bob", HPITEAL, ["S2", "S3"], 0, "b")
        assert ans == {"S3": "ok", "S2": 1}
        self.finish_caption()
        self.caption("S3 would agree, but S2 knows version 1: any two majorities share a replica", 4.5)
        self.play(Indicate(self.nodes["S2"][0], color=HPIYELLOW))
        self.finish_caption()
        self.caption("Bob learns the newer version and writes again, with version 1 as his basis", 4)
        ans = self.write("Bob", HPITEAL, ["S2", "S3"], 1, "b")
        assert ans == {"S2": "ok", "S3": "ok"}
        self.set_state("S2", 2, "b", color=HPITEAL, sim=False)
        self.set_state("S3", 2, "b", color=HPITEAL, sim=False)
        self.finish_caption()
        assert {s: self.state[s] for s in QS_POS} == QV_MAJ
        self.caption("Version 2 at a majority. S1 lags behind, but every majority includes S2 or S3", 4.5)
        self.finish_caption()

    # ---------- the grid ----------
    def grid_layout(self):
        self.setup_graph()
        self.cells, self.vers = {}, {}
        g = VGroup()
        for k, c in enumerate(GRID):
            row, col = divmod(k, 4)
            sq = Square(1.05, color=GREY_B, stroke_width=2, fill_color=HPIBLACK, fill_opacity=1)
            sq.move_to([-5.2 + col * 1.2, 1.7 - row * 1.2, 0])
            name = self.label(c, 22).move_to(sq.get_center() + UP * 0.2)
            v = self.label("v0", 19, color=GREY_B).move_to(sq.get_center() + DOWN * 0.24)
            self.cells[c] = sq
            self.vers[c] = v
            g.add(sq, name, v)
        legend = VGroup(self.label("write quorum", 20, color=RD), self.label("read quorum", 20, color=BADC))
        legend.arrange(RIGHT, buff=0.5).move_to([-3.4, -1.75, 0])
        self.legend = legend
        self.play(FadeIn(g), FadeIn(legend))
        self.rule_mobs = VGroup()

    def set_versions(self, cells, v, color):
        anims = []
        for c in cells:
            anims.append(self.cells[c].animate.set_fill(color, 0.35))
            anims.append(Transform(self.vers[c], self.label(f"v{v}", 19, color=WHITE).move_to(self.vers[c])))
        return anims

    def reset_grid(self):
        anims = []
        for c in GRID:
            anims.append(self.cells[c].animate.set_fill(HPIBLACK, 1).set_stroke(GREY_B, 2))
            anims.append(Transform(self.vers[c], self.label("v0", 19, color=GREY_B).move_to(self.vers[c])))
        anims.append(FadeOut(self.rule_mobs))
        self.play(*anims)
        self.rule_mobs = VGroup()

    def rule(self, lines):
        g = VGroup(*[self.label(t, 23, color=c) for t, c in lines]).arrange(DOWN, aligned_edge=LEFT, buff=0.22)
        g.move_to([0.0, 0.5, 0], aligned_edge=LEFT)
        self.rule_mobs = g
        return g

    def grid_case(self, nr, nw, rset, wset, wset2):
        if nr is None:
            self.caption("Twelve replicas. Two writes, each at six replicas: A to F and G to L", 4.5)
            self.play(*self.set_versions(wset, 1, RD))
            self.play(*self.set_versions(wset2, 1, HPITEAL))
            self.finish_caption()
            r = self.rule([("write 1 at A–F, write 2 at G–L", GREY_A),
                           ("N_W = 6: write quorums need not meet", BADC),
                           ("both writes create version 1", BADC),
                           ("rule: N_W > N/2 = 6", GREY_A)])
            self.caption("The quorums do not overlap: both writes create version 1", 4)
            self.play(FadeIn(r))
            self.finish_caption()
            self.caption("So a write quorum needs more than half of the replicas", 3.5)
            self.finish_caption()
            self.reset_grid()
            return
        if nw == 12:
            self.caption("The other extreme: write everywhere, read anywhere", 3.5)
        else:
            self.caption(f"Read quorum {nr}, write quorum {nw}: a write at {nw} replicas", 3.5)
        self.play(*self.set_versions(wset, 1, RD))
        self.finish_caption()
        self.play(*[self.cells[c].animate.set_stroke(BADC, 6) for c in rset])
        newest = any(c in wset for c in rset)
        if nw == 12:
            r = self.rule([("N_R = 1, N_W = 12", GREY_A), ("read one, write all", OKC),
                           ("cheap reads, expensive writes", GREY_A)])
            self.caption("Any single replica has the newest version: reads are cheap, writes expensive", 5)
        elif not newest:
            r = self.rule([(f"N_R + N_W = {nr} + {nw} = {nr + nw}", GREY_A), (f"not more than N = {N}", BADC),
                           ("the read sees only v0", BADC)])
            self.caption(f"The read at {', '.join(rset)} misses the write: {nr} + {nw} is not more than {N}", 5)
        else:
            common = sorted(set(rset) & set(wset))
            r = self.rule([(f"N_R + N_W = {nr} + {nw} = {nr + nw} > {N}", OKC), (f"N_W = {nw} > N/2", OKC),
                           (f"the read meets the write at {', '.join(common)}", OKC)])
            self.caption(f"Read at {', '.join(rset)}: replica {', '.join(common)} has version 1, the reader takes the newest", 5)
        self.play(FadeIn(r))
        self.finish_caption()
        if nw != 12:
            self.reset_grid()


# =====================================================================
# Scene 8: session guarantees with tokens
# =====================================================================

SA, SB = (-4.0, 1.0), (4.0, 1.0)
CL_A, CL_B = (-4.0, -1.1), (4.0, -1.1)


class SessionTokens(GraphScene):
    """A client that carries what it has seen and written; each replica it visits catches up first"""
    msg_size = 18
    msg_time = 1.0

    def script(self):
        self.title_mob = self.title("Client-centric consistency: session guarantees")
        self.caption("Two replicas of a mailbox, updated eventually. A client uses one, then the other", 4.5)
        self.mail()
        self.caption("Monotonic writes: a client's writes must be applied in the order it made them", 4.5)
        self.clear_all()
        self.monotonic_writes()
        self.caption("Writes follow reads: a write must come after the value it was based on", 4.5)
        self.clear_all()
        self.writes_follow_reads()
        self.caption("All four guarantees hold for one client only; other clients may see different things", 5)
        self.finish_caption()
        self.wait(0.5)

    # ---------- common ----------
    def layout(self, a_state, b_state, a_vec, b_vec):
        self.setup_graph()
        self.vecs = {"A": list(a_vec), "B": list(b_vec)}
        self.content = {"A": a_state, "B": b_state}
        self.st = {}
        mobs = [self.box("A", SA, text="Replica A", width=2.4, height=0.7, size=23),
                self.box("B", SB, text="Replica B", width=2.4, height=0.7, size=23),
                self.box("Cl", CL_A, text="Client", width=1.6, height=0.6, size=22, color=WHITE)]
        for r in "AB":
            self.st[r] = self.state_mob(r)
            mobs.append(self.st[r])
        self.read_set, self.write_set = [0, 0], [0, 0]
        self.tok = self.token_mob()
        mobs.append(self.tok)
        self.play(*[FadeIn(m) for m in mobs])

    def state_mob(self, r, color=GREY_A):
        g = VGroup(self.label(self.content[r], 24, color=color),
                   self.label(f"applied [{self.vecs[r][0]}, {self.vecs[r][1]}]", 20, color=GREY_B))
        return g.arrange(DOWN, buff=0.08).next_to(self.nodes[r], UP, 0.15)

    def set_state(self, r, content=None, vec=None, color=GREY_A):
        if content is not None:
            self.content[r] = content
        if vec is not None:
            self.vecs[r] = list(vec)
        self.play(Transform(self.st[r], self.state_mob(r, color)))

    def token_mob(self):
        g = VGroup(self.label(f"read set  [{self.read_set[0]}, {self.read_set[1]}]", 20, color=RD),
                   self.label(f"write set [{self.write_set[0]}, {self.write_set[1]}]", 20, color=WR))
        return g.arrange(DOWN, aligned_edge=LEFT, buff=0.06).next_to(self.nodes["Cl"], DOWN, 0.15)

    def set_token(self, read=None, write=None):
        if read is not None:
            self.read_set = list(read)
        if write is not None:
            self.write_set = list(write)
        self.play(Transform(self.tok, self.token_mob()))

    def move_client(self, pos):
        self.play(self.nodes["Cl"].animate.move_to([pos[0], pos[1], 0]),
                  self.tok.animate.shift(np.array([pos[0], pos[1], 0]) - self.nodes["Cl"].get_center()), run_time=1.0)

    def ask(self, color, text, r, answer):
        self.send(color, text, "Cl", r)
        self.run()
        self.send(color, answer, r, "Cl")
        self.run()

    def ghost(self, r, text):
        g = self.label(text, 20, color=BADC).next_to(self.nodes[r], DOWN, 0.15)
        if r == "B" and self.nodes["Cl"].get_center()[0] > 0:
            g.next_to(self.nodes[r], LEFT, 0.25)
        return g

    def fetch(self, frm, to, text, after_vec, content):
        self.send(GREY_B, text, to, frm)
        self.run()
        self.send(HPILILAC, text.replace("need", "entries"), frm, to)
        self.run()
        self.set_state(to, content, after_vec, color=OKC)

    # ---------- monotonic reads, read your writes ----------
    def mail(self):
        self.layout("50 messages", "48 messages", MAIL["A"], MAIL["B"])
        self.caption("Replica A has applied 50 entries of A's log; B only 48 so far", 4)
        self.finish_caption()
        self.caption("The client reads its mailbox at A: 50 messages. Its token remembers what it has seen", 4.5)
        self.ask(RD, "read", "A", "50")
        self.set_token(read=vmax([0, 0], MAIL["A"]))
        self.finish_caption()
        self.caption("The client moves on and now reads at B", 3)
        self.move_client(CL_B)
        self.finish_caption()
        g = self.ghost("B", "without token: 48?")
        self.caption("Without a token, B would answer 48: two messages gone. That violates monotonic reads", 5)
        self.play(FadeIn(g))
        self.finish_caption()
        assert not geq(MAIL["B"], self.read_set)
        self.caption("With the token, B sees [50, 0] > [48, 0]: it first fetches the missing entries from A", 4.5)
        self.play(FadeOut(g))
        self.send(RD, ["read", "token [50, 0]"], "Cl", "B")
        self.run()
        self.fetch("A", "B", "need 49-50", MAIL["A"], "50 messages")
        self.send(RD, "50", "B", "Cl")
        self.run()
        self.finish_caption()
        self.caption("Now the client deletes a message at B. B logs it as its own first entry", 4)
        self.send(WR, "delete one", "Cl", "B")
        self.run()
        self.set_state("B", "49 messages", MAIL_AFTER_DELETE_B, color=WR)
        self.set_token(write=[0, 1])
        self.finish_caption()
        self.caption("Back at A, which has not heard of the delete yet", 3)
        self.move_client(CL_A)
        g = self.ghost("A", "without token: 50?")
        self.play(FadeIn(g))
        self.finish_caption()
        self.caption("Without a token: 50 messages, the delete is invisible to the client who made it. Read your writes violated", 6)
        self.finish_caption()
        assert not geq(self.vecs["A"], self.write_set)
        self.caption("With the token: A needs B's entry 1 first, then it answers 49", 4)
        self.play(FadeOut(g))
        self.send(RD, ["read", "write set [0, 1]"], "Cl", "A")
        self.run()
        self.fetch("B", "A", "need B:1", [50, 1], "49 messages")
        self.send(RD, "49", "A", "Cl")
        self.run()
        self.finish_caption()

    # ---------- monotonic writes ----------
    def monotonic_writes(self):
        self.layout("x = 0", "x = 0", [0, 0], [0, 0])
        self.caption("The client writes x = 1 at A, for example a library update", 3.5)
        self.send(WR, "w(x,1)", "Cl", "A")
        self.run()
        self.set_state("A", "x = 1", [1, 0], color=WR)
        self.set_token(write=[1, 0])
        self.finish_caption()
        self.caption("Then, at B, a patch that needs it: x = 2", 3)
        self.move_client(CL_B)
        self.send(WR, "w(x,2)", "Cl", "B")
        self.run()
        self.finish_caption()
        self.caption("Without a token, B applies it at once; the first write arrives later and overwrites it", 5)
        self.set_state("B", "x = 2", [0, 1], color=WR)
        self.send(HPILILAC, "w(x,1)", "A", "B")
        self.run()
        self.set_state("B", "x = 1", [1, 1], color=BADC)
        self.finish_caption()
        self.caption("B ends with x = 1, the older write: monotonic writes violated", 4)
        self.finish_caption()
        self.caption("With the token, B sees write set [1, 0]: it first gets A's write, then applies x = 2", 5)
        self.set_state("B", "x = 0", [0, 0])
        self.send(WR, ["w(x,2)", "write set [1, 0]"], "Cl", "B")
        self.run()
        self.fetch("A", "B", "need A:1", [1, 0], "x = 1")
        self.set_state("B", "x = 2", [1, 1], color=OKC)
        self.finish_caption()

    # ---------- writes follow reads ----------
    def writes_follow_reads(self):
        self.layout("post: –", "post: –", [0, 0], [0, 0])
        self.caption("Someone posts a message at A", 2.5)
        self.set_state("A", "post: P", [1, 0], color=WR)
        self.finish_caption()
        self.caption("The client reads the post at A, then writes a reply at B", 3.5)
        self.ask(RD, "read", "A", "P")
        self.set_token(read=[1, 0])
        self.move_client(CL_B)
        self.send(WR, "reply to P", "Cl", "B")
        self.run()
        self.finish_caption()
        g = self.ghost("B", "without token: reply, no post")
        self.caption("Without a token, B stores the reply without the post it answers: writes follow reads violated", 5.5)
        self.set_state("B", "reply R, no post", [0, 1], color=BADC)
        self.play(FadeIn(g))
        self.finish_caption()
        self.caption("With the token, B sees read set [1, 0]: it gets the post first, then stores the reply", 5)
        self.play(FadeOut(g))
        self.set_state("B", "post: –", [0, 0])
        self.send(WR, ["reply to P", "read set [1, 0]"], "Cl", "B")
        self.run()
        self.fetch("A", "B", "need A:1", [1, 0], "post: P")
        self.set_state("B", "post P, reply R", [1, 1], color=OKC)
        self.finish_caption()


# =====================================================================
# Scene 9: state-based CRDTs: G-counter and PN-counter
# =====================================================================

G_POS = {"A": (-4.2, 1.6), "B": (4.2, 1.6), "C": (0, -0.7)}


class GCounterGossip(GraphScene):
    """Merge by element-wise maximum: any order, any duplicates, the same result"""
    msg_size = 18
    msg_time = 1.3

    def script(self):
        self.title_mob = self.title("A CRDT: the grow-only counter")
        self.caption("Three replicas count likes. Each keeps one entry per replica; the value is the sum", 4.5)
        self.layout()
        self.finish_caption()
        self.caption("Increments happen locally: A counts 3 likes, B 2, C 1. Each changes only its own entry", 5)
        self.st = {r: {s: 0 for s in REPS} for r in REPS}
        for r, k in G_INC.items():
            self.st[r][r] += k
        self.play(*[Transform(self.lbl[r], self.state_mob(r, WR)) for r in REPS])
        self.finish_caption()
        self.caption("Replicas gossip their state. Merge: the maximum of each entry", 4)
        self.gossip(G_STEPS)
        self.finish_caption()
        assert self.st == G_FINAL
        self.caption("A sent its state to B twice: the second merge changes nothing. All replicas show 6", 5)
        self.finish_caption()
        self.compare()
        self.pn()
        self.wait(0.5)

    def layout(self):
        self.setup_graph()
        self.st = {r: {s: 0 for s in REPS} for r in REPS}
        self.lbl = {}
        mobs = []
        for r, p in G_POS.items():
            mobs.append(self.box(r, p, text=f"Replica {r}", width=2.3, height=0.65, size=23))
            self.lbl[r] = self.state_mob(r)
            mobs.append(self.lbl[r])
        self.play(*[FadeIn(m) for m in mobs])

    def state_mob(self, r, color=GREY_A, neg=None):
        d = self.st[r]
        if neg is None:
            t = self.label(f"{vec(d)} = {sum(d.values())}", 24, color=color)
        else:
            n = neg[r]
            t = VGroup(self.label(f"P {vec(d)}", 22, color=color), self.label(f"N {vec(n)}", 22, color=color),
                       self.label(f"= {sum(d.values())} − {sum(n.values())} = {sum(d.values()) - sum(n.values())}",
                                  22, color=color)).arrange(DOWN, aligned_edge=LEFT, buff=0.06)
        side = DOWN if r == "C" else DOWN
        return t.next_to(self.nodes[r], side, 0.15)

    def gossip(self, steps, neg_steps=None):
        for k, (src, dst, sent, after) in enumerate(steps):
            def merged(fl, dst=dst, after=after, k=k):
                self.st[dst] = dict(after[dst])
                if neg_steps:
                    self.neg[dst] = dict(neg_steps[k][3][dst])
                self.play_in_sim(Transform(self.lbl[dst], self.state_mob(dst, OKC, self.neg if neg_steps else None)),
                                 duration=0.4)
            text = vec(sent) if not neg_steps else [f"P {vec(sent)}", f"N {vec(neg_steps[k][2])}"]
            self.send(HPILILAC, text, src, dst, on_arrive=merged)
            self.run()

    def compare(self):
        add, mx = dict(G_INC), dict(G_INC)
        for s, d in GOSSIP:
            add[d] += add[s]
            mx[d] = max(mx[d], mx[s])
        assert add == {"A": 9, "B": 14, "C": 6} and mx == {"A": 3, "B": 3, "C": 3}
        self.caption("Why the vector? Try one plain number per replica, with the same gossip", 4)
        self.clear_all()
        rows = [("", ["A", "B", "C"], GREY_B),
                ("vector, merge = max per entry", ["6", "6", "6"], OKC),
                ("one number, merge = add", [str(add[r]) for r in REPS], BADC),
                ("one number, merge = max", [str(mx[r]) for r in REPS], BADC)]
        tbl = VGroup()
        for k, (name, vals, col) in enumerate(rows):
            y = 1.6 - k * 0.9
            tbl.add(self.label(name, 25, color=col).move_to([0.2, y, 0], aligned_edge=RIGHT))
            for j, v in enumerate(vals):
                tbl.add(self.label(v, 27, color=col).move_to([1.6 + j * 1.6, y, 0]))
        self.play(FadeIn(tbl[:4]), FadeIn(tbl[4:8]))
        self.finish_caption()
        self.caption("Adding counts states twice that were already merged: 9 and 14 instead of 6", 5)
        self.play(FadeIn(tbl[8:12]))
        self.finish_caption()
        self.caption("Taking the maximum loses concurrent increments: 3 instead of 6", 3.5)
        self.play(FadeIn(tbl[12:16]))
        self.finish_caption()
        self.caption("Max per entry is commutative, associative and idempotent: order and duplicates do not matter", 5)
        self.finish_caption()

    def pn(self):
        self.caption("Counting down as well? A second grow-only counter N counts the un-likes", 4.5)
        self.clear_all()
        self.layout()
        self.neg = {r: {s: 0 for s in REPS} for r in REPS}
        self.play(*[Transform(self.lbl[r], self.state_mob(r, GREY_A, self.neg)) for r in REPS])
        self.finish_caption()
        self.caption("A counts 3 likes, B 2; C counts one un-like", 3.5)
        self.st["A"]["A"], self.st["B"]["B"], self.neg["C"]["C"] = 3, 2, 1
        self.play(*[Transform(self.lbl[r], self.state_mob(r, WR, self.neg)) for r in REPS])
        self.finish_caption()
        self.caption("The same gossip merges both vectors entry by entry", 3.5)
        self.gossip(PN_P_STEPS, PN_N_STEPS)
        self.finish_caption()
        assert self.st == PN_P and self.neg == PN_N
        self.caption("Everywhere 5 likes minus 1 un-like: 4. The positive-negative counter", 4)
        self.finish_caption()
