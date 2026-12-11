"""Multicast ordering videos for ch_07: FIFO with holdback, ACK implosion, total order with a
sequencer and with a token, causality vs. timestamps, view synchrony, the flush protocol.

Scene plan: mcast_scenes.org (scenes 1, 1b, 2, 2b, 3, 7, 7b). Space-time diagrams from
spacetime.py (lines A, B, C, time to the right; hollow dot = reception, filled dot =
delivery). Pseudocode and notation as on the slides (sequencer: messages (p, i) with i from
0; token: Sendqueue, DeliverQueue, NextDeliver). Balances, delivery orders and verdicts come
from the small models below and are asserted.

Render (480p while scenes change; -qh only for the final version):
    manim -ql mcast.py FifoHoldback AckImplosion TotalOrderSequencer TotalOrderToken CausalNotTime ViewSynchrony ViewSyncFlush
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/mcast/480p15
"""
from manim import *

from pathlib import Path
import random
import sys

sys.path.append(str(Path(__file__).parent))
from spacetime import *

ORDER = HPILILAC        # sequencer's order messages
TOKEN = HPIYELLOW
NACK = HPIORANGE


def legend(scene):
    """reception / delivery key, top right"""
    g = VGroup(Circle(0.075, color=MSG, stroke_width=2.5), scene.label("reception", 14, color=GREY_B),
               Dot(radius=0.075, color=OK), scene.label("delivery", 14, color=GREY_B)).arrange(RIGHT, buff=0.12)
    return g.to_corner(UR, buff=0.35)


# =====================================================================
# Scene 1: FIFO with holdback, negative acknowledgement from a neighbour
# =====================================================================

class Fifo:
    """Per receiver: next expected sequence number of each sender, holdback queue"""

    def __init__(self, procs):
        self.expected = {p: 1 for p in procs}
        self.held = {p: [] for p in procs}
        self.delivered = {p: [] for p in procs}

    def receive(self, p, m, seq):
        """Returns the messages delivered now, in order"""
        if seq < self.expected[p] or any(s == seq for _, s in self.held[p]):
            return []                       # duplicate
        self.held[p].append((m, seq))
        out = []
        while True:
            nxt = [h for h in self.held[p] if h[1] == self.expected[p]]
            if not nxt:
                return out
            self.held[p].remove(nxt[0])
            self.delivered[p].append(nxt[0][0])
            self.expected[p] += 1
            out.append(nxt[0][0])


FIFO_SENDS = [("m1", 1, 0.4), ("m2", 2, 1.0), ("m3", 3, 1.6)]       # A's messages: name, seq, send time
FIFO_TRAVEL = {"B": 0.8, "C": 1.0}
FIFO_LOST = {("m2", "C")}
NACK_AT, NACK_TRAVEL, RETX_TRAVEL = 2.8, 0.7, 0.8


class FifoHoldback(SpaceTimeScene):
    """A multicasts m1..m3; m2 to C is lost; C holds m3 back, asks B for m2, then delivers in order"""
    speed = 1.25

    def rows(self, p):
        f = self.fifo
        r = [self.label(f"expected: #{f.expected[p]}", 16, color=WHITE)]
        if f.held[p]:
            r.append(self.label("held back: " + ", ".join(m for m, _ in f.held[p]), 16, color=HOLD))
        r.append(self.label("delivered: " + (", ".join(f.delivered[p]) or "–"), 16, color=OK))
        return r

    def script(self):
        self.fifo = Fifo(["B", "C"])
        self.title("FIFO multicast: holdback", 26)
        self.caption("Multicast over an unreliable network: messages can get lost or arrive out of order", 5.5)
        self.lines(["A", "B", "C"], animate=True)
        self.play(FadeIn(legend(self)))
        self.caption("Reception: the multicast layer has a message. Delivery: it hands the message to the application", 6.5)
        self.play(*[a for p in "BC" for a in self.set_panel(p, self.rows(p))], run_time=0.6)
        self.caption("FIFO order: deliver each sender's messages in the order it sent them. "
                     "A numbers its messages: #1, #2, #3", 7)
        self.finish_caption()

        def on_arrive(fl):
            m, seq = fl.payload
            p = fl.dst
            out = self.fifo.receive(p, m, seq)
            rec = self.event(p, "recv", color=MSG)
            self.play_in_sim(FadeIn(rec), duration=0.3)
            if (p, m) == ("B", "m1"):
                self.caption("At B, everything arrives in order: each message is delivered at once", 4.5)
            if not out:
                assert (p, m) == ("C", "m3"), (p, m)
                self.caption("C expects #2 but gets #3: a gap. C holds m3 back and does not deliver it", 5.5)
                self.held_x = self.msc.clock
                self.play(rec[0].animate.set_stroke(HOLD), *self.set_panel(p, self.rows(p)), run_time=0.5)
                self.finish_caption()
                return
            for k, d in enumerate(out):
                dx = 0.45 * k
                g = self.event(p, "deliver", color=OK, text=d, side=DOWN if p == "C" else UP, text_color=OK, dx=dx)
                anims = [FadeIn(g), *self.set_panel(p, self.rows(p))]
                if d == "m3" and p == "C":
                    bar = Line([self.held_x + 0.08, self.y(p), 0], [self.msc.clock + dx - 0.08, self.y(p), 0],
                               color=HOLD, stroke_width=6)
                    anims += [Create(bar), FadeIn(self.label("held back", 13, color=HOLD).next_to(bar, UP, 0.06))]
                self.play_in_sim(*anims, duration=0.5)

        def sender(m, seq):
            def f():
                g = self.event("A", "send", text=f"{m} #{seq}", side=UP)
                self.play_in_sim(FadeIn(g), duration=0.3)
                for p, tr in FIFO_TRAVEL.items():
                    self.send("A", p, f"{m} #{seq}", tr, on_arrive=on_arrive, payload=(m, seq), lose=(m, p) in FIFO_LOST,
                              size=13)
                if m == "m2":
                    self.caption("The copy of m2 to C gets lost on the way", 3)
            return f

        def nack():
            assert self.fifo.held["C"] == [("m3", 3)] and self.fifo.expected["C"] == 2
            self.caption("C asks for #2: a negative acknowledgement. Here it asks a neighbour, B, instead of the sender", 6.5)
            self.play_in_sim(FadeIn(self.event("C", "local")), duration=0.3)
            self.send("C", "B", "NACK #2", NACK_TRAVEL, color=NACK, on_arrive=retransmit, size=13, tag="NACK", tag_side=1)

        def retransmit(fl):
            assert "m2" in self.fifo.delivered["B"]
            self.play_in_sim(FadeIn(self.event("B", "recv", color=NACK)), duration=0.3)
            self.caption("B has m2 and sends it again. That relieves the sender in a large group", 5)
            self.send("B", "C", "m2 #2", RETX_TRAVEL, on_arrive=on_arrive, payload=("m2", 2), size=13)

        self.timeline([(t, sender(m, s)) for m, s, t in FIFO_SENDS] + [(NACK_AT, nack)])
        self.finish_caption()
        assert self.fifo.delivered == {"B": ["m1", "m2", "m3"], "C": ["m1", "m2", "m3"]}, self.fifo.delivered
        self.caption("m2 arrives: C delivers it and, from the holdback queue, m3. Order #1, #2, #3, as sent", 6)
        self.caption("FIFO holds per sender. It says nothing about messages from different senders", 5.5)
        self.finish_caption()
        self.wait(1)


# =====================================================================
# Scene 1b: ACK implosion and an ACK tree
# =====================================================================

ACK_N, ACK_BUFFER, ACK_FANOUT, ACK_SEED = 20, 8, 4, 3


def ack_rounds(n=ACK_N, cap=ACK_BUFFER):
    """(ACKs arriving, accepted, dropped) per round; each dropped ACK means a retransmission"""
    rounds, pending = [], n
    while pending:
        got = min(pending, cap)
        rounds.append((pending, got, pending - got))
        pending -= got
    return rounds


def ack_tree(n=ACK_N, fanout=ACK_FANOUT):
    """children of the root and of each inner node; receivers 0..n-1"""
    mids = list(range(fanout))
    leaves = list(range(fanout, n))
    kids = {m: leaves[k * fanout:(k + 1) * fanout] for k, m in enumerate(mids)}
    return mids, kids


ROUNDS = ack_rounds()
assert ROUNDS == [(20, 8, 12), (12, 8, 4), (4, 4, 0)], ROUNDS
TREE_MIDS, TREE_KIDS = ack_tree()
assert len(TREE_MIDS) == 4 and all(len(v) == 4 for v in TREE_KIDS.values())
assert 1 + len(TREE_MIDS) + sum(len(v) for v in TREE_KIDS.values()) == ACK_N + 1


class AckImplosion(Captions, Scene):
    """One sender, 20 receivers, a buffer for 8 ACKs; then ACKs collected along a tree"""
    center = np.array([-3.2, -0.15, 0])
    ring = 2.35

    def label(self, text, size=20, **kw):
        kw.setdefault("font", HPI_Font)
        return Text(text, font_size=size * 5, **kw).scale(0.2)

    def construct(self):
        self.caption_end = 0.0
        rng = random.Random(ACK_SEED)
        self.add(self.label("ACK implosion", 26, color=WHITE).to_corner(UL, buff=0.3))
        A = VGroup(Circle(0.42, color=GREY_B, stroke_width=4, fill_color=HPIBLACK, fill_opacity=1),
                   self.label("A", 22, color=WHITE)).move_to(self.center)
        pos = [self.center + self.ring * np.array([np.cos(a), np.sin(a), 0])
               for a in np.linspace(PI / 2, PI / 2 - TAU, ACK_N, endpoint=False)]
        recv = [Circle(0.15, color=GREY_B, stroke_width=3, fill_color=HPIBLACK, fill_opacity=1).move_to(p) for p in pos]
        self.caption("Reliable multicast with positive acknowledgements: every receiver confirms every message", 6)
        self.play(FadeIn(A), LaggedStart(*[FadeIn(r) for r in recv], lag_ratio=0.04), run_time=1.5)
        self.caption(f"A sends one message to {ACK_N} receivers", 3)
        self.data(A, recv, range(ACK_N))
        self.finish_caption()

        # buffer
        bx, by = 1.2, 1.2
        slots = VGroup(*[Square(0.36, color=GREY_B, stroke_width=2) for _ in range(ACK_BUFFER)]).arrange(RIGHT, buff=0.08)
        slots.move_to([bx, by, 0], aligned_edge=LEFT)
        btitle = self.label(f"A's input buffer: {ACK_BUFFER} places", 17, color=GREY_A).next_to(slots, UP, 0.15,
                                                                                               aligned_edge=LEFT)
        self.play(FadeIn(slots), FadeIn(btitle))
        stats = self.label(" ", 18)
        sent = ACK_N
        acks_total = 0
        todo = list(range(ACK_N))
        for r, (n, got, dropped) in enumerate(ROUNDS):
            assert n == len(todo)
            order = todo[:]
            rng.shuffle(order)
            ok, lost = order[:got], order[got:]
            if r == 0:
                self.caption(f"All {n} ACKs head for A at about the same moment: an implosion", 4.5)
            dots = {i: Dot(recv[i].get_center(), radius=0.065, color=OK) for i in todo}
            self.play(*[d.animate.move_to(self.border(A, recv[i])) for i, d in dots.items()], run_time=1.2)
            fill = [dots[i].animate.move_to(slots[k]).scale(2.2) for k, i in enumerate(ok)]
            crosses = VGroup(*[Cross(Square(0.14).move_to(dots[i]), stroke_color=BAD, stroke_width=3) for i in lost])
            self.play(*fill, *[dots[i].animate.set_color(BAD) for i in lost], Create(crosses), run_time=0.8)
            acks_total += n
            new = self.label(f"round {r + 1}: {n} ACKs, {got} fit, {dropped} dropped", 18,
                             color=WHITE).move_to([bx, by - 0.75 - 0.4 * r, 0], aligned_edge=LEFT)
            self.play(FadeIn(new), FadeOut(crosses), *[FadeOut(dots[i]) for i in lost])
            if r == 0:
                self.caption(f"Only {ACK_BUFFER} fit into A's buffer. {dropped} ACKs are dropped", 4.5)
                self.caption("A cannot tell a lost ACK from a lost message: it sends the message again to those "
                             f"{dropped} receivers", 7)
                self.finish_caption()
            self.play(*[FadeOut(dots[i]) for i in ok], run_time=0.4)
            todo = lost
            if todo:
                self.data(A, recv, todo, run_time=0.9)
                sent += len(todo)
        assert sent == 36 and acks_total == 36, (sent, acks_total)
        total = self.label(f"{sent} transmissions and {acks_total} ACKs for one message", 18,
                           color=HPIYELLOW).move_to([bx, by - 0.75 - 0.4 * len(ROUNDS) - 0.1, 0], aligned_edge=LEFT)
        self.caption(f"Three rounds until every ACK got through: {sent} transmissions for one message "
                     f"to {ACK_N} receivers", 6.5)
        self.play(FadeIn(total))
        self.finish_caption()

        # tree
        self.caption("Better: arrange the group as a tree. Each node collects the ACKs of its children", 5.5)
        self.play(*[FadeOut(m) for m in self.mobjects if m not in (A, *recv) and m is not self.mobjects[0]])
        top = np.array([0.0, 2.35, 0])
        mid_x = [-4.8, -1.6, 1.6, 4.8]
        tpos = {}
        for k, m in enumerate(TREE_MIDS):
            tpos[m] = np.array([mid_x[k], 0.95, 0])
            for j, leaf in enumerate(TREE_KIDS[m]):
                tpos[leaf] = np.array([mid_x[k] + (j - 1.5) * 0.72, -0.55, 0])
        self.play(A.animate.move_to(top), *[recv[i].animate.move_to(tpos[i]) for i in range(ACK_N)], run_time=1.5)
        edges = VGroup(*[Line(top, tpos[m], color=GREY_D, stroke_width=2) for m in TREE_MIDS],
                       *[Line(tpos[m], tpos[l], color=GREY_D, stroke_width=2) for m in TREE_MIDS for l in TREE_KIDS[m]])
        edges.set_z_index(-1)
        self.play(Create(edges))
        self.finish_caption()
        self.caption("A multicasts the next message to all 20 as before", 3.5)
        self.data(A, recv, range(ACK_N))
        self.finish_caption()
        self.caption("The 16 leaves acknowledge to their parent. Each parent gets 4 ACKs", 4.5)
        leaf_dots = [(Dot(recv[l].get_center(), radius=0.065, color=OK), m) for m in TREE_MIDS for l in TREE_KIDS[m]]
        self.play(*[d.animate.move_to(self.border(recv[m], d)) for d, m in leaf_dots], run_time=1.2)
        counts = VGroup(*[self.label(str(len(TREE_KIDS[m])), 16, color=OK).next_to(recv[m], LEFT, 0.12)
                          for m in TREE_MIDS])
        self.play(*[FadeOut(d) for d, _ in leaf_dots], FadeIn(counts), run_time=0.5)
        self.finish_caption()
        self.caption("Each parent sends one ACK up, for itself and its children. A gets 4 ACKs instead of 20", 5.5)
        mid_dots = [Dot(recv[m].get_center(), radius=0.08, color=OK) for m in TREE_MIDS]
        self.play(*[d.animate.move_to(self.border(A, d)) for d in mid_dots], run_time=1.2)
        self.play(*[FadeOut(d) for d in mid_dots], run_time=0.4)
        most = max([len(TREE_MIDS)] + [len(v) for v in TREE_KIDS.values()])
        assert most == 4 <= ACK_BUFFER
        res = self.label(f"no node gets more than {most} ACKs, nothing dropped; {ACK_N} ACKs in all", 18,
                         color=HPIYELLOW).move_to([0, -1.6, 0])
        self.play(FadeIn(res))
        self.finish_caption()
        self.caption("Negative acknowledgements avoid the flood, too: a receiver only speaks up when something is missing", 6.5)
        self.finish_caption()
        self.wait(1)

    @staticmethod
    def border(target, src):
        """Point on target's circle towards src"""
        c = target[0].get_center() if isinstance(target, VGroup) else target.get_center()
        s = src.get_center()
        d = (s - c) / np.linalg.norm(s - c)
        r = (target[0].width if isinstance(target, VGroup) else target.width) / 2
        return c + d * (r + 0.07)

    def data(self, A, recv, idx, run_time=1.2):
        dots = [(Dot(A[0].get_center(), radius=0.06, color=MSG), i) for i in idx]
        self.play(*[d.animate.move_to(self.border(recv[i], A)) for d, i in dots], run_time=run_time)
        self.play(*[FadeOut(d) for d, _ in dots], run_time=0.3)


# =====================================================================
# Bank account replicas (scenes 2 and 2b)
# =====================================================================

OPS = {"dep": ("+50", lambda b: b + 50), "int": ("+10 %", lambda b: round(b * 1.1))}


def apply_ops(ops, start=100):
    b = start
    for o in ops:
        b = OPS[o][1](b)
    return b


assert apply_ops(["dep", "int"]) == 165 and apply_ops(["int", "dep"]) == 160


class BankScene(SpaceTimeScene):
    def bal_rows(self, p, extra=()):
        return [self.label(f"balance {self.bal[p]}", 17, color=WHITE), *extra]

    def apply(self, p, op, dx=0.0, side=UP):
        self.bal[p] = OPS[op][1](self.bal[p])
        self.applied[p].append(op)
        g = self.event(p, "deliver", color=OK, text=OPS[op][0], side=side, text_color=OK, dx=dx)
        return [FadeIn(g)]


# =====================================================================
# Scene 2: total order with a central sequencer
# =====================================================================

# part 1, no ordering: (op, origin, send time, {receiver: travel})
SEQ_UPDATES1 = [("dep", "A", 0.4, {"B": 0.8, "C": 2.1}), ("int", "C", 0.5, {"A": 1.8, "B": 1.2})]
# part 2: also to the sequencer S; S answers with order messages (in-order channels)
SEQ_UPDATES2 = [("dep", "A", 0.4, {"B": 0.8, "C": 2.4, "S": 0.6}), ("int", "C", 0.5, {"A": 1.5, "B": 1.2, "S": 1.3})]
SEQ_ORDER_TRAVEL = {"A": 1.1, "B": 0.85, "C": 0.9}
MID = {"dep": "(A,0)", "int": "(C,0)"}       # (originator, i) as on the slide, i counted from 0


class TotalOrderSequencer(BankScene):
    """Replicated account diverges without ordering; with a sequencer every replica applies
    the updates in the order of S's order messages"""
    speed = 2.0
    step = 1.2
    top = 2.05

    def script(self):
        self.title("Total order: central sequencer", 26)
        self.caption("Three replicas A, B, C of a bank account, balance 100. Every replica applies every update it gets", 6.5)
        self.lines(["A", "B", "C"], animate=True)
        self.bal = {p: 100 for p in "ABC"}
        self.applied = {p: [] for p in "ABC"}
        self.play(*[a for p in "ABC" for a in self.set_panel(p, self.bal_rows(p))], run_time=0.5)
        self.caption("A deposits 50; at about the same time C adds 10 % interest. Each multicasts its update", 6)
        self.finish_caption()

        def on_data(fl):
            op, p = fl.payload, fl.dst
            self.play_in_sim(*self.apply(p, op, side=DOWN if p == "C" else UP),
                      *self.set_panel(p, self.bal_rows(p)), duration=0.5)

        def originate(op, src, dsts):
            def f():
                self.play_in_sim(*self.apply(src, op, side=DOWN if src == "C" else UP), *self.set_panel(src, self.bal_rows(src)),
                          duration=0.4)
                for d, tr in dsts.items():
                    self.send(src, d, OPS[op][0], tr, on_arrive=on_data, payload=op, size=14)
            return f

        self.timeline([(t, originate(op, s, d)) for op, s, t, d in SEQ_UPDATES1])
        assert self.bal == {"A": 165, "B": 165, "C": 160}, self.bal
        self.caption("A and B apply deposit, then interest: 165. C applies its interest first, then the deposit: 160", 6.5)
        self.play(*[Indicate(self.panels[p], color=BAD if self.bal[p] != 165 else HPIYELLOW) for p in "ABC"])
        self.caption("Same updates, different order: the replicas diverge. They need the same order everywhere: "
                     "total order", 7)
        self.finish_caption()
        self.part2()

    def part2(self):
        title = self.mobjects[0]
        self.clear_diagram(keep=[title])
        self.caption("Again, now with a sequencer S, a process of its own", 4)
        self.lines(["A", "B", "C", "S"], animate=True)
        self.bal = {p: 100 for p in "ABC"}
        self.applied = {p: [] for p in "ABC"}
        self.queue = {p: [] for p in "ABC"}         # updates received, not applied
        self.orders = {p: [] for p in "ABC"}        # order messages received, not yet executed
        self.play(*[a for p in "ABC" for a in self.set_panel(p, self.rows(p))], run_time=0.5)
        self.finish_caption()
        self.caption("Updates go to all replicas and to S. A replica puts an update into its queue and does not apply it yet", 7)
        self.seq_count = 0

        def try_apply(p):
            anims = []
            k = 0
            while self.orders[p] and self.orders[p][0] in self.queue[p]:
                op = self.orders[p].pop(0)
                self.queue[p].remove(op)
                base = DOWN if p == "C" else UP      # simultaneous deliveries: labels alternate above/below
                anims += self.apply(p, op, dx=0.3 * k, side=base if k % 2 == 0 else -base)
                k += 1
            return anims

        def on_data(fl):
            op, p = fl.payload, fl.dst
            if p == "S":
                self.seq_count += 1
                g = self.event("S", "recv", color=MSG, text=MID[op], side=DOWN)
                self.play_in_sim(FadeIn(g), duration=0.4)
                if self.seq_count == 1:
                    self.caption("S answers every update with an order message to all replicas, over reliable "
                                 "in-order channels", 6.5)
                for r, tr in SEQ_ORDER_TRAVEL.items():
                    self.send("S", r, f"order {MID[op]}", tr, color=ORDER, on_arrive=on_order, payload=op, size=13,
                              dashed=True)
                return
            self.queue[p].append(op)
            g = self.event(p, "recv", color=MSG)
            anims = try_apply(p)
            self.play_in_sim(FadeIn(g), *anims, *self.set_panel(p, self.rows(p)), duration=0.5)
            if (p, op) == ("C", "dep"):
                assert self.applied["C"] == ["dep", "int"], self.applied
                self.caption("Now the deposit arrives at C: C applies it, and then the interest, as ordered", 5.5)

        def on_order(fl):
            op, p = fl.payload, fl.dst
            self.orders[p].append(op)
            g = self.event(p, "recv", color=ORDER)
            waiting = op not in self.queue[p]
            anims = try_apply(p)
            self.play_in_sim(FadeIn(g), *anims, *self.set_panel(p, self.rows(p)), duration=0.5)
            if (p, op) == ("B", "dep"):
                self.caption("A replica applies an update when its order message comes, in the order the order "
                             "messages come", 6.5)
            if waiting and (p, op) == ("C", "dep"):
                self.caption("C gets the order for A's deposit before the deposit itself: it has to wait for the data", 6)
            self.finish_caption()

        def originate(op, src, dsts):
            def f():
                self.queue[src].append(op)
                g = self.event(src, "send", text=f"{MID[op]} {OPS[op][0]}", side=UP if src == "A" else DOWN)
                self.play_in_sim(FadeIn(g), *self.set_panel(src, self.rows(src)), duration=0.4)
                for d, tr in dsts.items():
                    self.send(src, d, f"{MID[op]} {OPS[op][0]}", tr, on_arrive=on_data, payload=op, size=13)
            return f

        self.timeline([(t, originate(op, s, d)) for op, s, t, d in SEQ_UPDATES2])
        self.finish_caption()
        assert all(self.applied[p] == ["dep", "int"] for p in "ABC"), self.applied
        assert self.bal == {"A": 165, "B": 165, "C": 165}, self.bal
        self.caption("Every replica applies deposit, then interest: 165 everywhere", 4.5)
        self.play(*[Indicate(self.panels[p], color=HPIYELLOW) for p in "ABC"])
        self.caption("State machine replication: same start, same updates in the same order, deterministic steps: "
                     "same state", 7)
        self.caption("Consensus protocols such as Raft build on this: there the leader decides the order", 5.5)
        self.caption("The price: S is a single point of failure and a bottleneck. Every update goes through it", 6)
        self.finish_caption()
        self.wait(1)

    def rows(self, p):
        r = [self.label(f"balance {self.bal[p]}", 17, color=WHITE)]
        if self.queue[p]:
            r.append(self.label("queue: " + ", ".join(f"{MID[o]} {OPS[o][0]}" for o in self.queue[p]), 15, color=HOLD))
        return r


# =====================================================================
# Scene 2b: total order with a token on a ring
# =====================================================================

TOKEN_ORIGINATE = [(0.2, "A", "dep"), (0.25, "C", "int")]
TOKEN_START, TOKEN_AT = 0.55, "B"
RING = {"A": "B", "B": "C", "C": "A"}
TOKEN_TRAVEL = 0.8
TOKEN_DATA = {("int", "A"): 0.5, ("int", "B"): 2.2, ("dep", "B"): 0.6, ("dep", "C"): 0.9}
TOKEN_HOPS = 3          # the token stops when it is back at B


class TotalOrderToken(BankScene):
    """Ring A → B → C → A; the token carries the next sequence number; DeliverQueue sorted by
    seqnr, delivery while head = NextDeliver"""
    speed = 1.8

    def rows(self, p):
        r = [self.label(f"balance {self.bal[p]}", 17, color=WHITE)]
        if self.sendq[p]:
            r.append(self.label("Sendqueue: " + ", ".join(OPS[o][0] for o in self.sendq[p]), 15, color=GREY_A))
        if self.dq[p]:
            r.append(self.label("DeliverQueue: " + ", ".join(f"#{s}" for s, _ in self.dq[p]), 15, color=HOLD))
        r.append(self.label(f"NextDeliver = {self.nd[p]}", 15, color=GREY_B))
        return r

    def script(self):
        self.title("Total order: token passing", 26)
        P = ["A", "B", "C"]
        self.bal = {p: 100 for p in P}
        self.applied = {p: [] for p in P}
        self.sendq = {p: [] for p in P}
        self.dq = {p: [] for p in P}
        self.nd = {p: 1 for p in P}
        self.caption("Total order without a sequencer: a token circulates on a ring, A → B → C → A", 5)
        self.lines(P, animate=True)
        self.play(*[a for p in P for a in self.set_panel(p, self.rows(p))], run_time=0.5)
        self.caption("The token carries the next sequence number. Only the token holder transmits", 5)
        self.finish_caption()
        self.hops = 0

        def receive(p, op, seq, dx=0.0, side=None):
            self.dq[p].append((seq, op))
            self.dq[p].sort()
            anims, k = [], 0
            while self.dq[p] and self.dq[p][0][0] == self.nd[p]:
                s, o = self.dq[p].pop(0)
                base = side if side is not None else (DOWN if p == "C" else UP)    # labels alternate above/below
                anims += self.apply(p, o, dx=dx + 0.3 * k, side=base if k % 2 == 0 else -base)
                self.nd[p] += 1
                k += 1
            return anims

        def on_data(fl):
            op, seq = fl.payload
            p = fl.dst
            g = self.event(p, "recv", color=MSG)
            before = len(self.applied[p])
            anims = receive(p, op, seq)
            self.play_in_sim(FadeIn(g), *anims, *self.set_panel(p, self.rows(p)), duration=0.5)
            if len(self.applied[p]) == before:
                assert (p, seq) == ("B", 2), (p, seq)
                self.caption("B receives #2 before #1. It keeps #2 in its DeliverQueue: NextDeliver is still 1", 6)
            if (p, seq) == ("B", 1):
                self.caption("#1 arrives: B delivers it, then #2 from the queue", 4)

        def on_token(fl):
            seq = fl.payload
            p = fl.dst
            self.hops += 1
            g = self.event(p, "recv", color=TOKEN)
            self.play_in_sim(FadeIn(g), duration=0.3)
            if self.hops == TOKEN_HOPS:
                return
            sent = bool(self.sendq[p])
            seq = self.transmit(p, seq, on_data, receive)
            # after a transmission the token leaves a little later, so its box does not cover the data boxes
            self.send(p, RING[p], f"token {seq}", TOKEN_TRAVEL, color=TOKEN, on_arrive=on_token, payload=seq, size=13,
                      dashed=True, after=0.2 if sent else 0.0)

        def originate(p, op):
            def f():
                self.sendq[p].append(op)
                self.play_in_sim(FadeIn(self.event(p, "local")), *self.set_panel(p, self.rows(p)), duration=0.4)
                if p == "C":
                    self.caption("A wants to deposit 50, C to add 10 % interest. Both updates wait in the Sendqueue", 5.5)
                    self.finish_caption()
            return f

        def start():
            self.caption("B holds the token, next number 1. Nothing to send: B passes the token on", 5)
            self.hops = 0
            self.send(TOKEN_AT, RING[TOKEN_AT], "token 1", TOKEN_TRAVEL, color=TOKEN, on_arrive=on_token, payload=1,
                      size=13, dashed=True)

        self.timeline([(t, originate(p, op)) for t, p, op in TOKEN_ORIGINATE] + [(TOKEN_START, start)])
        self.finish_caption()
        assert all(self.applied[p] == ["int", "dep"] for p in P), self.applied
        assert self.bal == {"A": 160, "B": 160, "C": 160}, self.bal
        self.caption("Every replica applies #1, then #2: interest, then deposit. 160 everywhere", 5)
        self.play(*[Indicate(self.panels[p], color=HPIYELLOW) for p in P])
        self.caption("Another order than with the sequencer, but the same at every replica: all that total order asks", 6)
        self.caption("No central bottleneck. But a sender waits for the token, and a lost token needs recovery", 6)
        self.finish_caption()
        self.wait(1)

    def transmit(self, p, seq, on_data, receive):
        """Token_received: transmit everything in Sendqueue, numbered from seq; returns the next number"""
        for op in self.sendq[p]:
            if seq == 1:
                self.caption("C has the token: it transmits its interest update with number 1 ...", 4)
            else:
                self.caption(f"A transmits its deposit with number {seq}", 3.5)
            g = self.event(p, "send", text=f"#{seq} {OPS[op][0]}", side=DOWN)
            # own message into its own DeliverQueue; its label above the line, the send label below
            anims = receive(p, op, seq, dx=0.3, side=UP)
            self.play_in_sim(FadeIn(g), *anims, *self.set_panel(p, self.rows(p)), duration=0.5)
            for d in [x for x in "ABC" if x != p]:
                self.send(p, d, f"#{seq} {OPS[op][0]}", TOKEN_DATA[(op, d)], on_arrive=on_data, payload=(op, seq),
                          size=13)
            seq += 1
            if p == "C":
                self.caption("... and passes the token on, now carrying 2", 3)
        self.sendq[p] = []
        self.play(*self.set_panel(p, self.rows(p)), run_time=0.3)
        return seq


# =====================================================================
# Scene 3: causality vs. physical timestamps
# =====================================================================

class Chat:
    """What each participant's screen shows, in display order"""

    def __init__(self, procs):
        self.screen = {p: [] for p in procs}
        self.wait = {p: [] for p in procs}


class CausalNotTime(SpaceTimeScene):
    """Question and reply in the wrong order; sorting by send time orders too much; with skewed
    clocks it orders wrongly"""
    speed = 1.6
    panel_x = 2.65

    def rows(self, p):
        r = [self.label(t, 15, color=WHITE) for t in self.chat.screen[p]] or [self.label("(empty)", 15, color=GREY_D)]
        for t in self.chat.wait[p]:
            r.append(self.label("waiting: " + t, 15, color=HOLD))
        return r

    def screen_frame(self):
        g = VGroup()
        for p in self.procs:
            g.add(self.label("screen", 12, color=GREY_D).move_to(self.panel_pos(p) + UP * 0.55, aligned_edge=LEFT))
        return g

    def show(self, p, text, dx=0.0, color=OK):
        self.chat.screen[p].append(text)
        g = self.event(p, "deliver", color=color, dx=dx)
        return [FadeIn(g), *self.set_panel(p, self.rows(p))]

    def chat_run(self, sends, hooks, sort_by_ts=False):
        """sends: (time, src, text, ts or None, {dst: travel}); hooks: key -> callable"""
        self.chat = Chat(self.procs)
        self.play(*[a for p in self.procs for a in self.set_panel(p, self.rows(p))], FadeIn(self.screen_frame()),
                  run_time=0.5)
        self.pending = {p: [] for p in self.procs}      # (ts, text) received, not shown (sort_by_ts)

        def on_arrive(fl):
            text, ts = fl.payload
            p = fl.dst
            g = self.event(p, "recv", color=MSG)
            self.play_in_sim(FadeIn(g), duration=0.3)
            if sort_by_ts:
                self.pending[p].append((ts, text))
                self.pending[p].sort()
                self.chat.wait[p] = [t for _, t in self.pending[p]]
                expect = hooks.get(("expect", p), set())
                anims, k = [], 0
                while self.pending[p] and all(e in self.chat.screen[p] or e == self.pending[p][0][1]
                                              for e in expect if self.ts_of[e] < self.pending[p][0][0]):
                    t = self.pending[p].pop(0)[1]
                    self.chat.wait[p] = [x for _, x in self.pending[p]]
                    anims += self.show(p, t, dx=0.3 * k)
                    k += 1
                if not anims:
                    anims = self.set_panel(p, self.rows(p))
                    self.wait_x = self.msc.clock
                self.play_in_sim(*anims, duration=0.5)
            else:
                self.play_in_sim(*self.show(p, text), duration=0.4)
            h = hooks.get(("recv", p, text))
            if h:
                h()

        def sender(src, text, ts, dsts):
            def f():
                g = self.event(src, "send", text=(f"ts {ts}" if ts is not None else None),
                               side=UP if src == "A" else DOWN, size=14)
                self.play_in_sim(FadeIn(g), *self.show(src, text), duration=0.4)
                lab = text if ts is None else f"{text} ts {ts}"
                for d, tr in dsts.items():
                    self.send(src, d, lab, tr, on_arrive=on_arrive, payload=(text, ts), size=13)
                h = hooks.get(("send", text))
                if h:
                    h()
            return f
        self.ts_of = {text: ts for t, src, text, ts, d in sends}
        self.timeline([(t, sender(s, text, ts, d)) for t, s, text, ts, d in sends])
        self.finish_caption()

    def script(self):
        title = self.title("Causality vs. timestamps", 26)
        self.caption("A chat group A, B, C. Each screen shows messages as they are delivered", 5)
        self.lines(["A", "B", "C"], animate=True)
        Q, OKm = "Lunch at 12?", "OK!"
        self.chat_run([(0.3, "A", Q, None, {"B": 0.7, "C": 2.9}), (1.5, "B", OKm, None, {"A": 0.7, "C": 0.8})], {
            ("recv", "B", Q): lambda: self.caption("B reads the question and replies", 3),
            ("send", OKm): lambda: self.caption("A's question is slow on its way to C", 3),
            ("recv", "C", OKm): lambda: self.caption("C sees the reply before the question", 3.5),
        })
        assert self.chat.screen["C"] == [OKm, Q], self.chat.screen
        self.caption("The reply was caused by the question: delivering it first confuses C", 5)
        self.caption("FIFO does not help: question and reply come from different senders", 4.5)
        self.caption("Total order does not promise it either: it asks for the same order everywhere, "
                     "not for cause before effect", 6.5)
        self.caption("Idea: sort the messages by their send time?", 3)
        self.finish_caption()

        # part 2: perfect clocks, but time is not causality
        self.clear_diagram(keep=[title])
        self.caption("Every message carries its send time; receivers show messages sorted by it. Clocks perfect", 6)
        self.lines(["A", "B", "C"], animate=True)
        mA, mC = "m_A: Lunch at 12?", "m_C: Train is late"
        self.chat_run([(0.3, "A", mA, 3, {"B": 2.2, "C": 1.9}), (0.8, "C", mC, 8, {"A": 0.8, "B": 0.6})], {
            ("expect", "B"): {mA, mC},
            ("recv", "B", mC): lambda: (self.caption("B gets C's message first. A's was sent earlier (3 < 8) and is "
                                                     "still underway: B must hold C's back", 6.5), self.finish_caption()),
            ("send", mC): lambda: self.caption("C sends after A's question left, but before it reached C: "
                                               "the question did not cause C's message", 6.5),
        }, sort_by_ts=True)
        self.caption("B waited for an order that nobody needs: the earlier message is not the cause of the later one", 6.5)
        self.caption("And how long should B wait? It cannot know what else is still underway", 5)
        self.finish_caption()

        # part 3: skewed clocks reverse cause and effect
        self.clear_diagram(keep=[title])
        self.caption("Worse: real clocks are not synchronised. Here C's clock is behind A's", 4.5)
        self.lines(["A", "B", "C"], animate=True)
        mA, mC = "m_A: Lunch at 12?", "m_C: OK!"
        self.chat_run([(0.3, "A", mA, 17, {"B": 2.4, "C": 0.7}), (1.3, "C", mC, 15, {"A": 0.9, "B": 0.7})], {
            ("expect", "B"): {mA, mC},
            ("recv", "C", mA): lambda: self.caption("C reads A's question at A's time 17 and replies, stamped "
                                                    "with its own clock: 15", 6),
        }, sort_by_ts=True)
        assert self.chat.screen["B"] == [mC, mA], self.chat.screen
        self.caption("B sorts by timestamp, 15 < 17: the reply comes first again. Cause and effect reversed", 6)
        self.caption("Physical time orders too much, and with skewed clocks, wrongly. We need an order that follows "
                     "the messages", 7)
        self.caption("That order is happened-before; logical clocks capture it", 4.5)
        self.finish_caption()
        self.wait(1)


# =====================================================================
# Model: view synchrony (slides "Messages and views ...", "View-synchronous group communication")
# =====================================================================

def view_verdict(deliver, install, survivors=("B", "C")):
    """deliver: {p: delivery time of m or None}; install: {p: time p installs the new view}.
    Allowed: nobody delivers m after the new view, and all survivors agree on m in the old view"""
    late = [p for p in survivors if deliver[p] is not None and deliver[p] > install[p]]
    in_old = {p: deliver[p] is not None and deliver[p] < install[p] for p in survivors}
    agree = len(set(in_old.values())) == 1
    return not late and agree, late, agree


VS_SEND, VS_CRASH, VS_INSTALL = 0.5, 0.9, 2.6
# the four cases of the slides (mcast_ordering.pdf, pages 7–10): travel of m to B and C, None = lost
VS_CASES = [({"B": None, "C": None}, "m reaches nobody", "as if A had crashed before sending"),
            ({"B": 1.0, "C": 1.4}, "B and C deliver m, then install {B, C}", "m belongs to view {A, B, C}"),
            ({"B": 2.6, "C": 2.9}, "B and C install {B, C}, then deliver m", "a message from the dead"),
            ({"B": 1.0, "C": 2.9}, "B delivers m before the view change, C after it", "B and C disagree")]


def vs_case(travel):
    deliver = {p: None if t is None else VS_SEND + t for p, t in travel.items()}
    return view_verdict(deliver, {"B": VS_INSTALL, "C": VS_INSTALL})


assert [vs_case(t)[0] for t, _, _ in VS_CASES] == [True, True, False, False]


class ViewSynchrony(SpaceTimeScene):
    """A multicasts m and crashes; four ways the delivery of m and the view change {B, C} can
    interleave; two allowed, two not"""
    speed = 1.6
    panel_x = 2.75

    def script(self):
        title = self.title("View synchrony: messages and views", 26)
        self.caption("A view: the members of the group, as everybody currently sees it. Here: view {A, B, C}", 6)
        self.lines(["A", "B", "C"], animate=True)
        self.play(FadeIn(self.view_band(["A", "B", "C"], "{A, B, C}", dx=0.15)))
        self.caption("A member crashes: the others install a new view without it. And messages still underway?", 6)
        self.finish_caption()
        snaps = []
        for k, (travel, what, why) in enumerate(VS_CASES):
            if k > 0:
                self.clear_diagram(keep=[title])
                self.lines(["A", "B", "C"], animate=False)
                self.add(self.view_band(["A", "B", "C"], "{A, B, C}", dx=0.15))
            ok, late, agree = vs_case(travel)
            verdict, box = self.replay(k, travel, what, why, ok)
            snaps.append((Group(*[m.copy() for m in self.mobjects if m is not title and m is not box]), ok))
        self.strip(title, snaps)
        self.caption("View synchrony: a message sent in a view is delivered in that view by all surviving members, "
                     "or by none", 7)
        self.caption("How do B and C reach case 2 instead of case 4? With the flush protocol: next video", 5.5)
        self.finish_caption()
        self.wait(1)

    def replay(self, k, travel, what, why, ok):
        self.caption(f"Case {k + 1}: A multicasts m and crashes. {what[0].upper() + what[1:]}", 5)

        def on_arrive(fl):
            p = fl.dst
            installed = self.sim_time > VS_INSTALL
            g = self.event(p, "deliver", color=BAD if installed else OK, text="m", side=DOWN if p == "C" else UP,
                           text_color=BAD if installed else OK)
            self.play_in_sim(FadeIn(g), duration=0.4)

        def send():
            self.play_in_sim(FadeIn(self.event("A", "send", text="m", side=UP)), duration=0.3)
            for p, t in travel.items():
                self.send("A", p, "m", t if t is not None else 1.0, on_arrive=on_arrive, lose=t is None, size=14)

        def crash():
            self.play_in_sim(*self.msc.crash("A"), duration=0.5)

        def install():
            self.play_in_sim(FadeIn(self.view_band(["B", "C"], "{B, C}")), duration=0.5)

        self.timeline([(VS_SEND, send), (VS_CRASH, crash), (VS_INSTALL, install)])
        self.finish_caption()
        mark = "✓ allowed" if ok else "✗ not allowed"
        box = VGroup(self.label(f"case {k + 1}", 16, color=GREY_B), self.label(mark, 20, color=OK if ok else BAD),
                     self.label(why, 16, color=OK if ok else BAD)).arrange(DOWN, aligned_edge=LEFT, buff=0.1)
        box.move_to(self.panel_pos("B"), aligned_edge=LEFT)
        self.play(FadeIn(box))
        self.caption(f"{'Fine' if ok else 'Not allowed'}: {why}", 3.5)
        self.finish_caption()
        return ok, box

    def strip(self, title, snaps):
        self.clear_diagram(keep=[title])
        thumbs = Group()
        for k, (g, ok) in enumerate(snaps):
            t = g.copy().scale(0.45)
            lab = self.label(f"case {k + 1}: {'✓ allowed' if ok else '✗ not allowed'}", 18, color=OK if ok else BAD)
            thumbs.add(Group(t, lab.next_to(t, DOWN, 0.1)))
        thumbs.arrange_in_grid(2, 2, buff=(0.8, 0.3)).next_to(title, DOWN, 0.3).set_x(0)
        self.play(LaggedStart(*[FadeIn(t) for t in thumbs], lag_ratio=0.3), run_time=2)


# =====================================================================
# Scene 7b: the flush protocol
# =====================================================================

FL_M0 = (0.5, {"B": 0.6, "C": 0.7})
FL_M = (1.6, {"B": 0.6, "C": None})         # None: lost, A crashes
FL_CRASH, FL_CHANGE = 1.9, 2.8
FL_FWD = (3.0, 0.8)                          # B forwards m to C: time, travel
FL_FLUSH = {"B": (3.1, 0.8), "C": (3.0, 0.7)}    # flush to the other survivor: time, travel


class ViewSyncFlush(SpaceTimeScene):
    """Before installing {B, C}, B and C forward the unstable messages of the old view and send
    "flush"; a member installs the new view once it has a flush from every member of it"""
    speed = 1.5
    panel_x = 2.75

    def rows(self, p):
        r = [self.label(f"view {self.view[p]}", 16, color=HPILILAC)]
        if self.unstable[p]:
            r.append(self.label("unstable: " + ", ".join(self.unstable[p]), 16, color=HOLD))
        r.append(self.label("delivered: " + (", ".join(self.delivered[p]) or "–"), 16, color=OK))
        if self.flushes[p]:
            r.append(self.label("flush from: " + ", ".join(sorted(self.flushes[p])), 16, color=GREY_A))
        return r

    def script(self):
        self.title("View synchrony: the flush protocol", 26)
        P = ["A", "B", "C"]
        self.view = {p: "{A, B, C}" for p in P}
        self.unstable = {p: [] for p in P}
        self.delivered = {p: [] for p in P}
        self.flushes = {p: set() for p in P}
        self.deliver_t, self.install_t = {}, {}
        self.caption("View {A, B, C}. Members keep each message of the view until it is stable", 5)
        self.lines(P, animate=True)
        self.play(FadeIn(self.view_band(P, "{A, B, C}", dx=0.15)),
                  *[a for p in "BC" for a in self.set_panel(p, self.rows(p))], run_time=0.6)
        self.caption("Stable: every member has received it. Members learn that from acknowledgements", 5)
        self.finish_caption()

        def on_data(fl):
            m, p = fl.payload, fl.dst
            self.delivered[p].append(m)
            self.deliver_t[(p, m)] = self.sim_time
            if m == "m":
                self.unstable[p].append(m)
            g = self.event(p, "deliver", color=OK, text=m, side=DOWN if p == "C" else UP, text_color=OK)
            self.play_in_sim(FadeIn(g), *self.set_panel(p, self.rows(p)), duration=0.4)
            if (p, m) == ("C", "m0"):
                self.caption("m0 has reached everybody: stable. Nobody needs to keep it for others", 4.5)
            if (p, m) == ("C", "m"):
                self.caption("C delivers m: still in view {A, B, C}", 3.5)

        def on_flush(fl):
            src, p = fl.payload, fl.dst
            self.flushes[p].add(src)
            g = self.event(p, "recv", color=HPILILAC)
            self.play_in_sim(FadeIn(g), *self.set_panel(p, self.rows(p)), duration=0.4)
            if self.flushes[p] >= {"B", "C"} - {p}:
                self.view[p] = "{B, C}"
                self.unstable[p] = []
                self.install_t[p] = self.sim_time
                if p == "B":
                    self.caption("A member installs the new view once it has a flush from every other member of it", 6)
                self.play_in_sim(FadeIn(self.view_band([p], "{B, C}", dx=0.12)), *self.set_panel(p, self.rows(p)), duration=0.5)

        def multicast(m, travel):
            def f():
                self.play_in_sim(FadeIn(self.event("A", "send", text=m, side=UP)), duration=0.3)
                for p, t in travel.items():
                    self.send("A", p, m, t if t is not None else 1.0, on_arrive=on_data, payload=m, lose=t is None, size=14)
                if m == "m":
                    self.caption("A multicasts m. It reaches B; the copy to C is lost, and A crashes", 5)
            return f

        def crash():
            self.play_in_sim(*self.msc.crash("A"), duration=0.5)
            self.finish_caption()

        def change():
            self.caption("B and C detect the crash and start the change to view {B, C}. They stop sending new messages", 6.5)
            self.play_in_sim(*[FadeIn(self.event(p, "local")) for p in "BC"],
                      FadeIn(self.label("view change", 14, color=HPILILAC).next_to([self.msc.clock, self.y("B"), 0],
                                                                                   UP, 0.12)), duration=0.4)
            self.finish_caption()

        def forward():
            assert self.unstable["B"] == ["m"] and "m" not in self.delivered["C"]
            self.caption("Each sends its unstable messages of the old view to the others: B forwards m to C. "
                         "m0 is stable: not forwarded", 7)
            self.send("B", "C", "m", FL_FWD[1], on_arrive=on_data, payload="m", size=14, tag="m (forwarded)", tag_side=-1, tag_at=0.3)

        def flush(p):
            def f():
                q = "C" if p == "B" else "B"
                if p == "C":
                    self.caption("C has no unstable messages. It sends 'flush' at once: I have sent you all I have "
                                 "from {A, B, C}", 7)
                else:
                    self.caption("B sends its flush after m. On the FIFO channel to C it arrives after m", 5.5)
                self.send(p, q, "flush", FL_FLUSH[p][1], color=HPILILAC, on_arrive=on_flush, payload=p, size=13,
                          dashed=True)
            return f

        self.timeline([(FL_M0[0], multicast("m0", FL_M0[1])), (FL_M[0], multicast("m", FL_M[1])),
                       (FL_CRASH, crash), (FL_CHANGE, change), (FL_FWD[0], forward),
                       (FL_FLUSH["C"][0], flush("C")), (FL_FLUSH["B"][0], flush("B"))])
        self.finish_caption()
        deliver = {p: self.deliver_t.get((p, "m")) for p in "BC"}
        ok, late, agree = view_verdict(deliver, self.install_t)
        assert ok and deliver["C"] < self.install_t["C"], (deliver, self.install_t)
        self.caption("Result: case 2 of the previous video. Both delivered m in view {A, B, C}, then installed {B, C}", 6.5)
        self.caption("The flush works as a marker on each channel: before it, the old view; after it, the new one", 6)
        self.caption("The distributed snapshot protocol, later in the course, uses the same marker idea", 5)
        self.finish_caption()
        self.wait(1)
