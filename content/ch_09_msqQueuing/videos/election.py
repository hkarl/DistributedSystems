"""Raft leader election videos for ch_09, section "Randomized timeout: Raft".

Same screen layout as the Raft videos of ch_13 (../../ch_13_consensus/videos/raft.py):
cluster top left, message sequence chart below. Where ch_13 shows the logs, these videos
show a table with term, vote and election timer per server. Model and scene base:
../../templates/videos/raftscene.py; the model decides votes, terms and when a timer expires.

Render (480p while scenes change; -qh only for the final version):
    manim -ql election.py LeaderElection SplitVote NewTermWithoutCrash
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/election/480p15
"""
from manim import *

from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent.parent.parent / "templates" / "videos"))
from raftscene import *


class ElectionScene(RaftScene):
    layout = "split"
    view = "state"


# =====================================================================
# Scene 1: leader crashes, a follower's timer expires, it wins the election
# =====================================================================

class LeaderElection(ElectionScene):
    """Heartbeats reset timers; leader crash; first timeout; RequestVote; majority; new leader."""
    msc_speed = 0.43

    seed = 5                # random timeouts; most seeds give two near-simultaneous timeouts (split vote)

    def script(self):
        self.build("Raft: leader election", leader="S1", term=1, timers=True, seed=self.seed)
        L, followers = "S1", ["S2", "S3", "S4", "S5"]
        state = self.state

        self.caption("Five servers. S1 is the leader of term 1, the others follow it", 4)
        self.highlight([self.node(L)])
        self.caption("Every follower runs an election timer with a random timeout: the length of its bar", 5.5)
        self.highlight([state.mobs[f]["outline"] for f in followers])

        self.caption("The leader sends heartbeats to its followers", 3)
        self.broadcast(L, followers, timer=True)
        self.run(before=arrival("ae", "S2"))
        self.caption("Each heartbeat restarts its follower's timer the moment it arrives, with a new random timeout", 6)
        self.run()
        self.caption("The followers acknowledge. Heartbeats come regularly, so no timer ever runs out", 5)
        self.pass_time(1.5)
        self.broadcast(L, followers, timer=True)
        self.run()

        self.caption("Now the leader crashes", 2.5)
        self.crash(L)
        self.caption("No more heartbeats: all timers run down", 3.5)
        c = self.pass_until_timeout()                   # whichever timer the model lets expire first
        term = self.raft.nodes[c].term + 1
        others = [n for n in NAMES if n != c]

        self.caption(f"{c}'s timer expires first. {c} becomes candidate for a new term {term} and votes for itself", 5.5)
        self.start_election(c)
        self.caption(f"It asks all others for their vote: RequestVote with term {term}", 4)
        self.request_votes(c, others)
        first = self.run(before=arrival("rv", lost=False))
        self.caption("A server votes for at most one candidate per term: first come, first voted", 5)
        self.run(after=arrival("rv", lost=False))
        self.caption(f"{first.dst} sees the higher term and adopts term {term}. It grants its vote, "
                     "which restarts its timer, too", 6)
        self.run(after=lambda e: self.raft.nodes[c].role == "leader")
        voters = sorted(self.raft.nodes[c].votes - {c})
        assert len(voters) + 1 == self.raft.majority()
        self.caption(f"Votes from {' and '.join(voters)} plus its own: {len(voters) + 1} of 5, "
                     f"a majority. {c} is the leader of term {term}", 6)
        self.caption("It sends heartbeats at once, so that everyone learns about the new leader", 4.5)
        late = [fl.src for fl in self.flights if fl.kind == "vote" and not fl.handled]
        if late:
            self.run(after=arrival("vote"))
            self.caption(f"The vote of {late[0]} arrives too late to matter: the election is decided", 4.5)
        self.run()
        self.hide_stored()
        assert all(self.raft.nodes[n].term == term for n in others if self.alive(n))

        self.caption("Real timeouts are 150–300 ms, far longer than a message takes; here they are shortened", 5.5)
        self.finish()


# =====================================================================
# Scene 2: two candidates in the same term, nobody wins, next term decides
# =====================================================================

class SplitVote(ElectionScene):
    """Two timers expire almost together; split vote; a candidate's timer expires; new term.

    Random timeouts rarely produce a clean split vote (usually a third timer expires as well,
    or one candidate's requests arrive everywhere first). So this scene uses planned timeout
    values: still a new value at every restart, chosen to show the case.
    """
    msc_speed = 0.41
    planned = {"S2": [10.2, 11.0], "S4": [10.6, 14.0], "S3": [15.0, 15.0], "S5": [14.0, 15.0]}

    def votes_done(self, e=None):
        return not any(fl.kind in ("rv", "vote") and not fl.handled for fl in self.flights)

    def script(self):
        self.build("Raft: split vote", leader="S1", term=1, timers=True, crashed=["S1"], planned=self.planned)
        raft = self.raft

        self.caption("S1, the leader of term 1, has crashed. No more heartbeats: the followers' timers run down", 5.5)
        a = self.pass_until_timeout()
        self.caption(f"{a}'s timer expires first: {a} becomes candidate for term 2 and asks the others for their vote", 6)
        self.start_election(a)
        self.request_votes(a, ["S1", "S3", "S4", "S5"])
        ev = self.run(timeouts=True)
        assert ev is not None and ev.kind == "timeout", "second timer must expire while the first requests travel"
        b = ev.dst
        assert raft.nodes[b].term == 1 and raft.nodes[b].voted_for is None, f"{b} already saw {a}'s request"
        self.caption(f"Shortly after, {b}'s timer expires as well. {a}'s request has not reached {b} yet", 5)
        self.start_election(b)
        self.caption(f"So {b} also becomes candidate for term 2, votes for itself and asks the others", 5)
        self.request_votes(b, ["S5", "S3", "S2", "S1"])
        self.run(before=lambda e: e.kind == "rv" and e.dst in (a, b) and not e.lost)
        self.caption("A candidate has already voted for itself in term 2: it refuses the other one", 5)
        ev = self.run(after=self.votes_done, timeouts=True)
        assert ev is None or ev.kind != "timeout", "a timer expired before all votes were in"
        va, vb = sorted(raft.nodes[a].votes), sorted(raft.nodes[b].votes)
        assert len(va) == 2 and len(vb) == 2, f"no split: {va} {vb}"
        assert raft.nodes[a].role == raft.nodes[b].role == "candidate"
        self.caption("Each follower voted for the first request it got (first come, first voted)", 5)
        self.caption(f"{a} and {b} have 2 votes each. Neither has a majority of 3: nobody wins term 2", 5.5)
        self.caption("The candidates' election timers are still running, each with a new random timeout", 5)
        self.finish_caption()
        c = self.pass_until_timeout()
        assert c in (a, b), f"{c}'s timer expired first, not a candidate's"
        self.hide_stored()
        self.caption(f"{c}'s timer expires first. It starts a new election, for term 3", 4.5)
        self.start_election(c)
        self.request_votes(c, [n for n in NAMES if n != c])
        self.run(before=arrival("rv", dst=b if c == a else a))
        self.caption(f"The other candidate sees the higher term 3: it gives up its candidacy and votes for {c}", 6)
        self.run(after=lambda e: raft.nodes[c].role == "leader")
        assert raft.nodes[c].term == 3
        self.caption(f"{c} has a majority and is the leader of term 3. It sends heartbeats at once", 5)
        self.run()
        self.hide_stored()
        self.caption("Random timeouts make such collisions rare, and a collision is soon resolved", 5)
        self.finish()


# =====================================================================
# Scene 3: lost heartbeats make a follower start a new term; the leader steps down
# =====================================================================

class NewTermWithoutCrash(ElectionScene):
    """Heartbeats to S3 get lost; S3 times out and starts term 2; S1 sees the higher term and steps down."""
    msc_speed = 0.5
    seed = 1
    period = 4.0            # sim seconds between the leader's heartbeat rounds

    def script(self):
        self.build("Raft: a new term without a crash", leader="S1", term=1, timers=True, seed=self.seed)
        L, followers, raft = "S1", ["S2", "S3", "S4", "S5"], self.raft
        c = "S3"
        others = [n for n in NAMES if n != c]

        self.caption("S1 is the leader of term 1. Nobody crashes in this video", 4)
        self.highlight([self.node(L)])
        self.caption("But for a while the network drops S1's heartbeats to S3 (for example, an overloaded link)", 5.5)
        rounds = 0
        while True:
            self.broadcast(L, followers, lose=[c], timer=True)
            ev = self.run(timeouts=True, until=self.sim_time + self.period)
            rounds += 1
            if ev is not None:
                break
            if rounds == 1:
                self.caption(f"S2, S4 and S5 restart their timers with every heartbeat. {c}'s timer keeps running down", 5.5)
        assert ev.dst == c, f"timer of {ev.dst} expired, expected {c}"
        self.caption(f"{c}'s timer expires. {c} cannot tell a lost heartbeat from a crashed leader", 5)
        self.start_election(c)
        self.caption(f"It becomes candidate for term 2 and sends RequestVote to all, the leader S1 included", 5.5)
        self.request_votes(c, others)
        self.run(before=arrival("rv", L))
        self.caption("S1 sees a higher term. A leader with an older term steps down: S1 becomes a follower of term 2", 6)
        self.run(after=arrival("rv", L))
        assert raft.nodes[L].role == "follower" and raft.nodes[L].term == 2
        self.caption(f"In term 2 it has not voted yet: it votes for {c}, and so do the others", 5)
        self.run(after=lambda e: raft.nodes[c].role == "leader")
        self.caption(f"{c} is the leader of term 2 and sends heartbeats at once", 4)
        self.run()
        self.hide_stored()
        assert all(raft.nodes[n].term == 2 for n in NAMES)
        self.caption("A working leader was replaced only because heartbeats got lost. "
                     "Raft's Pre-Vote extension avoids such needless elections", 6.5)
        self.finish()
