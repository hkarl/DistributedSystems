"""Leader election in a ring (LCR) and in a general graph (waves of INVITEs that build a
spanning tree; bigger waves overrun smaller ones), for ch_09.

Scene plan: mq_scenes.org (scenes 5 and 6). The ring and the graph are the slides' examples;
the graph's rules are the slide's state machine ("Spanning tree state machine"). Every value,
tree edge and message count comes from the models below and is asserted.

Render (480p while scenes change; -qh only for the final version):
    manim -ql election_graph.py LcrRing EchoElection
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/election_graph/480p15
"""
from manim import *

import heapq
import itertools
from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent))
from graphscene import *


# =====================================================================
# Models
# =====================================================================

RING = [17, 22, 5, 12, 7, 19, 9, 13]        # in the direction messages travel (anticlockwise)
FIGURE_STEPS = [                             # edge values per round, slide "LCR example: Complete process"
    [17, 22, 22, 12, 12, 19, 19, 13], [17, 22, 22, 22, 12, 19, 19, 19],
    [19, 22, 22, 22, 22, 19, 19, 19], [19, 22, 22, 22, 22, 22, 19, 19],
    [19, 22, 22, 22, 22, 22, 22, 19], [19, 22, 22, 22, 22, 22, 22, 22],
    [22] * 8]


def lcr_slide(ids):
    """Slide variant: every node sends the largest UID seen so far, every round.
    Returns the values sent per round (round 1 = own UIDs) and the round the leader learns it."""
    n = len(ids)
    sent = [ids[:]]
    best = ids[:]
    while True:
        inc = [sent[-1][(i - 1) % n] for i in range(n)]
        if any(inc[i] == ids[i] == max(ids) for i in range(n)):
            return sent, len(sent)
        best = [max(best[i], inc[i]) for i in range(n)]
        sent.append(best[:])


def lcr_classic(ids):
    """Classic LCR: a node forwards a received UID only if it is bigger than its own.
    Returns per round the list of (sender index, value) and the leader's round."""
    n = len(ids)
    rounds = [[(i, ids[i]) for i in range(n)]]
    while True:
        nxt = []
        for i, v in rounds[-1]:
            j = (i + 1) % n
            if v == ids[j]:
                return rounds, len(rounds)
            if v > ids[j]:
                nxt.append((j, v))
        rounds.append(nxt)


LCR_SENT, LCR_ROUNDS = lcr_slide(RING)
assert LCR_SENT[1:] == FIGURE_STEPS and LCR_ROUNDS == 8 and sum(map(len, LCR_SENT)) == 64
LCR_CL, LCR_CL_ROUNDS = lcr_classic(RING)
assert LCR_CL_ROUNDS == 8 and sum(map(len, LCR_CL)) == 19

# graph of the slide "Example election: Graph": positions (slide figure units) and edges, by UID
GPOS = {17: (-1, 0), 22: (0, 3), 12: (0.5, 1), 19: (2, 1), 9: (3, 3), 5: (3, 0), 8: (4, 2), 13: (5, 1)}
GEDGES = [(17, 22), (17, 12), (22, 12), (12, 19), (19, 9), (19, 5), (9, 5), (9, 8), (5, 8), (5, 13)]
NBRS = {u: sorted([b for a, b in GEDGES if a == u] + [a for a, b in GEDGES if b == u]) for u in GPOS}
WAKE = {19: 0.0, 8: 0.5}                   # spontaneous wake-ups; all others are woken by INVITEs
SLOW = {frozenset((9, 8)): 1.5}            # this edge is a bit slower: the slide's final tree
RESULT_TREE = {17: 22, 22: None, 12: 22, 19: 12, 9: 19, 5: 19, 13: 5, 8: 5}   # slide "Result"


def echo(wake=WAKE, slow=SLOW):
    """Event simulation of the state machine; time unit = one message transit"""
    st = {u: dict(wave=None, parent=None, need=0, done=False) for u in GPOS}
    q, cnt = [], itertools.count()
    msgs = {"INVITE": 0, "NACK": 0, "DONE": 0}
    out = dict(leader=None)

    def send(t, a, b, kind, w):
        msgs[kind] += 1
        heapq.heappush(q, (t + slow.get(frozenset((a, b)), 1.0), next(cnt), "msg", a, b, kind, w))

    def start(t, n, w, parent):
        s = st[n]
        s.update(wave=w, parent=parent, done=False)
        targets = [m for m in NBRS[n] if m != parent]
        s["need"] = len(targets)
        for m in targets:
            send(t, n, m, "INVITE", w)
        if not targets:
            finish(t, n)

    def finish(t, n):
        s = st[n]
        s["done"] = True
        if s["parent"] is None:
            out["leader"] = (n, t)
        else:
            send(t, n, s["parent"], "DONE", s["wave"])

    for n, t in wake.items():
        heapq.heappush(q, (t, next(cnt), "wake", n))
    while q:
        ev = q[0]
        heapq.heappop(q)
        t = ev[0]
        if ev[2] == "wake":
            if st[ev[3]]["wave"] is None:
                start(t, ev[3], ev[3], None)
            continue
        _, _, _, a, b, kind, w = ev
        s = st[b]
        if kind == "INVITE":
            if s["wave"] is None and w < b:
                start(t, b, b, None)
            elif s["wave"] is None or w > s["wave"]:
                start(t, b, w, a)
            elif w == s["wave"]:
                send(t, b, a, "NACK", w)
        elif w == s["wave"] and not s["done"]:
            s["need"] -= 1
            if s["need"] == 0:
                finish(t, b)
    return out["leader"], msgs, {u: st[u]["parent"] for u in GPOS}


ECHO_LEADER, ECHO_MSGS, ECHO_TREE = echo()
assert ECHO_LEADER == (22, 13.0)
assert ECHO_MSGS == {"INVITE": 27, "NACK": 10, "DONE": 10}
assert ECHO_TREE == RESULT_TREE


# =====================================================================
# Scene 5: LCR in a ring
# =====================================================================

RING_C = np.array([-2.7, 0.1, 0])
RING_R = 2.05


class LcrRing(GraphScene):
    """Largest-so-far circulates; the node that gets its own UID back is leader"""
    msg_time = 1.0
    node_radius = 0.36

    def script(self):
        self.title_mob = self.title("LCR: leader election in a ring")
        self.setup_graph()
        n = len(RING)
        self.pos = [RING_C + RING_R * np.array([np.cos(a), np.sin(a), 0])
                    for a in np.radians([45 * i for i in range(n)])]
        for i, u in enumerate(RING):
            self.node(f"n{i}", self.pos[i], text=str(u))
        arrows = VGroup()
        for i in range(n):
            a, b = self.path(self.nodes[f"n{i}"], self.nodes[f"n{(i + 1) % n}"])
            arrows.add(Arrow(a, b, buff=0.02, stroke_width=2, color=GREY_D,
                             max_tip_length_to_length_ratio=0.12))
        self.best = RING[:]
        self.max_lbl = [self.max_label(i) for i in range(n)]
        self.caption("Eight nodes in a ring; each knows only its own UID and its next neighbour", 4.5)
        self.play(*[FadeIn(self.nodes[f"n{i}"]) for i in range(n)], Create(arrows), run_time=1.2)
        self.caption("Goal: the node with the largest UID becomes leader. Nobody knows n", 4)
        rules = VGroup(self.label("Every round, every node:", 19, color=GREY_A),
                       self.label("sends the largest UID seen so far", 18),
                       self.label("on receive: keeps the larger one", 18),
                       self.label("receives its own UID: leader", 18)
                       ).arrange(DOWN, aligned_edge=LEFT, buff=0.16).move_to([3.9, 1.6, 0], aligned_edge=LEFT)
        rules.align_to([1.6, 0, 0], LEFT)
        self.rules = rules
        self.round_lbl = self.label("round 0", 20, color=WHITE).move_to([1.6, -0.6, 0], aligned_edge=LEFT)
        self.msg_lbl = self.label("messages: 0", 20, color=GREY_A).next_to(self.round_lbl, DOWN, 0.2, aligned_edge=LEFT)
        self.play(FadeIn(rules), FadeIn(self.round_lbl), FadeIn(self.msg_lbl), *[FadeIn(m) for m in self.max_lbl])
        self.finish_caption()

        self.msgs = 0
        self.caption("Round 1: every node sends its own UID to the next node", 3.5)
        self.round(1, pause=True)
        self.caption("A node that receives a bigger UID keeps it (small number outside the node)", 4.5)
        self.finish_caption()
        self.caption("From round 2 on, each node passes on the largest UID it has seen", 4)
        self.round(2)
        self.caption("22 travels one node per round; 19 travels too, until it meets 22", 4.5)
        for r in range(3, LCR_ROUNDS):
            self.round(r)
        self.finish_caption()
        self.caption(f"Round {LCR_ROUNDS}: 22 comes back to node 22", 3)
        self.round(LCR_ROUNDS, last=True)
        self.caption("Its own UID: 22 declares itself leader", 3)
        self.play(self.nodes["n1"][0].animate.set_fill(HPIYELLOW, 0.45).set_stroke(HPIYELLOW),
                  Flash(self.nodes["n1"], color=HPIYELLOW, flash_radius=0.6))
        self.finish_caption()
        total = sum(map(len, LCR_SENT))
        assert self.msgs == total
        self.caption(f"n = {len(RING)} rounds, n messages per round: {total} messages, O(n²)", 4.5)
        self.finish_caption()
        self.classic_coda()
        self.wait(0.5)

    def max_label(self, i):
        d = (self.pos[i] - RING_C) / RING_R
        return self.label(str(self.best[i]), 16, color=GREY_B).move_to(self.pos[i] + d * 0.68)

    def round(self, r, pause=False, last=False):
        vals = LCR_SENT[r - 1]
        n = len(RING)
        self.play_in_sim(Transform(self.round_lbl, self.label(f"round {r}", 20, color=WHITE)
                                   .move_to(self.round_lbl, aligned_edge=LEFT)), duration=0.3)
        for i in range(n):
            j = (i + 1) % n
            self.send(REC, str(vals[i]), f"n{i}", f"n{j}", payload=(j, vals[i]),
                      on_arrive=lambda fl: self.receive(*fl.payload))
        self.msgs += n
        self.play_in_sim(Transform(self.msg_lbl, self.label(f"messages: {self.msgs}", 20, color=GREY_A)
                                   .move_to(self.msg_lbl, aligned_edge=LEFT)), duration=0.3)
        self.run()
        if pause:
            self.wait(0.4)

    def receive(self, j, v):
        if v > self.best[j]:
            self.best[j] = v
            new = self.max_label(j).set_color(HPIYELLOW)
            self.play_in_sim(Transform(self.max_lbl[j], new), duration=0.4)

    def classic_coda(self):
        self.caption("Classic LCR sends less: a node forwards a UID only if it is bigger than its own", 5)
        rules = VGroup(self.label("Classic LCR, every node:", 19, color=GREY_A),
                       self.label("sends its own UID once", 18),
                       self.label("forwards a UID bigger than its own", 18),
                       self.label("swallows a smaller one", 18),
                       self.label("receives its own UID: leader", 18)
                       ).arrange(DOWN, aligned_edge=LEFT, buff=0.16).move_to(self.rules, aligned_edge=UL)
        self.play(*[FadeOut(m) for m in self.max_lbl], FadeOut(self.rules), FadeIn(rules),
                  self.nodes["n1"][0].animate.set_fill(HPIBLACK, 1).set_stroke(GREY_B),
                  Transform(self.round_lbl, self.label("round 0", 20, color=WHITE).move_to(self.round_lbl, aligned_edge=LEFT)),
                  Transform(self.msg_lbl, self.label("messages: 0", 20, color=GREY_A).move_to(self.msg_lbl, aligned_edge=LEFT)))
        self.finish_caption()
        self.msgs = 0
        self.msg_time = 0.8
        n = len(RING)
        self.caption("Smaller UIDs are swallowed; only 22 makes it once around the ring", 4.5)
        for r, sends in enumerate(LCR_CL, start=1):
            self.play_in_sim(Transform(self.round_lbl, self.label(f"round {r}", 20, color=WHITE)
                                       .move_to(self.round_lbl, aligned_edge=LEFT)), duration=0.3)
            for i, v in sends:
                j = (i + 1) % n
                self.send(REC, str(v), f"n{i}", f"n{j}", payload=(j, v),
                          on_arrive=lambda fl: self.swallow(*fl.payload))
            self.msgs += len(sends)
            self.play_in_sim(Transform(self.msg_lbl, self.label(f"messages: {self.msgs}", 20, color=GREY_A)
                                       .move_to(self.msg_lbl, aligned_edge=LEFT)), duration=0.3)
            self.run()
        assert self.msgs == sum(map(len, LCR_CL))
        self.play(self.nodes["n1"][0].animate.set_fill(HPIYELLOW, 0.45).set_stroke(HPIYELLOW))
        self.finish_caption()
        self.caption(f"Same leader after {LCR_CL_ROUNDS} rounds, {self.msgs} messages instead of 64", 4)
        self.caption("Worst case (UIDs decreasing along the ring) still O(n²)", 4)
        self.finish_caption()

    def swallow(self, j, v):
        if v < RING[j]:
            self.play_in_sim(Indicate(self.nodes[f"n{j}"][0], color=BAD, scale_factor=1.12), duration=0.4)


# =====================================================================
# Scene 6: echo election (waves of INVITEs)
# =====================================================================

WAVE_COLOR = {8: HPILILAC, 19: HPITEAL, 22: HPIYELLOW}
KIND_COLOR = {"INVITE": None, "NACK": BAD, "DONE": ACK}
PANEL_X = [2.55, 3.55, 4.75, 5.95]          # columns: node, wave, parent, waiting
PANEL_Y0, PANEL_DY = 2.35, 0.42


def gpos(u):
    x, y = GPOS[u]
    return np.array([(x - 2) * 1.25 - 2.35, (y - 1.5) * 1.25 - 0.25, 0])


class EchoElection(GraphScene):
    """Waves of INVITEs, extinction of smaller waves, NACK on non-tree edges, DONE to the parent"""
    msg_time = 1.3
    msg_size = 13
    node_radius = 0.34

    def script(self):
        self.title_mob = self.title("Leader election in a graph: waves of INVITEs")
        self.setup_graph()
        for u in GPOS:
            self.node(str(u), gpos(u), size=17)
        edges = VGroup(*[self.link(str(a), str(b)) for a, b in GEDGES])
        self.st = {u: dict(wave=None, parent=None, need=0, done=False) for u in GPOS}
        self.arrows = {}
        self.count = {"INVITE": 0, "NACK": 0, "DONE": 0}
        self.leader = None
        self.stop = None
        self.caption("The slide's graph: eight nodes with unique IDs; nobody knows the graph's size", 4.5)
        self.play(*[FadeIn(m) for m in self.nodes.values()], Create(edges), run_time=1.2)
        self.make_panel()
        self.finish_caption()
        self.caption("A waking node starts a wave: INVITE with its own UID to all neighbours", 4.5)
        self.caption("A node joins a bigger wave: the sender becomes its parent; it invites its other neighbours", 5.5)
        self.finish_caption()

        self.caption("Node 19 wakes up first and starts wave 19", 3.5)
        self.start(19, 19, None)
        self.run(until=WAKE[8])
        self.caption("Shortly after, node 8 starts wave 8", 3)
        self.start(8, 8, None)
        self.run(after=lambda ev: ev.flight.payload == ("INVITE", 8, 8, 5))
        self.caption("5 is already in wave 19: a smaller INVITE is ignored. Wave 8 dies out", 4.5)
        self.wait(0.6)
        self.finish_caption()
        self.run(after=lambda ev: ev.flight.payload == ("INVITE", 19, 12, 22))
        self.caption("22 is woken by INVITE 19. Its own UID is bigger: 22 starts wave 22", 4.5)
        self.wait(0.6)
        self.finish_caption()
        self.run(after=lambda ev: ev.flight.payload[0] == "NACK")
        self.caption("An INVITE of the node's own wave on a second edge: answered with NACK", 4.5)
        self.wait(0.6)
        self.finish_caption()
        self.run(after=lambda ev: ev.flight.payload[0] == "DONE")
        self.caption("13 has no other neighbours: DONE to its parent at once", 4)
        self.wait(0.4)
        self.finish_caption()
        self.caption("A node that has answers from all other neighbours sends DONE to its parent", 4.5)
        self.run(after=lambda ev: ev.flight.payload == ("INVITE", 22, 12, 19))
        self.finish_caption()
        self.caption("Wave 22 reaches 19: bigger wave, 19 starts over with parent 12. Answers for wave 19 no longer count", 6)
        self.wait(0.6)
        self.finish_caption()
        self.caption("Wave 22 overruns every node; then the DONEs flow back along its tree", 4.5)
        self.run()
        assert self.leader == ECHO_LEADER[0]
        self.finish_caption()
        self.caption("22 has answers from all neighbours and no parent: it is the leader", 4)
        self.play(self.nodes["22"][0].animate.set_stroke(HPIYELLOW, 7),
                  Flash(self.nodes["22"], color=HPIYELLOW, flash_radius=0.55))
        self.finish_caption()

        assert {u: s["parent"] for u, s in self.st.items()} == RESULT_TREE
        assert self.count == ECHO_MSGS
        tree = {frozenset((c, p)) for c, p in RESULT_TREE.items() if p}
        self.caption("The parent arrows form a spanning tree with root 22 (as on the slide 'Result')", 5)
        self.play(*[ln.animate.set_opacity(0.2) for k, ln in self.links.items()
                    if frozenset(int(x) for x in k) not in tree])
        self.finish_caption()
        total = sum(self.count.values())
        self.caption(f"{self.count['INVITE']} INVITE, {self.count['NACK']} NACK, {self.count['DONE']} DONE: "
                     f"{total} messages", 4)
        self.caption("Along this tree, 22 can now tell every node who the leader is", 4)
        self.finish_caption()
        self.wait(0.5)

    # ---------- panel ----------
    def make_panel(self):
        heads = ["node", "wave", "parent", "waiting"]
        self.head = VGroup(*[self.label(h, 17, color=GREY_A).move_to([x, PANEL_Y0, 0], aligned_edge=LEFT)
                             for h, x in zip(heads, PANEL_X)])
        self.order = sorted(GPOS)
        self.rows = {u: self.row(u) for u in self.order}
        self.cnt_lbl = self.label(self.count_text(), 17, color=GREY_A).move_to(
            [PANEL_X[0], PANEL_Y0 - PANEL_DY * 9.6, 0], aligned_edge=LEFT)
        self.play(FadeIn(self.head), *[FadeIn(r) for r in self.rows.values()], FadeIn(self.cnt_lbl))

    def row(self, u):
        s = self.st[u]
        y = PANEL_Y0 - PANEL_DY * (1.25 + self.order.index(u))
        cells = [str(u), "-" if s["wave"] is None else str(s["wave"]),
                 "-" if s["parent"] is None else str(s["parent"]),
                 "done" if s["done"] else ("-" if s["wave"] is None else str(s["need"]))]
        col = WAVE_COLOR.get(s["wave"], WHITE)
        return VGroup(*[self.label(c, 17, color=WHITE if k == 0 else col).move_to([x, y, 0], aligned_edge=LEFT)
                        for k, (c, x) in enumerate(zip(cells, PANEL_X))])

    def update_row(self, u):
        self.play_in_sim(Transform(self.rows[u], self.row(u)), duration=0.3)

    def count_text(self):
        c = self.count
        return f"INVITE {c['INVITE']}   NACK {c['NACK']}   DONE {c['DONE']}"

    # ---------- state machine ----------
    def msg(self, kind, w, a, b):
        self.count[kind] += 1
        self.play_in_sim(Transform(self.cnt_lbl, self.label(self.count_text(), 17, color=GREY_A)
                                   .move_to(self.cnt_lbl, aligned_edge=LEFT)), duration=0.2)
        color = KIND_COLOR[kind] or WAVE_COLOR[w]
        self.send(color, f"{kind} {w}", str(a), str(b), delay=SLOW.get(frozenset((a, b)), 1.0),
                  payload=(kind, w, a, b), on_arrive=lambda fl: self.arrive(*fl.payload))

    def start(self, n, w, parent):
        s = self.st[n]
        s.update(wave=w, parent=parent, done=False)
        targets = [m for m in NBRS[n] if m != parent]
        s["need"] = len(targets)
        self.paint(n, w, parent)
        self.update_row(n)
        for m in targets:
            self.msg("INVITE", w, n, m)
        if not targets:
            self.finish(n)

    def paint(self, n, w, parent):
        anims = [self.nodes[str(n)][0].animate.set_fill(WAVE_COLOR[w], 0.4).set_stroke(WAVE_COLOR[w])]
        old = self.arrows.pop(n, None)
        if old is not None:
            anims.append(FadeOut(old))
        if parent is not None:
            a, b = self.path(self.nodes[str(n)], self.nodes[str(parent)])
            arr = Arrow(a, b, buff=0.02, stroke_width=6, color=WAVE_COLOR[w], max_tip_length_to_length_ratio=0.2)
            self.arrows[n] = arr
            anims.append(FadeIn(arr))
        self.play_in_sim(*anims, duration=0.4)

    def finish(self, n):
        s = self.st[n]
        s["done"] = True
        self.update_row(n)
        if s["parent"] is None:
            self.leader = n
        else:
            self.msg("DONE", s["wave"], n, s["parent"])

    def arrive(self, kind, w, a, b):
        s = self.st[b]
        if kind == "INVITE":
            if s["wave"] is None and w < b:
                self.start(b, b, None)
            elif s["wave"] is None or w > s["wave"]:
                self.start(b, w, a)
            elif w == s["wave"]:
                self.msg("NACK", w, b, a)
            else:
                self.play_in_sim(Indicate(self.nodes[str(b)][0], color=BAD, scale_factor=1.15), duration=0.4)
        elif w == s["wave"] and not s["done"]:
            s["need"] -= 1
            self.update_row(b)
            if s["need"] == 0:
                self.finish(b)
