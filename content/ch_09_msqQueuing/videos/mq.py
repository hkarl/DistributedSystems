"""Message queuing and Kafka videos for ch_09: consumer groups, offset commit (at most once /
at least once), partition replication with committed messages and a failing leader, and a
RabbitMQ topic exchange.

Scene plan: mq_scenes.org (scenes 1-4). Records and messages orange, acknowledgements green,
offsets and commits blue, losses red. Who gets which record, which records are lost or
processed twice, the committed mark and the routing table come from the small models below
and are asserted.

Render (480p while scenes change; -qh only for the final version):
    manim -ql mq.py ConsumerGroups OffsetCommit KafkaReplication RabbitTopicExchange
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/mq/480p15
"""
from manim import *

from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent))
from graphscene import *


# =====================================================================
# Models
# =====================================================================

PARTS = ["P0", "P1", "P2", "P3"]
GROUPS = {"A": {"C1": ["P0", "P3"], "C2": ["P1", "P2"]},                     # slide figure
          "B": {"C3": ["P0"], "C4": ["P3"], "C5": ["P1"], "C6": ["P2"]}}


def deliver(groups, records):
    """record -> partition round-robin; per group the one consumer that owns the partition"""
    out = {c: [] for g in groups.values() for c in g}
    for k, r in enumerate(records):
        p = PARTS[k % len(PARTS)]
        for mem in groups.values():
            owners = [c for c, ps in mem.items() if p in ps]
            assert len(owners) == 1
            out[owners[0]].append(r)
    return out


REC1 = [f"r{i}" for i in range(8)]
CG1 = deliver(GROUPS, REC1)
assert CG1 == {"C1": ["r0", "r3", "r4", "r7"], "C2": ["r1", "r2", "r5", "r6"], "C3": ["r0", "r4"],
               "C4": ["r3", "r7"], "C5": ["r1", "r5"], "C6": ["r2", "r6"]}
GROUPS2 = {"A": {"C1": PARTS[:]}, "B": GROUPS["B"]}                          # C2 has left group A
REC2 = [f"r{i}" for i in range(8, 12)]
CG2 = deliver(GROUPS2, REC2)
assert CG2["C1"] == REC2


def offset_run(commit_first, committed=4, batch=(4, 5, 6), processed_before_crash=None, log_end=10):
    """One consumer fetches a batch, crashes; a second one restarts at the committed offset.
    Returns (records never processed, records processed twice, restart offset)."""
    if commit_first:
        committed = batch[-1] + 1
    done1 = list(processed_before_crash)
    restart = committed
    done2 = list(range(restart, log_end))
    never = [r for r in batch if r not in done1 and r not in done2]
    twice = [r for r in done1 if r in done2]
    return never, twice, restart


AMO = offset_run(True, processed_before_crash=[4])          # commit before processing
ALO = offset_run(False, processed_before_crash=[4, 5])      # commit after processing
assert AMO == ([5, 6], [], 7)
assert ALO == ([], [4, 5], 4)


def replication():
    """Leader B1, followers B2, B3, acks=all; returns the committed mark after each step"""
    logs = {"B1": [], "B2": [], "B3": []}
    isr = ["B1", "B2", "B3"]
    marks = []

    def mark():
        return min(len(logs[b]) for b in isr)
    for m in ("m1", "m2"):
        for b in logs:
            logs[b].append(m)
        marks.append(mark())
    logs["B1"].append("m3"); logs["B2"].append("m3"); marks.append(mark())      # B3 lags
    isr.remove("B3"); marks.append(mark())                                         # out of ISR
    logs["B1"].append("m4"); logs["B2"].append("m4"); marks.append(mark())
    logs["B1"].append("m5"); marks.append(mark())                                  # only leader
    electable = [b for b in isr if b != "B1"]
    lost = logs["B1"][mark():]
    return marks, electable, lost, logs


REPL_MARKS, REPL_ELECTABLE, REPL_LOST, REPL_LOGS = replication()
assert REPL_MARKS == [1, 2, 2, 3, 4, 4] and REPL_ELECTABLE == ["B2"] and REPL_LOST == ["m5"]


def topic_match(pattern, key):
    """RabbitMQ topic binding: words separated by dots, * = exactly one word (no # here)"""
    p, k = pattern.split("."), key.split(".")
    return len(p) == len(k) and all(a == "*" or a == b for a, b in zip(p, k))


BINDINGS = {"Q1": ["*.key1.*"], "Q2": ["topic1.*.*", "topic2.notkey.*"]}     # slide figure
QUEUE_CONSUMERS = {"Q1": ["C1"], "Q2": ["C2", "C3"]}
KEYS = ["topic1.key1.a", "topic2.key1.b", "topic2.notkey.c", "topic1.x.d", "topic3.y.e", "topic2.notkey.f"]


def route(keys):
    rr = {q: 0 for q in QUEUE_CONSUMERS}
    out = []
    for k in keys:
        qs = [q for q, ps in BINDINGS.items() if any(topic_match(p, k) for p in ps)]
        cs = []
        for q in qs:
            cons = QUEUE_CONSUMERS[q]
            cs.append(cons[rr[q] % len(cons)])
            rr[q] += 1
        out.append((k, qs, cs))
    return out


ROUTES = route(KEYS)
assert [r[1:] for r in ROUTES] == [(["Q1", "Q2"], ["C1", "C2"]), (["Q1"], ["C1"]), (["Q2"], ["C3"]),
                                   (["Q2"], ["C2"]), ([], []), (["Q2"], ["C3"])]


# =====================================================================
# Scene 1: consumer groups
# =====================================================================

CG_POS = {"P0": (-3.3, 1.6), "P3": (-1.7, 1.6), "P1": (1.0, 1.6), "P2": (2.6, 1.6),
          "C1": (-5.2, -0.8), "C2": (-3.6, -0.8), "C3": (-1.2, -0.8), "C4": (0.4, -0.8),
          "C5": (2.0, -0.8), "C6": (3.6, -0.8)}


class ConsumerGroups(GraphScene):
    """Each record to exactly one consumer per group; rebalancing; load balancing vs broadcast"""
    msg_time = 1.0

    def script(self):
        self.title_mob = self.title("Kafka: consumer groups")
        self.setup_graph()
        prod = self.box("Producer", (-0.35, 3.0), color=REC)
        parts = {p: self.box(p, CG_POS[p], width=0.8) for p in PARTS}
        s1 = SurroundingRectangle(VGroup(parts["P0"], parts["P3"]), buff=0.4, color=GREY_B, stroke_width=2)
        s2 = SurroundingRectangle(VGroup(parts["P1"], parts["P2"]), buff=0.4, color=GREY_B, stroke_width=2)
        s1l = self.label("Server 1", 16, color=GREY_B).next_to(s1, LEFT, 0.15)
        s2l = self.label("Server 2", 16, color=GREY_B).next_to(s2, RIGHT, 0.15)
        cons = {c: self.box(c, CG_POS[c], color=GREY_B) for c in GROUPS["A"] | GROUPS["B"]}
        ga = DashedVMobject(SurroundingRectangle(VGroup(cons["C1"], cons["C2"]), buff=0.18, color=HPIBLUE))
        gb = DashedVMobject(SurroundingRectangle(VGroup(*[cons[c] for c in ("C3", "C4", "C5", "C6")]),
                                                 buff=0.18, color=HPITEAL))
        gal = self.label("Group A", 17, color=HPIBLUE).next_to(ga, LEFT, 0.12)
        gbl = self.label("Group B", 17, color=HPITEAL).next_to(gb, RIGHT, 0.12)
        self.assign = {g: {p: c for c, ps in mem.items() for p in ps} for g, mem in GROUPS.items()}
        lines = VGroup(*[self.link(p, c) for g in self.assign.values() for p, c in g.items()])
        self.got = {c: [] for c in cons}
        self.got_lbl = {c: self.label(" ", 14, color=REC).next_to(cons[c], DOWN, 0.4) for c in cons}
        self.part_lbl = {p: self.label(" ", 14, color=REC).next_to(parts[p], DOWN, 0.12) for p in PARTS}
        self.in_part = {p: [] for p in PARTS}

        self.caption("A topic with four partitions on two servers, as on the slide", 3.5)
        self.play(FadeIn(prod), *[FadeIn(m) for m in parts.values()], Create(s1), Create(s2),
                  FadeIn(s1l), FadeIn(s2l))
        self.caption("Six consumers in two groups. Inside a group, each partition belongs to one consumer", 5)
        self.play(*[FadeIn(m) for m in cons.values()], Create(ga), Create(gb), FadeIn(gal), FadeIn(gbl),
                  Create(lines))
        self.finish_caption()

        self.caption("The producer appends records r0, r1, ... to the partitions in turn", 4)
        for k in range(4):
            self.produce(k, REC1[k], after=0.0)
            self.run()
        self.caption("Each record reaches exactly one consumer in group A and one in group B", 4.5)
        for k in range(4, 8):
            self.produce(k, REC1[k], after=0.5 * (k - 4))
        self.run()
        self.finish_caption()
        assert self.got == CG1
        self.counter = self.label("8 records: 8 deliveries in group A, 8 in group B", 18, color=GREY_A
                                  ).move_to([-0.35, -2.7, 0])
        self.caption("Group A shares the work between 2 consumers, group B between 4", 4)
        self.play(FadeIn(self.counter))
        self.finish_caption()

        # rebalancing
        self.caption("C2 leaves group A. Kafka rebalances: C1 takes over P1 and P2", 4.5)
        new_lines = VGroup(*[self.link(p, "C1") for p in ("P1", "P2")])
        old = [self.links[frozenset((p, "C2"))] for p in ("P1", "P2")]
        self.play(FadeOut(cons["C2"]), FadeOut(self.got_lbl["C2"]), *[FadeOut(l) for l in old],
                  FadeOut(self.counter))
        self.play(Create(new_lines))
        self.assign["A"] = {p: "C1" for p in PARTS}
        self.finish_caption()
        self.caption("The next records of group A all go to C1; group B is not affected", 4.5)
        for k, r in enumerate(REC2):
            self.produce(8 + k, r, after=0.5 * k)
        self.run()
        self.finish_caption()
        assert self.got["C1"] == CG1["C1"] + CG2["C1"]
        self.spectrum()
        self.wait(0.5)

    def produce(self, k, r, after):
        p = PARTS[k % 4]
        self.send(REC, r, "Producer", p, after=after, payload=(p, r), on_arrive=lambda fl: self.stored(*fl.payload))

    def stored(self, p, r):
        self.in_part[p].append(r)
        txt = " ".join(self.in_part[p][-3:])
        self.play_in_sim(Transform(self.part_lbl[p], self.label(txt, 14, color=REC)
                                   .next_to(self.nodes[p], DOWN, 0.12)), duration=0.3)
        for g in ("A", "B"):
            c = self.assign[g][p]
            self.send(REC, r, p, c, after=0.1, payload=(c, r), on_arrive=lambda fl: self.consumed(*fl.payload))

    def consumed(self, c, r):
        self.got[c].append(r)
        lines = [" ".join(self.got[c][i:i + 4]) for i in range(0, len(self.got[c]), 4)]
        new = VGroup(*[self.label(l, 14, color=REC) for l in lines]).arrange(DOWN, buff=0.06)
        new.next_to(self.nodes[c], DOWN, 0.4)
        self.play_in_sim(Transform(self.got_lbl[c], new), duration=0.3)

    def spectrum(self):
        self.caption("Two extremes of the same mechanism", 2.5)
        self.clear_all()
        self.finish_caption()
        for side, x0, one_group in (("L", -3.6, True), ("R", 3.2, False)):
            self.box(f"T{side}", (x0, 1.6), text="topic", color=GREY_B, width=1.4)
            for k in range(3):
                self.box(f"{side}c{k}", (x0 - 2.0 + 2.0 * k, -0.9), text=f"C{k + 1}")
            cs = VGroup(*[self.nodes[f"{side}c{k}"] for k in range(3)])
            if one_group:
                frames = VGroup(DashedVMobject(SurroundingRectangle(cs, buff=0.18, color=HPIBLUE)))
                head = "one group: load balancing"
            else:
                frames = VGroup(*[DashedVMobject(SurroundingRectangle(c, buff=0.12, color=HPITEAL)) for c in cs])
                head = "a group each: broadcast"
            hl = self.label(head, 19, color=WHITE).move_to([x0, 2.55, 0])
            lines = VGroup(*[self.link(f"T{side}", f"{side}c{k}") for k in range(3)])
            self.play(FadeIn(self.nodes[f"T{side}"]), FadeIn(cs), Create(frames), Create(lines), FadeIn(hl),
                      run_time=0.8)
        self.caption("All consumers in one group: every record is processed once, by one of them", 5)
        for k in range(3):
            self.send(REC, f"r{k}", "TL", f"Lc{k}", after=0.5 * k)
        self.run()
        self.finish_caption()
        self.caption("Every consumer in its own group: every consumer gets every record", 4.5)
        for k in range(3):
            self.send(REC, "r0", "TR", f"Rc{k}")
        self.run()
        self.finish_caption()
        self.caption("Groups as logical subscribers: pub/sub between groups, load balancing inside", 5)
        self.finish_caption()


# =====================================================================
# Scene 2: offset commit
# =====================================================================

OC_LEFT = np.array([-3.4, 1.7, 0])
OC_W = 0.62


class OffsetCommit(GraphScene):
    """Commit before processing: records lost; commit after processing: records twice"""
    msg_time = 1.1

    def script(self):
        self.title_mob = self.title("Kafka consumers: when to commit the offset?")
        self.caption("One partition, records 0 to 9. Kafka stores how far the group has consumed: the committed offset", 6)
        self.layout(show=True)
        self.finish_caption()
        self.caption("Commit first, then process?", 2.5)
        self.finish_caption()
        self.one_run(commit_first=True)
        self.caption("Second try: process first, then commit?", 3)
        self.clear_all()
        self.layout(show=False)
        self.finish_caption()
        self.one_run(commit_first=False)
        self.summary()
        self.wait(0.5)

    def layout(self, show):
        self.setup_graph()
        self.row = Cells(self, OC_LEFT, w=OC_W, h=0.5, size=17)
        for k in range(10):
            self.row.make(str(k))
        frame = self.box("Kafka", OC_LEFT + RIGHT * 5 * OC_W, text=" ", width=10 * OC_W + 0.5, height=1.15)
        frame[0].set_stroke(GREY_D, 2).set_fill(opacity=0)
        flabel = self.label("partition", 16, color=GREY_B).next_to(frame, LEFT, 0.15)
        self.committed = 4
        self.marker = self.mark_mob(4)
        c1 = self.box("C1", (-3.2, -1.2), color=GREY_B)
        c2 = self.box("C2", (2.8, -1.2), color=GREY_B)
        c2.set_opacity(0.3)
        self.state = {k: 0 for k in range(10)}
        for k in range(4):
            self.state[k] = 1
            self.row.cells[k][0].set_fill(ACK, 0.35)
        self.c1_lbl = self.label("idle", 16, color=GREY_A).next_to(c1, DOWN, 0.15)
        self.c2_lbl = self.label("idle", 16, color=GREY_A).next_to(c2, DOWN, 0.15).set_opacity(0.3)
        legend = self.label("green: processed", 15, color=ACK).move_to([4.9, 2.9, 0])
        anims = [FadeIn(self.row), Create(frame[0]), FadeIn(flabel), FadeIn(self.marker), FadeIn(c1), FadeIn(c2),
                 FadeIn(legend), FadeIn(self.c1_lbl), FadeIn(self.c2_lbl)]
        self.play(*anims)
        if show:
            self.caption("Consumer C1 has processed 0 to 3: committed offset 4, the next record to read", 5)

    def mark_mob(self, k):
        x = self.row.edge_x(k)
        tri = Triangle(color=OFF, fill_color=OFF, fill_opacity=1).scale(0.1).rotate(PI).move_to([x, OC_LEFT[1] + 0.5, 0])
        txt = self.label(f"committed: {k}", 16, color=OFF).next_to(tri, UP, 0.05)
        return VGroup(tri, txt)

    def move_mark(self, k):
        self.committed = k
        self.play_in_sim(Transform(self.marker, self.mark_mob(k)), duration=0.5)

    def colour(self, k, color, opacity=0.45):
        self.play_in_sim(self.row.cells[k][0].animate.set_fill(color, opacity), duration=0.4)

    def one_run(self, commit_first):
        never, twice, restart = AMO if commit_first else ALO
        self.caption("C1 fetches the next batch from offset 4: records 4, 5, 6", 3.5)
        self.send(OFF, "fetch from 4", "C1", "Kafka")
        self.run()
        self.send(REC, "4 5 6", "Kafka", "C1")
        self.run()
        self.finish_caption()
        if commit_first:
            self.caption("C1 commits offset 7 at once, then starts processing", 3.5)
            self.send(OFF, "commit 7", "C1", "Kafka", on_arrive=lambda fl: self.move_mark(7))
            self.run()
            self.processed("C1", [4])
        else:
            self.caption("C1 processes 4 and 5; it will commit when the batch is done", 4)
            self.processed("C1", [4, 5])
        self.finish_caption()
        self.caption("C1 crashes", 2)
        self.play(Create(Cross(self.nodes["C1"], stroke_color=BAD, stroke_width=6)), self.nodes["C1"].animate.set_opacity(0.4))
        self.finish_caption()
        assert self.committed == restart
        self.caption(f"C2 takes over and asks Kafka where to start: offset {restart}", 3.5)
        self.play(self.nodes["C2"].animate.set_opacity(1), self.c2_lbl.animate.set_opacity(1))
        self.send(OFF, f"fetch from {restart}", "C2", "Kafka")
        self.run()
        self.send(REC, " ".join(str(k) for k in range(restart, 10)), "Kafka", "C2")
        self.run()
        self.finish_caption()
        self.processed("C2", list(range(restart, 10)))
        got_never = [k for k in range(10) if self.state[k] == 0]
        got_twice = [k for k in range(10) if self.state[k] == 2]
        assert (got_never, got_twice) == (never, twice)
        if commit_first:
            self.caption("Records 5 and 6 were never processed: at most once", 4)
            note = self.label("never processed", 16, color=BAD)
            note.next_to(VGroup(self.row.cells[5], self.row.cells[6]), DOWN, 0.45)
        else:
            self.caption("Records 4 and 5 were processed twice: at least once", 4)
            note = self.label("processed twice", 16, color=REC)
            note.next_to(VGroup(self.row.cells[4], self.row.cells[5]), DOWN, 0.45)
        self.play(FadeIn(note))
        self.finish_caption()

    def processed(self, c, ks):
        lbl = self.c1_lbl if c == "C1" else self.c2_lbl
        for k in ks:
            self.state[k] += 1
            col = ACK if self.state[k] == 1 else REC
            new = self.label(f"processed {k}", 16, color=GREY_A).next_to(self.nodes[c], DOWN, 0.15)
            self.play(self.row.cells[k][0].animate.set_fill(col, 0.5), Transform(lbl, new), run_time=0.5)

    def summary(self):
        self.caption("Neither order gives exactly once; Kafka lets the application choose", 4.5)
        self.clear_all()
        rows = VGroup(
            self.label("commit, then process: a crash loses records (at most once)", 21, color=BAD),
            self.label("process, then commit: a crash repeats records (at least once)", 21, color=REC),
        ).arrange(DOWN, aligned_edge=LEFT, buff=0.4).move_to([0, 0.9, 0])
        self.play(LaggedStart(*[FadeIn(r) for r in rows], lag_ratio=0.4))
        self.finish_caption()
        last = VGroup(
            self.label("output and offset in one atomic write: looks like exactly once", 21, color=GREY_A),
            self.label("only because both share their fate; delivery is still at least once", 21, color=GREY_A),
        ).arrange(DOWN, aligned_edge=LEFT, buff=0.15).next_to(rows, DOWN, 0.4, aligned_edge=LEFT)
        self.caption("A way out? Write the output and the offset together, in one atomic step", 4.5)
        self.play(FadeIn(last[0]))
        self.caption("For example a stream from one topic into another, in one transaction", 4)
        self.finish_caption()
        self.caption("That only looks like exactly once: output and offset share their fate, both are stored or both are lost", 7)
        self.play(FadeIn(last[1]))
        self.caption("Records may still arrive twice; the store hides the repeats. Exactly-once delivery stays impossible", 6.5)
        self.finish_caption()


# =====================================================================
# Scene 3: replication, committed messages, failing leader
# =====================================================================

BROKER_Y = {"B1": 1.6, "B2": 0.3, "B3": -1.0}
LOG_LEFT_X = -2.9
LOG_W = 0.62


class KafkaReplication(GraphScene):
    """ISR, committed mark, follower drops out, leader fails, only an in-sync follower is electable"""
    msg_time = 1.0

    def script(self):
        self.title_mob = self.title("Kafka: replicated partition, committed messages")
        self.setup_graph()
        prod = self.box("Producer", (-5.9, 0.3), color=REC)
        self.logs = {}
        self.roles = {}
        for b, y in BROKER_Y.items():
            self.box(b, (-3.7, y), color=GREY_B)
            self.logs[b] = Cells(self, [LOG_LEFT_X, y, 0], w=LOG_W, h=0.46, size=16)
            self.roles[b] = self.label("leader" if b == "B1" else "follower", 14, color=GREY_B
                                       ).next_to(self.nodes[b], DOWN, 0.06)
        self.isr = ["B1", "B2", "B3"]
        self.isr_lbl = self.isr_text()
        self.mark = 0
        self.mark_mob = self.mark_line(0)
        self.read_lbl = self.read_text()
        self.acks = self.label("producer waits for all in-sync replicas", 16, color=GREY_A
                               ).move_to([4.2, 1.15, 0])
        self.caption("Partition P0 on three brokers: B1 leads, B2 and B3 follow", 4)
        self.play(FadeIn(prod), *[FadeIn(self.nodes[b]) for b in BROKER_Y], *[FadeIn(r) for r in self.roles.values()])
        self.caption("In-sync replicas (ISR): the followers that keep up with the leader", 4)
        self.play(FadeIn(self.isr_lbl), FadeIn(self.acks), FadeIn(self.mark_mob), FadeIn(self.read_lbl))
        self.finish_caption()

        self.caption("The producer sends m1 to the leader", 2.5)
        self.write("m1")
        self.caption("The followers fetch it from the leader, like consumers", 3.5)
        self.replicate("m1", ["B2", "B3"])
        self.caption("All in-sync replicas have m1: committed. Only now consumers can read it, and the producer gets its ack", 6)
        self.commit(1)
        self.finish_caption()
        self.write("m2")
        self.replicate("m2", ["B2", "B3"])
        self.commit(2)
        assert self.mark == REPL_MARKS[1]

        self.caption("B3 becomes slow and stops fetching", 2.5)
        self.play(self.nodes["B3"].animate.set_opacity(0.45))
        self.write("m3")
        self.replicate("m3", ["B2"])
        assert self.mark == REPL_MARKS[2]
        self.caption("m3 is on B1 and B2, not on B3: not committed yet; the producer waits", 4.5)
        self.wait(1.0)
        self.finish_caption()
        self.caption("B3 has fallen too far behind: it is removed from the ISR. Now m3 counts as committed", 5.5)
        self.isr.remove("B3")
        self.play(Transform(self.isr_lbl, self.isr_text()),
                  Transform(self.roles["B3"], self.label("out of sync", 14, color=BAD).move_to(self.roles["B3"])))
        self.commit(3)
        assert self.mark == REPL_MARKS[3]
        self.finish_caption()
        self.write("m4")
        self.replicate("m4", ["B2"])
        self.commit(4)
        assert self.mark == REPL_MARKS[4]

        self.caption("m5 reaches the leader B1, then B1 crashes before B2 has fetched it", 4.5)
        self.write("m5")
        self.play(Create(Cross(self.nodes["B1"], stroke_color=BAD, stroke_width=6)),
                  self.nodes["B1"].animate.set_opacity(0.4), self.logs["B1"].animate.set_opacity(0.4),
                  Transform(self.roles["B1"], self.label("crashed", 14, color=BAD).move_to(self.roles["B1"])))
        self.finish_caption()
        assert self.mark == REPL_MARKS[5]
        self.caption("A new leader must have every committed message: only an in-sync follower qualifies", 5)
        self.play(Indicate(self.isr_lbl, color=ACK))
        self.finish_caption()
        assert REPL_ELECTABLE == ["B2"]
        self.caption("B2 becomes leader. B3 cannot: it lacks the committed m3 and m4", 4.5)
        self.play(Transform(self.roles["B2"], self.label("leader", 14, color=ACK).move_to(self.roles["B2"])),
                  Indicate(self.nodes["B2"][0], color=ACK))
        self.isr.remove("B1")
        self.play(Transform(self.isr_lbl, self.isr_text()))
        self.finish_caption()
        lost = self.logs["B1"].cells[4]
        self.caption("m5 is lost. It was never committed: no consumer has seen it, the producer has no ack", 5.5)
        self.play(Create(Cross(lost, stroke_color=BAD, stroke_width=4)))
        self.finish_caption()
        assert REPL_LOST == ["m5"]
        self.caption("So the producer sends m5 again, now to B2", 3.5)
        self.write("m5", leader="B2")
        self.commit(5, leader="B2")
        self.finish_caption()
        self.caption("Fault tolerance as long as one in-sync replica survives", 3.5)
        self.finish_caption()
        self.wait(0.5)

    def isr_text(self):
        return self.label("ISR: " + ", ".join(self.isr), 20, color=GREY_A).move_to([4.2, 2.1, 0])

    def mark_line(self, k):
        x = LOG_LEFT_X + LOG_W * k
        ln = DashedLine([x, 2.15, 0], [x, -1.5, 0], color=OFF, stroke_width=3)
        txt = self.label("committed", 15, color=OFF).next_to(ln, DOWN, 0.06)
        return VGroup(ln, txt)

    def read_text(self):
        msgs = " ".join(f"m{i + 1}" for i in range(self.mark)) or "-"
        return self.label(f"consumers can read: {msgs}", 16, color=GREY_A).move_to([4.2, 0.4, 0])

    def write(self, m, leader="B1"):
        self.send(REC, m, "Producer", leader, on_arrive=lambda fl: self.append(leader, m))
        self.run()

    def append(self, b, m):
        cell = self.logs[b].make(m)
        self.play_in_sim(FadeIn(cell, shift=LEFT * 0.15), duration=0.3)

    def replicate(self, m, followers):
        for b in followers:
            self.send(REC, m, "B1", b, payload=b, on_arrive=lambda fl: self.append(fl.payload, m))
        self.run()

    def commit(self, k, leader="B1"):
        assert k == min(len(self.logs[b].cells) for b in self.isr)
        self.mark = k
        self.play(Transform(self.mark_mob, self.mark_line(k)), Transform(self.read_lbl, self.read_text()),
                  run_time=0.6)
        self.send(ACK, f"ack m{k}", leader, "Producer")
        self.run()


# =====================================================================
# Scene 4: RabbitMQ topic exchange
# =====================================================================

class RabbitTopicExchange(GraphScene):
    """Bindings select queues; round robin among the consumers of one queue; unroutable dropped"""
    msg_time = 1.0

    def script(self):
        self.title_mob = self.title("RabbitMQ: topic exchange, queues, consumers")
        self.setup_graph()
        self.box("Producer", (-5.9, 0.0), color=REC)
        x = self.node("X", (-3.4, 0.0), text="exchange", r=0.62, size=16)
        xl = self.label("type = topic", 15, color=GREY_B).next_to(x, DOWN, 0.1)
        self.box("Q1", (0.6, 1.7), text=" ", width=2.2, height=0.6)
        self.box("Q2", (0.6, -1.7), text=" ", width=2.2, height=0.6)
        q1l = self.label("Q1", 17, color=GREY_A).next_to(self.nodes["Q1"], UP, 0.08)
        q2l = self.label("Q2", 17, color=GREY_A).next_to(self.nodes["Q2"], UP, 0.08)
        for c, y in (("C1", 1.7), ("C2", -0.9), ("C3", -2.4)):
            self.box(c, (4.0, y))
        lines = VGroup(self.link("Producer", "X"), self.link("X", "Q1"), self.link("X", "Q2"),
                       self.link("Q1", "C1"), self.link("Q2", "C2"), self.link("Q2", "C3"))
        self.bind_lbl = {
            "*.key1.*": self.label("*.key1.*", 17, color=WHITE).move_to([-1.75, 1.25, 0]),
            "topic1.*.*": self.label("topic1.*.*", 17, color=WHITE).move_to([-0.75, -0.2, 0]),
            "topic2.notkey.*": self.label("topic2.notkey.*", 17, color=WHITE).move_to([-0.75, -0.52, 0]),
        }
        self.got = {c: [] for c in ("C1", "C2", "C3")}
        self.got_lbl = {c: self.label(" ", 14, color=REC).next_to(self.nodes[c], RIGHT, 0.25) for c in self.got}
        self.rr = {"Q2": 0}
        self.caption("A producer sends to an exchange, never directly to a queue", 3.5)
        self.play(FadeIn(self.nodes["Producer"]), FadeIn(x), FadeIn(xl), Create(lines[0]))
        self.caption("Queues are bound to the exchange with patterns; * stands for exactly one word", 4.5)
        self.play(FadeIn(self.nodes["Q1"]), FadeIn(self.nodes["Q2"]), FadeIn(q1l), FadeIn(q2l),
                  Create(lines[1]), Create(lines[2]), *[FadeIn(b) for b in self.bind_lbl.values()])
        self.caption("Q1 has one consumer, Q2 has two", 2.5)
        self.play(*[FadeIn(self.nodes[c]) for c in self.got], *[Create(l) for l in lines[3:]])
        self.finish_caption()

        texts = {
            0: "topic1.key1.a matches *.key1.* and topic1.*.*: a copy goes into each queue",
            1: "topic2.key1.b matches only *.key1.*",
            2: "topic2.notkey.c goes to Q2; Q2 hands its messages to C2 and C3 in turn",
            4: "topic3.y.e matches no binding: the exchange drops it (an alternate exchange could catch it)",
        }
        for k, (key, qs, cs) in enumerate(ROUTES):
            if k in texts:
                self.caption(texts[k], max(3.5, len(texts[k]) / 15))
            self.send(REC, key, "Producer", "X", payload=k, on_arrive=lambda fl: self.at_exchange(fl.payload))
            self.run()
            if k in texts:
                self.wait(0.3)
                self.finish_caption()
        got = {c: [] for c in self.got}
        for key, qs, cs in ROUTES:
            for c in cs:
                got[c].append(key)
        assert self.got == got
        self.caption("Each message once per matching queue; inside a queue, one consumer gets it", 5)
        self.finish_caption()
        self.wait(0.5)

    def at_exchange(self, k):
        key, qs, cs = ROUTES[k]
        hits = [p for q in qs for p in BINDINGS[q] if topic_match(p, key)]
        if not hits:
            gone = self.label("dropped", 17, color=BAD).next_to(self.nodes["X"], UP, 0.15)
            self.play(Indicate(self.nodes["X"][0], color=BAD), FadeIn(gone), run_time=0.8)
            self.play(FadeOut(gone), run_time=0.4)
            return
        self.play_in_sim(*[Indicate(self.bind_lbl[p], color=ACK) for p in hits], duration=0.6)
        for q, c in zip(qs, cs):
            self.send(REC, key, "X", q, after=0.15, payload=(q, c, key),
                      on_arrive=lambda fl: self.at_queue(*fl.payload))

    def at_queue(self, q, c, key):
        self.send(REC, key, q, c, after=0.15, payload=(c, key), on_arrive=lambda fl: self.consumed(*fl.payload))

    def consumed(self, c, key):
        self.got[c].append(key)
        new = VGroup(*[self.label(k, 14, color=REC) for k in self.got[c]]).arrange(DOWN, aligned_edge=LEFT, buff=0.05)
        new.next_to(self.nodes[c], RIGHT, 0.25)
        self.play_in_sim(Transform(self.got_lbl[c], new), duration=0.3)
