"""Web client/server videos for ch_02: the JavaScript event loop, HTTP/1.1 vs. HTTP/2,
HTTP/2 vs. HTTP/3, polling vs. long polling vs. WebSocket, SOP/CORS with preflight, cookies
and server-side sessions.

Scene plan: web_scenes.org (scenes 1-5; scene 2 as two videos). Requests blue, replies teal,
blocked or wrong red, allowed or delivered green. Times come from the small models below and
are asserted.

Render (480p while scenes change; -qh only for the final version):
    manim -ql web.py EventLoop HttpMultiplexing Http2VsHttp3 PollingVsPush CorsPreflight CookieSession
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/web/480p15
"""
from manim import *

from pathlib import Path
import base64
import hashlib
import sys

HERE = Path(__file__).parent
sys.path.append(str(HERE.parent.parent / "ch_07_mcast_ncs" / "videos"))
sys.path.append(str(HERE.parent.parent / "ch_12_distTransactions" / "videos"))
from spacetime import *                 # noqa: E402,F403
from transactions import TxScene        # noqa: E402

REQ, REPLY, BAD, GOOD, WORK = HPIBLUE, HPITEAL, HPIRED, HPIGREEN, HPIORANGE
HS, HTML_C, SLOW, FAST = GREY_B, HPILILAC, HPIORANGE, HPIBLUE


# =====================================================================
# Models
# =====================================================================

# --- scene 1: event loop (ms) ---
MAIN_END = 20                       # the main script registers a timer and a fetch, then ends
FETCH_AT, FETCH_CB = 120, 15        # response arrives, its callback runs 15 ms
CLICK_AT, CLICK_CB = 450, 200       # a click handler computes for 200 ms
TIMER_DUE, TIMER_CB = 500, 10       # setTimeout(cb1, 500)
TIMER_RUNS = max(TIMER_DUE, CLICK_AT + CLICK_CB)
assert (TIMER_RUNS, TIMER_RUNS - TIMER_DUE) == (650, 150)
THREAD = [("main", 0, MAIN_END, GREY_B), ("onData", FETCH_AT, FETCH_AT + FETCH_CB, REPLY),
          ("onClick", CLICK_AT, CLICK_AT + CLICK_CB, WORK), ("cb1", TIMER_RUNS, TIMER_RUNS + TIMER_CB, HPIYELLOW)]

# second sequence: events pile up in the queue while a callback runs (name, ready at, runs for, colour)
BURST = [("onClick", 0, 80, WORK), ("onData", 10, 30, REPLY), ("onKey", 30, 20, HPILILAC), ("cb2", 50, 10, HPIYELLOW)]


def fifo(events):
    """One thread, FIFO queue, every callback runs to completion: (name, ready, start, end, colour)"""
    out, free = [], 0
    for name, ready, dur, color in events:
        start = max(ready, free)
        free = start + dur
        out.append((name, ready, start, free, color))
    return out


BURST_RUN = fifo(BURST)
assert [(s, e) for _, _, s, e, _ in BURST_RUN] == [(0, 80), (80, 110), (110, 130), (130, 140)]
assert [s - r for _, r, s, _, _ in BURST_RUN] == [0, 70, 80, 80]

# --- scene 2: page load (ms) ---
RTT, SETUP, TX = 50, 100, 10        # round trip, TCP + TLS 1.3 handshakes, transfer per resource
PROC = [200, 0, 0, 0, 0, 0]         # server time of resources 1..6; resource 1 is slow
HTML_DONE = SETUP + RTT + TX
RES_COLOR = [SLOW] + [FAST] * 5


def html_prefix():
    return [(0, 0, SETUP, "hs", None), (0, SETUP, SETUP + RTT, "wait", None),
            (0, SETUP + RTT, HTML_DONE, "data", "HTML")]


def load_seq():
    segs, t = html_prefix(), HTML_DONE
    for i, p in enumerate(PROC):
        segs += [(0, t, t + RTT + p, "wait", None), (0, t + RTT + p, t + RTT + p + TX, "data", i)]
        t += RTT + p + TX
    return segs


def load_pipelined():
    segs, srv = html_prefix(), HTML_DONE + RTT / 2
    for i, p in enumerate(PROC):
        srv = max(srv, HTML_DONE + RTT / 2) + p + TX     # answers leave in request order
        done = srv + RTT / 2
        segs += [(0, HTML_DONE, done - TX, "wait", None), (0, done - TX, done, "data", i)]
    return segs


def load_six():
    segs = html_prefix() + [(0, HTML_DONE, HTML_DONE + RTT + PROC[0], "wait", None),
                            (0, HTML_DONE + RTT + PROC[0], HTML_DONE + RTT + PROC[0] + TX, "data", 0)]
    for i in range(1, 6):
        t = HTML_DONE + SETUP
        segs += [(i, HTML_DONE, t, "hs", None), (i, t, t + RTT + PROC[i], "wait", None),
                 (i, t + RTT + PROC[i], t + RTT + PROC[i] + TX, "data", i)]
    return segs


def load_h2():
    segs = html_prefix() + [(0, HTML_DONE, HTML_DONE + RTT + PROC[0], "wait", None)]
    t = HTML_DONE + RTT                                   # fast answers interleave as frames
    for i in range(1, 6):
        segs.append((0, t, t + TX, "data", i))
        t += TX
    segs.append((0, HTML_DONE + RTT + PROC[0], HTML_DONE + RTT + PROC[0] + TX, "data", 0))
    return segs


def done_times(segs):
    d = {s[4]: s[2] for s in segs if s[3] == "data" and s[4] != "HTML"}
    return max(d.values()), max(v for k, v in d.items() if k != 0)


LOADS = {"HTTP/1.1, one connection, one request at a time": load_seq(),
         "HTTP/1.1, one connection, pipelined": load_pipelined(),
         "HTTP/1.1, six connections": load_six(),
         "HTTP/2, one connection, interleaved streams": load_h2()}
DONE = {k: done_times(v) for k, v in LOADS.items()}
assert HTML_DONE == 160
assert list(DONE.values()) == [(720, 720), (470, 470), (420, 320), (420, 260)]

# --- scene 2b: HTTP/2 vs HTTP/3 ---
HS_TCP_TLS, HS_QUIC = 2 * RTT, RTT  # TCP then TLS 1.3, vs QUIC with TLS 1.3 built in
HTML_H2, HTML_H3 = HS_TCP_TLS + RTT + TX, HS_QUIC + RTT + TX
assert (HTML_H2, HTML_H3) == (160, 110)
ARRIVE = {2: 10, 3: 20, 4: 30, 5: 40, 6: 50}        # ms after the answers start; R2's packet is lost
LOST, RETX = 2, 10 + RTT + TX                        # retransmission one round trip later
DELIVER_TCP = {r: max(t, RETX) if r >= LOST else t for r, t in ARRIVE.items()}   # in-order byte stream
DELIVER_QUIC = {r: RETX if r == LOST else t for r, t in ARRIVE.items()}          # per stream
assert RETX == 70 and DELIVER_TCP == {2: 70, 3: 70, 4: 70, 5: 70, 6: 70}
assert DELIVER_QUIC == {2: 70, 3: 20, 4: 30, 5: 40, 6: 50}

# --- scene 3: polling vs. long polling vs. WebSocket (s) ---
MSGS = [3.0, 4.0, 11.0, 12.5, 24.0]
PERIOD, ONEWAY, WINDOW = 5.0, 0.025, 30.0
POLLS = [PERIOD * k for k in range(1, int(WINDOW / PERIOD) + 1)]
POLL_DELAY = [min(p for p in POLLS if p >= m) - m for m in MSGS]
EMPTY = [p for p in POLLS if not any(p - PERIOD < m <= p for m in MSGS)]
assert len(POLLS) == 6 and EMPTY == [10.0, 20.0, 30.0]
assert POLL_DELAY == [2.0, 1.0, 4.0, 2.5, 1.0] and abs(sum(POLL_DELAY) / 5 - 2.1) < 1e-9
LONG_REQS = [0.0] + [m + 2 * ONEWAY for m in MSGS]   # a new request right after each answer
assert len(LONG_REQS) == 6
HEADER_BYTES, WS_FRAME_HEADER = 800, 2               # typical HTTP headers (slide); small frame header
WS_KEY = "dGhlIHNhbXBsZSBub25jZQ=="
WS_ACCEPT = base64.b64encode(hashlib.sha1((WS_KEY + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode())
                             .digest()).decode()
assert WS_ACCEPT == "s3pPLMBiTxaQ9kYGzzhZRbK+xOo="


# =====================================================================
# Shared pieces
# =====================================================================

class WebScene(TxScene):
    """Space-time diagrams with roomy spacing, plus helpers for time-axis (Gantt) pictures"""
    procs = ["Browser", "Server"]
    top = 1.35
    state_size = 22
    tag_size = 18
    msg_size = 18
    line_label = 26

    def setup_lines(self, t_max, procs=None, step=2.3):
        self.procs = list(procs or self.procs)
        self.setup_tx(t_max=t_max, step=step)

    def panel_rows(self, name, rows, color=WHITE, sim=True):
        anims = self.set_panel(name, rows, size=self.state_size, color=color)
        if sim:
            self.play_in_sim(*anims, duration=0.3)
        else:
            self.play(*anims, run_time=0.4)

    def ex(self, s, src, dst, req, req_tag, rep, rep_tag, rep_color=REPLY):
        """One request and its answer: request at s, answer leaves at s + 2. Request tags sit inside the
        V of request and answer, answer tags outside it (side of the normal depends on the direction)"""
        down = self.procs.index(dst) > self.procs.index(src)
        return [(s, lambda: self.right_tag(self.msg(src, dst, req, REQ if req != "DELETE /item" else HPIORANGE,
                                                    tag=req_tag, tag_at=0.5, tag_side=1 if down else -1))),
                (s + 2.0, lambda: self.right_tag(self.msg(dst, src, rep, rep_color, tag=rep_tag, tag_at=0.5,
                                                          tag_side=-1 if down else 1)))]

    def right_tag(self, fl, gap=0.1):
        """Put the arrow's tag just right of the arrow at mid height: inside the V for a request, outside it
        for an answer. The corner of the text nearest to the slanted arrow keeps the gap"""
        a, b = fl.msc["start"], fl.msc["end"]
        t = fl.tag
        y = (a[1] + b[1]) / 2
        yc = y - t.height / 2 if b[1] < a[1] else y + t.height / 2
        xc = a[0] + (yc - a[1]) / (b[1] - a[1]) * (b[0] - a[0])
        t.move_to([xc + gap + t.width / 2, y, 0])
        return fl

    # ---------- time axis ----------
    def axis(self, x0, x1, y, t_end, step, unit, size=15):
        self.ax = (x0, x1, t_end)
        g = VGroup(Line([x0, y, 0], [x1 + 0.15, y, 0], color=GREY_B, stroke_width=2))
        t = 0
        while t <= t_end + 1e-9:
            g.add(Line([self.X(t), y - 0.06, 0], [self.X(t), y + 0.06, 0], color=GREY_B, stroke_width=2))
            g.add(self.label(f"{t:g}", size, color=GREY_B).next_to([self.X(t), y, 0], DOWN, 0.1))
            t += step
        g.add(self.label(unit, size, color=GREY_B).next_to([x1 + 0.15, y, 0], RIGHT, 0.1))
        return g

    def X(self, t):
        x0, x1, t_end = self.ax
        return x0 + (x1 - x0) * t / t_end

    def grow(self, tr, t0, t1, y, color, height=0.3, opacity=0.85):
        """Bar from t0 to t1 at height y that grows with the tracker tr"""
        def make():
            t = min(tr.get_value(), t1)
            w = max(self.X(t) - self.X(t0), 0.001)
            return Rectangle(width=w, height=height, stroke_width=0, fill_color=color,
                             fill_opacity=opacity if t > t0 else 0).move_to([self.X(t0) + w / 2, y, 0])
        return always_redraw(make)

    def appear_at(self, tr, mob, t, until=None):
        def vis():
            v = tr.get_value()
            return 1 if v >= t and (until is None or v < until) else 0
        mob.set_opacity(vis())
        mob.add_updater(lambda m: m.set_opacity(vis()))
        return mob

    def frozen(self, group):
        for m in group.get_family():
            m.clear_updaters()
        return group


# =====================================================================
# Scene 1: event loop
# =====================================================================

class EventLoop(WebScene):
    """One thread runs one callback at a time; a long handler delays a due timer"""

    def script(self):
        self.title_mob = self.title("The JavaScript event loop")
        self.layout()
        self.run_story()
        self.burst()
        self.caption("Callbacks run one at a time, each to its end. A long handler blocks everything behind it", 5)
        self.finish_caption()
        self.wait(0.5)

    def box(self, title, x, w, h):
        r = RoundedRectangle(width=w, height=h, corner_radius=0.12, stroke_color=GREY_B, stroke_width=2)
        r.move_to([x, 1.2, 0])
        t = self.label(title, 18, color=GREY_A).next_to(r, UP, 0.1)
        return VGroup(r, t)

    def layout(self):
        self.stack = self.box("call stack (the one thread)", -4.4, 3.4, 1.7)
        self.queue = self.box("event queue", -0.2, 3.6, 1.7)
        self.os = self.box("waiting (timer, epoll)", 4.3, 3.6, 1.7)
        y = -1.25
        self.ax_mob = self.axis(-5.6, 5.6, y - 0.3, 700, 100, "ms")
        lab = self.label("thread", 17, color=GREY_A).next_to([-5.6, y, 0], LEFT, 0.15)
        self.tr = ValueTracker(0)
        cursor = always_redraw(lambda: Line([self.X(self.tr.get_value()), y - 0.25, 0],
                                            [self.X(self.tr.get_value()), y + 0.25, 0], color=HPIYELLOW,
                                            stroke_width=2))
        clock = always_redraw(lambda: self.label(f"t = {self.tr.get_value():.0f} ms", 20, color=HPIYELLOW)
                              .move_to([5.4, 2.65, 0], aligned_edge=RIGHT))
        self.bars = VGroup(*[self.grow(self.tr, t0, t1, y, c, height=0.32) for _, t0, t1, c in THREAD])
        names = VGroup(*[self.appear_at(self.tr, self.label(n, 15, color=c).next_to([self.X((t0 + t1) / 2), y, 0],
                                                                                    UP, 0.22), t0 + 1)
                         for n, t0, t1, c in THREAD])
        self.part1 = VGroup(self.ax_mob, lab, self.bars, names, cursor, clock)
        self.caption("One thread, a call stack, a queue of events that are ready, and the things still waited for",
                     5.5)
        self.play(FadeIn(self.stack), FadeIn(self.queue), FadeIn(self.os), FadeIn(self.ax_mob), FadeIn(lab))
        self.add(self.bars, names, cursor, clock)
        self.finish_caption()

    def item(self, text, color):
        return self.label(text, 21, color=color)

    def slot(self, box, k):
        r = box[0]
        return r.get_top() + DOWN * (0.35 + 0.42 * k)

    def to_time(self, t, speed=180, extra=()):
        """Advance the clock to t; extra animations run at the same time (the clock does not stop)"""
        dt = t - self.tr.get_value()
        if dt > 0:
            self.play(self.tr.animate(rate_func=linear).set_value(t), *extra, run_time=max(dt / speed, 0.6))
        elif extra:
            self.play(*extra, run_time=0.6)

    def run_story(self):
        main = self.item("main script", GREY_A).move_to(self.slot(self.stack, 0))
        self.caption("The main script calls setTimeout for cb1 in 500 ms and starts a fetch; then it ends", 5)
        self.play(FadeIn(main))
        timer = self.item("timer 500 ms: cb1", HPIYELLOW).move_to(self.slot(self.os, 0))
        sock = self.item("socket: onData", REPLY).move_to(self.slot(self.os, 1))
        self.play(FadeIn(timer, shift=RIGHT * 0.2), FadeIn(sock, shift=RIGHT * 0.2))
        self.to_time(MAIN_END)
        self.play(FadeOut(main))
        self.finish_caption()
        self.caption("Nothing to do: the loop blocks in the OS until a socket or a timer is ready", 4.5)
        self.to_time(FETCH_AT)
        self.finish_caption()
        self.caption(f"At {FETCH_AT} ms the response arrives: onData goes into the queue and then onto the stack",
                     5)
        self.play(sock.animate.move_to(self.slot(self.queue, 0)))
        self.play(sock.animate.move_to(self.slot(self.stack, 0)))
        self.to_time(FETCH_AT + FETCH_CB)
        self.play(FadeOut(sock))
        self.finish_caption()
        self.caption(f"At {CLICK_AT} ms the user clicks. The click handler computes for {CLICK_CB} ms", 4.5)
        self.to_time(CLICK_AT)
        click = self.item("onClick", WORK).move_to(self.slot(self.queue, 0))
        self.play(FadeIn(click))
        self.play(click.animate.move_to(self.slot(self.stack, 0)))
        self.to_time(TIMER_DUE)
        self.finish_caption()
        self.caption(f"At {TIMER_DUE} ms the timer is due. cb1 is ready, but the thread is still busy with onClick",
                     5)
        self.play(timer.animate.move_to(self.slot(self.queue, 0)))
        self.play(Indicate(timer, color=HPIYELLOW))
        self.finish_caption()
        self.caption("Nobody interrupts a running callback: cb1 waits in the queue", 3.5)
        self.to_time(CLICK_AT + CLICK_CB)
        self.play(FadeOut(click))
        self.finish_caption()
        self.caption(f"Only at {TIMER_RUNS} ms does cb1 run: {TIMER_RUNS - TIMER_DUE} ms late", 4)
        self.play(timer.animate.move_to(self.slot(self.stack, 0)))
        self.to_time(TIMER_RUNS + TIMER_CB)
        late = Brace(Line([self.X(TIMER_DUE), -1.25, 0], [self.X(TIMER_RUNS), -1.25, 0]), UP, buff=0.42,
                     color=HPIYELLOW)
        lt = self.label(f"{TIMER_RUNS - TIMER_DUE} ms late", 16, color=HPIYELLOW).next_to(late, UP, 0.05)
        self.play(FadeOut(timer), GrowFromCenter(late), FadeIn(lt))
        self.to_time(700)
        self.finish_caption()
        self.part1.add(late, lt)

    def burst(self):
        """Several events wait in the queue; the thread takes them in order and runs each to its end"""
        self.caption("A closer look: what happens when events become ready while a callback runs?", 4.5)
        self.play(FadeOut(self.frozen(self.part1)))
        y = -1.25
        self.tr = ValueTracker(0)
        ax = self.axis(-5.6, 5.6, y - 0.3, 160, 20, "ms", size=17)
        lab = self.label("thread", 17, color=GREY_A).next_to([-5.6, y, 0], LEFT, 0.15)
        cursor = always_redraw(lambda: Line([self.X(self.tr.get_value()), y - 0.25, 0],
                                            [self.X(self.tr.get_value()), y + 0.25, 0], color=HPIYELLOW,
                                            stroke_width=2))
        clock = always_redraw(lambda: self.label(f"t = {self.tr.get_value():.0f} ms", 20, color=HPIYELLOW)
                              .move_to([5.4, 2.65, 0], aligned_edge=RIGHT))
        bars = VGroup(*[self.grow(self.tr, s0, e0, y, c, height=0.32) for _, _, s0, e0, c in BURST_RUN])
        names = VGroup(*[self.appear_at(self.tr, self.label(n, 18, color=c).next_to([self.X((s0 + e0) / 2), y, 0],
                                                                                    UP, 0.22), s0 + 0.5)
                         for n, _, s0, e0, c in BURST_RUN])
        self.play(FadeIn(ax), FadeIn(lab))
        self.add(bars, names, cursor, clock)
        sock = self.item("socket: onData", REPLY).move_to(self.slot(self.os, 0))
        timer = self.item("timer 50 ms: cb2", HPIYELLOW).move_to(self.slot(self.os, 1))
        click = self.item("onClick", WORK).move_to(self.slot(self.stack, 0))
        self.play(FadeIn(sock), FadeIn(timer), FadeIn(click))
        self.finish_caption()

        queue = []                                       # items in the queue box, oldest first

        def enqueue(mob, appear=False):
            """Animations that put mob at the end of the queue"""
            target = self.slot(self.queue, len(queue))
            queue.append(mob)
            if appear:
                mob.move_to(target).set_opacity(0)
                return [mob.animate(rate_func=smooth).set_opacity(1)]
            return [mob.animate(rate_func=smooth).move_to(target)]

        def next_from_queue(done):
            """Animations: done leaves the stack, the oldest queued event takes its place, the rest move up"""
            head = queue.pop(0)
            anims = [FadeOut(done, rate_func=smooth), head.animate(rate_func=smooth).move_to(self.slot(self.stack, 0))]
            anims += [m.animate(rate_func=smooth).move_to(self.slot(self.queue, k)) for k, m in enumerate(queue)]
            return head, anims

        run = {n: (r, s0, e0) for n, r, s0, e0, _ in BURST_RUN}
        self.caption(f"onClick runs for {run['onClick'][2]} ms. Meanwhile the response arrives, the user presses "
                     "a key, and the timer is due", 6)
        self.to_time(run["onData"][0], speed=40)
        self.to_time(run["onKey"][0], speed=40, extra=enqueue(sock))
        self.to_time(run["cb2"][0], speed=40, extra=enqueue(self.item("onKey", HPILILAC), appear=True))
        self.to_time(run["cb2"][0] + 20, speed=40, extra=enqueue(timer))
        self.finish_caption()
        self.caption("Three events wait in the queue, in the order they became ready. None of them interrupts "
                     "onClick", 5)
        self.to_time(run["onClick"][2], speed=40, extra=[Indicate(m, color=HPIYELLOW) for m in queue])
        self.finish_caption()
        self.caption("onClick has finished. The loop takes the oldest event, onData, and runs it to its end", 5)
        cur, anims = next_from_queue(click)
        self.to_time(run["onData"][2], speed=40, extra=anims)
        self.finish_caption()
        self.caption("Then onKey, then cb2: each one only when the one before has returned", 4.5)
        cur, anims = next_from_queue(cur)
        self.to_time(run["onKey"][2], speed=40, extra=anims)
        cur, anims = next_from_queue(cur)
        self.to_time(run["cb2"][2], speed=40, extra=anims)
        self.finish_caption()
        waits = [run[n][1] - run[n][0] for n in ("onData", "onKey", "cb2")]
        self.caption(f"The queue is empty again. onData waited {waits[0]} ms, onKey {waits[1]} ms, cb2 "
                     f"{waits[2]} ms: the waits add up", 5.5)
        self.to_time(160, speed=40, extra=[FadeOut(cur, rate_func=smooth)])
        self.finish_caption()


# =====================================================================
# Scene 2: HTTP/1.1 vs. HTTP/2
# =====================================================================

class HttpMultiplexing(WebScene):
    """A page with six resources, one of them slow, over four kinds of connections"""
    x0, x1, t_end = -4.4, 5.6, 750
    row_top, row_step = 1.65, 0.45

    def Y(self, r):
        return self.row_top - r * self.row_step

    def script(self):
        self.title_mob = self.title("Loading a page: HTTP/1.1 and HTTP/2")
        self.caption(f"A page: the HTML, then six resources. Resource 1 takes the server {PROC[0]} ms, the others "
                     "nothing", 5)
        self.base()
        self.finish_caption()
        self.caption(f"Round trip {RTT} ms, {TX} ms to transfer a resource, {SETUP} ms to set up a connection "
                     "with TCP and TLS", 5.5)
        self.finish_caption()
        texts = {
            "HTTP/1.1, one connection, one request at a time":
                ("HTTP/1.1, one connection: the next request goes out only after the last answer",
                 "Six round trips plus the slow resource: the page is complete after 720 ms"),
            "HTTP/1.1, one connection, pipelined":
                ("Pipelining: all requests at once, but the answers must come back in request order",
                 "The slow resource 1 holds up all the others: head-of-line blocking. 470 ms"),
            "HTTP/1.1, six connections":
                ("Browsers therefore open up to six connections, each with its own handshake",
                 "The fast resources are in at 320 ms, the page at 420 ms; but six connections cost the server"),
            "HTTP/2, one connection, interleaved streams":
                ("HTTP/2: one connection; each request is a stream, and frames of all streams interleave",
                 "Fast resources by 260 ms, page at 420 ms, one handshake. Nobody waits for the slow one"),
        }
        for name, segs in LOADS.items():
            self.variant(name, segs, *texts[name])
        self.caption("HTTP/2 removes head-of-line blocking between requests, on a single connection", 4.5)
        self.finish_caption()
        self.wait(0.5)

    def base(self):
        y = self.Y(5) - 0.45
        self.ax_mob = self.axis(self.x0, self.x1, y, self.t_end, 100, "ms")
        legend = VGroup(*[VGroup(Rectangle(width=0.32, height=0.18, stroke_width=0, fill_color=c, fill_opacity=0.85),
                                 self.label(t, 15, color=GREY_A)).arrange(RIGHT, buff=0.1)
                          for c, t in [(HS, "handshake"), (HTML_C, "HTML"), (SLOW, "resource 1 (slow)"),
                                       (FAST, "resources 2-6")]]).arrange(RIGHT, buff=0.35)
        legend.move_to([self.x0 - 0.7, y - 0.8, 0], aligned_edge=LEFT)
        rows = VGroup(*[self.label(f"conn {i + 1}", 16, color=GREY_A).move_to([self.x0 - 0.65, self.Y(i), 0])
                        for i in range(6)])
        self.rows = rows
        self.play(FadeIn(self.ax_mob), FadeIn(legend))

    def variant(self, name, segs, before, after):
        tr = ValueTracker(0)
        mobs = VGroup()
        n_rows = max(s[0] for s in segs) + 1
        head = self.label(name, 21, color=HPIYELLOW).move_to([self.x0 - 0.95, self.Y(0) + 0.6, 0], aligned_edge=LEFT)
        rows = VGroup(*self.rows[:n_rows])
        for r, t0, t1, kind, res in segs:
            y = self.Y(r)
            if kind == "hs":
                mobs.add(self.grow(tr, t0, t1, y, HS, opacity=0.6))
            elif kind == "wait":
                mobs.add(self.grow(tr, t0, t1, y, GREY_B, height=0.05, opacity=0.6))
            else:
                c = HTML_C if res == "HTML" else RES_COLOR[res]
                mobs.add(self.grow(tr, t0, t1, y, c))
                if res != "HTML":
                    lab = self.label(str(res + 1), 13, color=WHITE).move_to([self.X((t0 + t1) / 2), y, 0])
                    mobs.add(self.appear_at(tr, lab, t1))
        page, fast = done_times(segs)
        self.caption(before, 5)
        self.play(FadeIn(head), FadeIn(rows))
        self.add(mobs)
        self.play(tr.animate.set_value(page), run_time=page / 130, rate_func=linear)
        page, fast = round(page), round(fast)
        mark = VGroup(DashedLine([self.X(page), self.Y(0) + 0.3, 0], [self.X(page), self.Y(5) - 0.3, 0],
                                 color=HPIYELLOW, stroke_width=2),
                      self.label(f"page {page} ms", 16, color=HPIYELLOW).next_to([self.X(page), self.Y(5) - 0.3, 0],
                                                                                  UP + RIGHT, 0.05))
        res = self.label(f"fast resources by {fast} ms" if fast != page else "", 18, color=GREY_A) \
            .next_to(head, RIGHT, 0.5)
        self.play(FadeIn(mark), FadeIn(res))
        self.finish_caption()
        self.caption(after, 5.5)
        self.finish_caption()
        self.frozen(mobs)
        self.play(FadeOut(mobs), FadeOut(head), FadeOut(rows), FadeOut(mark), FadeOut(res))


# =====================================================================
# Scene 2b: HTTP/2 vs. HTTP/3
# =====================================================================

class Http2VsHttp3(WebScene):
    """Shorter handshake with QUIC; a lost packet stalls all HTTP/2 streams, one HTTP/3 stream"""
    x0, x1 = -3.0, 5.6

    def script(self):
        self.title_mob = self.title("HTTP/2 over TCP, HTTP/3 over QUIC")
        self.handshake()
        self.caption("Second difference: a lost packet. Answers 2 to 6 travel as frames on one connection", 4.5)
        self.finish_caption()
        self.loss()
        self.caption("QUIC knows the streams and repairs only the one with the loss; TCP sees only a byte stream",
                     5)
        self.finish_caption()
        self.wait(0.5)

    def rowlab(self, text, y):
        return self.label(text, 18, color=WHITE).move_to([self.x0 - 0.2, y, 0], aligned_edge=RIGHT)

    def handshake(self):
        y1, y2 = 1.4, 0.4
        self.ax_mob = self.axis(self.x0, self.x1, -0.35, 200, 50, "ms")
        labs = VGroup(self.rowlab("HTTP/2: TCP, then TLS", y1), self.rowlab("HTTP/3: QUIC", y2))
        tr = ValueTracker(0)
        segs = [(y1, 0, RTT, GREY_C, "TCP", 0.32), (y1, RTT, 2 * RTT, GREY_D, "TLS", 0.32),
                (y1, 2 * RTT, 3 * RTT, GREY_B, None, 0.05), (y1, 3 * RTT, HTML_H2, HTML_C, None, 0.32),
                (y2, 0, RTT, GREY_C, "QUIC + TLS", 0.32), (y2, RTT, 2 * RTT, GREY_B, None, 0.05),
                (y2, 2 * RTT, HTML_H3, HTML_C, None, 0.32)]
        mobs = VGroup()
        for y, t0, t1, c, txt, h in segs:
            mobs.add(self.grow(tr, t0, t1, y, c, height=h, opacity=0.85))
            if txt:
                mobs.add(self.appear_at(tr, self.label(txt, 15, color=WHITE).move_to([self.X((t0 + t1) / 2), y, 0]),
                                        t1))
        legend = self.label("thin line: request out, answer back", 15, color=GREY_B).move_to([self.X(100), -1.0, 0])
        d1 = self.appear_at(tr, self.label(f"HTML at {HTML_H2} ms", 17, color=HPIYELLOW)
                            .next_to([self.X(HTML_H2), y1, 0], RIGHT, 0.15), HTML_H2)
        d2 = self.appear_at(tr, self.label(f"HTML at {HTML_H3} ms", 17, color=HPIYELLOW)
                            .next_to([self.X(HTML_H3), y2, 0], RIGHT, 0.15), HTML_H3)
        self.caption("First difference: the handshake. TCP needs a round trip, then TLS 1.3 needs another one", 5)
        self.play(FadeIn(self.ax_mob), FadeIn(labs), FadeIn(legend))
        self.add(mobs, d1, d2)
        self.play(tr.animate.set_value(200), run_time=4, rate_func=linear)
        self.finish_caption()
        self.caption(f"QUIC runs over UDP and does its own handshake together with TLS: one round trip less, "
                     f"HTML at {HTML_H3} ms", 5.5)
        self.finish_caption()
        self.frozen(VGroup(mobs, d1, d2))
        self.play(FadeOut(mobs), FadeOut(d1), FadeOut(d2), FadeOut(labs), FadeOut(self.ax_mob), FadeOut(legend))

    def loss(self):
        rows = {"tcp": (1.55, 1.0), "quic": (0.05, -0.5)}
        self.ax = (self.x0, self.x1, 90)
        ax = self.axis(self.x0, self.x1, -1.15, 90, 10, "ms")
        labs = VGroup()
        for key, name in [("tcp", "HTTP/2 over TCP"), ("quic", "HTTP/3 over QUIC")]:
            ya, yd = rows[key]
            labs.add(self.label(name, 19, color=WHITE).move_to([-6.6, (ya + yd) / 2, 0], aligned_edge=LEFT))
            labs.add(self.label("packets arrive", 15, color=GREY_B).move_to([self.x0 - 0.2, ya, 0], aligned_edge=RIGHT))
            labs.add(self.label("browser gets", 15, color=GREY_B).move_to([self.x0 - 0.2, yd, 0], aligned_edge=RIGHT))
        self.play(FadeIn(ax), FadeIn(labs))
        tr = ValueTracker(0)
        mobs = VGroup()
        w = self.X(TX) - self.X(0)

        def packet(r, t, y, color):
            b = VGroup(Rectangle(width=w * 0.9, height=0.36, stroke_color=color, stroke_width=2, fill_color=color,
                                 fill_opacity=0.3),
                       self.label(str(r), 15, color=WHITE))
            b[1].move_to(b[0])
            return b.move_to([self.X(t - TX / 2), y, 0])

        for key, deliver in [("tcp", DELIVER_TCP), ("quic", DELIVER_QUIC)]:
            ya, yd = rows[key]
            for r, t in ARRIVE.items():
                if r == LOST:
                    cross = Cross(Square(0.3), stroke_color=BAD, stroke_width=4).move_to([self.X(t - TX / 2), ya, 0])
                    mobs.add(self.appear_at(tr, cross, t))
                    mobs.add(self.appear_at(tr, packet(r, RETX, ya, GREY_B), RETX))
                else:
                    mobs.add(self.appear_at(tr, packet(r, t, ya, GREY_B), t))
            by_time = {}
            for r, t in deliver.items():
                by_time.setdefault(t, []).append(r)
            for t, rs in by_time.items():
                g = VGroup(Dot([self.X(t), yd, 0], radius=0.08, color=GOOD),
                           self.label(" ".join(str(r) for r in sorted(rs)), 16, color=GOOD)
                           .next_to([self.X(t), yd, 0], RIGHT, 0.12))
                mobs.add(self.appear_at(tr, g, t))
        wait = self.appear_at(tr, self.label("3 to 6 wait for 2", 16, color=GREY_A)
                              .move_to([self.X(35), rows["tcp"][1], 0]), 20, until=RETX)
        self.caption("The packet with answer 2 gets lost. It comes again one round trip later, at 70 ms", 4.5)
        self.add(mobs, wait)
        self.play(tr.animate.set_value(90), run_time=5.5, rate_func=linear)
        self.finish_caption()
        self.caption("TCP delivers bytes only in order: answers 3 to 6 are there, yet the browser gets them at 70 ms",
                     5.5)
        self.play(Indicate(labs[0], color=BAD))
        self.finish_caption()
        self.caption("QUIC hands each stream over on its own: 3 to 6 at 20 to 50 ms, only answer 2 waits", 5)
        self.play(Indicate(labs[3], color=GOOD))
        self.finish_caption()
        self.frozen(VGroup(mobs, wait))


# =====================================================================
# Scene 3: polling, long polling, WebSocket
# =====================================================================

class PollingVsPush(WebScene):
    """New chat messages at five times; who learns of them when, at which cost"""
    x0, x1 = -4.4, 5.6

    def script(self):
        self.title_mob = self.title("Polling, long polling, WebSocket")
        self.ax = (self.x0, self.x1, WINDOW)
        ax = self.axis(self.x0, self.x1, -1.55, WINDOW, 5, "s")
        self.ys = {"msgs": 1.85, "poll": 1.0, "long": 0.05, "ws": -0.9}
        labs = VGroup(*[self.label(t, 17, color=GREY_A).move_to([self.x0 - 0.25, self.ys[k], 0], aligned_edge=RIGHT)
                        for k, t in [("msgs", "new message"), ("poll", "polling"), ("long", "long polling"),
                                     ("ws", "WebSocket")]])
        dots = VGroup(*[Dot([self.X(m), self.ys["msgs"], 0], radius=0.08, color=HPIYELLOW) for m in MSGS])
        self.caption("A chat server gets new messages at 3, 4, 11, 12.5 and 24 seconds. How does the browser learn "
                     "of them?", 5.5)
        self.play(FadeIn(ax), FadeIn(labs[0]))
        self.play(LaggedStart(*[GrowFromCenter(d) for d in dots], lag_ratio=0.2))
        self.finish_caption()
        self.polling(labs[1])
        self.long_polling(labs[2])
        self.websocket(labs[3])
        self.summary()
        self.handshake()
        self.wait(0.5)

    def tick(self, t, y, color, up=True):
        return Triangle(color=color, fill_opacity=1, stroke_width=0).scale(0.09).rotate(0 if up else PI).move_to(
            [self.X(t), y - 0.2, 0])

    def deliver(self, m, t, y):
        g = VGroup(Dot([self.X(t), y, 0], radius=0.07, color=GOOD))
        if t - m > 0.3:
            g.add(Line([self.X(m), y, 0], [self.X(t), y, 0], color=HPIYELLOW, stroke_width=3))
        return g

    def stats(self, y, text):
        return self.label(text, 15, color=GREY_A).move_to([self.x0, y - 0.42, 0], aligned_edge=LEFT)

    def polling(self, lab):
        y = self.ys["poll"]
        ticks = VGroup(*[self.tick(p, y, GREY_B if p in EMPTY else REQ) for p in POLLS])
        got = VGroup(*[self.deliver(m, min(p for p in POLLS if p >= m), y) for m in MSGS])
        self.caption(f"Polling: the browser asks every {PERIOD:g} s. Messages wait until the next request", 4.5)
        self.play(FadeIn(lab), LaggedStart(*[FadeIn(t) for t in ticks], lag_ratio=0.15))
        self.play(LaggedStart(*[FadeIn(g) for g in got], lag_ratio=0.2))
        self.finish_caption()
        self.caption("Half the requests come back empty, and messages still wait up to 4 s. Faster polling costs "
                     "more requests", 5.5)
        self.finish_caption()

    def long_polling(self, lab):
        y = self.ys["long"]
        opens = VGroup()
        ends = MSGS + [WINDOW]
        for r, e in zip(LONG_REQS, ends):
            opens.add(Line([self.X(r), y, 0], [self.X(e), y, 0], color=REQ, stroke_width=4, stroke_opacity=0.5))
        ticks = VGroup(*[self.tick(r, y, REQ) for r in LONG_REQS])
        got = VGroup(*[self.deliver(m, m + ONEWAY, y) for m in MSGS])
        self.caption("Long polling: the server holds the request open and answers as soon as there is a message", 5)
        self.play(FadeIn(lab), LaggedStart(*[AnimationGroup(FadeIn(t), Create(o)) for t, o in zip(ticks, opens)],
                                           lag_ratio=0.2))
        self.play(LaggedStart(*[FadeIn(g) for g in got], lag_ratio=0.2))
        self.finish_caption()
        self.caption("The browser asks again right away. Short delays, but every message costs a whole HTTP "
                     "request and answer", 5.5)
        self.finish_caption()

    def websocket(self, lab):
        y = self.ys["ws"]
        conn = Line([self.X(0), y, 0], [self.X(WINDOW), y, 0], color=REPLY, stroke_width=6, stroke_opacity=0.6)
        hs = self.tick(0, y, REQ)
        frames = VGroup(*[self.tick(m + ONEWAY, y + 0.4, REPLY, up=False) for m in MSGS])
        got = VGroup(*[self.deliver(m, m + ONEWAY, y) for m in MSGS])
        self.caption("WebSocket: one HTTP request upgrades the connection; it stays open in both directions", 4.5)
        self.play(FadeIn(lab), FadeIn(hs), Create(conn))
        self.finish_caption()
        self.caption("The server pushes each message as a small frame the moment it exists", 4)
        self.play(LaggedStart(*[AnimationGroup(FadeIn(f), FadeIn(g)) for f, g in zip(frames, got)], lag_ratio=0.2))
        self.finish_caption()

    def summary(self):
        rows = [("", "requests", "empty", "delay", "cost per message"),
                ("polling", f"{len(POLLS)}", f"{len(EMPTY)}",
                 f"{min(POLL_DELAY):g} to {max(POLL_DELAY):g} s, mean {sum(POLL_DELAY) / 5:.1f} s", "HTTP request + answer"),
                ("long polling", f"{len(LONG_REQS)}", "0", f"about {ONEWAY * 1000:.0f} ms",
                 f"HTTP, about {HEADER_BYTES} bytes of headers"),
                ("WebSocket", "1 handshake", "0", f"about {ONEWAY * 1000:.0f} ms",
                 f"frame, {WS_FRAME_HEADER} bytes of header")]
        xs = [-6.3, -3.3, -1.75, 0.6, 4.35]
        tab = VGroup()
        for i, r in enumerate(rows):
            for j, c in enumerate(r):
                t = self.label(c, 19, color=HPIYELLOW if i == 0 else WHITE)
                t.move_to([xs[j], 1.5 - 0.6 * i, 0], aligned_edge=LEFT if j == 0 else ORIGIN)
                tab.add(t)
        self.caption("Polling wastes requests or waits; long polling pays full HTTP per message; WebSocket keeps "
                     "one connection", 6)
        self.play(*[FadeOut(m) for m in self.mobjects if m is not self.title_mob])
        self.play(FadeIn(tab))
        self.finish_caption()
        self.play(FadeOut(tab))

    def handshake(self):
        req = VGroup(*[self.label(s, 16, color=REQ) for s in
                       ["GET /chat HTTP/1.1", "Upgrade: websocket", "Connection: Upgrade",
                        f"Sec-WebSocket-Key: {WS_KEY}"]]).arrange(DOWN, aligned_edge=LEFT, buff=0.08)
        rep = VGroup(*[self.label(s, 16, color=REPLY) for s in
                       ["HTTP/1.1 101 Switching Protocols", "Upgrade: websocket", "Connection: Upgrade",
                        f"Sec-WebSocket-Accept: {WS_ACCEPT}"]]).arrange(DOWN, aligned_edge=LEFT, buff=0.08)
        arrow = Arrow(LEFT * 0.4, RIGHT * 0.4, color=GREY_B, buff=0, stroke_width=3)
        VGroup(req, arrow, rep).arrange(RIGHT, buff=0.35).move_to([0, 0.9, 0])
        note = self.label("accept = base64( SHA-1( key + fixed GUID ) ): proves the server understood WebSocket",
                          16, color=GREY_A).move_to([0, -0.6, 0])
        self.caption("The handshake: an ordinary HTTP request asks for the upgrade; the server answers 101", 4.5)
        self.play(FadeIn(req))
        self.play(GrowArrow(arrow), FadeIn(rep))
        self.finish_caption()
        self.caption("The accept value is a hash of the client's key and a fixed GUID, so no plain HTTP server "
                     "answers by accident", 5.5)
        self.play(FadeIn(note))
        self.finish_caption()


# =====================================================================
# Scene 4: SOP, CORS, preflight
# =====================================================================

class CorsPreflight(WebScene):
    """The browser sends the cross-origin request but hides the answer, unless the server allows it"""
    procs = ["foo.com", "Browser", "bar.com"]
    top = 1.75
    tag_size = 15

    def script(self):
        self.title_mob = self.title("Same-origin policy and CORS")
        self.reads()
        self.caption("Requests that change data, like DELETE, get one more step first", 3.5)
        self.clear_diagram(keep=[self.title_mob])
        self.finish_caption()
        self.preflight()
        self.caption("The browser enforces the policy; the other server decides with its headers whom it trusts", 5)
        self.finish_caption()
        self.wait(0.5)

    def reads(self):
        self.setup_lines(11.5, step=1.75)
        self.caption("The browser loads a page with a script from foo.com. The script wants data from bar.com", 5)
        self.lines(animate=True)
        self.panel_rows("Browser", ["script from", "foo.com"], color=GREY_B, sim=False)
        self.finish_caption()
        acts = (self.ex(0.0, "Browser", "foo.com", "GET /page", "GET /page", "page", "page + script")
                + self.ex(4.0, "Browser", "bar.com", "GET /data", "GET /data", "data", "data")
                + [(7.1, lambda: self.panel_rows("Browser", ["answer hidden", "from script"], color=BAD))]
                + self.ex(8.0, "Browser", "bar.com", "GET /data", "GET /data", "data", "data\nAllow-Origin: foo.com",
                          rep_color=GOOD)
                + [(11.1, lambda: self.panel_rows("Browser", ["script gets", "the data"], color=GOOD))])
        self.story(acts, [(4.0, "Same origin: requests to foo.com, same scheme, host and port, are fine", 4),
                          (8.0, "The request to bar.com goes out with an Origin header, and bar.com answers. The "
                                "script does not see the answer", 6.5),
                          (None, "This time bar.com adds Access-Control-Allow-Origin: foo.com. Now the browser "
                                 "hands the data over", 6)])

    def preflight(self):
        self.setup_lines(7.5, step=1.75)
        self.lines()
        self.panel_rows("Browser", ["script calls", "DELETE /item"], color=GREY_B, sim=False)
        acts = (self.ex(0.0, "Browser", "bar.com", "OPTIONS /item", "OPTIONS /item\nMethod: DELETE", "204",
                        "204: allowed\nfor foo.com")
                + [(3.1, lambda: self.panel_rows("Browser", ["preflight ok"], color=GOOD))]
                + self.ex(4.0, "Browser", "bar.com", "DELETE /item", "DELETE /item", "200", "200")
                + [(7.1, lambda: self.panel_rows("Browser", ["deleted"], color=GOOD))])
        self.story(acts, [(4.0, "Before the DELETE, the browser asks on its own: OPTIONS, the preflight. Would you "
                                "accept this from foo.com?", 6.5),
                          (None, "Only after an allowing answer does the real DELETE go out. Without it, nothing "
                                 "would be changed", 5.5)])


# =====================================================================
# Scene 5: cookie and server-side session
# =====================================================================

class CookieSession(WebScene):
    """HTTP is stateless; a cookie lets the server relate requests to a stored session"""
    procs = ["Browser 1", "Server", "Browser 2"]
    top = 1.75
    tag_size = 14
    left, right, panel_x = -4.3, 3.6, 3.95

    def script(self):
        self.title_mob = self.title("Cookies and sessions")
        self.setup_lines(11.5, step=1.75)
        self.caption("HTTP itself is stateless: each request stands alone. How does a server remember a login?", 5)
        self.lines(animate=True)
        self.panel_rows("Server", ["sessions: none"], color=GREY_B, sim=False)
        self.finish_caption()
        ex = WebScene.ex
        acts = (ex(self, 0.0, "Browser 1", "Server", "POST /login", "POST /login\nalice", "Set-Cookie",
                   "Set-Cookie:\nsession=af3")
                + [(1.0, lambda: self.panel_rows("Server", ["sessions:", "af3: alice"])),
                   (3.1, lambda: self.panel_rows("Browser 1", ["cookie:", "session=af3"]))]
                + ex(self, 4.0, "Browser 1", "Server", "GET /inbox", "GET /inbox\nCookie: af3", "inbox",
                     "alice's inbox")
                + [(7.1, lambda: self.panel_rows("Browser 1", ["cookie:", "session=af3", "sees inbox"], color=GOOD))]
                + ex(self, 8.0, "Browser 2", "Server", "GET /inbox", "GET /inbox", "login page", "login page",
                     rep_color=BAD)
                + [(11.1, lambda: self.panel_rows("Browser 2", ["no cookie", "must log in"], color=BAD))])
        self.story(acts, [(4.0, "After the login, the server stores a session under a random id and sends the id "
                                "as a cookie", 5.5),
                          (8.0, "The browser returns the cookie with every request to that server: the server finds "
                                "the session", 5.5),
                          (None, "Another browser has no cookie; for the server it is a stranger", 4)])
        self.caption("The state lives on the server; the cookie only ties requests to it. Steal the cookie, and you "
                     "are alice", 5.5)
        self.finish_caption()
        self.wait(0.5)
