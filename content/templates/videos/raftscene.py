"""Raft for the lecture videos: a small Raft model and the scene base on top of dsscene.

Used by ../../ch_13_consensus/videos/raft.py (log replication) and
../../ch_09_msqQueuing/videos/election.py (leader election), so both chapters look alike.

The model (RaftCluster) follows Ongaro/Ousterhout, Fig. 2: AppendEntries and RequestVote
receiver rules, leader commit rule, election timers. Every message is handled by its
receiver when it arrives (RaftScene.on_...); scenes decide which message is slow or lost
and when time passes. Everything shown (logs, terms, votes, timers) is computed by the model.

Screen layouts (LAYOUTS): "full" = cluster left, log table right; "split" = the same in
the upper half and a message sequence chart below. View "log" shows the log table, view
"state" (leader election without logs) a table with term, vote and election timer.
"""
from manim import *

from dataclasses import dataclass, field
import random
from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent))
from dsscene import *

# =====================================================================
# Model
# =====================================================================

@dataclass(frozen=True)
class Entry:
    term: int
    cmd: str            # "x←3": set variable x to 3


@dataclass(frozen=True)
class AppendEntries:
    term: int
    prev_index: int
    prev_term: int
    entries: tuple
    commit: int         # leader's commit index


@dataclass(frozen=True)
class RequestVote:
    term: int
    candidate: str
    last_index: int
    last_term: int


@dataclass
class Outcome:
    success: bool
    reason: str = "ok"          # ok, missing (no entry at prev_index), mismatch (other term there)
    match: int = 0              # follower's log agrees with the leader up to this index
    deleted: list = field(default_factory=list)   # indices of conflicting entries removed
    term: int = 0               # receiver's term (stale: the sender's term was lower)


@dataclass
class Node:
    name: str
    term: int = 1
    role: str = "follower"
    log: list = field(default_factory=list)       # log[i-1] is the entry with index i
    commit: int = 0
    applied: int = 0
    state: dict = field(default_factory=dict)
    voted_for: str = None
    votes: set = field(default_factory=set)       # candidate: who voted for it in this term
    timeout: float = 10.0                         # election timeout (randomly chosen)
    deadline: float = float("inf")                # election timer expires at this time
    alive: bool = True

    def last_term(self):
        return self.log[-1].term if self.log else 0

    def term_at(self, index):
        """Term of the entry at index; 0 for index 0, None if there is no such entry"""
        if index == 0:
            return 0
        return self.log[index - 1].term if index <= len(self.log) else None


class RaftCluster:
    def __init__(self, names, timeout_range=(10.0, 16.0), seed=1):
        """timeout_range: election timeouts are drawn from it, anew at every timer restart
        (as in HashiCorp raft; the Raft paper asks for random values from a fixed interval).
        seed: the same seed gives the same "random" timeouts, so dry and real run agree."""
        self.nodes = {n: Node(n) for n in names}
        self.timeout_range = timeout_range
        self.rng = random.Random(seed)
        self.planned = {}           # name -> list of timeouts to use (in this order) before random ones
        self.next_index = {}
        self.match_index = {}

    def set(self, name, log, commit, term):
        node = self.nodes[name]
        node.log, node.commit, node.term = list(log), commit, term
        self.apply(name)

    def majority(self):
        return len(self.nodes) // 2 + 1

    def become_leader(self, leader, term):
        lead = self.nodes[leader]
        lead.term, lead.role = term, "leader"
        # A new leader knows nothing about the followers: it assumes their logs match its own
        self.next_index = {n: len(lead.log) + 1 for n in self.nodes if n != leader}
        self.match_index = {n: 0 for n in self.nodes}
        self.match_index[leader] = len(lead.log)

    def client_request(self, leader, cmd):
        lead = self.nodes[leader]
        lead.log.append(Entry(lead.term, cmd))
        self.match_index[leader] = len(lead.log)
        return len(lead.log)

    def append_entries(self, leader, follower):
        """AppendEntries the leader currently sends to follower (empty entries = heartbeat)"""
        lead = self.nodes[leader]
        prev = self.next_index[follower] - 1
        return AppendEntries(lead.term, prev, lead.term_at(prev), tuple(lead.log[prev:]), lead.commit)

    def receive(self, follower, ae, now=None):
        """Receiver rules of AppendEntries; now: time, for resetting the election timer"""
        node = self.nodes[follower]
        if ae.term < node.term:
            return Outcome(False, "stale", term=node.term)
        if ae.term > node.term:
            node.voted_for = None
        node.term, node.role = ae.term, "follower"
        if now is not None:
            self.restart_timer(follower, now)
        have = node.term_at(ae.prev_index)
        if have != ae.prev_term:
            return Outcome(False, "missing" if have is None else "mismatch")
        deleted = []
        for k, entry in enumerate(ae.entries):
            index = ae.prev_index + 1 + k
            if index <= len(node.log) and node.log[index - 1].term != entry.term:
                deleted = list(range(index, len(node.log) + 1))
                del node.log[index - 1:]
            if index > len(node.log):
                node.log.append(entry)
        last_new = ae.prev_index + len(ae.entries)
        node.commit = max(node.commit, min(ae.commit, last_new))
        return Outcome(True, "ok", last_new, deleted)

    def reply(self, leader, follower, outcome):
        """Leader processes the follower's answer; an answer with a higher term makes it
        step down"""
        lead = self.nodes[leader]
        if outcome.reason == "stale":
            if outcome.term > lead.term:
                lead.term, lead.role, lead.voted_for = outcome.term, "follower", None
            return
        if outcome.success:
            self.match_index[follower] = max(self.match_index[follower], outcome.match)
            self.next_index[follower] = self.match_index[follower] + 1
        else:
            self.next_index[follower] = max(1, self.next_index[follower] - 1)

    # ---------- Election ----------
    def restart_timer(self, name, now):
        """Election timer starts anew, with a new random timeout"""
        node = self.nodes[name]
        if self.planned.get(name):
            node.timeout = self.planned[name].pop(0)
        else:
            node.timeout = round(self.rng.uniform(*self.timeout_range), 1)
        node.deadline = now + node.timeout

    def start_timers(self, now):
        for name, node in self.nodes.items():
            if node.alive and node.role != "leader":
                self.restart_timer(name, now)

    def crash(self, name):
        node = self.nodes[name]
        node.alive, node.deadline = False, float("inf")

    def recover(self, name, now=None):
        """Restart after a crash: log, term and vote were on stable storage; follower"""
        node = self.nodes[name]
        node.alive, node.role, node.votes = True, "follower", set()
        if now is not None:
            self.restart_timer(name, now)

    def next_timeout(self):
        """(name, time) of the election timer that expires next"""
        waiting = [n for n in self.nodes.values() if n.alive and n.role != "leader"]
        first = min(waiting, key=lambda n: n.deadline)
        return first.name, first.deadline

    def expired(self, now):
        return [n.name for n in self.nodes.values()
                if n.alive and n.role != "leader" and n.deadline <= now + 1e-9]

    def start_election(self, name, now):
        """Election timer expired: new term, candidate, votes for itself, timer restarts"""
        node = self.nodes[name]
        node.term += 1
        node.role, node.voted_for, node.votes = "candidate", name, {name}
        self.restart_timer(name, now)

    def request_vote(self, candidate):
        node = self.nodes[candidate]
        return RequestVote(node.term, candidate, len(node.log), node.last_term())

    def receive_request_vote(self, name, rv, now):
        """Receiver rules of RequestVote; returns whether the vote is granted"""
        node = self.nodes[name]
        if rv.term < node.term:
            return False
        if rv.term > node.term:
            node.term, node.role, node.voted_for = rv.term, "follower", None
        up_to_date = (rv.last_term, rv.last_index) >= (node.last_term(), len(node.log))
        if node.voted_for in (None, rv.candidate) and up_to_date:
            node.voted_for = rv.candidate
            self.restart_timer(name, now)           # granting a vote restarts the timer
            return True
        return False

    def receive_vote(self, candidate, voter, granted, term):
        """Candidate counts a vote; returns True if it just won the election"""
        node = self.nodes[candidate]
        if node.role != "candidate" or term != node.term or not granted:
            return False
        node.votes.add(voter)
        if len(node.votes) >= self.majority():
            self.become_leader(candidate, node.term)
            return True
        return False

    def stored_on(self, index):
        return [n for n, m in self.match_index.items() if m >= index]

    def advance_commit(self, leader):
        """Highest index of the current term stored on a majority becomes committed"""
        lead = self.nodes[leader]
        for index in range(len(lead.log), lead.commit, -1):
            if lead.log[index - 1].term == lead.term and len(self.stored_on(index)) >= self.majority():
                lead.commit = index
                return index
        return None

    def apply(self, name):
        """Apply all committed, not yet applied entries to the state machine"""
        node = self.nodes[name]
        for entry in node.log[node.applied:node.commit]:
            var, value = entry.cmd.split("←")
            node.state[var] = value
        node.applied = node.commit


# =====================================================================
# Log table
# =====================================================================

TERM_COLOR = {1: HPITEAL, 2: HPIBLUE, 3: HPIORANGE, 4: HPILILAC, 5: HPIGREEN}
COMMITTED, UNCOMMITTED = 0.85, 0.12        # fill opacity of a log entry


class LogView:
    """One row per server: log entries (colour and Tn = term), then the state machine"""

    def __init__(self, scene, names, origin, slots=6, cell=0.68, step=0.8, row_h=0.92, legend="below"):
        self.scene, self.origin, self.cell, self.step, self.row_h = scene, origin, cell, step, row_h
        self.fs = cell / 0.68           # font scale; all sizes below are for cell = 0.68
        self.row = {n: k for k, n in enumerate(names)}
        self.cells = {n: {} for n in names}      # index -> [Entry, committed, mobject]
        self.fsm = {}
        label = scene.label
        parts = []
        for i in range(1, slots + 1):
            parts.append(label(str(i), self.size(18), color=GREY_B).move_to(self.pos(names[0], i) + UP * 0.62 * self.fs))
        parts.append(label("index", self.size(18), color=GREY_B).next_to(parts[0], LEFT, 0.5 * self.fs))
        self.fsm_x = self.pos(names[0], slots)[0] + step / 2 + 0.25
        parts.append(label("state machine", self.size(18), color=GREY_B)
                     .move_to(parts[0]).set_x(self.fsm_x, LEFT))
        for n in names:
            parts.append(label(n, self.size(24), color=WHITE).next_to(self.pos(n, 1), LEFT, 0.55 * self.fs))
            for i in range(1, slots + 1):
                parts.append(Square(cell, stroke_color=GREY_D, stroke_width=1.5).move_to(self.pos(n, i)))
        self.frame = VGroup(*parts)
        self.legend = self.make_legend(names, legend)

    def size(self, s):
        return max(12, s * self.fs)

    def pos(self, name, index):
        return self.origin + RIGHT * self.step * (index - 1) + DOWN * self.row_h * self.row[name]

    def make_legend(self, names, where):
        """Legend below the table, or (where = "right") as a column right of the state machines"""
        sample = Entry(2, "y←2")
        size = 16 if where == "below" else 15 / 0.8
        items = VGroup(
            VGroup(self.make_cell(sample, True), self.scene.label("committed", size, color=GREY_B)).arrange(RIGHT, buff=0.15),
            VGroup(self.make_cell(sample, False), self.scene.label("not yet committed", size, color=GREY_B)).arrange(RIGHT, buff=0.15),
            self.scene.label("T2 = term", size, color=GREY_B),
        )
        if where == "below":
            last = names[-1]
            items.arrange(RIGHT, buff=0.45).scale(0.8)
            return items.next_to(self.pos(last, 1), DOWN, 0.55).set_x(self.pos(last, 1)[0] - self.cell / 2, LEFT)
        items.arrange(DOWN, buff=0.18, aligned_edge=LEFT).scale(0.8)
        return items.move_to(self.pos(names[0], 1), aligned_edge=UP).set_x(self.fsm_x + 1.9, LEFT)

    def make_cell(self, entry, committed):
        color = TERM_COLOR[entry.term]
        square = Square(self.cell, stroke_color=color, stroke_width=3, fill_color=color,
                        fill_opacity=COMMITTED if committed else UNCOMMITTED)
        fs = self.fs
        term = self.scene.label(f"T{entry.term}", 14 * fs, color=WHITE).move_to(square).shift(UP * 0.18 * fs)
        cmd = self.scene.label(entry.cmd, 19 * fs, color=WHITE).move_to(square).shift(DOWN * 0.09 * fs)
        return VGroup(square, term, cmd)

    def fsm_text(self, node):
        text = "  ".join(f"{v}={node.state[v]}" for v in sorted(node.state)) or "–"
        mob = self.scene.label(text, self.size(20), color=WHITE).move_to(self.pos(node.name, 1)).set_x(self.fsm_x, LEFT)
        mob.raw = text
        return mob

    def show(self, node):
        """Initial state of a row, without animation"""
        mobs = []
        for i, entry in enumerate(node.log, 1):
            mob = self.make_cell(entry, i <= node.commit).move_to(self.pos(node.name, i))
            self.cells[node.name][i] = [entry, i <= node.commit, mob]
            mobs.append(mob)
        self.fsm[node.name] = self.fsm_text(node)
        return VGroup(*mobs, self.fsm[node.name])

    def log_anims(self, node):
        """Animations bringing the row's entries in line with the model (remove, then add)"""
        shown, anims = self.cells[node.name], []
        for i in sorted(shown):
            if i > len(node.log) or node.log[i - 1] != shown[i][0]:
                anims.append(FadeOut(shown.pop(i)[2], shift=DOWN * 0.3))
        for i, entry in enumerate(node.log, 1):
            if i not in shown:
                mob = self.make_cell(entry, i <= node.commit).move_to(self.pos(node.name, i))
                shown[i] = [entry, i <= node.commit, mob]
                anims.append(FadeIn(mob, shift=RIGHT * 0.3))
        return anims

    def commit_anims(self, node):
        """Animations: newly committed entries become solid, state machine updated"""
        anims = []
        for i, cell in self.cells[node.name].items():
            if i <= node.commit and not cell[1]:
                cell[1] = True
                anims.append(cell[2][0].animate.set_fill(opacity=COMMITTED))
        new = self.fsm_text(node)
        if new.raw != self.fsm[node.name].raw:
            self.fsm[node.name].raw = new.raw
            # one after the other: run in parallel, Indicate would undo the Transform
            anims.append(Succession(Transform(self.fsm[node.name], new),
                                    Indicate(self.fsm[node.name], color=HPIYELLOW, scale_factor=1.3)))
        return anims

    def cell_mob(self, name, index):
        return self.cells[name][index][2]

    def check_box(self, name, index, ok):
        return Square(self.cell + 0.14 * self.fs, stroke_color=HPIGREEN if ok else HPIRED,
                      stroke_width=5 * self.fs).move_to(self.pos(name, index))


# =====================================================================
# State table (leader election, no logs)
# =====================================================================

class StateView:
    """One row per server, at the same places as the LogView rows: term, vote, election timer.

    The timer bar's full length is the server's random timeout, the filled part the time
    left; refresh(time) is a time listener, so the bars shrink while time passes.
    """

    def __init__(self, scene, names, origin, row_h=0.58, cols=(0.2, 1.4, 2.4), bar_scale=0.15, size=15):
        self.scene, self.origin, self.row_h, self.cols, self.scale, self.size = \
            scene, origin, row_h, cols, bar_scale, size
        self.row = {n: k for k, n in enumerate(names)}
        label = scene.label
        parts = []
        for k, head in enumerate(["term", "voted for", "election timer"]):
            t = label(head, size - 1, color=GREY_B).move_to(self.pos(names[0], k) + UP * 0.44)
            if k == 2:
                t.set_x(self.pos(names[0], 2)[0], LEFT)
            parts.append(t)
        for n in names:
            parts.append(label(n, size + 3, color=WHITE).move_to(self.pos(n, 0)).set_x(origin[0] - 0.3, RIGHT))
        self.frame = VGroup(*parts)
        self.mobs = {}          # name -> dict(term, vote, outline, fill, note)
        self.raw = {}           # name -> dict(term, vote, status, deadline)
        self.flash = {}         # name -> sim time its timer last restarted (outline flashes)

    def pos(self, name, col):
        return self.origin + RIGHT * self.cols[col] + DOWN * self.row_h * self.row[name]

    def _text(self, name, col, text, color=WHITE):
        return self.scene.label(text, self.size + 1, color=color).move_to(self.pos(name, col))

    def _bar(self, node, width, color):
        h = 0.2
        return Rectangle(width=max(width, 1e-3), height=h, stroke_width=0, fill_color=color,
                         fill_opacity=0.85 if width > 1e-3 else 0).move_to(self.pos(node.name, 2), aligned_edge=LEFT)

    @staticmethod
    def status(node):
        return "crashed" if not node.alive else ("leader" if node.role == "leader" else "timer")

    def show(self, raft, now):
        self.raft = raft
        group = VGroup()
        for node in raft.nodes.values():
            outline = self._outline(node)
            m = dict(term=self._text(node.name, 0, str(node.term)),
                     vote=self._text(node.name, 1, node.voted_for or "–"),
                     outline=outline, fill=self._bar(node, 0, HPITEAL),
                     note=self.scene.label(" ", self.size, color=GREY_B))
            self.mobs[node.name] = m
            st = self.status(node)
            if st != "timer":
                outline.set_opacity(0)
                m["note"].become(self._note(node.name, st))
            self.raw[node.name] = dict(term=node.term, vote=node.voted_for, status=st,
                                       deadline=node.deadline, timeout=node.timeout)
            group.add(*m.values())
        self.refresh(now)
        return group

    def _outline(self, node):
        return Rectangle(width=node.timeout * self.scale, height=0.2, stroke_color=GREY_C,
                         stroke_width=1.5).move_to(self.pos(node.name, 2), aligned_edge=LEFT)

    def _note(self, name, status):
        text, color = {"leader": ("leader: sends heartbeats", HPIYELLOW), "crashed": ("crashed", HPIRED)}[status]
        return self.scene.label(text, self.size, color=color).move_to(self.pos(name, 2)).set_x(self.pos(name, 2)[0], LEFT)

    def bars(self):
        """The mobjects refresh changes"""
        return VGroup(*[mob for m in self.mobs.values() for mob in (m["outline"], m["fill"])])

    def refresh(self, now):
        """Time listener: bars show the time left"""
        for node in self.raft.nodes.values():
            m = self.mobs[node.name]
            if self.status(node) != "timer":
                m["fill"].become(self._bar(node, 0, HPITEAL))
                continue
            left = min(max(node.deadline - now, 0), node.timeout)
            m["fill"].become(self._bar(node, left * self.scale, HPITEAL))
            since = now - self.flash.get(node.name, -1e9)
            if left <= 1e-6:
                m["outline"].set_stroke(HPIRED, width=3)
            elif 0 <= since < 0.8:
                # timer just restarted: yellow flash, fading back to grey in sim time
                q = since / 0.8
                m["outline"].set_stroke(interpolate_color(HPIYELLOW, GREY_C, q), width=3 - 1.5 * q)
            else:
                m["outline"].set_stroke(GREY_C, width=1.5)

    def anims(self, node, now):
        """Animations for everything that changed in node's row (call after the model changed)"""
        m, raw, anims = self.mobs[node.name], self.raw[node.name], []
        if node.term != raw["term"]:
            anims.append(Transform(m["term"], self._text(node.name, 0, str(node.term))))
        if node.voted_for != raw["vote"]:
            anims.append(Transform(m["vote"], self._text(node.name, 1, node.voted_for or "–")))
        st = self.status(node)
        if st != raw["status"]:
            if raw["status"] == "timer":
                anims.append(m["outline"].animate.set_opacity(0))
            anims.append(Transform(m["note"], self._note(node.name, st) if st != "timer"
                                   else self.scene.label(" ", self.size)))
            if st == "crashed":
                anims += [m["term"].animate.set_opacity(0.35), m["vote"].animate.set_opacity(0.35)]
        if st == "timer" and (node.deadline != raw["deadline"] or raw["status"] != "timer"):
            # timer (re)started, with a new random timeout: outline gets its new length at
            # once (like the filled part), then a short yellow flash in sim time (refresh); no
            # animation, so a heartbeat does not stop the clock
            m["outline"].become(self._outline(node))
            self.flash[node.name] = now
        self.raw[node.name] = dict(term=node.term, vote=node.voted_for, status=st,
                                   deadline=node.deadline, timeout=node.timeout)
        self.refresh(now)
        return anims


# =====================================================================
# Scene base
# =====================================================================

NAMES = ["S1", "S2", "S3", "S4", "S5"]

LAYOUTS = {
    # cluster left, log table right, whole picture
    "full": dict(title=26, center=(-3.95, 0.1), radius=2.15, node_radius=0.5, msg_size=14,
                 log=dict(origin=np.array([0.35, 2.45, 0]), cell=0.68, step=0.8, row_h=0.92, legend="below"),
                 client=(-6.2, 2.6), stored=(0.6, 18), msc=None),
    # the same in the upper half; lower half: message sequence chart, time to the right
    "split": dict(title=20, center=(-4.55, 1.8), radius=1.3, node_radius=0.32, msg_size=11,
                  log=dict(origin=np.array([-0.7, 3.0, 0]), cell=0.48, step=0.56, row_h=0.58, legend="right"),
                  client=(-6.5, 3.05), stored=(0.45, 14),
                  msc=dict(top=-0.05, step=0.46, left=-6.2, right=6.9, speed=0.85),
                  # view "state": no client, so the MSC has one line less
                  state=dict(origin=np.array([-0.6, 3.0, 0]), row_h=0.58, cols=(0.2, 1.4, 2.4), bar_scale=0.15),
                  state_legend=(4.75, 3.05), msc_state=dict(top=-0.15, step=0.5)),
}




class RaftScene(MessageScene):
    """Raft on top of MessageScene. Every message is handled by its receiver when it
    arrives (on_... methods): the follower checks and stores entries or grants its vote,
    restarts its election timer and answers at once; the leader counts each answer when it
    arrives, commits as soon as a majority has an entry, retries a rejected AppendEntries
    at once; a candidate becomes leader with the vote that makes the majority and sends
    heartbeats at once. Scripts only start things (client request, heartbeat round,
    election) and let time run (run, pass_time) with stop conditions for their captions.
    """
    layout = "full"
    view = "log"
    msc_speed = None        # overrides the layout's MSC speed (units per second)
    spacing = 0.3           # sim seconds between the messages of one round (they do not cover each other)

    def build(self, title, logs=None, leader="S1", client=None, crashed=(), term=1, timers=False, seed=1,
              planned=None):
        """logs: name -> (log, commit, term), default: empty logs in term; leader is elected
        with its term.

        client: layout name -> client position, if not the layout's default (view "log" only).
        crashed: nodes that are down from the start.
        timers: followers run election timers (view "state"); seed for their random timeouts.
        planned: name -> timeouts to use first (a case that random values rarely produce).
        """
        lay = LAYOUTS[self.layout]
        self.node_radius, self.msg_size = lay["node_radius"], lay["msg_size"]
        self.title(title, lay["title"])
        self.raft = RaftCluster(NAMES, seed=seed)
        self.raft.planned = {n: list(v) for n, v in (planned or {}).items()}
        logs = logs or {n: ([], 0, term) for n in NAMES}
        for name, (log, commit, t) in logs.items():
            self.raft.set(name, log, commit, t)
        self.raft.become_leader(leader, self.raft.nodes[leader].term)
        if timers:
            self.raft.start_timers(self.sim_time)
        self.add(self.make_cluster(NAMES, center=np.array([*lay["center"], 0]), radius=lay["radius"]))
        self.shown_info = {}
        for name, node in self.raft.nodes.items():
            self.shown_info[name] = f"{node.role} · term {node.term}"
            self.set_role(name, node.role, self.shown_info[name])
        has_client = self.view == "log"
        if self.view == "log":
            self.logs = LogView(self, NAMES, **lay["log"])
            self.add(self.logs.frame, self.logs.legend, *[self.logs.show(n) for n in self.raft.nodes.values()])
        else:
            self.state = StateView(self, NAMES, **lay["state"])
            self.add(self.state.frame, self.state.show(self.raft, self.sim_time))
            self.time_listeners.append((self.state.refresh, self.state.bars()))
        if has_client:
            pos = (client or {}).get(self.layout, lay["client"])
            self.add(self.make_client(np.array([*pos, 0]), size=20 if self.layout == "full" else 15))
        if lay["msc"]:
            kwargs = dict(lay["msc"], **(lay["msc_state"] if self.view == "state" else {}))
            if self.msc_speed:
                kwargs["speed"] = self.msc_speed
            names = (["Client"] if has_client else []) + NAMES
            self.add(self.make_msc(names, dashed=["Client"], **kwargs))
            self.add(self.label("time →", 13, color=GREY_B)
                     .next_to([kwargs["right"], kwargs["top"], 0], UP + LEFT, 0.12))
            if self.view == "log":
                self.add(self.msc_legend().next_to(self.logs.legend, DOWN, 0.25, aligned_edge=LEFT))
            else:
                self.add(self.election_legend().move_to([*lay["state_legend"], 0], aligned_edge=UL))
        self.stored_offset, self.stored_size = lay["stored"]
        self.counts = {}            # key -> text "entry i on ...", "votes for X ..." in the cluster
        self.watch = None           # index whose copies are counted in that text
        self.pending_client = None  # (index, leader): client waits for this entry's commit
        for name in crashed:
            self.crash_now(name)

    def crash_now(self, name):
        """Node is down from the start: no animation"""
        self.raft.crash(name)
        self.shown_info[name] = "crashed"
        anims = self.crash_anims(name)
        if self.view == "log":
            anims += [c[2].animate.set_opacity(0.3) for c in self.logs.cells[name].values()]
            anims.append(self.logs.fsm[name].animate.set_opacity(0.3))
        else:
            anims += self.state.anims(self.raft.nodes[name], self.sim_time)
        self.play(*anims, run_time=1 / config.frame_rate)

    def node(self, name):
        return self.nodes[name]

    def alive(self, name):
        return self.raft.nodes[name].alive

    def election_legend(self, size=14):
        def item(symbol, text):
            return VGroup(symbol, self.label(text, size, color=GREY_B)).arrange(RIGHT, buff=0.15)
        arrow = lambda color: Arrow(LEFT * 0.2, RIGHT * 0.2, buff=0, color=color, stroke_width=3,
                                    tip_length=0.1, max_tip_length_to_length_ratio=0.5,
                                    max_stroke_width_to_length_ratio=100)
        return VGroup(
            item(hourglass(0.24), "timer expires"),
            item(dashed_arrow(LEFT * 0.2, RIGHT * 0.2, TERM_COLOR[1]), "heartbeat (AE)"),
            item(arrow(TERM_COLOR[2]), "RequestVote"),
            item(arrow(HPIGREEN), "vote / ack"),
            self.label("colour = term", size, color=GREY_B),
        ).arrange(DOWN, buff=0.15, aligned_edge=LEFT)

    def msc_legend(self):
        size = 15
        timer = VGroup(hourglass(0.24), self.label("timer expires", size, color=GREY_B)).arrange(RIGHT, buff=0.15)
        dashed = VGroup(dashed_arrow(LEFT * 0.2, RIGHT * 0.2, TERM_COLOR[2]),
                        self.label("AE without entries", size, color=GREY_B)).arrange(RIGHT, buff=0.15)
        return VGroup(timer, dashed).arrange(DOWN, buff=0.15, aligned_edge=LEFT)

    def timer_symbol(self, name):
        return hourglass(0.32 if self.layout == "full" else 0.24).next_to(self.node(name), RIGHT, 0.12)

    def show_timer(self, name):
        """Hourglass next to name and on its MSC line; fades in sim time. Returns the sim
        seconds to wait before sending, so that MSC arrows start right of the marker."""
        clock = self.timer_symbol(name)
        self.play(FadeIn(clock, scale=1.5), *self.mark_anims(name, "timer"))
        self.play(Indicate(clock, color=HPIYELLOW, scale_factor=1.4))
        self.fade_later(clock, start=0.8, duration=0.5)
        return 0.3 if self.msc else 0.0

    # ---------- Node state ----------
    def node_anims(self, name):
        """Animations: role colour and info text of a node, if changed in the model"""
        node = self.raft.nodes[name]
        if not node.alive:
            return []
        info = f"{node.role} · term {node.term}"
        if info == self.shown_info[name]:
            return []
        self.shown_info[name] = info
        return self.role_anims(name, node.role, info)

    def state_anims(self, names):
        """Animations for all changes of these nodes: cluster view and state table"""
        anims = [a for n in names for a in self.node_anims(n)]
        if self.view == "state":
            anims += [a for n in names for a in self.state.anims(self.raft.nodes[n], self.sim_time)]
        return anims

    def note_anims(self, name, text, color=WHITE):
        return [self.msc.note(name, text, color)] if self.msc else []

    def crash(self, name):
        """name crashes now"""
        self.raft.crash(name)
        self.shown_info[name] = "crashed"
        anims = self.crash_anims(name) + self.state_anims([name])
        if self.view == "log":
            anims += [c[2].animate.set_opacity(0.3) for c in self.logs.cells[name].values()]
            anims.append(self.logs.fsm[name].animate.set_opacity(0.3))
        self.play(*anims)

    def recover(self, name):
        """name restarts: log and term kept (stable storage), as a follower"""
        self.raft.recover(name, self.sim_time if self.view == "state" else None)
        node = self.raft.nodes[name]
        self.shown_info[name] = f"follower · term {node.term}"
        # opacity first, the follower outline after it: a role animation in the same play
        # would compete with set_opacity for the circle and keep the dimmed stroke
        anims = [self.nodes[name].animate.set_opacity(1), FadeOut(self.crosses.pop(name)),
                 self.info_text(name, self.shown_info[name], color=self._info_color("follower"))]
        if self.view == "log":
            anims += [c[2][0].animate.set_stroke(opacity=1).set_fill(opacity=COMMITTED if c[1] else UNCOMMITTED)
                      for c in self.logs.cells[name].values()]
            anims += [m.animate.set_opacity(1) for c in self.logs.cells[name].values() for m in c[2][1:]]
            anims.append(self.logs.fsm[name].animate.set_opacity(1))
        else:
            anims += self.state.anims(node, self.sim_time)
        if self.msc:
            anims += self.msc.recover(name)
        self.play(*anims)
        self.play(*self.role_anims(name, "follower", self.shown_info[name]), run_time=0.4)

    def split(self, *groups):
        """Network partition between the groups (lists of names; each a run of neighbours
        in the cluster): dashed line through the cluster, and in the MSC between the groups'
        lines while it lasts"""
        self.partition(*groups)
        g, n = self.groups, len(NAMES)
        mids = [(self.nodes[NAMES[k]].get_center() + self.nodes[NAMES[(k + 1) % n]].get_center()) / 2
                for k in range(n) if g[NAMES[k]] != g[NAMES[(k + 1) % n]]]
        assert len(mids) == 2, "groups must be runs of neighbours in the cluster"
        p, q = mids
        d = (q - p) / np.linalg.norm(q - p)
        self.cut_line = DashedLine(p - 0.45 * d, q + 0.45 * d, color=HPIRED, stroke_width=5, dash_length=0.12)
        anims = [Create(self.cut_line)]
        if self.msc:
            anims += self.msc.open_cut([n for n in NAMES], g)
        self.play(*anims)

    def heal(self):
        self.partition()
        if self.msc:
            self.msc.close_cut()
        self.play(FadeOut(self.cut_line))

    def next_timer(self):
        if self.view != "state":
            return None
        waiting = [n for n in self.raft.nodes.values()
                   if n.alive and n.role != "leader" and n.deadline < float("inf")]
        if not waiting:
            return None
        first = min(waiting, key=lambda n: n.deadline)
        return first.deadline, first.name

    def pass_until_timeout(self):
        """Time passes (messages underway arrive) until the next election timer expires;
        returns that server"""
        ev = self.run(timeouts=True)
        assert ev is not None and ev.kind == "timeout", f"no timer expired, but {ev}"
        return ev.dst

    def react(self, fl, anims, run_time=None):
        """The message fl has arrived: play anims (if any), together with its absorption
        unless that already happened. Without anims, it is absorbed in sim time."""
        if anims:
            kw = {} if run_time is None else dict(run_time=run_time)
            self.play(*([] if fl.gone else [self.absorb_anim(fl)]), *anims, **kw)

    # ---------- Client ----------
    def client_sends(self, leader, cmd):
        """Client sends cmd; on arrival the leader appends it and waits for the commit"""
        def arrive(fl):
            index = self.raft.client_request(leader, cmd)
            self.pending_client = (index, leader)
            self.watch = index
            self.react(fl, self.logs.log_anims(self.raft.nodes[leader])
                       + self.mark_anims(leader, "append", TERM_COLOR[self.raft.nodes[leader].term]))
        return self.post(self.message([cmd]), "Client", leader, kind="client", on_arrive=arrive)

    def client_answer(self, leader, index):
        node = self.raft.nodes[leader]
        var, value = node.log[index - 1].cmd.split("←")
        self.pending_client = None
        self.post(self.message([f"ok: {var}={value}"], color=HPIGREEN), leader, "Client", kind="answer",
                  on_arrive=lambda fl: self.react(fl, [Indicate(self.client, color=HPIGREEN)], run_time=0.8))

    # ---------- AppendEntries ----------
    def ae_msg(self, ae):
        if self.view == "state":
            msg = self.message([f"heartbeat T{ae.term}"], color=TERM_COLOR[ae.term])
            msg.msc_dashed = True
            return msg
        if ae.entries:
            top = "AE  " + ",  ".join(f"{i}: {e.cmd}" for i, e in enumerate(ae.entries, ae.prev_index + 1))
        else:
            top = "AE  heartbeat"
        bottom = f"prev {ae.prev_index}/T{ae.prev_term} · commit {ae.commit}"
        msg = self.message([top, bottom], color=TERM_COLOR[ae.term])
        msg.msc_dashed = not ae.entries         # heartbeat: dashed arrow in the MSC
        return msg

    def broadcast(self, leader, targets, lose=(), delay=None, timer=False):
        """Leader sends AppendEntries to targets, one shortly after the other.

        lose: these messages get lost (as all to crashed servers); delay: name -> factor on
        the travel time (slow message). timer: the round is triggered by the leader's
        heartbeat timer (not by an event): hourglass next to the leader and in the MSC.
        Returns name -> Flight (flight.payload: the AppendEntries).
        """
        delay = delay or {}
        start = self.show_timer(leader) if timer else 0.0
        return {f: self.send_ae(leader, f, lose=f in lose, delay=delay.get(f),
                                after=start + k * self.spacing)
                for k, f in enumerate(targets)}

    def send_ae(self, leader, f, lose=False, delay=None, after=0.0):
        ae = self.raft.append_entries(leader, f)
        return self.post(self.ae_msg(ae), leader, f, kind="ae", delay=delay, after=after, payload=ae,
                         lose=lose or not self.alive(f),
                         on_arrive=lambda fl: self.on_append_entries(leader, f, ae, fl))

    def on_append_entries(self, leader, f, ae, fl):
        """f receives AppendEntries: checks it, changes its log, restarts its timer, answers"""
        if self.view == "state":
            out = self.raft.receive(f, ae, now=self.sim_time)
            self.react(fl, self.state_anims([f]))
        else:
            out = self.receive_log(f, ae, fl)
        if out.reason == "stale":
            text = f"reject: term {out.term}"
        elif self.view == "log":
            text = f"ack {out.match}" if out.success else "reject"
        else:
            text = f"ack T{self.raft.nodes[f].term}" if out.success else "reject"
        msg = self.message([text], color=HPIGREEN if out.success else HPIRED)
        self.post(msg, f, leader, kind="ack" if out.success else "reject",
                  on_arrive=lambda fl2: self.on_ae_reply(leader, f, out, fl2))

    def receive_log(self, f, ae, fl):
        """View "log": consistency check (box at the predecessor), conflicting entries
        deleted, new entries appended, commit index taken over"""
        node = self.raft.nodes[f]
        log_before, commit_before = list(node.log), node.commit
        out = self.raft.receive(f, ae)
        # the check matters for every AppendEntries; drawn only if it fails or brings entries
        box = None
        if ae.prev_index > 0 and (ae.entries or not out.success) and out.reason != "stale":
            box = self.logs.check_box(f, ae.prev_index, out.success)
        first = ([Create(box)] if box else []) + ([] if out.success else self.mark_anims(f, "reject"))
        first += self.state_anims([f])          # a higher term: f adopts it
        self.react(fl, first, run_time=0.6)
        if box and not out.success:
            self.wait(0.6)
        doomed = [self.logs.cell_mob(f, i) for i in out.deleted]
        if doomed:
            self.play(*[Indicate(m, color=HPIRED, scale_factor=1.15) for m in doomed],
                      *self.mark_anims(f, "delete"), run_time=1.0)
        anims = self.logs.log_anims(node)
        if node.log != log_before:
            anims += self.mark_anims(f, "append", TERM_COLOR[node.log[-1].term])
        if box:
            anims.append(FadeOut(box))
        self.react(fl, anims, run_time=0.8)
        self.raft.apply(f)
        if node.commit != commit_before:
            self.react(fl, self.logs.commit_anims(node)
                       + self.mark_anims(f, "commit", TERM_COLOR[node.log[node.commit - 1].term]), run_time=1.2)
        return out

    def on_ae_reply(self, leader, f, out, fl):
        """Leader gets f's answer: updates next/match index, retries at once after a
        reject, commits as soon as a majority stores an entry of its term"""
        was_leader = self.raft.nodes[leader].role == "leader"
        self.raft.reply(leader, f, out)
        if was_leader and self.raft.nodes[leader].role != "leader":
            term = self.raft.nodes[leader].term
            self.react(fl, self.state_anims([leader])
                       + self.note_anims(leader, f"follower T{term}", ROLE_COLOR["follower"]), run_time=0.8)
            return
        if self.view == "state" or self.raft.nodes[leader].role != "leader":
            return
        if not out.success:
            self.send_ae(leader, f)
            return
        anims = []
        if self.watch is not None and out.match >= self.watch:
            anims += self.stored_anims(self.watch)
        self.react(fl, anims, run_time=0.6)
        self.try_commit(leader)

    def try_commit(self, leader):
        index = self.raft.advance_commit(leader)
        if index is None:
            return
        self.raft.apply(leader)
        self.play(*self.logs.commit_anims(self.raft.nodes[leader]),
                  *self.mark_anims(leader, "commit", TERM_COLOR[self.raft.nodes[leader].term]), run_time=1.2)
        if self.pending_client and self.pending_client[1] == leader and self.pending_client[0] <= index:
            self.client_answer(leader, self.pending_client[0])

    # ---------- Election ----------
    def rv_msg(self, rv):
        lines = [f"RequestVote T{rv.term}"]
        if self.view == "log":
            lines.append(f"last {rv.last_index}/T{rv.last_term}")
        return self.message(lines, color=TERM_COLOR[rv.term])

    def start_election(self, name):
        """name's election timer has expired: it becomes candidate in a new term"""
        clock = self.timer_symbol(name)
        self.play(FadeIn(clock, scale=1.5), *self.mark_anims(name, "timer"))
        self.raft.start_election(name, self.sim_time)
        node = self.raft.nodes[name]
        self.play(*self.state_anims([name]),
                  *self.note_anims(name, f"candidate T{node.term}", ROLE_COLOR["candidate"]))
        self.fade_later(clock, start=0.3, duration=0.5)

    def request_votes(self, candidate, targets, lose=(), delay=None):
        """Candidate sends RequestVote to targets; returns name -> Flight"""
        delay = delay or {}
        rv = self.raft.request_vote(candidate)
        start = 0.3 if self.msc else 0.0        # MSC: arrows start right of the note
        return {f: self.post(self.rv_msg(rv), candidate, f, kind="rv", delay=delay.get(f),
                             after=start + k * self.spacing, payload=rv,
                             lose=f in lose or not self.alive(f),
                             on_arrive=lambda fl, f=f: self.on_request_vote(candidate, f, rv, fl))
                for k, f in enumerate(targets)}

    def on_request_vote(self, candidate, f, rv, fl):
        """f decides on its vote (and adopts a higher term) and answers at once"""
        granted = self.raft.receive_request_vote(f, rv, self.sim_time)
        term = self.raft.nodes[f].term
        self.react(fl, self.state_anims([f]), run_time=0.8)
        text, color = (f"vote T{term}", HPIGREEN) if granted else (f"no vote T{term}", HPIRED)
        self.post(self.message([text], color=color), f, candidate, kind="vote", payload=granted,
                  on_arrive=lambda fl2: self.on_vote(candidate, f, granted, term, fl2))

    def on_vote(self, candidate, voter, granted, term, fl):
        """Candidate counts the vote; with a majority it becomes leader and sends
        heartbeats at once. Votes arriving after that change nothing."""
        node = self.raft.nodes[candidate]
        counted = granted and node.role == "candidate" and term == node.term
        won = self.raft.receive_vote(candidate, voter, granted, term)
        if not counted:
            return
        votes = sorted(node.votes)
        self.react(fl, self.count_anims(f"votes for {candidate}: {' '.join(votes)} = {len(votes)} of {len(NAMES)}",
                                        len(votes) >= self.raft.majority(), key=candidate), run_time=0.6)
        if won:
            self.play(*self.state_anims([candidate]),
                      *self.note_anims(candidate, f"leader T{node.term}", ROLE_COLOR["leader"]))
            self.broadcast(candidate, [n for n in NAMES if n != candidate])

    # ---------- Counting ----------
    def stored_anims(self, index):
        on = self.raft.stored_on(index)
        return self.count_anims(f"entry {index} on {' '.join(sorted(on))}: {len(on)} of {len(NAMES)}",
                                len(on) >= self.raft.majority())

    def count_anims(self, text, majority, key="stored"):
        """Text in the middle of the cluster (majority reached: green); one line per key
        (e.g. one per candidate in a split vote), further lines above the first"""
        color = HPIGREEN if majority else GREY_B
        new = self.label(text, self.stored_size, color=color)
        if key in self.counts:
            return [Transform(self.counts[key], new.move_to(self.counts[key]))]
        # just below the middle of the cluster: free, and close to every possible leader;
        # several lines centred there, one below the other
        self.counts[key] = new
        row, n = self.stored_size / 58, len(self.counts)
        anims = []
        for k, mob in enumerate(self.counts.values()):
            pos = self.cluster_center + DOWN * (self.stored_offset + (k - (n - 1) / 2) * row)
            if mob is new:
                mob.move_to(pos)
                anims.append(FadeIn(mob))
            else:
                anims.append(mob.animate.move_to(pos))
        return anims

    def hide_stored(self):
        self.watch = None
        if self.counts:
            self.play(*[FadeOut(m) for m in self.counts.values()])
            self.counts = {}

    def highlight(self, mobs, color=HPIYELLOW):
        self.play(*[Indicate(m, color=color, scale_factor=1.15) for m in mobs], run_time=1.2)

    def finish(self):
        self.run()
        self.finish_caption()
        self.wait(1.5)
        if self.msc:
            print(f"MSC used up to x = {self.msc.clock:.2f} of {self.msc.right}")
