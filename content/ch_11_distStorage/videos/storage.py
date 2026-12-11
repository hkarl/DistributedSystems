"""Consistency-model videos for ch_11: linearizable but not strict, which order each model
asks for (the slides' five MSCs), and the outputs a sequentially consistent print program
can produce.

Scene plan: storage_scenes.org (scenes 1-3). Writes orange, reads blue, a violation red,
an order that works green. Every verdict, order and count shown comes from the models below
(brute force over all orders) and is asserted.

Render (480p while scenes change; -qh only for the final version):
    manim -ql storage.py LinearizableNotStrict SequentialOrders PrintInterleavings
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/storage/480p15
"""
from manim import *

from collections import Counter
from itertools import permutations
from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent.parent.parent / "ch_07_mcast_ncs" / "videos"))
from spacetime import *

WR, RD, OKC, BADC = HPIORANGE, HPIBLUE, HPIGREEN, HPIRED


# =====================================================================
# Models
# =====================================================================

def legal(seq, init=None):
    """each read returns the value of the last write before it"""
    cur = init
    for op in seq:
        if op[1] == "w":
            cur = op[2]
        elif op[2] != cur:
            return False
    return True


def respects(seq, before):
    pos = {id(o): i for i, o in enumerate(seq)}
    return all(pos[id(a)] < pos[id(b)] for a, b in before if id(a) in pos and id(b) in pos)


def po_pairs(ops):
    """program order: (a, b) for operations of the same process, a first"""
    return [(a, b) for i, a in enumerate(ops) for b in ops[i + 1:] if a[0] == b[0]]


def causal_pairs(ops):
    """program order plus writes-into (a read after the write it returns), transitive"""
    byid = {id(o): o for o in ops}
    rel = {(id(a), id(b)) for a, b in po_pairs(ops)}
    writes = {o[2]: o for o in ops if o[1] == "w"}
    rel |= {(id(writes[o[2]]), id(o)) for o in ops if o[1] == "r"}
    changed = True
    while changed:
        changed = False
        for a, b in list(rel):
            for c, d in list(rel):
                if b == c and (a, d) not in rel:
                    rel.add((a, d))
                    changed = True
    return [(byid[a], byid[b]) for a, b in rel]


def exists_order(ops, before, init=None):
    for perm in permutations(ops):
        if legal(perm, init) and respects(perm, before):
            return perm
    return None


def verdicts(ops):
    """sequential: one order for all; causal / FIFO: one order per process (all writes plus
    its own reads) that keeps causal order / each writer's own order"""
    procs = sorted({o[0] for o in ops})
    res = {"sequential": exists_order(ops, po_pairs(ops)) is not None}
    for model, rel in (("causal", causal_pairs(ops)), ("FIFO", po_pairs(ops))):
        res[model] = all(exists_order([o for o in ops if o[1] == "w" or o[0] == p], rel) is not None
                         for p in procs)
    return res


def mk(*ops):
    return [tuple(o) for o in ops]


# the five MSCs of the slides (figures/consistency_mscs.tex, pages 4-8): (proc, kind, value, level)
FIGS = [
    ("Sequentially consistent",
     mk(("A", "w", 42, 0), ("B", "w", 17, 1), ("C", "r", 17, 2), ("D", "r", 17, 3), ("C", "r", 42, 4), ("D", "r", 42, 4))),
    ("Not sequentially consistent",
     mk(("A", "w", 42, 0), ("B", "w", 17, 1), ("C", "r", 17, 2), ("D", "r", 42, 3), ("C", "r", 42, 4), ("D", "r", 17, 4))),
    ("Causally consistent",
     mk(("A", "w", 42, 0), ("B", "r", 42, 1), ("C", "r", 42, 1), ("D", "r", 42, 1), ("B", "w", 17, 2),
        ("A", "w", 99, 3), ("C", "r", 17, 4), ("D", "r", 99, 4), ("C", "r", 99, 5), ("D", "r", 17, 5))),
    ("Not causally consistent",
     mk(("A", "w", 42, 0), ("B", "r", 42, 1), ("B", "w", 17, 2), ("C", "r", 17, 3), ("D", "r", 42, 3),
        ("C", "r", 42, 4), ("D", "r", 17, 4))),
    ("FIFO consistent",
     mk(("A", "w", 42, 0), ("B", "r", 42, 1), ("B", "w", 17, 2), ("B", "w", 99, 3), ("C", "r", 17, 4),
        ("D", "r", 42, 4), ("C", "r", 42, 5), ("D", "r", 17, 5), ("C", "r", 99, 6), ("D", "r", 99, 6))),
]
FIG_VERDICTS = [verdicts([o[:3] for o in ops]) for _, ops in FIGS]
assert [tuple(v[m] for m in ("sequential", "causal", "FIFO")) for v in FIG_VERDICTS] == [
    (True, True, True), (False, True, True), (False, True, True), (False, False, True), (False, False, True)]


def linearizable(ops, init=0):
    """ops: (name, kind, value, inv, res); an order that is legal and respects real time"""
    for perm in permutations(ops):
        if any(b[4] < a[3] for i, a in enumerate(perm) for b in perm[i + 1:]):
            continue
        if legal([(o[0], o[1], o[2]) for o in perm], init):
            return [o[0] for o in perm]
    return None


# scene 1, part 1: the slide's figure (page 10)
LIN_W, LIN_R = ("W", "w", 1, 0.0, 10.0), ("R", "r", 0, 4.0, 6.0)
LIN_COMMIT = 2.0
assert linearizable([LIN_W, LIN_R]) == ["R", "W"]
assert LIN_R[3] > LIN_COMMIT          # read starts after the commit: strict would need 1
# part 2: Primary answers at once, the update to the Replica is slow; C2 reads after the ack
LIN2_W, LIN2_R = ("W", "w", 1, 0.0, 4.0), ("R", "r", 0, 6.0, 8.0)
assert linearizable([LIN2_W, LIN2_R]) is None
assert exists_order([("C1", "w", 1), ("C2", "r", 0)], [], init=0) is not None   # sequential: R first


# scene 3: print program (slide "Sequential consistency, example 2")
PROGS = {"A": ("x", "yz"), "B": ("y", "xz"), "C": ("z", "xy")}


def interleavings(progs):
    if all(not p for p in progs):
        yield []
        return
    for i, p in enumerate(progs):
        if p:
            rest = list(progs)
            rest[i] = p[1:]
            for t in interleavings(rest):
                yield [p[0]] + t


def run_interleaving(order):
    """order: list of (proc, 'w'|'p'); returns outputs per process"""
    mem, out = {"x": 0, "y": 0, "z": 0}, {}
    for proc, kind in order:
        var, prints = PROGS[proc]
        if kind == "w":
            mem[var] = 1
        else:
            out[proc] = "".join(str(mem[v]) for v in prints)
    return out


ALL_RUNS = [run_interleaving(t) for t in interleavings([[(p, "w"), (p, "p")] for p in "ABC"])]
OUTPUTS = Counter(o["A"] + o["B"] + o["C"] for o in ALL_RUNS)
assert len(ALL_RUNS) == 90 and len(OUTPUTS) == 19
assert all("11" in (s[0:2], s[2:4], s[4:6]) for s in OUTPUTS)      # the last print sees all writes
assert "000000" not in OUTPUTS
SHOWN_RUNS = [
    [("A", "w"), ("A", "p"), ("B", "w"), ("B", "p"), ("C", "w"), ("C", "p")],
    [("A", "w"), ("B", "w"), ("C", "w"), ("A", "p"), ("B", "p"), ("C", "p")],
    [("B", "w"), ("C", "w"), ("C", "p"), ("A", "w"), ("A", "p"), ("B", "p")],
]
SHOWN_OUT = [run_interleaving(r) for r in SHOWN_RUNS]
assert [o["A"] + o["B"] + o["C"] for o in SHOWN_OUT] == ["001011", "111111", "111101"]


def yes_no(scene, ok, size=19):
    return scene.label("yes" if ok else "no", size, color=OKC if ok else BADC)


# =====================================================================
# Scene 1: linearizable, but not strictly consistent
# =====================================================================

class LinearizableNotStrict(SpaceTimeScene):
    """Overlapping operations may be ordered either way; a read after the write's end may not"""
    procs = ["C1", "Primary", "Replica", "C2"]
    top, step = 2.2, 1.35
    left, right = -4.4, 3.5
    speed = 0.72
    panel_x = 3.9
    line_label = 26
    msg_size = 17
    tag_size = 17

    def script(self):
        self.title_mob = self.title("Linearizable, but not strictly consistent")
        self.caption("A client writes x = 1 at the primary; another client reads x at a replica", 4.5)
        self.lines(animate=True)
        self.finish_caption()
        self.part_one()
        self.caption("Now a slightly different run", 2.5)
        self.clear_diagram(keep=[self.title_mob])
        self.lines()
        self.finish_caption()
        self.part_two()
        self.wait(0.5)

    def interval(self, name, t0, t1, text, color):
        x0, x1 = self.msc.x(t0), self.msc.x(t1)
        y = self.y(name)
        bar = Rectangle(width=x1 - x0, height=0.26, stroke_color=color, stroke_width=2,
                        fill_color=color, fill_opacity=0.25).move_to([(x0 + x1) / 2, y, 0])
        t = self.label(text, 18, color=color).next_to(bar, DOWN if name == "C2" else UP, 0.06)
        return VGroup(bar, t)

    def verdict(self, rows):
        g = VGroup()
        for name, ok in rows:
            g.add(VGroup(self.label(name, 24, color=WHITE), yes_no(self, ok, 24)).arrange(RIGHT, buff=0.25))
        return g.arrange(DOWN, aligned_edge=LEFT, buff=0.22).move_to([4.0, 0.2, 0], aligned_edge=LEFT)

    def part_one(self):
        W, R = LIN_W, LIN_R
        acts = []
        acts.append((0.0, lambda: self.send("C1", "Primary", "w(x,1)", 2.0, color=WR, tag="w(x,1)")))
        acts.append((LIN_COMMIT, lambda: self.play_in_sim(
            FadeIn(self.event("Primary", "send", color=WR, text="x = 1", size=14)), duration=0.3)))
        acts.append((4.0, lambda: self.send("C2", "Replica", "r(x)", 1.0, color=RD, tag="r(x)")))
        acts.append((5.0, lambda: self.send("Replica", "C2", "0", 1.0, color=RD, tag="x = 0")))
        acts.append((6.0, lambda: self.send("Primary", "Replica", "w(x,1)", 2.0, color=WR, tag="update")))
        acts.append((8.0, lambda: self.send("Primary", "C1", "ack", 2.0, color=WR, tag="ack")))
        self.caption("The primary stores x = 1 at once; the replica gets the update only later", 4.5)
        self.timeline(acts)
        self.finish_caption()
        wbar = self.interval("C1", W[3], W[4], "w(x,1): from request to ack", WR)
        rbar = self.interval("C2", R[3], R[4], "r(x) returns 0", RD)
        self.caption("Each operation takes time: from its request to its answer", 3.5)
        self.play(FadeIn(wbar), FadeIn(rbar))
        self.finish_caption()
        commit_x = self.msc.x(LIN_COMMIT)
        ys = [self.y(n) for n in self.procs]
        cline = DashedLine([commit_x, max(ys) + 0.4, 0], [commit_x, min(ys) - 0.4, 0], color=BADC, dash_length=0.08)
        ctext = self.label("x = 1 stored", 14, color=BADC).next_to(cline, UP, 0.05)
        self.caption("Strict consistency: every read after the store at t = 2 must return 1", 4)
        self.play(Create(cline), FadeIn(ctext))
        self.finish_caption()
        self.caption("The read starts at t = 4 and returns 0: not strictly consistent", 4)
        v1 = self.verdict([("strict", False)])
        self.play(FadeIn(v1))
        self.finish_caption()
        order = linearizable([W, R])
        self.caption("Linearizability: is there one order that respects real time? The two operations overlap", 5)
        self.play(Indicate(wbar[0], color=WR), Indicate(rbar[0], color=RD))
        self.finish_caption()
        assert order == ["R", "W"]
        pr = Dot([self.msc.x(4.6), self.y("C2"), 0], radius=0.09, color=WHITE).set_z_index(4)
        pw = Dot([self.msc.x(7.0), self.y("C1"), 0], radius=0.09, color=WHITE).set_z_index(4)
        n1 = self.label("1st", 17).next_to(pr, UP + LEFT, 0.04)
        n2 = self.label("2nd", 17).next_to(pw, DOWN + RIGHT, 0.04)
        self.caption("So they may take effect in either order: first the read (returns 0), then the write", 5)
        self.play(FadeIn(pr), FadeIn(n1))
        self.play(FadeIn(pw), FadeIn(n2))
        self.finish_caption()
        v2 = self.verdict([("strict", False), ("linearizable", True)])
        self.caption("Linearizable, although not strict", 3)
        self.play(ReplacementTransform(v1, v2))
        self.finish_caption()

    def part_two(self):
        W, R = LIN2_W, LIN2_R
        acts = [
            (0.0, lambda: self.send("C1", "Primary", "w(x,1)", 2.0, color=WR, tag="w(x,1)")),
            (2.0, lambda: self.send("Primary", "C1", "ack", 2.0, color=WR, tag="ack")),
            (2.0, lambda: self.send("Primary", "Replica", "w(x,1)", 8.0, color=WR, tag="update (slow)", tag_at=0.75)),
            (6.0, lambda: self.send("C2", "Replica", "r(x)", 1.0, color=RD, tag="r(x)")),
            (7.0, lambda: self.send("Replica", "C2", "0", 1.0, color=RD, tag="x = 0")),
        ]
        self.caption("The primary acknowledges at once; the update to the replica is slow", 4)
        self.timeline(acts)
        self.finish_caption()
        wbar = self.interval("C1", W[3], W[4], "w(x,1)", WR)
        rbar = self.interval("C2", R[3], R[4], "r(x) returns 0", RD)
        self.caption("Now the write has ended before the read begins", 3.5)
        self.play(FadeIn(wbar), FadeIn(rbar))
        self.finish_caption()
        assert linearizable([W, R]) is None
        xe = self.msc.x(W[4])
        end = DashedLine([xe, self.y("C1"), 0], [xe, self.y("C2") + 0.45, 0], color=BADC, dash_length=0.08)
        gap = Arrow([xe, self.y("C2") + 0.45, 0], [self.msc.x(R[3]), self.y("C2") + 0.45, 0],
                    buff=0, color=BADC, stroke_width=3, tip_length=0.15)
        self.caption("Real time forces the order write, then read; the read would have to return 1", 4.5)
        self.play(Create(end))
        self.play(GrowArrow(gap))
        self.finish_caption()
        v = self.verdict([("linearizable", False), ("sequential", True)])
        self.caption("Not linearizable. Sequentially consistent, though: placing C2's read before C1's write is allowed", 6)
        self.play(FadeIn(v))
        self.finish_caption()


# =====================================================================
# Scene 2: which order does each model ask for?
# =====================================================================

SO_ROWS = ["A", "B", "C", "D"]
SO_Y = {"A": 1.75, "B": 0.7, "C": -0.35, "D": -1.4}
SO_X0, SO_DX = -5.2, 1.15
SO_VIEW_X = 3.0


class SequentialOrders(Captions, Scene):
    """The slides' five MSCs, checked against sequential, causal and FIFO consistency"""

    def label(self, text, size=20, color=WHITE):
        return Text(text, font=HPI_Font, font_size=size * 5, color=color).scale(0.2)

    def construct(self):
        self.caption_end = 0.0
        title = self.label("Sequential, causal, FIFO: which order must exist?", 26).to_corner(UL, buff=0.3)
        self.add(title)
        self.caption("Four processes share X. A and B write, C and D read, time runs to the right", 4.5)
        self.lines = VGroup()
        for p in SO_ROWS:
            self.lines.add(VGroup(self.label(p, 22).move_to([SO_X0 - 0.6, SO_Y[p], 0]),
                                  Line([SO_X0 - 0.3, SO_Y[p], 0], [SO_X0 + 6.6 * SO_DX, SO_Y[p], 0],
                                       color=GREY_C, stroke_width=1.5)))
        self.play(FadeIn(self.lines))
        heads = VGroup(*[self.label(m, 23, color=GREY_A).move_to([x, -2.3, 0], aligned_edge=LEFT)
                         for m, x in (("sequential", -5.6), ("causal", -2.6), ("FIFO", 0.0))])
        self.heads = heads
        self.play(FadeIn(heads))
        self.finish_caption()
        texts = [self.fig_seq, self.fig_notseq, self.fig_causal, self.fig_notcausal, self.fig_fifo]
        self.shown = VGroup()
        for k, ((name, ops), v) in enumerate(zip(FIGS, FIG_VERDICTS)):
            self.show_fig(name, ops)
            texts[k](ops)
            self.mark(v)
            self.finish_caption()
        self.caption("The weaker the model, the more orders it allows, and the less the replicas must agree", 5)
        self.play(FadeOut(self.shown), FadeOut(self.lines), FadeOut(self.heads))
        table = VGroup(VGroup(self.label("slide example", 22, color=GREY_A),
                              *[self.label(m, 22, color=GREY_A) for m in ("sequential", "causal", "FIFO")]))
        for (name, _), v in zip(FIGS, FIG_VERDICTS):
            table.add(VGroup(self.label(name, 22), *[yes_no(self, v[m], 22) for m in ("sequential", "causal", "FIFO")]))
        for row in table:
            for c, x in zip(row, (-5.2, 0.2, 2.6, 4.6)):
                c.move_to([x, 0, 0], aligned_edge=LEFT)
        table.arrange(DOWN, aligned_edge=LEFT, buff=0.32).move_to([0, 0.3, 0])
        rule = Line(table[0].get_corner(DL) + DOWN * 0.12, [table[0].get_right()[0], table[0].get_bottom()[1] - 0.12, 0],
                    color=GREY_C, stroke_width=1.5)
        self.play(FadeIn(table[0]), Create(rule))
        self.play(LaggedStart(*[FadeIn(r) for r in table[1:]], lag_ratio=0.3), run_time=2)
        self.finish_caption()
        self.wait(0.5)

    # ---------- drawing ----------
    def op_box(self, op):
        p, kind, val, lvl = op
        txt = f"w(X,{val})" if kind == "w" else f"r(X): {val}"
        col = WR if kind == "w" else RD
        t = self.label(txt, 18)
        box = SurroundingRectangle(t, buff=0.07, corner_radius=0.05, color=col, stroke_width=2,
                                   fill_color=HPIBLACK, fill_opacity=1)
        return VGroup(box, t).move_to([SO_X0 + 0.35 + lvl * SO_DX, SO_Y[p], 0])

    def show_fig(self, name, ops):
        if len(self.shown):
            self.play(FadeOut(self.shown), run_time=0.5)
        self.boxes = {}
        g = VGroup()
        name_t = self.label(f"Slide example: {name}", 23, color=GREY_A).move_to([-1.2, 2.75, 0])
        for op in ops:
            b = self.op_box(op)
            self.boxes[op[:3]] = b
            g.add(b)
        self.shown = VGroup(name_t, g)
        self.views = VGroup()
        self.shown.add(self.views)
        self.play(FadeIn(name_t), LaggedStart(*[FadeIn(b) for b in g], lag_ratio=0.12), run_time=1.6)
        self.verdict_mobs = VGroup()
        self.shown.add(self.verdict_mobs)

    def view(self, proc, order, color=GREY_A):
        """what proc's reads say about the order of the writes, at the right of its line"""
        t = self.label(f"{proc} sees: " + " → ".join(str(v) for v in order), 22, color=color)
        t.move_to([SO_VIEW_X, SO_Y[proc], 0], aligned_edge=LEFT)
        self.views.add(t)
        return t

    def causal_arrow(self, a, b, text):
        ba, bb = self.boxes[a], self.boxes[b]
        arr = CurvedArrow(ba.get_top() + UP * 0.02, bb.get_top() + UP * 0.02, angle=-0.9, color=HPIYELLOW,
                          stroke_width=3, tip_length=0.15)
        t = self.label(text, 17, color=HPIYELLOW).next_to(arr, UP, 0.04)
        g = VGroup(arr, t)
        self.shown.add(g)
        return g

    def mark(self, v):
        anims = []
        for k, m in enumerate(("sequential", "causal", "FIFO")):
            yn = yes_no(self, v[m], 23).next_to(self.heads[k], RIGHT, 0.3)
            self.verdict_mobs.add(yn)
            anims.append(FadeIn(yn))
        self.play(LaggedStart(*anims, lag_ratio=0.3))

    # ---------- the five figures ----------
    def fig_seq(self, ops):
        self.caption("C reads 17, then 42. D reads 17, then 42", 3.5)
        self.play(FadeIn(self.view("C", [17, 42])), FadeIn(self.view("D", [17, 42])))
        self.finish_caption()
        self.caption("One order fits everybody: w(X,17), then w(X,42). Sequentially consistent, so also causal and FIFO", 6)

    def fig_notseq(self, ops):
        self.caption("Now C sees 17 before 42, but D sees 42 before 17", 3.5)
        self.play(FadeIn(self.view("C", [17, 42])), FadeIn(self.view("D", [42, 17], color=BADC)))
        self.finish_caption()
        self.caption("No single order fits both: not sequentially consistent", 3.5)
        self.finish_caption()
        self.caption("But the two writes are concurrent: nobody read one before doing the other", 4)
        self.finish_caption()
        self.caption("Causal consistency lets C and D disagree on concurrent writes", 3.5)

    def fig_causal(self, ops):
        arr = self.causal_arrow(("A", "w", 42), ("B", "w", 17), "B read 42 first")
        self.caption("B read 42 before writing 17: w(X,42) may cause w(X,17), so everybody must see 42 first", 5.5)
        self.play(Create(arr[0]), FadeIn(arr[1]))
        self.finish_caption()
        self.caption("C sees 17 before 99, D sees 99 before 17. Those two writes are concurrent", 4.5)
        self.play(FadeIn(self.view("C", [42, 17, 99])), FadeIn(self.view("D", [42, 99, 17])))
        self.finish_caption()
        self.caption("Causally consistent; not sequentially consistent, since C and D disagree", 4.5)

    def fig_notcausal(self, ops):
        arr = self.causal_arrow(("A", "w", 42), ("B", "w", 17), "B read 42 first")
        self.caption("Again B read 42 before writing 17", 3)
        self.play(Create(arr[0]), FadeIn(arr[1]))
        self.finish_caption()
        self.caption("C sees 17 before 42: the effect before its possible cause. Not causally consistent", 5)
        self.play(FadeIn(self.view("C", [17, 42], color=BADC)), FadeIn(self.view("D", [42, 17])))
        self.finish_caption()
        self.caption("FIFO only keeps each writer's own order; 42 and 17 come from different writers. FIFO consistent", 5.5)

    def fig_fifo(self, ops):
        self.caption("B writes 17, then 99. Everybody must see them in this order", 4)
        self.play(FadeIn(self.view("C", [17, 42, 99])), FadeIn(self.view("D", [42, 17, 99])))
        self.finish_caption()
        self.caption("C and D both see 17 before 99: FIFO consistent. Not causal: C sees 17 before 42, which B had read", 6)


# =====================================================================
# Scene 3: outputs of a sequentially consistent print program
# =====================================================================

class PrintInterleavings(Captions, Scene):
    """Any interleaving is allowed; outputs no interleaving produces are not"""

    def label(self, text, size=20, color=WHITE, mono=False):
        return Text(text, font="Menlo" if mono else HPI_Font, font_size=size * 5, color=color).scale(0.2)

    def construct(self):
        self.caption_end = 0.0
        title = self.label("Sequential consistency: which outputs are possible?", 26).to_corner(UL, buff=0.3)
        self.add(title)
        self.caption("Three processes on a sequentially consistent store; x, y, z start at 0", 4)
        self.code = {}
        progs = VGroup()
        for p, (var, prints) in PROGS.items():
            w = self.label(f"{var} = 1", 21, mono=True)
            pr = self.label(f"print({prints[0]}, {prints[1]})", 21, mono=True)
            body = VGroup(w, pr).arrange(DOWN, aligned_edge=LEFT, buff=0.1)
            head = self.label(f"Process {p}", 21, color=GREY_A)
            box = VGroup(head, body).arrange(DOWN, aligned_edge=LEFT, buff=0.12)
            frame = SurroundingRectangle(box, buff=0.15, color=GREY_D, corner_radius=0.08)
            self.code[p] = {"w": w, "p": pr}
            progs.add(VGroup(frame, box))
        progs.arrange(DOWN, buff=0.25).move_to([-5.3, -0.1, 0])
        self.play(FadeIn(progs))
        self.finish_caption()
        self.caption("Sequential consistency: the result is as if all six statements ran in one order", 4.5)
        self.finish_caption()
        self.caption("keeping each process's own order. Any such interleaving is allowed", 4)
        self.finish_caption()
        results = VGroup()
        for k, (order, out) in enumerate(zip(SHOWN_RUNS, SHOWN_OUT)):
            res = self.one_run(order, out, k)
            results.add(res)
        self.caption("How many interleavings are there? 6 statements, 2 per process in fixed order: 90", 5)
        self.play(FadeOut(self.seq_area))
        self.finish_caption()
        self.caption(f"They produce {len(OUTPUTS)} different outputs", 3)
        outs = sorted(OUTPUTS)
        grid = VGroup(*[VGroup(*[self.label(s[i:i + 2], 20, mono=True) for i in (0, 2, 4)]).arrange(RIGHT, buff=0.14)
                        for s in outs])
        grid.arrange_in_grid(rows=4, buff=(0.5, 0.25)).move_to([1.3, 0.7, 0])
        hdr = self.label("each entry: output of A, of B, of C", 17, color=GREY_B).next_to(grid, UP, 0.3)
        self.play(FadeOut(results), FadeOut(self.out_hdr), FadeIn(hdr), LaggedStart(*[FadeIn(g) for g in grid], lag_ratio=0.05), run_time=2)
        self.finish_caption()
        imp = self.label("00 00 00", 24, color=BADC, mono=True)
        strike = Line(imp.get_left() + LEFT * 0.1, imp.get_right() + RIGHT * 0.1, color=BADC, stroke_width=4)
        imp_g = VGroup(imp, strike, self.label("impossible", 18, color=BADC).next_to(imp, RIGHT, 0.4)).move_to([1.3, -1.55, 0])
        self.caption("Not possible, for example: 00 00 00", 3)
        self.play(FadeIn(imp_g))
        self.finish_caption()
        self.caption("Whatever the order, the last statement is a print, and by then all three writes have happened", 5.5)
        self.finish_caption()
        pairs = [g[i // 2] for g, s in zip(grid, outs) for i in (0, 2, 4) if s[i:i + 2] == "11"]
        self.caption("So in every possible output at least one process prints 1 1", 4)
        self.play(*[p.animate.set_color(OKC) for p in pairs], run_time=1.2)
        self.finish_caption()
        self.wait(0.5)

    def one_run(self, order, out, k):
        """the statements move into one sequence; memory and the outputs update"""
        if k == 0:
            self.seq_area = VGroup()
            self.mem_vals = {}
            mem = VGroup()
            for v in "xyz":
                t = self.label(f"{v} = 0", 22, mono=True)
                self.mem_vals[v] = t
                mem.add(t)
            mem.arrange(RIGHT, buff=0.45).move_to([0.0, 2.45, 0])
            mlabel = self.label("memory:", 19, color=GREY_B).next_to(mem, LEFT, 0.25)
            self.seq_area.add(mem, mlabel)
            self.play(FadeIn(mem), FadeIn(mlabel))
        else:
            self.play(*[Transform(self.mem_vals[v], self.label(f"{v} = 0", 22, mono=True).move_to(self.mem_vals[v]))
                        for v in "xyz"], FadeOut(self.seq_items), run_time=0.5)
        if k == 0:
            self.caption("One interleaving: A runs, then B, then C", 3.5)
        elif k == 1:
            self.caption("Another one: all writes first, then all prints", 3.5)
        else:
            self.caption("And one more: B writes, C runs, then A, then B prints", 3.5)
        mem = {"x": 0, "y": 0, "z": 0}
        items = VGroup()
        for j, (p, kind) in enumerate(order):
            src = self.code[p][kind]
            var, prints = PROGS[p]
            if kind == "w":
                txt = f"{p}: {var} = 1"
                mem[var] = 1
            else:
                txt = f"{p}: print → {mem[prints[0]]}{mem[prints[1]]}"
            item = self.label(txt, 20, mono=True, color=WR if kind == "w" else RD)
            item.move_to([-2.0, 1.7 - j * 0.5, 0], aligned_edge=LEFT)
            items.add(item)
            anims = [TransformFromCopy(src, item)]
            if kind == "w":
                anims.append(Transform(self.mem_vals[var], self.label(f"{var} = 1", 22, mono=True, color=WR)
                                       .move_to(self.mem_vals[var])))
            self.play(*anims, run_time=0.45)
        self.seq_items = items
        self.seq_area.add(items)
        o = out
        res = self.label(f"A: {o['A']}  B: {o['B']}  C: {o['C']}", 21, mono=True)
        res.move_to([4.6, 1.2 - k * 0.65, 0])
        if k == 0:
            self.out_hdr = self.label("outputs", 19, color=GREY_B).next_to(res, UP, 0.35)
            self.play(FadeIn(self.out_hdr))
        self.play(FadeIn(res))
        self.finish_caption()
        return res
