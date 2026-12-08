"""Raft log replication videos for ch_13 (consensus), section "Log replication" and "Leader crash".

Scene plan: raft_scenes.org. Raft model and scene base: ../../templates/videos/raftscene.py
(shared with the leader election videos of ch_09); cluster, client, messages, MSC, captions:
../../templates/videos/dsscene.py.

Logs, commit indices and state-machine contents on screen are not drawn by hand. A small Raft
model (RaftCluster; receiver and commit rules as in Ongaro/Ousterhout, Fig. 2) computes
them. Every message is handled by its receiver when it arrives (raftscene.RaftScene); a scene
only starts requests and rounds and decides which message is slow or lost. Assertions check that
the model does what the captions claim, so a changed scene cannot silently show wrong logs.

Each scene exists twice: as is (cluster and logs fill the picture) and as ...MSC (the same
in the upper half, a message sequence chart with time running to the right in the lower half).

Render (480p while scenes change; -qh only for the final version):
    manim -ql raft.py LogReplication LogRepair LogReplicationMSC LogRepairMSC Partition PartitionMSC \
        RestrictedElection RestrictedElectionMSC \
        NoCommitPreviousTerm NoCommitPreviousTermMSC CommitCurrentTerm CommitCurrentTermMSC
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/raft/480p15
"""
from manim import *

from dataclasses import dataclass, field
from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent.parent.parent / "templates" / "videos"))
from raftscene import *


# =====================================================================
# Scene 1: normal operation
# =====================================================================

class LogReplication(RaftScene):
    """Client command, AppendEntries, majority, commit, commit index via heartbeat, retry."""

    def script(self):
        start = [Entry(1, "x←1"), Entry(2, "y←2")]
        self.build("Raft: log replication", {n: (start, 2, 2) for n in NAMES}, leader="S1")
        L, followers = "S1", ["S2", "S3", "S4", "S5"]
        logs = self.logs

        self.caption("Five servers. S1 is the leader of term 2, the others follow it", 4)
        self.highlight([self.node(L)])
        self.caption("All logs agree. Each entry: a command and the term in which the leader received it", 5)
        self.highlight([logs.cell_mob(n, 2) for n in NAMES])
        self.caption("Entries 1 and 2 are committed and applied to every server's state machine", 4.5)
        self.highlight(list(logs.fsm.values()))

        self.caption("A client sends the command x←3 to the leader", 3)
        self.client_sends(L, "x←3")
        self.run()
        assert len(self.raft.nodes[L].log) == 3
        self.caption("The leader appends it to its own log, not yet committed", 3.5)
        self.highlight([logs.cell_mob(L, 3)])

        self.caption("AppendEntries to all followers: new entry 3, its predecessor (index 2, term 2), the leader's commit index", 6)
        self.broadcast(L, followers, lose=["S5"], delay={"S4": 3.0})
        self.run(before=arrival("ae", "S2"))
        self.caption("S2 checks the predecessor: index 2 with term 2 is there. It appends entry 3 and acknowledges at once", 6)
        # S5's loss and S3's arrival are close; their order depends on the layout (in the
        # MSC a lost message stops half a line before its receiver): wait for both
        seen = set()
        def s3_and_s5(e):
            if e.kind == "ae" and e.dst in ("S3", "S5"):
                seen.add(e.dst)
            return seen == {"S3", "S5"}
        self.run(after=s3_and_s5)
        self.caption("The message to S5 is lost. The one to S4 is slow: it is still underway", 4.5)
        self.caption("S3 does the same as S2. The leader counts the acknowledgements as they come in", 4.5)
        self.run(after=lambda e: self.raft.nodes[L].commit >= 3)
        assert sorted(self.raft.stored_on(3)) == ["S1", "S2", "S3"], (self.raft.stored_on(3), self.sim_time)
        self.caption("With S3's acknowledgement, entry 3 is on S1, S2 and S3: a majority of the five servers", 5)
        self.caption("The leader commits entry 3 at once, applies it and answers the client. It does not wait for S4 or S5", 6)
        self.run(after=arrival("answer"))
        self.caption("The followers do not know yet that entry 3 is committed", 3.5)
        self.highlight([logs.cell_mob(f, 3) for f in ["S2", "S3"]])

        self.caption("Now the slow message reaches S4. S4 appends entry 3 and acknowledges it", 4.5)
        self.run()
        assert len(self.raft.nodes["S4"].log) == 3 and len(self.raft.nodes["S5"].log) == 2
        self.hide_stored()

        self.caption("S5 never acknowledged entry 3. Its next AppendEntries contains entry 3 again: the leader retries until it succeeds", 6.5)
        self.pass_time(1.2)
        self.caption("The leader's heartbeat timer expires: AppendEntries to every follower, all with commit index 3", 5.5)
        sent = self.broadcast(L, followers, timer=True)
        self.caption("Heartbeats are AppendEntries without entries. S5 is behind, so its message carries entry 3", 5.5)
        assert sent["S5"].payload.entries and not sent["S2"].payload.entries
        self.run(after=arrival("ae", "S2"))
        self.caption("Each follower commits entry 3 and applies it when its heartbeat arrives. Followers never answer the client", 6)
        self.run()
        assert all(self.raft.nodes[f].commit == 3 for f in followers)

        self.caption("Every server has applied x←3 at the same position: a replicated state machine", 5)
        self.highlight(list(logs.fsm.values()))
        self.finish()


# =====================================================================
# Scene 2: new leader repairs inconsistent follower logs
# =====================================================================

class LogRepair(RaftScene):
    """After a leader crash: consistency check, missing entries, conflicting entries."""

    def script(self):
        base = [Entry(1, "x←1"), Entry(1, "y←2"), Entry(2, "x←3")]
        old = base + [Entry(2, "y←8")]
        self.build("Raft: a new leader repairs the logs", {
            "S1": (old, 3, 2),
            "S2": (base, 3, 3),
            "S3": (base, 3, 3),
            "S4": (base[:2], 2, 3),
            "S5": (old, 3, 3),
        }, leader="S2", client={"full": (-1.85, 2.6), "split": (-2.3, 3.15)}, crashed=["S1"])
        L, logs = "S2", self.logs

        self.caption("S1 was leader of term 2. It sent y←8 (entry 4) only to S5, then crashed", 5)
        self.highlight([logs.cell_mob("S1", 4), logs.cell_mob("S5", 4)], color=HPIRED)
        self.caption("S2 won the election for term 3 with the votes of S3 and S4", 4)
        self.highlight([self.node(L)])
        self.caption("The logs disagree: S4 lacks entry 3, S5 has an extra entry 4 that was never committed", 5.5)
        self.highlight([logs.cell_mob("S5", 4)], color=HPIRED)
        gap = logs.check_box("S4", 3, False)
        self.play(Create(gap))
        self.wait(1)
        self.play(FadeOut(gap))

        self.caption("A client sends z←4 to the new leader, which appends it as entry 4 of term 3", 5)
        self.client_sends(L, "z←4")
        self.run()
        assert len(self.raft.nodes[L].log) == 4
        self.caption("S2 does not know the followers' logs. It assumes they match its own: predecessor is index 3, term 2", 6)
        self.broadcast(L, ["S1", "S3", "S4", "S5"])          # S1 is down: lost
        self.run(after=arrival("ae", "S1"))
        self.caption("S1 is down, that message is lost. The leader will keep retrying", 4)
        self.run(before=arrival("ae", "S3"))
        self.caption("S3 has index 3 with term 2: it appends entry 4 and acknowledges", 4.5)
        self.run(before=arrival("ae", "S4"))
        self.caption("S4 has no entry 3 at all. It rejects: a follower never accepts an entry with a gap in front of it", 6)
        self.run(before=arrival("ae", "S5"))
        self.caption("S5's entry 4 conflicts with the leader's (term 2 versus term 3): S5 deletes it and everything after it", 6)
        self.run(after=arrival("reject"))
        assert self.raft.nodes["S5"].log == self.raft.nodes[L].log
        self.caption("The reject reaches the leader. It steps back one entry and retries at once: predecessor index 2, entries 3 and 4", 6.5)
        self.finish_caption()
        self.run(after=lambda e: self.raft.nodes[L].commit >= 4)
        assert sorted(self.raft.stored_on(4)) == ["S2", "S3", "S5"]
        self.caption("Entry 4 is from the current term and on S2, S3 and S5, a majority: commit, apply, answer", 6)
        self.run()
        assert self.raft.nodes["S4"].log == self.raft.nodes[L].log
        self.caption("The retry has repaired S4's log", 3)
        self.hide_stored()
        self.pass_time(1.2)

        self.caption("The heartbeat timer expires: AppendEntries without entries carry commit index 4 to the others", 5.5)
        self.broadcast(L, ["S1", "S3", "S4", "S5"], timer=True)
        self.run()
        assert all(self.raft.nodes[f].commit == 4 for f in ["S3", "S4", "S5"])

        self.caption("y←8 is gone. That is safe: it was never committed, its client got no answer and will resend", 6)
        self.caption("The leader itself never changed its log. It only appends (Leader Only Appends)", 5)
        self.highlight([logs.cell_mob(L, i) for i in range(1, 5)])
        self.finish()


# =====================================================================
# Scene 3: network partition, old leader in the minority, healing
# =====================================================================

class Partition(RaftScene):
    """Leader in the minority partition cannot commit; majority elects a new leader; healing."""

    def script(self):
        start = [Entry(1, "x←1"), Entry(2, "y←2")]
        self.build("Raft: network partition", {n: (start, 2, 2) for n in NAMES}, leader="S1")
        L, N, raft = "S1", "S3", self.raft

        self.caption("S1 is the leader of term 2. All logs agree", 3.5)
        self.highlight([self.node(L)])
        self.caption("Now the network splits: S1 and S2 on one side, S3, S4 and S5 on the other", 5)
        self.split(["S1", "S2"], ["S3", "S4", "S5"])
        self.caption("Messages across the partition get lost. The client can still reach every server", 5)

        self.caption("A client sends x←3 to the leader S1", 3)
        self.client_sends(L, "x←3")
        self.run()
        self.caption("S1 does not know about the partition. It appends entry 3 and replicates it as usual", 5.5)
        self.broadcast(L, ["S2", "S3", "S4", "S5"])
        self.run(after=arrival("ack", src="S2"))
        assert raft.nodes[L].commit == 2 and raft.stored_on(3) == ["S1", "S2"]
        self.caption("Only S2 acknowledges: entry 3 is on 2 of 5 servers, no majority. S1 cannot commit it", 6)
        self.run()
        self.caption("The client gets no answer and waits", 3)
        self.finish_caption()
        self.hide_stored()

        self.caption(f"On the other side, S3, S4 and S5 get no heartbeats any more", 4.5)
        self.caption(f"{N}'s election timer expires first: it becomes candidate for term 3", 4.5)
        self.start_election(N)
        self.request_votes(N, ["S1", "S2", "S4", "S5"])
        self.run(after=lambda e: raft.nodes[N].role == "leader")
        assert sorted(raft.nodes[N].votes) == ["S3", "S4", "S5"]
        self.caption(f"S4 and S5 vote for {N}: 3 of 5 votes, a majority. {N} is the leader of term 3", 5.5)
        self.run()
        self.hide_stored()
        self.caption("Now there are two leaders, of different terms. Only one of them can reach a majority", 5.5)

        self.caption(f"The client gives up on S1 and sends x←3 again, now to {N}", 4.5)
        self.client_sends(N, "x←3")
        self.run()
        self.broadcast(N, ["S1", "S2", "S4", "S5"])
        self.run(after=lambda e: raft.nodes[N].commit >= 3)
        self.caption(f"With S4 and S5, entry 3 of term 3 is on a majority: {N} commits it and answers the client", 6)
        self.run()
        self.hide_stored()
        assert raft.nodes[L].role == "leader" and raft.nodes[L].commit == 2

        self.caption("The partition heals", 2.5)
        self.heal()
        self.pass_time(1.0)
        self.caption(f"{N}'s next heartbeat reaches S1 and S2 as well. It carries term 3", 4.5)
        self.broadcast(N, ["S1", "S2", "S4", "S5"], timer=True)
        self.run(before=arrival("ae", L))
        self.caption("S1 sees the higher term and steps down. Its entry 3 of term 2 conflicts with the leader's and is replaced", 6.5)
        self.run()
        assert raft.nodes[L].role == "follower" and raft.nodes[L].term == 3
        assert all(raft.nodes[n].log == raft.nodes[N].log and raft.nodes[n].commit == 3 for n in NAMES)
        self.caption("Nothing committed is lost: S1 never committed its entry 3, and the client had sent x←3 again", 6)
        self.caption("No split brain: committing needs a majority, and at most one side of a partition has one", 5.5)
        self.finish()


# =====================================================================
# Scene 4: restricted election, a server without a committed entry cannot win
# =====================================================================

class RestrictedElection(RaftScene):
    """Voters refuse candidates whose log is less up to date; committed entries survive."""

    def script(self):
        start = [Entry(1, "x←1"), Entry(2, "y←2")]
        full = start + [Entry(2, "x←3")]
        self.build("Raft: restricted leader election", {
            "S1": (full, 3, 2), "S2": (full, 3, 2), "S3": (full, 3, 2),
            "S4": (start, 2, 2), "S5": (start, 2, 2),
        }, leader="S1")
        raft, logs = self.raft, self.logs

        self.caption("S1 is the leader of term 2. Entry 3 is on S1, S2 and S3, a majority: it is committed", 6)
        self.highlight([logs.cell_mob(n, 3) for n in ["S1", "S2", "S3"]])
        self.caption("S4 and S5 have not received entry 3 yet", 3.5)
        gaps = [logs.check_box(n, 3, False) for n in ["S4", "S5"]]
        self.play(*[Create(g) for g in gaps])
        self.wait(1)
        self.play(*[FadeOut(g) for g in gaps])
        self.caption("Now S1 crashes", 2.5)
        self.crash("S1")

        self.caption("S4's election timer expires first: it becomes candidate for term 3", 4.5)
        self.start_election("S4")
        self.caption("RequestVote carries the index and term of the candidate's last entry: index 2, term 2", 5.5)
        self.request_votes("S4", ["S1", "S2", "S3", "S5"])
        self.run(before=arrival("rv", "S2"))
        self.caption("A server votes only for a candidate whose log is at least as up to date as its own", 5.5)
        self.caption("Compare the last entries: the higher term wins; with equal terms, the longer log", 5.5)
        self.run(after=arrival("rv", "S2"))
        assert raft.nodes["S2"].voted_for is None and raft.nodes["S2"].term == 3
        self.caption("S2's log is longer: it refuses its vote. It does adopt the higher term 3", 5)
        self.run(after=arrival("rv", "S3"))
        self.caption("S3 refuses for the same reason", 3)
        self.run(after=arrival("rv", "S5"))
        self.caption("S5's log is exactly as up to date as S4's: S5 votes for S4", 4.5)
        self.run()
        assert raft.nodes["S4"].role == "candidate" and sorted(raft.nodes["S4"].votes) == ["S4", "S5"]
        self.caption("S4 gets only 2 of 5 votes and cannot become leader", 4)
        self.caption("The servers that store the committed entry 3 form a majority. Without them, no majority", 6)
        self.finish_caption()
        self.hide_stored()

        self.caption("S2's election timer expires next: it becomes candidate for term 4", 4.5)
        self.start_election("S2")
        self.request_votes("S2", ["S1", "S3", "S4", "S5"])
        self.caption("S2's log is at least as up to date as everyone else's: S3, S4 and S5 vote for it", 5.5)
        self.run(after=lambda e: raft.nodes["S2"].role == "leader")
        self.caption("With 3 of 5 votes, S2 is the leader of term 4", 3.5)
        self.hide_stored()
        self.run(after=arrival("reject"))
        self.caption("Its first heartbeats repair the logs of S4 and S5: they reject, the leader steps back and sends entry 3", 6.5)
        self.run()
        assert all(raft.nodes[n].log == full and raft.nodes[n].commit == 3 for n in ["S2", "S3", "S4", "S5"])
        self.hide_stored()
        self.caption("The committed entry 3 has survived the leader change", 4)
        self.highlight([logs.cell_mob(n, 3) for n in ["S2", "S3", "S4", "S5"]])
        self.caption("Committing needs a majority, electing needs a majority. The two overlap in at least one server", 6)
        self.caption("That server refuses every candidate that lacks the entry. So every new leader has all committed entries", 6.5)
        self.finish()


# =====================================================================
# Scenes 5 and 6: entries of earlier terms (Fig. 8 of the Raft paper)
# =====================================================================

class NoCommitPreviousTerm(RaftScene):
    """Fig. 8: an entry of an earlier term on a majority can still be overwritten (branch
    "overwrite"); once an entry of the current term is committed, it cannot (branch "safe")."""
    branch = "overwrite"

    def script(self):
        one = [Entry(1, "x←1")]
        two = one + [Entry(2, "y←2")]
        self.build("Raft: committing entries of earlier terms", {
            "S1": (two, 1, 2), "S2": (two, 1, 2),
            "S3": (one, 1, 2), "S4": (one, 1, 2), "S5": (one, 1, 2),
        }, leader="S1")
        raft, logs = self.raft, self.logs
        others = lambda n: [m for m in NAMES if m != n]

        # (a), (b): S1 crashes, S5 leads term 3 and takes an entry it cannot replicate
        self.caption("All five servers are in term 2: S1 won the election, its heartbeats reached everyone", 5)
        self.caption("S1 is the leader of term 2. It has sent entry 2 (y←2) to S2 only", 4.5)
        self.highlight([logs.cell_mob(n, 2) for n in ["S1", "S2"]])
        self.caption("Then S1 crashes", 2.5)
        self.crash("S1")
        self.caption("S5 becomes candidate for term 3. S3 and S4 vote for it. S2 does not: its log is more up to date", 6)
        self.start_election("S5")
        self.request_votes("S5", others("S5"))
        self.run(after=lambda e: raft.nodes["S5"].role == "leader")
        self.hide_stored()
        self.run()
        assert sorted(raft.nodes["S5"].votes) == ["S3", "S4", "S5"]
        self.hide_stored()
        self.caption("S1 restarts with the log it had. S5's next heartbeat tells it the current term, 3", 5.5)
        self.recover("S1")
        self.pass_time(0.5)
        self.broadcast("S5", others("S5"), timer=True)
        self.run()
        assert raft.nodes["S1"].term == 3 and raft.nodes["S1"].log == two
        self.caption("A client sends y←9 to S5. S5 appends it as entry 2 of term 3", 4.5)
        self.client_sends("S5", "y←9")
        self.run()
        self.caption("S5 crashes before it can send entry 2 to anyone", 3.5)
        self.crash("S5")
        self.hide_stored()

        # (c): S1 leads term 4 and brings its entry of term 2 to a majority
        self.caption("S1 becomes candidate for term 4. Its log is at least as up to date as those of S2, S3 and S4", 6)
        self.start_election("S1")
        self.request_votes("S1", others("S1"))
        self.run(after=lambda e: raft.nodes["S1"].role == "leader")
        self.caption("They vote for it. S1 is the leader of term 4. Its heartbeats bring entry 2 of term 2 to S3 and S4", 6.5)
        self.hide_stored()
        self.run()
        self.hide_stored()
        on = sorted(raft.stored_on(2))
        assert on == ["S1", "S2", "S3", "S4"] and raft.nodes["S1"].commit == 1
        self.play(*self.count_anims(f"entry 2 (term 2) on {' '.join(on)}: {len(on)} of {len(NAMES)}", False))
        self.caption("Entry 2 is on a majority now. Still, S1 does not commit it: it is an entry of an earlier term", 6)
        self.caption("A client sends z←4 to S1: entry 3, of the current term 4", 4)
        self.client_sends("S1", "z←4")
        self.run()
        self.hide_stored()

        if self.branch == "overwrite":
            self.overwrite()
        else:
            self.safe()
        self.finish()

    def s5_runs_again(self):
        """S1 crashes, S5 restarts in term 3; its first election (term 4) fails"""
        raft = self.raft
        self.crash("S1")
        self.caption("S5 restarts. The last entry in its log: index 2, term 3", 4)
        self.recover("S5")
        self.highlight([self.logs.cell_mob("S5", 2)])
        self.caption("S5's first election, for term 4, fails: S2, S3 and S4 have already voted in term 4", 5.5)
        self.start_election("S5")
        self.request_votes("S5", ["S1", "S2", "S3", "S4"])
        self.run()
        assert raft.nodes["S5"].role == "candidate" and raft.nodes["S5"].votes == {"S5"}
        self.caption("Its timer expires again: candidate for term 5", 3.5)
        self.start_election("S5")
        self.request_votes("S5", ["S1", "S2", "S3", "S4"])

    def overwrite(self):
        raft = self.raft
        self.caption("Suppose S1 crashes now, before it sends entry 3 to anyone", 4)
        self.s5_runs_again()
        self.run(before=arrival("rv", "S2"))
        self.caption("Term 3 of S5's last entry beats term 2 of the others' last entries: S2, S3 and S4 vote for S5", 6.5)
        self.run(after=lambda e: raft.nodes["S5"].role == "leader")
        self.hide_stored()
        self.caption("S5 is the leader of term 5. Its heartbeats find entry 2 of term 2 where its own entry 2 has term 3", 6.5)
        self.run(after=arrival("reject"))
        self.caption("The followers delete entry 2 of term 2 and take S5's entry 2 of term 3 instead", 5.5)
        self.run()
        assert all(raft.nodes[n].log == raft.nodes["S5"].log for n in ["S2", "S3", "S4"])
        assert raft.nodes["S2"].log[1].term == 3
        self.hide_stored()
        self.caption("Entry 2 of term 2 was on a majority, and still it is gone", 4.5)
        self.caption("Had S1 committed it in term 4, a committed entry would have been lost", 5)
        self.caption("Hence: a leader commits by counting copies only for entries of its own term", 5.5)

    def safe(self):
        raft = self.raft
        self.caption("This time, S1 sends entry 3 to the others before it crashes", 4)
        self.broadcast("S1", ["S2", "S3", "S4", "S5"], lose=["S4"])
        self.watch = 3
        self.run(after=lambda e: raft.nodes["S1"].commit >= 3)
        self.caption("Entry 3 of term 4 is on S1, S2 and S3, a majority. S1 commits it, and with it all entries before it", 6.5)
        self.run()
        assert raft.nodes["S1"].commit == 3
        self.hide_stored()
        self.caption("Now S1 crashes", 2.5)
        self.s5_runs_again()
        self.run(before=arrival("rv", "S2"))
        self.caption("S2 and S3 refuse: their last entry has term 4, S5's only term 3. Only S4 votes for S5", 6)
        self.run()
        assert raft.nodes["S5"].role == "candidate" and sorted(raft.nodes["S5"].votes) == ["S4", "S5"]
        self.caption("2 of 5 votes: S5 cannot become leader, now or later", 4)
        self.hide_stored()
        self.caption("Every future leader has entries 2 and 3. Committing entry 3 has made entry 2 safe as well", 6)
        self.highlight([self.logs.cell_mob(n, i) for n in ["S1", "S2", "S3"] for i in (2, 3)])


class CommitCurrentTerm(NoCommitPreviousTerm):
    branch = "safe"


# =====================================================================
# Variants with a message sequence chart in the lower half
# =====================================================================

class LogReplicationMSC(LogReplication):
    layout = "split"


class LogRepairMSC(LogRepair):
    layout = "split"


class PartitionMSC(Partition):
    layout = "split"
    msc_speed = 0.46


class RestrictedElectionMSC(RestrictedElection):
    layout = "split"
    msc_speed = 0.78


class NoCommitPreviousTermMSC(NoCommitPreviousTerm):
    layout = "split"
    msc_speed = 0.28


class CommitCurrentTermMSC(CommitCurrentTerm):
    layout = "split"
    msc_speed = 0.29
