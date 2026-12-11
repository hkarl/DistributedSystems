"""Snapshot videos for ch_12: cuts through a bank run (consistent, cutting a message,
inconsistent) and the Chandy-Lamport snapshot algorithm on the same run.

Scene plan: transactions_scenes.org (scenes 8, 9). Transfers blue, markers orange, the cut
and recorded states red, sums green when they are right. Balances, cut sums and the
recorded snapshot come from the small model below and are asserted.

Render (480p while scenes change; -qh only for the final version):
    manim -ql snapshot.py Cuts ChandyLamport
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/snapshot/480p15
"""
from manim import *

import heapq
import itertools
from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent.parent.parent / "ch_07_mcast_ncs" / "videos"))
from spacetime import *
from transactions import TxScene

XFER, MARK, CUT, GOOD, BADC = HPIBLUE, HPIORANGE, HPIRED, HPIGREEN, HPIRED


# =====================================================================
# Model: three accounts, FIFO channels between every pair
# =====================================================================

PROCS = ["P1", "P2", "P3"]
START = 100
DELAY = {("P1", "P2"): 1.0, ("P1", "P3"): 1.5, ("P2", "P1"): 2.0, ("P2", "P3"): 1.0,
         ("P3", "P1"): 1.0, ("P3", "P2"): 1.0}
T0 = 0.6                                     # the first transfer leaves a little after the start
TRANSFERS = [(T0 + 0.0, "P2", "P1", 20), (T0 + 1.5, "P3", "P1", 30), (T0 + 2.5, "P2", "P3", 10)]
INIT = ("P1", T0 + 1.0)                      # P1 starts the snapshot


def transfers():
    """[(send time, receive time, src, dst, amount)] (no markers: they never overtake a transfer here)"""
    return [(t, t + DELAY[(s, d)], s, d, v) for t, s, d, v in TRANSFERS]


def balance(p, t):
    """Balance of p just after time t"""
    b = START
    for ts, tr, s, d, v in transfers():
        if s == p and ts <= t:
            b -= v
        if d == p and tr <= t:
            b += v
    return b


def classify(cut):
    """cut: process -> time. Messages in transit (sent before, received after the cut) and
    impossible ones (received before, sent after)"""
    transit, impossible = [], []
    for ts, tr, s, d, v in transfers():
        if ts <= cut[s] and tr > cut[d]:
            transit.append(v)
        if tr <= cut[d] and ts > cut[s]:
            impossible.append(v)
    return transit, impossible


CUTS = {   # name -> cut times
    "clean": {"P1": T0 + 2.6, "P2": T0 + 0.5, "P3": T0 + 1.6},
    "transit": {p: T0 + 1.0 for p in PROCS},
    "inconsistent": {"P1": T0 + 2.2, "P2": T0 - 0.3, "P3": T0 + 0.4},
}
CUT_STATES = {k: {p: balance(p, c[p]) for p in PROCS} for k, c in CUTS.items()}
CUT_CLASS = {k: classify(c) for k, c in CUTS.items()}
assert CUT_STATES["clean"] == {"P1": 150, "P2": 80, "P3": 70} and CUT_CLASS["clean"] == ([], [])
assert sum(CUT_STATES["transit"].values()) == 280 and CUT_CLASS["transit"] == ([20], [])
assert CUT_STATES["inconsistent"] == {"P1": 120, "P2": 100, "P3": 100} and CUT_CLASS["inconsistent"] == ([], [20])
FINAL = {p: balance(p, 99) for p in PROCS}
assert FINAL == {"P1": 150, "P2": 70, "P3": 80} and sum(FINAL.values()) == 300


def chandy_lamport():
    """Event simulation of the slides' algorithm; returns recorded states, channel records,
    and the times at which each process records"""
    bal = {p: START for p in PROCS}
    ev, seq, last = [], itertools.count(), {}
    rec, rec_t, chan, done = {}, {}, {}, {}

    def send(t, s, d, m):
        arr = max(t + DELAY[(s, d)], last.get((s, d), 0) + 0.01)     # FIFO
        last[(s, d)] = arr
        heapq.heappush(ev, (arr, next(seq), "recv", s, d, m))

    def record(t, p):
        rec[p], rec_t[p] = bal[p], t
        for q in PROCS:
            if q != p:
                chan[(q, p)], done[(q, p)] = [], False
                send(t, p, q, "M")

    for t, s, d, v in TRANSFERS:
        heapq.heappush(ev, (t, next(seq), "xfer", s, d, v))
    heapq.heappush(ev, (INIT[1], next(seq), "init", INIT[0], None, None))
    while ev:
        t, _, k, s, d, m = heapq.heappop(ev)
        if k == "xfer":
            bal[s] -= m
            send(t, s, d, m)
        elif k == "init":
            record(t, s)
        elif m == "M":
            if d not in rec:
                record(t, d)
            done[(s, d)] = True
        else:
            bal[d] += m
            if d in rec and not done[(s, d)]:
                chan[(s, d)].append(m)
    return rec, {k: v for k, v in chan.items() if v}, rec_t, bal


CL_REC, CL_CHAN, CL_T, CL_FINAL = chandy_lamport()
assert CL_REC == {"P1": 100, "P2": 80, "P3": 70} and CL_CHAN == {("P2", "P1"): [20], ("P3", "P1"): [30]}
assert sum(CL_REC.values()) + sum(sum(v) for v in CL_CHAN.values()) == 300 and CL_FINAL == FINAL


# =====================================================================
# Common base: the bank run on three lines
# =====================================================================

class BankScene(TxScene):
    procs = PROCS
    top = 1.85
    left, right = -4.6, 2.6
    panel_x = 2.95
    state_size = 20

    def balances(self):
        self.bal = {p: START for p in PROCS}
        self.play(*[a for p in PROCS for a in self.set_panel(p, [f"balance {START}"], size=self.state_size)],
                  run_time=0.4)

    def transfer_acts(self, on_arrive=None):
        acts = []
        for t, s, d, v in TRANSFERS:
            acts.append((t, lambda s=s, d=d, v=v: self.transfer(s, d, v, on_arrive)))
        return acts

    def transfer(self, s, d, v, on_arrive=None):
        self.bal[s] -= v
        self.show_balance(s)

        def got(fl):
            self.bal[d] += v
            self.show_balance(d)
            if on_arrive:
                on_arrive(fl, s, d, v)
        self.send(s, d, str(v), DELAY[(s, d)], color=XFER, on_arrive=got, tag=f"{v}")

    def show_balance(self, p):
        self.play_in_sim(*self.set_panel(p, self.rows(p), size=self.state_size), duration=0.3)

    def rows(self, p):
        return [f"balance {self.bal[p]}"]


# =====================================================================
# Scene 8: cuts
# =====================================================================

class Cuts(BankScene):
    """Which combinations of local states make a sensible global state?"""

    def script(self):
        self.title_mob = self.title("Snapshots: cuts through a run")
        self.setup_tx(t_max=4.4, step=2.0)
        self.caption("Three accounts with 100 each. Money moves between them; the total is always 300", 5)
        self.lines(animate=True)
        self.balances()
        self.finish_caption()
        self.caption("P2 sends 20 to P1, P3 sends 30 to P1, P2 sends 10 to P3", 4.5)
        self.timeline(self.transfer_acts())
        self.finish_caption()
        assert self.bal == FINAL
        self.caption("A snapshot records one state per process. Joined up, the recording points form a cut", 5)
        self.finish_caption()
        self.show_cut("clean", [
            ("This cut crosses no message: each one is sent and received on the same side of the cut", 5.5),
            ("The recorded states sum to 300. Fine", 3)])
        self.show_cut("transit", [
            ("All record at the same time. The 20 from P2 is on its way: no longer at P2, not yet at P1", 5.5),
            ("The states sum to 280. The cut must also record what is in transit on the channels", 5)])
        self.show_cut("inconsistent", [
            ("Now P1 records after it got the 20, P2 records before it sent it", 4.5),
            ("Both states contain the 20: 320. The message is received inside the cut but sent outside it", 5.5),
            ("Such a cut is inconsistent. No real run ever passes through this state", 4.5)])
        self.caption("How to find a consistent cut, plus the messages in transit, without synchronised clocks? "
                     "Next video", 5.5)
        self.finish_caption()
        self.wait(0.5)

    def show_cut(self, name, captions):
        cut, states = CUTS[name], CUT_STATES[name]
        transit, impossible = CUT_CLASS[name]
        pts = [np.array([self.msc.x(cut[p]), self.y(p), 0]) for p in PROCS]
        top = pts[0] + UP * 0.55
        bottom = pts[-1] + DOWN * 0.55
        line = VMobject(color=CUT, stroke_width=4).set_points_as_corners([top, *pts, bottom])
        dots = VGroup(*[Dot(p, radius=0.1, color=CUT) for p in pts])
        vals = VGroup(*[self.label(f"S{k + 1} = {states[p]}", 19, color=CUT)
                        .next_to(pt, UR, 0.06) for k, (p, pt) in enumerate(zip(PROCS, pts))])
        total = sum(states.values())
        ok = total == 300 and not impossible and not transit
        sum_txt = f"sum = {total}"
        s = self.label(sum_txt, 24, color=GOOD if ok else BADC).next_to([self.panel_x, self.y(PROCS[0]) + 0.75, 0], RIGHT, buff=0)   # above the panels: the bottom belongs to the captions
        self.caption(*captions[0])
        self.play(Create(line), FadeIn(dots), run_time=1.0)
        self.play(FadeIn(vals), FadeIn(s))
        self.finish_caption()
        mark = VGroup()
        for ts, tr, src, dst, v in transfers():
            if v in transit or v in impossible:
                a = np.array([self.msc.x(ts), self.y(src), 0])
                b = np.array([self.msc.x(tr), self.y(dst), 0])
                mark.add(Line(a, b, color=HPIYELLOW, stroke_width=8, stroke_opacity=0.55))
        shown = [line, dots, vals, s]
        for text, dur in captions[1:]:
            self.caption(text, dur)
            if len(mark) and mark not in shown:
                self.play(FadeIn(mark))
                shown.append(mark)
            if name == "transit" and "transit" in text:
                s2 = self.label("280 + 20 in transit = 300", 22, color=GOOD).next_to(s, UP, 0.12, aligned_edge=LEFT)
                s2.align_to(s, RIGHT)
                self.play(FadeIn(s2))
                shown.append(s2)
            self.finish_caption()
        self.play(*[FadeOut(m) for m in shown], run_time=0.5)


# =====================================================================
# Scene 9: Chandy-Lamport
# =====================================================================

class ChandyLamport(BankScene):
    """The same run; P1 starts a snapshot with markers"""
    state_size = 18

    def script(self):
        self.title_mob = self.title("Distributed snapshot (Chandy and Lamport)")
        self.setup_tx(t_max=5.0, step=2.05)
        self.rec, self.chan, self.done = {}, {}, {}
        self.caption("Same accounts, same transfers. Channels are FIFO. P1 starts a snapshot while money is moving", 5.5)
        self.lines(animate=True)
        self.balances()
        self.finish_caption()
        acts = self.transfer_acts(on_arrive=self.logged) + [(INIT[1], lambda: self.record(INIT[0], first=True))]
        t = {p: CL_T[p] for p in PROCS}
        self.story(acts, [
            (INIT[1], None, 0),
            (t["P2"], "P1 records 100 and sends a marker M on every outgoing channel. "
                      "Then it logs each incoming channel", 6.5),
            (t["P3"], "The 20 arrives after P1 recorded, before P2's marker: logged on P2 → P1. "
                      "P2 gets its first marker, records 80", 7.5),
            (T0 + 2.6, "P3 gets its first marker and records 70. The 30 it sent before arrives at P1: logged too", 6),
            (None, "P2 sends 10 to P3 after its marker. It arrives after the marker on that channel: "
                   "not in the snapshot", 7)])
        assert self.rec == CL_REC and {k: v for k, v in self.chan.items() if v} == CL_CHAN
        assert all(self.done.values())
        total = sum(CL_REC.values()) + sum(sum(v) for v in CL_CHAN.values())
        s = self.label(f"snapshot: 100 + 80 + 70 + 20 + 30 = {total}", 24, color=GOOD)
        s.move_to([0, self.y(PROCS[0]) + 0.75, 0])   # above the diagram, clear of the captions
        self.caption(f"The snapshot: three recorded balances plus 20 and 30 in the channels, {total} in all", 5)
        self.play(FadeIn(s))
        self.finish_caption()
        self.caption("The 10 is right to be missing: P2's recorded 80 still contains it", 4.5)
        self.finish_caption()
        self.caption("A consistent global state, recorded while the system kept running. Nobody had to stop", 5)
        self.finish_caption()
        self.wait(0.5)

    def rows(self, p):
        r = [f"balance {self.bal[p]}"]
        if p in self.rec:
            r.append(f"recorded {self.rec[p]}")
            for q in PROCS:
                if q != p and (q, p) in self.chan:
                    v = self.chan[(q, p)]
                    mark = "✓" if self.done[(q, p)] else "…"
                    r.append(f"from {q}: " + (", ".join(map(str, v)) if v else "–") + f"  {mark}")
        return r

    def record(self, p, first=False):
        self.rec[p] = self.bal[p]
        for q in PROCS:
            if q != p:
                self.chan[(q, p)], self.done[(q, p)] = [], False
        dot = Dot([self.msc.clock, self.y(p), 0], radius=0.11, color=CUT)
        self.play_in_sim(FadeIn(dot), duration=0.3)
        self.show_balance(p)
        for q in PROCS:
            if q != p:
                self.send(p, q, "M", DELAY[(p, q)], color=MARK, on_arrive=lambda fl, s=p, d=q: self.marker(s, d))

    def marker(self, s, d):
        if d not in self.rec:
            self.record(d)
        self.done[(s, d)] = True
        self.show_balance(d)

    def logged(self, fl, s, d, v):
        if d in self.rec and not self.done[(s, d)]:
            self.chan[(s, d)].append(v)
            self.show_balance(d)
