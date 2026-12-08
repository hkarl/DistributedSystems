"""Kubernetes videos for ch_80: the reconciliation loop (K1) and requests/limits (K2).

Scene plan: k8s_scenes.org. Builds on the box participants of
../../ch_04_improving_CS/videos/lb.py and on ../../templates/videos/dsscene.py
(messages as events in sim time, MSC, captions).

Render (480p while scenes change; -qh only for the final version):
    manim -ql k8s.py Reconciliation ReconciliationMSC RequestsLimits
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/k8s/480p15
"""
from manim import *

from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent.parent.parent / "ch_04_improving_CS" / "videos"))
sys.path.append(str(Path(__file__).parent.parent.parent / "templates" / "videos"))
from lb import BoxScene, RoundMSC, BinsScene, REQ, RESP, CTRL
from dsscene import *

WATCH = GREY_B          # watch notifications from the API server (dashed in the MSC)
POD = HPITEAL


# =====================================================================
# Scene K1: the reconciliation loop
# =====================================================================

class ObjList:
    """What the API server stores: one row per object, in columns"""

    def __init__(self, scene, x0, top, cols, step, size):
        self.scene, self.x0, self.top, self.cols, self.step, self.size = scene, x0, top, cols, step, size
        self.header = scene.label("objects in the API server (stored in etcd)", size - 1, color=GREY_B)
        self.header.move_to([x0, top, 0], aligned_edge=LEFT)
        self.rows, self.order = {}, []

    def _y(self, k):
        return self.top - 0.3 * self.size / 14 - k * self.step

    def _row(self, k, cells, color):
        g = VGroup()
        for c, dx in zip(cells, self.cols):
            if c:
                g.add(self.scene.label(c, self.size, color=color).move_to([self.x0 + dx, self._y(k), 0], aligned_edge=LEFT))
        return g

    def set(self, key, cells, color=WHITE):
        """Animations: new row at the end, or the row changed"""
        if key in self.rows:
            new = self._row(self.order.index(key), cells, color)
            return [Transform(self.rows[key], new)]
        self.order.append(key)
        self.rows[key] = self._row(len(self.order) - 1, cells, color)
        return [FadeIn(self.rows[key], shift=DOWN * 0.08)]

    def remove(self, key):
        """Animations: the row goes, the rows below move up"""
        k = self.order.index(key)
        row = self.rows.pop(key)
        self.order.remove(key)
        return [FadeOut(row)] + [self.rows[kk].animate.shift(UP * self.step) for kk in self.order[k:]]


class Reconciliation(BoxScene):
    """kubectl apply, a deleted pod, scaling down, a failed node: always the same loop.
    All arrows start or end at the API server."""
    split = False
    msg_time = 1.4
    msg_size = 15
    box_size = 19
    addr_size = 13
    msc_speed = 1.5

    # ---- helpers
    def flash(self, name, text, color=HPIYELLOW, direction=RIGHT, hold=1.2):
        t = self.label(text, 16 if not self.split else 14, color=color).next_to(self.nodes[name], direction, 0.15)
        self.play(FadeIn(t, scale=1.3), run_time=0.4)
        self.wait(hold)
        self.play(FadeOut(t), run_time=0.3)

    def watch_msg(self, text):
        m = self.packet([text], WATCH)
        m.msc_dashed = True
        return m

    def watch(self, dst, text, after=0.0):
        return self.post(self.watch_msg(text), "API", dst, kind="watch", after=after)

    def whop(self, dst, text):
        fl = self.watch(dst, text)
        self.run(after=lambda e: e.flight is fl)
        return fl

    def store(self, *changes):
        """changes: (key, cells, color) to set, or (key, None) to remove; a mark on the API line"""
        anims = []
        for ch in changes:
            if ch[1] is None:
                anims += self.objs.remove(ch[0])
            else:
                anims += self.objs.set(ch[0], ch[1], ch[2] if len(ch) > 2 else WHITE)
        if self.msc:
            anims.append(self.msc_mark("API", "commit", WHITE))
        self.play(*anims, run_time=0.6)

    def pod_row(self, p, node=None, status="Pending", color=WHITE):
        return (p, [f"Pod {p}", f"on {node}" if node else "no node", status], color)

    def start_pod(self, p, node):
        free = [i for i in range(2) if (node, i) not in self.slot_used.values()]
        i = free[0]
        self.slot_used[p] = (node, i)
        r = self.slots[node][i]
        mob = VGroup(r.copy().set_fill(POD, opacity=0.85).set_stroke(POD, width=2),
                     self.label(p, 13 if not self.split else 11, color=WHITE).move_to(r))
        self.pod_mobs[p] = mob
        return FadeIn(mob, scale=1.2)

    def stop_pod(self, p):
        self.slot_used.pop(p)
        return FadeOut(self.pod_mobs.pop(p), scale=0.6)

    def msc_mark(self, name, kind, color):
        """MSC marker that the next round's clear() removes"""
        a = self.msc.mark(name, kind, color)
        self.msc.extra.append(a.mobject)
        return a

    def clock(self, text):
        new = self.label(text, 18 if not self.split else 15, color=HPIYELLOW).move_to(self.clock_pos)
        if getattr(self, "clock_mob", None) is None:
            self.clock_mob = new
            self.play(FadeIn(new), run_time=0.4)
        else:
            self.play(Transform(self.clock_mob, new), run_time=0.4)

    def new_round(self, title):
        anims = self.msc.clear() if self.msc else []
        if self.msc:            # a crashed node's line is dashed from the left in the new round
            for n, segs in self.msc.down.items():
                if segs and segs[-1][1] is None:
                    self.msc.down[n] = [[self.msc.left, None]]
                    anims += self.msc._replace_line(n)
        head = self.label(title, 17 if not self.split else 15, color=HPIYELLOW).next_to(self.title_mob, RIGHT, 0.5)
        if getattr(self, "round_head", None) is None:
            self.round_head = head
            anims.append(FadeIn(head))
        else:
            anims.append(Transform(self.round_head, head))
        self.play(*anims)

    def leases(self, names):
        for k, n in enumerate(names):
            self.post(self.packet(["lease"], RESP), n, "API", kind="lease", delay=0.6, after=0.2 * k)
        self.run()

    def layout(self):
        if self.split:
            pos = dict(kubectl=(-6.1, 2.8), Ctrl=(-6.1, 1.85), Sched=(-6.1, 0.9), API=(-3.3, 1.85),
                       N1=(0.4, 2.8), N2=(0.4, 1.85), N3=(0.4, 0.9))
            self.slot_x, slot_w, slot_h = (1.55, 2.4), 0.75, 0.36
            self.objs = ObjList(self, 3.55, 3.3, (0, 1.1, 2.15), 0.25, 12)
            self.clock_pos = np.array([6.2, 3.65, 0])
        else:
            pos = dict(kubectl=(-6.0, 2.1), Ctrl=(-6.0, 0.3), Sched=(-6.0, -1.5), API=(-2.6, 0.3),
                       N1=(3.3, 1.3), N2=(3.3, -0.2), N3=(3.3, -1.7))
            self.slot_x, slot_w, slot_h = (4.75, 5.7), 0.85, 0.46
            self.objs = ObjList(self, -1.3, 3.1, (0, 1.3, 2.5), 0.27, 14)
            self.clock_pos = np.array([5.6, 3.45, 0])
        labels = dict(kubectl=("kubectl", "user"), Ctrl=("Controllers", "controller manager"),
                      Sched=("Scheduler", ""), API=("API server", "+ etcd"))
        for k in (1, 2, 3):
            labels[f"N{k}"] = (f"Node {k}", "kubelet")
        for n, (l, a) in labels.items():
            self.add(self.box(n, a, pos[n], label=l))
        self.slots = {}
        for k in (1, 2, 3):
            y = pos[f"N{k}"][1]
            self.slots[f"N{k}"] = [RoundedRectangle(corner_radius=0.06, width=slot_w, height=slot_h, stroke_color=GREY_D,
                                                    stroke_width=1.5).move_to([x, y, 0]) for x in self.slot_x]
            self.add(*self.slots[f"N{k}"])
        self.add(self.objs.header)
        self.slot_used, self.pod_mobs = {}, {}
        if self.split:
            self.msc = RoundMSC(self, ["kubectl", "Ctrl", "Sched", "API", "N1", "N2", "N3"], top=-0.2, step=0.36,
                                left=-6.2, right=6.9, speed=self.msc_speed, label_size=13)
            self.add(self.msc.mobject, self.label("time →", 13, color=GREY_B).next_to([6.9, -0.2, 0], UP + LEFT, 0.12))

    # ---- the story
    def script(self):
        self.setup_boxes()
        self.title_mob = self.title("Kubernetes: the reconciliation loop", 22 if not self.split else 19)
        self.layout()
        bind = {"web-a": "N1", "web-b": "N2", "web-c": "N3"}
        name = lambda n: f"Node {n[1]}"

        self.caption("Kubernetes components never call each other. They read and write objects in the API server", 6)
        self.caption("The API server stores them in etcd: the desired state, and the state the nodes report", 5.5)

        # ---- 1: apply
        self.new_round("1: kubectl apply")
        self.caption("A stateless web app with 3 replicas (the slides' itemstore keeps 1, because of SQLite)", 6)
        self.caption("kubectl sends the desired state. The API server stores it", 4)
        self.hop("kubectl", "API", ["apply: Deployment web", "replicas: 3"], REQ)
        self.store(("deploy", ["Deployment web: replicas 3"]))
        self.caption("The controllers watch for changes. The API server tells them: a new Deployment", 5)
        self.whop("Ctrl", "new: Deployment web")
        self.caption("The controller compares: 3 pods wanted, 0 exist. It creates three Pod objects, nothing more", 6)
        self.flash("Ctrl", "want 3, have 0")
        self.hop("Ctrl", "API", ["create Pods", "web-a, web-b, web-c"], CTRL)
        self.store(*[self.pod_row(p) for p in bind])
        self.caption("(Really two controllers, folded into one box: Deployment, then ReplicaSet, then Pods)", 5)
        self.caption("The scheduler watches for pods without a node. It picks a node for each and writes that down", 6)
        self.whop("Sched", "new: 3 pods, no node")
        self.flash("Sched", "pick nodes")
        self.hop("Sched", "API", ["bind web-a → Node 1", "web-b → 2, web-c → 3"], CTRL)
        self.store(*[self.pod_row(p, name(n)) for p, n in bind.items()])
        self.caption("Each kubelet watches for pods bound to its node, and starts their containers", 5.5)
        for k, (p, n) in enumerate(bind.items()):
            self.watch(n, f"{p} is yours", after=0.15 * k)
        self.run()
        self.play(*[self.start_pod(p, n) for p, n in bind.items()], *[self.msc_mark(n, "commit", POD) for n in bind.values()] if self.msc else [])
        self.caption("The kubelets report what they observe: Running", 3.5)
        for k, (p, n) in enumerate(bind.items()):
            self.post(self.packet([f"{p}: Running"], RESP), n, "API", after=0.15 * k)
        self.run()
        self.store(*[self.pod_row(p, name(n), "Running", POD) for p, n in bind.items()])
        self.caption("Every arrow starts or ends at the API server. Nobody gives orders: everybody reacts to objects", 6.5)
        self.finish_caption()

        # ---- 2: a pod is deleted
        self.new_round("2: a pod is deleted")
        self.caption("Somebody deletes the pod web-a by hand", 3.5)
        self.hop("kubectl", "API", ["delete Pod web-a"], REQ)
        self.store(self.pod_row("web-a", "Node 1", "Terminating", GREY_B))
        self.caption("The kubelet of node 1 stops the container. The controller learns: one pod fewer", 5.5)
        self.watch("N1", "web-a deleted")
        self.watch("Ctrl", "web-a deleted", after=0.15)
        self.run()
        self.play(self.stop_pod("web-a"), *self.objs.remove("web-a"))
        self.flash("Ctrl", "want 3, have 2")
        self.hop("Ctrl", "API", ["create Pod web-d"], CTRL)
        self.store(self.pod_row("web-d"))
        self.whop("Sched", "new: web-d, no node")
        self.caption("Node 1 has no pod now: the scheduler picks it", 4)
        self.hop("Sched", "API", ["bind web-d → Node 1"], CTRL)
        self.store(self.pod_row("web-d", "Node 1"))
        self.whop("N1", "web-d is yours")
        self.play(self.start_pod("web-d", "N1"), *[self.msc_mark("N1", "commit", POD)] if self.msc else [])
        self.hop("N1", "API", ["web-d: Running"], RESP)
        self.store(self.pod_row("web-d", "Node 1", "Running", POD))
        self.caption("Deleting a pod does not reduce the count: the Deployment still says 3", 5)
        self.finish_caption()

        # ---- 3: scale down
        self.new_round("3: scale to 2 replicas")
        self.caption("For fewer pods, change the desired state: replicas 2", 4)
        self.hop("kubectl", "API", ["scale Deployment web", "replicas: 2"], REQ)
        self.store(("deploy", ["Deployment web: replicas 2"]))
        self.whop("Ctrl", "changed: Deployment web")
        self.caption("Same loop, other direction: the controller deletes a pod, the youngest one", 5)
        self.flash("Ctrl", "want 2, have 3")
        self.hop("Ctrl", "API", ["delete Pod web-d"], CTRL)
        self.store(self.pod_row("web-d", "Node 1", "Terminating", GREY_B))
        self.whop("N1", "web-d deleted")
        self.play(self.stop_pod("web-d"), *self.objs.remove("web-d"))
        self.finish_caption()

        # ---- 4: a node fails
        self.new_round("4: a node fails")
        self.caption("Every kubelet renews its lease in the API server every 10 s: I am alive", 5.5)
        self.clock("t = 0 s")
        self.leases(["N1", "N2", "N3"])
        self.clock("t = 10 s")
        self.leases(["N1", "N2", "N3"])
        self.finish_caption()
        self.caption("Node 2 crashes, with the pod web-b on it", 3.5)
        self.clock("t = 15 s")
        self.crash_box("N2")
        self.play(self.pod_mobs["web-b"].animate.set_opacity(0.35))
        self.finish_caption()
        self.caption("Node 2's lease is no longer renewed", 3.5)
        for t in (20, 30):
            self.clock(f"t = {t} s")
            self.leases(["N1", "N3"])
        self.finish_caption()
        self.caption("After a grace period (under a minute), the node controller marks node 2 NotReady", 5.5)
        self.clock("t ≈ 1 min")
        self.hop("Ctrl", "API", ["Node 2: NotReady", "taint: unreachable"], CTRL)
        self.store(("node2", ["Node 2", "", "NotReady"], HPIRED))
        self.play(Transform(self.addr["N2"], self.label("NotReady", self.addr_size, color=HPIRED)
                            .next_to(self.nodes["N2"], DOWN, 0.06)))
        self.caption("Its pods get a grace period too: 5 minutes by default, in case the node comes back", 6)
        self.finish_caption()

        # ---- 5: a new pod
        self.new_round("5: a new pod for the lost one")
        self.clock("t ≈ 6 min")
        self.caption("Then the controller deletes web-b. Node 2 cannot confirm: web-b stays Terminating", 6)
        self.hop("Ctrl", "API", ["delete Pod web-b"], CTRL)
        self.store(self.pod_row("web-b", "Node 2", "Terminating", GREY_B))
        self.whop("Ctrl", "web-b terminating")
        self.caption("Terminating pods do not count: 2 wanted, 1 active. A new pod", 4.5)
        self.flash("Ctrl", "want 2, have 1")
        self.hop("Ctrl", "API", ["create Pod web-e"], CTRL)
        self.store(self.pod_row("web-e"))
        self.whop("Sched", "new: web-e, no node")
        self.caption("Node 2 is tainted, node 3 has a pod already: the scheduler picks node 1", 5)
        self.hop("Sched", "API", ["bind web-e → Node 1"], CTRL)
        self.store(self.pod_row("web-e", "Node 1"))
        self.whop("N1", "web-e is yours")
        self.play(self.start_pod("web-e", "N1"), *[self.msc_mark("N1", "commit", POD)] if self.msc else [])
        self.hop("N1", "API", ["web-e: Running"], RESP)
        self.store(self.pod_row("web-e", "Node 1", "Running", POD))
        self.caption("The pod did not move. A new pod was made, from the description in etcd", 5)
        self.caption("Every time the same loop: compare desired and observed state, act on the difference", 5.5)
        self.caption("It converges eventually, but nobody guarantees how soon", 4.5)
        self.finish_caption()
        self.wait(1.5)


class ReconciliationMSC(Reconciliation):
    split = True
    msg_time = 1.0
    box_size = 15
    addr_size = 11
    msg_size = 12


# =====================================================================
# Scene K2: requests and limits
# =====================================================================

NODE_CPU, NODE_MEM = 2000, 4096         # allocatable per node: millicores, MiB
# name, CPU request, memory request, colour, CPU in use, memory in use (phase 1)
PODS = [("db", 1000, 2048, HPIBLUE, 350, 1400), ("itemstore", 100, 128, HPIYELLOW, 40, 100),
        ("web-1", 500, 512, POD, 120, 260), ("web-2", 500, 512, POD, 150, 300),
        ("cache", 250, 1536, HPIORANGE, 60, 900), ("web-3", 500, 512, POD, 100, 250)]
BIG = ("batch", 1300, 1024, HPIRED, 0, 0)


def place(pods, n=3):
    """Filter by unreserved capacity, score least allocated (mean free share after placing);
    ties go to the lowest node. Returns [(node or None, fitting nodes)] and the reserved amounts."""
    used = [[0, 0] for _ in range(n)]
    out = []
    for _, c, m, *_ in pods:
        fit = [i for i in range(n) if used[i][0] + c <= NODE_CPU and used[i][1] + m <= NODE_MEM]
        if not fit:
            out.append((None, fit))
            continue
        score = lambda i: ((NODE_CPU - used[i][0] - c) / NODE_CPU + (NODE_MEM - used[i][1] - m) / NODE_MEM) / 2
        best = max(fit, key=lambda i: (score(i), -i))
        used[best][0] += c
        used[best][1] += m
        out.append((best, fit))
    return out, used


class RequestsLimits(BinsScene):
    """Placement by requests (a pod stays Pending on idle nodes); at run time CPU is throttled
    at the limit, memory beyond the limit is OOMKilled; under memory pressure the kubelet evicts
    the pod furthest above its request."""
    H = 3.9             # bar height for a node's full capacity
    base = -2.25
    bar_w = 0.85

    # ---------------- phase 1: placement ----------------
    def node_view(self, k, cx):
        frame = RoundedRectangle(corner_radius=0.1, width=2.5, height=self.H + 1.15, color=GREY_B, stroke_width=2)
        frame.move_to([cx, self.base + self.H / 2 + 0.15, 0])
        title = self.label(f"Node {k + 1}", 18, color=WHITE).next_to(frame, UP, 0.1)
        xs = (cx - 0.6, cx + 0.6)
        bars = VGroup(*[Rectangle(width=self.bar_w, height=self.H, stroke_color=GREY_D, stroke_width=1.5)
                        .move_to([x, self.base + self.H / 2, 0]) for x in xs])
        names = VGroup(self.label("CPU", 13, color=GREY_B).next_to(bars[0], DOWN, 0.08),
                       self.label("memory", 13, color=GREY_B).next_to(bars[1], DOWN, 0.08))
        caps = VGroup(self.label("2000m", 11, color=GREY_C).next_to(bars[0], UP, 0.05),
                      self.label("4096Mi", 11, color=GREY_C).next_to(bars[1], UP, 0.05))
        return dict(frame=frame, title=title, xs=xs, bars=bars, used=[0, 0], free=None, cx=cx,
                    all=VGroup(frame, title, bars, names, caps))

    def free_label(self, nd):
        c, m = NODE_CPU - nd["used"][0], NODE_MEM - nd["used"][1]
        return self.label(f"free: {c}m, {m}Mi", 13, color=WHITE).next_to(nd["frame"], UP, 0.42)

    def blocks(self, nd, pod):
        """Request outline plus usage fill in the CPU and the memory bar, on top of what is reserved"""
        name, c, m, color, uc, um = pod
        g = VGroup()
        for j, (req, use, cap) in enumerate(((c, uc, NODE_CPU), (m, um, NODE_MEM))):
            unit = self.H / cap
            y0 = self.base + nd["used"][j] * unit
            h = req * unit
            outline = Rectangle(width=self.bar_w, height=h, stroke_color=color, stroke_width=2.5,
                                fill_color=color, fill_opacity=0.12).move_to([nd["xs"][j], y0 + h / 2, 0])
            hu = max(use * unit, 0.001)
            fill = Rectangle(width=self.bar_w - 0.08, height=hu, stroke_width=0, fill_color=color,
                             fill_opacity=0.75).move_to([nd["xs"][j], y0 + hu / 2 + 0.02, 0])
            parts = VGroup(outline, fill)
            if h >= 0.3:
                parts.add(self.label(name, 11, color=WHITE).move_to(outline))
            g.add(parts)
        return g

    def card(self, pod, k):
        name, c, m, color, *_ = pod
        box = RoundedRectangle(corner_radius=0.06, width=2.9, height=0.42, stroke_color=color, stroke_width=2.5,
                               fill_color=HPIBLACK, fill_opacity=1)
        box.move_to([-5.35, 2.35 - 0.56 * k, 0])
        t = VGroup(self.label(name, 15, color=WHITE), self.label(f"{c}m, {m}Mi", 14, color=GREY_B))
        t[0].move_to(box.get_left() + RIGHT * 0.15, aligned_edge=LEFT)
        t[1].move_to(box.get_right() + LEFT * 0.15, aligned_edge=RIGHT)
        return VGroup(box, t)

    def schedule(self, pod, card, node, fit, fast=False):
        marks = [SurroundingRectangle(nd["frame"], buff=0.02, corner_radius=0.1,
                                      color=HPIGREEN if i in fit else HPIRED, stroke_width=4)
                 for i, nd in enumerate(self.nds)]
        hl = SurroundingRectangle(card, buff=0.05, color=HPIYELLOW, stroke_width=3)
        self.play(Create(hl), *[Create(m) for m in marks], run_time=0.4 if fast else 0.6)
        if node is None:
            self.wait(0.6)
            self.play(FadeOut(hl), *[FadeOut(m) for m in marks], run_time=0.4)
            return None
        nd = self.nds[node]
        self.play(marks[node].animate.set_stroke(HPIYELLOW, width=6), *[FadeOut(m) for i, m in enumerate(marks) if i != node],
                  run_time=0.3 if fast else 0.5)
        blk = self.blocks(nd, pod)
        nd["used"][0] += pod[1]
        nd["used"][1] += pod[2]
        self.play(ReplacementTransform(card, blk), FadeOut(hl), FadeOut(marks[node]),
                  Transform(nd["free"], self.free_label(nd)), run_time=0.8 if fast else 1.1)
        return blk

    def phase1(self):
        out, used = place(PODS + [BIG])
        assert [o[0] for o in out] == [0, 1, 2, 1, 2, 1, None], out
        assert [NODE_CPU - u[0] for u in used] == [1000, 900, 1250], used
        self.nds = [self.node_view(k, cx) for k, cx in enumerate((-1.15, 2.05, 5.25))]
        for nd in self.nds:
            nd["free"] = self.free_label(nd)
        cards = [self.card(p, k) for k, p in enumerate(PODS + [BIG])]
        qhead = self.label("pods to place: requests", 15, color=GREY_B).next_to(cards[0], UP, 0.2).align_to(cards[0], LEFT)
        self.add(*[nd["all"] for nd in self.nds], *[nd["free"] for nd in self.nds])
        self.play(FadeIn(qhead), LaggedStart(*[FadeIn(c, shift=RIGHT * 0.2) for c in cards], lag_ratio=0.15))

        self.caption("Three nodes, each 2 CPUs (2000 millicores) and 4096 MiB memory for pods", 5)
        self.caption("Every pod states its requests: the CPU and memory it needs. The scheduler places it by them", 6)
        self.finish_caption()
        self.caption("Green: nodes whose free, unreserved capacity covers the request. Of those, the least allocated", 6.5)
        placed = []
        for k, (pod, card, (node, fit)) in enumerate(zip(PODS, cards, out)):
            if k == 1:
                self.caption("Outline: the request, reserved for the pod. Filled: what it actually uses right now", 6)
            if k == 3:
                self.caption("The slides' itemstore pod is small: 100m CPU, 128Mi. The database is big", 5)
            placed.append(self.schedule(pod, card, node, fit, fast=k >= 2))
        self.finish_caption()
        self.caption("A batch job requests 1300m CPU. Free: 1000m, 900m, 1250m. No node fits", 5.5)
        self.schedule(BIG, cards[-1], None, [])
        pend = self.label("Pending", 16, color=HPIRED).next_to(cards[-1], DOWN, 0.12)
        self.play(FadeIn(pend))
        self.finish_caption()
        self.caption("Yet the nodes are mostly idle (the fills). The scheduler does not look at usage: requests are reservations", 7)
        self.play(*[Indicate(b[j][1], color=WHITE, scale_factor=1.05) for b in placed for j in (0, 1)], run_time=1.2)
        self.finish_caption()
        self.phase1_mobs = VGroup(*[nd["all"] for nd in self.nds], *[nd["free"] for nd in self.nds], *placed,
                                  qhead, cards[-1], pend)

    # ---------------- phase 2: limits at run time ----------------
    def chart(self, cx, ymax, ystep, title, unit_text):
        ax = Axes(x_range=[0, 90, 30], y_range=[0, ymax, ystep], x_length=5.6, y_length=3.4, tips=False,
                  axis_config={"color": GREY_C, "stroke_width": 2}).move_to([cx, 0.1, 0])
        ticks = VGroup(*[self.label(f"{x} s", 12, color=GREY_B).next_to(ax.c2p(x, 0), DOWN, 0.12) for x in (0, 30, 60, 90)],
                       *[self.label(f"{y}", 12, color=GREY_B).next_to(ax.c2p(0, y), LEFT, 0.1)
                         for y in range(ystep, ymax + 1, ystep)])
        head = self.label(title, 17, color=WHITE).next_to(ax, UP, 0.35)
        ul = self.label(unit_text, 12, color=GREY_B).next_to(ax.c2p(0, ymax), UP, 0.12).align_to(ax, LEFT)
        return ax, VGroup(ax, ticks, head, ul)

    def hline(self, ax, y, color, text):
        line = DashedLine(ax.c2p(0, y), ax.c2p(90, y), color=color, stroke_width=2, dash_length=0.08)
        t = self.label(text, 12, color=color).next_to(ax.c2p(90, y), RIGHT, 0.08)
        return VGroup(line, t)

    @staticmethod
    def cpu_want(t):
        return 80 if t < 15 else min(800, 80 + 720 * (t - 15) / 20)

    MEM_KILLS = (39.0, 80.0)
    MEM_GAP = 2.0       # restart takes this long

    def mem_use(self, t):
        start = 0.0
        for k in self.MEM_KILLS:
            if t < k:
                return 100 + 4 * (t - start)
            start = k + self.MEM_GAP
            if t < start:
                return None
        return 100 + 4 * (t - start)

    def curve(self, ax, f, t1, color, dashed=False):
        if t1 < 0.2:
            return VGroup()
        ts = np.linspace(0, max(t1, 0.01), max(2, int(t1 * 3)))
        segs, cur = [], []
        for t in ts:
            v = f(t)
            if v is None:
                if len(cur) > 1:
                    segs.append(cur)
                cur = []
            else:
                cur.append(ax.c2p(t, v))
        if len(cur) > 1:
            segs.append(cur)
        g = VGroup()
        for s in segs:
            m = VMobject(stroke_color=color, stroke_width=4 if not dashed else 2.5).set_points_as_corners(s)
            g.add(DashedVMobject(m, num_dashes=max(2, int(len(s) / 2))) if dashed else m)
        return g

    def phase2(self):
        self.play(FadeOut(self.phase1_mobs))
        cax, cpu = self.chart(-3.4, 1000, 250, "itemstore: CPU", "millicores")
        max_, mem = self.chart(3.4, 320, 80, "itemstore: memory", "MiB")
        lines = VGroup(self.hline(cax, 100, WHITE, "request"), self.hline(cax, 500, HPIRED, "limit"),
                       self.hline(max_, 128, WHITE, "request"), self.hline(max_, 256, HPIRED, "limit"))
        self.caption("At run time the limits count. The itemstore pod: requests 100m and 128Mi, limits 500m and 256Mi", 7)
        self.play(FadeIn(cpu), FadeIn(mem), FadeIn(lines))
        t = ValueTracker(0.0)
        want = always_redraw(lambda: self.curve(cax, self.cpu_want, t.get_value(), GREY_B, dashed=True))
        gets = always_redraw(lambda: self.curve(cax, lambda s: min(500, self.cpu_want(s)), t.get_value(), HPIYELLOW))
        used = always_redraw(lambda: self.curve(max_, self.mem_use, t.get_value(), HPIYELLOW))
        legend = VGroup(DashedLine(ORIGIN, RIGHT * 0.4, color=GREY_B, dash_length=0.06), self.label("wants", 13, color=GREY_B),
                        Line(ORIGIN, RIGHT * 0.4, color=HPIYELLOW, stroke_width=4), self.label("gets", 13, color=HPIYELLOW)
                        ).arrange(RIGHT, buff=0.12).next_to(cax, DOWN, 0.55)
        legend[2].shift(RIGHT * 0.25)
        legend[3].shift(RIGHT * 0.25)
        restarts = self.label("restarts: 0", 15, color=WHITE).next_to(max_, DOWN, 0.55)
        self.add(want, gets, used, legend, restarts)
        self.finish_caption()

        def to(v, rt):
            self.play(t.animate.set_value(v), run_time=rt, rate_func=linear)

        self.caption("Load rises. CPU above the request is fine, as long as the node has CPU to spare", 5.5)
        self.caption("Memory: a leak. Usage grows past the request, 128Mi. Also allowed, up to the limit", 5.5)
        to(26.7, 9)
        self.finish_caption()
        thr = self.label("throttled", 15, color=HPIORANGE).next_to(cax.c2p(45, 500), UP, 0.45)
        self.caption("At the CPU limit, 500m, the container is throttled: no more CPU, its requests take longer", 6)
        self.play(FadeIn(thr))
        to(38.9, 5)
        self.finish_caption()
        self.caption("Memory cannot be throttled. At the limit, 256Mi, the kernel kills the container: OOMKilled", 6)
        to(39.0, 0.2)
        boom = self.label("OOMKilled", 15, color=HPIRED).next_to(max_.c2p(39, 256), UP, 0.15)
        self.play(FadeIn(boom, scale=1.4), Flash(max_.c2p(39, 256), color=HPIRED, flash_radius=0.3))
        self.finish_caption()
        self.caption("The kubelet restarts it. Usage starts low, and the leak goes on", 4.5)
        self.play(Transform(restarts, self.label("restarts: 1", 15, color=HPIRED).move_to(restarts)), FadeOut(boom))
        to(79.9, 10)
        to(80.0, 0.2)
        boom2 = self.label("OOMKilled", 15, color=HPIRED).next_to(max_.c2p(80, 256), UP, 0.15)
        self.play(FadeIn(boom2, scale=1.4), Flash(max_.c2p(80, 256), color=HPIRED, flash_radius=0.3),
                  Transform(restarts, self.label("restarts: 2", 15, color=HPIRED).move_to(restarts)))
        to(90, 2.5)
        self.caption("A growing restart count: look for a memory leak, or a limit that is too low", 5)
        self.finish_caption()
        for m in (want, gets, used):
            m.clear_updaters()
        self.play(FadeOut(VGroup(cpu, mem, lines, want, gets, used, legend, restarts, thr, boom2)))

    # ---------------- phase 3: memory pressure, eviction ----------------
    # name, QoS, request, limit, colour, in use (web-2 grows)
    EV = [("db-2", "Guaranteed", 2048, 2048, HPIBLUE, 2000), ("itemstore", "Burstable", 128, 256, HPIYELLOW, 250),
          ("web-3", "Burstable", 512, 1536, POD, 600), ("web-2", "Burstable", 512, 1536, POD, 600)]
    WEB2_END = 1200
    THRESHOLD = 100     # memory.available < 100Mi: the default hard eviction threshold

    def stack(self, x, values, colors, filled):
        unit = 5.0 / NODE_MEM
        g, y = VGroup(), self.ev_base
        for v, c in zip(values, colors):
            h = v * unit
            r = Rectangle(width=1.1, height=max(h, 0.001), stroke_color=c, stroke_width=2,
                          fill_color=c, fill_opacity=0.75 if filled else 0.12).move_to([x, y + h / 2, 0])
            g.add(r)
            y += h
        return g

    def table_row(self, k, cells, colors):
        y = 1.75 - 0.5 * k
        g = VGroup()
        for (x, align), c, col in zip(self.tcols, cells, colors):
            g.add(self.label(c, 15, color=col).move_to([x, y, 0], aligned_edge=align))
        return g

    def phase3(self):
        self.ev_base = -2.55
        unit = 5.0 / NODE_MEM
        xr, xu = -5.6, -4.1
        names = [e[0] for e in self.EV]
        colors = [e[4] for e in self.EV]
        reqs = [e[2] for e in self.EV]
        use = ValueTracker(600.0)
        usage = lambda: [e[5] for e in self.EV[:3]] + [use.get_value()]
        cap = Line([xr - 0.75, self.ev_base + 5.0, 0], [xu + 0.75, self.ev_base + 5.0, 0], color=WHITE, stroke_width=2)
        thr_y = self.ev_base + (NODE_MEM - self.THRESHOLD) * unit
        thr = DashedLine([xu - 0.6, thr_y, 0], [xu + 1.0, thr_y, 0], color=HPIRED, stroke_width=2, dash_length=0.06)
        floor = Line([xr - 0.75, self.ev_base, 0], [xu + 0.75, self.ev_base, 0], color=GREY_C, stroke_width=2)
        head = self.label("Node 2: memory, 4096Mi", 17, color=WHITE).next_to(cap, UP, 0.15).align_to(cap, LEFT)
        col_names = VGroup(self.label("requested", 13, color=GREY_B).move_to([xr, self.ev_base - 0.22, 0]),
                           self.label("in use", 13, color=GREY_B).move_to([xu, self.ev_base - 0.22, 0]))
        req_stack = self.stack(xr, reqs, colors, False)
        req_labels = {n: self.label(n, 11, color=WHITE).move_to(r) for n, r in zip(names, req_stack) if r.height > 0.3}
        use_stack = always_redraw(lambda: self.stack(xu, usage(), colors, True))

        self.tcols = [(-2.3, LEFT), (-0.55, LEFT), (2.1, RIGHT), (3.4, RIGHT), (4.95, RIGHT), (6.85, RIGHT)]
        theads = self.table_row(-1, ["pod", "QoS class", "request", "limit", "in use", "above request"], [GREY_B] * 6)
        rule = Line([-2.3, 1.98, 0], [6.9, 1.98, 0], color=GREY_D, stroke_width=1.5)
        rows = VGroup()

        def cells(k):
            n, q, r, l, c, u = self.EV[k]
            u = round(use.get_value()) if n == "web-2" else u
            above = u - r
            return [n, q, f"{r}Mi", f"{l}Mi", f"{u}Mi", f"{above:+d}Mi"], \
                [c, GREY_B, WHITE, WHITE, WHITE, HPIORANGE if above > 0 else GREY_B]

        def build():
            return VGroup(*[self.table_row(k, *cells(k)) for k in range(len(self.EV))])
        rows = always_redraw(build)

        def avail():
            a = NODE_MEM - round(sum(usage()))
            col = HPIRED if a < self.THRESHOLD else WHITE
            return self.label(f"memory.available: {a}Mi", 18, color=col).move_to([2.3, -0.75, 0])
        av = always_redraw(avail)
        thr_label = self.label("eviction threshold: 100Mi free", 13, color=HPIRED).move_to([2.3, -1.2, 0])

        self.caption("Node 2 a bit later, with a database replica: requests = limits = 2048Mi", 5)
        self.play(FadeIn(VGroup(cap, floor, head, col_names, req_stack, *req_labels.values())), FadeIn(use_stack),
                  FadeIn(theads), Create(rule), FadeIn(rows))
        self.caption("Requests add up to 3200Mi of 4096Mi. The limits add up to much more: overcommitment", 6)
        self.finish_caption()
        self.play(FadeIn(av), FadeIn(thr), FadeIn(thr_label))
        self.caption("Below 100Mi free, the kubelet starts to evict pods, before the kernel runs out of memory", 6)
        self.finish_caption()
        self.caption("web-2 gets busy and needs more and more memory, still below its limit, 1536Mi", 5.5)
        self.play(use.animate.set_value(self.WEB2_END), run_time=7, rate_func=linear)
        assert NODE_MEM - sum(usage()) < self.THRESHOLD
        self.finish_caption()
        self.caption("Memory pressure. The kubelet ranks the pods: first those using more than they requested", 6)
        u = usage()
        order = sorted(range(len(self.EV)), key=lambda k: (u[k] <= self.EV[k][2], -(u[k] - self.EV[k][2])))
        assert [self.EV[k][0] for k in order] == ["web-2", "itemstore", "web-3", "db-2"], order
        ranks = VGroup(*[self.label(f"{j + 1}.", 15, color=HPIYELLOW).move_to([-2.65, 1.75 - 0.5 * k, 0])
                         for j, k in enumerate(order)])
        self.play(LaggedStart(*[FadeIn(r, shift=RIGHT * 0.1) for r in ranks], lag_ratio=0.3))
        self.caption("The furthest above its request goes first (all have the same priority here)", 5)
        self.finish_caption()
        self.caption("web-2 is evicted. Its controller makes a new pod, the scheduler puts it on another node", 6)
        rows.clear_updaters()
        use_stack.clear_updaters()
        av.clear_updaters()
        strike = Line([-2.3, 1.75 - 1.5, 0], [6.9, 1.75 - 1.5, 0], color=HPIRED, stroke_width=3)
        gone = VGroup(use_stack[3], req_stack[3], req_labels["web-2"])
        self.play(Create(strike), gone.animate.shift(RIGHT * 9).set_opacity(0), run_time=1.5)
        a = NODE_MEM - round(sum(usage()[:3]))
        self.play(av.animate.become(self.label(f"memory.available: {a}Mi", 18, color=WHITE).move_to(av)))
        self.finish_caption()
        self.caption("QoS classes: Guaranteed (requests = limits) goes last, BestEffort (no requests) first", 6)
        self.caption("Requests: what a pod needs, for placement and protection. Limits: the most it may use", 6)
        self.finish_caption()
        self.wait(1.5)

    def script(self):
        self.add(self.label("Kubernetes: requests and limits", 26, color=WHITE).to_corner(UL, buff=0.3))
        self.phase1()
        self.phase2()
        self.phase3()
