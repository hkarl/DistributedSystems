"""Client/server basics videos for ch_01: lost replies and duplicates, stateful vs. stateless
servers, server execution structures, wire formats, synchronous vs. asynchronous requests.

Scene plan: basics_scenes.org (scenes 1-5). Requests blue, replies teal, executed operations
and wrong results red, correct results green. Numbers come from the small models below and
are asserted.

Render (480p while scenes change; -qh only for the final version):
    manim -ql basics.py RetryDuplicates StatefulStateless ServerExecution WireFormats SyncAsyncRequest
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/basics/480p15
"""
from manim import *

from pathlib import Path
import json
import sys

HERE = Path(__file__).parent
sys.path.append(str(HERE.parent.parent / "ch_07_mcast_ncs" / "videos"))
sys.path.append(str(HERE.parent.parent / "ch_12_distTransactions" / "videos"))
from spacetime import *                 # noqa: E402,F403
from transactions import TxScene        # noqa: E402

REQ, REPLY, BAD, GOOD, WORK = HPIBLUE, HPITEAL, HPIRED, HPIGREEN, HPIORANGE


# =====================================================================
# Models
# =====================================================================

# --- scene 1: bank transfer, reply lost, request retried ---
START = {"A": 500, "B": 200}


def transfer(acc, amount=100):
    acc = dict(acc)
    acc["A"] -= amount
    acc["B"] += amount
    return acc


def retried(history):
    """Same request (id 17) arrives twice; returns accounts and the reply to the retry"""
    acc, replies = dict(START), {}
    for mid in (17, 17):
        if history and mid in replies:
            continue                    # duplicate: do not execute, resend the stored reply
        acc = transfer(acc)
        replies[mid] = f"ok, A = {acc['A']}"
    return acc, replies[17]


NAIVE, NAIVE_REPLY = retried(history=False)
SAFE, SAFE_REPLY = retried(history=True)
assert NAIVE == {"A": 300, "B": 400} and SAFE == {"A": 400, "B": 300}
assert (NAIVE_REPLY, SAFE_REPLY) == ("ok, A = 300", "ok, A = 400")

# --- scene 2: reading a file in 1 MB chunks c0..c4 ---
CHUNKS = ["c0", "c1", "c2", "c3", "c4"]


def stateful_reads(n_requests, offset=2):
    """Server keeps the offset; every "read next" moves it on, also a retried one"""
    out = []
    for _ in range(n_requests):
        out.append(CHUNKS[offset])
        offset += 1
    return out, offset


SF_REPLIES, SF_OFFSET = stateful_reads(2)       # original request (reply lost) and the retry
assert SF_REPLIES == ["c2", "c3"] and SF_OFFSET == 4
SL_REPLIES = [CHUNKS[2], CHUNKS[2]]             # "read at 2 MB" twice: same chunk
assert SL_REPLIES == ["c2", "c2"]

# --- scene 3: six requests, 10 ms apart, 40 ms each (mostly waiting for the disk) ---
ARRIVE = [0, 10, 20, 30, 40, 50]
SERVICE, CREATE = 40, 10
PHASES = [("compute", 5), ("disk", 30), ("compute", 5)]     # one request, in the order it runs
assert sum(d for _, d in PHASES) == SERVICE


def sequential():
    t, segs = 0, []
    for a in ARRIVE:
        s = max(t, a)
        t = s + SERVICE
        segs.append(dict(arrive=a, start=s, create=0, end=t))
    return segs


def per_request():
    return [dict(arrive=a, start=a, create=CREATE, end=a + CREATE + SERVICE) for a in ARRIVE]


def pool(k=2):
    free, segs = [0] * k, []
    for a in ARRIVE:
        i = min(range(k), key=lambda j: free[j])
        s = max(free[i], a)
        free[i] = s + SERVICE
        segs.append(dict(arrive=a, start=s, create=0, end=free[i]))
    return segs


def busy(segs, t):
    return sum(1 for g in segs if g["start"] <= t < g["end"])


def phases(g):
    """(kind, t0, t1) of one request once a thread has it: creating, computing, waiting for disk"""
    out, t = [], g["start"]
    if g["create"]:
        out.append(("create", t, t + g["create"]))
        t += g["create"]
    for kind, d in PHASES:
        out.append((kind, t, t + d))
        t += d
    assert t == g["end"]
    return out


def computing(segs, t):
    """Threads using the CPU at time t (creating a thread counts as computing)"""
    return sum(1 for g in segs for k, a, b in phases(g) if k != "disk" and a <= t < b)


def max_busy(segs):
    return max(busy(segs, g["start"]) for g in segs)


def responses(segs):
    return [g["end"] - g["arrive"] for g in segs]


VARIANTS = {"one after the other": sequential(), "a thread per request": per_request(),
            "a pool of 2 threads": pool(2)}
assert responses(VARIANTS["one after the other"]) == [40, 70, 100, 130, 160, 190]
assert responses(VARIANTS["a thread per request"]) == [50] * 6
assert responses(VARIANTS["a pool of 2 threads"]) == [40, 40, 60, 60, 80, 80]
assert [max_busy(v) for v in VARIANTS.values()] == [1, 5, 2]
MEANS = {k: sum(responses(v)) / 6 for k, v in VARIANTS.items()}
assert list(MEANS.values()) == [115, 50, 60]

# --- scene 4: one record, three wire formats ---
RECORD = {"name": "Bob", "age": 42, "tags": ["a", "b"]}


def msgpack_groups(o):
    """(bytes, role, explanation) groups of the msgpack encoding (subset of the spec)"""
    if isinstance(o, int) and 0 <= o < 128:
        return [([o], "value", f"{o:#04x}: positive fixint {o}")]
    if isinstance(o, str):
        e = o.encode()
        assert len(e) < 32
        return [([0xA0 | len(e)] + list(e), "str", f"{0xa0 | len(e):#04x}: fixstr of {len(e)} bytes, then \"{o}\"")]
    if isinstance(o, list):
        g = [([0x90 | len(o)], "type", f"{0x90 | len(o):#04x}: fixarray with {len(o)} elements")]
        return g + [x for v in o for x in msgpack_groups(v)]
    if isinstance(o, dict):
        g = [([0x80 | len(o)], "type", f"{0x80 | len(o):#04x}: fixmap with {len(o)} key/value pairs")]
        for k, v in o.items():
            kg = msgpack_groups(k)
            kg[0] = (kg[0][0], "key", kg[0][2].replace("then", "the key"))
            g += kg + msgpack_groups(v)
        return g
    raise TypeError(o)


MP = msgpack_groups(RECORD)
MP_BYTES = [b for g in MP for b in g[0]]
JSON_TEXT = json.dumps(RECORD, separators=(",", ":"))
# protocol buffers, schema: name = 1 (string), age = 2 (int32), repeated tags = 3 (string)
PB = [([0x0A], "tag", "0x0a: field 1, length-delimited"), ([3], "len", "0x03: 3 bytes follow"),
      (list(b"Bob"), "value", "\"Bob\""),
      ([0x10], "tag", "0x10: field 2, varint"), ([42], "value", "0x2a: 42"),
      ([0x1A], "tag", "0x1a: field 3, length-delimited"), ([1], "len", "0x01: 1 byte"),
      (list(b"a"), "value", "\"a\""),
      ([0x1A], "tag", "0x1a: field 3 again: the next list element"), ([1], "len", "0x01: 1 byte"),
      (list(b"b"), "value", "\"b\"")]
PB_BYTES = [b for g in PB for b in g[0]]
assert (1 << 3) | 2 == 0x0A and (2 << 3) | 0 == 0x10 and (3 << 3) | 2 == 0x1A
assert (len(JSON_TEXT), len(MP_BYTES), len(PB_BYTES)) == (40, 25, 13)
assert bytes(MP_BYTES).hex() == "83a46e616d65a3426f62a36167652aa47461677392a161a162"


# =====================================================================
# Shared pieces
# =====================================================================

class BasicsScene(TxScene):
    """Two process lines with roomy spacing and a state panel at the right end of each"""
    procs = ["Client", "Server"]
    top = 1.35
    state_size = 23
    tag_size = 19
    msg_size = 19
    line_label = 28

    def setup2(self, t_max, procs=None):
        self.procs = list(procs or self.procs)
        self.setup_tx(t_max=t_max, step=2.3)

    def panel_rows(self, name, rows, color=WHITE, sim=True):
        anims = self.set_panel(name, rows, size=self.state_size, color=color)
        if sim:
            self.play_in_sim(*anims, duration=0.3)
        else:
            self.play(*anims, run_time=0.4)

    def band(self, name, t0, t1, color, text=None, dy=0.0):
        """Thick bar along name's line from t0 to t1 that grows with the clock"""
        y = self.y(name) + dy
        x0, x1 = self.msc.x(t0), self.msc.x(t1)

        def make():
            x = min(max(self.msc.clock, x0 + 0.01), x1)
            return Rectangle(width=x - x0, height=0.16, stroke_width=0, fill_color=color,
                             fill_opacity=0.55).move_to([(x0 + x) / 2, y, 0])
        bar = always_redraw(make)
        self.add(bar)
        if text:
            t = self.label(text, 16, color=color).next_to([(x0 + x1) / 2, y, 0], DOWN, 0.2)
            self.play_in_sim(FadeIn(t), duration=0.3)
        return bar


# =====================================================================
# Scene 1: lost reply, retried request, reply history
# =====================================================================

class RetryDuplicates(BasicsScene):
    """A lost reply makes the client retry; a naive server executes the transfer twice"""
    procs = ["Client", "Bank"]

    def script(self):
        self.title_mob = self.title("Lost replies and duplicate requests")
        self.caption("A client asks the bank server to transfer 100 from account A to account B", 4)
        self.run_case(history=False, animate=True)
        self.caption("Second try: the server remembers request ids and the replies it has sent", 4.5)
        self.clear_diagram(keep=[self.title_mob])
        self.finish_caption()
        self.run_case(history=True)
        self.wait(0.5)

    def accounts(self, acc, extra=None, color=WHITE):
        return [f"A = {acc['A']}", f"B = {acc['B']}"] + (extra or [])

    def run_case(self, history, animate=False):
        after1 = transfer(START)
        self.setup2(8.4 if history else 6.0)
        self.lines(animate=animate)
        self.panel_rows("Bank", self.accounts(START), sim=False)
        self.panel_rows("Client", ["idle"], color=GREY_B, sim=False)
        if not history:
            self.finish_caption()
        execute2 = (lambda: self.panel_rows("Bank", self.accounts(SAFE, ["replies: #17", "#17 seen: no execution"]),
                                            color=GOOD)) if history else \
                   (lambda: self.panel_rows("Bank", self.accounts(NAIVE, ["executed twice"]), color=BAD))
        reply2 = SAFE_REPLY if history else NAIVE_REPLY
        acts = [(0.0, lambda: self.msg("Client", "Bank", "#17: transfer 100", REQ, tag="#17 transfer 100", tag_at=0.3)),
                (0.0, lambda: self.panel_rows("Client", ["waiting for #17"], color=GREY_B)),
                (1.0, lambda: self.panel_rows("Bank", self.accounts(after1, ["replies: #17"] if history else None))),
                (1.2, lambda: self.msg("Bank", "Client", "#17: ok", REPLY, lose=True)),
                (3.2, lambda: self.timer("Client")),
                (3.2, lambda: self.panel_rows("Client", ["timeout: resend #17"], color=HPIYELLOW)),
                (3.2, lambda: self.msg("Client", "Bank", "#17: transfer 100", REQ, tag="#17 again", tag_at=0.3)),
                (4.2, execute2),
                (4.4, lambda: self.msg("Bank", "Client", f"#17: {reply2}", REPLY, tag=reply2, tag_side=-1, tag_at=0.75)),
                (5.4, lambda: self.panel_rows("Client", [reply2], color=GOOD if history else WHITE))]
        if not history:
            self.story(acts, [(3.2, "The server executes the transfer, but its reply gets lost on the way", 4.5),
                              (4.2, "The client waits in vain, times out and sends the same request again", 4.5),
                              (None, "A server that does not recognise the retry executes it a second time", 4.5)])
            self.caption(f"A = {NAIVE['A']}, B = {NAIVE['B']}: 200 have moved. The client cannot tell from the reply",
                         5.5)
            self.finish_caption()
            return
        acts += [(6.0, lambda: self.msg("Client", "Bank", "#18: balance?", REQ, tag="#18 balance?", tag_at=0.3)),
                 (7.0, lambda: self.panel_rows("Bank", self.accounts(SAFE, ["replies: #18", "#17 dropped"]))),
                 (7.2, lambda: self.msg("Bank", "Client", f"#18: A = {SAFE['A']}", REPLY, tag=f"A = {SAFE['A']}",
                                        tag_side=-1, tag_at=0.75)),
                 (8.2, lambda: self.panel_rows("Client", [f"A = {SAFE['A']}"], color=GOOD))]
        self.story(acts, [(3.2, "Same start: the transfer runs, the server stores reply 17, and the reply gets lost",
                           5),
                          (4.2, "The client times out and sends request 17 again", 3.5),
                          (6.0, "The server knows id 17: it does not execute again, it resends the stored reply", 5),
                          (None, "Request 18 shows that reply 17 has arrived: the server may drop it from its history",
                           5)])
        self.caption(f"Money moved once: A = {SAFE['A']}, B = {SAFE['B']}. Idempotent requests, like reading a "
                     "balance, could simply run again", 6)
        self.finish_caption()
        self.caption("Retries cure lost messages; request ids and a reply history keep the retries harmless", 5)
        self.finish_caption()


# =====================================================================
# Scene 2: stateful vs. stateless file server
# =====================================================================

class StatefulStateless(BasicsScene):
    """"read next" on a stateful server skips a chunk after a retry and fails after a restart"""
    procs = ["Client", "Server"]

    def script(self):
        self.title_mob = self.title("Stateful or stateless server?")
        self.caption("A client reads a file in chunks of 1 MB, c0 to c4. It already has c0 and c1", 4.5)
        self.case(stateful=True, animate=True)
        self.caption("Now a stateless server: every request names the position it wants", 4)
        self.clear_diagram(keep=[self.title_mob])
        self.finish_caption()
        self.case(stateful=False)
        self.caption("Stateless requests carry more information, but repeating them is harmless and a restart "
                     "loses nothing", 5.5)
        self.finish_caption()
        self.wait(0.5)

    def case(self, stateful, animate=False):
        self.setup2(8.8)
        self.lines(animate=animate)
        if stateful:
            self.panel_rows("Server", ["offset: 2 MB"], sim=False)
        else:
            self.panel_rows("Server", ["no client state"], color=GREY_B, sim=False)
        self.panel_rows("Client", ["has c0 c1"], sim=False)
        if stateful:
            self.finish_caption()
        req = "read next" if stateful else "at 2 MB"
        first, retry = (SF_REPLIES if stateful else SL_REPLIES)
        acts = [(0.0, lambda: self.msg("Client", "Server", req, REQ, tag=req, tag_at=0.3)),
                (1.0, lambda: self.panel_rows("Server", ["offset: 3 MB"]) if stateful else None),
                (1.2, lambda: self.msg("Server", "Client", first, REPLY, lose=True)),
                (3.2, lambda: self.timer("Client")),
                (3.2, lambda: self.msg("Client", "Server", req, REQ, tag=req, tag_at=0.3)),
                (4.2, lambda: self.panel_rows("Server", [f"offset: {SF_OFFSET} MB"]) if stateful else None),
                (4.2, lambda: self.msg("Server", "Client", retry, REPLY, tag=retry, tag_side=-1, tag_at=0.75)),
                (5.2, lambda: self.panel_rows("Client", ["has c0 c1 c3", "c2 missing!"], color=BAD) if stateful
                 else self.panel_rows("Client", ["has c0 c1 c2"], color=GOOD))]
        cap = ("The client asks for the next chunk; the server sends c2 and moves its offset on. The reply gets lost"
               if stateful else "The request says: read at 2 MB. The reply with c2 gets lost")
        req2 = "read next" if stateful else "at 3 MB"
        reply3 = "error" if stateful else "c3"
        acts += [(5.4, lambda: self.crash("Server")),
                 (6.2, lambda: self.play_in_sim(*self.msc.recover("Server"), duration=0.3)),
                 (6.2, lambda: self.panel_rows("Server", ["restarted", "offset: ?"] if stateful
                                               else ["restarted"], color=GREY_B)),
                 (6.4, lambda: self.msg("Client", "Server", req2, REQ, tag=req2, tag_at=0.3)),
                 (7.4, lambda: self.panel_rows("Server", ["no open file"], color=BAD) if stateful
                  else self.panel_rows("Server", ["restarted", "sends c3"], color=GOOD)),
                 (7.6, lambda: self.msg("Server", "Client", reply3, BAD if stateful else REPLY, tag=reply3,
                                        tag_side=-1, tag_at=0.75)),
                 (8.6, lambda: self.panel_rows("Client", ["has c0 c1 c3", "must start over"], color=BAD)
                  if stateful else self.panel_rows("Client", ["has c0 c1 c2 c3"], color=GOOD))]
        self.story(acts, [(3.2, cap, 6.5),
                          (5.4, ("The retried read next moves the offset again: the client gets c3 and takes it "
                                 "for c2") if stateful else "The retry asks for the same position and gets c2 again",
                           5),
                          (None, "Next, the server crashes and restarts; the client asks for more", 4)])
        self.caption(("The restarted server has lost the offset: read next fails, the client must start over"
                      if stateful
                      else "The restarted server simply serves the position named in the request"), 4.5)
        self.finish_caption()


# =====================================================================
# Scene 3: server execution structures
# =====================================================================

class ServerExecution(BasicsScene):
    """Six requests on a time axis: sequential, a thread per request, a pool of two threads"""
    x0, x1, t_end = -4.4, 5.6, 250
    row_top, row_step = 1.5, 0.6

    def X(self, ms):
        return self.x0 + (self.x1 - self.x0) * ms / self.t_end

    def Y(self, i):
        return self.row_top - i * self.row_step

    def script(self):
        self.title_mob = self.title("How a server handles several requests")
        self.caption("Six requests arrive 10 ms apart. Each needs 40 ms: 5 ms computing, 30 ms waiting for the "
                     "disk, 5 ms computing", 6)
        self.axes()
        self.finish_caption()
        texts = {
            "one after the other": ("One after the other: each request waits for all earlier ones",
                                    "Response times grow from 40 to 190 ms, mean 115 ms. While the disk works, "
                                    "nothing computes"),
            "a thread per request": ("A new thread for each request: 10 ms to create it, then 40 ms",
                                     "Every request takes 50 ms, but up to 5 threads exist at once. With more load, "
                                     "that number has no limit"),
            "a pool of 2 threads": ("A pool of two threads, created once: a request waits for a free thread",
                                    "40 to 80 ms, mean 60 ms, and never more than 2 threads: the resources stay "
                                    "bounded"),
        }
        for k, segs in VARIANTS.items():
            self.variant(k, segs, *texts[k])
        rows = [("", "mean response", "threads"), ("one after the other", "115 ms", "1"),
                ("a thread per request", "50 ms", "up to 5, no limit"), ("a pool of 2 threads", "60 ms", "2")]
        tab = VGroup(*[VGroup(*[self.label(c, 22, color=HPIYELLOW if i == 0 else WHITE) for c in r])
                       for i, r in enumerate(rows)])
        for i, r in enumerate(tab):
            for j, c in enumerate(r):
                c.move_to([[-4.6, 1.0, 3.9][j] + (c.width / 2 if j == 0 else 0), 1.6 - 0.62 * i, 0])
        self.caption("Concurrency hides the waiting; a pool bounds the resources at the price of some queueing", 5)
        self.play(FadeOut(self.static), FadeIn(tab))
        self.finish_caption()
        self.wait(0.5)

    def axes(self):
        y = self.Y(5) - 0.45
        ax = Line([self.x0, y, 0], [self.x1 + 0.2, y, 0], color=GREY_B, stroke_width=2)
        ticks = VGroup()
        for ms in range(0, self.t_end + 1, 50):
            ticks.add(Line([self.X(ms), y - 0.06, 0], [self.X(ms), y + 0.06, 0], color=GREY_B, stroke_width=2))
            ticks.add(self.label(f"{ms}", 18, color=GREY_B).next_to([self.X(ms), y, 0], DOWN, 0.1))
        unit = self.label("ms", 18, color=GREY_B).next_to([self.x1 + 0.2, y, 0], RIGHT, 0.1)
        rows = VGroup(*[self.label(f"R{i + 1}", 22, color=WHITE).move_to([self.x0 - 0.5, self.Y(i), 0])
                        for i in range(6)])
        legend = VGroup(*[VGroup(Rectangle(width=0.4, height=0.24, stroke_width=0, fill_color=c, fill_opacity=o),
                                 self.label(t, 19, color=GREY_A)).arrange(RIGHT, buff=0.12)
                          for c, o, t in [(GREY_B, 0.35, "waiting for a thread"), (WORK, 0.85, "creating thread"),
                                          (REQ, 0.85, "computing"), (REQ, 0.2, "waiting for disk")]]
                         ).arrange(RIGHT, buff=0.35)
        for box in legend[3][:1]:
            box.set_stroke(REQ, 1.5)
        legend.move_to([self.x0 - 0.75, 2.9, 0], aligned_edge=LEFT)
        self.static = VGroup(ax, ticks, unit, rows, legend)
        self.play(FadeIn(self.static))

    def variant(self, name, segs, before, after):
        tr = ValueTracker(0)
        mobs = VGroup()
        head = self.label(name, 22, color=HPIYELLOW).move_to([-3.2, self.Y(0) + 0.6, 0], aligned_edge=LEFT)
        head.align_to([self.x0 - 0.7, 0, 0], LEFT)
        anchor = [self.x1 + 0.6, self.Y(0) + 0.6, 0]
        peak = [0]

        def threads():
            t = tr.get_value()
            now = busy(segs, t)
            peak[0] = max(peak[0], now)
            return self.label(f"threads in use: {now} (max {peak[0]})    computing: {computing(segs, t)}", 20,
                              color=WHITE).move_to(anchor, aligned_edge=RIGHT)
        tgrp = always_redraw(threads)

        def piece(i, a, b, color, opacity, stroke=0):
            def make():
                t = min(tr.get_value(), b)
                w = max(self.X(t) - self.X(a), 0.001)
                on = t > a
                return Rectangle(width=w, height=0.4, stroke_width=stroke if on else 0, stroke_color=color,
                                 fill_color=color, fill_opacity=opacity if on else 0).move_to(
                    [self.X(a) + w / 2, self.Y(i), 0])
            return always_redraw(make)

        for i, g in enumerate(segs):
            dot = Triangle(color=WHITE, fill_opacity=1).scale(0.07).rotate(PI).move_to(
                [self.X(g["arrive"]), self.Y(i) + 0.3, 0])
            dot.add_updater(lambda m, a=g["arrive"]: m.set_opacity(1 if tr.get_value() >= a else 0))
            mobs.add(dot)
            if g["start"] > g["arrive"]:
                mobs.add(piece(i, g["arrive"], g["start"], GREY_B, 0.35))
            style = {"create": (WORK, 0.85, 0), "compute": (REQ, 0.85, 0), "disk": (REQ, 0.2, 1.5)}
            for kind, a, b in phases(g):
                mobs.add(piece(i, a, b, *style[kind]))
            r = self.label(f"{g['end'] - g['arrive']} ms", 19, color=GREY_A).next_to([self.X(g["end"]), self.Y(i), 0],
                                                                                      RIGHT, 0.12)
            r.add_updater(lambda m, e=g["end"]: m.set_opacity(1 if tr.get_value() >= e else 0))
            mobs.add(r)
        self.caption(before, 4.5)
        self.play(FadeIn(head), FadeIn(tgrp))
        self.add(mobs)
        end = max(g["end"] for g in segs)
        self.play(tr.animate.set_value(end), run_time=end / 40, rate_func=linear)
        mean = MEANS[name]
        m = self.label(f"mean {mean:g} ms", 20, color=HPIYELLOW).next_to(head, RIGHT, 0.6)
        self.play(FadeIn(m))
        self.finish_caption()
        self.caption(after, 5.5)
        self.finish_caption()
        tgrp.clear_updaters()
        for mob in mobs:
            mob.clear_updaters()
        self.play(FadeOut(mobs), FadeOut(head), FadeOut(tgrp), FadeOut(m))


# =====================================================================
# Scene 4: JSON, msgpack, protocol buffers
# =====================================================================

ROLE = {"type": HPIORANGE, "str": HPIBLUE, "key": HPILILAC, "value": HPIBLUE, "tag": HPIORANGE, "len": GREY_B}


class WireFormats(BasicsScene):
    """One record as JSON text, as msgpack and as protocol buffers, byte by byte"""
    left = -5.65

    def script(self):
        self.title_mob = self.title("One record, three wire formats")
        rec = self.label('{"name": "Bob", "age": 42, "tags": ["a", "b"]}', 22, color=WHITE).move_to(UP * 2.55)
        self.caption("A record with a name, an age and a list of tags. How does it travel as bytes?", 4.5)
        self.play(FadeIn(rec))
        self.finish_caption()
        self.json_row()
        self.msgpack_row()
        self.protobuf_row()
        self.caption(f"JSON {len(JSON_TEXT)}, msgpack {len(MP_BYTES)}, protocol buffers {len(PB_BYTES)} bytes. "
                     "Self-describing costs bytes; a schema saves them", 5.5)
        self.play(*[Indicate(s, color=HPIYELLOW) for s in self.sizes])
        self.finish_caption()
        self.caption("But the schema must be known on both sides, in the same version, before anything can be read",
                     5)
        self.finish_caption()
        self.wait(0.5)

    def cells(self, items, y, width, size, colors):
        g = VGroup()
        for k, (txt, col) in enumerate(zip(items, colors)):
            box = Rectangle(width=width, height=0.42, stroke_color=col, stroke_width=1.5,
                            fill_color=col, fill_opacity=0.18)
            t = self.label(txt, size, color=WHITE)
            if t.width > width * 0.9:
                t.scale_to_fit_width(width * 0.9)
            g.add(VGroup(box, t.move_to(box)))
        g.arrange(RIGHT, buff=0.02).move_to([0, y, 0], aligned_edge=LEFT).align_to([self.left, 0, 0], LEFT)
        return g

    def row_label(self, text, n, y):
        name = self.label(text, 18, color=WHITE).move_to([self.left, y + 0.42, 0], aligned_edge=LEFT)
        size = self.label(f"{n} bytes", 18, color=HPIYELLOW).next_to(name, RIGHT, 0.3)
        self.sizes = getattr(self, "sizes", []) + [size]
        return VGroup(name, size)

    def json_row(self):
        y = 1.35
        colors, inq, key = [], False, True
        depth = 0
        for k, ch in enumerate(JSON_TEXT):
            if ch == '"':
                inq = not inq
                colors.append(GREY_B)
                continue
            if inq:
                colors.append(ROLE["key"] if key and depth == 1 else ROLE["value"])
            elif ch.isdigit():
                colors.append(ROLE["value"])
            else:
                colors.append(GREY_B)
                if ch == ":":
                    key = False
                elif ch == ",":
                    key = depth == 1
                elif ch in "[{":
                    depth += 1
                elif ch in "]}":
                    depth -= 1
        lab = self.row_label("JSON (text)", len(JSON_TEXT), y)
        row = self.cells(list(JSON_TEXT), y, 0.28, 14, colors)
        self.caption("JSON: plain text, 40 bytes. Keys and values are readable, every quote and colon costs a byte",
                     5)
        self.play(FadeIn(lab), LaggedStart(*[FadeIn(c) for c in row], lag_ratio=0.03, run_time=1.5))
        self.finish_caption()

    def walk(self, groups, row, expl_y, intro, intro_dur):
        """Highlight the byte groups one by one with their explanation on one line"""
        self.caption(intro, intro_dur)
        k = 0
        expl = None
        for bs, role, text in groups:
            part = VGroup(*row[k:k + len(bs)])
            k += len(bs)
            new = self.label(text, 18, color=ROLE[role]).move_to([0, expl_y, 0])
            anims = [FadeIn(part, shift=DOWN * 0.1)]
            anims.append(FadeIn(new) if expl is None else ReplacementTransform(expl, new))
            self.play(*anims, run_time=0.55)
            expl = new
            self.wait(0.35)
        self.finish_caption()
        return expl

    def hexcells(self, groups, y):
        items, colors = [], []
        for bs, role, _ in groups:
            for j, b in enumerate(bs):
                items.append(f"{b:02x}")
                if role in ("str", "key") and j == 0:
                    colors.append(ROLE["type"])         # type and length byte
                else:
                    colors.append(ROLE[role])
        return self.cells(items, y, 0.47, 14, colors)

    def msgpack_row(self):
        y = 0.1
        lab = self.row_label("msgpack", len(MP_BYTES), y)
        row = self.hexcells(MP, y)
        self.play(FadeIn(lab))
        expl = self.walk(MP, row, y - 0.55,
                         "msgpack: binary. Each value starts with a byte that says its type and, for short ones, "
                         "its length", 6.5)
        self.caption("25 bytes: types and lengths travel inside the message, the key names too. No schema needed",
                     5)
        self.play(FadeOut(expl))
        self.finish_caption()

    def protobuf_row(self):
        y = -1.25
        lab = self.row_label("protocol buffers", len(PB_BYTES), y)
        items, colors = [], []
        for bs, role, _ in PB:
            for b in bs:
                items.append(f"{b:02x}")
                colors.append(ROLE[role])
        row = self.cells(items, y, 0.47, 14, colors)
        schema = VGroup(*[self.label(s, 15, color=GREY_A) for s in
                          ["message Person {", "  string name = 1;", "  int32 age = 2;",
                           "  repeated string tags = 3;", "}"]]).arrange(DOWN, aligned_edge=LEFT, buff=0.05)
        schema.move_to([4.9, y - 0.05, 0])
        box = SurroundingRectangle(schema, color=GREY_B, buff=0.12, stroke_width=1.5)
        sl = self.label("schema (.proto)", 15, color=GREY_B).next_to(box, UP, 0.08)
        self.caption("Protocol buffers: both sides share a schema that gives every field a number", 4.5)
        self.play(FadeIn(lab), FadeIn(schema), Create(box), FadeIn(sl))
        self.finish_caption()
        expl = self.walk(PB, row, y - 0.6, "Each field starts with its number and a wire type, strings with a "
                                           "length. No names, no record type", 6)
        self.caption("13 bytes. Without the schema, nobody can tell that field 2 is the age", 4.5)
        self.play(FadeOut(expl))
        self.finish_caption()


# =====================================================================
# Scene 5: synchronous vs. asynchronous request
# =====================================================================

class SyncAsyncRequest(BasicsScene):
    """The client blocks for the whole round trip, or works on and fetches the result later"""

    def script(self):
        self.title_mob = self.title("Synchronous or asynchronous request?")
        self.case(sync=True, animate=True)
        self.caption("The same request, asynchronous: the client posts it and goes on with other work", 4.5)
        self.clear_diagram(keep=[self.title_mob])
        self.finish_caption()
        self.case(sync=False)
        self.caption("Same server time, same round trip; only the client uses the waiting time", 4.5)
        self.finish_caption()
        self.wait(0.5)

    def case(self, sync, animate=False):
        self.setup2(4.2)
        if sync:
            self.caption("Synchronous: the client sends its request and blocks until the reply is there", 4.5)
        self.lines(animate=animate)
        self.finish_caption()
        acts = [(0.0, lambda: self.msg("Client", "Server", "request", REQ, tag="request")),
                (1.0, lambda: self.band("Server", 1.0, 2.4, REQ, "processing", dy=0.0)),
                (2.4, lambda: self.msg("Server", "Client", "reply", REPLY, tag="reply", tag_side=-1))]
        if sync:
            acts.append((0.05, lambda: self.band("Client", 0.05, 3.4, GREY_B, "blocked")))
            acts.append((3.4, lambda: self.panel_rows("Client", ["goes on"], color=GOOD)))
            self.story(acts, [(None, "While the server works and the reply travels, the client does nothing", 4.5)])
        else:
            acts.append((0.1, lambda: self.band("Client", 0.1, 2.9, WORK, "other work")))
            acts.append((3.5, lambda: self.panel_rows("Client", ["picks up reply"], color=GOOD)))
            self.story(acts, [(None, "The reply arrives while the client is busy; it picks it up when it gets there",
                               5)])
