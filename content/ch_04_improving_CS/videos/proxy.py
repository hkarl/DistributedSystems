"""Proxy and caching videos for ch_04, section "Simple caching".

Scene plan: ch04_scenes.org (part B). Builds on the box participants of lb.py and on
../../templates/videos/dsscene.py (messages as events in sim time, MSC).

Render (480p while scenes change; -qh only for the final version):
    manim -ql proxy.py ProxyLatency ProxyLatencyMSC CacheConsistency CacheConsistencyMSC ForwardReverseProxy
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/proxy/480p15
"""
from manim import *

from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent))
from lb import BoxScene, RoundMSC, REQ, RESP, CTRL
from dsscene import *

MS_LONG = 100           # one way, Europe - US, in ms
NEAR = 0.25             # client - proxy: 25 ms


class ProxyScene(BoxScene):
    """Boxes plus: latency in ms from sim time, short notes at a box, an info panel"""
    msg_time = 2.0
    msg_size = 15
    box_size = 19
    addr_size = 13
    split = False
    msc_speed = 0.85

    def ms(self, t0, t1):
        return round((t1 - t0) / self.msg_time * MS_LONG)

    def flash(self, name, text, color, direction=UP, hold=1.0):
        """Short note at a box (cache hit, miss, ...)"""
        t = self.label(text, 16, color=color).next_to(self.nodes[name], direction, 0.12)
        self.play(FadeIn(t, scale=1.3), run_time=0.4)
        self.wait(hold)
        self.play(FadeOut(t), run_time=0.3)

    def link(self, a, b, text, side=UP):
        pa, pb = self.nodes[a].get_center(), self.nodes[b].get_center()
        line = DashedLine(pa, pb, dash_length=0.06, color=GREY_D, stroke_width=1.5)
        t = self.label(text, 13, color=GREY_C).next_to(line.get_center(), side, 0.08)
        return VGroup(line, t)

    def msc_setup(self, names, top, step=0.45, left=-6.2, right=6.9):
        self.msc = RoundMSC(self, names, top=top, step=step, left=left, right=right,
                            speed=self.msc_speed, label_size=13)
        self.add(self.msc.mobject, self.label("time →", 13, color=GREY_B).next_to([right, top, 0], UP + LEFT, 0.12))

    def msc_note(self, name, text, color):
        if self.msc:
            t = self.msc.text(name, text, color)
            self.play(FadeIn(t), run_time=0.3)


# =====================================================================
# Scene B1: a proxy close to the clients
# =====================================================================

class ProxyLatency(ProxyScene):
    """Miss: the long way twice; hit: only the short way. The origin sees one request."""

    def panel(self):
        x, y = (1.2, 3.1) if not self.split else (3.6, 3.2)
        self.panel_pos = np.array([x, y, 0])
        self.counts = VGroup()
        self.lat_rows = VGroup()
        self.n_clients = self.n_origin = 0
        self.update_counts()
        return VGroup(self.counts, self.lat_rows)

    def update_counts(self):
        rows = VGroup(self.label(f"requests from clients: {self.n_clients}", 15, color=WHITE),
                      self.label(f"requests at the origin: {self.n_origin}", 15, color=WHITE)
                      ).arrange(DOWN, aligned_edge=LEFT, buff=0.1).move_to(self.panel_pos, aligned_edge=UL)
        if len(self.counts):
            self.counts.become(rows)
        else:
            self.counts.add(*rows)

    def latency_row(self, text, color):
        t = self.label(text, 15, color=color)
        anchor = self.lat_rows[-1] if len(self.lat_rows) else self.counts
        t.next_to(anchor, DOWN, 0.12 if len(self.lat_rows) else 0.3, aligned_edge=LEFT)
        self.lat_rows.add(t)
        self.play(FadeIn(t, shift=RIGHT * 0.1), run_time=0.4)

    def request(self, client, n_show=True):
        """One request for /news through the proxy; returns (ms, hit)"""
        t0 = self.sim_time
        self.n_clients += 1
        self.update_counts()
        self.hop(client, "Proxy", ["GET /news"], REQ, delay=NEAR)
        hit = self.cached
        if n_show:
            self.flash("Proxy", "hit" if hit else "miss", HPIGREEN if hit else HPIRED, UP, hold=0.6)
        if not hit:
            self.n_origin += 1
            self.update_counts()
            self.hop("Proxy", "Origin", ["GET /news"], REQ, delay=1.0)
            self.hop("Origin", "Proxy", ["200 /news"], RESP, delay=1.0)
            self.cached = True
            self.play(FadeIn(self.entry, shift=DOWN * 0.1))
        self.hop("Proxy", client, ["/news"], RESP, delay=NEAR)
        return self.ms(t0, self.sim_time), hit

    def script(self):
        self.setup_boxes()
        self.title("Caching: a proxy close to the clients", 22)
        if self.split:
            pos = dict(C1=(-6.0, 2.85), C2=(-6.0, 1.35), Proxy=(-3.4, 2.1), Origin=(2.0, 2.1))
        else:
            pos = dict(C1=(-6.0, 1.7), C2=(-6.0, -1.3), Proxy=(-3.0, 0.2), Origin=(4.8, 0.2))
        self.add(self.box("C1", "Europe", pos["C1"], label="Client 1"),
                 self.box("C2", "Europe", pos["C2"], label="Client 2"),
                 self.box("Proxy", "Europe, e.g. at HPI", pos["Proxy"]),
                 self.box("Origin", "news.bla.com, US", pos["Origin"]))
        self.add(self.link("C1", "Proxy", "25 ms", UP + RIGHT * 0.3), self.link("C2", "Proxy", "25 ms", DOWN + RIGHT * 0.3),
                 self.link("Proxy", "Origin", "100 ms one way", UP))
        for n in ("C1", "C2", "Proxy", "Origin"):
            self.bring_to_front(self.nodes[n])
        self.cached = False
        self.entry = self.label("cache: /news", 14, color=HPIYELLOW).next_to(self.addr["Proxy"], DOWN, 0.1)
        self.add(self.panel())
        if self.split:
            self.msc_setup(["C1", "C2", "Proxy", "Origin"], top=0.35, step=0.5)

        self.caption("Clients in Europe, the origin server in the US: 100 ms one way. A proxy close by: 25 ms", 6)
        self.caption("Client 1 asks the proxy for /news. The proxy has no copy yet: a miss", 4.5)
        ms, hit = self.request("C1")
        assert (ms, hit) == (250, False), (ms, hit)
        self.latency_row(f"Client 1: {ms} ms (miss)", HPIRED)
        self.caption("The proxy fetched the page from the origin, the long way twice, and kept a copy", 5)
        self.finish_caption()

        self.caption("Client 2 asks for the same page: a hit. The long way is gone", 4.5)
        ms, hit = self.request("C2")
        assert (ms, hit) == (50, True), (ms, hit)
        self.latency_row(f"Client 2: {ms} ms (hit)", HPIGREEN)
        self.finish_caption()

        self.caption("More requests for /news: all hits. The origin has seen only the first one", 5)
        for c in ("C1", "C2", "C1", "C2"):
            self.request(c, n_show=False)
            self.pass_time(0.2)
        assert (self.n_clients, self.n_origin) == (6, 1)
        self.caption("Shorter latency for the clients. Less load on the origin and the long link, e.g. in a flash crowd", 6.5)
        self.caption("But the origin may change the page meanwhile: is the copy still correct? Next: cache consistency", 6)
        self.finish_caption()
        if self.msc:
            print(f"MSC used up to x = {self.msc.clock:.2f} of {self.msc.right}")
        self.wait(1.5)


class ProxyLatencyMSC(ProxyLatency):
    split = True
    msc_speed = 1.15
    box_size = 16
    addr_size = 12
    msg_size = 13


# =====================================================================
# Scene B2: three ways to keep the copy consistent
# =====================================================================

class CacheConsistency(ProxyScene):
    """Timeout (Squid heuristic), validation (If-Modified-Since / 304), invalidation by the
    origin (one invalidation lost): stale answers, contacts with the origin, state at the origin."""
    msc_speed = 0.95
    tsize = 14

    def tally(self):
        heads = ["", "timeout", "validate", "push"]
        self.rows = ["stale answers", "origin contacted", "state at origin"]
        if self.split:
            self.col_x, top, self.row_h = [1.5, 4.05, 5.35, 6.6], 3.55, 0.36
        else:
            self.col_x, top, self.row_h = [0.4, 3.5, 4.95, 6.4], 3.3, 0.42
        self.row_y = [top - self.row_h * (k + 1) for k in range(len(self.rows))]
        g = VGroup()
        for x, h in zip(self.col_x[1:], heads[1:]):
            g.add(self.label(h, self.tsize, color=GREY_B).move_to([x, top, 0]))
        for y, r in zip(self.row_y, self.rows):
            g.add(self.label(r, self.tsize, color=GREY_B).move_to([self.col_x[0], y, 0], aligned_edge=LEFT))
        g.add(Line([self.col_x[0], top - 0.18, 0], [7.05, top - 0.18, 0], color=GREY_D, stroke_width=1.5))
        return g

    def fill(self, col, values, colors):
        mobs = [self.label(v, self.tsize, color=c).move_to([self.col_x[col], y, 0])
                for v, c, y in zip(values, colors, self.row_y)]
        r = Rectangle(width=1.35, height=self.row_h * (len(self.rows) + 1), stroke_width=0,
                      fill_color=HPIYELLOW, fill_opacity=0.12)
        r.move_to([self.col_x[col], (self.row_y[0] + self.row_y[-1]) / 2 + self.row_h / 2, 0])
        anims = [FadeIn(m) for m in mobs]
        if getattr(self, "col_mark", None) is None:
            self.col_mark = r
            anims.append(FadeIn(r))
        else:
            anims.append(self.col_mark.animate.move_to(r))
        self.play(*anims)

    # ---- small state displays
    def set_text(self, attr, text, anchor, color=GREY_B, size=13, direction=DOWN, buff=0.08, animate=True):
        new = self.label(text, size, color=color).next_to(anchor, direction, buff)
        old = getattr(self, attr, None)
        if old is None:
            setattr(self, attr, new)
            if animate:
                self.play(FadeIn(new))
            else:
                self.add(new)
        elif animate:
            self.play(Transform(old, new))
        else:
            old.become(new)

    def clock(self, text, animate=True):
        new = self.label(f"time {text}", 16, color=WHITE).move_to(self.clock_pos)
        if getattr(self, "clock_mob", None) is None:
            self.clock_mob = new
            self.add(new)
        elif animate:
            self.play(Transform(self.clock_mob, new), run_time=0.5)
        else:
            self.clock_mob.become(new)

    def entry(self, proxy, text, color=HPIYELLOW, animate=True):
        self.set_text(f"entry_{proxy}", text, self.nodes[proxy], color=color, animate=animate)

    def origin_state(self, text, animate=True):
        self.set_text("origin_mob", text, self.addr["Origin"], color=WHITE, animate=animate)

    def new_round(self, title):
        anims = self.msc.clear() if self.msc else []
        head = self.label(title, 16, color=HPIYELLOW).next_to(self.title_mob, DOWN, 0.12, aligned_edge=LEFT)
        if getattr(self, "round_head", None) is None:
            self.round_head = head
            anims.append(FadeIn(head))
        else:
            anims.append(Transform(self.round_head, head))
        self.play(*anims)

    def change_origin(self):
        self.clock("13:00")
        self.origin_state("/news: v2, modified 13:00")
        self.play(Indicate(self.origin_mob, color=HPIORANGE))
        if self.msc:
            self.play(self.msc.mark("Origin", "commit", HPIORANGE))
            self.msc_note("Origin", "v2", HPIORANGE)

    def serve(self, proxy, client, version, stale=False):
        self.hop(proxy, client, [f"/news {version}"], RESP, delay=NEAR)
        if stale:
            self.flash(client, "stale!", HPIRED, UP, hold=0.8)
            self.msc_note(client, "stale", HPIRED)

    def script(self):
        self.setup_boxes()
        self.title_mob = self.title("Caching: keeping the copies consistent", 22)
        if self.split:
            pos = dict(C1=(-6.3, 2.5), P1=(-3.2, 2.5), C2=(-6.3, 1.05), P2=(-3.2, 1.05), Origin=(0.6, 1.75))
            self.clock_pos = np.array([-1.6, 3.25, 0])
        else:
            pos = dict(C1=(-6.1, 1.6), P1=(-2.8, 1.6), C2=(-6.1, -1.3), P2=(-2.8, -1.3), Origin=(3.6, 0.15))
            self.clock_pos = np.array([-1.1, 3.25, 0])
        self.add(self.box("C1", "", pos["C1"], label="Client 1"), self.box("P1", "", pos["P1"], label="Proxy 1"),
                 self.box("C2", "", pos["C2"], label="Client 2"), self.box("P2", "", pos["P2"], label="Proxy 2"),
                 self.box("Origin", "news.bla.com", pos["Origin"]))
        self.add(self.tally())
        if self.split:
            self.msc_setup(["C1", "P1", "C2", "P2", "Origin"], top=-0.15, step=0.42)

        self.caption("Proxy 1 cached /news at 12:00. At 13:00 the origin changes the page", 5)
        self.caption("How does the proxy notice? Three ways, each with the same story", 4.5)

        # ---- 1: timeout
        self.new_round("1: timeout")
        self.clock("12:00")
        self.origin_state("/news: v1, modified 02:00")
        self.entry("P1", "/news v1, fresh until 14:00")
        self.caption("Squid's rule: fresh for 20 % of the page's age when it was cached", 5)
        self.caption("Modified at 02:00, cached at 12:00: 10 h old, so fresh for 2 h, until 14:00", 5.5)
        self.finish_caption()
        self.clock("12:30")
        self.caption("12:30: the copy is fresh, the proxy answers at once", 4)
        self.hop("C1", "P1", ["GET /news"], REQ, delay=NEAR)
        self.serve("P1", "C1", "v1")
        self.finish_caption()
        self.change_origin()
        self.clock("13:30")
        self.caption("13:30: the copy is still fresh by its timeout. The client gets the old page", 5)
        self.hop("C1", "P1", ["GET /news"], REQ, delay=NEAR)
        self.serve("P1", "C1", "v1", stale=True)
        self.finish_caption()
        self.clock("14:30")
        self.caption("14:30: the copy has expired. The proxy fetches the page again", 4.5)
        self.hop("C1", "P1", ["GET /news"], REQ, delay=NEAR)
        self.hop("P1", "Origin", ["GET /news"], REQ)
        self.hop("Origin", "P1", ["200 /news v2"], RESP)
        self.entry("P1", "/news v2, fresh until …")
        self.serve("P1", "C1", "v2")
        self.caption("No messages for consistency at all, but stale answers until the timeout", 5)
        self.fill(1, ["until timeout", "on expiry", "none"], [HPIRED, WHITE, WHITE])
        self.finish_caption()

        # ---- 2: validation
        self.new_round("2: validate on every request")
        self.clock("12:00", animate=False)
        self.origin_state("/news: v1, modified 02:00")
        self.entry("P1", "/news v1, modified 02:00")
        self.clock("12:30")
        self.caption("Now the proxy asks the origin on every request: modified since 02:00?", 5)
        self.hop("C1", "P1", ["GET /news"], REQ, delay=NEAR)
        self.hop("P1", "Origin", ["GET /news", "If-Modified-Since: 02:00"], CTRL)
        self.hop("Origin", "P1", ["304 Not Modified"], CTRL)
        self.serve("P1", "C1", "v1")
        self.caption("\"304 Not Modified\": a small answer, no page. The proxy sends its copy", 5)
        self.finish_caption()
        self.change_origin()
        self.clock("13:30")
        self.caption("13:30: same question; this time the origin sends the new page", 4.5)
        self.hop("C1", "P1", ["GET /news"], REQ, delay=NEAR)
        self.hop("P1", "Origin", ["GET /news", "If-Modified-Since: 02:00"], CTRL)
        self.hop("Origin", "P1", ["200 /news v2"], RESP)
        self.entry("P1", "/news v2, modified 13:00")
        self.serve("P1", "C1", "v2")
        self.caption("Never stale. But every request waits for a round trip to the origin, only the page itself is saved", 6.5)
        self.fill(2, ["none", "every request", "none"], [HPIGREEN, HPIRED, WHITE])
        self.finish_caption()

        # ---- 3: invalidation by the origin
        self.new_round("3: the origin pushes invalidations")
        self.clock("12:00", animate=False)
        self.origin_state("/news: v1, copies at P1, P2")
        self.entry("P1", "/news v1")
        self.entry("P2", "/news v1")
        self.caption("The origin remembers which proxies have a copy: Proxy 1 and Proxy 2", 5)
        self.finish_caption()
        self.clock("12:30")
        self.hop("C1", "P1", ["GET /news"], REQ, delay=NEAR)
        self.serve("P1", "C1", "v1")
        self.clock("13:00")
        self.origin_state("/news: v2, copies at P1, P2")
        self.play(Indicate(self.origin_mob, color=HPIORANGE))
        if self.msc:
            self.play(self.msc.mark("Origin", "commit", HPIORANGE))
        self.caption("13:00: on the change, the origin tells both proxies. The message to Proxy 2 is lost", 5.5)
        f1 = self.post(self.packet(["invalidate /news"], CTRL), "Origin", "P1", kind="inv")
        self.post(self.packet(["invalidate /news"], CTRL), "Origin", "P2", kind="inv", lose=True)
        self.run()
        self.entry("P1", "(no copy)", color=GREY_B)
        self.origin_state("/news: v2, copies at P2")
        self.finish_caption()
        self.clock("13:30")
        self.caption("13:30: Proxy 1 has no copy and fetches the new page", 4)
        self.hop("C1", "P1", ["GET /news"], REQ, delay=NEAR)
        self.hop("P1", "Origin", ["GET /news"], REQ)
        self.hop("Origin", "P1", ["200 /news v2"], RESP)
        self.entry("P1", "/news v2")
        self.origin_state("/news: v2, copies at P1, P2")
        self.serve("P1", "C1", "v2")
        self.finish_caption()
        self.caption("Client 2 asks Proxy 2. It never heard of the change", 4)
        self.hop("C2", "P2", ["GET /news"], REQ, delay=NEAR)
        self.serve("P2", "C2", "v1", stale=True)
        self.caption("Stale only if an invalidation is lost. But the origin keeps state per copy and sends per change", 6.5)
        self.fill(3, ["if msg lost", "per change", "per copy"], [HPIORANGE, WHITE, HPIRED])
        self.finish_caption()

        self.caption("In practice combined: invalidation or validation, plus a timeout as safety net", 5.5)
        self.caption("The read/write ratio decides: rarely changed, often read pages favour timeouts and pushes", 6)
        self.finish_caption()
        if self.msc:
            print(f"MSC used up to x = {self.msc.clock:.2f} of {self.msc.right}")
        self.wait(1.5)


class CacheConsistencyMSC(CacheConsistency):
    split = True
    msc_speed = 1.2
    box_size = 15
    addr_size = 11
    msg_size = 12
    tsize = 13


# =====================================================================
# Scene B3: forward and reverse proxy
# =====================================================================

class ForwardReverseProxy(ProxyScene):
    """Same mechanism on either side: a forward proxy in the clients' network, a reverse proxy
    in the servers' network (= LB solution 1). X-Forwarded-For tells the server the client."""
    msg_time = 1.4
    msg_size = 14
    box_size = 18

    def region(self, names, text):
        g = VGroup(*[self.nodes[n] for n in names], *[self.addr[n] for n in names])
        r = DashedVMobject(SurroundingRectangle(g, buff=0.3, corner_radius=0.15), num_dashes=70)
        r.set_stroke(GREY_C, 1.5)
        t = self.label(text, 13, color=GREY_B).next_to(r, DOWN, 0.06, aligned_edge=RIGHT)
        return VGroup(r, t)

    def script(self):
        self.setup_boxes()
        self.title("Forward and reverse proxy", 22)
        self.add(DashedLine([0, 3.0, 0], [0, -2.5, 0], dash_length=0.08, color=GREY_D, stroke_width=1.5))
        self.add(self.label("forward proxy: acts for the clients", 17, color=HPIYELLOW).move_to([-3.6, 3.15, 0]),
                 self.label("reverse proxy: acts for the servers", 17, color=HPIYELLOW).move_to([3.6, 3.15, 0]))
        self.add(self.box("C", "5.6.7.8", (-5.2, 2.2), label="Client"),
                 self.box("FP", "1.2.3.4", (-5.2, 0.15), label="Proxy"),
                 self.box("S", "9.9.9.9, bla.com", (-2.0, -1.9), label="Server"),
                 self.box("C'", "6.7.8.9", (2.0, 2.2), label="Client"),
                 self.box("RP", "1.2.3.2, web.bla.com", (3.6, 0.15), label="Proxy"),
                 self.box("W1", "1.2.3.101", (2.4, -1.9)),
                 self.box("W2", "1.2.3.102", (5.2, -1.9)))
        left = self.region(["C", "FP"], "clients' network, e.g. HPI")
        right = self.region(["RP", "W1", "W2"], "servers' network, bla.com")

        self.caption("Left: the proxy belongs to the clients' network. The client knows it and sends every request to it", 6)
        self.play(Create(left[0]), FadeIn(left[1]))
        self.hop("C", "FP", ["GET http://bla.com/", "from 5.6.7.8"], REQ)
        self.caption("Towards the server, the proxy acts as the client: the request comes from the proxy's address", 6)
        fl = self.hop("FP", "S", ["GET /", "from 1.2.3.4", "X-Forwarded-For: 5.6.7.8"], REQ)
        self.caption("The server sees 1.2.3.4. The header X-Forwarded-For names the real client", 5)
        note = self.label("sender: 1.2.3.4, client: 5.6.7.8", 14, color=HPIYELLOW).next_to(self.addr["S"], DOWN, 0.08)
        self.play(FadeIn(note))
        self.hop("S", "FP", ["page"], RESP)
        self.hop("FP", "C", ["page"], RESP)
        self.caption("Typical: web caches and filters of a company, a university, an ISP", 4.5)
        self.finish_caption()

        self.caption("Right: the proxy belongs to the servers' network. For the client it simply is web.bla.com", 6)
        self.play(Create(right[0]), FadeIn(right[1]))
        self.hop("C'", "RP", ["GET /cart", "to web.bla.com"], REQ)
        self.caption("Towards the workers, the proxy acts as the client. That is LB solution 1: the front end", 6)
        self.hop("RP", "W2", ["GET /cart", "X-Forwarded-For: 6.7.8.9"], REQ)
        self.hop("W2", "RP", ["page, 80 kB"], RESP)
        self.caption("It may change the content on the way, e.g. compress it, or terminate TLS", 5)
        self.hop("RP", "C'", ["page, gzip: 20 kB"], RESP)
        self.caption("Technically the same mechanism. The difference is whom the proxy works for", 5)
        self.finish_caption()
        self.wait(1.5)
