"""RPC and microservice videos for ch_03: stubs and skeletons, copy-and-restore vs. call by
reference, the alternating-bit protocol under delay, scaling out a microservice chain.

Scene plan: rpc_scenes.org (scenes 1, 2, 4, 5; scenes 3 and 6 dropped). Requests blue,
replies teal, wrong results red, correct results green, registration green. Numbers come from
the small models below and are asserted.

Render (480p while scenes change; -qh only for the final version):
    manim -ql rpc.py StubSkeleton CopyRestore AlternatingBit ScaleOut
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/rpc/480p15
"""
from manim import *

from pathlib import Path
import heapq
import json
import sys

HERE = Path(__file__).parent
sys.path.append(str(HERE.parent.parent / "ch_07_mcast_ncs" / "videos"))
sys.path.append(str(HERE.parent.parent / "ch_12_distTransactions" / "videos"))
from spacetime import *                 # noqa: E402,F403
from transactions import TxScene        # noqa: E402

REQ, REPLY, BAD, GOOD, REG = HPIBLUE, HPITEAL, HPIRED, HPIGREEN, HPIGREEN


# =====================================================================
# Models
# =====================================================================

# --- scene 1: add(3, 4) as JSON-RPC ---
def add(a, b):
    return a + b


REQUEST = json.dumps({"jsonrpc": "2.0", "method": "add", "params": [3, 4], "id": 1})
_req = json.loads(REQUEST)
RESULT = add(*_req["params"])
REPLY_JSON = json.dumps({"jsonrpc": "2.0", "result": RESULT, "id": _req["id"]})
assert RESULT == 7 and json.loads(REPLY_JSON)["id"] == 1


# --- scene 2: f(&a, &a) with f incrementing both parameters ---
def by_reference(a=42):
    mem = {"a": a}
    x = y = "a"                          # both parameters name the same cell
    mem[x] += 1
    mem[y] += 1
    return mem["a"]


def copy_restore(a=42):
    x, y = a, a                          # two copies travel to the callee
    x += 1
    y += 1
    a = x                                # restore x into a ...
    a = y                                # ... then y into a: the last restore wins
    return a


assert (by_reference(), copy_restore()) == (44, 43)


# --- scene 4: alternating-bit protocol; messages only delayed, never lost ---
def alternating_bit(n_packets, delays, timeout=2.5):
    """Sender A, receiver B, SN 0/1. delays[(label, k)] = travel time of the k-th message with
    that label (default 1). Returns the message log and what B delivered/dropped"""
    q, seq, log = [], 0, []
    sent = {}
    state = {"k": 1, "sn": 0, "timer": None, "exp": 0, "done": False}
    delivered, dropped = [], []

    def send(t, src, label, payload):
        sent[label] = sent.get(label, 0) + 1
        d = delays.get((label, sent[label]), 1.0)
        nonlocal seq
        seq += 1
        log.append((t, src, label, d))
        heapq.heappush(q, (t + d, seq, "to_" + ("B" if src == "A" else "A"), payload))

    def send_packet(t):
        k, sn = state["k"], state["sn"]
        send(t, "A", f"P{k}, SN {sn}", ("P", k, sn))
        nonlocal seq
        seq += 1
        state["timer"] = (t + timeout, seq)
        heapq.heappush(q, (t + timeout, seq, "timeout", seq))

    send_packet(0.0)
    while q:
        t, s, kind, payload = heapq.heappop(q)
        if kind == "timeout":
            if not state["done"] and state["timer"] and state["timer"][1] == payload:
                log.append((t, "A", "timeout", 0))
                send_packet(t)
        elif kind == "to_B":
            _, k, sn = payload
            if sn == state["exp"]:
                delivered.append(k)
                state["exp"] ^= 1
            else:
                dropped.append(k)
                log.append((t, "B", "dropped", 0))
            send(t, "B", f"A{sn}", ("A", sn))
        else:
            _, sn = payload
            if not state["done"] and sn == state["sn"]:
                state["timer"] = None
                state["k"] += 1
                state["sn"] ^= 1
                if state["k"] > n_packets:
                    state["done"] = True
                else:
                    send_packet(t)
    return log, delivered, dropped


RUN1 = alternating_bit(2, {})
RUN2 = alternating_bit(2, {("P2, SN 1", 1): 4.5})
RUN3 = alternating_bit(4, {("A0", 1): 7.5, ("P3, SN 0", 1): 5.0})
assert RUN1[1:] == ([1, 2], [])
assert RUN2[1:] == ([1, 2], [2])                    # late first copy of P2: dropped, harmless
assert RUN3[1:] == ([1, 2, 3], [1, 4])              # P4 dropped although nothing was lost


# --- scene 5: chain of three services, 10 / 100 / 10 ms per request ---
def throughput(ms, instances):
    caps = [n * 1000 / m for m, n in zip(ms, instances)]
    return min(caps), caps


T1 = throughput([10, 100, 10], [1, 1, 1])
T2 = throughput([10, 50, 10], [1, 1, 1])
T3 = throughput([10, 100, 10], [1, 10, 1])
assert (T1[0], T2[0], T3[0]) == (10, 20, 100) and T3[1] == [100, 100, 100]


# =====================================================================
# Scene 1: stub and skeleton
# =====================================================================

class StubSkeleton(MessageScene):
    """add(3, 4) through client stub, network and server skeleton, and 7 back"""
    XS = [-5.35, -2.55, 2.55, 5.35]
    Y = 0.55

    def box(self, k, name, line, color):
        r = RoundedRectangle(corner_radius=0.1, width=2.55, height=1.45, stroke_color=color,
                             stroke_width=2).move_to([self.XS[k], self.Y, 0])
        n = self.label(name, 25, color=color).move_to(r.get_top() + DOWN * 0.38)
        l = self.label(line, 24, color=WHITE).move_to(r.get_center() + DOWN * 0.25)
        return VGroup(r, n, l)

    def token(self, text, color, k):
        t = self.label(text, 24, color=color)
        bg = RoundedRectangle(corner_radius=0.08, width=t.width + 0.3, height=t.height + 0.24,
                              stroke_color=color, stroke_width=1.5, fill_color=BLACK, fill_opacity=1)
        return VGroup(bg, t).move_to([self.XS[k], self.Y + 1.45, 0])

    def move(self, tok, k, run_time=1.0):
        self.play(tok.animate.move_to([self.XS[k], self.Y + 1.45, 0]), run_time=run_time)

    def wire(self, text, color):
        t = self.label(text, 22, color=color)
        if t.width > 13.0:
            t.scale_to_fit_width(13.0)
        bg = RoundedRectangle(corner_radius=0.08, width=t.width + 0.3, height=t.height + 0.25,
                              stroke_color=color, stroke_width=1.2)
        return VGroup(bg, t.move_to(bg)).move_to([0, -1.35, 0])

    def script(self):
        self.title("Stub and skeleton: a remote call that looks local")
        boxes = [self.box(0, "Caller", "x = add(3, 4)", WHITE),
                 self.box(1, "Client stub", "add(a, b)", REQ),
                 self.box(2, "Server skeleton", "calls add", REPLY),
                 self.box(3, "Callee", "add(a, b)", WHITE)]
        frames = VGroup()
        for i, name in ((0, "Machine A"), (2, "Machine B")):
            g = VGroup(boxes[i][0], boxes[i + 1][0])
            fr = DashedVMobject(SurroundingRectangle(g, buff=0.3, color=GREY_B, stroke_width=1.5),
                                num_dashes=60)
            frames.add(fr, self.label(name, 21, color=GREY_B).next_to(fr, DOWN, 0.12))
        net = Line([self.XS[1] + 1.25, self.Y, 0], [self.XS[2] - 1.25, self.Y, 0], color=GREY_B)
        netl = self.label("network", 21, color=GREY_B).next_to(net, DOWN, 0.12)
        self.caption("Caller and callee sit on different machines. Two helpers stand between them", 4.5)
        self.play(*[FadeIn(b) for b in boxes], FadeIn(frames), Create(net), FadeIn(netl), run_time=1.2)
        self.finish_caption()

        call = self.token("add(3, 4)", WHITE, 0)
        self.caption("The caller calls add(3, 4) as if add were a local function: it calls the stub", 4.5)
        self.play(FadeIn(call))
        self.move(call, 1)
        self.finish_caption()

        req = self.wire(REQUEST, REQ)
        env = self.token("request, id 1", REQ, 1)
        self.caption("The stub marshals the call: method name and parameters become a JSON-RPC request", 5)
        self.play(FadeIn(req), ReplacementTransform(call, env))
        self.finish_caption()
        self.caption("The request travels over the network to the skeleton on machine B", 3.5)
        self.move(env, 2, run_time=1.6)
        self.finish_caption()

        call2 = self.token("add(3, 4)", WHITE, 2)
        self.caption("The skeleton unmarshals it and calls the real add with 3 and 4", 4)
        self.play(ReplacementTransform(env, call2), FadeOut(req))
        self.move(call2, 3)
        self.finish_caption()

        res = self.token(f"return {RESULT}", GOOD, 3)
        self.caption(f"add computes {RESULT} and returns, to the skeleton, as to any local caller", 4)
        self.play(ReplacementTransform(call2, res))
        self.move(res, 2)
        self.finish_caption()

        rep = self.wire(REPLY_JSON, REPLY)
        env2 = self.token("reply, id 1", REPLY, 2)
        self.caption("The skeleton marshals the result into a reply. The id ties it to request 1", 4.5)
        self.play(FadeIn(rep), ReplacementTransform(res, env2))
        self.move(env2, 1, run_time=1.6)
        self.finish_caption()

        ret = self.token(f"{RESULT}", GOOD, 1)
        done = self.label(f"x = {RESULT}", 24, color=GOOD).move_to(boxes[0][2])
        self.caption(f"The stub unmarshals the reply and returns {RESULT}. The caller never saw the network", 4.5)
        self.play(ReplacementTransform(env2, ret), FadeOut(rep))
        self.move(ret, 0)
        self.play(ReplacementTransform(boxes[0][2], done), FadeOut(ret))
        self.finish_caption()
        self.caption("Stub and skeleton play the missing half of a local call, on each side", 4)
        self.play(Indicate(boxes[1][0], color=HPIYELLOW), Indicate(boxes[2][0], color=HPIYELLOW))
        self.finish_caption()
        self.wait(0.5)


# =====================================================================
# Scene 2: copy and restore vs. call by reference
# =====================================================================

class CopyRestore(MessageScene):
    """f(&a, &a) with f incrementing both: call by reference gives 44, copy-and-restore 43"""

    def cell(self, name, value, pos, color=WHITE):
        r = Square(side_length=1.15, stroke_color=color, stroke_width=2.5).move_to(pos)
        v = self.label(str(value), 32, color=WHITE).move_to(r)
        n = self.label(name, 27, color=GREY_B).next_to(r, LEFT, 0.18)
        return VGroup(r, v, n)

    def setv(self, cell, value, color=WHITE):
        new = self.label(str(value), 32, color=color).move_to(cell[0])
        self.play(Transform(cell[1], new), Indicate(cell[0], color=color), run_time=0.7)

    def script(self):
        self.title("Copy and restore is not call by reference")
        code = VGroup(*[self.label(s, 26, color=WHITE) for s in
                        ("int a = 42;", "void f(int *x, int *y) { (*x)++; (*y)++; }", "f(&a, &a);")])
        code.arrange(DOWN, aligned_edge=LEFT, buff=0.12).move_to([0, 2.3, 0])
        self.caption("a is 42. f gets two pointers and increments what each points to. We pass a twice", 5)
        self.play(FadeIn(code))
        self.finish_caption()
        div = DashedLine([0, 1.35, 0], [0, -2.4, 0], color=GREY_D)
        h1 = self.label("Call by reference (local)", 26, color=REQ).move_to([-3.6, 1.1, 0])
        h2 = self.label("Copy and restore (RPC)", 26, color=REPLY).move_to([3.6, 1.1, 0])
        self.play(Create(div), FadeIn(h1), FadeIn(h2), run_time=0.6)

        # left: both parameters point to the same cell
        a = self.cell("a", 42, [-3.6, -0.75, 0])
        px = self.label("x", 27, color=REQ).move_to([-5.5, 0.5, 0])
        py = self.label("y", 27, color=REQ).move_to([-1.7, 0.5, 0])
        ax = Arrow(px.get_bottom(), a[0].get_corner(UL), buff=0.1, color=REQ, stroke_width=3)
        ay = Arrow(py.get_bottom(), a[0].get_corner(UR), buff=0.1, color=REQ, stroke_width=3)
        self.caption("Locally, x and y both point to the same cell a", 3.5)
        self.play(FadeIn(a), FadeIn(px), FadeIn(py), GrowArrow(ax), GrowArrow(ay))
        self.finish_caption()
        self.caption("(*x)++ makes a 43, then (*y)++ makes a 44", 3.5)
        self.play(Indicate(px, color=HPIYELLOW))
        self.setv(a, 43)
        self.play(Indicate(py, color=HPIYELLOW))
        self.setv(a, by_reference(), GOOD)
        self.finish_caption()

        # right: two copies travel to the callee, both come back
        ca = self.cell("a", 42, [1.9, -0.3, 0])
        cl = self.label("caller", 22, color=GREY_B).next_to(ca, DOWN, 0.15)
        x = self.cell("x", 42, [5.5, 0.3, 0])
        y = self.cell("y", 42, [5.5, -1.15, 0])
        x[1].set_opacity(0)
        y[1].set_opacity(0)
        ce = self.label("callee", 22, color=GREY_B).next_to(y, DOWN, 0.12)
        self.caption("With RPC there is no shared memory. The stub copies a twice: x and y each get 42", 5)
        self.play(FadeIn(ca), FadeIn(cl), FadeIn(x[0]), FadeIn(x[2]), FadeIn(y[0]), FadeIn(y[2]),
                  FadeIn(ce))
        for c in (x, y):
            v = ca[1].copy()
            self.play(v.animate.move_to(c[0]), run_time=0.8)
            self.remove(v)
            c[1].set_opacity(1)
        self.finish_caption()
        self.caption("The callee increments x and y: two separate cells, each becomes 43", 4)
        self.setv(x, 43)
        self.setv(y, 43)
        self.finish_caption()
        self.caption("On return both copies are restored into a: first x, then y. Each writes 43", 4.5)
        for c in (x, y):
            v = c[1].copy()
            self.play(v.animate.move_to(ca[0]), run_time=0.8)
            self.remove(v)
            self.setv(ca, 43, BAD if c is y else WHITE)
        self.finish_caption()
        res = self.label(f"a = {by_reference()}", 30, color=GOOD).move_to([-3.6, -2.05, 0])
        res2 = self.label(f"a = {copy_restore()}", 30, color=BAD).move_to([1.9, -2.05, 0])
        self.caption(f"{by_reference()} against {copy_restore()}: when two parameters alias, copy and restore "
                     "gives a different result", 5)
        self.play(FadeIn(res), FadeIn(res2))
        self.finish_caption()
        self.caption("Usually the two agree. The difference shows only when the callee sees the same "
                     "variable twice", 6)
        self.finish_caption()
        self.wait(0.5)


# =====================================================================
# Scene 4: alternating-bit protocol under delay
# =====================================================================

class AlternatingBit(TxScene):
    """Three runs of a one-bit acknowledgement protocol; the third loses P4 without any loss"""
    procs = ["A", "B"]
    top = 1.45
    state_size = 24
    tag_size = 21
    line_label = 30
    left, right = -5.7, 3.45
    panel_x = 3.8

    def setup2(self, t_max):
        self.setup_tx(t_max=t_max, step=2.9)

    def run_log(self, log, steps, panels):
        """Replays the model's message log; panels: (t, name, rows, color)"""
        acts = []
        colors = {"A": REQ, "B": REPLY}
        for t, src, label, d in log:
            if label == "timeout":
                acts.append((t, lambda: self.timer("A")))
                continue
            if label == "dropped":
                acts.append((t, lambda: self.note("B", "dropped", BAD, side=DOWN, size=20)))
                continue
            dst = "B" if src == "A" else "A"
            side = 1 if src == "A" else -1
            acts.append((t, lambda s=src, dd=dst, l=label, tr=d, sd=side:
                         self.msg(s, dd, l, colors[s], travel=tr, tag=l, tag_at=0.2 if tr > 2 else 0.3,
                                  tag_side=sd)))
        for t, name, rows, color in panels:
            acts.append((t, lambda n=name, r=rows, c=color: self.state(n, r[0], color=c, extra=r[1:])))
        self.story(acts, steps)

    def start(self, t_max, title_mob, animate=False):
        self.setup2(t_max)
        self.lines(animate=animate)
        self.states([("A", "sends P1, SN 0"), ("B", "expects SN 0")])

    def script(self):
        tm = self.title("One-bit acknowledgements under delay")
        self.caption("A sends packets to B; each carries a sequence number SN, 0 or 1, and B acks that SN", 5)
        self.start(4.4, tm, animate=True)
        self.finish_caption()
        log1, _, _ = RUN1
        self.run_log(log1, [(2.0, "B delivers P1 and acks with A0. A moves on to P2 with SN 1", 4),
                            (None, "Normal operation: data and acks alternate", 3.5)],
                     [(1.0, "B", ["delivered P1", "expects SN 1"], WHITE),
                      (2.0, "A", ["sends P2, SN 1"], WHITE),
                      (3.0, "B", ["delivered P1, P2", "expects SN 0"], GOOD),
                      (4.0, "A", ["done"], GOOD)])

        self.caption("Second run: messages are never lost, but they can be delayed", 3.5)
        self.clear_diagram(keep=[tm])
        self.start(7.8, tm)
        self.finish_caption()
        log2, _, _ = RUN2
        self.run_log(log2, [(4.5, "P2 is delayed. A's timer runs out before an ack comes back", 4),
                            (6.5, "A sends P2 again; B delivers it and acks with A1", 3.5),
                            (None, "The late first copy of P2 has SN 1, B expects 0: a duplicate, dropped", 4.5)],
                     [(1.0, "B", ["delivered P1", "expects SN 1"], WHITE),
                      (2.0, "A", ["sends P2, SN 1"], WHITE),
                      (4.5, "A", ["timeout: resend P2"], HPIYELLOW),
                      (5.5, "B", ["delivered P1, P2", "expects SN 0"], WHITE),
                      (6.5, "A", ["done"], GOOD),
                      (6.5, "B", ["dropped late P2", "delivered P1, P2"], GOOD)])
        self.caption("The sequence number tells new from old. Still fine", 3)
        self.finish_caption()

        self.caption("Third run: this time an ack is delayed, for a long time", 3.5)
        self.clear_diagram(keep=[tm])
        self.start(12.6, tm)
        self.finish_caption()
        log3, _, _ = RUN3
        self.run_log(log3, [(2.5, "B delivers P1 and acks with A0, but this A0 is slow", 3.5),
                            (4.5, "A times out and resends P1. B drops the duplicate and acks again", 4.5),
                            (6.5, "A gets the second A0 and sends P2 with SN 1, which goes through", 4),
                            (8.5, "A sends P3 with SN 0. P3 is delayed", 3.5),
                            (9.5, "Now the old A0 arrives. A takes it for the ack of P3 and sends P4, SN 1", 5),
                            (11.5, "B still expects SN 0. P4 has SN 1: B takes it for a duplicate of P2", 5),
                            (None, "P3 arrives at last and is delivered", 3)],
                     [(1.0, "B", ["delivered P1", "expects SN 1"], WHITE),
                      (2.5, "A", ["timeout: resend P1"], HPIYELLOW),
                      (3.5, "B", ["dropped P1 copy", "expects SN 1"], WHITE),
                      (4.5, "A", ["sends P2, SN 1"], WHITE),
                      (5.5, "B", ["delivered P1, P2", "expects SN 0"], WHITE),
                      (6.5, "A", ["sends P3, SN 0"], WHITE),
                      (8.5, "A", ["old A0 taken as ack", "sends P4, SN 1"], BAD),
                      (9.5, "B", ["dropped P4!", "expects SN 0"], BAD),
                      (10.5, "A", ["P4 acked: done"], BAD),
                      (11.5, "B", ["delivered P1, P2, P3", "P4 never"], BAD)])
        self.caption("A believes P4 was acked; B dropped it. P4 is lost, although no message was lost", 5)
        self.finish_caption()
        self.caption("More sequence numbers only make the bad run longer: an old ack can always arrive late", 5)
        self.finish_caption()
        self.caption("With bounded sequence numbers and unbounded delay, no protocol delivers reliably", 4.5)
        self.finish_caption()
        self.wait(0.5)


# =====================================================================
# Scene 5: scaling a chain of services
# =====================================================================

class ScaleOut(MessageScene):
    """10 / 100 / 10 ms per request: scale up, scale out, then discovery via registry and load balancer"""
    XS = [-3.9, 0.6, 5.1]
    Y = 0.75
    W = 2.3

    def stage(self, k, name, ms, color=WHITE):
        r = RoundedRectangle(corner_radius=0.1, width=self.W, height=1.35, stroke_color=color,
                             stroke_width=2).move_to([self.XS[k], self.Y, 0])
        t = self.label(name, 27, color=color).move_to(r.get_center() + UP * 0.25)
        m = self.label(f"{ms} ms", 23, color=GREY_B).move_to(r.get_center() + DOWN * 0.27)
        return VGroup(r, t, m)

    def cap_label(self, k, cap, color=WHITE):
        return self.label(f"max {cap:g}/s", 24, color=color).move_to([self.XS[k], self.Y - 1.1, 0])

    def flow(self, rate, color=WHITE):
        return self.label(f"throughput: {rate:g} requests/s", 28, color=color).move_to([0.6, -1.4, 0])

    def backlog(self, n):
        dots = VGroup(*[Dot(radius=0.08, color=REQ) for _ in range(n)])
        dots.arrange(LEFT, buff=0.07).next_to([self.XS[1] - self.W / 2, self.Y + 0.95, 0], LEFT, 0)
        return dots

    def link(self, x0, x1, color=GREY_B):
        return Arrow([x0, self.Y, 0], [x1, self.Y, 0], buff=0.05, color=color, stroke_width=3,
                     max_tip_length_to_length_ratio=0.15)

    def script(self):
        self.title("Scaling a chain of services: up and out")
        h = self.W / 2
        s = [self.stage(0, "MS 1", 10), self.stage(1, "MS 2", 100), self.stage(2, "MS 3", 10)]
        a12 = self.link(self.XS[0] + h, self.XS[1] - h)
        a23 = self.link(self.XS[1] + h, self.XS[2] - h)
        inp = self.link(-6.95, self.XS[0] - h, REQ)
        inl = self.label("100/s in", 21, color=REQ).next_to(inp, UP, 0.12)
        self.caption("Every request passes three services. They need 10, 100 and 10 ms per request", 4.5)
        self.play(*[FadeIn(x) for x in s], GrowArrow(a12), GrowArrow(a23))
        self.finish_caption()
        caps = [self.cap_label(k, c, BAD if k == 1 else WHITE) for k, c in enumerate(T1[1])]
        fl = self.flow(T1[0], BAD)
        q = self.backlog(12)
        self.caption("One instance each: MS 2 manages only 10 requests per second. The chain cannot be faster", 5)
        self.play(*[FadeIn(c) for c in caps], GrowArrow(inp), FadeIn(inl))
        self.play(FadeIn(fl), LaggedStart(*[FadeIn(d) for d in q], lag_ratio=0.12, run_time=1.8))
        self.finish_caption()
        self.caption("At 100 requests per second, the queue in front of MS 2 grows by 90 every second", 4.5)
        self.play(Indicate(s[1][0], color=BAD))
        self.finish_caption()

        # scale up
        s2 = self.stage(1, "MS 2", 50, color=HPIYELLOW)
        caps2 = self.cap_label(1, T2[1][1], BAD)
        fl2 = self.flow(T2[0], BAD)
        q2 = self.backlog(9)
        self.caption("Scale up: a machine twice as fast, 50 ms per request. Now 20 requests per second", 5)
        self.play(ReplacementTransform(s[1], s2), ReplacementTransform(caps[1], caps2),
                  ReplacementTransform(fl, fl2), ReplacementTransform(q, q2))
        self.finish_caption()
        self.caption("Better, but a faster machine is expensive, and there is always a fastest one", 4.5)
        self.finish_caption()

        # scale out
        inst = VGroup(*[RoundedRectangle(corner_radius=0.05, width=0.5, height=0.5, stroke_color=HPIYELLOW,
                                         stroke_width=2) for _ in range(10)])
        inst.arrange_in_grid(rows=2, cols=5, buff=0.09).move_to([self.XS[1], self.Y, 0])
        lab = self.label("MS 2: 10 instances, 100 ms each", 22, color=HPIYELLOW).next_to(inst, UP, 0.2)
        caps3 = self.cap_label(1, T3[1][1], GOOD)
        fl3 = self.flow(T3[0], GOOD)
        a23b = self.link(inst.get_right()[0], self.XS[2] - h)
        a12b = self.link(self.XS[0] + h, inst.get_left()[0])
        self.caption("Scale out: ten ordinary instances of MS 2, each with 100 ms. Together 100 requests/s", 5)
        self.play(FadeOut(s2), FadeIn(inst), FadeIn(lab), ReplacementTransform(caps2, caps3),
                  ReplacementTransform(fl2, fl3), FadeOut(q2), ReplacementTransform(a23, a23b),
                  ReplacementTransform(a12, a12b))
        self.finish_caption()
        self.caption("Now all three services work at their limit: 100 requests per second", 4)
        self.play(*[Indicate(c, color=GOOD) for c in (caps[0], caps3, caps[2])])
        self.finish_caption()

        # discovery
        self.caption("But how does MS 1 know which instances of MS 2 exist, and where?", 4)
        self.play(FadeOut(caps[0]), FadeOut(caps3), FadeOut(caps[2]), FadeOut(fl3), FadeOut(lab),
                  FadeOut(inp), FadeOut(inl), FadeOut(a12b), s[0].animate.move_to([-5.6, self.Y, 0]))
        self.finish_caption()
        rx = (-5.6 + h + inst.get_left()[0]) / 2
        reg = RoundedRectangle(corner_radius=0.08, width=1.9, height=0.75, stroke_color=REG,
                               stroke_width=2).move_to([rx, -1.35, 0])
        gl = self.label("registry", 23, color=REG).move_to(reg)
        self.caption("New instances register with a service registry, with name and address", 4.5)
        self.play(FadeIn(reg), FadeIn(gl))
        notes = VGroup(*[Dot(radius=0.07, color=REG).move_to(b) for b in inst])
        self.play(LaggedStart(*[Succession(FadeIn(d, run_time=0.1), d.animate(run_time=0.6).move_to(reg))
                                for d in notes], lag_ratio=0.12, run_time=2.2))
        self.play(FadeOut(notes), Indicate(reg, color=REG))
        self.finish_caption()
        router = RoundedRectangle(corner_radius=0.08, width=1.6, height=0.95, stroke_color=REG,
                                  stroke_width=2, fill_color=BLACK, fill_opacity=1).move_to([rx, self.Y, 0])
        rl = VGroup(self.label("load", 21, color=REG), self.label("balancer", 21, color=REG)).arrange(DOWN, buff=0.06).move_to(router)
        look = DashedLine(router.get_bottom(), reg.get_top(), color=REG, stroke_width=2, dash_length=0.08)
        to_r = self.link(-5.6 + h, router.get_left()[0], WHITE)
        from_r = self.link(router.get_right()[0], inst.get_left()[0], WHITE)
        self.caption("A load balancer in front of MS 2 asks the registry and learns all ten instances", 4)
        self.play(FadeIn(router), FadeIn(rl), Create(look), GrowArrow(to_r), GrowArrow(from_r))
        self.finish_caption()
        self.caption("MS 1 sends every request to the load balancer; it spreads them over the instances", 5)
        dots = VGroup(*[Dot(radius=0.08, color=REQ).move_to(s[0][0].get_right()) for _ in inst])
        self.play(LaggedStart(*[Succession(d.animate(run_time=0.4).move_to(router.get_right()),
                                           d.animate(run_time=0.6).move_to(b))
                                for d, b in zip(dots, inst)], lag_ratio=0.15, run_time=2.6))
        self.play(FadeOut(dots))
        self.finish_caption()
        self.caption("Scale out the bottleneck, and finding the instances becomes a problem of its own", 4.5)
        self.play(Indicate(reg, color=HPIYELLOW), Indicate(router, color=HPIYELLOW))
        self.finish_caption()
        self.wait(0.5)
