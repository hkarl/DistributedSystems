"""Mutual-exclusion videos for ch_12: a central coordinator with a token and a queue, and
Ricart and Agrawala's distributed algorithm on the slides' example.

Scene plan: transactions_scenes.org (scenes 6, 7). Requests blue, grants / CLEAR green,
the token yellow, a crash red. Message counts and the order of entries come from the
small models below and are asserted.

Render (480p while scenes change; -qh only for the final version):
    manim -ql mutex.py CentralMutex RicartAgrawala
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/mutex/480p15
"""
from manim import *

from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent.parent.parent / "ch_07_mcast_ncs" / "videos"))
sys.path.append(str(Path(__file__).parent.parent.parent / "ch_09_msqQueuing" / "videos"))
from spacetime import SpaceTimeScene
from graphscene import *
from transactions import TxScene         # timeline with an end, story()

REQ, GRANT, TOKEN, BADC = HPIBLUE, HPIGREEN, HPIYELLOW, HPIRED


# =====================================================================
# Models
# =====================================================================

def central(requests):
    """requests: clients in the order their requests arrive. One token, served in that order;
    each entry costs request, token, token back"""
    return list(requests), 3 * len(requests)


C_ENTRIES, C_MSGS = central(["P1", "P2", "P3"])
assert C_ENTRIES == ["P1", "P2", "P3"] and C_MSGS == 9


# Ricart-Agrawala, the slide's example (figures/mutex.tex)
RA_PROCS = ["A", "B", "C"]
RA_SN = {"A": 7, "B": 3, "C": 9}
RA_WANT = {"A": 0.0, "C": 1.0}          # time at which a process wants to enter
RA_HOLD = 1.5                           # time in the critical region
RA_TRAVEL = {("A", "C"): 1.5, ("A", "B"): 3.0, ("C", "B"): 1.0, ("C", "A"): 1.5,
             ("B", "C"): 0.5, ("B", "A"): 0.5}


def ricart_agrawala():
    """Event simulation of the algorithm on the slide; returns (entries, messages, log)"""
    import heapq
    st = {p: "RELEASED" for p in RA_PROCS}
    sn, queue, clears = dict(RA_SN), {p: [] for p in RA_PROCS}, {p: 0 for p in RA_PROCS}
    ev, k, msgs, entries = [], 0, 0, []

    def push(t, *e):
        nonlocal k
        heapq.heappush(ev, (t, k, e))
        k += 1

    def send(t, s, d, kind, n=None):
        nonlocal msgs
        msgs += 1
        push(t + RA_TRAVEL.get((s, d), 1.0), "recv", s, d, kind, n)

    for p, t in RA_WANT.items():
        push(t, "want", p)
    while ev:
        t, _, e = heapq.heappop(ev)
        if e[0] == "want":
            p = e[1]
            st[p] = "WANTED"
            for q in RA_PROCS:
                if q != p:
                    send(t, p, q, "WANT", sn[p])
        elif e[0] == "leave":
            p = e[1]
            st[p] = "RELEASED"
            for q in queue[p]:
                send(t, p, q, "CLEAR")
            queue[p] = []
        else:
            _, s, d, kind, n = e
            if kind == "WANT":
                if st[d] == "HELD" or (st[d] == "WANTED" and (sn[d], d) < (n, s)):
                    queue[d].append(s)
                else:
                    send(t, d, s, "CLEAR")
            else:
                clears[d] += 1
                if clears[d] == len(RA_PROCS) - 1:
                    st[d] = "HELD"
                    entries.append((t, d))
                    push(t + RA_HOLD, "leave", d)
    return entries, msgs


RA_ENTRIES, RA_MSGS = ricart_agrawala()
assert [p for _, p in RA_ENTRIES] == ["A", "C"] and RA_MSGS == 2 * 2 * (len(RA_PROCS) - 1) == 8
assert RA_ENTRIES[0][0] == 3.5 and RA_ENTRIES[1][0] == 6.5


# =====================================================================
# Scene 6: a central coordinator
# =====================================================================

class CentralMutex(GraphScene):
    """A coordinator keeps the token and a queue; three messages per entry"""
    msg_time = 1.3
    msg_size = 19
    node_radius = 0.6

    def script(self):
        self.setup_graph()
        self.title_mob = self.title("Mutual exclusion with a coordinator")
        self.count = 0
        self.waiting, self.holder = [], None
        self.layout()
        self.counter = self.label("messages: 0", 24, color=GREY_A).move_to([4.6, -2.45, 0])
        self.caption("One coordinator holds the token for the critical region. Whoever wants to enter asks it", 5.5)
        self.play(*[FadeIn(m) for m in (*self.nodes.values(), self.token, self.qbox, self.counter, self.region)])
        self.finish_caption()
        self.caption("P1 asks; the coordinator has the token and sends it", 4)
        self.request("P1", 0.0)
        self.run()
        self.finish_caption()
        self.caption("P2 and P3 ask while P1 is inside: they go into the queue, in the order of their requests", 5)
        self.request("P2", 0.0)
        self.request("P3", 0.5)
        self.run()
        self.finish_caption()
        self.caption("P1 leaves and sends the token back. The coordinator passes it on to the head of the queue", 5)
        self.release("P1")
        self.run()
        self.finish_caption()
        self.caption(f"Each entry costs three messages: request, token, token back. Fair, simple, and cheap", 5)
        self.finish_caption()
        self.crash()
        self.wait(0.5)

    def layout(self):
        self.node("Coordinator", (0, 1.7), text="Coord.", r=0.8, color=HPIYELLOW, size=26)
        for name, x in (("P1", -4.2), ("P2", 0.0), ("P3", 4.2)):
            self.node(name, (x, -1.2), size=26)
        self.token = self.token_mob().next_to(self.nodes["Coordinator"], RIGHT, 0.2)
        self.qbox = self.queue_mob()
        self.region = self.label("in the critical region: –", 24, color=GREY_A).move_to([-3.6, -2.45, 0])

    def token_mob(self):
        return VGroup(Circle(0.26, color=TOKEN, fill_color=TOKEN, fill_opacity=0.85),
                      self.label("T", 20, color=HPIBLACK))

    def queue_mob(self):
        text = "queue: " + (", ".join(self.waiting) if self.waiting else "–")
        return self.label(text, 24, color=WHITE).next_to(self.nodes["Coordinator"], LEFT, 0.5)

    def bump(self, k=1):
        self.count += k
        new = self.label(f"messages: {self.count}", 24, color=GREY_A).move_to(self.counter, aligned_edge=LEFT)
        self.play_in_sim(Transform(self.counter, new), duration=0.2)

    def set_queue(self):
        self.play_in_sim(Transform(self.qbox, self.queue_mob()), duration=0.3)

    def set_region(self, who):
        t = self.label(f"in the critical region: {who or '–'}", 24, color=GRANT if who else GREY_A)
        self.play_in_sim(Transform(self.region, t.move_to(self.region, aligned_edge=LEFT)), duration=0.3)

    def request(self, client, after):
        def arrived(fl):
            self.bump()
            if self.holder is None and not self.waiting:
                self.grant(client)
            else:
                self.waiting.append(client)
                self.set_queue()
        self.send(REQ, "request", client, "Coordinator", on_arrive=arrived, after=after)

    def grant(self, client):
        self.holder = client
        self.play_in_sim(FadeOut(self.token), duration=0.2)

        def got(fl):
            self.bump()
            self.token = self.token_mob().next_to(self.nodes[client], DOWN, 0.15)
            self.play_in_sim(FadeIn(self.token), self.nodes[client][0].animate.set_stroke(GRANT), duration=0.3)
            self.set_region(client)
        self.send(TOKEN, "token", "Coordinator", client, on_arrive=got)

    def release(self, client):
        self.play_in_sim(FadeOut(self.token), self.nodes[client][0].animate.set_stroke(GREY_B), duration=0.3)
        self.set_region(None)

        def back(fl):
            self.bump()
            self.holder = None
            if self.waiting:
                nxt = self.waiting.pop(0)
                self.set_queue()
                self.grant(nxt)
            else:
                self.token = self.token_mob().next_to(self.nodes["Coordinator"], RIGHT, 0.2)
                self.play_in_sim(FadeIn(self.token), duration=0.3)
        self.send(TOKEN, "token back", client, "Coordinator", on_arrive=back)

    def crash(self):
        assert self.count == 3 + 2 + 1      # P1 complete; P2 and P3 asked; the token went to P2
        c = self.nodes["Coordinator"]
        x = Cross(c[0], stroke_color=BADC, stroke_width=6)
        self.caption("The weak spot: the coordinator crashes. P3 is still waiting in the queue", 4.5)
        self.play(c[0].animate.set_stroke(GREY_D), FadeIn(x), FadeOut(self.qbox))
        self.finish_caption()
        q = self.label("long queue, or coordinator dead?", 22, color=BADC).next_to(self.nodes["P3"], UP, 0.25)
        q.shift(LEFT * max(0, q.get_right()[0] - 6.8))
        self.caption("P3 cannot tell a long queue from a dead coordinator. And every request goes through one node",
                     5.5)
        self.play(FadeIn(q))
        self.finish_caption()


# =====================================================================
# Scene 7: Ricart and Agrawala
# =====================================================================

class RicartAgrawala(TxScene):
    """The slide's example: A (SN 7) and C (SN 9) want to enter, B does not"""
    procs = RA_PROCS
    top, step = 1.9, 2.0
    left, right = -4.6, 2.75
    panel_x = 3.05
    msg_size = 18
    tag_size = 17
    line_label = 26
    panel_size = 20
    slow = 1.8          # scene time = model time * slow, so that captions keep pace

    def script(self):
        self.title_mob = self.title("Distributed mutual exclusion (Ricart and Agrawala)")
        self.st = {p: "RELEASED" for p in RA_PROCS}
        self.sn = dict(RA_SN)
        self.queue = {p: [] for p in RA_PROCS}
        self.clears = {p: 0 for p in RA_PROCS}
        self.count, self.entries = 0, []
        S = self.slow
        self.speed = (self.right - self.left - 0.45) / ((RA_ENTRIES[-1][0] + RA_HOLD) * S)
        self.caption("No coordinator. Each process has a sequence number SN; ties are broken by the process id", 5)
        self.lines(animate=True)
        # no names on the arrows (too dense here): the boxes in flight name each message, a
        # legend gives the colours
        legend = VGroup(self.label("WANT, SN", self.tag_size + 2, color=REQ),
                        self.label("CLEAR", self.tag_size + 2, color=GRANT)).arrange(RIGHT, buff=0.5)
        legend.next_to([self.panel_x, self.y(RA_PROCS[0]) + 0.6, 0], RIGHT, buff=0)
        self.add(legend)
        self.play(*[a for p in RA_PROCS for a in self.set_panel(p, self.rows(p), size=self.panel_size,
                                                                  color=self.color(p))], run_time=0.5)
        self.finish_caption()
        self.caption("To enter, a process sends WANT with its SN to all others and needs a CLEAR from each of them",
                     5.5)
        self.finish_caption()
        acts = [(RA_WANT["A"] * S, lambda: self.want("A")),
                (RA_WANT["C"] * S, lambda: self.want("C"))]
        acts += [((t + RA_HOLD) * S, lambda p=p: self.leave(p)) for t, p in RA_ENTRIES]   # times from the model
        self.story(acts, [
            (1.5 * S, "A wants to enter with SN 7 and sends WANT to B and C. A little later C wants to enter, with SN 9",
             5.5),
            (2.4 * S, "C gets A's WANT: (7, A) is smaller than its own (9, C), so C sends CLEAR. "
                      "B, not interested, clears C", 6.5),
            (3.6 * S, "A gets C's WANT: its own (7, A) is smaller, so A queues C. B's CLEAR completes A's set: "
                      "A enters", 6.5),
            (6.6 * S, "A leaves and sends the CLEAR it held back to C. Now C has both CLEARs and enters", 5.5),
            (None, None, 0)])
        assert [p for _, p in self.entries] == [p for _, p in RA_ENTRIES]
        assert self.count == RA_MSGS
        self.caption(f"{self.count} messages for two entries: 2(n − 1) = 4 per entry, for n = 3 processes", 5)
        self.finish_caption()
        self.caption("Every process takes part in every decision, even B, which never wanted to enter", 4.5)
        self.finish_caption()
        self.wait(0.5)

    def rows(self, p):
        r = [f"{self.st[p]}, SN {self.sn[p]}"]
        if self.queue[p]:
            r.append("queue: " + ", ".join(self.queue[p]))
        if self.st[p] == "WANTED":
            r.append(f"CLEARs: {self.clears[p]} of {len(RA_PROCS) - 1}")
        return r

    def color(self, p):
        return {"RELEASED": GREY_A, "WANTED": HPIYELLOW, "HELD": GRANT}[self.st[p]]

    def show(self, p):
        self.play_in_sim(*self.set_panel(p, self.rows(p), size=self.panel_size, color=self.color(p)), duration=0.3)

    def msg(self, s, d, text, color, on_arrive, tag=None, tag_side=1):
        self.count += 1
        return self.send(s, d, text, RA_TRAVEL[(s, d)] * self.slow, color=color, on_arrive=on_arrive, tag=tag,
                         tag_side=tag_side)

    def want(self, p):
        self.st[p] = "WANTED"
        self.show(p)
        for q in RA_PROCS:
            if q != p:
                self.msg(p, q, f"WANT, {self.sn[p]}", REQ, lambda fl, p=p, q=q: self.on_want(q, p),
)

    def on_want(self, me, frm):
        n = self.sn[frm]
        if self.st[me] == "HELD" or (self.st[me] == "WANTED" and (self.sn[me], me) < (n, frm)):
            self.queue[me].append(frm)
            self.show(me)
            self.play_in_sim(FadeIn(self.event(me, "local", text=f"({self.sn[me]}, {me}) < ({n}, {frm}): queue",
                                               side=UP, size=17, text_color=HPIYELLOW)), duration=0.3)
        else:
            self.clear(me, frm)

    def clear(self, me, to):
        self.msg(me, to, "CLEAR", GRANT, lambda fl, me=me, to=to: self.on_clear(to))

    def on_clear(self, me):
        self.clears[me] += 1
        if self.clears[me] == len(RA_PROCS) - 1:
            self.st[me] = "HELD"
            self.entries.append((self.sim_time, me))
            self.show(me)
            self.play_in_sim(FadeIn(self.event(me, "send", color=GRANT, text="enters", side=DOWN, size=17,
                                               text_color=GRANT)), duration=0.3)
        else:
            self.show(me)

    def leave(self, p):
        assert self.st[p] == "HELD"
        self.st[p] = "RELEASED"
        self.clears[p] = 0
        waiting, self.queue[p] = self.queue[p], []
        self.show(p)
        self.play_in_sim(FadeIn(self.event(p, "local", text="leaves", side=DOWN, size=17, text_color=GREY_A)),
                         duration=0.3)
        for q in waiting:
            self.clear(p, q)
