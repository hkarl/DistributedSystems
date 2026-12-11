"""Logical time videos for ch_07: Lamport clocks (with the rubberband), vector clocks (with
the cone of the past), CBCAST delivery (node view and space-time diagram).

Scene plan: mcast_scenes.org (scenes 4, 5, 6). The execution of scenes 4 and 5 is the one of
the slides' figure (logicalTime.pdf, page 6); the CBCAST run starts as cbcast_example.pdf.
Rules as on the slides: clock / VC incremented at every event, receive = max then +1; CBCAST
counts multicasts only and merges vt into VT on delivery. All values come from the models
below and are asserted.

Render (480p while scenes change; -qh only for the final version):
    manim -ql clocks.py LamportClocks VectorClocks CbcastDelivery CbcastDeliveryMSC
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/clocks/480p15
"""
from manim import *

from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent))
from spacetime import *

PROCS = ["A", "B", "C"]


# =====================================================================
# Model: Lamport and vector clocks of an execution
# =====================================================================

# (message, sender, receiver, send time, receive time) in sim seconds
EXEC = [("m1", "A", "B", 0.5, 1.6), ("m2", "C", "B", 1.3, 3.0), ("m3", "B", "C", 2.2, 3.6),
        ("m4", "B", "A", 4.4, 6.8), ("m5", "C", "A", 4.8, 5.9)]


def clocks(execution, procs=PROCS):
    """Events in time order: (time, proc, kind, msg, L, VC, L before, VC before, carried L, carried VC)"""
    raw = sorted([(ts, s, "send", m) for m, s, d, ts, tr in execution]
                 + [(tr, d, "recv", m) for m, s, d, ts, tr in execution])
    L = {p: 0 for p in procs}
    V = {p: [0] * len(procs) for p in procs}
    carried, out = {}, []
    for t, p, k, m in raw:
        i = procs.index(p)
        l0, v0 = L[p], tuple(V[p])
        if k == "send":
            L[p] += 1
            V[p][i] += 1
            carried[m] = (L[p], tuple(V[p]))
            cl, cv = None, None
        else:
            cl, cv = carried[m]
            L[p] = max(L[p], cl) + 1
            V[p] = [max(a, b) for a, b in zip(V[p], cv)]
            V[p][i] += 1
        out.append(dict(t=t, p=p, k=k, m=m, L=L[p], V=tuple(V[p]), L0=l0, V0=v0, cL=cl, cV=cv))
    return out


def vc_le(a, b):
    return all(x <= y for x, y in zip(a, b))


def vc_lt(a, b):
    return vc_le(a, b) and a != b


def concurrent(a, b):
    return not vc_le(a, b) and not vc_le(b, a)


def vec(v):
    return "[" + ",".join(str(x) for x in v) + "]"


EVENTS = clocks(EXEC)
BY_KEY = {(e["k"], e["m"]): e for e in EVENTS}
assert [(e["p"], e["k"], e["m"], e["L"]) for e in EVENTS] == [
    ("A", "send", "m1", 1), ("C", "send", "m2", 1), ("B", "recv", "m1", 2), ("B", "send", "m3", 3),
    ("B", "recv", "m2", 4), ("C", "recv", "m3", 4), ("B", "send", "m4", 5), ("C", "send", "m5", 5),
    ("A", "recv", "m5", 6), ("A", "recv", "m4", 7)], EVENTS
assert [e["V"] for e in EVENTS] == [(1, 0, 0), (0, 0, 1), (1, 1, 0), (1, 2, 0), (1, 3, 1), (1, 2, 2),
                                    (1, 4, 1), (1, 2, 3), (2, 2, 3), (3, 4, 3)], [e["V"] for e in EVENTS]

# label of each event: side of its dot (arrows leave free space there)
SIDE = {("send", "m1"): UP, ("send", "m2"): DOWN, ("recv", "m1"): DOWN + LEFT * 0.6,
        ("send", "m3"): UP + RIGHT * 0.4, ("recv", "m2"): UP + RIGHT * 0.5, ("recv", "m3"): DOWN,
        ("send", "m4"): DOWN + RIGHT * 0.3, ("send", "m5"): DOWN, ("recv", "m5"): UP, ("recv", "m4"): UP}


class ClockScene(SpaceTimeScene):
    """The execution EXEC on three lines; subclasses say what an event shows"""
    speed = 1.05
    panel_x = 2.55
    mode = "lamport"

    def ev_text(self, e):
        return f"({e['L']},{e['p']})" if self.mode == "lamport" else vec(e["V"])

    def carry(self, e):
        return str(e["L"]) if self.mode == "lamport" else vec(e["V"])

    def state(self, p, e=None):
        if e is None:
            return [f"clock = 0" if self.mode == "lamport" else "VC = [0,0,0]"]
        return [f"clock = {e['L']}" if self.mode == "lamport" else f"VC = {vec(e['V'])}"]

    def explain(self, e):
        """Panel rows that show how a receive event computes its value"""
        p = e["p"]
        if self.mode == "lamport":
            return [f"clock = max({e['L0']}, {e['cL']}) + 1 = {e['L']}"]
        m = [max(a, b) for a, b in zip(e["V0"], e["cV"])]
        return [f"max({vec(e['V0'])}, {vec(e['cV'])})", f"= {vec(m)}, +1 at {p}", f"VC = {vec(e['V'])}"]

    def do_event(self, e, explain=False, run_time=0.6):
        key = (e["k"], e["m"])
        g = self.event(e["p"], "send" if e["k"] == "send" else "recv", text=self.ev_text(e), side=SIDE[key],
                       key=key, color=MSG)
        rows = self.explain(e) if (explain and e["k"] == "recv") else self.state(e["p"], e)
        if explain:
            self.play(FadeIn(g), *self.set_panel(e["p"], rows), run_time=run_time)
        else:       # routine event: in sim time, messages keep moving
            self.play_in_sim(FadeIn(g), *self.set_panel(e["p"], rows), duration=run_time)
        return g

    def init_panels(self):
        self.play(*[a for p in PROCS for a in self.set_panel(p, self.state(p))], run_time=0.6)

    def execute(self, hooks):
        """Plays EXEC; hooks: (kind, msg) -> callable(event) run right after that event"""
        self.recs, self.tags = {}, {}
        if not self.panels:
            self.init_panels()

        def on_recv(fl):
            e = BY_KEY[("recv", fl.payload)]
            pass    # message absorbed in sim time
            explain = hooks.get(("explain", fl.payload), False)
            self.do_event(e, explain=explain)
            h = hooks.get(("recv", fl.payload))
            if h:
                h(e)
            elif explain:
                self.wait(1.5)
            if explain:
                self.play(*self.set_panel(e["p"], self.state(e["p"], e)), run_time=0.4)

        def sender(m, s, d, travel):
            def f():
                e = BY_KEY[("send", m)]
                self.do_event(e)
                fl = self.send(s, d, f"{m}: {self.carry(e)}", travel, on_arrive=on_recv, payload=m,
                               tag=m, tag_at=TAG_AT.get(m, 0.5), tag_side=TAG_SIDE.get(m, 1))
                self.recs[m] = fl.msc
                self.tags[m] = fl.tag
                h = hooks.get(("send", m))
                if h:
                    h(e)
            return f

        self.timeline([(ts, sender(m, s, d, tr - ts)) for m, s, d, ts, tr in EXEC])

    def highlight_chain(self, keys, msgs, color=HPIYELLOW, scale=1.4):
        """color None: back to normal"""
        arrows = [self.recs[m]["arrow"] for m in msgs]
        return self.paint(keys, color, scale) + [a.animate.set_color(color or MSG) for a in arrows]


TAG_SIDE = {"m1": 1, "m2": -1, "m3": 1, "m4": -1, "m5": 1}
TAG_AT = {"m4": 0.3, "m5": 0.35}


# =====================================================================
# Scene 4: Lamport clocks
# =====================================================================

class LamportClocks(ClockScene):
    """Lamport's rules on the slides' example; e → e' gives L(e) < L(e'), not conversely;
    ties by process index; rubberband: logical time as a possible real-time order"""
    mode = "lamport"

    def script(self):
        self.title("Lamport clocks", 26)
        self.caption("Three processes A, B, C. Time runs to the right; dots are events, arrows are messages", 5.5)
        self.lines(PROCS, animate=True)
        self.caption("Each process has a counter, clock, starting at 0. Every event gets a logical time from it", 5.5)
        self.init_panels()
        self.finish_caption()

        def first_send(e):
            assert e["L"] == 1
            self.caption("A sends m1: it increments clock to 1 and attaches 1 to the message. "
                         "The event's logical time: (1, A)", 6.5)
            self.finish_caption()

        def first_recv(e):
            assert (e["L0"], e["cL"], e["L"]) == (0, 1, 2), e
            self.caption("B receives m1, which carries 1: clock = max(own clock 0, 1) + 1 = 2", 5.5)
            self.finish_caption()

        def late_recv(e):
            assert (e["L0"], e["cL"], e["L"]) == (3, 1, 4), e
            self.caption("m2 carries only 1, B is at 3 already: max(3, 1) + 1 = 4. A clock never goes back", 6)
            self.finish_caption()

        def m3_recv(e):
            self.caption("The same two rules for all other events", 3)

        self.execute({("send", "m1"): first_send, ("recv", "m1"): first_recv, ("explain", "m1"): True,
                      ("recv", "m2"): late_recv, ("explain", "m2"): True, ("recv", "m3"): m3_recv})
        self.finish_caption()

        # happened-before chain
        chain = [("send", "m1"), ("recv", "m1"), ("send", "m3"), ("recv", "m3")]
        ls = [BY_KEY[k]["L"] for k in chain]
        assert ls == [1, 2, 3, 4] and all(vc_lt(BY_KEY[a]["V"], BY_KEY[b]["V"]) for a, b in zip(chain, chain[1:]))
        self.caption("Happened-before: A sends m1 → B receives it → B sends m3 → C receives m3", 5)
        self.play(*self.highlight_chain(chain, ["m1", "m3"]), run_time=1)
        self.caption("Along this chain the logical times grow: 1 < 2 < 3 < 4. So e → e' implies L(e) < L(e')", 6)
        self.finish_caption()
        self.play(*self.highlight_chain(chain, ["m1", "m3"], color=None, scale=1), run_time=0.5)

        # the converse fails
        a, b = BY_KEY[("send", "m2")], BY_KEY[("recv", "m1")]
        assert a["L"] < b["L"] and concurrent(a["V"], b["V"])
        boxes = VGroup(*[SurroundingRectangle(self.events[k]["label"], color=HPIORANGE, buff=0.05)
                         for k in [("send", "m2"), ("recv", "m1")]])
        self.caption("But C's send of m2, (1, C), and B's receive of m1, (2, B): 1 < 2", 4.5)
        self.play(Create(boxes))
        self.caption("No chain of messages leads from one to the other: they are concurrent. "
                     "L(e) < L(e') does not imply e → e'", 7)
        self.finish_caption()
        self.play(FadeOut(boxes))
        c, d = BY_KEY[("recv", "m2")], BY_KEY[("recv", "m3")]
        assert c["L"] == d["L"] == 4 and concurrent(c["V"], d["V"])
        boxes = VGroup(*[SurroundingRectangle(self.events[k]["label"], color=HPIORANGE, buff=0.05)
                         for k in [("recv", "m2"), ("recv", "m3")]])
        self.caption("(4, B) and (4, C) are concurrent, too. Equal clocks: the process index breaks the tie, "
                     "(4, B) before (4, C)", 7)
        self.play(Create(boxes))
        self.finish_caption()
        self.play(FadeOut(boxes))
        self.rubberband()
        self.wait(1)

    def rubberband(self):
        msc = self.msc
        dx = 1.0
        newx = lambda e: msc.x0 + 0.35 + (e["L"] - 1) * dx
        assert newx(EVENTS[-1]) < self.right
        # own arrows in place of the MSC's, so they can move
        arrows = {}
        for m, s, d, ts, tr in EXEC:
            old = self.recs[m]["arrow"]
            new = Arrow(self.ev_point(("send", m)), self.ev_point(("recv", m)), buff=0.08, color=MSG, stroke_width=3,
                        tip_length=0.12, max_tip_length_to_length_ratio=0.5, max_stroke_width_to_length_ratio=100)
            self.remove(old)
            self.add(new)
            arrows[m] = new
        axis = VGroup()
        top = max(msc.y.values()) + 0.55
        for L in range(1, 8):
            x = msc.x0 + 0.35 + (L - 1) * dx
            axis.add(self.label(str(L), 15, color=GREY_B).move_to([x, top, 0]))
            axis.add(DashedLine([x, top - 0.2, 0], [x, min(msc.y.values()) - 0.3, 0], dash_length=0.06,
                                stroke_width=1, color=GREY_D).set_z_index(-1))
        self.caption("Rubberband: stretch and squeeze time on each line until every event sits at its logical time", 6.5)
        self.play(FadeOut(VGroup(*self.tags.values())), FadeOut(msc.cursor), FadeIn(axis), run_time=0.8)
        anims = []
        for e in EVENTS:
            key = (e["k"], e["m"])
            g = VGroup(self.events[key]["dot"], self.events[key]["label"])
            anims.append(g.animate.shift(RIGHT * (newx(e) - self.events[key]["x"])))
        for m, s, d, ts, tr in EXEC:
            a = BY_KEY[("send", m)]
            b = BY_KEY[("recv", m)]
            assert b["L"] > a["L"]
            p0 = np.array([newx(a), self.y(s), 0])
            p1 = np.array([newx(b), self.y(d), 0])
            anims.append(Transform(arrows[m], Arrow(p0, p1, buff=0.08, color=MSG, stroke_width=3, tip_length=0.12,
                                                    max_tip_length_to_length_ratio=0.5,
                                                    max_stroke_width_to_length_ratio=100)))
        self.play(*anims, run_time=3)
        self.caption("Every message still goes forward in time, and each process sees its own events in the same order", 6.5)
        self.caption("Nobody in the system can tell this run from the original: logical time is a possible real-time order", 6.5)
        self.finish_caption()


# =====================================================================
# Scene 5: vector clocks
# =====================================================================

class VectorClocks(ClockScene):
    """Same run with vector clocks; the cone of the past; comparing vectors decides
    happened-before and concurrency"""
    mode = "vector"
    event_size = 14

    def script(self):
        self.title("Vector clocks", 26)
        self.lines(PROCS, animate=True)
        self.caption("The same run as with Lamport clocks. Now each process keeps a vector VC: one counter per process, "
                     "[A, B, C]", 7)
        self.init_panels()
        self.finish_caption()

        def first_send(e):
            assert e["V"] == (1, 0, 0)
            self.caption("Send or local event: increment the own entry. A sends m1 with [1,0,0]", 5)
            self.finish_caption()

        def first_recv(e):
            assert e["V"] == (1, 1, 0)
            self.caption("Receive: maximum per entry of own VC and the message's vector, then increment the own entry", 6.5)
            self.finish_caption()

        def m2_recv(e):
            assert (e["V0"], e["cV"], e["V"]) == ((1, 2, 0), (0, 0, 1), (1, 3, 1)), e
            self.caption("m2 brings C's entry: max([1,2,0], [0,0,1]) = [1,2,1], plus one for B: [1,3,1]", 6)
            self.finish_caption()

        def m3_recv(e):
            self.caption("The same rules for all other events", 3)

        self.execute({("send", "m1"): first_send, ("recv", "m1"): first_recv, ("explain", "m1"): True,
                      ("recv", "m2"): m2_recv, ("explain", "m2"): True, ("recv", "m3"): m3_recv})
        self.finish_caption()
        self.cone()
        self.compare()
        self.caption("e → e' exactly when VC(e) < VC(e'). The price: n numbers on every message instead of one", 6)
        self.finish_caption()
        self.wait(1)

    def cone(self):
        e = BY_KEY[("send", "m5")]
        past = [x for x in EVENTS if vc_le(x["V"], e["V"])]
        counts = [sum(1 for x in past if x["p"] == p) for p in PROCS]
        assert counts == list(e["V"]) == [1, 2, 3], counts
        keys = [(x["k"], x["m"]) for x in past]
        msgs = [m for m, s, d, ts, tr in EXEC if ("recv", m) in keys]
        assert msgs == ["m1", "m3"], msgs
        ring = SurroundingRectangle(self.events[("send", "m5")]["label"], color=HPIYELLOW, buff=0.05)
        self.caption("Take C's send of m5, [1,2,3]. Its past: every event from which a chain of arrows leads to it", 6)
        self.play(Create(ring))
        self.play(*self.highlight_chain(keys, msgs, color=HPITEAL), run_time=1.2)
        rows = {p: f"{n} event{'s' if n > 1 else ''} in the past" for p, n in zip(PROCS, counts)}
        self.caption("Count the past events per process: 1 on A, 2 on B, 3 on C. That is the vector [1,2,3]", 6)
        for p in PROCS:
            self.play(*self.set_panel(p, [rows[p]], color=HPITEAL), run_time=0.5)
        self.finish_caption()
        self.play(FadeOut(ring), *self.highlight_chain(keys, msgs, color=None, scale=1), run_time=0.6)
        final = {p: [x for x in EVENTS if x["p"] == p][-1] for p in PROCS}
        self.play(*[a for p in PROCS for a in self.set_panel(p, self.state(p, final[p]))], run_time=0.5)

    def cmp_box(self, a, b, verdict):
        rows = self.cmp_rows(a, b, verdict)
        g = VGroup(*[self.label(r, 16, color=HPIORANGE) for r in rows]).arrange(DOWN, aligned_edge=LEFT, buff=0.08)
        return g.move_to([self.panel_x, self.y("C") - 0.95, 0], aligned_edge=UL)

    def cmp_rows(self, a, b, verdict):
        c = [f"{x} {'<' if x < y else '>' if x > y else '='} {y}" for x, y in zip(a, b)]
        return [f"{vec(a)} vs {vec(b)}", "  ".join(c), verdict]

    def compare(self):
        a, b = BY_KEY[("recv", "m2")], BY_KEY[("recv", "m3")]
        assert concurrent(a["V"], b["V"])
        boxes = VGroup(*[SurroundingRectangle(self.events[k]["label"], color=HPIORANGE, buff=0.05)
                         for k in [("recv", "m2"), ("recv", "m3")]])
        self.caption("Compare B's receive of m2 and C's receive of m3: [1,3,1] and [1,2,2]", 5)
        self.play(Create(boxes))
        panel = self.cmp_box(a["V"], b["V"], "neither ≤ the other: concurrent")
        self.play(FadeIn(panel))
        self.caption("Entry B: 3 > 2. Entry C: 1 < 2. Neither vector is ≤ the other: the events are concurrent", 6)
        self.finish_caption()
        self.play(FadeOut(boxes), FadeOut(panel))
        c, d = BY_KEY[("send", "m2")], BY_KEY[("recv", "m1")]
        assert concurrent(c["V"], d["V"]) and c["L"] < d["L"]
        boxes = VGroup(*[SurroundingRectangle(self.events[k]["label"], color=HPIORANGE, buff=0.05)
                         for k in [("send", "m2"), ("recv", "m1")]])
        panel = self.cmp_box(c["V"], d["V"], "concurrent: no false order")
        self.caption("The pair that Lamport clocks ordered, 1 < 2: [0,0,1] and [1,1,0]. Vector clocks: concurrent", 6.5)
        self.play(Create(boxes), FadeIn(panel))
        self.finish_caption()
        self.play(FadeOut(boxes), FadeOut(panel))


# =====================================================================
# Model: CBCAST (slides "CBCAST protocol")
# =====================================================================

class Cbcast:
    """VT per process; a received message waits until it is the next from its sender and
    nothing it depends on is missing; vt merged into VT on delivery (not on reception)"""

    def __init__(self, procs=PROCS):
        self.procs = procs
        self.VT = {p: [0] * len(procs) for p in procs}
        self.held = {p: [] for p in procs}
        self.delivered = {p: [] for p in procs}

    def multicast(self, p, m):
        self.VT[p][self.procs.index(p)] += 1
        self.delivered[p].append(m)
        return tuple(self.VT[p])

    def check(self, j, s, vt):
        i = self.procs.index(s)
        c1 = vt[i] == self.VT[j][i] + 1
        c2 = all(vt[k] <= self.VT[j][k] for k in range(len(vt)) if k != i)
        return c1, c2

    def receive(self, j, m, s, vt):
        self.held[j].append((m, s, vt))

    def next_deliverable(self, j):
        for h in self.held[j]:
            if all(self.check(j, h[1], h[2])):
                return h
        return None

    def deliver(self, j, h):
        self.held[j].remove(h)
        self.VT[j] = [max(a, b) for a, b in zip(self.VT[j], h[2])]
        self.delivered[j].append(h[0])
        return tuple(self.VT[j])


# (message, sender, send time, {receiver: travel time}); m1, m2 as in cbcast_example.pdf,
# m3 and m4 concurrent
CB_SENDS = [("m1", "A", 0.3, {"B": 1.2, "C": 4.5}), ("m2", "B", 2.0, {"A": 1.3, "C": 1.0}),
            ("m3", "A", 5.8, {"B": 1.8, "C": 2.1}), ("m4", "C", 6.0, {"A": 0.8, "B": 0.9})]


def cb_simulate(sends=CB_SENDS):
    cb = Cbcast()
    evs = sorted([(t, 0, s, m, None) for m, s, t, d in sends]
                 + [(t + tr, 1, r, m, s) for m, s, t, d in sends for r, tr in d.items()])
    vts, holds = {}, []
    for t, k, p, m, s in evs:
        if k == 0:
            vts[m] = cb.multicast(p, m)
        else:
            cb.receive(p, m, s, vts[m])
            if not all(cb.check(p, s, vts[m])):
                holds.append((p, m))
            while (h := cb.next_deliverable(p)) is not None:
                cb.deliver(p, h)
    return cb, vts, holds


_cb, CB_VT, _holds = cb_simulate()
assert CB_VT == {"m1": (1, 0, 0), "m2": (1, 1, 0), "m3": (2, 1, 0), "m4": (1, 1, 1)}, CB_VT
assert _holds == [("C", "m2")], _holds
assert _cb.delivered == {"A": ["m1", "m2", "m3", "m4"], "B": ["m1", "m2", "m4", "m3"],
                         "C": ["m1", "m2", "m4", "m3"]}, _cb.delivered
assert all(tuple(v) == (2, 1, 1) for v in _cb.VT.values()), _cb.VT
C_FAST_CHECKS = {("B", "m1"), ("C", "m2"), ("C", "m1")}     # receptions with the check written out


class CbcastStory:
    """Script of scenes 6 (node view) and 6 MSC; the layout classes draw"""
    auto_subscripts = True          # VT_C on screen with a real subscript

    def cb_script(self):
        self.cb = Cbcast()
        self.cb_setup()
        self.caption("CBCAST: causal multicast. Each process keeps a vector VT, one counter per process", 5.5)
        self.caption("VT[X] at a process: how many multicasts from X it has delivered. Its own count as delivered", 6)
        self.finish_caption()
        self.cb_hooks = {
            ("send", "m1"): lambda: self.caption("A multicasts m1: it increments its own entry and attaches VT as the "
                                                 "timestamp, [1,0,0]", 6),
            ("send", "m2"): lambda: self.caption("B has delivered m1 and now multicasts m2 with [1,1,0]: "
                                                 "m2 may depend on m1", 6),
            ("check", "B", "m1"): lambda: self.caption("At B, m1 is the next message from A, and nothing it depends on "
                                                       "is missing: deliver", 6),
            ("recv", "C", "m2"): lambda: self.caption("m1 is slow on its way to C. m2 arrives first", 3.5),
            ("check", "C", "m2"): lambda: self.caption("Next from B: yes. But m2 counts one message from A that C has "
                                                       "not delivered: hold m2 back", 6.5),
            ("held", "C", "m2"): lambda: self.caption("C's VT stays [0,0,0]: a held-back message must not change VT", 5),
            ("recv", "A", "m2"): lambda: self.caption("At A, m2 can be delivered at once: A has m1, its own message", 5),
            ("check", "C", "m1"): lambda: self.caption("Now m1 arrives at C: next from A, nothing missing. Deliver", 5),
            ("recheck", "C", "m2"): lambda: self.caption("Check the held messages again: m2 finds vt[A] = 1 ≤ C's VT[A] = 1. "
                                                         "Deliver m2", 6),
        }
        self.cb_timeline(CB_SENDS[:2])
        self.finish_caption()
        assert self.cb.delivered == {"A": ["m1", "m2"], "B": ["m1", "m2"], "C": ["m1", "m2"]}, self.cb.delivered
        self.caption("Every process delivered m1 before m2: cause before effect", 4.5)
        self.caption("Now A and C multicast at about the same time, before either has seen the other's message", 6)
        self.finish_caption()
        self.cb_hooks = {
            ("send", "m4"): lambda: self.caption("m3 [2,1,0] and m4 [1,1,1] are concurrent: neither counts the other", 5.5),
            ("recv", "B", "m3"): lambda: self.caption("Both conditions hold on arrival everywhere: "
                                                      "concurrent messages never wait for each other", 6),
        }
        self.cb_timeline(CB_SENDS[2:])
        self.finish_caption()
        assert self.cb.delivered == _cb.delivered, self.cb.delivered
        self.cb_orders()
        self.caption("A delivers m3 before m4; B and C deliver m4 before m3", 4.5)
        self.caption("Allowed: causal order only orders messages that depend on each other. It is not total order", 6.5)
        self.finish_caption()
        self.wait(1)

    def timeline(self, actions):
        return SpaceTimeScene.timeline(self, actions)

    def hook(self, *key):
        h = self.cb_hooks.get(key)
        if h:
            h()
            self.finish_caption()

    def cb_timeline(self, sends):
        def sender(m, s, dsts):
            def f():
                vt = self.cb.multicast(s, m)
                assert vt == CB_VT[m], (m, vt)
                self.show_send(s, m, vt)
                for r, tr in dsts.items():
                    self.cb_post(m, s, r, vt, tr)
                self.hook("send", m)
            return f
        self.timeline([(t, sender(m, s, d)) for m, s, t, d in sends])

    def cb_arrive(self, fl):
        m, s, vt = fl.payload
        j = fl.dst
        self.show_recv(fl, j, m)
        self.hook("recv", j, m)
        c1, c2 = self.cb.check(j, s, vt)
        box = None
        if (j, m) in C_FAST_CHECKS:
            box = self.check_box(j, m, s, vt, c1, c2)
            self.play(FadeIn(box), run_time=0.5)
            self.hook("check", j, m)
        self.cb.receive(j, m, s, vt)
        if not (c1 and c2):
            self.show_hold(j, m)
            self.hook("held", j, m)
        first = True
        while (h := self.cb.next_deliverable(j)) is not None:
            if not first:
                if box is not None:
                    self.play(FadeOut(box), run_time=0.3)
                box = self.check_box(j, h[0], h[1], h[2], *self.cb.check(j, h[1], h[2]), again=True)
                self.play(FadeIn(box), run_time=0.5)
                self.hook("recheck", j, h[0])
            self.cb.deliver(j, h)
            # without a check box nothing to look at: delivery in sim time, messages keep moving
            self.show_deliver(j, h[0], again=not first, sim=box is None)
            first = False
        if box is not None:
            self.play(FadeOut(box), run_time=0.3)

    def check_rows(self, j, m, s, vt, c1, c2, again=False):
        i = PROCS.index(s)
        VT = self.cb.VT[j]
        others = [k for k in range(3) if k != i]
        bad = [k for k in others if vt[k] > VT[k]]
        r1 = f"next from {s}:  vt[{s}] = {vt[i]} {'=' if c1 else '≠'} VT[{s}] + 1 = {VT[i] + 1}   {'✓' if c1 else '✗'}"
        if bad:
            k = bad[0]
            r2 = f"nothing missing:  vt[{PROCS[k]}] = {vt[k]} > VT[{PROCS[k]}] = {VT[k]}   ✗"
        else:
            r2 = "nothing missing:  " + ", ".join(f"vt[{PROCS[k]}] ≤ VT[{PROCS[k]}]" for k in others) + "   ✓"
        head = f"{'again: ' if again else ''}{m} {vec(vt)} at {j}, VT_{j} = {vec(VT)}"
        return head, r1, r2

    def check_box(self, j, m, s, vt, c1, c2, again=False):
        head, r1, r2 = self.check_rows(j, m, s, vt, c1, c2, again)
        rows = VGroup(self.label(head, 16, color=WHITE),
                      self.label(r1, 16, color=OK if c1 else BAD),
                      self.label(r2, 16, color=OK if c2 else BAD)).arrange(DOWN, aligned_edge=LEFT, buff=0.1)
        return rows.move_to(self.check_pos, aligned_edge=UL)


# =====================================================================
# Scene 6: CBCAST delivery, node view
# =====================================================================

class CbcastDelivery(CbcastStory, MessageScene):
    """Three nodes; per node VT, held-back and delivered messages; the two delivery
    conditions written out where it matters"""
    msg_time = 1.0
    msg_size = 14
    node_radius = 0.45
    check_pos = np.array([0.0, -1.3, 0])

    def script(self):
        self.cb_script()

    def cb_setup(self):
        self.title("CBCAST: causal delivery", 26)
        self.play(FadeIn(self.make_cluster(PROCS, center=np.array([-3.9, 0.15, 0]), radius=1.75)))
        self.blocks = {}
        self.block_y = {"A": 2.55, "B": 1.25, "C": -0.05}
        self.play(*[FadeIn(self.block(p)) for p in PROCS])

    def block(self, p):
        cb = self.cb
        rows = [f"{p}:  VT = {vec(cb.VT[p])}",
                "held back: " + (", ".join(h[0] for h in cb.held[p]) or "–"),
                "delivered: " + (", ".join(cb.delivered[p]) or "–")]
        cols = [WHITE, HOLD if cb.held[p] else GREY_B, GREY_A]
        g = VGroup(*[self.label(r, 17, color=c) for r, c in zip(rows, cols)]).arrange(DOWN, aligned_edge=LEFT, buff=0.08)
        g.move_to([0.0, self.block_y[p], 0], aligned_edge=UL)
        self.blocks[p] = g
        return g

    def update_block(self, p, run_time=0.5, extra=(), sim=False):
        old = self.blocks[p]
        if sim:
            self.play_in_sim(ReplacementTransform(old, self.block(p)), *extra, duration=run_time)
        else:
            self.play(ReplacementTransform(old, self.block(p)), *extra, run_time=run_time)

    def cb_post(self, m, s, r, vt, travel):
        self.post(self.message([f"{m} {vec(vt)}"], color=MSG), s, r, kind="mc", delay=travel / self.msg_time,
                  on_arrive=self.cb_arrive, payload=(m, s, vt))

    def show_send(self, p, m, vt):
        self.update_block(p, extra=[Indicate(self.nodes[p][0], color=MSG, scale_factor=1.15)], sim=True)

    def show_recv(self, fl, j, m):
        self.play_in_sim(Indicate(self.nodes[j][0], color=MSG, scale_factor=1.1), duration=0.4)

    def show_hold(self, j, m):
        self.update_block(j, extra=[self.nodes[j][0].animate.set_stroke(HOLD)])

    def show_deliver(self, j, m, again=False, sim=False):
        self.update_block(j, extra=[self.nodes[j][0].animate.set_stroke(ROLE_COLOR["follower"] if not self.cb.held[j]
                                                                         else HOLD)], sim=sim)

    def cb_orders(self):
        self.play(*[Indicate(self.blocks[p][2], color=HPIYELLOW, scale_factor=1.1) for p in PROCS], run_time=1.2)


# =====================================================================
# Scene 6, MSC variant: the same run as a space-time diagram
# =====================================================================

class CbcastDeliveryMSC(CbcastStory, SpaceTimeScene):
    """CBCAST run on process lines: hollow dot = reception, green dot = delivery"""
    speed = 0.9
    panel_x = 2.5

    def script(self):
        self.cb_script()

    @property
    def check_pos(self):
        return np.array([self.left, self.y("C") - 0.55, 0])

    def cb_setup(self):
        self.title("CBCAST: causal delivery (space-time diagram)", 24)
        self.lines(PROCS, animate=True)
        self.play(*[a for p in PROCS for a in self.set_panel(p, self.rows(p))], run_time=0.6)
        legend = VGroup(self.event("A", "recv", color=MSG).move_to(ORIGIN), self.label("reception", 14, color=GREY_B),
                        Dot(radius=0.075, color=OK), self.label("delivery", 14, color=GREY_B)).arrange(RIGHT, buff=0.12)
        legend.to_corner(UR, buff=0.35)
        self.play(FadeIn(legend))

    def rows(self, p):
        cb = self.cb
        r = [self.label(f"VT = {vec(cb.VT[p])}", 16, color=WHITE)]
        if cb.held[p]:
            r.append(self.label("held: " + ", ".join(h[0] for h in cb.held[p]), 16, color=HOLD))
        return r

    TAG_AT = {("m1", "C"): 0.75, ("m3", "B"): 0.25, ("m3", "C"): 0.25, ("m4", "A"): 0.3, ("m4", "B"): 0.3}

    def cb_post(self, m, s, r, vt, travel):
        self.send(s, r, f"{m} {vec(vt)}", travel, on_arrive=self.cb_arrive, payload=(m, s, vt), kind="mc",
                  tag=m, tag_at=self.TAG_AT.get((m, r), 0.5), tag_side=1, size=13)

    SIDE = {"A": UP, "B": DOWN, "C": DOWN}

    def show_send(self, p, m, vt):
        g = self.event(p, "deliver", color=OK, text=m, side=self.SIDE[p], text_color=OK)
        self.play_in_sim(FadeIn(g), *self.set_panel(p, self.rows(p)), duration=0.5)

    def show_recv(self, fl, j, m):
        self._recv = self.event(j, "recv", color=MSG)
        self.play_in_sim(FadeIn(self._recv), duration=0.3)

    def show_hold(self, j, m):
        self.held_x = getattr(self, "held_x", {})
        self.held_x[(j, m)] = self.msc.clock
        self.play(self._recv[0].animate.set_stroke(HOLD), *self.set_panel(j, self.rows(j)), run_time=0.5)

    def show_deliver(self, j, m, again=False, sim=False):
        dx = 0.42 if again else 0
        g = self.event(j, "deliver", color=OK, text=m, side=self.SIDE[j], text_color=OK, dx=dx)
        anims = [FadeIn(g), *self.set_panel(j, self.rows(j))]
        x0 = getattr(self, "held_x", {}).pop((j, m), None)
        if x0 is not None:
            y = self.y(j)
            bar = Line([x0 + 0.08, y, 0], [self.msc.clock + dx - 0.08, y, 0], color=HOLD, stroke_width=6)
            anims.append(Create(bar))
            note = self.label("held back", 13, color=HOLD).next_to(bar, UP, 0.06)
            anims.append(FadeIn(note))
        if sim:
            self.play_in_sim(*anims, duration=0.6)
        else:
            self.play(*anims, run_time=0.6)

    def cb_orders(self):
        anims = []
        for p in PROCS:
            rows = self.rows(p) + [self.label("order: " + ", ".join(self.cb.delivered[p]), 16, color=OK)]
            anims += self.set_panel(p, rows)
        self.play(*anims, run_time=0.8)
