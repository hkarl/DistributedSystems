"""Memcached and consistent hashing videos for ch_04, sections "Memcached" and
"Consistent hashing".

Scene plan: ch04_scenes.org (part C). The message scene (cache-aside) builds on the box
participants of lb.py and on ../../templates/videos/dsscene.py; the hashing scenes are plain
manim with the same captions/subtitles.

Render (480p while scenes change; -qh only for the final version):
    manim -ql memcached.py CacheAside CacheAsideMSC ModuloHashing ConsistentHashing MemcachedFailure
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/memcached/480p15
"""
from manim import *

from pathlib import Path
import bisect
import hashlib
import math
import random
import sys

sys.path.append(str(Path(__file__).parent))
from lb import BoxScene, RoundMSC, BinsScene, REQ, RESP, CTRL
from dsscene import *

DBC = HPIORANGE


def h64(s, m=64):
    """Deterministic hash of a string into 0 .. m-1"""
    return int(hashlib.md5(s.encode()).hexdigest(), 16) % m


def h01(s):
    """Deterministic hash of a string into [0, 1)"""
    return int(hashlib.md5(s.encode()).hexdigest(), 16) / 16 ** 32


# =====================================================================
# Scene C1: cache-aside with memcached
# =====================================================================

class CacheAside(BoxScene):
    """Local caches: built twice, stored twice. Shared memcached: get, miss, DB, set; the
    second server hits. A write goes to the DB and deletes the key; the next read refills."""
    msg_time = 1.2
    msg_size = 15
    box_size = 18
    addr_size = 13
    split = False
    msc_speed = 0.5

    def table_row(self, node, key, value, color=WHITE):
        rows = self.tables[node]
        t = self.label(f"{key} = {value}", 14, color=color)
        if len(rows):
            t.next_to(rows[-1], DOWN, 0.06, aligned_edge=LEFT)
        else:
            t.next_to(self.nodes[node], RIGHT, 0.25).align_to(self.nodes[node], UP)
        rows.add(t)
        return t

    def db_query(self, src, text="SELECT page 42", answer="rows"):
        self.hop(src, "DB", [text], REQ)
        self.n_db += 1
        self.db_count.become(self.label(f"queries: {self.n_db}", 15, color=DBC).move_to(self.db_count))
        self.play(Indicate(self.db_count, color=DBC), run_time=0.6)
        self.hop("DB", src, [answer], RESP)

    def note(self, name, text, color=HPIYELLOW, direction=UP):
        t = self.label(text, 15, color=color).next_to(self.nodes[name], direction, 0.12)
        self.play(FadeIn(t, scale=1.2), run_time=0.4)
        return t

    def script(self):
        self.setup_boxes()
        self.title("Memcached: a shared cache, used cache-aside", 22)
        if self.split:
            pos = dict(WS1=(-5.9, 2.55), WS2=(-5.9, 1.05), M0=(-0.9, 3.05), M1=(-0.9, 2.05), M2=(-0.9, 1.05),
                       DB=(-3.1, 0.35))
        else:
            pos = dict(WS1=(-5.6, 1.8), WS2=(-5.6, -0.9), M0=(0.2, 2.6), M1=(0.2, 1.0), M2=(0.2, -0.6),
                       DB=(-2.4, -2.0))
        self.add(self.box("WS1", "web server", pos["WS1"]), self.box("WS2", "web server", pos["WS2"]),
                 self.box("DB", "database", pos["DB"]))
        mem = VGroup(*[self.box(m, "memcached", pos[m]) for m in ("M0", "M1", "M2")])
        self.tables = {m: VGroup() for m in ("M0", "M1", "M2")}
        self.n_db = 0
        self.db_count = self.label("queries: 0", 15, color=DBC).next_to(self.nodes["DB"], RIGHT, 0.25)
        self.add(self.db_count)
        if self.split:
            self.msc = RoundMSC(self, ["WS1", "WS2", "M1", "DB"], top=-0.4, step=0.45, left=-6.2, right=6.9,
                                speed=self.msc_speed, label_size=13)
            self.add(self.msc.mobject, self.label("time →", 13, color=GREY_B).next_to([6.9, -0.4, 0], UP + LEFT, 0.12))

        # ---- naive: local caches
        self.caption("Two web servers build pages from the database. Building a page costs queries and time", 6)
        self.caption("First idea: each web server keeps the pages it built in its own memory", 5)
        self.db_query("WS1")
        local1 = self.label("local: page:42", 14, color=HPIYELLOW).next_to(self.addr["WS1"], DOWN, 0.08)
        self.play(FadeIn(local1))
        self.caption("A user of WS2 wants the same page. WS2 cannot see WS1's memory: it builds the page again", 6)
        self.db_query("WS2")
        local2 = self.label("local: page:42", 14, color=HPIYELLOW).next_to(self.addr["WS2"], DOWN, 0.08)
        self.play(FadeIn(local2))
        self.caption("Built twice, stored twice; with many servers, the memory holds many copies of the same pages", 6)
        self.finish_caption()

        # ---- memcached
        self.caption("Instead: memcached nodes, together one large key/value store. The nodes know nothing of each other", 6.5)
        self.play(FadeOut(local1), FadeOut(local2), FadeIn(mem))
        self.play(*[FadeIn(self.table_row(m, k, v, GREY_B)) for m, k, v in
                    (("M0", "user:7", "{…}"), ("M2", "page:13", "<html…>"))])
        self.finish_caption()
        self.caption("WS1 needs page:42. Its client library maps the key to a node: here M1", 5)
        n = self.note("WS1", "page:42 → M1")
        self.hop("WS1", "M1", ["get page:42"], REQ)
        self.caption("Not there: a miss. WS1 builds the page from the database and stores it in M1", 5.5)
        self.hop("M1", "WS1", ["miss"], CTRL)
        self.play(FadeOut(n))
        self.db_query("WS1")
        self.hop("WS1", "M1", ["set page:42", "<html…>"], REQ)
        self.play(FadeIn(self.table_row("M1", "page:42", "<html…>", HPIYELLOW)))
        self.finish_caption()

        self.caption("WS2 needs the same page: same key, same node, a hit. The database is not asked", 5.5)
        n = self.note("WS2", "page:42 → M1", direction=DOWN if not self.split else UP)
        self.hop("WS2", "M1", ["get page:42"], REQ)
        self.hop("M1", "WS2", ["<html…>"], RESP)
        self.play(FadeOut(n))
        self.finish_caption()

        # ---- write: update the DB, delete the key
        self.caption("Page 42 changes. WS1 writes to the database, then deletes the key in memcached", 5.5)
        self.db_query("WS1", "UPDATE page 42", "ok")
        self.hop("WS1", "M1", ["delete page:42"], CTRL)
        row = self.tables["M1"][-1]
        self.play(FadeOut(row, shift=RIGHT * 0.3))
        self.tables["M1"].remove(row)
        self.caption("The next read misses and fills the cache with the new page", 4)
        self.hop("WS2", "M1", ["get page:42"], REQ)
        self.hop("M1", "WS2", ["miss"], CTRL)
        self.db_query("WS2")
        self.hop("WS2", "M1", ["set page:42", "<html… v2>"], REQ)
        self.play(FadeIn(self.table_row("M1", "page:42", "<html… v2>", HPIYELLOW)))
        self.finish_caption()
        self.caption("Why delete, not set? Two writers setting values may arrive in the wrong order and leave an old page", 6.5)
        self.caption("Delete is safe to repeat; Facebook adds leases for the remaining races (Nishtala et al. 2013)", 6)
        self.caption("Cache-aside: the web server decides what is cached. Memcached only stores what it is told", 5.5)
        self.finish_caption()
        assert self.n_db == 5, self.n_db
        if self.msc:
            print(f"MSC used up to x = {self.msc.clock:.2f} of {self.msc.right}")
        self.wait(1.5)


class CacheAsideMSC(CacheAside):
    split = True
    box_size = 15
    addr_size = 11
    msg_size = 12


# =====================================================================
# Scene C2: modulo hashing
# =====================================================================

KEYS = list(range(17, 57))      # 40 keys: two full periods of lcm(4, 5) = 20
SLIDE_KEYS = set(range(17, 27))  # the slide's table


class ModuloHashing(BinsScene):
    """hash(key) % 4 spreads the keys; with a fifth server, key % 5 moves 6 of the slide's 10
    keys and 32 of 40 (80 % = N/(N+1)): each moved key is a cache miss."""
    col_x = [-5.2, -2.6, 0.0, 2.6, 5.2]

    def slot_pos(self, server, slot):
        return np.array([self.col_x[server] + (-0.42 if slot % 2 == 0 else 0.42), 1.75 - 0.42 * (slot // 2), 0])

    def key_box(self, k):
        t = self.label(str(k), 15, color=WHITE if k in SLIDE_KEYS else GREY_B)
        r = RoundedRectangle(corner_radius=0.05, width=0.68, height=0.32, stroke_width=1.5,
                             color=GREY_B if k in SLIDE_KEYS else GREY_D, fill_color=HPIBLACK, fill_opacity=1)
        return VGroup(r, t)

    def script(self):
        self.add(self.label("Mapping keys to servers: hash(key) % N", 26, color=WHITE).to_corner(UL, buff=0.3))
        heads = [self.label(f"S{s}", 20, color=HPIYELLOW).move_to([self.col_x[s], 2.4, 0]) for s in range(5)]
        formula = self.label("server = key % 4", 20, color=WHITE).move_to([0, 3.05, 0])
        self.add(*heads[:4], formula)
        sep = [DashedLine([x + 1.3, 2.6, 0], [x + 1.3, -0.3, 0], dash_length=0.06, color=GREY_D, stroke_width=1)
               for x in self.col_x[:4]]
        self.add(*sep[:3])

        # 4 servers: slots by key order within the column
        slot4 = {}
        for s in range(4):
            for i, k in enumerate(sorted(k for k in KEYS if k % 4 == s)):
                slot4[k] = (s, i)
        boxes = {k: self.key_box(k).move_to(self.slot_pos(*slot4[k])) for k in KEYS}

        self.caption("Here the key itself serves as its hash, as on the slides. Four servers: key % 4", 5)
        for k in sorted(SLIDE_KEYS)[:4]:
            calc = self.label(f"{k} % 4 = {k % 4}", 18, color=HPIYELLOW).move_to([0, -1.0, 0])
            self.play(FadeIn(calc), FadeIn(boxes[k], target_position=calc), run_time=0.6)
            self.play(FadeOut(calc), run_time=0.25)
        self.play(LaggedStart(*[FadeIn(boxes[k], scale=1.3) for k in sorted(SLIDE_KEYS)[4:]], lag_ratio=0.2), run_time=1.5)
        self.caption("The slide's keys 17 to 26 in white; 30 more keys in grey", 4)
        self.play(LaggedStart(*[FadeIn(boxes[k], scale=1.3) for k in KEYS if k not in SLIDE_KEYS], lag_ratio=0.05),
                  run_time=2)
        self.caption("Well spread: ten keys per server. Fine, as long as nothing changes", 4.5)
        self.finish_caption()

        # fifth server
        self.caption("A fifth server joins. Now server = key % 5: every key is computed again", 5)
        self.play(FadeIn(heads[4]), FadeIn(sep[3]),
                  Transform(formula, self.label("server = key % 5", 20, color=HPIORANGE).move_to(formula)))
        stay = [k for k in KEYS if k % 5 == k % 4]
        moved = [k for k in KEYS if k % 5 != k % 4]
        taken = {k: slot4[k] for k in stay}
        free = {s: [i for i in range(10) if (s, i) not in taken.values()] for s in range(5)}
        new_slot = dict(taken)
        for k in sorted(moved):
            s = k % 5
            new_slot[k] = (s, free[s].pop(0))
        self.play(*[Indicate(boxes[k], color=HPIGREEN, scale_factor=1.15) for k in stay], run_time=1)
        self.play(*[boxes[k][0].animate.set_stroke(HPIGREEN, width=2.5) for k in stay], run_time=0.4)
        self.play(*[boxes[k][0].animate.set_stroke(HPIORANGE) for k in moved], run_time=0.5)
        self.play(LaggedStart(*[boxes[k].animate.move_to(self.slot_pos(*new_slot[k])) for k in sorted(moved)],
                              lag_ratio=0.04), run_time=4)
        n_slide = sum(1 for k in moved if k in SLIDE_KEYS)
        assert (n_slide, len(moved)) == (6, 32), (n_slide, len(moved))
        frac = len(moved) / len(KEYS)
        rows = VGroup(self.label(f"slide's keys moved: {n_slide} of 10", 18, color=WHITE),
                      self.label(f"all keys moved: {len(moved)} of {len(KEYS)} = {frac:.0%}", 18, color=HPIORANGE),
                      self.label("in general: N/(N+1) of all keys, here 4/5", 18, color=GREY_B)
                      ).arrange(DOWN, aligned_edge=LEFT, buff=0.15).move_to([0, -1.25, 0])
        self.caption(f"Only the keys in green stay where they were. {n_slide} of the slide's 10 keys move", 5)
        self.play(FadeIn(rows[0]))
        self.caption(f"Over all keys: {frac:.0%} move. Going from N to N+1 servers, a key stays only if both remainders agree", 6.5)
        self.play(FadeIn(rows[1]), FadeIn(rows[2]))
        self.finish_caption()
        self.caption("For a cache, every moved key is a miss: the next request goes to the database", 5.5)
        self.caption("Adding one server would hit the database with almost the whole load. Better: consistent hashing", 6)
        self.finish_caption()
        self.wait(1.5)


# =====================================================================
# Scene C3: consistent hashing
# =====================================================================

RING = 64
SERVER_COLORS = [HPIBLUE, HPIORANGE, HPITEAL, HPIYELLOW, PURPLE_B]
POINTS = {0: 0, 1: 39, 2: 48, 3: 59}     # one point per server on the ring 0..63: arcs 39, 9, 11, 5
NEW_POINT = 19                          # S4, inside S0's arc: takes 8 of the 40 keys


def owner(points, v):
    """Server responsible for ring value v: from a server's point up to the next point
    (the point with the largest value <= v; below the smallest point: the largest point)"""
    best = max(((p, s) for s, p in points.items() if p <= v), default=None)
    if best is None:
        best = max((p, s) for s, p in points.items())
    return best[1]


def shares(point_list):
    """point_list: sorted [(position in [0,1), server)]; share of the ring per server"""
    out = {}
    n = len(point_list)
    for i, (p, s) in enumerate(point_list):
        nxt = point_list[(i + 1) % n][0] + (1 if i == n - 1 else 0)
        out[s] = out.get(s, 0) + nxt - p
    return out


class ConsistentHashing(BinsScene):
    """Ring 0..63; distance; four servers, one point each; a fifth server takes over part of
    one arc (few keys move); uneven arcs and virtual nodes; removing a server; lookup."""
    center = np.array([-3.4, 0.05, 0])
    radius = 2.15

    def pos(self, v, r=None, m=RING):
        a = 2 * PI * v / m
        r = self.radius if r is None else r
        return self.center + r * np.array([math.cos(a), math.sin(a), 0])

    def arc(self, v0, v1, color, width=14, r=None, m=RING, opacity=1.0):
        """Ring segment from v0 to v1 (counterclockwise, values in 0..m)"""
        r = self.radius if r is None else r
        span = (v1 - v0) % m or m
        return Arc(radius=r, start_angle=2 * PI * v0 / m, angle=2 * PI * span / m, arc_center=self.center,
                   stroke_width=width, color=color, stroke_opacity=opacity)

    def ring_arcs(self, points):
        """points: {server: value}; coloured arcs"""
        items = sorted((v, s) for s, v in points.items())
        return VGroup(*[self.arc(v, items[(i + 1) % len(items)][0], SERVER_COLORS[s])
                        for i, (v, s) in enumerate(items)])

    def server_mark(self, s, v):
        d = Dot(self.pos(v), radius=0.09, color=WHITE)
        t = self.label(f"S{s}", 16, color=SERVER_COLORS[s]).move_to(self.pos(v, self.radius + 0.45))
        return VGroup(d, t)

    def key_dot(self, k, color):
        return Dot(self.pos(self.key_val[k], self.radius - 0.32 - 0.12 * self.key_layer[k]), radius=0.05, color=color)

    def script(self):
        self.add(self.label("Consistent hashing", 26, color=WHITE).to_corner(UL, buff=0.3))
        ring = Circle(radius=self.radius, color=GREY_C, stroke_width=3).move_to(self.center)
        ticks = VGroup(*[VGroup(Line(self.pos(v, self.radius - 0.1), self.pos(v, self.radius + 0.1), color=GREY_B),
                                self.label(str(v), 14, color=GREY_B).move_to(self.pos(v, self.radius + 0.4)))
                         for v in (0, 16, 32, 48)])
        self.add(ring, ticks)
        info_x = 0.9

        # ---- distance
        self.caption("Keys and servers get IDs from the same space, here 0 to 63, drawn as a ring", 5)
        a, b = 30, 48
        ma = VGroup(Dot(self.pos(a), color=WHITE), self.label("a", 17, color=WHITE).move_to(self.pos(a, self.radius - 0.75)))
        mb = VGroup(Dot(self.pos(b), color=WHITE), self.label("b", 17, color=WHITE).move_to(self.pos(b, self.radius - 0.75)))
        self.play(FadeIn(ma), FadeIn(mb))
        d1 = self.arc(a, b, HPIYELLOW, width=6, r=self.radius - 0.25)
        t1 = self.label("δ(30, 48) = 48 − 30 = 18", 18, color=HPIYELLOW).move_to([info_x, 2.4, 0], aligned_edge=LEFT)
        self.caption("Distance: count in one direction only, modulo 64", 4)
        self.play(Create(d1), FadeIn(t1))
        d2 = self.arc(b, a, HPIORANGE, width=6, r=self.radius - 0.45)
        t2 = self.label("δ(48, 30) = (30 − 48) mod 64 = 46", 18, color=HPIORANGE).next_to(t1, DOWN, 0.2, aligned_edge=LEFT)
        self.play(Create(d2), FadeIn(t2))
        self.finish_caption()
        self.play(FadeOut(VGroup(ma, mb, d1, d2, t1, t2)))

        # ---- four servers, one point each
        self.caption("Each server gets a point on the ring. It is responsible from its point up to the next server's point", 6.5)
        marks = {s: self.server_mark(s, v) for s, v in POINTS.items()}
        arcs = self.ring_arcs(POINTS)
        self.play(*[FadeIn(m) for m in marks.values()], *[FadeOut(t[1]) for t in ticks])
        self.play(Create(arcs), run_time=1.5)
        self.finish_caption()
        self.key_val = {k: h64(f"key{k}") for k in KEYS}
        seen = {}
        self.key_layer = {}
        for k in KEYS:
            v = self.key_val[k]
            self.key_layer[k] = seen.get(v, 0)
            seen[v] = self.key_layer[k] + 1
        own4 = {k: owner(POINTS, self.key_val[k]) for k in KEYS}
        dots = {k: self.key_dot(k, SERVER_COLORS[own4[k]]) for k in KEYS}
        self.caption("The same 40 keys as before, now at hash(key) mod 64. Each belongs to the arc it falls on", 6)
        self.play(LaggedStart(*[FadeIn(dots[k], scale=2) for k in KEYS], lag_ratio=0.04), run_time=2.5)
        counts = lambda own, n: [sum(1 for k in KEYS if own[k] == s) for s in range(n)]
        bars = self.count_bars(counts(own4, 4), 4)
        self.play(FadeIn(bars))
        self.finish_caption()

        # ---- fifth server
        pts5 = dict(POINTS)
        pts5[4] = NEW_POINT
        own5 = {k: owner(pts5, self.key_val[k]) for k in KEYS}
        moved = [k for k in KEYS if own5[k] != own4[k]]
        assert len(moved) == 8 and all(own4[k] == 0 and own5[k] == 4 for k in moved), moved
        self.caption(f"A fifth server joins at {NEW_POINT}. It takes over part of S0's arc, and nothing else", 5.5)
        marks[4] = self.server_mark(4, NEW_POINT)
        self.play(FadeIn(marks[4], scale=1.5))
        self.play(Transform(arcs, self.ring_arcs(pts5)),
                  *[dots[k].animate.set_color(SERVER_COLORS[4]).scale(1.6) for k in moved], run_time=1.5)
        self.play(*[dots[k].animate.scale(1 / 1.6) for k in moved], run_time=0.4)
        self.play(Transform(bars, self.count_bars(counts(own5, 5), 5)))
        res = self.label(f"moved: {len(moved)} of 40 keys (modulo: 32 of 40)", 18, color=HPIORANGE)
        res.move_to([info_x, -1.6, 0], aligned_edge=LEFT)
        self.play(FadeIn(res))
        self.caption(f"Only {len(moved)} of the 40 keys move, all from S0 to S4. With modulo hashing it was 32", 5.5)
        self.caption("On average 1/(N+1) of the keys move: just the share of the new server", 5)
        self.finish_caption()
        items = sorted((v, s) for s, v in pts5.items())
        lens = [(items[(i + 1) % 5][0] - v) % RING for i, (v, s) in enumerate(items)]
        self.caption(f"But look at the arcs: by chance, they range from {min(lens)} to {max(lens)} values", 5)
        self.finish_caption()

        # ---- virtual nodes
        self.play(FadeOut(VGroup(*dots.values(), res, bars, *marks.values(), ticks)))
        self.caption("Remedy: many points per server, at hash(server name, i). The ring is now the whole hash space", 6)
        rng_points = {}
        for npts in (1, 4, 100):
            rng_points[npts] = sorted((h01(f"S{s}#{i}"), s) for s in range(5) for i in range(npts))
        share_bars = None
        spread = {}
        for npts in (1, 4, 100):
            pl = rng_points[npts]
            sh = shares(pl)
            spread[npts] = max(sh.values()) / min(sh.values())
            segs = VGroup(*[self.arc(p, pl[(i + 1) % len(pl)][0] + (1 if i == len(pl) - 1 else 0), SERVER_COLORS[s], m=1)
                            for i, (p, s) in enumerate(pl)])
            new_bars = self.share_bars([sh[s] for s in range(5)], f"{npts} point{'s' if npts > 1 else ''} per server")
            if share_bars is None:
                self.play(Transform(arcs, segs), FadeIn(new_bars))
                share_bars = new_bars
            else:
                self.play(Transform(arcs, segs), Transform(share_bars, new_bars))
            self.caption({1: "One point per server: shares of the ring range from small to huge",
                          4: "Four points per server: better",
                          100: "100 points per server: every server close to 20 %. Rule of thumb: 100 to 200"}[npts],
                         4.5 if npts < 100 else 5.5)
            self.finish_caption()
        assert spread[1] > 3 and spread[100] < 1.5, spread

        # ---- removing a server
        pl = [(p, s) for p, s in rng_points[100] if s != 2]
        sh = shares(pl)
        segs = VGroup(*[self.arc(p, pl[(i + 1) % len(pl)][0] + (1 if i == len(pl) - 1 else 0), SERVER_COLORS[s], m=1)
                        for i, (p, s) in enumerate(pl)])
        self.caption("S2 fails: each of its 100 arcs goes to a different neighbour. Its load spreads over all others", 6)
        self.play(Transform(arcs, segs), Transform(share_bars, self.share_bars([sh.get(s, 0) for s in range(5)],
                                                                                "100 points, S2 removed")), run_time=1.5)
        self.caption("With one point per server, a single neighbour would get all of it", 4.5)
        self.finish_caption()

        # ---- lookup
        self.play(FadeOut(share_bars))
        self.caption("Finding the server: the client keeps the sorted list of all points. Back to one point each", 5.5)
        self.play(Transform(arcs, self.ring_arcs(pts5)), *[FadeIn(m) for m in marks.values()], run_time=1.5)
        lst = sorted((v, s) for s, v in pts5.items())
        cells = VGroup(*[VGroup(self.label(str(v), 17, color=WHITE), self.label(f"S{s}", 14, color=SERVER_COLORS[s]))
                         .arrange(DOWN, buff=0.08) for v, s in lst]).arrange(RIGHT, buff=0.45)
        cells.move_to([info_x + 2.6, 1.6, 0])
        frame = SurroundingRectangle(cells, buff=0.15, color=GREY_D, corner_radius=0.06)
        self.play(FadeIn(cells), Create(frame))
        key = 41
        kt = self.label(f"key: hash = {key}", 18, color=HPIYELLOW).move_to([info_x + 2.6, 0.5, 0])
        self.play(FadeIn(kt))
        i = bisect.bisect_right([v for v, _ in lst], key) - 1
        v, s = lst[i]
        assert (v, s) == (39, 1), (v, s)
        self.caption(f"Binary search for the last point at or before {key}: {v}, so S{s}. Below the first point: wrap to the last", 6.5)
        kdot = VGroup(Dot(self.pos(key, self.radius - 0.3), radius=0.08, color=HPIYELLOW),
                      self.label(str(key), 15, color=HPIYELLOW).move_to(self.pos(key, self.radius - 0.65)))
        self.play(FadeIn(kdot, scale=1.5))
        self.play(Indicate(cells[i], color=HPIYELLOW, scale_factor=1.3))
        self.play(Create(SurroundingRectangle(cells[i], buff=0.08, color=HPIYELLOW, corner_radius=0.05)),
                  FadeIn(self.label(f"→ S{s}", 18, color=SERVER_COLORS[s]).next_to(kt, RIGHT, 0.2)))
        self.caption("log(points) steps per lookup. When servers join or leave, every client needs the new list", 5.5)
        self.finish_caption()
        self.wait(1.5)

    def count_bars(self, counts, n):
        g = VGroup(self.label("keys per server", 16, color=GREY_B).move_to([0.9, 2.5, 0], aligned_edge=LEFT))
        for s, c in enumerate(counts):
            y = 2.0 - 0.42 * s
            g.add(self.label(f"S{s}", 15, color=SERVER_COLORS[s]).move_to([0.9, y, 0], aligned_edge=LEFT))
            g.add(Rectangle(width=max(c * 0.22, 0.01), height=0.26, stroke_width=0, fill_color=SERVER_COLORS[s],
                            fill_opacity=1).move_to([1.45, y, 0], aligned_edge=LEFT))
            g.add(self.label(str(c), 15, color=WHITE).move_to([1.6 + c * 0.22, y, 0], aligned_edge=LEFT))
        return g

    def share_bars(self, sh, title):
        g = VGroup(self.label(f"share of the ring: {title}", 16, color=GREY_B).move_to([0.9, 2.5, 0], aligned_edge=LEFT))
        scale = 8.0
        for s, x in enumerate(sh):
            y = 2.0 - 0.42 * s
            g.add(self.label(f"S{s}", 15, color=SERVER_COLORS[s]).move_to([0.9, y, 0], aligned_edge=LEFT))
            g.add(Rectangle(width=max(x * scale, 0.01), height=0.26, stroke_width=0, fill_color=SERVER_COLORS[s],
                            fill_opacity=1).move_to([1.45, y, 0], aligned_edge=LEFT))
            g.add(self.label(f"{x:.0%}", 15, color=WHITE).move_to([1.6 + x * scale, y, 0], aligned_edge=LEFT))
        ideal = DashedLine([1.45 + 0.2 * scale, 2.2, 0], [1.45 + 0.2 * scale, 2.0 - 0.42 * 4 - 0.2, 0],
                           dash_length=0.06, color=WHITE, stroke_width=1.5)
        g.add(ideal)
        return g


# =====================================================================
# Scene C4: a memcached node fails
# =====================================================================

NKEYS, RATE, T_FAIL, T_END, BIN = 600, 300.0, 3.0, 12.0, 0.25
NODE_POINTS = 100


class Ring:
    def __init__(self, servers, npts=NODE_POINTS):
        self.pts = sorted((h01(f"M{s}#{i}"), s) for s in servers for i in range(npts))
        self.vals = [p for p, _ in self.pts]

    def node(self, key):
        i = bisect.bisect_right(self.vals, h01(f"k{key}")) - 1
        return self.pts[i][1]       # i = -1: wraps to the last point


def failure_sim(scheme, seed=5):
    """Requests (uniform over NKEYS keys, RATE per second) against a warm cache of three nodes;
    M1 fails at T_FAIL. Returns DB queries per second in bins of BIN seconds, and the total
    number of misses after the failure"""
    rng = random.Random(seed)
    if scheme == "consistent":
        before, after = Ring([0, 1, 2]).node, Ring([0, 2]).node
    else:
        before, after = (lambda k: k % 3), (lambda k: k % 2 * 2)     # nodes 0, 2 remain: k % 2 -> 0 or 2
    cache = {s: set() for s in (0, 1, 2)}
    for k in range(NKEYS):
        cache[before(k)].add(k)
    nbins = int(T_END / BIN)
    misses = [0] * nbins
    t, failed, total = 0.0, False, 0
    while True:
        t += rng.expovariate(RATE)
        if t >= T_END:
            break
        if not failed and t >= T_FAIL:
            failed = True
            cache[1] = set()
        k = rng.randrange(NKEYS)
        s = after(k) if failed else before(k)
        if k not in cache[s]:
            misses[int(t / BIN)] += 1
            cache[s].add(k)
            total += 1
    return [m / BIN for m in misses], total


class MemcachedFailure(BinsScene):
    """M1 fails: with consistent hashing only its keys miss once (about a third); with modulo
    hashing (3 → 2 nodes) about two thirds of all keys miss. The DB absorbs the burst."""

    def script(self):
        self.add(self.label("Memcached: a node fails", 26, color=WHITE).to_corner(UL, buff=0.3))
        series = {sch: failure_sim(sch) for sch in ("consistent", "modulo")}
        tot_c, tot_m = series["consistent"][1], series["modulo"][1]
        assert 0.25 * NKEYS < tot_c < 0.42 * NKEYS and 0.6 * NKEYS < tot_m < 0.75 * NKEYS, (tot_c, tot_m)

        # nodes
        boxes = {}
        for s, x in zip((0, 1, 2), (-4.0, -2.0, 0.0)):
            r = RoundedRectangle(corner_radius=0.08, width=1.3, height=0.55, color=GREY_B, stroke_width=3)
            r.move_to([x, 2.6, 0])
            boxes[s] = VGroup(r, self.label(f"M{s}", 18, color=WHITE).move_to(r))
        db = VGroup(RoundedRectangle(corner_radius=0.08, width=1.6, height=0.55, color=GREY_B, stroke_width=3)
                    .move_to([3.4, 2.6, 0]))
        db.add(self.label("database", 18, color=WHITE).move_to(db[0]))
        self.add(*boxes.values(), db)
        self.add(self.label("memcached", 14, color=GREY_B).next_to(VGroup(*boxes.values()), DOWN, 0.1))

        # chart
        ax = Axes(x_range=[0, T_END, 1], y_range=[0, 300, 100], x_length=10.5, y_length=3.4, tips=False,
                  axis_config={"color": GREY_C, "stroke_width": 2}).move_to([0.2, -0.6, 0])
        ticks = VGroup(*[self.label(f"{x}", 13, color=GREY_B).next_to(ax.c2p(x, 0), DOWN, 0.12) for x in range(0, 13, 2)],
                       *[self.label(f"{y}", 13, color=GREY_B).next_to(ax.c2p(0, y), LEFT, 0.12) for y in (100, 200, 300)])
        yl = self.label("database queries per second", 15, color=GREY_B).next_to(ax.c2p(0, 300), UP, 0.15).align_to(ax, LEFT)
        xl = self.label("time in s", 14, color=GREY_B).next_to(ax.c2p(T_END, 0), DOWN, 0.4).align_to(ax, RIGHT)
        self.add(ax, ticks, yl, xl)
        colors = {"consistent": HPITEAL, "modulo": HPIORANGE}
        names = {"consistent": f"consistent hashing: {tot_c} misses", "modulo": f"modulo, 3 → 2 nodes: {tot_m} misses"}
        clocks = {sch: ValueTracker(0.0) for sch in ("consistent", "modulo")}

        def curve(sch):
            clock = clocks[sch]
            vals = series[sch][0]
            pts = [ax.c2p(0, vals[0])]
            for i, v in enumerate(vals):
                pts += [ax.c2p(i * BIN, v), ax.c2p((i + 1) * BIN, v)]
            line = VMobject(color=colors[sch], stroke_width=3)

            def upd(m):
                t = clock.get_value()
                n = max(2, min(len(pts), 1 + 2 * int(t / BIN + 1e-9)))
                m.set_points_as_corners(pts[:n])
            line.add_updater(upd)
            return line
        lines = {sch: curve(sch) for sch in ("consistent", "modulo")}
        legend = VGroup(*[VGroup(Line(ORIGIN, RIGHT * 0.4, color=colors[s], stroke_width=4),
                                 self.label(names[s], 15, color=colors[s])).arrange(RIGHT, buff=0.15)
                          for s in ("consistent", "modulo")]).arrange(DOWN, aligned_edge=LEFT, buff=0.12)
        legend.move_to(ax.c2p(T_END * 0.55, 270), aligned_edge=UL)
        self.add(lines["consistent"])

        def run_to(sch, t1, rt):
            self.play(clocks[sch].animate.set_value(t1), run_time=rt, rate_func=linear)

        self.caption("Three memcached nodes, a warm cache: 300 requests per second, all hits. The database is idle", 6)
        run_to("consistent", T_FAIL, 6)
        self.caption("M1 fails. Its data is gone: memcached keeps no replicas", 4.5)
        cross = Cross(boxes[1][0], stroke_color=HPIRED, stroke_width=6).scale(0.8)
        self.play(boxes[1].animate.set_opacity(0.35), Create(cross))
        fail = DashedLine(ax.c2p(T_FAIL, 0), ax.c2p(T_FAIL, 300), dash_length=0.08, color=HPIRED, stroke_width=2)
        self.play(Create(fail), FadeIn(legend[0]))
        self.finish_caption()
        self.caption("Consistent hashing: M1's keys now belong to M0 and M2. Each of them misses once", 5.5)
        run_to("consistent", T_END, 9)
        self.caption(f"{tot_c} of {NKEYS} keys missed: about one third, M1's share. Then the cache is warm again", 6)
        self.finish_caption()
        self.caption("The same with modulo hashing: from key % 3 to key % 2", 4.5)
        clocks["modulo"].set_value(T_FAIL)
        self.add(lines["modulo"])
        self.play(FadeIn(legend[1]))
        run_to("modulo", T_END, 9)
        self.caption(f"{tot_m} misses: about two thirds of all keys, also on the nodes that did not fail", 6)
        self.caption("The database must absorb such bursts. Memcached is a cache: the database holds the truth", 6)
        self.finish_caption()
        for l in lines.values():
            l.clear_updaters()
        self.wait(1.5)
