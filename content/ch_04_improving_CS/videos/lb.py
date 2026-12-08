"""Load balancing videos for ch_04, section "Load balancing" and "LB policy".

Scene plan: ch04_scenes.org (part A). Message scenes build on
../../templates/videos/dsscene.py (messages as events in sim time, MSC); the
balls-into-bins scenes are plain manim with the same captions/subtitles.

Render (480p while scenes change; -qh only for the final version):
    manim -ql lb.py LBNaive LBMechanisms LBMechanismsMSC BallsInBins PowerOfTwoChoices StaleLoadInfo
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/lb/480p15
"""
from manim import *

from pathlib import Path
import math
import random
import sys

sys.path.append(str(Path(__file__).parent.parent.parent / "templates" / "videos"))
from dsscene import *

REQ, RESP, CTRL, DNSC = HPIBLUE, HPITEAL, HPIORANGE, GREY_B


# =====================================================================
# Participants as boxes (client, DNS, front end, workers)
# =====================================================================

class BoxScene(MessageScene):
    """MessageScene whose participants are labelled boxes with an address below"""
    box_size = 18
    addr_size = 13
    msg_gap = 0.08          # messages start and stop this far outside the boxes

    def setup_boxes(self):
        self.nodes, self.addr = {}, {}

    def box(self, name, addr, pos, label=None):
        t = self.label(label or name, self.box_size, color=WHITE)
        rect = RoundedRectangle(corner_radius=0.08, width=max(t.width + 0.4, 0.9), height=t.height + 0.32,
                                color=GREY_B, stroke_width=3, fill_color=HPIBLACK, fill_opacity=1)
        rect.move_to(np.array([*pos, 0]))
        t.move_to(rect)
        a = self.label(addr, self.addr_size, color=GREY_B).next_to(rect, DOWN, 0.06)
        self.nodes[name] = VGroup(rect, t)
        self.addr[name] = a
        return VGroup(self.nodes[name], a)

    def part(self, name):
        return self.nodes[name]

    def post(self, msg, *args, **kwargs):
        self._msg = msg             # path() keeps the whole message outside the boxes
        return super().post(msg, *args, **kwargs)

    def path(self, src, dst):
        """Border to border of the two boxes; the message box itself stays outside them"""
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

    def packet(self, lines, color):
        return self.message(lines, color=color)

    def hop(self, src, dst, lines, color, kind="msg", delay=None, lose=False):
        """Send a message and let time run until it has arrived; returns its flight"""
        fl = self.post(self.packet(lines, color), src, dst, kind=kind, delay=delay, lose=lose)
        self.run(after=lambda e: e.flight is fl)
        return fl

    def crash_box(self, name):
        cross = Cross(self.nodes[name][0], stroke_color=HPIRED, stroke_width=6).scale(0.8)
        anims = [self.nodes[name].animate.set_opacity(0.35), Create(cross)]
        if self.msc:
            self.msc.down[name].append([self.msc.clock, None])
            anims += self.msc._replace_line(name)
        self.play(*anims)


# =====================================================================
# Scene A1: the naive approach and why it fails
# =====================================================================

class LBNaive(BoxScene):
    """Worker answers directly: unknown sender; faked sender: unknown sequence numbers;
    answer via the front end works; outlook: direct server return."""
    msg_time = 1.4
    msg_size = 17
    box_size = 24
    addr_size = 16

    def conn_table(self, peer, seq, title="TCP connection of the client"):
        rows = VGroup(self.label(title, 15, color=GREY_B),
                      self.label(f"peer: {peer}:80", 18, color=WHITE),
                      self.label(f"peer's next seq: {seq}", 18, color=WHITE)).arrange(DOWN, aligned_edge=LEFT, buff=0.08)
        frame = SurroundingRectangle(rows, buff=0.12, corner_radius=0.06, color=GREY_D, stroke_width=1.5)
        return VGroup(frame, rows).next_to(self.nodes["Client"], DOWN, 0.4)

    def note(self, fl, text, color):
        return self.label(text, 17, color=color).next_to(fl.msg, UP, 0.1)

    def drop(self, fl, text):
        cross = Cross(fl.msg, stroke_color=HPIRED, stroke_width=5)
        note = self.note(fl, text, HPIRED)
        self.play(Create(cross), FadeIn(note))
        self.wait(1.5)
        fl.handled = fl.gone = True
        self.flights.remove(fl)
        self.play(FadeOut(fl.msg), FadeOut(cross), FadeOut(note))

    def accept(self, fl, text):
        note = self.note(fl, text, HPIGREEN)
        self.play(FadeIn(note))
        self.wait(1)
        self.run()
        self.play(FadeOut(note))

    def check(self, rows, ok):
        """Indicate table rows (indices into the rows group), green or red"""
        self.play(*[Indicate(self.table[1][r], color=HPIGREEN if good else HPIRED, scale_factor=1.12)
                    for r, good in zip(rows, ok)], run_time=1.2)

    def script(self):
        self.setup_boxes()
        self.title("Load balancing: why the naive approach fails")
        self.add(self.box("Client", "5.6.7.8", (-5.4, -0.8)),
                 self.box("FE", "1.2.3.2", (-1.6, 1.1), label="Front end"),
                 *[self.box(f"W{k}", f"1.2.3.10{k}", (4.6, 2.5 - 1.75 * (k - 1))) for k in (1, 2, 3)])
        self.table = self.conn_table("1.2.3.2", 4711)
        self.add(self.table)
        arrive = lambda name: (lambda e: e.flight is not None and e.dst == name)

        self.caption("The client has a TCP connection to the front end, the address it got from DNS", 5)
        self.caption("Both ends know the connection: addresses, ports and sequence numbers", 4.5)
        self.check([1, 2], [True, True])

        self.caption("The client sends a request. The front end picks worker W2 and forwards the request", 5.5)
        self.hop("Client", "FE", ["5.6.7.8 → 1.2.3.2", "GET /cart"], REQ)
        self.hop("FE", "W2", ["1.2.3.2 → 1.2.3.102", "GET /cart"], REQ)

        self.caption("W2 answers the client directly, with its own address as sender", 4.5)
        self.post(self.packet(["1.2.3.102 → 5.6.7.8", "200 OK"], RESP), "W2", "Client", kind="reply")
        ev = self.run(before=arrive("Client"))
        self.caption("The client has no connection with 1.2.3.102: it drops the packet", 4.5)
        self.check([1], [False])
        self.drop(ev.flight, "unknown sender")

        self.caption("Second try: W2 fakes the sender, the front end's address 1.2.3.2", 4.5)
        self.post(self.packet(["1.2.3.2 → 5.6.7.8", "200 OK, seq 1"], RESP), "W2", "Client", kind="reply")
        ev = self.run(before=arrive("Client"))
        self.caption("The address fits now. But W2 does not know the connection's sequence numbers", 5)
        self.check([1, 2], [True, False])
        self.caption("The client expects 4711: it drops the packet as well", 3.5)
        self.drop(ev.flight, "wrong sequence number")

        self.caption("The connection's state is at the front end, which terminated TCP. So the answer goes back through it", 6.5)
        self.hop("W2", "FE", ["1.2.3.102 → 1.2.3.2", "200 OK"], RESP)
        self.post(self.packet(["1.2.3.2 → 5.6.7.8", "200 OK, seq 4711"], RESP), "FE", "Client", kind="reply")
        ev = self.run(before=arrive("Client"))
        self.check([1, 2], [True, True])
        self.accept(ev.flight, "accepted")
        self.caption("That is solution 1, reply via the front end. It carries every answer", 4.5)
        self.finish_caption()

        # outlook: direct server return
        self.caption("Unless the front end does not terminate TCP at all, and only forwards packets unchanged", 5.5)
        new = self.conn_table("1.2.3.2", "–", title="new TCP connection of the client")
        self.play(Transform(self.table, new))
        self.hop("Client", "FE", ["5.6.7.8 → 1.2.3.2", "SYN"], REQ)
        self.hop("FE", "W2", ["5.6.7.8 → 1.2.3.2", "SYN"], REQ)
        self.caption("W2 also has the address 1.2.3.2 and handles the TCP connection itself", 4.5)
        self.play(Transform(self.addr["W2"], self.label("1.2.3.102, also 1.2.3.2", self.addr_size, color=HPIYELLOW)
                            .next_to(self.nodes["W2"], DOWN, 0.06)))
        self.post(self.packet(["1.2.3.2 → 5.6.7.8", "SYN-ACK, seq 9000"], RESP), "W2", "Client", kind="reply")
        ev = self.run(before=arrive("Client"))
        self.play(Transform(self.table, self.conn_table("1.2.3.2", 9000, title="new TCP connection of the client")))
        self.accept(ev.flight, "accepted")
        self.caption("Direct server return: requests pass the front end, answers do not (e.g. Google's Maglev)", 6)
        self.finish_caption()
        self.wait(1.5)


# =====================================================================
# Scene A2: four mechanisms side by side
# =====================================================================

class RoundMSC(MSC):
    """MSC that can start over (one chart per round) and knows its own marks"""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.t_base = 0.0
        self.extra = []

    def x(self, t):
        return self.x0 + (t - self.t_base) * self.speed

    def lose(self, fl):
        cross = Cross(Square(0.16).move_to(fl.msc["end"]), stroke_color=HPIRED, stroke_width=4)
        self.extra.append(cross)
        self.scene.add(cross)

    def text(self, name, text, color=WHITE):
        t = self.scene.label(text, 11, color=color).next_to([self.clock, self.y[name], 0], UP + RIGHT, 0.04)
        self.extra.append(t)
        return t

    def clear(self):
        """Animations: arrows and marks of the round fade; the chart starts at the left again"""
        mobs = [r["arrow"] for r in self.records] + self.extra
        self.records, self.extra = [], []
        self.t_base = self.scene.sim_time
        return [FadeOut(m) for m in mobs]


MS_PER_HOP = 40         # one long hop (client to data centre) in ms; the others in proportion
LONG, NEAR, DC = 1.0, 0.25, 0.1     # delay factors: client - data centre, client - resolver, inside the DC


class LBMechanisms(BoxScene):
    """Reply via front end, redirect, rewritten links, DNS: time to the page, load and state
    at the front end, where the next request goes."""
    msg_time = 1.2
    msg_size = 15
    box_size = 19
    addr_size = 13
    tsize = 15
    split = False
    msc_speed = 2.0

    def tally(self):
        heads = ["", "via FE", "redirect", "rewrite", "DNS"]
        self.rows = ["time to page", "page via FE", "FE state", "next request"]
        self.col_x = [0.85, 3.05, 4.25, 5.45, 6.55] if not self.split else [1.0, 3.25, 4.4, 5.5, 6.5]
        top = 3.25 if self.split else 2.9
        self.row_h = 0.48 if not self.split else 0.42
        self.row_y = [top - self.row_h * (k + 1) for k in range(len(self.rows))]
        g = VGroup()
        for x, h in zip(self.col_x[1:], heads[1:]):
            g.add(self.label(h, self.tsize, color=GREY_B).move_to([x, top, 0]))
        for y, r in zip(self.row_y, self.rows):
            g.add(self.label(r, self.tsize, color=GREY_B).move_to([self.col_x[0], y, 0], aligned_edge=LEFT))
        g.add(Line([self.col_x[0], top - 0.2, 0], [7.0, top - 0.2, 0], color=GREY_D, stroke_width=1.5))
        return g

    def fill(self, col, values):
        mobs = [self.label(v, self.tsize, color=WHITE).move_to([self.col_x[col], y, 0]) for v, y in zip(values, self.row_y)]
        self.play(*[FadeIn(m) for m in mobs], self.highlight_col(col))
        self.add(*mobs)

    def highlight_col(self, col):
        r = Rectangle(width=1.1, height=self.row_h * (len(self.rows) + 1) + 0.05, stroke_width=0,
                      fill_color=HPIYELLOW, fill_opacity=0.12)
        r.move_to([self.col_x[col], (self.row_y[0] + self.row_y[-1]) / 2 + self.row_h / 2, 0])
        if getattr(self, "col_mark", None) is None:
            self.col_mark = r
            return FadeIn(r)
        return self.col_mark.animate.move_to(r)

    def ms(self, t0, t1):
        return round((t1 - t0) / self.msg_time * MS_PER_HOP)

    def new_round(self, title):
        anims = self.msc.clear() if self.msc else []
        head = self.label(title, 16, color=HPIYELLOW)
        head.next_to(self.title_mob, DOWN, 0.15, aligned_edge=LEFT)
        if getattr(self, "round_head", None) is None:
            self.round_head = head
            anims.append(FadeIn(head))
        else:
            anims.append(Transform(self.round_head, head))
        self.play(*anims)

    def dns(self, answer):
        self.hop("Client", "DNS", ["web.bla.com?"], DNSC, delay=NEAR)
        self.hop("DNS", "Client", [answer], DNSC, delay=NEAR)

    def script(self):
        self.setup_boxes()
        self.title_mob = self.title("Load balancing: four mechanisms", 22 if not self.split else 20)
        if self.split:
            pos = dict(Client=(-5.8, 1.05), DNS=(-5.8, 2.45), FE=(-3.0, 2.45),
                       W1=(-0.3, 2.95), W2=(-0.3, 1.9), W3=(-0.3, 0.85))
        else:
            pos = dict(Client=(-6.0, -1.2), DNS=(-6.0, 1.3), FE=(-3.3, 1.3),
                       W1=(-0.4, 2.2), W2=(-0.4, 0.4), W3=(-0.4, -1.4))
        addrs = dict(Client="5.6.7.8", DNS="9.10.11.12", FE="1.2.3.2",
                     W1="1.2.3.101", W2="1.2.3.102", W3="1.2.3.103")
        self.add(*[self.box(n, addrs[n], pos[n], label="Front end" if n == "FE" else None) for n in addrs])
        self.add(self.tally())
        if self.split:
            names = ["Client", "DNS", "FE", "W1", "W2", "W3"]
            self.msc = RoundMSC(self, names, top=-0.05, step=0.44, left=-6.2, right=6.9,
                                speed=self.msc_speed, label_size=13)
            self.add(self.msc.mobject, self.label("time →", 13, color=GREY_B)
                     .next_to([6.9, -0.05, 0], UP + LEFT, 0.12))

        self.caption("A client wants a page from web.bla.com. Behind the name: a front end and three workers", 5.5)
        self.caption("Same situation four times, one mechanism each. Table: what each costs", 4.5)

        # ---- 1: reply via front end
        self.new_round("1: reply via front end")
        self.caption("DNS gives the front end's address. The front end picks W2 and passes the request on", 5.5)
        t0 = self.sim_time
        self.dns("1.2.3.2")
        self.hop("Client", "FE", ["GET /cart"], REQ, delay=LONG)
        state = self.label("5.6.7.8 → W2", self.tsize, color=HPIYELLOW).next_to(self.nodes["FE"], UP, 0.12)
        self.play(FadeIn(state, shift=UP * 0.1))
        self.hop("FE", "W2", ["GET /cart"], REQ, delay=DC)
        self.caption("The page travels back through the front end", 3)
        self.hop("W2", "FE", ["page"], RESP, delay=DC)
        self.hop("FE", "Client", ["page"], RESP, delay=LONG)
        t_page = self.ms(t0, self.sim_time)
        self.caption("The next request of this client: the front end looks it up and picks W2 again", 5)
        self.hop("Client", "FE", ["GET /pay"], REQ, delay=LONG)
        self.play(Indicate(state, color=HPIYELLOW))
        self.hop("FE", "W2", ["GET /pay"], REQ, delay=DC)
        self.hop("W2", "FE", ["page"], RESP, delay=DC)
        self.hop("FE", "Client", ["page"], RESP, delay=LONG)
        self.caption("Fast, and the front end controls every request. But every page passes it, and it keeps state per client", 6.5)
        self.fill(1, [f"{t_page} ms", "yes", "per client", "W2 via FE"])
        self.finish_caption()
        self.play(FadeOut(state))

        # ---- 2: redirect
        self.new_round("2: redirect")
        self.caption("The front end answers with a redirect to W2's own name", 4)
        t0 = self.sim_time
        self.dns("1.2.3.2")
        self.hop("Client", "FE", ["GET /cart"], REQ, delay=LONG)
        self.hop("FE", "Client", ["302 → w2.bla.com"], CTRL, delay=LONG)
        self.caption("The client asks W2 itself: one more round trip. W2's address is in the redirect's DNS name", 6)
        self.hop("Client", "W2", ["GET /cart"], REQ, delay=LONG)
        self.hop("W2", "Client", ["page"], RESP, delay=LONG)
        t_page = self.ms(t0, self.sim_time)
        self.caption("The front end only handles the first, small request. Later requests go to W2 directly", 5.5)
        self.fill(2, [f"{t_page} ms", "no", "none", "W2 direct"])
        self.finish_caption()

        # ---- 3: rewrite links
        self.new_round("3: rewrite addresses")
        self.caption("The front end delivers the first page itself, with all links rewritten to point to W2", 5.5)
        t0 = self.sim_time
        self.dns("1.2.3.2")
        self.hop("Client", "FE", ["GET /"], REQ, delay=LONG)
        self.hop("FE", "Client", ["start page", "links → w2"], CTRL, delay=LONG)
        self.hop("Client", "W2", ["GET w2/cart"], REQ, delay=LONG)
        self.hop("W2", "Client", ["page"], RESP, delay=LONG)
        t_page = self.ms(t0, self.sim_time)
        self.caption("Same extra round trip as the redirect, but only once per visit: every link already leads to W2", 6)
        self.fill(3, [f"{t_page} ms", "no", "none", "W2 direct"])
        self.finish_caption()

        # ---- 4: DNS
        self.new_round("4: DNS picks the worker")
        records = self.label("web: .103 .101 .102", self.tsize - 2, color=GREY_B)
        records.next_to(self.nodes["DNS"], UP, 0.12)
        self.caption("DNS has three A records for web.bla.com and rotates their order from answer to answer", 5.5)
        self.play(FadeIn(records))
        t0 = self.sim_time
        self.dns("1.2.3.103, .101, .102")
        self.caption("The client takes the first address: W3. No front end at all", 4)
        self.hop("Client", "W3", ["GET /cart"], REQ, delay=LONG)
        self.hop("W3", "Client", ["page"], RESP, delay=LONG)
        t_page = self.ms(t0, self.sim_time)
        self.play(Transform(records, self.label("web: .101 .102 .103", self.tsize - 2, color=GREY_B).move_to(records)))
        self.caption("The next client gets W1 first, the one after it W2. But: answers are cached, for their TTL", 6)
        self.fill(4, [f"{t_page} ms", "–", "no FE", "W3 (TTL)"])
        self.caption("W3 fails. The client still has its cached answer and keeps trying W3", 5)
        self.crash_box("W3")
        self.hop("Client", "W3", ["GET /pay"], REQ, delay=LONG, lose=True)
        self.caption("Only when the TTL has run out does it ask DNS again. Meanwhile, there is no one to redirect it", 6)
        self.finish_caption()

        self.caption("No mechanism is best in every row: real systems combine them, e.g. DNS across data centres, a front end inside", 7)
        self.finish_caption()
        if self.msc:
            print(f"MSC used up to x = {self.msc.clock:.2f} of {self.msc.right}")
        self.wait(1.5)


class LBMechanismsMSC(LBMechanisms):
    split = True
    box_size = 15
    addr_size = 11
    msg_size = 12
    tsize = 13


# =====================================================================
# Scenes A3, A4: balls into bins
# =====================================================================

SEED, N, M = 289, 20, 1000      # seed 289: maximum loads equal the median of 400 seeds at m = 20, 100, 1000


def simulate(seed=SEED, n=N, m=M):
    """Loads after every ball for d = 1, 2, 3 choices; all d use the same random numbers
    (the first candidate of every ball is the same, ties go to the first candidate)"""
    rng = random.Random(seed)
    loads = {d: [0] * n for d in (1, 2, 3)}
    hist = {d: [tuple(loads[d])] for d in (1, 2, 3)}
    cands = []
    for _ in range(m):
        c = [rng.randrange(n) for _ in range(3)]
        cands.append(c)
        for d in (1, 2, 3):
            i = min(c[:d], key=lambda k: (loads[d][k], c[:d].index(k)))
            loads[d][i] += 1
            hist[d].append(tuple(loads[d]))
    return hist, cands


class Bins:
    """n bars on a base line; dashed line at the mean (ideal load m/n); orange segment from the
    mean to the top of the fullest bar (the gap)"""

    def __init__(self, scene, n, left, base, width, gap, unit):
        self.scene, self.n, self.base, self.unit = scene, n, base, unit
        self.xs = [left + k * (width + gap) + width / 2 for k in range(n)]
        self.width = width
        self.bars = VGroup(*[Rectangle(width=width, height=1, stroke_width=0, fill_color=HPIBLUE, fill_opacity=1)
                             for _ in range(n)])
        right = left + n * (width + gap) - gap
        self.floor = Line([left - 0.1, base, 0], [right + 0.1, base, 0], color=GREY_C, stroke_width=2)
        self.ideal = DashedLine([left - 0.1, base, 0], [right + 0.1, base, 0], color=WHITE, stroke_width=2,
                                dash_length=0.08)
        self.ideal_label = scene.label("m/n", 13, color=WHITE)
        self.gapline = Line([0, base, 0], [0, base, 0], color=HPIORANGE, stroke_width=5)
        self.right = right
        self.loads = (0,) * n
        self.set((0,) * n)
        self.mobject = VGroup(self.floor, self.bars, self.ideal, self.ideal_label, self.gapline)

    def top(self, i, loads=None):
        loads = self.loads if loads is None else loads
        return self.base + loads[i] * self.unit

    def set(self, loads, unit=None):
        if unit is not None:
            self.unit = unit
        self.loads = loads
        top = max(loads)
        for i, bar in enumerate(self.bars):
            h = max(loads[i] * self.unit, 0.002)
            bar.stretch_to_fit_height(h).move_to([self.xs[i], self.base + h / 2, 0])
            bar.set_fill(HPIORANGE if loads[i] == top and top > 0 else HPIBLUE, opacity=1 if loads[i] else 0)
        mean = sum(loads) / self.n
        y = self.base + mean * self.unit
        self.ideal.become(DashedLine([self.xs[0] - self.width, y, 0], [self.right + 0.1, y, 0],
                                     color=WHITE, stroke_width=2, dash_length=0.08))
        self.ideal.set_opacity(1 if mean > 0 else 0)
        self.ideal_label.next_to([self.right + 0.1, y, 0], RIGHT, 0.08).set_opacity(1 if mean > 0 else 0)
        i = loads.index(top)
        x = self.xs[i] + self.width / 2 + 0.07
        self.gapline.become(Line([x, y, 0], [x, self.base + top * self.unit, 0], color=HPIORANGE, stroke_width=5))
        self.gapline.set_opacity(1 if top > mean else 0)

    def candidates(self, idx, color=HPIYELLOW):
        return VGroup(*[Rectangle(width=self.width + 0.08, height=0.25, color=color, stroke_width=3)
                        .move_to([self.xs[i], self.base - 0.17, 0]) for i in idx])


class BinsScene(Captions, Scene):
    def construct(self):
        self.caption_end = 0.0
        self.script()

    def label(self, text, size=20, **kwargs):
        kwargs.setdefault("font", HPI_Font)
        return Text(text, font_size=size * 5, **kwargs).scale(0.2)

    def stats(self, loads, n=N):
        m = sum(loads)
        top = max(loads)
        return m, m / n, top, top - m / n

    def counter(self, rows, pos, size=17):
        """Rows of (label, value) as a two-column block, top left at pos"""
        g = VGroup()
        for k, (l, v) in enumerate(rows):
            y = pos[1] - k * size / 36
            g.add(self.label(l, size, color=GREY_B).move_to([pos[0], y, 0], aligned_edge=LEFT))
            g.add(self.label(v, size, color=WHITE).move_to([pos[0] + 3.0, y, 0], aligned_edge=RIGHT))
        return g

    def drop_balls(self, panels, hists, k0, k1, cands=None, per_ball=0.3, show_cands=False):
        """Balls k0+1 .. k1 fall into their bins, one after the other (all panels together)"""
        for k in range(k0, k1):
            anims, dots, marks = [], [], []
            for p, (bins, hist, d) in enumerate(zip(panels, hists, self.ds)):
                new = hist[k + 1]
                i = next(j for j in range(bins.n) if new[j] != hist[k][j])
                if show_cands and cands is not None:
                    marks.append(bins.candidates(cands[k][:d]))
                dot = Circle(0.09, color=WHITE, fill_color=WHITE, fill_opacity=1).move_to(
                    [bins.xs[i], bins.top(i, hist[k]) + 0.9, 0])
                dots.append(dot)
                anims.append(dot.animate.move_to([bins.xs[i], bins.top(i, hist[k]) + 0.1, 0]))
            if marks:
                self.play(*[FadeIn(m) for m in marks], run_time=0.4)
            self.add(*dots)
            self.play(*anims, run_time=per_ball, rate_func=rate_functions.ease_in_quad)
            self.remove(*dots, *marks)
            for bins, hist in zip(panels, hists):
                bins.set(hist[k + 1])
            self.update_counters(k + 1)

    def grow(self, panels, hists, m0, m1, run_time, unit0=None, unit1=None):
        """Many balls at once: bars, mean line and counters follow m from m0 to m1"""
        carrier = Mobject()

        def step(_, a):
            m = round(m0 + a * (m1 - m0))
            for bins, hist in zip(panels, hists):
                u = None if unit0 is None else unit0 + a * (unit1 - unit0)
                bins.set(hist[m], u)
            self.update_counters(m)
        self.play(UpdateFromAlphaFunc(carrier, step),
                  *[UpdateFromAlphaFunc(b.mobject, lambda m, a: None) for b in panels],
                  *[UpdateFromAlphaFunc(c, lambda m, a: None) for c in self.counters],
                  run_time=run_time, rate_func=linear)
        self.remove(carrier)


class BallsInBins(BinsScene):
    """Random choice, n = 20: m = n gives max 3 (ideal 1); the relative imbalance shrinks
    with m, the absolute gap grows (2 → 4 → 13)."""
    ds = (1,)

    def update_counters(self, m):
        mm, ideal, top, gap = self.stats(self.hist[m])
        empty = sum(1 for x in self.hist[m] if x == 0)
        rows = [("requests m", f"{mm}"), ("servers n", f"{N}"), ("ideal m/n", f"{ideal:.1f}"),
                ("busiest server", f"{top}"), ("gap: max − m/n", f"{gap:.1f}"),
                ("max ÷ ideal", f"{top / ideal:.2f}" if mm else "–"), ("idle servers", f"{empty}")]
        new = self.counter(rows, (3.5, 2.6))
        self.counters[0].become(new)

    def script(self):
        hists, _ = simulate()
        self.hist = hist = hists[1]
        self.add(self.label("Load balancing: random choice, balls into bins", 26, color=WHITE).to_corner(UL, buff=0.3))
        bins = Bins(self, N, left=-6.6, base=-2.3, width=0.36, gap=0.07, unit=0.9)
        self.counters = [VGroup()]
        self.update_counters(0)
        self.add(bins.mobject, self.counters[0])
        labels = VGroup(*[self.label(f"{k + 1}", 11, color=GREY_B).move_to([bins.xs[k], -2.5, 0]) for k in range(N)])
        self.add(labels)

        self.caption("20 servers, the bins. The front end sends each request, a ball, to a server chosen at random", 6)
        self.drop_balls([bins], [hist], 0, 5, per_ball=0.45)
        self.drop_balls([bins], [hist], 5, 20, per_ball=0.25)
        m, ideal, top, gap = self.stats(hist[20])
        empty = sum(1 for x in hist[20] if x == 0)
        assert (top, empty) == (3, 8), (top, empty)
        self.caption(f"20 requests on 20 servers: ideally one each. The busiest server has {top}, {empty} servers have none", 6.5)
        loglog = math.log(N) / math.log(math.log(N))
        self.caption(f"In general, the maximum is about log n / log log n with high probability: {loglog:.1f} for n = 20", 6)
        self.finish_caption()

        self.caption("More requests: the scale shrinks so that 1000 requests fit", 4)
        self.play(FadeOut(labels))
        self.grow([bins], [hist], 20, 20, 1.5, unit0=0.9, unit1=0.075)
        self.grow([bins], [hist], 20, 100, 4)
        m, ideal, top, gap = self.stats(hist[100])
        assert (top, gap) == (9, 4), (top, gap)
        self.caption(f"m = 100: ideally {ideal:.0f} per server, the busiest has {top}: the gap is {gap:.0f}", 5)
        self.finish_caption()
        self.grow([bins], [hist], 100, 1000, 8)
        m, ideal, top, gap = self.stats(hist[1000])
        assert (top, gap) == (63, 13), (top, gap)
        self.caption(f"m = 1000: ideally {ideal:.0f}, the busiest has {top}: the gap is {gap:.0f}", 5)
        r20, r100, r1000 = [max(hist[k]) / (k / N) for k in (20, 100, 1000)]
        self.caption(f"Relative to the ideal, the imbalance shrinks: {r20:.1f} → {r100:.1f} → {r1000:.2f} times the ideal", 6)
        self.caption("But the gap keeps growing with m, roughly like √(m log n / n): 2 → 4 → 13", 6)
        self.caption("The busiest server, and with it the latency, gets worse the more load there is", 5)
        self.finish_caption()
        self.wait(1.5)


class PowerOfTwoChoices(BinsScene):
    """Same random numbers; d = 2 takes the less loaded of two random servers: the gap stays
    at 1 for m = 20, 100, 1000 while it grows for d = 1; d = 3 adds nothing visible."""
    ds = (1, 2)

    def update_counters(self, m):
        for p, d in enumerate(self.ds):
            mm, ideal, top, gap = self.stats(self.hists[p][m])
            rows = [("requests m", f"{mm}"), ("ideal m/n", f"{ideal:.1f}"),
                    ("busiest server", f"{top}"), ("gap: max − m/n", f"{gap:.1f}")]
            self.counters[p].become(self.counter(rows, (3.6, self.panel_top[p] - 0.25), size=15))

    def script(self):
        hists, cands = simulate()
        self.hists = [hists[1], hists[2]]
        self.add(self.label("Load balancing: the power of two choices", 26, color=WHITE).to_corner(UL, buff=0.3))
        self.panel_top = [3.0, -0.05]
        top = Bins(self, N, left=-6.6, base=0.55, width=0.3, gap=0.06, unit=0.55)
        bottom = Bins(self, N, left=-6.6, base=-2.5, width=0.3, gap=0.06, unit=0.55)
        panels = [top, bottom]
        heads = [self.label("d = 1: one server at random", 16, color=HPIYELLOW).move_to([-6.6, 3.0, 0], aligned_edge=LEFT),
                 self.label("d = 2: the less loaded of two random servers", 16, color=HPIYELLOW)
                 .move_to([-6.6, -0.05, 0], aligned_edge=LEFT)]
        self.counters = [VGroup(), VGroup()]
        self.update_counters(0)
        self.add(*[p.mobject for p in panels], *heads, *self.counters)

        self.caption("Same requests and the same random numbers in both rows", 4)
        self.caption("Below, the front end asks a second random server for its load and takes the less loaded one", 6)
        self.drop_balls(panels, self.hists, 0, 8, cands=cands, per_ball=0.4, show_cands=True)
        self.drop_balls(panels, self.hists, 8, 20, per_ball=0.22)
        g = [self.stats(h[20])[3] for h in self.hists]
        assert g == [2, 1], g
        self.caption(f"After 20 requests: the busiest server has {max(self.hists[0][20])} above, {max(self.hists[1][20])} below", 5)
        self.finish_caption()
        self.grow(panels, self.hists, 20, 20, 1.5, unit0=0.55, unit1=0.033)
        self.grow(panels, self.hists, 20, 100, 4)
        g = [self.stats(h[100])[3] for h in self.hists]
        assert g == [4, 1], g
        self.caption("m = 100: gap 4 above, 1 below", 3.5)
        self.finish_caption()
        self.grow(panels, self.hists, 100, 1000, 8)
        g = [self.stats(h[1000])[3] for h in self.hists]
        assert g == [13, 1], g
        self.caption("m = 1000: gap 13 above, still 1 below", 4)
        self.caption("With two choices, the gap is about log log n / log 2 and no longer depends on m", 5.5)
        self.finish_caption()

        # table: gaps for d = 1, 2, 3
        rows = [("", "m = 20", "m = 100", "m = 1000")]
        for d in (1, 2, 3):
            rows.append((f"d = {d}", *[f"{max(hists[d][m]) - m / N:.0f}" for m in (20, 100, 1000)]))
        assert rows[3][1:] == rows[2][1:], rows
        table = VGroup()
        for r, row in enumerate(rows):
            for c, cell in enumerate(row):
                table.add(self.label(cell, 17, color=GREY_B if r == 0 or c == 0 else WHITE)
                          .move_to([2.0 + 1.45 * c, 1.9 - 0.5 * r, 0]))
        frame = SurroundingRectangle(table, buff=0.25, color=GREY_D, corner_radius=0.08,
                                     fill_color=HPIBLACK, fill_opacity=0.95)
        gap_head = self.label("gap: busiest server − m/n", 15, color=GREY_B).next_to(frame, UP, 0.1)
        self.play(FadeOut(VGroup(*self.counters)), FadeIn(frame), FadeIn(table), FadeIn(gap_head))
        self.caption("A third choice brings no visible gain here: the big step is from one choice to two", 5.5)
        self.caption("Power of two choices: little extra work at the front end, much better balance", 5)
        self.finish_caption()
        self.wait(1.5)


# =====================================================================
# Scene A5: stale load information
# =====================================================================

import bisect
import heapq

NW, LAM, T_REP = 8, 0.9, 4.0    # workers, load per worker (one request per second each), report interval in s
SEED5, HORIZON5 = 29, 24.0      # seed 29: the report at 4 s shows exactly one idle worker (W6)
POLICIES = ("random", "least", "two")


def queue_sim(policy, T, horizon, seed, n=NW, lam=LAM, warmup=None):
    """Poisson arrivals (rate lam * n), exponential service (mean 1 s), FIFO queue per worker.
    The front end sees the queue lengths of the last report (every T seconds; T = 0: always fresh).
    random: any worker; least: least loaded per report (ties at random); two: the less loaded of
    two random workers per report. All policies use the same arrival and service times.
    warmup None: returns the trace (times, states, reports, arrivals); else the mean response
    time of the requests that arrive after warmup."""
    ra, rs, rp = random.Random(seed), random.Random(seed + 1000), random.Random(seed + 2000)
    q, board, deps, busy = [0] * n, [0] * n, [], [0.0] * n
    next_report = T if T > 0 else math.inf
    times, states, reports, arrivals, resp = [0.0], [tuple(q)], [(0.0, tuple(board))], [], []
    next_arr = ra.expovariate(lam * n)
    while True:
        t = min(next_arr, deps[0][0] if deps else math.inf, next_report)
        if t > horizon:
            break
        if t == next_report:
            board = q[:]
            reports.append((t, tuple(board)))
            next_report += T
            continue
        if deps and t == deps[0][0]:
            _, w = heapq.heappop(deps)
            q[w] -= 1
        else:
            view = q if T == 0 else board
            if policy == "random":
                w = rp.randrange(n)
            elif policy == "least":
                low = min(view)
                w = rp.choice([i for i in range(n) if view[i] == low])
            else:
                a, b = rp.sample(range(n), 2)
                w = a if view[a] <= view[b] else b
            busy[w] = max(t, busy[w]) + rs.expovariate(1.0)
            heapq.heappush(deps, (busy[w], w))
            q[w] += 1
            arrivals.append((t, w))
            if warmup is not None and t > warmup:
                resp.append(busy[w] - t)
            next_arr = t + ra.expovariate(lam * n)
        if warmup is None:
            times.append(t)
            states.append(tuple(q))
    return (times, states, reports, arrivals) if warmup is None else sum(resp) / len(resp)


def state_at(trace, t):
    times, states, reports, _ = trace
    return states[bisect.bisect_right(times, t) - 1]


def report_at(trace, t):
    reports = trace[2]
    return reports[bisect.bisect_right([r[0] for r in reports], t) - 1][1]


class StaleLoadInfo(BinsScene):
    """Workers report their queue lengths every 4 s. Least loaded per the report herds all
    requests onto the worker that looked idle; two random choices with the same old report stay
    well balanced. Then mean response time over the report interval (long runs):
    Mitzenmacher, "How useful is old information?", IEEE TPDS 2000."""
    unit = 0.18
    base = -2.2
    dot_time = 0.35                 # sim seconds a request needs from the front end to its worker
    colors = {"random": GREY_B, "least": HPIORANGE, "two": HPITEAL}
    heads = {"random": "random worker", "least": "least loaded (last report)",
             "two": "less loaded of two (last report)"}

    def panel(self, policy, left):
        width, gap = 0.38, 0.12
        p = {"policy": policy, "trace": self.traces[policy], "xs": [left + k * (width + gap) + width / 2 for k in range(NW)],
             "width": width, "count": None}
        cx = (p["xs"][0] + p["xs"][-1]) / 2
        p["cx"] = cx
        right = p["xs"][-1] + width / 2
        p["head"] = self.label(self.heads[policy], 16, color=self.colors[policy]).move_to([cx, 2.78, 0])
        p["fe"] = RoundedRectangle(corner_radius=0.06, width=0.9, height=0.34, color=GREY_B, stroke_width=2)
        p["fe"].move_to([cx, 2.0, 0])
        p["fe_label"] = self.label("FE", 13, color=WHITE).move_to(p["fe"])
        p["floor"] = Line([left - 0.1, self.base, 0], [right + 0.1, self.base, 0], color=GREY_C, stroke_width=2)
        p["bars"] = VGroup(*[Rectangle(width=width, height=1, stroke_width=0, fill_color=HPIBLUE, fill_opacity=1)
                             for _ in range(NW)])
        p["outlines"] = VGroup(*[Rectangle(width=width + 0.08, height=1, stroke_color=HPIYELLOW, stroke_width=2.5,
                                           fill_opacity=0) for _ in range(NW)])
        p["names"] = VGroup(*[self.label(f"{k + 1}", 11, color=GREY_B).move_to([x, self.base - 0.2, 0])
                              for k, x in enumerate(p["xs"])])
        p["counter"] = VGroup()
        p["dots"] = VGroup()
        if policy == "random":          # random choice does not use the reports
            p["outlines"].set_stroke(opacity=0)
        p["all"] = VGroup(p["head"], p["fe"], p["fe_label"], p["floor"], p["bars"], p["outlines"], p["names"],
                          p["counter"], p["dots"])
        return p

    def refresh(self, _=None):
        t = self.clock.get_value()
        for p in self.panels:
            q = state_at(p["trace"], t)
            board = report_at(p["trace"], t)
            for i in range(NW):
                h = max(q[i] * self.unit, 0.002)
                p["bars"][i].stretch_to_fit_height(h).move_to([p["xs"][i], self.base + h / 2, 0])
                p["bars"][i].set_fill(opacity=1 if q[i] else 0)
                hb = max(board[i] * self.unit, 0.03)
                p["outlines"][i].stretch_to_fit_height(hb).move_to([p["xs"][i], self.base + hb / 2, 0])
            total = sum(q)
            if total != p["count"]:
                p["count"] = total
                p["counter"].become(self.label(f"waiting: {total}", 15, color=WHITE).move_to([p["cx"], 2.42, 0]))
            dots = []
            arr = p["trace"][3]
            k = bisect.bisect_right(arr, (t, NW))
            while k > 0 and arr[k - 1][0] > t - self.dot_time:
                ta, w = arr[k - 1]
                a = (t - ta) / self.dot_time
                start = np.array([p["cx"], 1.8, 0])
                end = np.array([p["xs"][w], self.base + q[w] * self.unit + 0.1, 0])
                dots.append(Circle(0.06, color=WHITE, fill_color=WHITE, fill_opacity=1).move_to(start + a * (end - start)))
                k -= 1
            p["dots"].submobjects = dots
        frac = (t % T_REP) / T_REP
        w = max(frac * self.bar_width, 0.001)
        self.progress.stretch_to_fit_width(w).move_to(self.bar_frame.get_left(), aligned_edge=LEFT)

    def run_to(self, t1, run_time, caps=()):
        """Sim time to t1 in run_time seconds; the captions run one after the other meanwhile"""
        t0 = self.clock.get_value()
        rate = (t1 - t0) / run_time
        left, now = run_time, t0
        for text, dur in caps:
            self.caption(text, dur)
            d = min(dur, left)
            if d > 1e-6:
                now += rate * d
                self.play(self.clock.animate.set_value(now), run_time=d, rate_func=linear)
                left -= d
        if left > 1e-6:
            self.play(self.clock.animate.set_value(t1), run_time=left, rate_func=linear)

    def script(self):
        self.traces = {p: queue_sim(p, T_REP, HORIZON5, SEED5) for p in POLICIES}
        least = self.traces["least"]
        r4 = report_at(least, 4.0)
        assert r4.count(0) == 1 and r4.index(0) == 5, r4
        assert state_at(least, 8.0 - 1e-9)[5] == 21, state_at(least, 8.0 - 1e-9)
        totals = {p: sum(state_at(self.traces[p], HORIZON5)) for p in POLICIES}
        assert (totals["random"], totals["least"], totals["two"]) == (36, 49, 23), totals

        self.add(self.label("Load balancing: old load information", 26, color=WHITE).to_corner(UL, buff=0.3))
        self.clock = ValueTracker(0.0)
        self.bar_width = 1.6
        self.bar_frame = Rectangle(width=self.bar_width, height=0.14, color=GREY_C, stroke_width=1.5).move_to([5.6, 3.25, 0])
        self.progress = Rectangle(width=self.bar_width, height=0.14, stroke_width=0, fill_color=HPIYELLOW, fill_opacity=0.8)
        report_label = self.label("next load report", 14, color=HPIYELLOW).next_to(self.bar_frame, LEFT, 0.15)
        self.time_label = VGroup()
        self.panels = [self.panel(p, left) for p, left in zip(POLICIES, (-6.55, -1.9, 2.75))]
        self.add(self.bar_frame, self.progress, report_label, *[p["all"] for p in self.panels])
        legend = VGroup(Rectangle(width=0.2, height=0.2, stroke_width=0, fill_color=HPIBLUE, fill_opacity=1),
                        self.label("queue at the worker", 13, color=GREY_B),
                        Rectangle(width=0.2, height=0.2, stroke_color=HPIYELLOW, stroke_width=2.5),
                        self.label("as in the last report", 13, color=GREY_B)).arrange(RIGHT, buff=0.12)
        legend[2].shift(RIGHT * 0.3)
        legend[3].shift(RIGHT * 0.3)
        legend.move_to([-6.55, 3.25, 0], aligned_edge=LEFT)
        self.add(legend)
        # the updater must sit on the mobjects it changes: the Cairo renderer draws mobjects
        # without updaters once per play() as a static background (they would freeze)
        live = VGroup(*[VGroup(p["bars"], p["outlines"], p["counter"], p["dots"]) for p in self.panels], self.progress)
        live.add_updater(self.refresh)
        self.add(live)
        self.refresh()

        self.run_to(T_REP, 12, [
            ("8 workers, each handles about one request per second. 7.2 requests arrive per second: 90 % load", 6),
            ("Three front ends, the same requests: random, least loaded, less loaded of two random workers", 6)])
        self.caption("Every 4 s, the workers report their queue lengths (yellow). Until the next one, the front end knows nothing newer", 7)
        mark = self.label("looks idle", 13, color=HPIYELLOW).move_to([self.panels[1]["xs"][5], self.base - 0.45, 0])
        self.play(FadeIn(mark))
        self.finish_caption()
        self.run_to(8.0, 12, [
            ("Middle: in the report, worker 6 is the only idle one. So every request goes to worker 6", 6.5),
            ("Until the next report: all requests herd onto the same worker", 5.5)])
        self.play(FadeOut(mark))
        n6 = state_at(least, 8.0 - 1e-9)[5]
        self.caption(f"At the next report, worker 6 has {n6} requests waiting. Now six workers look idle", 6)
        self.finish_caption()
        self.run_to(HORIZON5, 22, [
            ("Right: two random workers, the less loaded per the same old report. No herd", 6),
            ("The counters: all waiting requests. By Little's law, they grow with the mean response time", 6.5),
            ("The herd moves from report to report: whatever looked emptiest gets everything", 6)])
        self.caption(f"After 24 s: {totals['random']} waiting with random choice, {totals['least']} with least loaded, "
                     f"{totals['two']} with two choices", 6)
        self.finish_caption()

        # mean response time over the report interval, long runs
        Ts = (0, 0.5, 1, 2, 4, 8)
        seeds, horizon, warm = (1, 2, 3), 10000.0, 100.0
        mean = lambda p, T: sum(queue_sim(p, T, horizon, s, warmup=warm) for s in seeds) / len(seeds)
        rnd = mean("random", 0)
        curves = {"random": [rnd] * len(Ts), "least": [mean("least", T) for T in Ts], "two": [mean("two", T) for T in Ts]}
        L, Two = curves["least"], curves["two"]
        assert L[0] < Two[0] < rnd, curves
        assert abs(L[4] - rnd) < 0.15 * rnd, curves
        assert L[5] > 1.5 * rnd and Two[5] < 0.6 * rnd, curves

        live.clear_updaters()
        self.play(FadeOut(VGroup(*[p["all"] for p in self.panels], legend, self.bar_frame, self.progress, report_label)))
        ax = Axes(x_range=[0, 8, 1], y_range=[0, 20, 5], x_length=8.5, y_length=4.6, tips=False,
                  axis_config={"color": GREY_C, "stroke_width": 2, "include_ticks": True}).move_to([-0.6, 0.45, 0])
        ticks = VGroup(*[self.label(f"{x}", 13, color=GREY_B).next_to(ax.c2p(x, 0), DOWN, 0.15) for x in (0, 1, 2, 4, 8)],
                       *[self.label(f"{y}", 13, color=GREY_B).next_to(ax.c2p(0, y), LEFT, 0.15) for y in (5, 10, 15, 20)])
        xl = self.label("report interval in s (0: always fresh)", 15, color=GREY_B).next_to(ax.c2p(4, 0), DOWN, 0.55)
        yl = self.label("mean response time in s", 15, color=GREY_B).next_to(ax.c2p(0, 20), UP, 0.2).align_to(ax, LEFT)
        self.caption("Long runs for several report intervals: mean response time per request", 5)
        self.play(Create(ax), FadeIn(ticks), FadeIn(xl), FadeIn(yl))
        lines = {}
        for p in POLICIES:
            pts = [ax.c2p(T, min(v, 20)) for T, v in zip(Ts, curves[p])]
            lines[p] = VGroup(VMobject(color=self.colors[p], stroke_width=4).set_points_as_corners(pts),
                              *[Dot(pt, radius=0.06, color=self.colors[p]) for pt in pts])
        names = {"random": "random", "least": "least loaded", "two": "two choices"}
        tags = {p: self.label(names[p], 15, color=self.colors[p]).next_to(ax.c2p(8, min(curves[p][-1], 20)), RIGHT, 0.2)
                for p in POLICIES}
        self.play(Create(lines["random"]), FadeIn(tags["random"]))
        self.play(Create(lines["least"]), FadeIn(tags["least"]), run_time=1.5)
        self.caption(f"Fresh information: least loaded is best ({L[0]:.1f} s). Reports every 4 s: as bad as random, "
                     f"every 8 s: much worse ({L[5]:.0f} s)", 7.5)
        self.finish_caption()
        self.play(Create(lines["two"]), FadeIn(tags["two"]), run_time=1.5)
        self.caption(f"Two choices: a bit worse with fresh information, but old information hurts much less "
                     f"({Two[5]:.1f} s at 8 s)", 6.5)
        self.caption("With stale load data, keep some randomness (Mitzenmacher, IEEE TPDS 2000)", 5.5)
        self.finish_caption()
        self.wait(1.5)
