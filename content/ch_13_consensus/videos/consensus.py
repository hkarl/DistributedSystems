"""Consensus videos for ch_13 (besides Raft, see raft.py): FloodSet with a crash, why three nodes
cannot tolerate one traitor (TMR), and the phase-king algorithm for Byzantine agreement.

Scene plan: consensus_scenes.org (scenes 2-4; scenes 1 and 5 were dropped). W sets, views,
preferences and decisions come from the small models below and are asserted.

Render (480p while scenes change; -qh only for the final version):
    manim -ql consensus.py FloodSet TmrIndistinguishable PhaseKing
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/consensus/480p15
"""
from manim import *

from collections import Counter
from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent.parent.parent / "ch_07_mcast_ncs" / "videos"))
sys.path.append(str(Path(__file__).parent.parent.parent / "ch_09_msqQueuing" / "videos"))
sys.path.append(str(Path(__file__).parent.parent.parent / "ch_12_distTransactions" / "videos"))
from spacetime import SpaceTimeScene
from graphscene import *
from transactions import TxScene         # timeline with an end, story(), message headings

ONE, ZERO, LIE, GOOD, WEAK, KING = HPIBLUE, HPIORANGE, HPIRED, HPIGREEN, HPIYELLOW, HPIYELLOW


# =====================================================================
# Models
# =====================================================================

# --- FloodSet, n = 4, f = 1: P1 proposes 0 and crashes in round 1 after sending to P2 only
FS_PROCS = ["P1", "P2", "P3", "P4"]
FS_INIT = {"P1": {0}, "P2": {1}, "P3": {1}, "P4": {1}}
FS_CRASH = ("P1", ["P2"])          # who crashes in round 1, and whom it still reaches
FS_DEFAULT = 0


def floodset(rounds):
    """W per process after each round; crashed process sends only to its list in round 1"""
    W = {p: set(v) for p, v in FS_INIT.items()}
    alive = set(FS_PROCS)
    hist, msgs = [], 0
    for r in range(rounds):
        out = []
        for p in FS_PROCS:
            if p not in alive:
                continue
            dsts = [q for q in FS_PROCS if q != p]
            if r == 0 and p == FS_CRASH[0]:
                dsts = FS_CRASH[1]
            out += [(p, q, set(W[p])) for q in dsts]
        if r == 0:
            alive.discard(FS_CRASH[0])
        msgs += len(out)
        for p, q, w in out:
            if q in alive:
                W[q] |= w
        hist.append({p: set(W[p]) for p in alive})
    return hist, msgs


def decide(w):
    return next(iter(w)) if len(w) == 1 else FS_DEFAULT


FS_HIST, FS_MSGS = floodset(2)
FS_AFTER1 = {p: decide(w) for p, w in FS_HIST[0].items()}
FS_AFTER2 = {p: decide(w) for p, w in FS_HIST[1].items()}
assert FS_HIST[0] == {"P2": {0, 1}, "P3": {1}, "P4": {1}}
assert FS_AFTER1 == {"P2": 0, "P3": 1, "P4": 1}             # one round is not enough
assert all(w == {0, 1} for w in FS_HIST[1].values()) and set(FS_AFTER2.values()) == {0}
assert FS_MSGS == 1 + 3 * 3 + 3 * 3

# --- TMR: three nodes, one traitor (values of figures/byzantine.tex)
TP = ["A", "B", "C"]
TMR = {
    "normal": dict(init={"A": 1, "B": 0, "C": 1}, faulty=None,
                   r1={("A", "B"): 1, ("A", "C"): 1, ("B", "A"): 0, ("B", "C"): 0, ("C", "A"): 1, ("C", "B"): 1}),
    "C faulty": dict(init={"A": 1, "B": 1, "C": 0}, faulty="C",
                     r1={("A", "B"): 1, ("A", "C"): 1, ("B", "A"): 1, ("B", "C"): 1, ("C", "A"): 0, ("C", "B"): 0},
                     lie2={("C", "A"): ("B", 0)}),
    "A faulty": dict(init={"A": None, "B": 0, "C": 0}, faulty="A",
                     r1={("A", "B"): 1, ("A", "C"): 1, ("B", "A"): 0, ("B", "C"): 0, ("C", "A"): 0, ("C", "B"): 0},
                     lie2={("A", "C"): ("B", 1)}),
    "B faulty": dict(init={"A": 1, "B": None, "C": 0}, faulty="B",
                     r1={("A", "B"): 1, ("A", "C"): 1, ("B", "A"): 1, ("B", "C"): 0, ("C", "A"): 0, ("C", "B"): 0}),
}


def tmr_round2(case):
    c = TMR[case]
    r2 = {}
    for s in TP:
        for d in TP:
            if s != d:
                o = next(x for x in TP if x not in (s, d))
                r2[(s, d)] = (o, c["r1"][(o, s)])          # honest: pass on what o said
    r2.update(c.get("lie2", {}))
    return r2


def tmr_lies(case):
    """Messages of the faulty node that differ from what an honest node would send"""
    c = TMR[case]
    f = c["faulty"]
    out = set(c.get("lie2", {}))
    if f == "B":                                          # B has no value: it tells A 1 and C 0
        out |= {("B", "A"), ("B", "C")}
    if f == "A":
        out |= {("A", "B"), ("A", "C")}
    if f == "C":
        out |= {("C", "A"), ("C", "B")}
    return out


def tmr_view(case, p):
    c, r2 = TMR[case], tmr_round2(case)
    others = [q for q in TP if q != p]
    return (c["init"][p],) + tuple(c["r1"][(q, p)] for q in others) + tuple(r2[(q, p)] for q in others)


assert tmr_view("C faulty", "A") == tmr_view("B faulty", "A")
assert tmr_view("A faulty", "C") == tmr_view("B faulty", "C")
assert tmr_round2("normal")[("A", "B")] == ("C", 1)

# --- Phase king, n = 5, f = 1 (example slide, then the traitor as the first king)
PK_N, PK_F = 5, 1
PK_THRESH = PK_N / 2 + PK_F                         # a majority must be larger than 3.5 to be kept


def phase_king(votes, traitor, lies, king_lies):
    """votes: honest node -> value. lies[k][i]: traitor's value to i in phase ka; king_lies[k][i]:
    what a traitor king tells i. King of round k is node k + 1. Returns the rows of the table."""
    pref = {i: {i: v} for i, v in votes.items()}
    rows = []
    for k in range(PK_F + 1):
        king = k + 1
        maj, mult = {}, {}
        for i in votes:
            vec = {j: (lies[k][i] if j == traitor else pref[j][j]) for j in range(1, PK_N + 1)}
            cnt = Counter(vec.values())
            m = max(cnt.values())
            maj[i], mult[i] = max(v for v in cnt if cnt[v] == m), m          # ties: the largest value
            pref[i] = vec
        rows.append(dict(phase=f"{k + 1}a", vec={i: dict(pref[i]) for i in votes}, maj=dict(maj),
                         mult=dict(mult)))
        said = {i: (king_lies[k][i] if king == traitor else maj[king]) for i in votes}
        for i in votes:
            pref[i][i] = maj[i] if mult[i] > PK_THRESH else said[i]
        rows.append(dict(phase=f"{k + 1}b", king=king, said=said, vec={i: dict(pref[i]) for i in votes}))
    return rows, {i: pref[i][i] for i in votes}


def vecstr(v):
    return "".join(str(v[j]) for j in range(1, PK_N + 1))


# run 1: the slide's table (the slide's "?" for node 4 in 1a must be 3: multiplicity 3, row 1b 73372)
PK1 = dict(votes={1: 7, 3: 3, 4: 3, 5: 2}, traitor=2,
           lies=[{1: 7, 3: 2, 4: 3, 5: 2}, {1: 2, 3: 5, 4: 3, 5: 3}],
           king_lies=[None, {1: 1, 3: 2, 4: 3, 5: 4}])
PK1_ROWS, PK1_DEC = phase_king(**PK1)
assert [vecstr(PK1_ROWS[0]["vec"][i]) for i in (1, 3, 4, 5)] == ["77332", "72332", "73332", "72332"]
assert PK1_ROWS[0]["maj"] == {1: 7, 3: 3, 4: 3, 5: 3} and PK1_ROWS[0]["mult"] == {1: 2, 3: 2, 4: 3, 5: 2}
assert [vecstr(PK1_ROWS[1]["vec"][i]) for i in (1, 3, 4, 5)] == ["77332", "72732", "73372", "72337"]
assert [vecstr(PK1_ROWS[2]["vec"][i]) for i in (1, 3, 4, 5)] == ["72777", "75777", "73777", "73777"]
assert set(PK1_ROWS[2]["mult"].values()) == {4} and PK1_DEC == {1: 7, 3: 7, 4: 7, 5: 7}

# run 2: same votes, but node 1 is the traitor and the king of round 1
PK2 = dict(votes={2: 7, 3: 3, 4: 3, 5: 2}, traitor=1,
           lies=[{2: 2, 3: 7, 4: 2, 5: 7}, {2: 2, 3: 7, 4: 7, 5: 7}],
           king_lies=[{2: 7, 3: 3, 4: 2, 5: 3}, None])
PK2_ROWS, PK2_DEC = phase_king(**PK2)
assert all(m <= PK_THRESH for m in PK2_ROWS[0]["mult"].values())
assert len({PK2_ROWS[1]["vec"][i][i] for i in PK2["votes"]}) > 1          # after round 1: no agreement
assert len(set(PK2_DEC.values())) == 1                                     # the honest king 2 fixes it
PK2_VALUE = PK2_DEC[2]


# =====================================================================
# Scene 2: FloodSet
# =====================================================================

class FloodSet(TxScene):
    """n = 4, f = 1: P1 crashes while sending in round 1; round 2 is clean"""
    procs = FS_PROCS
    step = 1.15
    top = 1.75

    def script(self):
        self.title_mob = self.title("FloodSet: f + 1 rounds for f crashes")
        self.W = {p: set(v) for p, v in FS_INIT.items()}
        self.alive = set(FS_PROCS)
        self.caption("Four processes, at most one crash (f = 1). Each keeps a set W of the values it has seen", 5.5)
        self.setup_tx(t_max=3.0)
        self.lines(animate=True)
        self.play(*[a for p in FS_PROCS for a in self.wpanel(p)], run_time=0.5)
        self.finish_caption()
        self.caption("Rounds are synchronous: in each round, everybody sends its W to all others", 4.5)
        self.finish_caption()
        self.story(self.round(0, 0.0), [
            (0.5, "Round 1: P1 proposes 0, but crashes while sending. Only P2 gets its 0", 5.5),
            (None, "After round 1, P2 has 0 and 1; P3 and P4 have only 1", 4)])
        assert {p: self.W[p] for p in self.alive} == FS_HIST[0]
        self.what_if()
        self.story(self.round(1, 1.6), [
            (None, "Round 2 has no crash: P2 passes on the 0. Now all survivors have both values", 5)])
        assert {p: self.W[p] for p in self.alive} == FS_HIST[1]
        assert self.count == FS_MSGS
        self.caption(f"Two values in W: all decide the default {FS_DEFAULT}. The same decision everywhere", 4.5)
        self.play(*[a for p in sorted(self.alive) for a in self.wpanel(p, f"decides {FS_AFTER2[p]}")], run_time=0.5)
        self.finish_caption()
        self.caption("With f crashes, f + 1 rounds contain at least one round without a crash. "
                     "After it, all W are equal", 6)
        self.finish_caption()
        self.wait(0.5)

    def wtext(self, p):
        return "W = {" + ", ".join(str(v) for v in sorted(self.W[p])) + "}"

    def wpanel(self, p, extra=None):
        color = ZERO if 0 in self.W[p] else ONE
        return self.set_panel(p, [self.wtext(p)] + ([extra] if extra else []), size=self.state_size, color=color)

    def round(self, r, t0):
        acts = [(t0, lambda: self.head(f"round {r + 1}: send W to all", t0 + 0.5, GREY_A))]
        for p in FS_PROCS:
            if p not in self.alive:
                continue
            dsts = FS_CRASH[1] if (r == 0 and p == FS_CRASH[0]) else [q for q in FS_PROCS if q != p]
            for q in dsts:
                acts.append((t0, lambda p=p, q=q: self.flood(p, q)))
        if r == 0:
            acts.append((t0 + 0.12, lambda: self.die(FS_CRASH[0])))
        return acts

    def flood(self, p, q):
        w = set(self.W[p])
        self.msg(p, q, "", ZERO if 0 in w else ONE, travel=1.0, on_arrive=lambda fl: self.got(q, w))

    def got(self, q, w):
        if q not in self.alive or w <= self.W[q]:
            return
        self.W[q] |= w
        self.play_in_sim(*self.wpanel(q), duration=0.3)

    def die(self, p):
        self.alive.discard(p)
        self.crash(p)

    def what_if(self):
        self.caption("Suppose they decided now: P2 sees two values and takes the default 0, P3 and P4 take 1", 6)
        notes = [self.label(f"would decide {FS_AFTER1[p]}", 19, color=ONE if FS_AFTER1[p] else ZERO)
                 .next_to(self.panels[p], DOWN, 0.08, aligned_edge=LEFT) for p in ("P2", "P3", "P4")]
        self.play(*[FadeIn(n) for n in notes])
        self.finish_caption()
        self.caption("No agreement: one round is not enough, because the crash cut P1's round short", 4.5)
        self.finish_caption()
        self.play(*[FadeOut(n) for n in notes])


# =====================================================================
# Scene 3: three nodes, one traitor
# =====================================================================

class TmrIndistinguishable(GraphScene):
    """Four runs on a triangle; A and C cannot tell two of them apart"""
    node_radius = 0.42
    POS = {"A": (-5.3, -1.35), "B": (-3.3, 1.75), "C": (-1.3, -1.35)}

    def script(self):
        self.setup_graph()
        self.title_mob = self.title("Three nodes cannot outvote one traitor")
        for n, pos in self.POS.items():
            self.node(n, pos, size=26)
        self.caption("Three nodes, at most one traitor. Majority voting, two against one, looks like enough", 5)
        self.play(*[FadeIn(m) for m in self.nodes.values()])
        self.finish_caption()
        self.caption("Round 1: each tells the others its value. Round 2: each passes on what it heard", 5)
        self.finish_caption()
        self.notes = VGroup()
        self.case("normal", "No traitor: A has 1, B has 0, C has 1", None)
        self.case("C faulty", "C is the traitor. A and B start with 1, C claims 0 and lies about B",
                  "C faulty: A and B honest, both 1: must decide 1", GOOD)
        self.case("A faulty", "A is the traitor. B and C start with 0; A sends 1 and lies about B",
                  "A faulty: B and C honest, both 0: must decide 0", ZERO)
        self.case("B faulty", "B is the traitor. A starts with 1, C with 0; B tells A 1 and C 0",
                  "B faulty: A has 1, C has 0: must agree", WHITE)
        self.compare("A", "C faulty", "B faulty", 1)
        self.compare("C", "A faulty", "B faulty", 0)
        self.conclusion()
        self.wait(0.5)

    # --- drawing -------------------------------------------------------------------------
    def arrow(self, s, d):
        a, b = self.path(self.nodes[s], self.nodes[d])
        u = (b - a) / np.linalg.norm(b - a)
        n = np.array([-u[1], u[0], 0])                  # left of the direction of travel
        off = n * 0.13
        ar = Arrow(a + off, b + off, buff=0.05, stroke_width=3, color=GREY_B, max_tip_length_to_length_ratio=0.08)
        return ar, (a + b) / 2 + n * 0.42

    def value_box(self, n, v, faulty):
        text = "traitor" if faulty else f"value {v}"
        side = DOWN if n != "B" else UP
        return self.label(text, 20, color=LIE if faulty else WHITE).next_to(self.nodes[n], side, 0.15)

    def case(self, name, intro, note, color=WHITE):
        c = TMR[name]
        r2 = tmr_round2(name)
        lies = tmr_lies(name)
        self.caption(intro, 5.5)
        vals = VGroup(*[self.value_box(n, c["init"][n], c["faulty"] == n) for n in TP])
        anims = [FadeIn(vals)]
        if c["faulty"]:
            anims.append(self.nodes[c["faulty"]][0].animate.set_stroke(LIE))
        self.play(*anims)
        arrows, labels1, labels2 = VGroup(), VGroup(), VGroup()
        for s in TP:
            for d in TP:
                if s == d:
                    continue
                ar, at = self.arrow(s, d)
                arrows.add(ar)
                lie1 = (s, d) in lies and (s, d) not in c.get("lie2", {})
                labels1.add(self.label(str(c["r1"][(s, d)]), 22, color=LIE if lie1 else WHITE).move_to(at))
                about, v = r2[(s, d)]
                labels2.add(self.label(f"{about}: {v}", 20, color=LIE if (s, d) in c.get("lie2", {}) else WHITE)
                            .move_to(at))
        self.play(*[GrowArrow(a) for a in arrows], *[FadeIn(l) for l in labels1], run_time=1.0)
        self.finish_caption()
        self.caption("Round 2: what each heard from the third node, as \"C: 1\" for \"C told me 1\"", 4.5)
        self.play(ReplacementTransform(labels1, labels2), run_time=0.8)
        self.finish_caption()
        if note:
            t = self.label(note, 20, color=color)
            if len(self.notes):
                t.next_to(self.notes, DOWN, 0.22, aligned_edge=LEFT)
            else:
                t.move_to([0.4, 1.6, 0], aligned_edge=LEFT)
            self.notes.add(t)
            self.caption("Validity: if all honest nodes start with the same value, they must decide it"
                         if name != "B faulty" else "Agreement: A and C must decide the same", 4.5)
            self.play(FadeIn(t))
            self.finish_caption()
        self.play(FadeOut(arrows), FadeOut(labels2), FadeOut(vals),
                  *[self.nodes[n][0].animate.set_stroke(GREY_B) for n in TP], run_time=0.5)

    def compare(self, who, case1, case2, value):
        others = [q for q in TP if q != who]
        v1, v2 = tmr_view(case1, who), tmr_view(case2, who)
        assert v1 == v2

        def rows(view):
            own, a1, b1, a2, b2 = view
            return ([f"own value {own}", f"{others[0]} says {a1}", f"{others[1]} says {b1}",
                     f"{others[0]}: \"{a2[0]} said {a2[1]}\"", f"{others[1]}: \"{b2[0]} said {b2[1]}\""])
        size = 21
        left = VGroup(*[self.label(r, size, color=GREY_A) for r in rows(v1)]).arrange(DOWN, aligned_edge=LEFT, buff=0.2)
        right = VGroup(*[self.label(r, size, color=GREY_A) for r in rows(v2)]).arrange(DOWN, aligned_edge=LEFT,
                                                                                         buff=0.2)
        left.next_to([0, 0, 0], LEFT, 0.7).shift(UP * 0.3)
        right.next_to([0, 0, 0], RIGHT, 0.7).shift(UP * 0.3)
        eq = VGroup(*[self.label("=", size, color=HPIYELLOW).move_to([0, r.get_y(), 0]) for r in left])
        h1 = self.label(f"{who} in \"{case1}\"", 24, color=WHITE).next_to(left, UP, 0.35)
        h2 = self.label(f"{who} in \"{case2}\"", 24, color=WHITE).next_to(right, UP, 0.35)
        col = GOOD if value == 1 else ZERO
        d1 = self.label(f"in \"{case1}\": must decide {value} (validity)", 21, color=col)
        d2 = self.label(f"so in \"{case2}\" it decides {value} too", 21, color=col)
        VGroup(d1, d2).arrange(DOWN, buff=0.15).next_to(VGroup(left, right), DOWN, 0.4)
        self.caption(f"What {who} sees in \"{case1}\" and in \"{case2}\": exactly the same", 4.5)
        keep = [self.title_mob]
        self.play(*[FadeOut(m) for m in self.mobjects if m not in keep], run_time=0.5)
        self.play(FadeIn(h1), FadeIn(h2), FadeIn(left), FadeIn(right), FadeIn(eq))
        self.finish_caption()
        self.caption(f"In \"{case1}\" validity forces {who} to decide {value}. {who} cannot tell the runs apart, "
                     f"so it decides {value} in \"{case2}\" too", 6.5)
        self.play(FadeIn(d1), FadeIn(d2))
        self.finish_caption()

    def conclusion(self):
        self.play(*[FadeOut(m) for m in self.mobjects if m is not self.title_mob], run_time=0.5)
        rows = VGroup(self.label("in \"B faulty\":", 26, color=WHITE),
                      self.label("A decides 1", 26, color=GOOD),
                      self.label("C decides 0", 26, color=ZERO),
                      self.label("agreement violated", 26, color=LIE)).arrange(DOWN, buff=0.3)
        rows.shift(UP * 0.4)
        self.caption("So in \"B faulty\" A decides 1 and C decides 0, two honest nodes disagree", 5)
        self.play(FadeIn(rows))
        self.finish_caption()
        self.caption("More rounds do not help. With f traitors, n = 3f nodes are not enough: we need n > 3f", 5.5)
        self.finish_caption()


# =====================================================================
# Scene 4: phase king
# =====================================================================

class PhaseKing(GraphScene):
    """The slide example (king 1 honest), then the traitor as the first king"""
    XS = {1: -3.4, 2: -1.45, 3: 0.5, 4: 2.45, 5: 4.4}
    Y_NODE, Y_VEC, Y_MAJ, Y_KING = 2.05, 1.05, 0.25, -0.75
    CELL = 0.34

    def script(self):
        self.setup_graph()
        self.title_mob = self.title("Byzantine agreement with a king (n = 5, f = 1)")
        self.caption("Five nodes, at most one traitor. f + 1 = 2 rounds, each with two phases", 5)
        self.finish_caption()
        self.run_example(PK1, PK1_ROWS, PK1_DEC, first=True)
        self.caption("Second run: same votes, but now node 1 is the traitor, and it is the king of round 1", 5.5)
        self.play(*[FadeOut(m) for m in self.mobjects if m is not self.title_mob], run_time=0.6)
        self.finish_caption()
        self.run_example(PK2, PK2_ROWS, PK2_DEC, first=False)
        self.caption("f + 1 rounds, so at least one king is honest. After its round all honest nodes agree, "
                     "and stay so", 6)
        self.finish_caption()
        self.wait(0.5)

    # --- layout -----------------------------------------------------------------------------
    def setup_run(self, cfg):
        self.traitor = cfg["traitor"]
        self.honest = sorted(cfg["votes"])
        self.cells, self.vals = {}, {}
        mobs = []
        for i, x in self.XS.items():
            col = LIE if i == self.traitor else GREY_B
            mobs.append(self.node(str(i), (x, self.Y_NODE), r=0.32, color=col, size=22))
            if i == self.traitor:
                mobs.append(self.label("traitor", 18, color=LIE).move_to([x, self.Y_VEC, 0]))
                continue
            for j in range(1, PK_N + 1):
                c = Rectangle(width=self.CELL, height=0.42, color=GREY_D, stroke_width=2)
                c.move_to([x + (j - 3) * self.CELL, self.Y_VEC, 0])
                self.cells[(i, j)] = c
                mobs.append(c)
            v = self.digit(cfg["votes"][i], WHITE).move_to(self.cells[(i, i)])
            self.cells[(i, i)].set_stroke(WHITE)
            self.vals[(i, i)] = v
            mobs.append(v)
        lab = [self.label(t, 18, color=GREY_A).move_to([-6.6, y, 0], aligned_edge=LEFT)
               for t, y in (("preferences", self.Y_VEC), ("majority", self.Y_MAJ), ("king says", self.Y_KING))]
        rule = self.label(f"keep own majority only if it occurs more than n/2 + f = {PK_THRESH} times", 18,
                          color=GREY_A).move_to([0.3, -1.45, 0])
        self.extra = VGroup()
        self.play(*[FadeIn(m) for m in mobs + lab + [rule]])

    def digit(self, v, color):
        return self.label(str(v), 20, color=color)

    def phase_tag(self, text):
        t = self.label(text, 22, color=HPIYELLOW).move_to([5.4, 2.95, 0])
        if getattr(self, "tag", None) is None:
            self.tag = t
            self.play(FadeIn(t), run_time=0.3)
        else:
            self.play(Transform(self.tag, t), run_time=0.3)

    # --- phases -------------------------------------------------------------------------------
    def tidy(self):
        """Remove the king, majorities and the king's values of the last phase b"""
        if getattr(self, "leftover", None):
            king, col = self.restore
            self.play(*[FadeOut(m) for m in self.leftover], self.nodes[str(king)][0].animate.set_stroke(col),
                      run_time=0.4)
            self.leftover = None

    def phase_a(self, row):
        self.tidy()
        moves, fades = [], []
        for i in self.honest:
            for j in range(1, PK_N + 1):
                if j == i:
                    continue
                v = row["vec"][i][j]
                lie = j == self.traitor
                src = self.nodes[str(j)].get_center() if lie else self.vals[(j, j)].get_center()
                d = self.digit(v, LIE if lie else WHITE).move_to(src)
                old = self.vals.get((i, j))
                if old is not None:
                    fades.append(FadeOut(old))
                self.vals[(i, j)] = d
                moves.append(d.animate.move_to(self.cells[(i, j)]))
        if fades:
            self.play(*fades, run_time=0.2)
        self.play(*moves, run_time=1.6)
        maj = VGroup()
        for i in self.honest:
            m, k = row["maj"][i], row["mult"][i]
            strong = k > PK_THRESH
            maj.add(self.label(f"{m} ×{k}", 21, color=GOOD if strong else WEAK).move_to([self.XS[i], self.Y_MAJ, 0]))
        self.maj = maj
        self.play(FadeIn(maj))

    def phase_b(self, row):
        king = row["king"]
        crown = self.label("king", 18, color=KING).next_to(self.nodes[str(king)], UP, 0.08)
        self.play(FadeIn(crown), self.nodes[str(king)][0].animate.set_stroke(KING if king != self.traitor else LIE))
        says = []
        for i in self.honest:
            v = row["said"][i]
            src = self.nodes[str(king)].get_center()
            d = self.digit(v, LIE if king == self.traitor else KING).move_to(src)
            says.append((d, d.animate.move_to([self.XS[i], self.Y_KING, 0])))
        self.play(*[a for _, a in says], run_time=1.2)
        upd = []
        for i in self.honest:
            new = row["vec"][i][i]
            old = self.vals[(i, i)]
            nd = self.digit(new, WHITE).move_to(self.cells[(i, i)])
            upd += [FadeOut(old), FadeIn(nd)]
            self.vals[(i, i)] = nd
        self.play(*upd, *[Indicate(self.cells[(i, i)], color=HPIYELLOW) for i in self.honest], run_time=0.8)
        self.wait(0.3)
        self.leftover = [crown, self.maj, *[d for d, _ in says]]
        self.restore = (king, LIE if king == self.traitor else GREY_B)

    def run_example(self, cfg, rows, dec, first):
        self.setup_run(cfg)
        if first:
            self.caption("Node 2 is the traitor. The others vote 7, 3, 3 and 2. "
                         "Each keeps a vector of preferences, its own in white", 6)
            self.finish_caption()
        r1a, r1b, r2a, r2b = rows
        self.phase_tag("round 1a")
        self.caption("Phase a: everybody sends its preference to all. The traitor sends what it likes (red)", 5.5)
        self.phase_a(r1a)
        self.finish_caption()
        weak = all(m <= PK_THRESH for m in r1a["mult"].values())
        assert weak
        self.caption(f"Each counts the most frequent value. Nobody has it more than {PK_THRESH} times: "
                     "no strong majority", 5.5)
        self.finish_caption()
        self.phase_tag("round 1b")
        if r1b["king"] != cfg["traitor"]:
            self.caption(f"Phase b: node {r1b['king']} is king. It sends its majority, "
                         f"{r1b['said'][self.honest[0]]}. Without a strong majority, everybody takes it", 6)
        else:
            self.caption("Phase b: the traitor is king and tells each node something else. "
                         "With no strong majority, they take it", 6)
        self.phase_b(r1b)
        self.finish_caption()
        own = {i: r1b["vec"][i][i] for i in self.honest}
        if len(set(own.values())) == 1:
            self.caption(f"After round 1, all honest nodes prefer {own[self.honest[0]]}", 4)
        else:
            self.caption("After round 1 the honest nodes disagree: " + ", ".join(str(own[i]) for i in self.honest), 4.5)
        self.finish_caption()
        self.phase_tag("round 2a")
        self.caption("Round 2, phase a: again everybody sends its preference to all", 4)
        self.phase_a(r2a)
        self.finish_caption()
        strong = [i for i in self.honest if r2a["mult"][i] > PK_THRESH]
        if strong:
            assert strong == self.honest
            self.caption(f"Now the four honest nodes all say {r2a['maj'][self.honest[0]]}: "
                         f"{r2a['mult'][self.honest[0]]} times, more than {PK_THRESH}. A strong majority", 5.5)
        else:
            self.caption("Still no strong majority anywhere", 3.5)
        self.finish_caption()
        self.phase_tag("round 2b")
        if r2b["king"] == cfg["traitor"]:
            self.caption("Phase b: the traitor is king and tells each node something else. "
                         "Nobody listens: the majority was strong", 6)
        else:
            self.caption(f"Phase b: node {r2b['king']} is king and honest. It sends {r2b['said'][self.honest[0]]}, "
                         "and everybody takes it", 5.5)
        self.phase_b(r2b)
        self.finish_caption()
        value = next(iter(set(dec.values())))
        assert set(dec.values()) == {value}
        self.tidy()
        res = self.label(f"all honest nodes decide {value}", 24, color=GOOD).move_to([0.5, -2.15, 0])
        self.caption(f"Decision: {value} at every honest node", 3.5)
        self.play(FadeIn(res))
        self.finish_caption()
