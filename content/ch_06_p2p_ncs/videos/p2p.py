"""P2P / DHT videos for ch_06: strawman ring, Chord fingers, join and failure, Plaxton
routing, Kademlia lookup, BitTorrent piece selection.

Scene plan: p2p_scenes.org. Responsibility rule of the slides throughout: a node is in charge
of the keys from its own GUID up to (excluding) the next node's GUID. Paths, tables and hop
counts come from the small models below and are asserted.

Render (480p while scenes change; -qh only for the final version):
    manim -ql p2p.py StrawmanRing ChordFingers ChordJoinFail PlaxtonRouting KademliaLookup KademliaLookupMSC RarestFirst
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/p2p/480p15
"""
from manim import *

from pathlib import Path
import math
import random
import statistics
import sys

sys.path.append(str(Path(__file__).parent.parent.parent / "templates" / "videos"))
from dsscene import *

REQ, RESP = HPIBLUE, HPITEAL
PALETTE = [HPIBLUE, HPIORANGE, HPITEAL, HPILILAC, HPIGREEN]


# =====================================================================
# Model: ring, responsibility, fingers, lookup
# =====================================================================

M_BITS = 6
RING = 2 ** M_BITS
NODES = [1, 8, 14, 21, 32, 38, 42, 48, 51, 56]          # the example of the Chord paper
MORE_NODES = [4, 11, 17, 25, 28, 35, 45, 53, 59, 62]    # strawman with twice the nodes


def cw(a, b, m=RING):
    """Clockwise distance from a to b on the ring"""
    return (b - a) % m


def in_charge(nodes, k, m=RING):
    """Slides' rule: the node with the largest GUID <= k; below the smallest: the largest"""
    s = sorted(nodes)
    c = [n for n in s if n <= k % m]
    return c[-1] if c else s[-1]


def successor(nodes, n):
    s = sorted(nodes)
    return s[(s.index(n) + 1) % len(s)]


def finger_targets(n, bits=M_BITS):
    return [(n + 2 ** (i - 1)) % 2 ** bits for i in range(1, bits + 1)]


def fingers(nodes, n, bits=M_BITS):
    """Finger i: the node in charge of n + 2^(i-1) (slide "Chord finger tables")"""
    return [in_charge(nodes, t, 2 ** bits) for t in finger_targets(n, bits)]


def next_hop(nodes, n, k, known, m=RING):
    """None if n is in charge of k; else the known node farthest along that does not pass k"""
    s = successor(nodes, n)
    if s == n or cw(n, k, m) < cw(n, s, m):
        return None
    cands = [f for f in set(known) | {s} if f != n and 0 < cw(n, f, m) <= cw(n, k, m)]
    return max(cands, key=lambda f: cw(n, f, m))


def lookup(nodes, start, k, table=None, m=RING, bits=M_BITS):
    """Path of a lookup; table(n) gives n's fingers (default: fresh ones; [] = strawman)"""
    table = table or (lambda n: fingers(nodes, n, bits))
    path = [start]
    while True:
        nxt = next_hop(nodes, path[-1], k, table(path[-1]), m)
        if nxt is None:
            return path
        path.append(nxt)
        assert len(path) < 200


def hop_stats(n, bits=32, trials=2000, seed=1):
    """Mean hops (strawman, Chord) for n random nodes on a 2^bits ring"""
    rng = random.Random(seed)
    m = 2 ** bits
    nodes = sorted(rng.sample(range(m), n))
    fs = {x: fingers(nodes, x, bits) for x in nodes}
    straw, chord = [], []
    for _ in range(trials):
        s, k = rng.choice(nodes), rng.randrange(m)
        straw.append((nodes.index(in_charge(nodes, k, m)) - nodes.index(s)) % n)
        chord.append(len(lookup(nodes, s, k, lambda x: fs[x], m, bits)) - 1)
    return statistics.mean(straw), statistics.mean(chord)


# =====================================================================
# Ring scenes
# =====================================================================

class RingScene(Captions, Scene):
    """Identifier ring 0..63, clockwise, 0 at the top (as in the Chord paper)"""
    center = np.array([-3.35, -0.05, 0])
    radius = 2.35
    panel_x = 0.75

    def construct(self):
        self.caption_end = 0.0
        self.script()

    def label(self, text, size=20, **kwargs):
        kwargs.setdefault("font", HPI_Font)
        return Text(text, font_size=size * 5, **kwargs).scale(0.2)

    def title(self, text, size=26):
        t = self.label(text, size, color=WHITE).to_corner(UL, buff=0.3)
        self.add(t)
        return t

    # ---------- geometry ----------
    def ang(self, v):
        return PI / 2 - TAU * v / RING

    def pos(self, v, r=None):
        r = self.radius if r is None else r
        a = self.ang(v)
        return self.center + r * np.array([math.cos(a), math.sin(a), 0])

    def arc(self, v0, v1, color, r=None, width=11, opacity=0.85):
        """Clockwise from v0 to v1"""
        r = self.radius if r is None else r
        span = cw(v0, v1) or RING
        return Arc(radius=r, start_angle=self.ang(v0), angle=-TAU * span / RING, arc_center=self.center,
                   stroke_width=width, color=color, stroke_opacity=opacity)

    # ---------- ring with nodes ----------
    def color_of(self, n):
        return self.colors[n]

    def assign_colors(self, nodes):
        """Colours stay with a node; a new node gets one that differs from both neighbours"""
        s = sorted(nodes)
        old = getattr(self, "colors", {})
        if not old:
            self.colors = {n: PALETTE[i % len(PALETTE)] for i, n in enumerate(s)}
            if len(s) % len(PALETTE) == 1:      # last and first would share a colour
                self.colors[s[-1]] = HPIYELLOW
            return
        for i, n in enumerate(s):
            if n not in self.colors:
                near = {self.colors.get(s[i - 1]), self.colors.get(s[(i + 1) % len(s)])}
                used = list(self.colors.values())
                self.colors[n] = min((c for c in PALETTE if c not in near), key=used.count)

    def node_mark(self, n):
        d = Dot(self.pos(n), radius=0.08, color=WHITE)
        t = self.label(f"N{n}", 15, color=WHITE).move_to(self.pos(n, self.radius + 0.36))
        return VGroup(d, t)

    def arcs_for(self, nodes):
        s = sorted(nodes)
        return {n: self.arc(n, s[(i + 1) % len(s)], self.color_of(n)) for i, n in enumerate(s)}

    def build_ring(self, nodes, ticks=True):
        self.nodes = sorted(nodes)
        self.assign_colors(self.nodes)
        base = Circle(radius=self.radius, color=GREY_D, stroke_width=2).move_to(self.center)
        self.arcs = self.arcs_for(self.nodes)
        self.marks = {n: self.node_mark(n) for n in self.nodes}
        g = VGroup(base, *self.arcs.values(), *self.marks.values())
        if ticks:
            self.ticks = VGroup(*[VGroup(Line(self.pos(v, self.radius - 0.12), self.pos(v, self.radius + 0.12),
                                              color=GREY_B, stroke_width=2),
                                         self.label(str(v), 13, color=GREY_B).move_to(self.pos(v, self.radius - 0.32)))
                                  for v in (0, 16, 32, 48)])
            g.add(self.ticks)
        return g

    def recolor(self, nodes):
        """Animations: arcs and node set change to nodes"""
        self.nodes = sorted(nodes)
        self.assign_colors(self.nodes)
        new = self.arcs_for(self.nodes)
        anims = []
        for n, a in new.items():
            if n in self.arcs:
                anims.append(Transform(self.arcs[n], a))
            else:
                self.arcs[n] = a
                anims.append(Create(a))
        for n in [n for n in self.arcs if n not in new]:
            anims.append(FadeOut(self.arcs.pop(n)))
        return anims

    # ---------- keys ----------
    def key_mark(self, k, color=WHITE):
        sq = Square(0.13, stroke_width=0, fill_color=color, fill_opacity=1).move_to(self.pos(k, self.radius - 0.27))
        t = self.label(f"K{k}", 14, color=color).move_to(self.pos(k, self.radius - 0.6))
        return VGroup(sq, t)

    # ---------- hops ----------
    def chord(self, a, b, color=HPIYELLOW, width=3.5):
        r = self.radius - 0.2
        return Arrow(self.pos(a, r), self.pos(b, r), buff=0.06, color=color, stroke_width=width,
                     tip_length=0.15, max_tip_length_to_length_ratio=0.35, max_stroke_width_to_length_ratio=20)

    def walk(self, path, progress=None, color=HPIYELLOW, rt=0.7, hop0=0):
        """Arrows along path; progress (Progress) is updated per hop (counting from hop0)"""
        arrows = VGroup()
        for i, (a, b) in enumerate(zip(path, path[1:])):
            arr = self.chord(a, b, color)
            anims = [GrowArrow(arr)]
            if len(arrows):
                anims.append(arrows[-1].animate.set_opacity(0.35))
            if progress:
                anims += progress.update(hop0 + i + 1, b)
            self.play(*anims, run_time=rt)
            arrows.add(arr)
        return arrows


class Progress:
    """Hop counter and a bar for the remaining clockwise distance to the key"""

    def __init__(self, scene, key, start, pos, unit=0.085, color=HPIYELLOW):
        self.scene, self.key, self.unit, self.color = scene, key, unit, color
        self.x0, self.y0 = pos
        self.hops = scene.label("hops: 0", 18, color=WHITE).move_to([self.x0, self.y0, 0], aligned_edge=LEFT)
        self.cap = scene.label(f"remaining distance to K{key}", 15, color=GREY_B)
        self.cap.move_to([self.x0, self.y0 - 0.45, 0], aligned_edge=LEFT)
        self.bar, self.num = self._bar(start)
        self.mobject = VGroup(self.hops, self.cap, self.bar, self.num)

    def _bar(self, n):
        d = cw(n, self.key)
        bar = Rectangle(width=max(d * self.unit, 0.02), height=0.22, stroke_width=0, fill_color=self.color,
                        fill_opacity=1).move_to([self.x0, self.y0 - 0.85, 0], aligned_edge=LEFT)
        num = self.scene.label(str(d), 15, color=WHITE).next_to(bar, RIGHT, 0.12)
        return bar, num

    def update(self, hops, n):
        bar, num = self._bar(n)
        return [Transform(self.hops, self.scene.label(f"hops: {hops}", 18, color=WHITE).move_to(self.hops, aligned_edge=LEFT)),
                Transform(self.bar, bar), Transform(self.num, num)]


# =====================================================================
# Scene 1: strawman ring
# =====================================================================

class StrawmanRing(RingScene):
    """One routing entry per node is enough for correctness; a lookup takes O(N) hops"""

    def script(self):
        self.title("Strawman DHT: a ring of successors")
        ring = self.build_ring(NODES)
        self.caption("GUIDs with 6 bits: 0 to 63, drawn as a ring. Ten nodes, at the GUIDs of the Chord paper's example", 6)
        self.play(FadeIn(ring[0]), FadeIn(self.ticks), LaggedStart(*[FadeIn(self.marks[n], scale=1.5) for n in self.nodes],
                                                                   lag_ratio=0.1), run_time=2)
        self.finish_caption()
        self.caption("Each node is in charge of the keys from its own GUID up to the next node's GUID", 5.5)
        self.play(LaggedStart(*[Create(self.arcs[n]) for n in self.nodes], lag_ratio=0.15), run_time=2.5)
        self.finish_caption()

        keys = {}
        rows = VGroup()
        for k in (10, 24, 54):
            n = in_charge(self.nodes, k)
            keys[k] = self.key_mark(k, self.color_of(n))
            rows.add(self.label(f"K{k} → N{n}   ({n} ≤ {k} < {successor(self.nodes, n)})", 17, color=self.color_of(n)))
        rows.arrange(DOWN, aligned_edge=LEFT, buff=0.2).move_to([self.panel_x, 2.2, 0], aligned_edge=UL)
        self.caption("Keys hash into the same space. K10 lies in N8's arc, K24 in N21's, K54 in N51's", 5.5)
        for k, r in zip(keys, rows):
            self.play(FadeIn(keys[k], scale=1.5), FadeIn(r), run_time=0.8)
        self.finish_caption()

        # one routing entry
        self.caption("Routing table: each node knows only its successor, the node with the next higher GUID", 5.5)
        succ_arrows = VGroup(*[self.chord(n, successor(self.nodes, n), GREY_B, width=2) for n in self.nodes])
        self.play(LaggedStart(*[GrowArrow(a) for a in succ_arrows], lag_ratio=0.08), run_time=2)
        self.finish_caption()
        self.play(succ_arrows.animate.set_opacity(0.25))

        # lookup K54 from N8
        path = lookup(self.nodes, 8, 54, table=lambda n: [])
        assert path == [8, 14, 21, 32, 38, 42, 48, 51], path
        prog = Progress(self, 54, 8, (self.panel_x, -0.6))
        self.caption("N8 looks up K54. Forwarding: in charge myself? Otherwise pass the request to my successor", 6)
        self.play(FadeIn(prog.mobject), Indicate(self.marks[8], color=HPIYELLOW))
        arrows = self.walk(path, prog, rt=0.75)
        self.play(Indicate(self.marks[51], color=HPIYELLOW, scale_factor=1.4), Indicate(keys[54], color=HPIYELLOW))
        self.caption(f"N51 is in charge of K54: {len(path) - 1} hops, one node after the other", 4.5)
        self.finish_caption()

        # twice the nodes
        self.caption("Twice the nodes: ten more join", 3)
        self.play(FadeOut(arrows), FadeOut(succ_arrows), FadeOut(rows))
        nodes2 = sorted(NODES + MORE_NODES)
        new_marks = {n: self.node_mark(n) for n in MORE_NODES}
        self.marks.update(new_marks)
        anims = self.recolor(nodes2)
        n54 = in_charge(nodes2, 54)
        self.play(*[FadeIn(m, scale=1.5) for m in new_marks.values()], *anims,
                  keys[10].animate.set_color(self.color_of(in_charge(nodes2, 10))),
                  keys[24].animate.set_color(self.color_of(in_charge(nodes2, 24))),
                  keys[54].animate.set_color(self.color_of(n54)), run_time=1.5)
        self.finish_caption()
        path2 = lookup(nodes2, 8, 54, table=lambda n: [])
        assert len(path2) - 1 == 14 and n54 == 53, (path2, n54)
        prog2 = Progress(self, 54, 8, (self.panel_x, -0.6))
        self.play(Transform(prog.mobject, prog2.mobject))
        self.remove(prog.mobject)
        self.add(prog2.mobject)
        prog = prog2
        self.caption("The same lookup now passes every node in between", 3.5)
        self.walk(path2, prog, rt=0.4)
        self.finish_caption()
        res = VGroup(self.label(f"10 nodes: {len(path) - 1} hops", 18, color=WHITE),
                     self.label(f"20 nodes: {len(path2) - 1} hops", 18, color=WHITE),
                     self.label("memory per node O(1), lookup O(N)", 18, color=HPIORANGE)
                     ).arrange(DOWN, aligned_edge=LEFT, buff=0.2).move_to([self.panel_x, 2.2, 0], aligned_edge=UL)
        self.play(FadeIn(res))
        self.caption("Correct, and only one entry per node. But on average a lookup passes half of all nodes: O(N)", 6)
        self.caption("Bigger routing tables could cut across the ring: that is Chord", 4)
        self.finish_caption()
        self.wait(1.5)


# =====================================================================
# Scene 2: Chord fingers
# =====================================================================

class ChordFingers(RingScene):
    """Finger i of node n: the node in charge of n + 2^(i-1); each hop at least halves the
    remaining distance, so a lookup takes O(log N) hops"""
    row_h = 0.36

    def table(self, n, filled=6, used=None, key=None):
        """Finger table of n: rows i, n + 2^(i-1), finger; filled rows show their finger.
        key: rows whose finger passes the key are grey; used: the row of the chosen finger"""
        x = self.panel_x
        head = VGroup(self.label("i", 15, color=GREY_B).move_to([x + 0.2, 0, 0]),
                      self.label(f"{n} + 2^(i−1)", 15, color=GREY_B).move_to([x + 1.6, 0, 0]),
                      self.label("finger", 15, color=GREY_B).move_to([x + 3.3, 0, 0]))
        rows = VGroup()
        fs = fingers(self.nodes, n)
        for i, (t, f) in enumerate(zip(finger_targets(n), fs), start=1):
            y = -i * self.row_h
            col = WHITE
            if key is not None and (f == n or not 0 < cw(n, f) <= cw(n, key)):
                col = GREY_D
            if i == used:
                col = HPIYELLOW
            calc = f"{n} + {2 ** (i - 1)} = {n + 2 ** (i - 1)}" + (f" → {t}" if t != n + 2 ** (i - 1) else "")
            r = VGroup(self.label(str(i), 16, color=col).move_to([x + 0.2, y, 0]),
                       self.label(calc, 16, color=col).move_to([x + 1.6, y, 0]),
                       self.label(f"N{f}", 16, color=col).set_opacity(1 if i <= filled else 0)
                       .move_to([x + 3.3, y, 0]))
            rows.add(r)
        title = self.label(f"finger table of N{n}", 17, color=self.color_of(n)).move_to([x, self.row_h * 1.1, 0], aligned_edge=LEFT)
        g = VGroup(title, head, rows).shift(UP * 2.75)
        return g

    def target_mark(self, t):
        tri = Triangle(color=HPIYELLOW, fill_opacity=1, stroke_width=0).scale(0.07)
        tri.rotate(self.ang(t) + PI / 2).move_to(self.pos(t, self.radius + 0.14))
        return tri

    def script(self):
        self.title("Chord: fingers across the ring")
        ring = self.build_ring(NODES)
        self.add(ring)
        self.caption("The same ring. Idea: more entries in the routing table, pointing across the ring", 5)
        self.finish_caption()

        # ---- build N8's finger table
        n = 8
        fs = fingers(self.nodes, n)
        assert fs == [8, 8, 8, 14, 21, 38], fs
        tab = self.table(n, filled=0)
        self.caption("Finger i of node n: the node in charge of GUID n + 2^(i−1), modulo 64. Here for N8", 6)
        self.play(FadeIn(tab), Indicate(self.marks[n], color=HPIYELLOW))
        self.finish_caption()
        finger_arrows = VGroup()
        for i, (t, f) in enumerate(zip(finger_targets(n), fs), start=1):
            tri = self.target_mark(t)
            full = self.table(n, filled=i)
            self.play(FadeIn(tri, scale=2), Indicate(tab[2][i - 1][1], color=HPIYELLOW), run_time=0.6)
            if i == 1:
                self.caption("Finger 1: 8 + 1 = 9 lies in N8's own arc: N8 is in charge of it", 4.5)
            elif i == 4:
                self.caption("Finger 4: 8 + 8 = 16 lies in N14's arc (14 ≤ 16 < 21): N14", 4.5)
            elif i == 6:
                self.caption("Finger 6: 8 + 32 = 40 lies in N38's arc: a jump across half the ring", 4.5)
            anims = [Transform(tab, full)]
            if f != n:
                arr = self.chord(n, f, self.color_of(f), width=3)
                finger_arrows.add(arr)
                anims.append(GrowArrow(arr))
            self.play(*anims, run_time=0.7)
            self.play(FadeOut(tri), run_time=0.3)
            if i in (1, 4, 6):
                self.finish_caption()
        self.caption("The first fingers coincide. Out of m = 6 entries, only about log N are different nodes", 5.5)
        self.caption("Fingers are dense near the node and sparse far away, distances doubling", 4.5)
        self.finish_caption()

        # ---- lookup K54 from N8
        key = 54
        path = lookup(self.nodes, 8, key)
        assert path == [8, 38, 51], path
        km = self.key_mark(key, self.color_of(in_charge(self.nodes, key)))
        prog = Progress(self, key, 8, (self.panel_x, -0.9))
        self.caption("N8 looks up K54. Rule: forward to the finger farthest along that does not pass the key", 6)
        self.play(FadeIn(km, scale=1.5), FadeIn(prog.mobject), finger_arrows.animate.set_opacity(0.3))
        self.play(Transform(tab, self.table(8, key=key, used=6)))
        self.finish_caption()
        self.caption("Fingers N14, N21, N38 lie before 54; N38 is farthest. A finger never overshoots the key", 5.5)
        arrows = self.walk(path[:2], prog, rt=0.9)
        self.finish_caption()
        self.play(FadeOut(finger_arrows))
        self.caption("At N38: its own finger table. 38 + 16 = 54 lies in N51's arc: finger 5 is N51", 5.5)
        self.play(Transform(tab, self.table(38, key=key, used=5)))
        self.finish_caption()
        more = self.walk(path[1:], prog, rt=0.9, hop0=1)
        self.caption("N51 is in charge of K54 (51 ≤ 54 < 56). 2 hops instead of 7", 4.5)
        self.play(Indicate(self.marks[51], color=HPIYELLOW, scale_factor=1.4), Indicate(km, color=HPIYELLOW))
        self.finish_caption()
        self.caption("Remaining distance: 46, then 16, then 3. Each hop at least halves it: O(log N) hops", 6)
        self.finish_caption()

        # ---- second lookup with wrap-around
        self.play(FadeOut(arrows), FadeOut(more), FadeOut(km), FadeOut(prog.mobject))
        key = 10
        path = lookup(self.nodes, 32, key)
        assert path == [32, 56, 8], path
        km = self.key_mark(key, self.color_of(in_charge(self.nodes, key)))
        prog = Progress(self, key, 32, (self.panel_x, -0.9))
        self.caption("N32 looks up K10: the way leads across 0. All arithmetic is modulo 64", 5)
        self.play(FadeIn(km, scale=1.5), FadeIn(prog.mobject), Transform(tab, self.table(32, key=key, used=6)))
        self.finish_caption()
        self.caption("Finger 6: 32 + 32 = 64, that is 0. GUID 0 lies before N1, so N56, the last node, is in charge", 6)
        a1 = self.walk(path[:2], prog, rt=0.9)
        self.finish_caption()
        self.caption("At N56: 56 + 16 = 72, that is 8: finger 5 is N8, in charge of K10. Again 2 hops", 5.5)
        self.play(Transform(tab, self.table(56, key=key, used=5)))
        a2 = self.walk(path[1:], prog, rt=0.9, hop0=1)
        self.finish_caption()

        # ---- comparison
        self.play(FadeOut(VGroup(a1, a2, km, prog.mobject, tab)))
        stats = {n: hop_stats(n) for n in (10, 20, 1000)}
        assert stats[1000][1] < 0.6 * math.log2(1000) and stats[1000][0] > 400, stats
        x = self.panel_x
        head = VGroup(*[self.label(t, 16, color=GREY_B).move_to([x + dx, 2.6, 0])
                        for t, dx in (("nodes N", 0.6), ("strawman", 2.1), ("Chord", 3.6), ("½ log₂ N", 5.0))])
        lines = VGroup(head)
        for i, n in enumerate((10, 20, 1000)):
            s, c = stats[n]
            y = 2.15 - 0.42 * i
            lines.add(VGroup(self.label(str(n), 17, color=WHITE).move_to([x + 0.6, y, 0]),
                             self.label(f"{s:.1f}", 17, color=HPIORANGE).move_to([x + 2.1, y, 0]),
                             self.label(f"{c:.1f}", 17, color=HPITEAL).move_to([x + 3.6, y, 0]),
                             self.label(f"{0.5 * math.log2(n):.1f}", 17, color=GREY_B).move_to([x + 5.0, y, 0])))
        note = self.label("mean hops, random lookups, 32-bit GUIDs (model)", 14, color=GREY_B).move_to([x + 2.8, 0.75, 0])
        self.caption("Mean hops in a model with random GUIDs: the strawman grows with N, Chord with log N", 6)
        self.play(FadeIn(lines), FadeIn(note))
        self.caption("For 1000 nodes: about 500 hops around the ring, but about 5 with fingers", 5)
        self.caption("The price: m fingers per node, and they must be kept up to date when nodes join and leave", 6)
        self.finish_caption()
        self.wait(1.5)


# =====================================================================
# Scene 3: join and failure
# =====================================================================

KEYS3 = [10, 24, 30, 44, 54]


class ChordJoinFail(RingScene):
    """A joining node takes over keys from its own GUID on; stale fingers cost hops, not
    correctness; a replica on the predecessor survives a crash"""

    def keys_text(self, n, keys, copies=()):
        parts = [f"K{k}" for k in keys] + [f"(K{k})" for k in copies]
        return self.label(f"N{n}: " + (" ".join(parts) if parts else "–"), 16, color=self.color_of(n))

    def store_panel(self, nodes, store, copies=None):
        copies = copies or {}
        rows = VGroup(*[self.keys_text(n, store.get(n, []), copies.get(n, ())) for n in nodes])
        rows.arrange(DOWN, aligned_edge=LEFT, buff=0.14).move_to([self.panel_x, 2.75, 0], aligned_edge=UL)
        return VGroup(self.label("stores", 15, color=GREY_B).next_to(rows, UP, 0.12, aligned_edge=LEFT), rows)

    def fresh_store(self, nodes):
        st = {}
        for k in KEYS3:
            st.setdefault(in_charge(nodes, k), []).append(k)
        return st

    def script(self):
        self.title("Chord: joining and failing nodes")
        ring = self.build_ring(NODES, ticks=False)
        self.add(ring)
        keys = {k: self.key_mark(k, self.color_of(in_charge(self.nodes, k))) for k in KEYS3}
        self.add(*keys.values())
        shown = [8, 14, 21, 38, 42, 51]
        panel = self.store_panel(shown, self.fresh_store(NODES))
        self.add(panel)
        self.caption("The ten-node ring with five keys. Rule as before: a node is in charge from its GUID up to the next node", 6.5)
        self.finish_caption()

        # ---- join
        new = 26
        out = self.pos(new, self.radius + 1.05)
        nm = VGroup(Dot(out, radius=0.09, color=WHITE),
                    self.label(f"N{new} (new)", 15, color=WHITE).next_to(out, RIGHT, 0.1))
        self.caption(f"A new node picks GUID {new}. It knows one member, N1, from a bootstrap server", 5)
        self.play(FadeIn(nm, scale=1.5))
        boot = DashedLine(out, self.pos(1, self.radius + 0.12), dash_length=0.08, color=GREY_B, stroke_width=2)
        self.play(Create(boot))
        self.finish_caption()
        path = lookup(NODES, 1, new)
        assert path == [1, 14, 21], path
        self.caption(f"It asks N1 to look up its own GUID {new}. Normal Chord routing: N1, N14, N21", 5)
        req = Arrow(out, self.pos(1, self.radius + 0.15), buff=0.1, color=REQ, stroke_width=3, tip_length=0.14)
        self.play(GrowArrow(req), run_time=0.7)
        arrows = self.walk(path, color=REQ, rt=0.8)
        rep = Arrow(self.pos(21, self.radius + 0.15), out, buff=0.1, color=RESP, stroke_width=3, tip_length=0.14)
        self.play(GrowArrow(rep), run_time=0.7)
        self.finish_caption()
        self.caption(f"N21 is in charge of 21 to 31, so also of {new}. It answers: you are between me and N32", 5.5)
        self.finish_caption()
        self.play(FadeOut(VGroup(req, rep, arrows, boot)))

        nodes2 = sorted(NODES + [new])
        self.marks[new] = self.node_mark(new)
        self.caption(f"N{new} takes its place. N21 hands over the keys from {new} on: K30 moves, K24 stays", 5.5)
        anims = self.recolor(nodes2)
        self.play(ReplacementTransform(nm, self.marks[new]), *anims, run_time=1.5)
        self.play(keys[30].animate.set_color(self.color_of(new)),
                  Transform(panel, self.store_panel([8, 14, 21, 26, 38, 42, 51], self.fresh_store(nodes2))))
        self.finish_caption()
        self.caption("N21 learns its new successor N26; N26 knows N32. The ring of successors is correct again", 5.5)
        s1, s2 = self.chord(21, new, GREY_B, 2.5), self.chord(new, 32, GREY_B, 2.5)
        self.play(GrowArrow(s1), GrowArrow(s2))
        self.finish_caption()
        self.caption("N26 fills its own finger table by lookups. But the other nodes' fingers are still old", 5)
        self.play(FadeOut(s1), FadeOut(s2))
        self.finish_caption()

        # ---- stale finger
        stale = {n: fingers(NODES, n) for n in NODES}      # computed before the join
        stale[21] = fingers(NODES, 21)                    # its successor pointer is new (next_hop uses nodes2)
        fresh14 = fingers(nodes2, 14)
        assert stale[14][4] == 21 and fresh14[4] == 26, (stale[14], fresh14)
        self.caption("N14's finger 5 should point to the node in charge of 14 + 16 = 30: now N26, but it still says N21", 6.5)
        f_old = self.chord(14, 21, GREY_B, 2.5)
        f_new = DashedLine(self.pos(14, self.radius - 0.2), self.pos(new, self.radius - 0.2), dash_length=0.08,
                           color=self.color_of(new), stroke_width=2.5)
        fl = self.label("finger 5 of N14: N21 (stale)", 16, color=HPIORANGE).move_to([self.panel_x, -0.4, 0], aligned_edge=LEFT)
        self.play(GrowArrow(f_old), FadeIn(fl))
        self.finish_caption()
        path = lookup(nodes2, 14, 30, table=lambda n: stale.get(n, fingers(nodes2, n)))
        assert path == [14, 21, 26], path
        path_fresh = lookup(nodes2, 14, 30)
        assert path_fresh == [14, 26], path_fresh
        prog = Progress(self, 30, 14, (self.panel_x, -1.1), unit=0.18)
        self.caption("N14 looks up K30. The stale finger N21 lies before 30, so it is still a correct step", 5.5)
        self.play(FadeIn(prog.mobject))
        arrows = self.walk(path, prog, rt=0.9)
        self.finish_caption()
        self.caption("N21 forwards to its successor N26. One extra hop, but the right result", 5)
        self.finish_caption()
        self.caption("Fingers only point backwards from the key, never past it: stale ones cost hops, not correctness", 6)
        self.caption("Each node checks its fingers now and then. With finger 5 = N26: one hop", 5)
        self.play(FadeOut(arrows), FadeOut(f_old), Create(f_new),
                  Transform(fl, self.label("finger 5 of N14: N26 (refreshed)", 16, color=HPITEAL).move_to(fl, aligned_edge=LEFT)))
        prog2 = Progress(self, 30, 14, (self.panel_x, -1.1), unit=0.18)
        self.play(Transform(prog.mobject, prog2.mobject))
        self.remove(prog.mobject)
        self.add(prog2.mobject)
        arrows = self.walk(path_fresh, prog2, rt=0.9)
        self.finish_caption()
        self.play(FadeOut(VGroup(arrows, f_new, fl, prog2.mobject)))

        # ---- replicas and a crash
        store = self.fresh_store(nodes2)
        copies = {}
        for n in nodes2:
            copies[n] = store.get(successor(nodes2, n), [])
        shown = [8, 21, 26, 38, 42, 48, 51]
        self.caption("Against failures: each node also stores a copy of its successor's keys", 5)
        self.play(Transform(panel, self.store_panel(shown, store, copies)))
        copy44 = self.key_mark(44, self.color_of(38)).set_opacity(0.7).move_to(self.pos(40, self.radius - 0.5))
        self.play(FadeIn(copy44, target_position=keys[44]))
        self.finish_caption()
        self.caption("N38 holds a copy of K44, which belongs to its successor N42", 4.5)
        self.finish_caption()
        cross = Cross(Square(0.3).move_to(self.pos(42)), stroke_color=HPIRED, stroke_width=6)
        self.caption("N42 crashes. N38 notices: its successor does not answer any more", 4.5)
        self.play(Create(cross), self.marks[42].animate.set_opacity(0.3))
        self.finish_caption()
        nodes3 = [n for n in nodes2 if n != 42]
        self.caption("N38 takes N48 as successor and is now in charge of 38 to 47. Its copy of K44 is the real thing now", 6.5)
        anims = self.recolor(nodes3)
        self.play(*anims, FadeOut(keys[44]), copy44.animate.set_opacity(1).move_to(keys[44]), run_time=1.5)
        store3 = self.fresh_store(nodes3)
        copies3 = {n: store3.get(successor(nodes3, n), []) for n in nodes3}
        self.play(Transform(panel, self.store_panel([8, 21, 26, 38, 48, 51], store3, copies3)))
        self.finish_caption()
        path = lookup(nodes3, 8, 44)
        assert path == [8, 38], path
        self.caption("N8 looks up K44: finger 6 is N38, which is in charge and has the data", 5)
        arrows = self.walk(path, rt=0.9)
        self.play(Indicate(copy44, color=HPIYELLOW, scale_factor=1.5))
        self.finish_caption()
        self.caption("N38 now copies N48's keys as its new replica. Fingers that pointed to N42 time out once and are replaced", 6.5)
        self.caption("All of N42's load lands on N38. Virtual GUIDs spread it over many nodes, as in consistent hashing", 6.5)
        self.finish_caption()
        self.wait(1.5)


# =====================================================================
# Participants as boxes (Plaxton, Kademlia)
# =====================================================================

class BoxNodes(MessageScene):
    """MessageScene whose participants are boxes; messages stay outside them"""
    msg_gap = 0.08

    def post(self, msg, *args, **kwargs):
        self._msg = msg
        return super().post(msg, *args, **kwargs)

    def path(self, src, dst):
        a, b = src.get_center(), dst.get_center()
        d = (b - a) / np.linalg.norm(b - a)
        m = getattr(self, "_msg", None)
        half = self._exit(m, d) - 0.04 if m is not None else 0
        gap = self.msg_gap + half
        return a + d * (self._exit(src, d) + gap), b - d * (self._exit(dst, -d) + gap)

    @staticmethod
    def _exit(mob, d):
        r = mob[0]
        tx = r.width / 2 / abs(d[0]) if abs(d[0]) > 1e-9 else np.inf
        ty = r.height / 2 / abs(d[1]) if abs(d[1]) > 1e-9 else np.inf
        return min(tx, ty) + 0.04

    def hop(self, src, dst, lines, color, kind="msg"):
        fl = self.post(self.message(lines, color=color), src, dst, kind=kind)
        self.run(after=lambda e: e.flight is fl)
        return fl


# =====================================================================
# Scene 4: Plaxton routing
# =====================================================================

PLAX_FIXED = ["65A1FC", "D13DA3", "D4213F", "D462BA", "D467C4", "D471F1"]
PLAX_KEY = "D46A1C"
PLAX_N = 2000
HEX = "0123456789ABCDEF"


class Plaxton:
    """2000 random 6-digit GUIDs plus the nodes of the example; leaf set: 2 on each side"""

    def __init__(self, seed=3, n=PLAX_N, leaf=2):
        rng = random.Random(seed)
        s = set(PLAX_FIXED)
        lo, hi = int("D462BA", 16), int("D471F1", 16)
        while len(s) < n:
            v = rng.randrange(16 ** 6)
            if not lo < v < hi:         # keep the example's neighbourhood as it is
                s.add(f"{v:06X}")
        self.guids = sorted(s)
        self.leaf_n = leaf

    def in_charge(self, k):
        c = [g for g in self.guids if g <= k]
        return c[-1] if c else self.guids[-1]

    def leaf(self, v):
        i, n = self.guids.index(v), len(self.guids)
        return [self.guids[(i + j) % n] for j in range(-self.leaf_n, self.leaf_n + 1) if j]

    def entry(self, v, r, c):
        """Row r, column c of v's table: a node sharing r digits with v whose next digit is c.
        Among several, a real system takes the one nearest in the network; here: the example's
        node if there is one, else a fixed pick"""
        if v[r] == c:
            return None
        cands = [g for g in self.guids if g.startswith(v[:r] + c)]
        if not cands:
            return None
        pref = [g for g in cands if g in PLAX_FIXED]
        return pref[0] if pref else cands[len(cands) // 2]

    def step(self, v, k):
        """(next node, reason, row) per the slide "Forwarding"; next None: v is in charge"""
        if self.in_charge(k) == v:
            return None, "self", None
        for x in self.leaf(v):
            if self.in_charge(k) == x:
                return x, "leaf", None
        r = next(i for i in range(len(k)) if v[i] != k[i])
        e = self.entry(v, r, k[r])
        assert e, (v, r)
        return e, "table", r

    def route(self, v, k):
        out = []
        while True:
            nxt, why, r = self.step(v, k)
            out.append((v, why, r))
            if nxt is None:
                return out
            v = nxt


class PlaxtonRouting(BoxNodes):
    """Each hop fixes at least one more hex digit of the key; the leaf set does the last step"""
    msg_time = 1.0
    msg_size = 14
    cell_w = 0.72
    cell_h = 0.4

    def guid_box(self, name, pos, matched=0):
        digits = VGroup(*[self.label(ch, 19, color=HPIYELLOW if i < matched else WHITE) for i, ch in enumerate(name)])
        digits.arrange(RIGHT, buff=0.06)
        rect = RoundedRectangle(corner_radius=0.08, width=digits.width + 0.4, height=digits.height + 0.36,
                                color=GREY_B, stroke_width=3, fill_color=HPIBLACK, fill_opacity=1).move_to(pos)
        digits.move_to(rect)
        return VGroup(rect, digits)

    def table(self, v, row=None, col=None):
        """Rows 0-3 of v's routing table; cells show the prefix a node there starts with"""
        x0, y0 = -6.15, 0.55
        g = VGroup()
        for c, ch in enumerate(HEX):
            g.add(self.label(ch, 14, color=HPIYELLOW if (col == ch) else GREY_B)
                  .move_to([x0 + (c + 1) * self.cell_w, y0, 0]))
        for r in range(4):
            y = y0 - (r + 1) * self.cell_h
            g.add(self.label(str(r), 14, color=HPIYELLOW if r == row else GREY_B).move_to([x0 + 0.1, y, 0]))
            for c, ch in enumerate(HEX):
                e = self.model.entry(v, r, ch)
                if v[r] == ch:
                    text, color = "–", GREY_D
                elif e:
                    text, color = v[:r] + ch + "…", GREY_B
                else:
                    text, color = "", GREY_B
                if r == row and ch == col:
                    color = HPIYELLOW
                if text:
                    g.add(self.label(text, 13, color=color).move_to([x0 + (c + 1) * self.cell_w, y, 0]))
        grid = VGroup(*[Line([x0 + 0.4, y0 - 0.2 - r * self.cell_h, 0],
                             [x0 + 16.5 * self.cell_w, y0 - 0.2 - r * self.cell_h, 0], color=GREY_D, stroke_width=1)
                        for r in range(5)])
        title = self.label(f"routing table of {v}, rows 0 to 3", 15, color=GREY_B).move_to([x0, y0 + 0.4, 0], aligned_edge=LEFT)
        return VGroup(title, grid, g)

    def cell_box(self, row, col):
        x0, y0 = -6.15, 0.55
        c = HEX.index(col)
        return SurroundingRectangle(Rectangle(width=self.cell_w - 0.06, height=self.cell_h - 0.08)
                                    .move_to([x0 + (c + 1) * self.cell_w, y0 - (row + 1) * self.cell_h, 0]),
                                    buff=0, color=HPIYELLOW, stroke_width=3)

    def leaf_text(self, v, hit=None):
        parts = [(x, HPIYELLOW if x == hit else GREY_B) for x in self.model.leaf(v)]
        g = VGroup(self.label(f"leaf set of {v}:", 15, color=GREY_B))
        for i, (x, c) in enumerate(parts):
            if i == 2:
                g.add(self.label(v, 15, color=WHITE))
            g.add(self.label(x, 15, color=c))
        return g.arrange(RIGHT, buff=0.22).move_to([-6.15, -1.85, 0], aligned_edge=LEFT)

    def script(self):
        self.model = Plaxton()
        route = self.model.route(PLAX_FIXED[0], PLAX_KEY)
        path = [v for v, _, _ in route]
        assert path == PLAX_FIXED[:5], path
        assert [w for _, w, _ in route] == ["table", "table", "table", "leaf", "self"], route
        assert [r for _, _, r in route][:3] == [0, 1, 2], route
        assert self.model.in_charge(PLAX_KEY) == "D467C4"

        self.title("Plaxton routing: one more digit per hop", 24)
        self.nodes = {}
        xs = [-5.3, -2.65, 0.0, 2.65, 5.3]
        y = 2.05
        common = lambda a, b: next((i for i in range(len(a)) if a[i] != b[i]), len(a))
        boxes = {}
        shares = {}
        for v, x in zip(path, xs):
            boxes[v] = self.guid_box(v, [x, y, 0], common(v, PLAX_KEY))
            self.nodes[v] = boxes[v]
            c = common(v, PLAX_KEY)
            shares[v] = self.label(f"shares {c} digit{'s' if c != 1 else ''}", 14,
                                   color=HPIYELLOW if c else GREY_B).next_to(boxes[v], DOWN, 0.1)
        keyt = VGroup(self.label("key", 17, color=GREY_B), self.guid_box(PLAX_KEY, ORIGIN, 0)[1])
        keyt.arrange(RIGHT, buff=0.2).move_to([4.6, 3.45, 0])
        self.add(keyt)

        self.caption("GUIDs as hex digits; here 6 instead of 32. 2000 nodes. Node 65A1FC routes a request for key D46A1C", 7)
        self.play(FadeIn(boxes[path[0]]), FadeIn(shares[path[0]]))
        self.finish_caption()
        tab = self.table(path[0])
        self.caption("Its routing table: row r holds nodes that share the first r digits with 65A1FC and differ in the next", 6.5)
        self.play(FadeIn(tab))
        self.finish_caption()
        self.caption("A '–' marks its own digit. Row 3 is empty: among 2000 nodes hardly any share four digits with it", 6.5)
        self.finish_caption()

        lt = self.leaf_text(path[0])
        self.caption("Plus the leaf set: the nodes with the next lower and next higher GUIDs", 4.5)
        self.play(FadeIn(lt))
        self.finish_caption()

        texts = {
            0: "In charge? No. A leaf in charge? No. First differing digit: position 0. Row 0, column D",
            1: "D13DA3 shares 1 digit with the key. Row 1, column 4: a node starting with D4",
            2: "D4213F shares 2 digits. Row 2, column 6: a node starting with D46",
        }
        msg = None
        for i, (v, why, r) in enumerate(route[:-1]):
            nxt = path[i + 1]
            if why == "table":
                col = PLAX_KEY[r]
                self.caption(texts[i], 6)
                new_tab = self.table(v, r, col)
                self.play(Transform(tab, new_tab), Transform(lt, self.leaf_text(v)))
                box = self.cell_box(r, col)
                tgt = self.label(f"row {r}, column {col} → {nxt}", 16, color=HPIYELLOW).move_to([5.4, 0.95, 0], aligned_edge=RIGHT)
                self.play(Create(box), FadeIn(tgt))
                self.finish_caption()
            else:
                self.caption("D462BA: no row has a node starting with D46A. But its leaf set contains D467C4", 6)
                self.play(Transform(tab, self.table(v)), Transform(lt, self.leaf_text(v, hit=nxt)))
                self.finish_caption()
                self.caption("D467C4 is in charge of D46A1C: the next node, D471F1, is larger than the key. Forward directly", 6.5)
                box, tgt = VGroup(), VGroup()
            if boxes[nxt] not in self.mobjects:
                self.play(FadeIn(boxes[nxt]), run_time=0.5)
            self.hop(v, nxt, [f"to {PLAX_KEY}"], REQ)
            self.play(FadeIn(shares[nxt], shift=DOWN * 0.1), run_time=0.4)
            self.play(FadeOut(box), FadeOut(tgt), run_time=0.4)
            self.finish_caption()

        self.play(Indicate(boxes[path[-1]], color=HPIYELLOW, scale_factor=1.15))
        self.play(LaggedStart(*[Indicate(shares[v], color=HPIYELLOW, scale_factor=1.3) for v in path], lag_ratio=0.3))
        self.caption("4 hops. Each table hop fixed one more digit: D, D4, D46. The leaf set did the last step", 6)
        self.caption(f"In general log₁₆ N table hops: with {PLAX_N} nodes, log₁₆ {PLAX_N} ≈ {math.log(PLAX_N, 16):.1f}", 5.5)
        self.caption("Where a row has several candidates, Pastry picks the one nearest in the network", 5)
        self.finish_caption()
        self.wait(1.5)


# =====================================================================
# Scene 5: Kademlia
# =====================================================================

KAD_BITS, KAD_K, KAD_ALPHA = 4, 2, 2
KAD_NODES = [0b0001, 0b0011, 0b0100, 0b0110, 0b1000, 0b1001, 0b1010, 0b1100, 0b1101, 0b1111]
KAD_OWN, KAD_KEY = 0b0110, 0b1011
# contacts each node has met, in the order met; a bucket keeps the first k of them
KAD_MET = {
    0b0110: [0b1100, 0b1111, 0b0001, 0b0011, 0b0100, 0b1000, 0b1010],
    0b1111: [0b0001, 0b1000, 0b1001, 0b1100, 0b1101],
    0b1100: [0b0100, 0b1010, 0b1000, 0b1111, 0b1101],
    0b1010: [0b0011, 0b0100, 0b0110, 0b1100, 0b1101, 0b1000, 0b1001],
    0b1001: [0b0001, 0b0110, 0b1100, 0b1111, 0b1010, 0b1000],
}


def b4(x):
    return format(x, f"0{KAD_BITS}b")


def kbucket(own, x):
    """Bucket n (1-based): first n-1 bits as own, bit n differs"""
    return KAD_BITS - (own ^ x).bit_length() + 1


def kbuckets(own, met=None):
    met = KAD_MET.get(own, []) if met is None else met
    bs = {i: [] for i in range(1, KAD_BITS + 1)}
    for x in met:
        b = kbucket(own, x)
        if x not in bs[b] and len(bs[b]) < KAD_K:
            bs[b].append(x)
    return bs


def kad_known(own):
    return [x for v in kbuckets(own).values() for x in v]


def kad_find_node(n, key):
    return sorted(kad_known(n), key=lambda x: x ^ key)[:KAD_K]


def kad_lookup(own, key):
    """Rounds of alpha parallel queries: [(queried node, its answer)], until the k closest
    known nodes have all answered"""
    short = list(kad_known(own))
    queried, rounds = set(), []
    while True:
        best = sorted(short, key=lambda x: x ^ key)
        if all(x in queried for x in best[:KAD_K]):
            return rounds, best
        q = [x for x in best if x not in queried][:KAD_ALPHA]
        rnd = []
        for x in q:
            queried.add(x)
            ans = kad_find_node(x, key)
            rnd.append((x, ans))
            short += [a for a in ans if a not in short and a != own]
        rounds.append(rnd)


class KademliaLookup(BoxNodes):
    """XOR distance; buckets by common prefix; iterative lookup with alpha parallel queries;
    contacted nodes learn the requester"""
    msg_time = 1.3
    msg_size = 13
    split = False
    msc_speed = 2.2

    # ---------- part A: tree ----------
    def tree(self):
        top, dy, x0, dx = 2.55, 0.85, -5.62, 0.75
        leaf_x = lambda i: x0 + i * dx
        g = VGroup()
        pos = {}
        for level in range(KAD_BITS + 1):
            n = 2 ** level
            span = 16 / n
            for j in range(n):
                xs = leaf_x(j * span + (span - 1) / 2)
                pos[(level, j)] = np.array([xs, top - level * dy, 0])
        for level in range(KAD_BITS):
            for j in range(2 ** level):
                for b in (0, 1):
                    a, c = pos[(level, j)], pos[(level + 1, 2 * j + b)]
                    g.add(Line(a, c, color=GREY_D, stroke_width=2))
                    g.add(self.label(str(b), 12, color=GREY_C).move_to((a + c) / 2 + (LEFT if b == 0 else RIGHT) * 0.14))
        leaves = {}
        for i in range(16):
            p = pos[(KAD_BITS, i)]
            if i in KAD_NODES:
                col = HPIYELLOW if i == KAD_OWN else WHITE
                leaves[i] = VGroup(Dot(p, radius=0.09, color=col), self.label(b4(i), 13, color=col).next_to(p, DOWN, 0.12))
            else:
                leaves[i] = VGroup(Dot(p, radius=0.04, color=GREY_D))
        return g, leaves, pos

    def part_tree(self):
        edges, leaves, pos = self.tree()
        self.caption("Kademlia, with 4-bit IDs: all 16 IDs as leaves of a binary tree. Ten of them are nodes", 6)
        self.play(Create(edges), run_time=2)
        self.play(LaggedStart(*[FadeIn(l) for l in leaves.values()], lag_ratio=0.05))
        self.finish_caption()

        d = KAD_OWN ^ KAD_KEY
        xor = VGroup(self.label(f"  {b4(KAD_OWN)}", 17, color=HPIYELLOW), self.label(f"⊕ {b4(KAD_KEY)}", 17, color=WHITE),
                     self.label(f"= {b4(d)} = {d}", 17, color=HPIORANGE)).arrange(DOWN, aligned_edge=RIGHT, buff=0.08)
        xor.move_to([5.4, 2.75, 0])
        self.caption("Distance: XOR of two IDs, read as a number. Own node 0110 to key 1011: 1101, that is 13", 6)
        self.play(FadeIn(xor))
        self.finish_caption()
        self.caption("A long common prefix means a small distance: close in the tree is close in XOR", 5)
        self.caption("Symmetric: d(a, b) = d(b, a). Unlike the ring, where one direction is far longer", 5)
        self.finish_caption()

        # buckets of 0110
        spans = {1: (8, 15), 2: (0, 3), 3: (4, 5), 4: (7, 7)}
        cols = {1: HPIBLUE, 2: HPITEAL, 3: HPILILAC, 4: HPIGREEN}
        bs = kbuckets(KAD_OWN)
        assert bs == {1: [0b1100, 0b1111], 2: [0b0001, 0b0011], 3: [0b0100], 4: []}, bs
        self.caption("Own routing table: one list (bucket) per bit position n. Bucket n: first n−1 bits as own, bit n differs", 7)
        frames = VGroup()
        for b, (lo, hi) in spans.items():
            p0, p1 = pos[(KAD_BITS, lo)], pos[(KAD_BITS, hi)]
            r = RoundedRectangle(corner_radius=0.1, width=p1[0] - p0[0] + 0.62, height=0.78, color=cols[b],
                                 stroke_width=2.5).move_to([(p0[0] + p1[0]) / 2, p0[1] - 0.18, 0])
            t = self.label(f"bucket {b}", 14, color=cols[b]).next_to(r, DOWN, 0.08)
            frames.add(VGroup(r, t))
            self.play(Create(r), FadeIn(t), run_time=0.6)
        self.finish_caption()
        self.caption("Bucket 1 covers half of all IDs, bucket 4 a single one: fine-grained near the own node", 5.5)
        self.finish_caption()
        kept = [x for v in bs.values() for x in v]
        dropped = [x for x in KAD_NODES if x != KAD_OWN and x not in kept]
        self.caption("Each bucket keeps at most k nodes, here k = 2. Of the six nodes in bucket 1, 0110 knows 1100 and 1111", 7)
        self.play(*[leaves[x].animate.set_opacity(0.3) for x in dropped],
                  *[Indicate(leaves[x], color=HPIYELLOW) for x in kept])
        self.finish_caption()
        self.play(FadeOut(VGroup(edges, *leaves.values(), frames, xor)))

    # ---------- part B: lookup ----------
    def kbox(self, x, pos, color=GREY_B):
        t = self.label(b4(x), 16, color=WHITE)
        rect = RoundedRectangle(corner_radius=0.07, width=t.width + 0.3, height=t.height + 0.28, color=color,
                                stroke_width=3, fill_color=HPIBLACK, fill_opacity=1).move_to(pos)
        return VGroup(rect, t.move_to(rect))

    def shortlist(self):
        x, y = (2.35, 3.3) if not self.split else (2.6, 3.45)
        step = 0.27 if not self.split else 0.2
        rows = VGroup(self.label("shortlist of 0110, by distance to 1011", 14, color=GREY_B)
                      .move_to([x, y, 0], aligned_edge=LEFT))
        for i, n in enumerate(sorted(self.short, key=lambda n: n ^ KAD_KEY)):
            st = self.state.get(n, "")
            col = {"asked": HPIBLUE, "answered": HPITEAL}.get(st, WHITE)
            rows.add(VGroup(self.label(b4(n), 15, color=col), self.label(f"d = {n ^ KAD_KEY}", 15, color=col),
                            self.label(st or "asked", 14, color=col).set_opacity(1 if st else 0)).arrange(RIGHT, buff=0.3)
                     .move_to([x, y - 0.33 - i * step, 0], aligned_edge=LEFT))
        return rows

    def part_lookup(self):
        others = sorted([n for n in KAD_NODES if n != KAD_OWN], key=lambda n: -(n ^ KAD_KEY))
        own_pos = [-5.4, 1.7, 0] if not self.split else [-5.6, 2.75, 0]
        row_y = -1.0 if not self.split else 1.15
        xs = np.linspace(-5.6, 5.4, len(others))
        self.nodes = {b4(KAD_OWN): self.kbox(KAD_OWN, own_pos, HPIYELLOW)}
        dist = VGroup()
        for n, x in zip(others, xs):
            self.nodes[b4(n)] = self.kbox(n, [x, row_y, 0])
            dist.add(self.label(f"d = {n ^ KAD_KEY}", 13, color=GREY_B).next_to(self.nodes[b4(n)], DOWN, 0.08))
        far = self.label("far from 1011  ←", 13, color=GREY_B).next_to(dist[0], DOWN, 0.12, aligned_edge=LEFT)
        near = self.label("→  close to 1011", 13, color=GREY_B).next_to(dist[-1], DOWN, 0.12, aligned_edge=RIGHT)

        rounds, best = kad_lookup(KAD_OWN, KAD_KEY)
        assert [[(b4(x), [b4(a) for a in ans]) for x, ans in r] for r in rounds] == [
            [("1111", ["1001", "1000"]), ("1100", ["1010", "1000"])],
            [("1010", ["1001", "1000"]), ("1001", ["1010", "1000"])]], rounds
        assert best[0] == 0b1010

        if self.split:
            self.msc_names = ["0110", "1111", "1100", "1010", "1001"]
            self.add(self.make_msc(self.msc_names, top=0.05, step=0.48, left=-5.9, right=6.8, speed=self.msc_speed,
                                   label_size=13))
            self.add(self.label("time →", 13, color=GREY_B).next_to([6.8, 0.05, 0], UP + LEFT, 0.1))
        self.caption("Lookup of key 1011 by node 0110. The other nodes in a row, sorted by their distance to the key", 6)
        self.play(FadeIn(self.nodes["0110"]), *[FadeIn(self.nodes[b4(n)]) for n in others], FadeIn(dist),
                  FadeIn(far), FadeIn(near))
        self.finish_caption()
        self.short = list(kad_known(KAD_OWN))
        self.state = {}
        sl = self.shortlist()
        self.caption("0110 starts with the nodes it knows from its buckets, sorted by distance to 1011", 5.5)
        self.play(FadeIn(sl))
        self.finish_caption()

        learned = set()

        def on_query(fl):
            x = fl.payload
            fresh = KAD_OWN not in KAD_MET.get(x, []) and x not in learned
            ans = kad_find_node(x, KAD_KEY)
            anims = [Indicate(self.nodes[b4(x)], color=HPIBLUE, scale_factor=1.12)]
            if fresh:
                learned.add(x)
                note = self.label("+0110", 13, color=HPIYELLOW).next_to(self.nodes[b4(x)], UP, 0.08)
                anims.append(FadeIn(note, shift=UP * 0.1))
                self.fade_later(note, start=1.2, duration=0.4)
            self.play(*anims, run_time=0.5)
            reply = self.message([", ".join(b4(a) for a in ans)], color=RESP)
            self.post(reply, b4(x), "0110", kind="reply", payload=(x, ans), on_arrive=on_reply)

        def on_reply(fl):
            x, ans = fl.payload
            self.state[x] = "answered"
            for a in ans:
                if a not in self.short and a != KAD_OWN:
                    self.short.append(a)
            anims = [Transform(self.sl, self.shortlist())]
            anims.append(self.absorb_anim(fl))
            if self.msc:
                anims += self.mark_anims("0110", "append", HPITEAL)
            self.play(*anims, run_time=0.6)

        self.sl = sl
        caps = [
            ("Ask the α = 2 closest: 1111 and 1100, in parallel. FIND_NODE(1011): who of yours is closest to 1011?", 7),
            ("They answer with the k = 2 closest nodes they know. 1010 and 1001 are closer than anything 0110 knew", 6.5),
        ]
        for i, rnd in enumerate(rounds):
            if i == 0:
                self.caption(caps[0][0], caps[0][1])
            else:
                self.caption("Next round: ask the two closest not yet asked, 1010 and 1001", 5)
            for x, _ in rnd:
                self.state[x] = "asked"
            self.play(Transform(self.sl, self.shortlist()), run_time=0.4)
            for j, (x, _) in enumerate(rnd):
                self.post(self.message(["FIND_NODE", "1011"], color=REQ), "0110", b4(x), kind="query", payload=x,
                          on_arrive=on_query, after=0.15 * j)
            self.run()
            self.finish_caption()
            if i == 0:
                self.caption(caps[1][0], caps[1][1])
                self.caption("1111 and 1100 also put 0110 into their own buckets: routes are learned while looking up", 6.5)
                self.finish_caption()
        self.caption("Nobody returned a node closer than 1010, and the two closest have answered: done", 5.5)
        self.play(Indicate(self.nodes["1010"], color=HPIYELLOW, scale_factor=1.2))
        self.finish_caption()
        self.caption("1010 is closest to 1011: there 0110 stores or fetches the value, usually at the k closest", 6)
        self.finish_caption()
        if not self.split:
            asked = [x for rnd in rounds for x, _ in rnd]
            spokes = VGroup(*[DashedLine(self.nodes["0110"].get_center(), self.nodes[b4(x)].get_center(),
                                         dash_length=0.08, color=REQ, stroke_width=2).set_z_index(-1) for x in asked])
            self.play(LaggedStart(*[Create(l) for l in spokes], lag_ratio=0.25), run_time=1.5)
        if self.split:
            self.caption("Iterative: every arrow starts or ends at 0110. Chord and Pastry forward the request from node to node", 7)
        else:
            self.caption("Iterative: 0110 asks every node itself. Chord and Pastry forward the request from node to node", 7)
        self.caption("A slow or dead node delays only one of the α queries; the others go on", 5)
        self.finish_caption()

    def script(self):
        self.title("Kademlia: XOR distance, iterative lookup", 24)
        if not self.split:
            self.part_tree()
        else:
            self.caption("Kademlia lookup with a message sequence chart: who talks to whom", 4.5)
            self.finish_caption()
        self.part_lookup()
        if self.msc:
            print(f"MSC used up to x = {self.msc.clock:.2f} of {self.msc.right}")
        self.wait(1.5)


class KademliaLookupMSC(KademliaLookup):
    split = True
    msg_size = 12
    msg_time = 1.1


# =====================================================================
# Scene 6: BitTorrent piece selection
# =====================================================================

BT_PIECES, BT_PEERS, BT_SEED_ROUNDS, BT_ROUNDS, BT_SEED = 6, 4, 6, 10, 1


def bt_sim(policy, seed=BT_SEED, rounds=BT_ROUNDS):
    """One seed uploads one piece per round (to the leechers in turn) and leaves after
    BT_SEED_ROUNDS rounds; each leecher also gets one piece per round from another leecher.
    The piece is picked at random, or rarest first (fewest copies among the leechers).
    Returns per round the transfers [(peer, piece, source)], source 'S' or a peer index"""
    rng = random.Random(seed)
    have = [set() for _ in range(BT_PEERS)]
    log = []
    for t in range(rounds):
        snap = [set(h) for h in have]
        count = lambda p: sum(p in h for h in snap)

        def pick(opts):
            if policy == "rarest":
                mn = min(count(p) for p in opts)
                opts = [p for p in opts if count(p) == mn]
            return rng.choice(opts)
        got = []
        for i in range(BT_PEERS):
            if t < BT_SEED_ROUNDS and i == t % BT_PEERS:
                opts = [p for p in range(BT_PIECES) if p not in snap[i]]
                if opts:
                    got.append((i, pick(opts), "S"))
            avail = [p for p in range(BT_PIECES) if p not in snap[i]
                     and any(p in snap[j] for j in range(BT_PEERS) if j != i)
                     and not any(g[0] == i and g[1] == p for g in got)]
            if avail:
                p = pick(avail)
                src = rng.choice([j for j in range(BT_PEERS) if j != i and p in snap[j]])
                got.append((i, p, src))
        for i, p, _ in got:
            have[i].add(p)
        log.append(got)
    return log, have


class RarestFirst(Captions, Scene):
    """With rarest-first the pieces spread evenly and the swarm survives the seed leaving;
    with random selection a piece can die out"""
    cell = 0.6

    def construct(self):
        self.caption_end = 0.0
        self.script()

    def label(self, text, size=20, **kwargs):
        kwargs.setdefault("font", HPI_Font)
        return Text(text, font_size=size * 5, **kwargs).scale(0.2)

    def panel(self, policy, x0):
        """Table: rows seed, P1..P4; columns pieces; copies below"""
        c, y0 = self.cell, 1.7
        g = VGroup(self.label({"random": "random piece", "rarest": "rarest first"}[policy], 20,
                              color=HPIORANGE if policy == "random" else HPITEAL).move_to([x0 + 3 * c, y0 + 0.95, 0]))
        cells = {}
        names = ["seed"] + [f"P{i + 1}" for i in range(BT_PEERS)]
        for r, nm in enumerate(names):
            y = y0 - r * c
            g.add(self.label(nm, 17, color=GREY_B).move_to([x0 - 0.5, y, 0]))
            for p in range(BT_PIECES):
                sq = Square(c - 0.06, stroke_color=GREY_D, stroke_width=1.5, fill_color=HPIBLACK, fill_opacity=1)
                sq.move_to([x0 + p * c + c / 2, y, 0])
                if r == 0:
                    sq.set_fill(GREY_B, 1)
                cells[(r, p)] = sq
                g.add(sq)
        for p in range(BT_PIECES):
            g.add(self.label(str(p + 1), 15, color=GREY_B).move_to([x0 + p * c + c / 2, y0 + 0.45, 0]))
        cy = y0 - len(names) * c + 0.05
        g.add(self.label("copies", 16, color=GREY_B).move_to([x0 - 0.6, cy, 0]))
        counts = VGroup(*[self.label("0", 18, color=HPIRED).move_to([x0 + p * c + c / 2, cy, 0]) for p in range(BT_PIECES)])
        g.add(counts)
        return dict(group=g, cells=cells, counts=counts, x0=x0, cy=cy, have=[set() for _ in range(BT_PEERS)],
                    seed_row=VGroup(*[cells[(0, p)] for p in range(BT_PIECES)]))

    def count_anims(self, P):
        anims = []
        for p in range(BT_PIECES):
            n = sum(p in h for h in P["have"])
            col = HPIRED if n == 0 else WHITE
            t = self.label(str(n), 18, color=col).move_to(P["counts"][p])
            anims.append(Transform(P["counts"][p], t))
        return anims

    def round_anims(self, P, got):
        anims = []
        for i, p, src in got:
            P["have"][i].add(p)
            col = HPIORANGE if src == "S" else HPITEAL
            anims.append(P["cells"][(i + 1, p)].animate.set_fill(col, 1))
        return anims + self.count_anims(P)

    def script(self):
        self.add(self.label("BitTorrent: which piece next?", 26, color=WHITE).to_corner(UL, buff=0.3))
        logs = {pol: bt_sim(pol) for pol in ("random", "rarest")}
        missing = {pol: [p for p in range(BT_PIECES) if not any(p in h for h in logs[pol][1])] for pol in logs}
        done = {pol: sum(len(h) == BT_PIECES for h in logs[pol][1]) for pol in logs}
        assert missing["random"] and not missing["rarest"] and done["rarest"] == BT_PEERS, (missing, done)
        lost = missing["random"][0]

        P = {"random": self.panel("random", -5.0), "rarest": self.panel("rarest", 1.7)}
        legend = VGroup(VGroup(Square(0.22, fill_color=HPIORANGE, fill_opacity=1, stroke_width=0),
                               self.label("from the seed", 14, color=GREY_B)).arrange(RIGHT, buff=0.12),
                        VGroup(Square(0.22, fill_color=HPITEAL, fill_opacity=1, stroke_width=0),
                               self.label("from another peer", 14, color=GREY_B)).arrange(RIGHT, buff=0.12)
                        ).arrange(RIGHT, buff=0.5).move_to([0, -2.35, 0])
        clock = self.label("round 0", 20, color=WHITE).move_to([0, 1.1, 0])

        self.caption("A file in six pieces. One seed has all of them; four peers have none", 5)
        self.play(FadeIn(P["random"]["group"]), FadeIn(P["rarest"]["group"]), FadeIn(clock))
        self.finish_caption()
        self.caption("Per round the seed uploads one piece, to the peers in turn. Each peer also gets one piece from another peer", 7)
        self.play(FadeIn(legend))
        self.finish_caption()
        self.caption("Left: each peer picks a random piece it lacks. Right: the piece with the fewest copies among the peers", 6.5)
        self.finish_caption()

        for t in range(BT_ROUNDS):
            anims = [Transform(clock, self.label(f"round {t + 1}", 18, color=WHITE).move_to(clock))]
            for pol in P:
                anims += self.round_anims(P[pol], logs[pol][0][t])
            if t == 1:
                self.caption("Random: the seed sometimes sends a piece the peers already have. Rarest first: always a new one", 6.5)
            self.play(*anims, run_time=0.9)
            self.wait(0.3)
            if t == BT_SEED_ROUNDS - 1:
                self.finish_caption()
                self.caption(f"After {BT_SEED_ROUNDS} rounds the seed leaves", 3.5)
                anims = []
                for pol in P:
                    row = P[pol]["seed_row"]
                    cross = Line(row.get_left(), row.get_right(), color=HPIRED, stroke_width=5)
                    anims += [row.animate.set_fill(GREY_D, 1), Create(cross)]
                self.play(*anims)
                self.finish_caption()
                self.caption(f"Random: piece {lost + 1} never left the seed. No peer has it: copies 0", 5)
                self.play(Indicate(P["random"]["counts"][lost], color=HPIRED, scale_factor=1.6))
                self.finish_caption()
                self.caption("The peers go on trading among themselves", 3)
        self.finish_caption()
        self.caption(f"Rarest first: all {BT_PEERS} peers complete. Random: everyone stuck at {BT_PIECES - len(missing['random'])} of {BT_PIECES} pieces", 6.5)
        self.caption("Rarest first keeps every piece in many copies: the swarm survives seeds and peers leaving", 6)
        self.caption("(One run of a small model; random selection loses a piece in most of its runs)", 5)
        self.finish_caption()
        self.wait(1.5)
