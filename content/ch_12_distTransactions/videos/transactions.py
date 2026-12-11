"""Transaction and commit-protocol videos for ch_12: lost update and inconsistent retrieval
(with and without locks), 2PC runs, 2PC blocking, 3PC unblocking, 3PC under a partition.

Scene plan: transactions_scenes.org (scenes 1-5). Requests and votes blue, commit green,
abort red, PREPARE_COMMIT / READY_COMMIT orange, participants asking each other lilac.
Each process line has its current state at the right end (a panel). Amounts, decisions and
message counts come from the small models below and are asserted.

Render (480p while scenes change; -qh only for the final version):
    manim -ql transactions.py LostUpdate TwoPCRuns TwoPCBlocking ThreePCUnblock ThreePCPartition
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/transactions/480p15
"""
from manim import *

from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent.parent.parent / "ch_07_mcast_ncs" / "videos"))
from spacetime import *

REQ, COMMIT, ABORT, PREP, ASK, DATA = HPIBLUE, HPIGREEN, HPIRED, HPIORANGE, HPILILAC, HPIBLUE
WRITE, LOCK = HPIORANGE, HPIYELLOW
STATE_COLOR = {"Init": GREY_A, "Ready": GREY_A, "Collect": HPIBLUE, "Voted": HPIYELLOW,
               "PreCommit": HPIORANGE, "Commit": HPIGREEN, "Abort": HPIRED, "crashed": GREY_D}


# =====================================================================
# Models
# =====================================================================

# lost update: X = 100; A adds 1 % interest, B deposits 10
X0 = 100


def interest(v):
    return round(v * 1.01, 2)


def deposit(v):
    return round(v + 10, 2)


SERIAL_AB, SERIAL_BA = deposit(interest(X0)), interest(deposit(X0))
assert (SERIAL_AB, SERIAL_BA) == (111.0, 111.1)
A_WRITES, B_WRITES = interest(X0), deposit(X0)      # both computed from the old 100
assert (A_WRITES, B_WRITES) == (101, 110)           # B's write is the last: A's interest is lost
LOCKED_RESULT = deposit(interest(X0))               # B reads only after A's commit
assert LOCKED_RESULT == SERIAL_AB


# inconsistent retrieval: X = Y = Z = 100; B moves 10 from Y to Z; A sums X, Y, Z
def retrieval(locks):
    acc = dict(X=100, Y=100, Z=100)
    total = acc["X"] + acc["Y"]         # A has read X and Y
    if not locks:                       # B's transfer runs between A's reads
        acc["Y"] -= 10
        acc["Z"] += 10
    total += acc["Z"]
    if locks:                           # B runs after A's commit
        acc["Y"] -= 10
        acc["Z"] += 10
    return total, sum(acc.values())


assert retrieval(False) == (310, 300) and retrieval(True) == (300, 300)


# commit protocols: decisions of a participant that timed out in Voted and asked others
def decide_2pc(others):
    if "Commit" in others:
        return "Commit"
    if any(s in ("Abort", "Ready", "Init") for s in others):
        return "Abort"
    return None                         # all in Voted (or unreachable): blocked


def decide_3pc(others):
    """Crashes only, no partition"""
    if any(s in ("Abort", "Ready", "Init") for s in others):
        return "Abort"
    if "PreCommit" in others:
        return "Commit"
    return "Abort"                      # all in Voted: nobody can have committed


def messages(protocol, n):
    """Messages of a regular commit run with n participants"""
    return {"2PC": 3, "3PC": 5}[protocol] * n


assert messages("2PC", 2) == 6 and messages("3PC", 2) == 10
assert decide_2pc(["Commit"]) == "Commit" and decide_2pc(["Voted"]) is None
assert decide_3pc(["PreCommit"]) == "Commit" and decide_3pc(["Voted", "Voted"]) == "Abort"


# =====================================================================
# Common base
# =====================================================================

class TxScene(SpaceTimeScene):
    """Space-time diagram; each line has its state as a panel at its right end. Message
    names stand as headings above the diagram (one per round), not on the arrows: in
    these protocols the arrows of consecutive rounds are too close for labels"""
    msg_size = 18
    tag_size = 17
    line_label = 26
    state_size = 22
    head_size = 17
    left, right = -4.3, 3.3
    panel_x = 3.65
    top = 1.85

    def lines(self, **kw):
        """No "time →" label: at the bottom it collides with the burned-in captions"""
        kw.setdefault("time_label", False)
        return super().lines(**kw)

    def setup_tx(self, t_max=None, step=None):
        """New diagram: t_max is the last time on it (the speed fills the width)"""
        self.count, self.nheads = 0, 0
        if step is not None:
            self.step = step
        if t_max is not None:
            self.speed = (self.right - self.left - 0.45) / t_max

    def timeline(self, actions, end=None):
        """As SpaceTimeScene.timeline; with end, time stops there (not after the last fade-out),
        so that a later timeline can go on from end"""
        for t, f in sorted(actions, key=lambda a: a[0]):
            assert t >= self.sim_time - 1e-9, f"action at {t} is in the past ({self.sim_time})"
            self.run(until=t)
            f()
        if end is None:
            self.run()
        else:
            self.run(until=end)

    def story(self, actions, steps):
        """steps: (until, caption, duration); the actions before until run under that caption.
        The caption starts before the messages leave"""
        acts = sorted(actions, key=lambda a: a[0])
        for k, (until, text, dur) in enumerate(steps):
            last = k == len(steps) - 1
            n = len(acts) if last else sum(1 for a in acts if a[0] < until)
            part, acts = acts[:n], acts[n:]
            if text:
                self.caption(text, dur)
            self.timeline(part, end=None if last else until)
            self.finish_caption()

    def msg(self, src, dst, text, color, travel=1.0, tag=None, count=True, head=False, **kw):
        if count:
            self.count += 1
        fl = self.send(src, dst, text, travel, color=color, tag=tag, **kw)
        if head:
            self.head(text, self.sim_time + travel / 2, color)
        return fl

    def head(self, text, t_mid, color):
        """Message name above the diagram, centred over the middle of its round; two rows"""
        y = self.y(self.procs[0]) + 0.42 + 0.36 * (self.nheads % 2)
        self.nheads += 1
        h = self.label(text, self.head_size, color=color).move_to([self.msc.x(t_mid), y, 0])
        self.play_in_sim(FadeIn(h), duration=0.3)

    def state(self, name, text, color=None, dot=True, sim=True, extra=None):
        """New state of name in its panel (and a small dot on its line)"""
        color = color or STATE_COLOR.get(text, WHITE)
        anims = self.set_panel(name, [text] + (extra or []), size=self.state_size, color=color)
        if dot and self.msc:
            anims.append(FadeIn(self.event(name, "local")))
        if sim:
            self.play_in_sim(*anims, duration=0.3)
        else:
            self.play(*anims, run_time=0.5)

    def states(self, pairs):
        """Initial states at once (no dots)"""
        anims = []
        for name, text in pairs:
            anims += self.set_panel(name, [text], size=self.state_size, color=STATE_COLOR.get(text, WHITE))
        self.play(*anims, run_time=0.5)

    def crash(self, name):
        self.play_in_sim(*self.msc.crash(name), duration=0.3)
        self.play_in_sim(*self.set_panel(name, ["crashed"], size=self.state_size, color=GREY_D), duration=0.3)

    def timer(self, name):
        self.play_in_sim(self.msc.mark(name, "timer"), duration=0.3)

    def note(self, name, text, color=WHITE, side=DOWN, size=17):
        t = self.label(text, size, color=color).next_to([self.msc.clock, self.y(name), 0], side, 0.12)
        self.play_in_sim(FadeIn(t), duration=0.3)
        return t


# =====================================================================
# Scene 1: lost update, inconsistent retrieval, locks
# =====================================================================

class LostUpdate(TxScene):
    """Two correct transactions, run interleaved, give a wrong result; locks prevent it"""
    procs = ["A", "X", "B"]

    def script(self):
        self.title_mob = self.title("Lost update and inconsistent retrieval")
        self.serial()
        self.lost_update(locks=False)
        self.caption("Second problem: transaction A sums three accounts while B moves money between two of them", 5)
        self.clear_diagram(keep=[self.title_mob])
        self.finish_caption()
        self.retrieval(locks=False)
        self.caption("The cure: locks. A transaction locks an item before it uses it and keeps the lock until it commits", 5.5)
        self.clear_diagram(keep=[self.title_mob])
        self.finish_caption()
        self.lost_update(locks=True)
        self.caption("And the sum, with locks", 2.5)
        self.clear_diagram(keep=[self.title_mob])
        self.finish_caption()
        self.retrieval(locks=True)
        self.wait(0.5)

    # ---------- serial runs ----------
    def serial(self):
        a = self.label("A:  X = X · 1.01   (1 % interest)", 26, color=WHITE)
        b = self.label("B:  X = X + 10   (deposit)", 26, color=WHITE)
        g = VGroup(a, b).arrange(DOWN, aligned_edge=LEFT, buff=0.35).move_to(UP * 1.4)
        self.caption(f"Account X holds {X0}. Transaction A adds 1 % interest, transaction B deposits 10", 5)
        self.play(FadeIn(g))
        self.finish_caption()
        s1 = self.label(f"A, then B:  {X0} → {A_WRITES:g} → {SERIAL_AB:.2f}", 26, color=COMMIT)
        s2 = self.label(f"B, then A:  {X0} → {B_WRITES:g} → {SERIAL_BA:.2f}", 26, color=COMMIT)
        r = VGroup(s1, s2).arrange(DOWN, aligned_edge=LEFT, buff=0.3).next_to(g, DOWN, 0.7)
        self.caption(f"One after the other, both orders are correct: {SERIAL_AB:.2f} or {SERIAL_BA:.2f}", 4.5)
        self.play(FadeIn(r))
        self.finish_caption()
        self.caption("Now both run at the same time, as two clients of the server that holds X", 4)
        self.play(FadeOut(g), FadeOut(r))
        self.finish_caption()

    def x_panel(self, value, extra=None, color=WHITE):
        rows = [f"X = {value:g}"] + (extra or [])
        self.play_in_sim(*self.set_panel("X", rows, size=self.state_size, color=color), duration=0.3)

    def var(self, name, rows, color=WHITE):
        rows = [rows] if isinstance(rows, str) else rows
        self.play_in_sim(*self.set_panel(name, rows, size=self.state_size, color=color), duration=0.3)

    def lost_update(self, locks):
        self.procs = ["A", "X", "B"]
        self.setup_tx(t_max=7.8 if locks else 3.8, step=2.0)
        self.lines(animate=True)
        self.play(*self.set_panel("X", [f"X = {X0}"], size=self.state_size), run_time=0.4)
        rd = "lock, read" if locks else "read X"
        acts = [(0.0, lambda: self.msg("A", "X", rd, DATA, tag=rd)),
                (0.4, lambda: self.msg("B", "X", rd, DATA, tag=rd, tag_side=-1)),
                (1.0, lambda: self.msg("X", "A", str(X0), DATA)),
                (2.0, lambda: self.var("A", [f"a = {X0} · 1.01", f"   = {A_WRITES:g}"])),
                (2.2, lambda: self.msg("A", "X", f"write {A_WRITES:g}", WRITE, tag=f"write {A_WRITES:g}")),
                (3.2, lambda: self.x_panel(A_WRITES, ["lock: A", "B waits"] if locks else None))]
        if not locks:
            acts += [(1.4, lambda: self.msg("X", "B", str(X0), DATA)),
                     (2.4, lambda: self.var("B", [f"b = {X0} + 10", f"   = {B_WRITES:g}"])),
                     (2.6, lambda: self.msg("B", "X", f"write {B_WRITES:g}", WRITE, tag=f"write {B_WRITES:g}",
                                            tag_side=-1)),
                     (3.6, lambda: self.x_panel(B_WRITES, color=ABORT))]
            self.caption("Without any control: both read X = 100, before either of them writes", 4.5)
            self.timeline(acts)
            self.finish_caption()
            self.caption(f"A writes {A_WRITES:g}, then B writes {B_WRITES:g}, computed from the old 100. "
                         "A's interest is lost", 5)
            self.wait(0.3)
            self.finish_caption()
            self.caption(f"{B_WRITES:g} is neither {SERIAL_AB:.2f} nor {SERIAL_BA:.2f}: no serial order gives "
                         "this result. A lost update", 5)
            self.finish_caption()
            return
        acts += [(1.0, lambda: self.x_panel(X0, ["lock: A"])),
                 (1.4, self.b_waits),
                 (3.4, lambda: self.msg("A", "X", "commit", COMMIT, tag="commit", tag_at=0.35)),
                 (4.4, lambda: self.x_panel(A_WRITES, ["lock: B"])),
                 (4.4, lambda: self.msg("X", "B", f"{A_WRITES:g}", DATA)),
                 (5.4, lambda: self.var("B", [f"b = {A_WRITES:g} + 10", f"   = {LOCKED_RESULT:g}"])),
                 (5.6, lambda: self.msg("B", "X", f"write {LOCKED_RESULT:g}", WRITE, tag=f"write {LOCKED_RESULT:g}",
                                        tag_side=-1)),
                 (6.6, lambda: self.x_panel(LOCKED_RESULT, ["lock: B"], color=COMMIT)),
                 (6.8, lambda: self.msg("B", "X", "commit", COMMIT, tag="commit", tag_side=-1, tag_at=0.65)),
                 (7.8, lambda: self.x_panel(LOCKED_RESULT, color=COMMIT))]
        self.story(acts, [(3.4, "With locks: A gets the lock on X first; B's request has to wait", 4.5),
                          (None, "A commits and releases the lock. Only now B gets X, with A's value 101", 4.5)])
        self.caption(f"B adds its 10 to 101: X = {LOCKED_RESULT:.2f}, as if A had run before B", 4.5)
        self.finish_caption()

    def b_waits(self):
        self.timer("X")
        self.x_panel(X0, ["lock: A", "B waits"])

    # ---------- inconsistent retrieval ----------
    def retrieval(self, locks):
        self.procs = ["A", "X", "Y", "Z", "B"]
        self.setup_tx(t_max=9.6 if locks else 6.4, step=1.02)
        self.lines(animate=True)
        self.play(*[a for n in "XYZ" for a in self.set_panel(n, [f"{n} = 100"], size=self.state_size)],
                  run_time=0.4)
        rd = "lock, read" if locks else "read"
        acc = dict(X=100, Y=100, Z=100)
        summed = []

        def got(name):
            summed.append(acc[name])
            done = len(summed) == 3
            col = (COMMIT if sum(summed) == 300 else ABORT) if done else WHITE
            self.var("A", [f"sum = {sum(summed)}", "(" + " + ".join(str(v) for v in summed) + ")"], color=col)

        def change(name, d, color=WHITE):
            acc[name] += d
            self.play_in_sim(*self.set_panel(name, [f"{name} = {acc[name]}"], size=self.state_size,
                                             color=color), duration=0.3)

        acts = [(0.0, lambda: self.msg("A", "X", rd, DATA)),
                (1.0, lambda: self.msg("X", "A", "100", DATA)),
                (2.0, lambda: got("X")),
                (2.0, lambda: self.msg("A", "Y", rd, DATA)),
                (3.0, lambda: self.msg("Y", "A", "100", DATA)),
                (4.0, lambda: got("Y")),
                (4.2, lambda: self.msg("A", "Z", rd, DATA)),
                (5.2, lambda: self.msg("Z", "A", str(acc["Z"]), DATA)),
                (6.2, lambda: got("Z"))]
        if not locks:
            acts += [(3.2, lambda: self.msg("B", "Y", "−10", WRITE)),
                     (3.2, lambda: self.msg("B", "Z", "+10", WRITE)),
                     (4.2, lambda: change("Y", -10, WRITE)),
                     (4.2, lambda: change("Z", +10, WRITE))]
            self.caption("A reads X and Y. Then B moves 10 from Y to Z. Then A reads Z", 4.5)
            self.timeline(acts)
            self.finish_caption()
            total, true = retrieval(False)
            assert sum(summed) == total
            self.caption(f"A adds 100 + 100 + 110 = {total}; the accounts hold {true}. "
                         "A has seen Y before and Z after the transfer", 5.5)
            self.wait(0.3)
            self.finish_caption()
            self.caption("An inconsistent retrieval: B did nothing wrong, the interleaving did", 4)
            self.finish_caption()
            return
        acts += [(3.2, lambda: self.msg("B", "Y", "lock, −10", WRITE)),
                 (4.2, lambda: self.timer("Y")),
                 (4.2, lambda: change("Y", 0, LOCK)),
                 (6.4, lambda: [self.msg("A", n, "commit", COMMIT) for n in "XYZ"]),
                 (7.4, lambda: change("Y", -10, WRITE)),
                 (7.4, lambda: self.msg("Y", "B", "ok", COMMIT)),
                 (8.4, lambda: self.msg("B", "Z", "lock, +10", WRITE)),
                 (9.4, lambda: change("Z", +10, WRITE))]
        self.story(acts, [(6.4, "A holds its read lock on Y until it commits. B's change of Y has to wait", 4.5),
                          (None, "A commits and releases its locks; then B moves the 10", 4)])
        total, true = retrieval(True)
        assert sum(summed) == total and acc == dict(X=100, Y=90, Z=110)
        self.caption(f"A sums {total}, the true total, and after B's transfer the total is still {true}", 4.5)
        self.finish_caption()
        self.caption("Locks make interleaved transactions behave as if they had run one after the other", 4.5)
        self.finish_caption()


# =====================================================================
# Scene 2: 2PC runs
# =====================================================================

class TwoPCRuns(TxScene):
    """Commit, abort, a participant crashes, the coordinator crashes"""
    procs = ["A", "Coordinator", "B"]

    def script(self):
        self.title_mob = self.title("Two-phase commit (2PC)")
        self.commit_run()
        self.next_run("Same start, but B cannot commit its part of the transaction")
        self.abort_run()
        self.next_run("Now B crashes before it votes")
        self.participant_crash()
        self.next_run("Last case: the coordinator crashes after it has collected the votes")
        self.coordinator_crash()
        self.wait(0.5)

    def next_run(self, text):
        self.caption(text, 4)
        self.clear_diagram(keep=[self.title_mob])
        self.finish_caption()

    def start(self, t_max, animate=False):
        self.setup_tx(t_max=t_max, step=2.0)
        self.lines(animate=animate)
        self.states([("A", "Ready"), ("Coordinator", "Init"), ("B", "Ready")])

    def requests(self, lose_b=False):
        return [(0.0, lambda: self.state("Coordinator", "Collect")),
                (0.0, lambda: self.msg("Coordinator", "A", "VOTE_REQUEST", REQ, head=True)),
                (0.0, lambda: self.msg("Coordinator", "B", "VOTE_REQUEST", REQ, lose=lose_b))]

    def vote(self, name, text="VOTE_COMMIT", color=REQ, t=1.0, head=False):
        st = "Voted" if text == "VOTE_COMMIT" else "Abort"
        return [(t, lambda: self.state(name, st)),
                (t + 0.2, lambda: self.msg(name, "Coordinator", text, color, head=head))]

    def decision(self, text, color, t, to=("A", "B"), lose=()):
        st = "Commit" if "COMMIT" in text else "Abort"
        acts = [(t, lambda: self.state("Coordinator", st))]
        for n in to:
            acts.append((t + 0.2, lambda n=n: self.msg("Coordinator", n, text, color, lose=n in lose,
                                                         head=n == to[0])))
            if n not in lose:
                acts.append((t + 1.2, lambda n=n: self.state(n, st)))
        return acts

    def commit_run(self):
        self.caption("A coordinator and two participants, A and B. Each line shows its current state at the right",
                     5)
        self.start(3.6, animate=True)
        self.finish_caption()
        acts = self.requests() + self.vote("A", head=True) + self.vote("B") + self.decision("GLOBAL_COMMIT", COMMIT, 2.2)
        self.story(acts, [(2.2, "Phase 1: the coordinator asks for votes. A and B can both commit and vote yes", 5),
                          (None, "Phase 2: all votes are yes, so the coordinator decides commit and tells everybody",
                           4.5)])
        assert self.count == messages("2PC", 2)
        self.caption(f"{self.count} messages for two participants: request, vote and decision for each", 4.5)
        self.finish_caption()

    def abort_run(self):
        self.start(3.6)
        acts = (self.requests() + self.vote("A", head=True) + self.vote("B", "VOTE_ABORT", ABORT)
                + self.decision("GLOBAL_ABORT", ABORT, 2.2))
        self.story(acts, [(2.2, "B votes abort, and may abort at once: without its yes, nobody can commit", 5),
                          (None, "One no is enough: the coordinator decides abort for everybody", 4)])

    def participant_crash(self):
        self.start(5.1)
        acts = (self.requests(lose_b=True) + [(0.7, lambda: self.crash("B"))] + self.vote("A", head=True)
                + [(2.2, lambda: self.note("Coordinator", "waits for B", ABORT, side=DOWN))]
                + [(3.5, lambda: self.timer("Coordinator"))] + self.decision("GLOBAL_ABORT", ABORT, 3.7, lose=("B",)))
        self.story(acts, [(3.5, "The coordinator gets A's vote, but nothing from B. It waits", 4.5),
                          (None, "With a timeout it may abort: in Collect not all have voted yes, "
                                 "so nobody has committed", 5.5)])
        self.caption("Abort is always safe for the coordinator before it has decided commit", 4)
        self.finish_caption()

    def coordinator_crash(self):
        self.start(3.8)
        acts = (self.requests() + self.vote("A", head=True) + self.vote("B")
                + [(2.3, lambda: self.crash("Coordinator"))])
        self.caption("Both vote yes, then the coordinator crashes, before it sends the decision", 4.5)
        self.timeline(acts)
        self.run(until=3.6)
        self.finish_caption()
        self.caption("A and B wait in Voted. They have promised to commit if told so", 4)
        self.play(*[a for n in ("A", "B") for a in self.set_panel(n, ["Voted", "waiting …"], size=self.state_size,
                                                                     color=STATE_COLOR["Voted"])], run_time=0.5)
        self.finish_caption()
        self.caption("May they decide alone? That is the topic of the next video", 4)
        self.finish_caption()


# =====================================================================
# Scene 3: 2PC blocks
# =====================================================================

class TwoPCBlocking(TxScene):
    """A participant in Voted asks the others; when all are in Voted, nobody can decide"""
    procs = ["A", "B", "Coordinator", "D"]

    def script(self):
        self.title_mob = self.title("2PC: when participants are stuck")
        self.caption("Three participants A, B, D. All vote yes; the coordinator tells only A, then crashes", 5)
        self.run_case(a_crashes=False, animate=True)
        self.caption("Same run, but A crashes too, right after it has committed", 4)
        self.clear_diagram(keep=[self.title_mob])
        self.finish_caption()
        self.run_case(a_crashes=True)
        self.wait(0.5)

    def run_case(self, a_crashes, animate=False):
        self.setup_tx(t_max=7.6, step=1.35)
        self.lines(animate=animate)
        self.states([("A", "Ready"), ("B", "Ready"), ("Coordinator", "Init"), ("D", "Ready")])
        acts = [(0.0, lambda: self.state("Coordinator", "Collect"))]
        for n in ("A", "B", "D"):
            acts += [(0.0, lambda n=n: self.msg("Coordinator", n, "VOTE_REQUEST", REQ, head=n == "A")),
                     (1.0, lambda n=n: self.state(n, "Voted")),
                     (1.2, lambda n=n: self.msg(n, "Coordinator", "VOTE_COMMIT", REQ, head=n == "A"))]
        acts += [(2.2, lambda: self.state("Coordinator", "Commit")),
                 (2.4, lambda: self.msg("Coordinator", "A", "GLOBAL_COMMIT", COMMIT, head=True)),
                 (2.6, lambda: self.crash("Coordinator")),
                 (3.4, lambda: self.state("A", "Commit"))]
        if a_crashes:
            acts.append((3.7, lambda: self.crash("A")))
        if animate:
            self.finish_caption()
        self.timeline(acts, end=3.9)
        if not a_crashes:
            self.ask_helpful()
        else:
            self.ask_stuck()

    def ask_helpful(self):
        acts = [(4.0, lambda: self.timer("B")),
                (4.0, lambda: self.timer("D")),
                (4.2, lambda: self.msg("B", "A", "state?", ASK, tag="state?", tag_side=-1)),
                (5.2, lambda: self.msg("A", "B", "Commit", ASK, tag="Commit")),
                (6.2, lambda: self.state("B", decide_2pc(["Commit"]))),
                (6.4, lambda: self.msg("B", "D", "Commit", ASK, tag="Commit")),
                (7.4, lambda: self.state("D", "Commit"))]
        self.story(acts, [(6.2, "B and D time out in Voted. They may neither abort nor commit alone, so B asks A",
                           5.5),
                          (None, "A has committed. Then the coordinator decided commit: B commits and tells D", 4.5)])
        self.caption("Had A been in Abort or still in Ready, abort would be safe. In Voted, A cannot help", 5)
        self.finish_caption()

    def ask_stuck(self):
        acts = [(4.0, lambda: self.timer("B")),
                (4.0, lambda: self.timer("D")),
                (4.2, lambda: self.msg("B", "A", "state?", ASK, tag="state?", tag_side=-1, lose=True)),
                (4.2, lambda: self.msg("B", "D", "state?", ASK, tag="state?")),
                (5.2, lambda: self.msg("D", "B", "Voted", ASK, tag="Voted", tag_side=-1))]
        self.caption("B asks A: no answer. B asks D: D is in Voted, just like B", 4.5)
        self.timeline(acts)
        self.finish_caption()
        assert decide_2pc(["Voted"]) is None
        self.play(*[a for n in ("B", "D") for a in self.set_panel(n, ["Voted", "blocked"], size=self.state_size,
                                                                     color=ABORT)], run_time=0.5)
        self.caption("Commit? The coordinator may have decided abort. Abort? A may have committed. B and D are stuck",
                     6)
        self.finish_caption()
        self.caption("They must wait until the coordinator or A recovers. 2PC is a blocking protocol", 4.5)
        self.finish_caption()


# =====================================================================
# Scene 4: 3PC unblocks
# =====================================================================

class ThreePCUnblock(TxScene):
    """An extra round (PreCommit) lets a participant in Voted decide after a crash"""
    procs = ["A", "Coordinator", "B"]

    def script(self):
        self.title_mob = self.title("Three-phase commit (3PC)")
        self.caption("3PC adds a round between the votes and the decision: PREPARE_COMMIT and READY_COMMIT", 5)
        self.start(6.2, animate=True)
        self.finish_caption()
        self.regular()
        self.caption("Now the coordinator crashes in the middle of the new round", 3.5)
        self.clear_diagram(keep=[self.title_mob])
        self.start(7.4)
        self.finish_caption()
        self.unblock()
        self.caption("And if the coordinator crashes before anybody is in PreCommit?", 3.5)
        self.clear_diagram(keep=[self.title_mob])
        self.start(7.0)
        self.finish_caption()
        self.all_voted()
        self.wait(0.5)

    def start(self, t_max, animate=False):
        self.setup_tx(t_max=t_max, step=2.0)
        self.lines(animate=animate)
        self.states([("A", "Ready"), ("Coordinator", "Init"), ("B", "Ready")])

    def phase1(self):
        acts = [(0.0, lambda: self.state("Coordinator", "Collect"))]
        for n in ("A", "B"):
            acts += [(0.0, lambda n=n: self.msg("Coordinator", n, "VOTE_REQUEST", REQ, head=n == "A")),
                     (1.0, lambda n=n: self.state(n, "Voted")),
                     (1.2, lambda n=n: self.msg(n, "Coordinator", "VOTE_COMMIT", REQ, head=n == "A"))]
        return acts

    def regular(self):
        acts = self.phase1() + [(2.2, lambda: self.state("Coordinator", "PreCommit"))]
        for n in ("A", "B"):
            acts += [(2.4, lambda n=n: self.msg("Coordinator", n, "PREPARE_COMMIT", PREP, head=n == "A")),
                     (3.4, lambda n=n: self.state(n, "PreCommit")),
                     (3.6, lambda n=n: self.msg(n, "Coordinator", "READY_COMMIT", PREP, head=n == "A")),
                     (5.0, lambda n=n: self.msg("Coordinator", n, "GLOBAL_COMMIT", COMMIT, head=n == "A")),
                     (6.0, lambda n=n: self.state(n, "Commit"))]
        acts.append((4.8, lambda: self.state("Coordinator", "Commit")))
        self.story(acts, [(3.5, "Votes as in 2PC. All say yes, so the coordinator first moves everybody to PreCommit",
                           5),
                          (None, "Only when all have confirmed PreCommit, it decides commit", 4)])
        assert self.count == messages("3PC", 2)
        self.caption(f"{self.count} messages instead of {messages('2PC', 2)}. What does the extra round buy?", 4.5)
        self.finish_caption()

    def unblock(self):
        acts = self.phase1() + [(2.2, lambda: self.state("Coordinator", "PreCommit")),
                                (2.4, lambda: self.msg("Coordinator", "A", "PREPARE_COMMIT", PREP, head=True)),
                                (2.6, lambda: self.crash("Coordinator")),
                                (3.4, lambda: self.state("A", "PreCommit"))]
        acts += [(3.8, lambda: self.timer("B")),
                 (4.0, lambda: self.msg("B", "A", "state?", ASK, tag="state?", tag_side=-1)),
                 (5.0, lambda: self.msg("A", "B", "PREPARE_COMMIT", PREP, tag="PreCommit")),
                 (6.0, lambda: self.state("B", "PreCommit")),
                 (6.2, lambda: self.msg("B", "A", "commit", COMMIT, tag="commit", tag_side=-1)),
                 (6.4, lambda: self.state("B", decide_3pc(["PreCommit"]))),
                 (7.2, lambda: self.state("A", "Commit"))]
        self.story(acts, [(3.8, "PREPARE_COMMIT reaches A, then the coordinator crashes. B is left in Voted", 5),
                          (6.2, "B times out and asks A. A is in PreCommit: the coordinator had all yes votes", 5),
                          (None, "So commit is safe. B moves to PreCommit too, then both commit. "
                                 "Nobody waits for the coordinator", 5.5)])
        self.caption("In 3PC no node can be in Abort while another is in PreCommit, and nobody commits from Voted",
                     5.5)
        self.finish_caption()

    def all_voted(self):
        acts = self.phase1() + [(2.3, lambda: self.crash("Coordinator")),
                                (3.4, lambda: self.timer("B")),
                                (3.6, lambda: self.msg("B", "A", "state?", ASK, tag="state?", tag_side=-1)),
                                (4.6, lambda: self.msg("A", "B", "Voted", ASK, tag="Voted")),
                                (5.6, lambda: self.state("B", decide_3pc(["Voted"]))),
                                (5.8, lambda: self.msg("B", "A", "abort", ABORT, tag="abort", tag_side=-1)),
                                (6.8, lambda: self.state("A", "Abort"))]
        self.story(acts, [(5.6, "B times out and finds A in Voted, like itself. So nobody is in PreCommit", 5),
                          (None, "Then nobody can have committed, and abort is safe", 4)])
        self.caption("With crashes only, 3PC never blocks, unlike 2PC", 3.5)
        self.finish_caption()


# =====================================================================
# Scene 5: 3PC under a partition
# =====================================================================

class ThreePCPartition(TxScene):
    """Two runs that look the same to A need different decisions"""
    procs = ["A", "Coordinator", "B", "D", "E"]
    state_size = 20
    msg_size = 16
    tag_size = 16
    line_label = 24

    def script(self):
        self.title_mob = self.title("3PC and a network partition")
        self.caption("Four participants. All vote yes; the coordinator sends PREPARE_COMMIT to A only, then crashes", 5.5)
        self.start(animate=True)
        self.finish_caption()
        self.run1()
        self.caption("Second run: the coordinator works, all reach PreCommit, then A is cut off", 4.5)
        self.clear_diagram(keep=[self.title_mob])
        self.start()
        self.finish_caption()
        self.run2()
        self.compare()
        self.wait(0.5)

    def start(self, animate=False):
        self.setup_tx(t_max=8.2, step=1.02)
        self.partition()
        self.lines(animate=animate)
        self.states([("A", "Ready"), ("Coordinator", "Init"), ("B", "Ready"), ("D", "Ready"), ("E", "Ready")])

    def phase1(self):
        acts = [(0.0, lambda: self.state("Coordinator", "Collect"))]
        for n in ("A", "B", "D", "E"):
            acts += [(0.0, lambda n=n: self.msg("Coordinator", n, "VOTE_REQUEST", REQ, head=n == "A")),
                     (1.0, lambda n=n: self.state(n, "Voted")),
                     (1.2, lambda n=n: self.msg(n, "Coordinator", "VOTE_COMMIT", REQ, head=n == "A"))]
        return acts

    def cut_a(self):
        groups = {"A": 0, "Coordinator": 1, "B": 1, "D": 1, "E": 1}
        self.partition(["A"], ["Coordinator", "B", "D", "E"])
        self.msc.open_cut(self.procs, groups)

    def a_side(self):
        """A's part after PREPARE_COMMIT, the same in both runs"""
        return [(3.4, lambda: self.state("A", "PreCommit")),
                (3.5, self.cut_a),
                (3.6, lambda: self.msg("A", "Coordinator", "READY_COMMIT", PREP, head=True)),
                (6.4, lambda: self.timer("A")),
                (6.4, lambda: self.state("A", "PreCommit", dot=False, extra=["alone: ?"]))]

    def run1(self):
        acts = self.phase1() + self.a_side() + [
            (2.2, lambda: self.state("Coordinator", "PreCommit")),
            (2.4, lambda: self.msg("Coordinator", "A", "PREPARE_COMMIT", PREP, head=True)),
            (2.6, lambda: self.crash("Coordinator"))]
        others = ["Voted", "Voted"]
        acts += [(4.6, lambda: [self.timer(n) for n in ("B", "D", "E")]),
                 (4.8, lambda: self.msg("B", "A", "state?", ASK, tag="state?", tag_at=0.35)),
                 (4.8, lambda: self.msg("B", "D", "state?", ASK)),
                 (4.8, lambda: self.msg("B", "E", "state?", ASK)),
                 (5.8, lambda: self.msg("D", "B", "Voted", ASK)),
                 (5.8, lambda: self.msg("E", "B", "Voted", ASK, tag="Voted", tag_side=-1)),
                 (6.8, lambda: self.state("B", decide_3pc(others))),
                 (7.0, lambda: self.msg("B", "D", "abort", ABORT)),
                 (7.0, lambda: self.msg("B", "E", "abort", ABORT, tag="abort", tag_side=-1)),
                 (8.0, lambda: self.state("D", "Abort")),
                 (8.0, lambda: self.state("E", "Abort"))]
        assert decide_3pc(others) == "Abort"
        self.story(acts, [(3.5, None, 0),
                          (4.6, "A reaches PreCommit, and then the link to A breaks", 3.5),
                          (6.8, "B, D, E time out in Voted. B asks around: A does not answer, D and E are in Voted",
                           5.5),
                          (None, "Nobody they can reach is in PreCommit, so they abort, as 3PC prescribes for crashes",
                           5)])
        self.caption("A sits in PreCommit and hears nothing. The right decision for A here: abort", 4.5)
        self.finish_caption()

    def run2(self):
        acts = self.phase1() + self.a_side() + [(2.2, lambda: self.state("Coordinator", "PreCommit"))]
        for n in ("A", "B", "D", "E"):
            acts.append((2.4, lambda n=n: self.msg("Coordinator", n, "PREPARE_COMMIT", PREP, head=n == "A")))
        for n in ("B", "D", "E"):
            acts += [(3.4, lambda n=n: self.state(n, "PreCommit")),
                     (3.6, lambda n=n: self.msg(n, "Coordinator", "READY_COMMIT", PREP)),
                     (5.4, lambda n=n: self.msg("Coordinator", n, "GLOBAL_COMMIT", COMMIT, head=n == "B")),
                     (6.4, lambda n=n: self.state(n, "Commit"))]
        acts += [(5.0, lambda: self.timer("Coordinator")),
                 (5.2, lambda: self.state("Coordinator", "Commit")),
                 (5.4, lambda: self.msg("Coordinator", "A", "GLOBAL_COMMIT", COMMIT))]
        self.timeline(acts)
        self.caption("A's READY_COMMIT is lost. The coordinator times out in PreCommit: all voted yes, so it commits",
                     5.5)
        self.finish_caption()
        self.caption("B, D, E commit. A again sits in PreCommit and hears nothing. Right decision for A: commit", 5)
        self.finish_caption()

    def compare(self):
        rows = ["gets VOTE_REQUEST", "sends VOTE_COMMIT", "gets PREPARE_COMMIT", "sends READY_COMMIT",
                "hears nothing more", "times out in PreCommit"]
        size = 21
        h1 = self.label("A in run 1", 24, color=WHITE)
        h2 = self.label("A in run 2", 24, color=WHITE)
        left = VGroup(*[self.label(r, size, color=GREY_A) for r in rows]).arrange(DOWN, aligned_edge=LEFT, buff=0.2)
        right = left.copy()
        eq = VGroup(*[self.label("=", size, color=HPIYELLOW).move_to([0, r.get_y(), 0]) for r in left])
        left.next_to(ORIGIN, LEFT, 0.6).shift(UP * 0.4)
        right.next_to(ORIGIN, RIGHT, 0.6).shift(UP * 0.4)
        for e, r in zip(eq, left):
            e.move_to([0, r.get_y(), 0])
        h1.next_to(left, UP, 0.35)
        h2.next_to(right, UP, 0.35)
        d1 = self.label("others abort: right for A is abort", 21, color=ABORT).next_to(left, DOWN, 0.45)
        d2 = self.label("others commit: right for A is commit", 21, color=COMMIT).next_to(right, DOWN, 0.45)
        d1.align_to(left, LEFT)
        d2.align_to(right, LEFT)
        self.caption("Side by side: what A sees. Exactly the same in both runs", 4.5)
        self.clear_diagram(keep=[self.title_mob])
        self.play(FadeIn(h1), FadeIn(h2), FadeIn(left), FadeIn(right), FadeIn(eq))
        self.finish_caption()
        self.caption("Yet abort is right in one run and commit in the other. A cannot know which run it is in", 5.5)
        self.play(FadeIn(d1), FadeIn(d2))
        self.finish_caption()
        self.caption("Whatever A decides alone may contradict the others. Under partitions, 3PC cannot be safe "
                     "and live at once", 6)
        self.finish_caption()
