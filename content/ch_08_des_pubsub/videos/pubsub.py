"""Publish/subscribe and event routing videos for ch_08: decoupling (two versions, without and
with the time-decoupling step), central server vs. flooding, topic-to-server mapping with
duplicate notifications, CBCB routing (subscriptions) and CBCB forwarding (publications).

Scene plan: pubsub_scenes.org (scenes 1, 3, 3b, 4a, 4b). Servers are circles, clients small
boxes; subscriptions blue, publications orange, notifications green. Who gets notified, which
links a message takes and every message count come from the small models below and are
asserted.

Render (480p while scenes change; -qh only for the final version):
    manim -ql pubsub.py PubSubDecoupling ServerGroupRouting RendezvousDuplicates CbcbSubscribe CbcbForward
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/pubsub/480p15
"""
from manim import *

import math
from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent.parent.parent / "templates" / "videos"))
from dsscene import *

SUB = HPIBLUE
PUB = HPIORANGE
NOTE = HPIGREEN
BAD = HPIRED
INF = math.inf


# =====================================================================
# Building blocks: servers, clients, links on a free layout
# =====================================================================

class GraphScene(MessageScene):
    """Servers (circles) and clients (boxes) at given positions; messages along straight lines"""
    font_size = 20
    node_radius = 0.42
    msg_time = 1.1
    msg_size = 15

    def setup_graph(self):
        self.nodes, self.node_info, self.links = {}, {}, {}

    def server(self, name, pos, r=None, info=" "):
        r = self.node_radius if r is None else r
        pos = np.array([pos[0], pos[1], 0.0])
        circle = Circle(r, color=GREY_B, stroke_width=4, fill_color=HPIBLACK, fill_opacity=1).move_to(pos)
        node = VGroup(circle, self.label(name, 44 * r, color=WHITE).move_to(circle))
        node.rad = r
        self.nodes[name] = node
        self.node_info[name] = self.label(info, 15, color=GREY_B).next_to(circle, DOWN, 0.08)
        return VGroup(node, self.node_info[name])

    def client(self, name, pos, color=GREY_B):
        text = self.label(name, 19, color=WHITE)
        pos = np.array([pos[0], pos[1], 0.0])
        box = RoundedRectangle(corner_radius=0.08, width=max(0.6, text.width + 0.28), height=0.5,
                               color=color, stroke_width=3, fill_color=HPIBLACK, fill_opacity=1).move_to(pos)
        node = VGroup(box, text.move_to(box))
        node.rad = 0.28
        self.nodes[name] = node
        return node

    def link(self, a, b, color=GREY_D, width=2):
        pa, pb = self.path(self.nodes[a], self.nodes[b])
        ln = Line(pa, pb, color=color, stroke_width=width)
        self.links[frozenset((a, b))] = ln
        return ln

    def path(self, src, dst):
        a, b = src.get_center(), dst.get_center()
        d = (b - a) / np.linalg.norm(b - a)
        return a + d * getattr(src, "rad", self.node_radius), b - d * getattr(dst, "rad", self.node_radius)

    def send(self, kind, text, src, dst, on_arrive=None, after=0.0, payload=None):
        color = {"sub": SUB, "pub": PUB, "note": NOTE}[kind]
        return self.post(self.message([text], color), src, dst, kind=kind, on_arrive=on_arrive,
                         after=after, payload=payload)

    def flash(self, name, color):
        """Animation: a node's outline lights up briefly"""
        return Indicate(self.nodes[name][0], color=color, scale_factor=1.15)

    def reset_graph(self):
        """Everything off the screen except the title (between parts of a scene)"""
        for sa in list(self.sim_anims):
            self._finish_sim_anim(sa)
        keep = [self.title_mob]
        self.play(*[FadeOut(m) for m in self.mobjects if m not in keep], run_time=0.6)
        self.flights, self.fades = [], []
        self.setup_graph()


def table(scene, rows, size=16, color=GREY_A):
    """Left-aligned lines of text"""
    return VGroup(*[scene.label(r, size, color=color) for r in rows]).arrange(DOWN, aligned_edge=LEFT, buff=0.12)


# =====================================================================
# Scene 1: decoupling (two versions: without / with decoupling in time)
# =====================================================================

class Broker:
    """One matching server: subscriptions (client -> topic), clients online, held notifications"""

    def __init__(self):
        self.subs, self.online, self.held = {}, set(), {}

    def subscribe(self, c, topic):
        self.subs[c] = topic
        self.online.add(c)

    def publish(self, topic):
        """Returns (notified now, held for offline subscribers)"""
        hit = [c for c, t in self.subs.items() if t == topic]
        now = [c for c in hit if c in self.online]
        later = [c for c in hit if c not in self.online]
        for c in later:
            self.held.setdefault(c, []).append(topic)
        return now, later


def decoupling_model(with_time):
    b = Broker()
    b.subscribe("c1", "HPI")
    b.subscribe("c2", "SAP")
    out = [b.publish("HPI")]
    if with_time:
        b.online.discard("c2")
        out.append(b.publish("SAP"))
        b.online.add("c2")
    b.subscribe("c3", "HPI")
    out.append(b.publish("HPI"))
    return out


class PubSubDecoupling(GraphScene):
    """Publisher, matching server, subscribers; late subscriber (no memory)"""
    with_time = False

    def script(self):
        model = decoupling_model(self.with_time)
        assert model[0] == (["c1"], [])
        assert model[-1] == (["c1", "c3"], [])
        if self.with_time:
            assert model[1] == ([], ["c2"])
        self.title_mob = self.title("Publish/subscribe: decoupling")
        self.setup_graph()
        P = self.client("P", [-6.0, 0.3], color=PUB)
        M = self.server("M", [-2.4, 0.3], r=0.6, info="matching server")
        cs = {c: self.client(c, [1.2, y], color=SUB) for c, y in (("c1", 2.3), ("c2", 0.3), ("c3", -1.7))}
        lines = VGroup(*[self.link(a, b) for a, b in (("P", "M"), ("M", "c1"), ("M", "c2"), ("M", "c3"))])
        self.panel_title = self.label("Subscriptions at M", 21, color=GREY_A).move_to([4.6, 2.5, 0])
        self.rows = {}
        self.caption("Publisher P, matching server M, subscribers c1 and c2", 3.5)
        self.play(FadeIn(P), FadeIn(M), FadeIn(cs["c1"]), FadeIn(cs["c2"]),
                  *[Create(lines[k]) for k in (0, 1, 2)], FadeIn(self.panel_title))

        # subscriptions
        self.caption("Subscribers tell M what they want to hear about: c1 HPI, c2 SAP", 4.5)
        self.send("sub", "subscribe HPI", "c1", "M", on_arrive=lambda fl: self.add_row("c1", "HPI"))
        self.send("sub", "subscribe SAP", "c2", "M", after=0.5, on_arrive=lambda fl: self.add_row("c2", "SAP"))
        self.run()
        self.finish_caption()

        # first publication
        self.caption("P publishes a quote for HPI. It sends it to M, the only address P knows", 4.5)
        self.send("pub", "HPI 112", "P", "M", on_arrive=lambda fl: self.match("HPI 112", ["c1"]))
        self.run()
        self.caption("P does not know who is interested, c1 does not know who published: decoupling in identity", 5.5)
        self.caption("Where M runs and how it matches is hidden from both: decoupling in space", 4.5)
        self.finish_caption()

        if self.with_time:
            self.time_part()

        # late subscriber
        self.play(FadeIn(cs["c3"]), Create(lines[3]))
        self.caption("c3 subscribes to HPI now, after HPI 112 was published", 4)
        self.send("sub", "subscribe HPI", "c3", "M", on_arrive=lambda fl: self.add_row("c3", "HPI"))
        self.run()
        miss = self.label("missed: HPI 112", 19, color=BAD).next_to(cs["c3"], RIGHT, 0.3)
        self.caption("No memory: M has not kept HPI 112, so c3 never gets it", 4)
        self.play(FadeIn(miss))
        self.finish_caption()
        self.caption("The next HPI quote reaches c1 and c3: a subscription catches what is published after it", 5.5)
        self.send("pub", "HPI 115", "P", "M", on_arrive=lambda fl: self.match("HPI 115", ["c1", "c3"], pause=False))
        self.run()
        self.finish_caption()
        if self.with_time:
            self.caption("Held for a subscription that already exists: yes. Kept for later subscribers: no", 5)
        self.caption("Systems that do keep publications: message queuing, the next chapter", 4)
        self.finish_caption()
        self.wait(0.5)

    def add_row(self, c, topic):
        row = self.label(f"{c}: {topic}", 21, color=SUB)
        row.next_to(self.panel_title, DOWN, 0.3 + 0.48 * len(self.rows)).align_to(self.panel_title, LEFT)
        self.rows[c] = row
        self.play_in_sim(FadeIn(row, shift=LEFT * 0.2), duration=0.4)

    def match(self, text, targets, pause=True, held=()):
        rows = [self.rows[c] for c in targets + list(held)]
        if pause:
            self.play(*[Indicate(r, color=NOTE) for r in rows], run_time=0.8)
        else:
            self.play_in_sim(*[Indicate(r, color=NOTE) for r in rows], duration=0.6)
        for c in targets:
            self.send("note", text, "M", c, after=0.1)

    def time_part(self):
        c2 = self.nodes["c2"]
        off = self.label("offline", 19, color=BAD).next_to(c2, RIGHT, 0.25)
        self.caption("c2 goes offline", 2.5)
        self.play(c2.animate.set_opacity(0.35), FadeIn(off))
        held_title = self.label("Held by M", 21, color=GREY_A).move_to([4.6, -0.9, 0]).align_to(self.panel_title, LEFT)
        self.caption("P publishes SAP 87 anyway. P and c2 need not be active at the same time: decoupling in time", 6)
        self.send("pub", "SAP 87", "P", "M", on_arrive=lambda fl: self.hold(held_title))
        self.run()
        self.finish_caption()
        self.caption("c2 is back online: M delivers SAP 87", 3.5)
        self.play(c2.animate.set_opacity(1), FadeOut(off))
        self.send("note", "SAP 87", "M", "c2",
                  on_arrive=lambda fl: self.play_in_sim(FadeOut(self.held_row), FadeOut(held_title), duration=0.4))
        self.run()
        self.caption("Not memory of the past: c2's subscription existed before SAP 87 was published", 5)
        self.finish_caption()

    def hold(self, held_title):
        self.play(Indicate(self.rows["c2"], color=HPIYELLOW), FadeIn(held_title), run_time=0.8)
        self.held_row = self.label("SAP 87 for c2", 21, color=PUB).next_to(held_title, DOWN, 0.25).align_to(held_title, LEFT)
        self.play(FadeIn(self.held_row, shift=LEFT * 0.2), run_time=0.5)


class PubSubDecouplingTime(PubSubDecoupling):
    """The same, plus the time-decoupling step (c2 offline, notification held).
    Dropped after review (2026-12-11): PubSubDecoupling is the one in use."""
    with_time = True


# =====================================================================
# Scene 3: central server, then flooding over four servers
# =====================================================================

SQUARE = {"S1": (-4.7, 1.55), "S2": (-1.7, 1.55), "S3": (-1.7, -1.25), "S4": (-4.7, -1.25)}
SQ_CENTER = np.array([-3.2, 0.15, 0])
FLOOD_SUBS = {"S1": [("a", "HPI"), ("b", "SAP")], "S2": [("c", "HPI"), ("d", "news")],
              "S3": [("e", "SAP"), ("f", "HPI")], "S4": [("g", "news"), ("h", "HPI")]}
HOME = {c: s for s, cl in FLOOD_SUBS.items() for c, _ in cl}
TOPIC = {c: t for cl in FLOOD_SUBS.values() for c, t in cl}


def flood_costs(n_servers, n_subs, n_pubs):
    """Server-to-server messages: (flood subscriptions, flood publications)"""
    return n_subs * (n_servers - 1), n_pubs * (n_servers - 1)


def flood_notify(mode, origin, topic):
    """Who notifies whom for a publication arriving at origin: list of (server, client)"""
    hit = [c for c, t in TOPIC.items() if t == topic]
    if mode == "subs":          # every server knows all subscriptions: origin notifies all
        return [(origin, c) for c in hit]
    return [(HOME[c], c) for c in hit]      # every server got the publication, notifies its own


def outward(server):
    out = np.array([*SQUARE[server], 0]) - SQ_CENTER
    return out / np.linalg.norm(out)


def client_spots(server, k, n, dist=1.3, spread=56):
    """Position of the k-th of n clients of a server, pointing away from the square's centre"""
    p = np.array([*SQUARE[server], 0])
    out = outward(server)
    base = math.atan2(out[1], out[0])
    a = base + math.radians(spread * (k - (n - 1) / 2))
    return p + dist * np.array([math.cos(a), math.sin(a), 0])


class SquareScene(GraphScene):
    def make_square(self, clients=True, links=True):
        self.setup_graph()
        g = VGroup()
        for s, pos in SQUARE.items():
            g.add(self.server(s, [*pos, 0]))
        names = list(SQUARE)
        if links:           # every server reaches every other one
            for i, a in enumerate(names):
                for b in names[i + 1:]:
                    g.add(self.link(a, b))
        if clients:
            for s, cl in FLOOD_SUBS.items():
                for k, (c, t) in enumerate(cl):
                    node = self.client(c, client_spots(s, k, len(cl)), color=SUB)
                    side = RIGHT if node.get_center()[0] > SQUARE[s][0] else LEFT
                    tag = self.label(t, 16, color=SUB).next_to(node, side, 0.1)
                    g.add(node, tag, self.link(s, c))
        return g


class ServerGroupRouting(SquareScene):
    """Central matching server; then flooding subscriptions vs. flooding publications"""

    def script(self):
        n_subs = sum(len(v) for v in FLOOD_SUBS.values())
        assert n_subs == 8
        assert flood_costs(4, 8, 6) == (24, 18)
        assert flood_costs(4, 8, 100) == (24, 300)
        assert sorted(c for _, c in flood_notify("subs", "S1", "HPI")) == ["a", "c", "f", "h"]
        self.title_mob = self.title("Several matching servers: flooding")
        self.central_part()
        self.reset_graph()
        self.flood_part()

    def central_part(self):
        self.setup_graph()
        M = self.server("M", [-3.0, 0.1], r=0.6)
        names = ["P1", "P2", "s1", "s2", "s3", "s4"]
        g = VGroup(M)
        for k, c in enumerate(names):
            a = math.radians(90 + 60 * k)
            node = self.client(c, [-3.0 + 2.4 * math.cos(a), 0.1 + 2.4 * math.sin(a), 0],
                               color=PUB if c.startswith("P") else SUB)
            g.add(node, self.link("M", c))
        count = self.label("messages through M: 0", 21, color=GREY_A).move_to([3.4, 1.5, 0])
        self.caption("One matching server M: every subscription and every publication goes through it", 5)
        self.play(FadeIn(g), FadeIn(count))
        self.n_m = 0

        def through(fl):
            self.n_m += 1
            self.play_in_sim(Transform(count, self.label(f"messages through M: {self.n_m}", 21, color=GREY_A)
                                       .move_to(count)), duration=0.2)

        for k, c in enumerate(["s1", "s2", "s3", "s4"]):
            self.send("sub", "sub", c, "M", after=0.25 * k, on_arrive=through)
        self.run()
        for k in range(3):
            for p in ("P1", "P2"):
                self.send("pub", "pub", p, "M", after=0.35 * k + (0.15 if p == "P2" else 0), on_arrive=through)
        self.run()
        self.finish_caption()
        self.caption("Simple, and it decouples. But all load lands on M, and if M fails, nothing works", 5.5)
        node = self.nodes["M"]
        self.play(node.animate.set_opacity(0.35), Create(Cross(node[0], stroke_color=BAD, stroke_width=6).scale(0.75)))
        self.finish_caption()

    def flood_part(self):
        g = self.make_square()
        P = self.client("P", [-3.2, 2.95], color=PUB)
        lp = self.link("P", "S1")
        self.caption("Four servers, each with two local subscribers; next to each, the topic it wants", 5)
        self.play(FadeIn(g), FadeIn(P), Create(lp))
        self.finish_caption()
        # table: rows = cost items, columns = the two options
        cells = [["", "flood subs", "flood pubs"],
                 ["8 subscriptions", "24", "0"],
                 ["each publication", "0", "3"],
                 ["6 publications", "24", "18"],
                 ["100 publications", "24", "300"]]
        assert flood_costs(4, 8, 1) == (24, 3)
        grid = VGroup(*[self.label(t, 19, color=GREY_A if j == 0 or i == 0 else WHITE)
                        for i, row in enumerate(cells) for j, t in enumerate(row)])
        grid.arrange_in_grid(rows=5, cols=3, col_alignments="lrr", buff=(0.45, 0.3)).move_to([3.9, 0.4, 0])
        cell = lambda i, j: grid[3 * i + j]
        self.cnt = 0
        cnt = self.label("server messages: 0", 21, color=GREY_A).move_to([3.9, 2.9, 0])
        self.count_mob = cnt
        # --- flood subscriptions
        self.caption("Option 1: flood subscriptions. Each one goes to its server and from there to all others", 5.5)
        self.play(FadeIn(cnt))
        order = [c for s in SQUARE for c, _ in FLOOD_SUBS[s]]
        for k, c in enumerate(order):
            self.send("sub", TOPIC[c], c, HOME[c], after=(0 if k == 0 else 2.2 + 0.35 * k),
                      on_arrive=lambda fl: self.flood_sub(fl))
        self.run()
        self.finish_caption()
        assert self.cnt == 24
        self.caption("8 subscriptions × 3 other servers = 24 server messages. Now every server knows all 8", 5.5)
        self.play(*[self.info_text(s, "knows 8 subs", GREY_B) for s in SQUARE],
                  FadeIn(cell(0, 0)), FadeIn(cell(0, 1)), FadeIn(cell(1, 0)), FadeIn(cell(1, 1)))
        self.finish_caption()
        self.caption("A publication now goes to one server only. S1 matches it and notifies all HPI subscribers", 5.5)
        self.send("pub", "HPI 112", "P", "S1", on_arrive=lambda fl: self.notify_from(flood_notify("subs", "S1", "HPI")))
        self.run()
        self.play(FadeIn(cell(2, 0)), FadeIn(cell(2, 1)))
        self.finish_caption()

        # --- flood publications
        self.caption("Option 2: flood publications. Subscriptions stay at their own server", 4.5)
        self.cnt = 0
        self.play(*[self.info_text(s, "knows 2 subs", GREY_B) for s in SQUARE],
                  Transform(cnt, self.label("server messages: 0", 21, color=GREY_A).move_to(cnt)),
                  FadeIn(cell(0, 2)), FadeIn(cell(1, 2)))
        self.finish_caption()
        self.caption("A publication goes to S1 and from there to all other servers. Each notifies its own subscribers", 6)
        self.send("pub", "HPI 112", "P", "S1", on_arrive=lambda fl: self.flood_pub(fl, "S1"))
        self.run()
        assert self.cnt == 3
        self.play(FadeIn(cell(2, 2)))
        self.finish_caption()
        self.caption("Notifications are the same in both. What differs: the messages between the servers", 5)
        self.finish_caption()

        # --- comparison
        self.caption("Few publications: flooding them is cheaper, 18 instead of 24", 4.5)
        self.play(*[FadeIn(cell(3, j)) for j in range(3)])
        self.play(cell(3, 2).animate.set_color(NOTE))
        self.finish_caption()
        self.caption("Many publications: flooding the subscriptions wins, 24 instead of 300", 4.5)
        self.play(*[FadeIn(cell(4, j)) for j in range(3)])
        self.play(cell(4, 1).animate.set_color(NOTE))
        self.finish_caption()
        self.caption("So flood the rarer kind. Either way, every server either stores everything or matches everything", 6)
        self.finish_caption()
        self.wait(0.5)

    def bump(self):
        self.cnt += 1
        self.play_in_sim(Transform(self.count_mob, self.label(f"server messages: {self.cnt}", 21, color=GREY_A)
                                   .move_to(self.count_mob)), duration=0.2)

    def flood_sub(self, fl):
        home = fl.dst
        for s in SQUARE:
            if s != home:
                self.send("sub", TOPIC[fl.src], home, s, on_arrive=lambda f: self.bump())

    def notify_from(self, pairs):
        for k, (s, c) in enumerate(pairs):
            self.send("note", "HPI 112", s, c, after=0.1 * k)

    def flood_pub(self, fl, origin):
        mine = [(s, c) for s, c in flood_notify("pubs", origin, "HPI") if s == origin]
        self.notify_from(mine)
        for s in SQUARE:
            if s != origin:
                self.send("pub", "HPI 112", origin, s, on_arrive=lambda f: self.arrive_pub(f))

    def arrive_pub(self, fl):
        self.bump()
        self.notify_from([(s, c) for s, c in flood_notify("pubs", "S1", "HPI") if s == fl.dst])


# =====================================================================
# Scene 3b: one server per topic, duplicate notifications
# =====================================================================

TOPIC_SERVER = {"HPI": "S2", "SAP": "S4"}       # the "hash" of the scene
RV_SUBS = {"x": ["HPI", "SAP"], "y": ["HPI"]}
RV_PUB = ["HPI", "SAP"]                          # a publication about a merger, two topics


def rendezvous(subs, pub_topics, dedup=False):
    """Notifications (server, client) when every topic has one server; with dedup, only the
    server of the smallest topic common to publication and subscription notifies"""
    out = []
    for t in pub_topics:
        s = TOPIC_SERVER[t]
        for c, ts in subs.items():
            if t in ts and (not dedup or t == min(set(ts) & set(pub_topics))):
                out.append((s, c))
    return out


class RendezvousDuplicates(SquareScene):
    def script(self):
        plain = rendezvous(RV_SUBS, RV_PUB)
        assert plain == [("S2", "x"), ("S2", "y"), ("S4", "x")]
        assert rendezvous(RV_SUBS, RV_PUB, dedup=True) == [("S2", "x"), ("S2", "y")]
        self.title_mob = self.title("One server per topic: duplicates")
        g = self.make_square(clients=False, links=False)
        x = self.client("x", [-6.6, 0.15], color=SUB)
        y = self.client("y", [0.3, -0.6], color=SUB)
        P = self.client("P", [-3.2, 2.95], color=PUB)
        tags = VGroup(self.label("HPI, SAP", 17, color=SUB).next_to(x, DOWN, 0.1),
                      self.label("HPI", 17, color=SUB).next_to(y, DOWN, 0.1))
        mapping = table(self, [f"{t} → {s}" for t, s in TOPIC_SERVER.items()], 21, GREY_A)
        mhead = self.label("topic → server (hash)", 19, color=GREY_B)
        mp = VGroup(mhead, mapping).arrange(DOWN, aligned_edge=LEFT, buff=0.2).move_to([4.2, 2.2, 0])
        self.caption("Four servers. Each topic is mapped to one of them, e.g. by a hash: HPI to S2, SAP to S4", 6)
        self.play(FadeIn(g), FadeIn(mp))
        self.finish_caption()
        self.play(FadeIn(x), FadeIn(y), FadeIn(P), FadeIn(tags))
        self.caption("A subscription goes to the server of each of its topics: x to S2 and S4, y to S2", 5.5)
        k = 0
        for c, ts in RV_SUBS.items():
            for t in ts:
                self.send("sub", t, c, TOPIC_SERVER[t], after=0.4 * k,
                          on_arrive=lambda fl: self.play_in_sim(self.flash(fl.dst, SUB), duration=0.5))
                k += 1
        self.run()
        self.finish_caption()
        self.caption("P publishes news on a merger, tagged with both topics: it goes to S2 and to S4", 5.5)
        got = {}
        for t in RV_PUB:
            self.send("pub", "merger", "P", TOPIC_SERVER[t], on_arrive=lambda fl: self.rv_match(fl.dst, plain, got))
        self.run()
        self.finish_caption()
        assert got == {"x": 2, "y": 1}
        badge = self.label("2×", 26, color=BAD).next_to(x, UP, 0.15)
        self.caption("S2 notifies x and y, S4 notifies x as well: x gets the merger twice", 5)
        self.play(FadeIn(badge, scale=1.5), Indicate(x, color=BAD))
        self.finish_caption()
        fix = table(self, ["Possible fixes:", "x drops copies by publication ID",
                           "only the server of the first", "common topic notifies (here S2)"], 19, GREY_A)
        fix.move_to([4.2, -0.7, 0])
        self.caption("Fixes: x drops copies it has seen, or only the server of the first topic both share notifies", 6)
        self.play(FadeIn(fix))
        self.finish_caption()
        self.caption("Scales with the topics. But a popular topic overloads its server; a failed server loses its topics", 6)
        self.finish_caption()
        self.wait(0.5)

    def rv_match(self, server, plain, got):
        targets = [c for s, c in plain if s == server]
        self.play_in_sim(self.flash(server, PUB), duration=0.5)
        for k, c in enumerate(targets):
            got[c] = got.get(c, 0) + 1
            self.send("note", "merger", server, c, after=0.1 + 0.15 * k)


# =====================================================================
# Scene 4: CBCB routing (subscriptions) and forwarding (publications)
# =====================================================================

TREE = [("S1", "S2"), ("S1", "S3"), ("S2", "S4"), ("S2", "S5"), ("S3", "S6"), ("S6", "S7")]
TREE_POS = {"S1": (-4.0, 2.55), "S2": (-5.3, 1.25), "S3": (-2.7, 1.25), "S4": (-6.2, -0.05),
            "S5": (-4.4, -0.05), "S6": (-2.7, -0.05), "S7": (-2.7, -1.35)}
CB_SUBS = [("c1", "S4", (-INF, 100)), ("c2", "S5", (-INF, 50)), ("c3", "S6", (150, INF)), ("c4", "S7", (200, INF))]
CB_CLIENT_POS = {"c1": (-6.2, -1.35), "c2": (-4.4, -1.35), "c3": (-1.4, -0.05), "c4": (-1.4, -1.35)}
CB_PUBS = [("P", "S5", 180, (-3.5, -1.35)), ("Q", "S6", 30, (-1.4, 1.25)), ("R", "S4", 120, (-6.5, 1.25))]


def nbrs():
    nb = {}
    for a, b in TREE:
        nb.setdefault(a, []).append(b)
        nb.setdefault(b, []).append(a)
    return nb


def covers(preds, iv):
    """Some interval in preds contains iv (p covers iv: every m selected by iv is selected by p)"""
    return any(lo <= iv[0] and iv[1] <= hi for lo, hi in preds)


def selects(iv, x):
    return iv[0] < x < iv[1]


def fmt(iv):
    lo, hi = iv
    if lo == -INF:
        return f"< {hi}"
    if hi == INF:
        return f"> {lo}"
    return f"{lo} .. {hi}"


class Cbcb:
    """Per server and neighbour in the tree: list of intervals (the predicates behind that
    neighbour, kept as separate entries); local subscriptions per server"""

    def __init__(self):
        self.nb = nbrs()
        self.table = {n: {m: [] for m in self.nb[n]} for n in self.nb}
        self.local = {n: [] for n in self.nb}

    def known_except(self, n, m):
        """What n already announced towards m: everything it knows from elsewhere"""
        return [x for k, P in self.table[n].items() if k != m for x in P] + self.local[n]

    def decide(self, n, frm, iv):
        """After n learned iv (from neighbour frm, or locally): [(m, send?)] for the others"""
        out = []
        for m in self.nb[n]:
            if m == frm:
                continue
            prev = [x for x in self.known_except(n, m) if x is not iv]
            out.append((m, not covers(prev, iv)))
        return out

    def subscribe(self, n, iv):
        self.local[n].append(iv)
        return self.decide(n, None, iv)

    def learn(self, n, frm, iv):
        """Returns None if covered on that link already (nothing changes), else decide()"""
        if covers(self.table[n][frm], iv):
            return None
        self.table[n][frm].append(iv)
        return self.decide(n, frm, iv)

    def propagate(self, n, iv, frm=None):
        """Whole run of one subscription: list of (from, to) messages sent, (from, to) held back"""
        sent, held = [], []
        todo = [(n, frm, self.subscribe(n, iv) if frm is None else None)]
        while todo:
            node, f, dec = todo.pop(0)
            for m, ok in dec:
                if ok:
                    sent.append((node, m))
                    d = self.learn(m, node, iv)
                    if d is not None:
                        todo.append((m, node, d))
                else:
                    held.append((node, m))
        return sent, held

    def forward(self, n, x):
        """Publication x entering at n: server links used, clients notified"""
        hops, notes = [], []

        def go(node, frm):
            notes.extend(c for c, s, iv in CB_SUBS if s == node and selects(iv, x))
            for m in self.nb[node]:
                if m != frm and any(selects(iv, x) for iv in self.table[node][m]):
                    hops.append((node, m))
                    go(m, node)
        go(n, None)
        return hops, notes


def cbcb_built():
    cb = Cbcb()
    runs = [cb.propagate(s, iv) for _, s, iv in CB_SUBS]
    return cb, runs


CB, CB_RUNS = cbcb_built()
assert [len(s) for s, _ in CB_RUNS] == [6, 2, 6, 1]
assert ("S2", "S1") in CB_RUNS[1][1] and ("S6", "S3") in CB_RUNS[3][1]
assert CB.table["S2"] == {"S1": [(150, INF)], "S4": [(-INF, 100)], "S5": [(-INF, 50)]}
assert CB.table["S4"]["S2"] == [(-INF, 50), (150, INF)]
CB_FWD = [CB.forward(s, x) for _, s, x, _ in CB_PUBS]
assert [len(h) for h, _ in CB_FWD] == [4, 5, 0]
assert [n for _, n in CB_FWD] == [["c3"], ["c1", "c2"], []]


TABLE_X = -0.5          # left edge of the routing-table panel
ROW_Y0, ROW_DY = 2.55, 0.6


class CbcbScene(GraphScene):
    msg_time = 1.0
    node_radius = 0.36

    def make_tree(self):
        self.setup_graph()
        g = VGroup()
        for s, p in TREE_POS.items():
            g.add(self.server(s, [*p, 0]))
        for a, b in TREE:
            g.add(self.link(a, b, color=GREY_C, width=3))
        self.client_tags = {}
        cl = {}
        for c, s, iv in CB_SUBS:
            node = self.client(c, [*CB_CLIENT_POS[c], 0], color=SUB)
            tag = self.label(fmt(iv), 17, color=SUB).next_to(node, DOWN, 0.08)
            self.client_tags[c] = tag
            cl[c] = VGroup(node, self.link(s, c))
        self.rows = {}
        head = self.label("Routing tables: per neighbour, the predicates behind it", 17, color=GREY_B)
        head.move_to([0, ROW_Y0 + 0.6, 0]).align_to([TABLE_X, 0, 0], LEFT)
        return g, cl, head

    def chip(self, iv):
        t = self.label(fmt(iv), 17, color=SUB)
        box = SurroundingRectangle(t, buff=0.06, corner_radius=0.05, color=SUB, stroke_width=1.5)
        return VGroup(box, t)

    def row_mob(self, n, table):
        """One server's table: for each neighbour its predicates, each as its own chip"""
        parts = [self.label(n, 19, color=WHITE)]
        self.row_chips = {}
        for m in sorted(CB.nb[n]):
            head = self.label(f"→{m}", 16, color=GREY_B)
            preds = table[n][m]
            chips = VGroup(*[self.chip(iv) for iv in preds]) if preds else VGroup(self.label("–", 17, color=GREY_D))
            chips.arrange(RIGHT, buff=0.08)
            self.row_chips[m] = chips if preds else VGroup()
            parts.append(VGroup(head, chips).arrange(RIGHT, buff=0.1))
        g = VGroup(*parts).arrange(RIGHT, buff=0.32)
        y = ROW_Y0 - ROW_DY * (int(n[1:]) - 1)
        g.move_to([TABLE_X + g.width / 2, y, 0])
        g.chips = self.row_chips
        return g

    def show_row(self, n, table, sim=True):
        new = self.row_mob(n, table)
        old = self.rows.get(n)
        self.rows[n] = new
        anim = ReplacementTransform(old, new) if old is not None else FadeIn(new)
        if sim:
            self.play_in_sim(anim, duration=0.4)
        else:
            self.play(anim, run_time=0.5)

    def counter(self, text, pos=(1.4, -2.0)):
        return self.label(text, 21, color=GREY_A).move_to([*pos, 0])


class CbcbSubscribe(CbcbScene):
    """Subscriptions spread along the broadcast tree; a covered one stops early"""

    def script(self):
        self.title_mob = self.title("CBCB: routing tables from subscriptions")
        g, cl, head = self.make_tree()
        self.caption("Seven matching servers, connected by a spanning tree: the broadcast layer", 4.5)
        self.play(FadeIn(g))
        self.finish_caption()
        self.cb = Cbcb()
        self.caption("Each server keeps a table: per neighbour in the tree, what someone behind it wants", 5.5)
        self.play(FadeIn(head))
        for n in sorted(CB.nb):
            self.show_row(n, self.cb.table, sim=False)
        self.finish_caption()
        self.caption("Subscriptions are predicates. Here on one attribute: the price of an HPI share", 4.5)
        self.finish_caption()
        self.count_mob = self.counter("server messages: 0")
        self.add(self.count_mob)
        texts = {
            "c1": ["c1 at S4 wants prices below 100. S4 tells its neighbour, each server tells its others",
                   "Each server notes it for the link it came from: behind S2, someone wants < 100"],
            "c2": ["c2 at S5 wants prices below 50"],
            "c3": ["c3 at S6 wants prices above 150: again it spreads over the whole tree"],
            "c4": ["c4 at S7 wants prices above 200"],
        }
        for k, (c, s, iv) in enumerate(CB_SUBS):
            self.cnt = 0
            self.play(FadeIn(cl[c]), FadeIn(self.client_tags[c]),
                      Transform(self.count_mob, self.counter("server messages: 0")), run_time=0.6)
            self.caption(texts[c][0], 5)
            self.send("sub", fmt(iv), c, s, on_arrive=lambda fl, s=s, iv=iv: self.local_sub(s, iv))
            self.run()
            for t in texts[c][1:]:
                self.caption(t, 5)
            assert self.cnt == len(CB_RUNS[k][0]), (c, self.cnt)
            self.finish_caption()
            if c == "c2":
                self.caption("2 messages instead of 6: where a covering predicate was already announced, nothing is sent", 6)
                self.finish_caption()
        assert self.cb.table == CB.table
        self.caption("Several predicates for one neighbour stay separate entries, as at S4 towards S2: < 50 and > 150", 6)
        self.play(Indicate(self.rows["S4"].chips["S2"], color=HPIYELLOW, scale_factor=1.2))
        self.finish_caption()
        self.wait(0.5)

    def local_sub(self, s, iv):
        self.play_in_sim(self.flash(s, SUB), duration=0.5)
        self.spread(s, self.cb.subscribe(s, iv), iv)

    def spread(self, n, decisions, iv):
        for m, ok in decisions:
            if ok:
                self.send("sub", fmt(iv), n, m, on_arrive=lambda fl, iv=iv: self.learn(fl, iv))
            else:
                self.covered(n, m, iv)

    def learn(self, fl, iv):
        n, frm = fl.dst, fl.src
        self.cnt += 1
        self.play_in_sim(Transform(self.count_mob, self.counter(f"server messages: {self.cnt}")), duration=0.2)
        d = self.cb.learn(n, frm, iv)
        self.show_row(n, self.cb.table)
        if d is not None:
            self.spread(n, d, iv)

    def covered(self, n, m, iv):
        """Pause: n does not pass iv on to m, it already announced a covering predicate"""
        a, b = np.array([*TREE_POS[n], 0]), np.array([*TREE_POS[m], 0])
        mark = Cross(Square(0.3), stroke_color=BAD, stroke_width=5).move_to((a + b) / 2)
        # where the covering predicate came from: another neighbour's entry, or a local client
        src = None
        for k in sorted(self.cb.nb[n]):
            if k != m and covers(self.cb.table[n][k], iv):
                chips = self.rows[n].chips[k]
                src = chips[[i for i, x in enumerate(self.cb.table[n][k]) if covers([x], iv)][0]]
                p = [x for x in self.cb.table[n][k] if covers([x], iv)][0]
                break
        if src is None:
            c = [c for c, s, x in CB_SUBS if s == n and x is not iv and covers([x], iv)][0]
            src, p = self.client_tags[c], [x for cc, s, x in CB_SUBS if cc == c][0]
        self.caption(f"{n} does not pass it on to {m}: it already told {m} about {fmt(p)}, which covers {fmt(iv)}", 6)
        self.play(Create(mark), Indicate(src, color=HPIYELLOW, scale_factor=1.3), run_time=0.9)
        self.wait(1.4)
        self.play(FadeOut(mark), run_time=0.4)


class CbcbForward(CbcbScene):
    """Publications follow only links whose predicates select them"""

    def script(self):
        self.title_mob = self.title("CBCB: forwarding publications")
        g, cl, head = self.make_tree()
        for n in sorted(CB.nb):
            self.rows[n] = self.row_mob(n, CB.table)
        self.caption("The tree and the routing tables from the previous video", 4)
        self.play(FadeIn(g), *[FadeIn(v) for v in cl.values()], *[FadeIn(t) for t in self.client_tags.values()],
                  FadeIn(head), *[FadeIn(r) for r in self.rows.values()])
        self.finish_caption()
        self.caption("Forwarding: send a publication to every neighbour whose predicate selects it, nowhere else", 5.5)
        self.finish_caption()
        self.count_mob = self.counter("server messages: 0")
        flood = self.counter("flooding: 6", (4.6, -2.0))
        self.play(FadeIn(self.count_mob), FadeIn(flood))
        texts = [
            ("A publisher at S5 publishes price 180", "Only c3 wants it: 4 server messages. S6 does not pass it to S7 (> 200)"),
            ("A publisher at S6 publishes price 30", "c1 and c2 want it: 5 messages, almost the whole tree"),
            ("A publisher at S4 publishes price 120", "Nobody wants 120: no predicate selects it, it does not leave S4"),
        ]
        for k, ((p, s, x, pos), (t0, t1)) in enumerate(zip(CB_PUBS, texts)):
            self.cnt, self.notified = 0, []
            pn = self.client(p, [*pos, 0], color=PUB)
            ln = self.link(p, s)
            self.play(FadeIn(pn), Create(ln), Transform(self.count_mob, self.counter("server messages: 0")), run_time=0.6)
            self.caption(t0, 3.5)
            self.send("pub", f"price {x}", p, s, on_arrive=lambda fl, x=x: self.at(fl.dst, None, x))
            self.run()
            hops, notes = CB_FWD[k]
            assert self.cnt == len(hops) and sorted(self.notified) == sorted(notes), (p, self.cnt, self.notified)
            self.caption(t1, 5.5)
            self.finish_caption()
            self.play(FadeOut(pn), FadeOut(ln), run_time=0.4)
        self.caption("Flooding would cost 6 messages each time. With the routing tables: 4, 5 and 0", 5)
        self.caption("The price: the tables must be built and kept up to date as subscriptions come and go", 5.5)
        self.finish_caption()
        self.wait(0.5)

    def at(self, node, frm, x):
        for c, s, iv in CB_SUBS:
            if s == node and selects(iv, x):
                self.notified.append(c)
                self.send("note", f"price {x}", node, c, after=0.1)
        checks = []
        for m in CB.nb[node]:
            if m == frm:
                continue
            ok = any(selects(iv, x) for iv in CB.table[node][m])
            for chip, iv in zip(self.rows[node].chips[m], CB.table[node][m]):
                checks.append(Indicate(chip, color=NOTE if selects(iv, x) else BAD, scale_factor=1.2))
            if ok:
                self.send("pub", f"price {x}", node, m, after=0.15,
                          on_arrive=lambda fl, x=x: self.hop(fl, x))
        if checks:
            self.play_in_sim(*checks, duration=0.7)

    def hop(self, fl, x):
        self.cnt += 1
        self.play_in_sim(Transform(self.count_mob, self.counter(f"server messages: {self.cnt}")), duration=0.2)
        self.at(fl.dst, fl.src, x)
