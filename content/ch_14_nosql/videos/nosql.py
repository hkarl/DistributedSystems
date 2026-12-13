"""CAP, rumour spreading and sharding videos for ch_14.

Scene plan: nosql_scenes.org (scenes 1-3). Writes orange, reads and replies blue, errors and
lost messages red. The gossip runs (push and push-pull, fixed seed), the hash split of the
order ids and the servers a range query or a new order reaches come from the small models
below and are asserted.

Render (480p while scenes change; -qh only for the final version):
    manim -ql nosql.py CapPartition RumourSpreading ShardingStrategies
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/nosql/480p15
"""
from manim import *

from pathlib import Path
import hashlib
import math
import random
import statistics
import sys

sys.path.append(str(Path(__file__).parent.parent.parent / "ch_09_msqQueuing" / "videos"))
from graphscene import *

WRITE = HPIORANGE
READ = HPIBLUE
GOOD = HPIGREEN


# =====================================================================
# Models
# =====================================================================

# ---------- Rumour spreading ----------
GOSSIP_N = 16


def gossip(seed, pull=False):
    """Rounds of push (and pull) gossip from site 0.

    Push: every informed site contacts one random other site. Pull (push-pull only): every
    uninformed site contacts one random site and learns the update if that site already knew
    it at the start of the round. Returns per round the list of contacts (src, dst, kind) and
    the set of informed sites after the round."""
    rnd = random.Random(seed)
    inf = {0}
    rounds = []
    while len(inf) < GOSSIP_N:
        new = set(inf)
        contacts = []
        for v in sorted(inf):
            w = rnd.choice([u for u in range(GOSSIP_N) if u != v])
            contacts.append((v, w, "push"))
            new.add(w)
        if pull:
            for v in range(GOSSIP_N):
                if v not in inf:
                    w = rnd.choice([u for u in range(GOSSIP_N) if u != v])
                    contacts.append((v, w, "pull"))
                    if w in inf:
                        new.add(v)
        inf = new
        rounds.append((contacts, set(inf)))
    return rounds


PUSH = gossip(0)
PUSHPULL = gossip(0, pull=True)
assert [len(i) for _, i in PUSH] == [2, 4, 7, 10, 13, 14, 16]
assert sum(len(c) for c, _ in PUSH) == 51
assert [len(i) for _, i in PUSHPULL] == [3, 6, 12, 16]
assert sum(len(c) for c, _ in PUSHPULL) == 64
PUSH_MEAN = statistics.mean(len(gossip(s)) for s in range(2000))
RULE = math.log2(GOSSIP_N) + math.log(GOSSIP_N)
assert round(PUSH_MEAN, 1) == 7.4 and round(RULE, 1) == 6.8

# ---------- Sharding ----------
SERVERS = ["S1", "S2", "S3"]
KEYS = list(range(101, 113))
NEW_KEYS = list(range(113, 117))
QUERY = list(range(103, 107))


def by_range(k):
    return "S1" if k <= 104 else "S2" if k <= 108 else "S3"


def by_hash(k):
    """A fixed hash with an even 4/4/4 split of 101..112 (salt picked once, see the plan)"""
    return SERVERS[int(hashlib.sha1(f"18:{k}".encode()).hexdigest(), 16) % 3]


assert {s: [k for k in KEYS if by_hash(k) == s] for s in SERVERS} == {
    "S1": [103, 107, 109, 111], "S2": [102, 105, 110, 112], "S3": [101, 104, 106, 108]}
assert sorted({by_range(k) for k in QUERY}) == ["S1", "S2"]
assert sorted({by_hash(k) for k in QUERY}) == SERVERS
assert [by_range(k) for k in NEW_KEYS] == ["S3"] * 4
assert [by_hash(k) for k in NEW_KEYS] == ["S3", "S2", "S1", "S3"]


# =====================================================================
# Scene 1: CAP with a partition, then PACELC
# =====================================================================

class CapPartition(GraphScene):
    """Three replicas; a partition cuts S3 off: answer with an error (CP) or an old value (AP)"""
    msg_time = 1.2
    msg_size = 19

    def script(self):
        self.title_mob = self.title("CAP: what a replica does when it is cut off")
        self.setup_graph()
        pos = {"S1": (-2.9, -1.3), "S2": (0.0, 1.9), "S3": (2.9, -1.3)}
        for s, p in pos.items():
            self.node(s, p, r=0.55, size=26)
        self.box("Writer", (-5.7, -1.3), color=WRITE, size=22, height=0.6)
        self.box("Reader 1", (-3.6, 1.9), color=READ, size=22, height=0.6)
        self.box("Reader 2", (5.7, -1.3), color=READ, size=22, height=0.6)
        self.links_mob = VGroup(*[DashedLine(*self.path(self.nodes[a], self.nodes[b]), color=GREY_D,
                                             dash_length=0.12) for a, b in (("S1", "S2"), ("S1", "S3"), ("S2", "S3"))])
        self.x = {s: 7 for s in pos}
        self.val = {s: self.val_label(s) for s in pos}
        self.got = {"Reader 1": None, "Reader 2": None}
        self.got_lbl = {}

        self.caption("A replicated data store: three replicas, all holding x = 7", 3.5)
        self.play(*[FadeIn(self.nodes[s]) for s in pos], Create(self.links_mob),
                  *[FadeIn(v) for v in self.val.values()])
        self.caption("A writer uses S1; two readers ask S2 and S3", 3)
        self.play(*[FadeIn(self.nodes[c]) for c in ("Writer", "Reader 1", "Reader 2")])
        self.finish_caption()

        # --- 1. no fault
        self.caption("No fault: the write reaches S1, and S1 forwards it to the other replicas", 4.5)
        self.write(42)
        self.run()
        self.finish_caption()
        self.caption("Both readers get 42: available and consistent", 3)
        self.read("Reader 1", "S2")
        self.read("Reader 2", "S3")
        self.run()
        assert self.got == {"Reader 1": 42, "Reader 2": 42}
        self.finish_caption()
        self.clear_got()

        # --- 2. partition
        self.caption("Now the network fails: S3 is cut off from S1 and S2. A partition", 4)
        cut = self.zigzag((1.25, -2.55), (2.6, 1.45))
        self.play(Create(cut), run_time=1.0)
        self.partition(["S1", "S2"], ["S3"])
        self.finish_caption()
        self.caption("The writer sets x = 99. S2 gets it, the copy for S3 is lost", 4)
        self.write(99)
        self.run()
        assert self.x == {"S1": 99, "S2": 99, "S3": 42}
        self.finish_caption()
        self.caption("Reader 2 asks S3. S3 cannot know whether 42 is still current", 4)
        self.read("Reader 2", "S3", mode="CP")
        self.run()
        self.finish_caption()
        self.caption("Option 1: S3 refuses to answer. Consistent, but not available: CP", 4)
        cp = self.label("CP: consistent, not available", 21, color=BAD).next_to([3.25, 1.0, 0], RIGHT, 0)
        self.play(FadeIn(cp))
        self.finish_caption()
        self.clear_got()
        self.caption("Option 2: S3 answers with what it has, 42. Available, but not consistent: AP", 4.5)
        self.read("Reader 2", "S3")
        self.read("Reader 1", "S2")
        self.run()
        assert self.got == {"Reader 1": 99, "Reader 2": 42}
        ap = self.label("AP: available, not consistent", 21, color=WRITE).next_to(cp, DOWN, 0.15, aligned_edge=LEFT)
        self.play(FadeIn(ap))
        self.finish_caption()
        self.caption("Reader 1 sees 99, reader 2 sees 42. With a partition, one of C and A has to go", 4.5)
        self.finish_caption()
        self.clear_got()

        # --- 3. heal
        self.caption("The partition heals. S1 sends S3 the update it missed", 3.5)
        self.play(FadeOut(cut), FadeOut(cp), FadeOut(ap))
        self.partition()
        self.send(WRITE, "x = 99", "S1", "S3", on_arrive=lambda fl: self.store("S3", 99))
        self.run()
        assert self.x == {s: 99 for s in self.x}
        self.finish_caption()

        # --- 4. PACELC
        self.caption("Even without a partition there is a trade-off. The writer sets x = 5", 4)
        self.write(5, slow={"S3": 2.6})
        self.run(until=self.sim_time + 1.6)
        self.finish_caption()
        self.caption("Reader 2 asks S3 while the update is still on its way", 3.5)
        self.read("Reader 2", "S3", mode="hold")
        self.run(after=lambda ev: ev.flight.dst == "S3" and ev.flight.payload == "read")
        self.finish_caption()
        opts = VGroup(self.label("answer 99 now: low latency", 21, color=WRITE),
                      self.label("wait for the update: consistent", 21, color=GOOD)).arrange(DOWN, aligned_edge=LEFT, buff=0.12)
        opts.move_to([4.4, 0.9, 0])
        self.caption("S3 can answer 99 at once, or wait for the update and answer 5", 4)
        self.play(FadeIn(opts))
        self.finish_caption()
        self.caption("It waits: the answer is consistent, but it comes later", 3.5)
        self.run()
        assert self.got["Reader 2"] == 5 and self.x == {s: 5 for s in self.x}
        self.finish_caption()
        self.caption("PACELC: if Partition, then A or C; Else, Latency or Consistency", 4)
        self.play(FadeOut(opts))
        self.finish_caption()
        self.wait(0.5)

    # ---------- helpers ----------
    def val_label(self, s, color=GREY_A):
        return self.label(f"x = {self.x[s]}", 22, color=color).next_to(self.nodes[s], DOWN, 0.12)

    def store(self, s, v):
        self.x[s] = v
        new = self.val_label(s, color=WRITE)
        self.play_in_sim(Transform(self.val[s], new), Indicate(self.nodes[s][0], color=WRITE), duration=0.5)

    def write(self, v, slow=None):
        slow = slow or {}

        def at_s1(fl):
            self.store("S1", v)
            for s in ("S2", "S3"):
                self.send(WRITE, f"x = {v}", "S1", s, after=0.15, delay=slow.get(s),
                          on_arrive=lambda fl, s=s: self.store(s, v))
        self.send(WRITE, f"x = {v}", "Writer", "S1", on_arrive=at_s1)

    def read(self, reader, s, mode=None):
        def at_replica(fl):
            if mode == "CP":
                self.send(BAD, "error: try later", s, reader, after=0.15,
                          on_arrive=lambda fl: self.answer(reader, "error", BAD))
            elif mode == "hold":
                self.waiting = (reader, s)
            else:
                v = self.x[s]
                self.send(READ, f"x = {v}", s, reader, after=0.15,
                          on_arrive=lambda fl: self.answer(reader, v, READ))
        self.waiting = None
        self.send(READ, "read x", reader, s, payload="read", on_arrive=at_replica)

        if mode == "hold":
            old_store = self.store

            def store_then_answer(srv, v):
                old_store(srv, v)
                if self.waiting and self.waiting[1] == srv:
                    r, _ = self.waiting
                    self.waiting = None
                    self.store = old_store
                    self.send(READ, f"x = {v}", srv, r, after=0.15,
                              on_arrive=lambda fl: self.answer(r, v, READ))
            self.store = store_then_answer

    def answer(self, reader, v, color):
        self.got[reader] = v
        txt = "got an error" if v == "error" else f"got {v}"
        lbl = self.label(txt, 21, color=color).next_to(self.nodes[reader], DOWN, 0.15)
        old = self.got_lbl.get(reader)
        if old is not None:
            self.play_in_sim(Transform(old, lbl), duration=0.3)
        else:
            self.got_lbl[reader] = lbl
            self.play_in_sim(FadeIn(lbl), duration=0.3)

    def clear_got(self):
        if self.got_lbl:
            self.play(*[FadeOut(l) for l in self.got_lbl.values()], run_time=0.4)
        self.got_lbl = {}
        self.got = {r: None for r in self.got}

    def zigzag(self, a, b, n=14, amp=0.13):
        a, b = np.array([*a, 0.0]), np.array([*b, 0.0])
        d = b - a
        perp = np.array([-d[1], d[0], 0.0]) / np.linalg.norm(d)
        pts = [a + d * k / n + perp * (amp if k % 2 else -amp) * (0 < k < n) for k in range(n + 1)]
        return VMobject(color=BAD, stroke_width=4).set_points_as_corners(pts)


# =====================================================================
# Scene 2: rumour spreading (push, then push-pull)
# =====================================================================

class RumourSpreading(GraphScene):
    """16 sites gossip an update; informed sites per round plotted as an S-curve"""
    msg_time = 0.9
    node_radius = 0.33

    def script(self):
        self.title_mob = self.title("Spreading an update like a rumour")
        self.setup_graph()
        center, rad = np.array([-3.6, 0.3, 0]), 2.6
        for k in range(GOSSIP_N):
            a = PI / 2 - TAU * k / GOSSIP_N
            self.node(str(k), center + rad * np.array([math.cos(a), math.sin(a), 0]), size=17)
        self.axes = Axes(x_range=[0, 8, 1], y_range=[0, 16, 4], x_length=5.6, y_length=3.6, tips=False,
                         axis_config=dict(color=GREY_B, stroke_width=2, include_numbers=False)).move_to([3.7, 0.15, 0])
        xl = VGroup(*[self.label(str(i), 17, color=GREY_B).next_to(self.axes.c2p(i, 0), DOWN, 0.1) for i in range(0, 9)])
        yl = VGroup(*[self.label(str(i), 17, color=GREY_B).next_to(self.axes.c2p(0, i), LEFT, 0.1) for i in (0, 4, 8, 12, 16)])
        xt = self.label("round", 19, color=GREY_B).next_to(self.axes, DOWN, 0.45)
        yt = self.label("informed sites", 19, color=GREY_B).rotate(PI / 2).next_to(self.axes, LEFT, 0.55)
        self.stats = self.label(" ", 20).move_to([3.7, 2.6, 0])

        self.caption("16 storage sites. Site 0 has a new update; the others still have the old value", 4.5)
        self.play(*[FadeIn(n) for n in self.nodes.values()])
        self.mark("0", True)
        self.play(Indicate(self.nodes["0"][0], color=WRITE))
        self.finish_caption()
        self.caption("No coordinator: each site that knows the update tells one random other site per round", 5)
        self.play(Create(self.axes), FadeIn(xl), FadeIn(yl), FadeIn(xt), FadeIn(yt))
        self.finish_caption()

        texts = {
            0: "Round 1: site 0 tells one site. Now two sites know",
            1: "Every informed site pushes: the number of informed sites roughly doubles",
            3: "Grey: contacts with sites that already know. They grow as the rumour spreads",
            5: "The last uninformed sites are hard to find by chance",
            6: "After 7 rounds all 16 sites have the update: 51 contacts in total",
        }
        self.play_run(PUSH, WRITE, texts)
        self.play(FadeIn(self.label("push", 19, color=WRITE).next_to(self.axes.c2p(7, 16), RIGHT, 0.15)))
        self.caption(f"Over 2000 runs this takes {PUSH_MEAN:.1f} rounds on average; about log2 N + ln N", 4.5)
        self.finish_caption()

        # --- push-pull
        self.caption("Push-pull: in addition, every uninformed site asks one random site per round", 4.5)
        self.play(*[n[0].animate.set_stroke(GREY_B).set_fill(HPIBLACK) for n in self.nodes.values()],
                  FadeOut(self.stats))
        self.mark("0", True)
        self.finish_caption()
        texts = {
            0: "Blue: an uninformed site asks; if the site it asks knows the update, it learns it too",
            2: "Late in the run, the many asking sites find the few left quickly",
            3: "All 16 informed after 4 rounds instead of 7, for 64 contacts instead of 51",
        }
        self.play_run(PUSHPULL, READ, texts, pull=True)
        self.play(FadeIn(self.label("push-pull", 19, color=READ).next_to(self.axes.c2p(4, 16), LEFT, 0.2)))
        self.caption("Either way, every site ends with the same value: eventual consistency, in O(log N) rounds", 5)
        self.finish_caption()
        self.wait(0.5)

    def mark(self, k, on):
        c = self.nodes[k][0]
        if on:
            c.set_stroke(WRITE).set_fill(WRITE, opacity=0.35)

    def play_run(self, rounds, color, texts, pull=False):
        informed = {0}
        dots = [Dot(self.axes.c2p(0, 1), color=color, radius=0.06)]
        self.play(FadeIn(dots[0]), run_time=0.3)
        total = 0
        curve = VGroup()
        for r, (contacts, after) in enumerate(rounds):
            if r in texts:
                self.caption(texts[r], max(3.5, len(texts[r]) / 15))
            useless = 0
            for src, dst, kind in contacts:
                if kind == "push":
                    hit = dst not in informed
                    useless += not hit
                    msg = Dot(radius=0.09, color=WRITE if hit else GREY_C)
                    self.post(msg, str(src), str(dst),
                              on_arrive=lambda fl, d=dst, h=hit: self.got_it(d, h))
                else:
                    hit = dst in informed
                    useless += not hit
                    msg = Dot(radius=0.09, color=READ if hit else GREY_C)
                    self.post(msg, str(src), str(dst),
                              on_arrive=lambda fl, s=src, h=hit: self.got_it(s, h))
            total += len(contacts)
            self.run()
            informed = set(after)
            d = Dot(self.axes.c2p(r + 1, len(informed)), color=color, radius=0.06)
            ln = Line(dots[-1].get_center(), d.get_center(), color=color, stroke_width=3)
            dots.append(d)
            curve.add(ln)
            stats = self.label(f"round {r + 1}: {len(informed)} informed, {total} contacts, {useless} wasted", 20)
            stats.move_to([3.7, 2.6, 0])
            self.play(Create(ln), FadeIn(d), Transform(self.stats, stats), run_time=0.5)
            assert all(self.nodes[str(k)][0].get_fill_opacity() > 0.1 for k in informed)
            if r in texts:
                self.finish_caption()
        assert informed == set(range(GOSSIP_N))
        return curve

    def got_it(self, k, hit):
        if hit:
            c = self.nodes[str(k)][0]
            self.play_in_sim(c.animate.set_stroke(WRITE).set_fill(WRITE, opacity=0.35), duration=0.3)


# =====================================================================
# Scene 3: sharding by key range and by hash
# =====================================================================

class ShardingStrategies(GraphScene):
    """Order ids on three servers: by range (range queries cheap, new ids hot) and by hash"""
    msg_time = 1.0
    CELL_W, CELL_H, STEP = 1.3, 0.44, 0.5
    SX = {"S1": -1.9, "S2": 1.6, "S3": 5.1}
    msg_size = 19

    def script(self):
        self.title_mob = self.title("Sharding: which server holds which key?")
        self.setup_graph()
        for s, x in self.SX.items():
            self.box(s, (x, 2.35), width=1.7, height=0.6, size=24)
        self.box("App", (-5.6, 0.3), text="client", color=READ, size=22, height=0.6)

        # --- replication vs sharding
        self.caption("So far, replication: every server holds a copy of all data", 3.5)
        rep = {s: self.label("all 12 orders", 21, color=GREY_A).next_to(self.nodes[s], DOWN, 0.25) for s in SERVERS}
        self.play(*[FadeIn(self.nodes[s]) for s in SERVERS], *[FadeIn(l) for l in rep.values()])
        self.finish_caption()
        self.caption("Sharding: each server holds a different part. More data and more load than one server can take", 5)
        self.play(*[FadeOut(l) for l in rep.values()])
        self.finish_caption()

        # --- key ranges
        self.cells = {k: self.cell(k) for k in KEYS}
        self.stack = {s: [] for s in SERVERS}
        self.caption("Strategy 1, key ranges: S1 holds orders 101 to 104, S2 105 to 108, S3 109 to 112", 5)
        for k in KEYS:
            self.put(k, by_range(k))
        self.play(*[FadeIn(self.cells[k]) for k in KEYS])
        self.finish_caption()
        self.caption("A range query, orders 103 to 106, needs only the servers that hold that range: S1 and S2", 5)
        self.play(FadeIn(self.nodes["App"]))
        asked = self.range_query(by_range)
        assert asked == ["S1", "S2"]
        self.finish_caption()
        self.caption("But new orders get ever higher ids: all of them land on S3", 4)
        self.new_orders(by_range)
        assert self.stack["S3"][-4:] == NEW_KEYS
        hot = self.label("hot spot", 22, color=BAD).next_to(self.cells[NEW_KEYS[-1]], DOWN, 0.15)
        self.play(Indicate(self.nodes["S3"][0], color=BAD), FadeIn(hot))
        self.finish_caption()
        self.caption("S3 takes every new write, S1 and S2 sit idle", 3.5)
        self.finish_caption()

        # --- hash
        self.caption("Strategy 2, hash of the key: a hash function picks the server, for example with consistent hashing", 5.5)
        self.play(FadeOut(hot), *[FadeOut(self.cells[k]) for k in NEW_KEYS])
        for k in NEW_KEYS:
            del self.cells[k]
        self.stack = {s: [] for s in SERVERS}
        moves = [self.cells[k].animate.move_to(self.put(k, by_hash(k))) for k in KEYS]
        self.play(*moves, run_time=1.5)
        self.finish_caption()
        self.caption("Neighbouring ids end up on different servers, four orders each", 3.5)
        self.finish_caption()
        self.caption("The same range query now has to ask all three servers", 3.5)
        asked = self.range_query(by_hash)
        assert asked == SERVERS
        self.finish_caption()
        self.caption("New orders spread over the servers: no hot spot", 3.5)
        self.cells.update({k: self.cell(k) for k in NEW_KEYS})
        self.new_orders(by_hash)
        self.finish_caption()
        self.caption("Ranges: cheap range queries, risk of hot spots. Hash: even load, range queries go to all", 5)
        self.finish_caption()
        self.caption("Strategy 3, locality: keep data on the server close to where it comes from", 4)
        self.finish_caption()
        self.wait(0.5)

    def cell(self, k):
        r = Rectangle(width=self.CELL_W, height=self.CELL_H, color=GREY_B, stroke_width=2,
                      fill_color=HPIBLACK, fill_opacity=1)
        return VGroup(r, self.label(str(k), 21, color=WHITE).move_to(r))

    def put(self, k, s):
        """Next free slot of server s for key k; returns its position"""
        i = len(self.stack[s])
        self.stack[s].append(k)
        p = np.array([self.SX[s], 1.6 - i * self.STEP, 0])
        if k in self.cells and not self.cells[k] in self.mobjects:
            self.cells[k].move_to(p)
        return p

    def range_query(self, where):
        targets = sorted({where(k) for k in QUERY})
        for s in targets:
            self.send(READ, "read 103-106", "App", s, after=0.0,
                      on_arrive=lambda fl, s=s: self.answer(s, where))
        self.run()
        return targets

    def answer(self, s, where):
        ks = [k for k in QUERY if where(k) == s]
        self.play_in_sim(*[Indicate(self.cells[k][0], color=READ) for k in ks], duration=0.6)
        self.send(READ, ", ".join(map(str, ks)), s, "App", after=0.4)

    def new_orders(self, where):
        for k in NEW_KEYS:
            if k not in self.cells:
                self.cells[k] = self.cell(k)
            c = self.cells[k]
            p = self.put(k, where(k))
            c[0].set_stroke(WRITE, width=3)
            c.move_to(self.nodes["App"].get_center() + DOWN * 0.7)
            self.play(FadeIn(c, run_time=0.25))
            self.play(c.animate.move_to(p), run_time=0.7)
