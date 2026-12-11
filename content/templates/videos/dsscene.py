"""Shared building blocks for message-passing videos in the distributed systems lecture.

A scene shows a cluster of nodes (circles, arranged on a regular polygon), an optional
client, and messages that travel between them. Captions become subtitles (.srt) via manim's
add_subcaption; add_subtitles.sh in this folder burns them into the video.

Messages are events in time, not rounds. post() sends a message now (or a little later);
its arrival time follows from its travel time (msg_time, times a delay factor for a slow
message). run() lets the shown system's time (sim_time) pass from event to event: at its
arrival a message's on_arrive handler runs, it may change the receiver and post answers at
once, while other messages are still underway. A lost message stops on the way and is
crossed out. While a handler plays its animations, sim_time stands still (everything in
flight pauses): that is the time for looking at what happens. Use that only for moments
worth a pause: a pause at every arrival makes the motion stop and go (jerky). Routine
reactions (a dot, a label, a panel update) go to play_in_sim(): they run in sim time,
while the messages keep moving.

Everything drawn per moment of sim_time (message positions, MSC arrows and cursor, time
listeners such as timer bars) is a function of sim_time, so all of it stays in step.

Used by ../../ch_13_consensus/videos/raft.py and ../../ch_09_msqQueuing/videos/election.py
(via raftscene.py). Import pattern for a chapter:

    sys.path.append(str(Path(__file__).parent.parent.parent / "templates" / "videos"))
    from dsscene import *
"""
from manim import *

from dataclasses import dataclass
from pathlib import Path
import random
import re
import sys
from xml.sax.saxutils import escape as xml_escape

sys.path.append(str(Path(__file__).parent))
from HPI_const import *


# name_X, name_1, name_{12}: a subscript (a single capital or digit, or braces), not snake_case
SUBSCRIPT = re.compile(r"(\w)_(\{[^}]*\}|[A-Z0-9])(?![A-Za-z0-9_])")


def _family_ids(anim):
    """ids of the mobjects an animation changes: its mobject and, for a Transform, its target"""
    ids = {id(m) for m in anim.mobject.get_family()}
    target = getattr(anim, "target_mobject", None)
    if target is not None:
        ids |= {id(m) for m in target.get_family()}
    return ids


class Captions:
    """Subtitles without overlap; usable with any Scene class.

    Taken over from the GDS videos (ch_unterprogramme/videos/riscscene.py).
    """
    caption_end = 0.0

    def caption(self, text, duration=None):
        """Subtitle from now on; first waits until the previous one has run out"""
        if self.time < self.caption_end:
            # one frame of slack: rounding would otherwise make subtitles overlap by a frame
            self.wait(self.caption_end - self.time + 1/config.frame_rate)
        if duration is None:
            duration = max(2.0, len(text) / 15)
        self.add_subcaption(text, duration=duration)
        self.caption_end = self.time + duration

    def finish_caption(self):
        if self.time < self.caption_end:
            self.wait(self.caption_end - self.time)


ROLE_COLOR = {
    "leader": HPIYELLOW,
    "follower": GREY_B,
    "candidate": HPIORANGE,
    "crashed": HPIGRAY,
}


def hourglass(height=0.22, color=HPIYELLOW):
    """Timer symbol (as in MSC notation): two triangles tip to tip"""
    w, h = height * 0.7, height / 2
    top = Polygon([-w / 2, h, 0], [w / 2, h, 0], [0, 0, 0])
    bottom = Polygon([-w / 2, -h, 0], [w / 2, -h, 0], [0, 0, 0])
    return VGroup(top, bottom).set_stroke(color, width=2.5).set_fill(color, opacity=0.35)


def dashed_arrow(start, end, color, stroke_width=2.5, tip_length=0.1):
    """Arrow with dashed shaft and solid tip"""
    solid = Arrow(start, end, buff=0, color=color, stroke_width=stroke_width, tip_length=tip_length,
                  max_tip_length_to_length_ratio=0.5, max_stroke_width_to_length_ratio=100)
    tip = solid.get_tip()
    shaft = DashedLine(start, tip.base, dash_length=0.07, dashed_ratio=0.55,
                       color=color, stroke_width=stroke_width)
    return VGroup(shaft, tip.copy())


# =====================================================================
# Messages as events
# =====================================================================

FADE_IN = 0.15      # sim seconds: a message appears at its sender
ABSORB = 0.35       # ... disappears into its receiver after arrival
LOST_FADE = 0.9     # ... a lost message is crossed out and fades
LOSE_AT = 0.6       # fraction of the way where a lost message stops (without MSC)


@dataclass(eq=False)
class Flight:
    """A message on its way: leaves src at t0, needs travel seconds for the whole way"""
    msg: Mobject
    src: str
    dst: str
    kind: str               # for scripts and stop conditions: "ae", "ack", "vote", ...
    t0: float
    travel: float
    fraction: float         # 1 = arrives, < 1 = lost at this fraction of the way
    on_arrive: object       # handler(flight), called at the arrival time
    a: np.ndarray           # start point
    b: np.ndarray           # end point (receiver's border)
    c: np.ndarray           # receiver's centre
    payload: object = None
    pristine: Mobject = None
    cross: Mobject = None
    cross_pristine: Mobject = None
    msc: dict = None        # its MSC arrow record
    handled: bool = False   # arrival (or loss) processed
    held: bool = False      # a run() stopped just before its arrival
    gone: bool = False      # removed from the picture

    @property
    def lost(self):
        return self.fraction < 1

    @property
    def t_end(self):
        """Arrival time, or the time it is lost"""
        return self.t0 + self.travel * self.fraction

    @property
    def t_gone(self):
        return self.t_end + (LOST_FADE if self.lost else ABSORB)


@dataclass(eq=False)
class Event:
    kind: str               # a flight's kind, "timeout", "until" or "tail"
    time: float
    src: str = None
    dst: str = None
    lost: bool = False
    flight: Flight = None


def arrival(kind=None, dst=None, src=None, lost=None):
    """Stop condition for run(before=..., after=...): a message of this kind arrives (or is lost)"""
    def match(e):
        return (e.flight is not None and kind in (None, e.kind) and dst in (None, e.dst)
                and src in (None, e.src) and lost in (None, e.lost))
    return match


class MSC:
    """Horizontal message sequence chart: one line per participant, time runs to the right.

    x position = sim_time * speed (sim_time only passes in MessageScene.run, so pauses for
    explanations take no space). An arrow is known from its start to its end when the
    message is posted; while the message travels, the arrow head moves along that straight
    line, so arrows never change their slope. Local events (log appended, entry committed,
    timer expired, ...) are small markers on the lines at the current time.
    """

    def __init__(self, scene, names, top, step, left, right, speed, dashed=(), label_size=15):
        self.scene, self.speed, self.left, self.right, self.step = scene, speed, left, right, step
        self.x0 = left + 0.2
        self.y = {n: top - k * step for k, n in enumerate(names)}
        self.records = []
        self.cuts = []              # partition lines: dict(line, y, open)
        self.down = {n: [] for n in names}   # name -> [x from, x to or None]: crashed
        self.marks_here, self.marks_time = {}, None   # name -> markers placed at marks_time
        self.lines, labels = {}, []
        for n in names:
            self.lines[n] = self.line(n, left, right, dashed=n in dashed)
            labels.append(scene.label(n, label_size, color=GREY_B if n in dashed else WHITE)
                          .next_to([left, self.y[n], 0], LEFT, 0.15))
        top_y, bottom_y = max(self.y.values()) + step / 2, min(self.y.values()) - step / 2
        self.cursor = Line([self.x0, top_y, 0], [self.x0, bottom_y, 0],
                           color=HPIYELLOW, stroke_width=2, stroke_opacity=0.45)
        self.mobject = VGroup(*self.lines.values(), *labels, self.cursor)

    def x(self, t):
        return self.x0 + t * self.speed

    @property
    def clock(self):
        return self.x(self.scene.sim_time)

    def line(self, name, x0, x1, dashed=False):
        y = self.y[name]
        if dashed:
            return DashedLine([x0, y, 0], [x1, y, 0], dash_length=0.08, stroke_width=1.5, color=GREY_D)
        return Line([x0, y, 0], [x1, y, 0], stroke_width=1.5, color=GREY_C)

    # ---------- Arrows ----------
    def add(self, fl):
        y0, y1 = self.y[fl.src], self.y[fl.dst]
        rec = dict(t0=fl.t0, t1=fl.t_end, start=np.array([self.x(fl.t0), y0, 0]),
                   end=np.array([self.x(fl.t_end), y0 + fl.fraction * (y1 - y0), 0]),
                   color=fl.msg[0].get_stroke_color(), dashed=getattr(fl.msg, "msc_dashed", False),
                   arrow=VGroup(), done=False)
        if rec["end"][0] > self.right:
            print(f"Warning: MSC arrow ends at x = {rec['end'][0]:.2f}, beyond {self.right}: reduce speed")
        self.records.append(rec)
        fl.msc = rec
        self.scene.add(rec["arrow"])

    def _draw(self, rec, now):
        start, end = rec["start"], rec["end"]
        q = 1.0 if rec["t1"] <= rec["t0"] else np.clip((now - rec["t0"]) / (rec["t1"] - rec["t0"]), 0, 1)
        head = start + q * (end - start)
        arrow = rec["arrow"]
        arrow.remove(*arrow.submobjects)
        if np.linalg.norm(head - start) > 0.02:
            if rec["dashed"]:
                arrow.add(dashed_arrow(start, head, rec["color"]))
            else:
                arrow.add(Arrow(start, head, buff=0, color=rec["color"], stroke_width=3,
                                tip_length=0.1, max_tip_length_to_length_ratio=0.5,
                                max_stroke_width_to_length_ratio=100))
        if q >= 1:
            rec["done"] = True

    def movers(self, t_to):
        """Mobjects that change while time runs up to t_to"""
        return ([self.cursor] + [r["arrow"] for r in self.records if not r["done"] and r["t0"] < t_to]
                + [c["line"] for c in self.cuts if c["open"]])

    def render(self, now):
        self.cursor.set_x(self.x(now))
        for c in self.cuts:
            if c["open"]:
                c["line"].become(self._cut(c, self.x(now)))
        for rec in self.records:
            if not rec["done"] and now >= rec["t0"]:
                self._draw(rec, now)

    def lose(self, fl):
        """Cross where the arrow of a lost message ends (at once)"""
        cross = Cross(Square(0.16).move_to(fl.msc["end"]), stroke_color=HPIRED, stroke_width=4)
        self.scene.add(cross)

    # ---------- Markers for local events ----------
    def _count(self, name):
        if self.marks_time != self.scene.sim_time:
            self.marks_here, self.marks_time = {}, self.scene.sim_time
        return self.marks_here.get(name, 0)

    def note(self, name, text, color=WHITE, size=11):
        """Animation: small text just above name's line at the current time"""
        x = self.clock + 0.17 * self._count(name)     # right of markers placed now
        t = self.scene.label(text, size, color=color)
        return FadeIn(t.next_to([x, self.y[name], 0], UP + RIGHT, 0.05), shift=UP * 0.1)

    def mark(self, name, kind, color=WHITE):
        """Animation: marker on name's line; kinds: append, commit, reject, delete, crash, timer"""
        k = self._count(name)
        self.marks_here[name] = k + 1
        pos = np.array([self.clock + 0.06 + 0.17 * k, self.y[name], 0])
        if kind == "append":
            m = Square(0.13, stroke_color=color, stroke_width=2.5, fill_color=HPIBLACK, fill_opacity=1)
        elif kind == "commit":
            m = Square(0.13, stroke_color=color, stroke_width=2.5, fill_color=color, fill_opacity=1)
        elif kind == "delete":
            m = Square(0.13, stroke_color=HPIRED, stroke_width=2.5, fill_color=HPIBLACK, fill_opacity=1)
            m = VGroup(m, Line(m.get_corner(DL), m.get_corner(UR), color=HPIRED, stroke_width=2.5))
        elif kind == "timer":
            m = hourglass(0.24)
        else:   # reject, crash
            m = Cross(Square(0.13), stroke_color=HPIRED, stroke_width=4)
        return FadeIn(m.move_to(pos), scale=1.5)

    def _rebuild(self, name):
        """Line of name: solid while up, dashed while crashed"""
        parts, x = VGroup(), self.left
        for x0, x1 in self.down[name]:
            if x0 > x + 0.01:
                parts.add(self.line(name, x, x0))
            parts.add(self.line(name, x0, self.right if x1 is None else x1, dashed=True))
            x = self.right if x1 is None else x1
        if x < self.right - 0.01:
            parts.add(self.line(name, x, self.right))
        return parts

    def _replace_line(self, name):
        old = self.lines[name]
        self.lines[name] = self._rebuild(name)
        return [FadeOut(old), FadeIn(self.lines[name])]

    def crash(self, name):
        """Animations: from now on the line is dashed"""
        self.down[name].append([self.clock, None])
        return self._replace_line(name) + [self.mark(name, "crash")]

    def recover(self, name):
        """Animations: from now on the line is solid again"""
        self.down[name][-1][1] = self.clock
        return self._replace_line(name)

    def open_cut(self, order, groups):
        """Partition starts: red dashed line between neighbouring lines of different groups"""
        anims = []
        for a, b in zip(order, order[1:]):
            if groups.get(a) != groups.get(b):
                y = (self.y[a] + self.y[b]) / 2
                c = dict(y=y, x0=self.clock, open=True)
                c["line"] = line = self._cut(c, self.clock)
                self.cuts.append(c)
                self.scene.add(line)
        return anims

    def close_cut(self):
        for c in self.cuts:
            if c["open"]:
                c["open"] = False
                c["line"].become(self._cut(c, self.clock))

    @staticmethod
    def _cut(c, x):
        # drawn anew (not stretched), so the dashes keep their length
        return DashedLine([c["x0"], c["y"], 0], [max(x, c["x0"] + 0.1), c["y"], 0],
                          color=HPIRED, stroke_width=3, dash_length=0.08)


class MessageScene(Captions, Scene):
    """Cluster of nodes, a client, and messages between them; optionally an MSC (self.msc).

    Subclasses implement script() instead of construct().
    """
    font_size = 20
    node_radius = 0.5
    msg_time = 1.6          # sim seconds a message needs from sender to receiver
    latency = None          # (lo, hi): each message's travel time is msg_time times a random
                            # factor from this range (seeded: latency_seed); None: all equal
    latency_seed = 1
    msc = None

    def construct(self):
        self.sim_time = 0.0         # time in the system shown; passes only in run()
        self.time_listeners = []    # (f, mobject): f(sim_time) updates mobject, e.g. timer bars
        self.flights = []
        self.fades = []             # mobjects fading out in sim time: dict(mob, t, d, pristine)
        self.sim_anims = []         # manim animations running in sim time: dict(anim, t, d)
        self._advancing = False
        self.flight_pauses = []     # (video time, sim time, duration, messages in flight)
        self.caption_end = 0.0
        self.net_rng = random.Random(self.latency_seed)
        self.script()
        self._write_pauses()

    def _write_pauses(self):
        """<Scene>.pauses next to the video: every pause while messages were in flight (their
        motion stops). check_videos.py warns about many short ones (stop-and-go motion)."""
        path = getattr(self.renderer.file_writer, "movie_file_path", None)
        if not path:
            return
        lines = [f"{v:.2f} {t:.2f} {d:.2f} {n}" for v, t, d, n in self.flight_pauses]
        Path(path).with_suffix(".pauses").write_text(
            "# video_time sim_time duration messages_in_flight\n" + "\n".join(lines) + "\n")

    def script(self):
        raise NotImplementedError

    # ---------- Text ----------
    auto_subscripts = False     # True: label() shows m_A, VT_C, x_{12} with real subscripts

    def label(self, text, size=None, **kwargs):
        # font scaling works around a kerning problem in manim/pango
        # (https://github.com/ManimCommunity/manim/issues/2844)
        size = self.font_size if size is None else size
        kwargs.setdefault("font", HPI_Font)
        if self.auto_subscripts and SUBSCRIPT.search(text):
            # Pango markup keeps the course font (MathTex would switch to LaTeX's)
            markup = SUBSCRIPT.sub(lambda m: f"{m.group(1)}<span size=\"80%\" rise=\"{-int(size * 5 * 0.06 * 1024)}\">{m.group(2).strip('{}')}</span>",
                                   xml_escape(text))
            return MarkupText(markup, font_size=size*5, **kwargs).scale(0.2)
        return Text(text, font_size=size*5, **kwargs).scale(0.2)

    def title(self, text, size=26):
        t = self.label(text, size, color=WHITE).to_corner(UL, buff=0.3)
        self.add(t)
        return t

    # ---------- Nodes ----------
    def make_cluster(self, names, center=ORIGIN, radius=2.0, start_angle=90):
        """Nodes on a regular polygon, the first one at start_angle (degrees, 90 = top)"""
        self.nodes = {}
        self.node_info = {}
        self.cluster_center = center
        r = self.node_radius
        n = len(names)
        for k, name in enumerate(names):
            angle = (start_angle - k * 360 / n) * DEGREES
            pos = center + radius * np.array([np.cos(angle), np.sin(angle), 0])
            circle = Circle(r, color=ROLE_COLOR["follower"], stroke_width=4,
                            fill_color=HPIBLACK, fill_opacity=1).move_to(pos)
            name_text = self.label(name, 48 * r, color=WHITE).move_to(circle)
            info = self.label(" ", self.info_size(), color=GREY_B).next_to(circle, DOWN, 0.1)
            self.nodes[name] = VGroup(circle, name_text)
            self.node_info[name] = info
        return VGroup(*self.nodes.values(), *self.node_info.values())

    def info_size(self):
        return max(13, 32 * self.node_radius)

    def part(self, name):
        """Node or client by name"""
        return self.client if name == "Client" else self.nodes[name]

    def info_text(self, name, text, color=GREY_B):
        """Animation: replace the small text below a node"""
        return Transform(self.node_info[name], self._info(name, text, color))

    def set_role(self, name, role, text):
        """Like role_anims, but immediately (for the initial state)"""
        self.nodes[name][0].set_stroke(ROLE_COLOR[role], width=self._stroke(role))
        self.node_info[name].become(self._info(name, text, self._info_color(role)))

    def role_anims(self, name, role, text):
        """Animations: node outline in the role's colour plus info text below it"""
        return [self.nodes[name][0].animate.set_stroke(ROLE_COLOR[role], width=self._stroke(role)),
                self.info_text(name, text, color=self._info_color(role))]

    def _stroke(self, role):
        return (7 if role == "leader" else 4) * min(1, self.node_radius / 0.5 + 0.2)

    @staticmethod
    def _info_color(role):
        return GREY_B if role == "follower" else ROLE_COLOR[role]

    def _info(self, name, text, color):
        return self.label(text, self.info_size(), color=color).next_to(self.nodes[name][0], DOWN, 0.08)

    def crash_anims(self, name):
        node = self.nodes[name]
        cross = Cross(node[0], stroke_color=HPIRED, stroke_width=6).scale(0.75)
        self.crosses = getattr(self, "crosses", {})
        self.crosses[name] = cross
        anims = [node.animate.set_opacity(0.35), Create(cross),
                 self.info_text(name, "crashed", color=HPIRED)]
        if self.msc:
            anims += self.msc.crash(name)
        return anims

    # ---------- Client ----------
    def make_client(self, pos, size=20):
        text = self.label("Client", size, color=WHITE)
        box = RoundedRectangle(corner_radius=0.1, width=text.width + 0.5, height=text.height + 0.35,
                               color=WHITE, fill_color=HPIBLACK, fill_opacity=1).move_to(pos)
        self.client = VGroup(box, text.move_to(box))
        return self.client

    # ---------- MSC ----------
    def make_msc(self, names, **kwargs):
        self.msc = MSC(self, names, **kwargs)
        return self.msc.mobject

    def mark_anims(self, name, kind, color=WHITE):
        return [self.msc.mark(name, kind, color)] if self.msc else []

    # ---------- Messages ----------
    msg_size = 14

    def message(self, lines, color=WHITE, size=None):
        """Small box with one or more lines of text; lines may also be Mobjects.

        Set msg.msc_dashed = True for a dashed arrow in the MSC."""
        size = self.msg_size if size is None else size
        rows = VGroup(*[self.label(l, size, color=WHITE) if isinstance(l, str) else l
                        for l in lines]).arrange(DOWN, buff=0.06)
        box = SurroundingRectangle(rows, buff=0.08, corner_radius=0.06, color=color,
                                   stroke_width=2, fill_color=HPIBLACK, fill_opacity=0.92)
        return VGroup(box, rows)

    def path(self, src, dst):
        """Start and end point of a message between two mobjects (border to border)"""
        a, b = src.get_center(), dst.get_center()
        d = (b - a) / np.linalg.norm(b - a)
        r = self.node_radius
        return a + d * r, b - d * r

    def post(self, msg, src, dst, kind="msg", on_arrive=None, delay=None, lose=False, after=0.0, payload=None):
        """Send msg from src to dst (names), leaving after `after` sim seconds.

        delay: factor on the travel time (a slow message); None: normal, with the scene's
        random latency if it has one. lose: stops on the way.
        on_arrive(flight) runs at the arrival time (not for lost messages).
        """
        lose = lose or self.blocked(src, dst)
        if delay is None:
            delay = round(self.net_rng.uniform(*self.latency), 2) if self.latency else 1.0
        a, b = self.path(self.part(src), self.part(dst))
        fl = Flight(msg, src, dst, kind, self.sim_time + after, self.msg_time * delay,
                    self.lose_fraction(src, dst) if lose else 1.0, on_arrive, a, b,
                    self.part(dst).get_center(), payload)
        msg.move_to(a)
        fl.pristine = msg.copy()
        self.flights.append(fl)
        self._render_flight(fl, self.sim_time)
        self.add(msg)
        if self.msc:
            self.msc.add(fl)
        return fl

    # ---------- Network partition ----------
    groups = None           # name -> partition number; None: everybody reaches everybody

    def partition(self, *groups):
        """From now on messages between different groups (lists of names) are lost;
        names in no group (e.g. the client) reach everybody. partition() heals."""
        self.groups = {n: k for k, g in enumerate(groups) for n in g} or None

    def blocked(self, src, dst):
        g = self.groups
        return bool(g) and src in g and dst in g and g[src] != g[dst]

    def lose_fraction(self, src, dst):
        """Where a lost message stops. With an MSC: half a line before the receiver's line,
        so the cross never sits on a third participant's line"""
        if not self.msc:
            return LOSE_AT
        d = abs(self.msc.y[dst] - self.msc.y[src]) / self.msc.step
        return max(0.5, (d - 0.5) / d)

    def fade_later(self, mob, start=0.0, duration=0.4):
        """mob fades out in sim time, from start sim seconds on (then removed)"""
        self.fades.append(dict(mob=mob, t=self.sim_time + start, d=duration, pristine=mob.copy()))

    def absorb_anim(self, fl):
        """Animation: arrived message disappears into its receiver (for handlers that play
        animations; otherwise this happens in sim time)"""
        fl.gone = True
        self.flights.remove(fl)
        return FadeOut(fl.msg, target_position=fl.c, scale=0.3)

    # ---------- Time ----------
    def next_timer(self):
        """(time, name) of the next timer event, or None; subclasses with timers override"""
        return None

    def _render_flight(self, fl, now):
        m = fl.msg
        m.become(fl.pristine)
        if now < fl.t0:
            m.set_opacity(0)
            return
        p = min((now - fl.t0) / fl.travel, fl.fraction)
        pos = fl.a + p * (fl.b - fl.a)
        m.move_to(pos)
        k = min(1.0, (now - fl.t0) / FADE_IN)
        if now > fl.t_end:
            if fl.lost:
                q = min(1.0, (now - fl.t_end) / LOST_FADE)
                if fl.cross is not None:
                    fl.cross.become(fl.cross_pristine).fade(q)
            else:
                q = min(1.0, (now - fl.t_end) / ABSORB)
                m.scale(1 - 0.7 * q).move_to(pos + q * (fl.c - pos))
            k *= 1 - q
        if k < 1:
            m.fade(1 - k)

    def _render(self, now):
        for f, _ in self.time_listeners:
            f(now)
        for sa in self.sim_anims:
            sa["anim"].interpolate(min(1.0, max(0.0, (now - sa["t"]) / sa["d"])))
        for fl in self.flights:
            self._render_flight(fl, now)
        for fd in self.fades:
            if now >= fd["t"]:
                fd["mob"].become(fd["pristine"]).fade(min(1.0, (now - fd["t"]) / fd["d"]))
        if self.msc:
            self.msc.render(now)

    def advance(self, duration):
        """Sim time runs for duration seconds (one animation, everything in step)"""
        if duration <= 1e-9:
            return
        base, end = self.sim_time, self.sim_time + duration
        if duration >= 0.5 / config.frame_rate:
            movers = [m for _, m in self.time_listeners]
            for fl in self.flights:
                if fl.t0 < end:
                    movers.append(fl.msg)
                    if fl.cross is not None:
                        movers.append(fl.cross)
            movers += [fd["mob"] for fd in self.fades]
            movers += [sa["anim"].mobject for sa in self.sim_anims]
            if self.msc:
                movers += self.msc.movers(end)
            # Animations must run on everything that changes: manim draws other mobjects
            # once, as static background. One animation per mobject (no Group: adding a
            # group to the scene would take its members out of their places in the scene).
            # A carrier outside the scene does the drawing, the others only mark movers.
            carrier = Mobject()
            anims = [UpdateFromAlphaFunc(carrier, lambda m, a: self._render(base + a * duration))]
            anims += [UpdateFromAlphaFunc(m, lambda m, a: None) for m in dict.fromkeys(movers)]
            self._advancing = True
            try:
                self.play(*anims, run_time=duration, rate_func=linear)
            finally:
                self._advancing = False
            self.remove(carrier)
        self.sim_time = end
        self._render(end)
        self._cleanup()

    def _cleanup(self):
        now = self.sim_time + 1e-9
        for fl in [fl for fl in self.flights if fl.handled and now >= fl.t_gone]:
            fl.gone = True
            self.flights.remove(fl)
            self.remove(fl.msg)
            if fl.cross is not None:
                self.remove(fl.cross)
        for fd in [fd for fd in self.fades if now >= fd["t"] + fd["d"]]:
            self.fades.remove(fd)
            self.remove(fd["mob"])
        for sa in [sa for sa in self.sim_anims if now >= sa["t"] + sa["d"]]:
            self._finish_sim_anim(sa)

    def _next_event(self, until, timeouts):
        now = self.sim_time
        pending = [fl for fl in self.flights if not fl.handled]
        cands = []      # (time, priority, event)
        if pending:
            fl = min(pending, key=lambda f: f.t_end)
            cands.append((max(fl.t_end, now), 0,
                          Event(fl.kind, max(fl.t_end, now), fl.src, fl.dst, fl.lost, fl)))
        if until is not None:
            cands.append((until, 2, Event("until", until)))
        if not cands:
            tails = ([fl.t_gone for fl in self.flights] + [fd["t"] + fd["d"] for fd in self.fades]
                     + [sa["t"] + sa["d"] for sa in self.sim_anims])
            if tails and max(tails) > now:
                cands.append((max(tails), 3, Event("tail", max(tails))))
        timer = self.next_timer()
        if timer and (cands or timeouts):
            cands.append((timer[0], 1, Event("timeout", timer[0], dst=timer[1])))
        if not cands:
            return None
        return min(cands, key=lambda c: (c[0], c[1]))[2]

    def run(self, until=None, before=None, after=None, timeouts=False):
        """Sim time passes from event to event; returns the event it stopped at (None: idle).

        until: stop at this sim time at the latest.
        before(event): stop just before handling a matching arrival (the next run handles it).
        after(event): stop right after handling a matching arrival.
        timeouts: a timer event (next_timer) ends the run and is returned; otherwise a timer
        expiring during the run is an error (the script would miss it).
        Without until, the run ends when no message is underway any more.
        """
        while True:
            ev = self._next_event(until, timeouts)
            if ev is None:
                return None
            self.advance(max(ev.time - self.sim_time, 0))
            if ev.kind == "tail" and timeouts:
                continue            # messages faded out; time runs on until a timer expires
            if ev.kind in ("until", "tail"):
                return None
            if ev.kind == "timeout":
                assert timeouts, f"timer of {ev.dst} expires at t={ev.time:.2f}, unexpected: change timeouts"
                return ev
            fl = ev.flight
            if before and not fl.held and before(ev):
                fl.held = True
                return ev
            self._arrive(fl)
            if after and after(ev):
                return ev

    def _arrive(self, fl):
        fl.handled = True
        if fl.lost:
            fl.cross = Cross(fl.msg, stroke_color=HPIRED, stroke_width=5)
            fl.cross_pristine = fl.cross.copy()
            self.add(fl.cross)
            if self.msc:
                self.msc.lose(fl)
        elif fl.on_arrive:
            fl.on_arrive(fl)
        self._cleanup()

    def wait(self, *args, **kwargs):
        """Pause (sim time stands still); messages that have already arrived or got lost
        disappear first, so they do not sit on their receivers during the pause"""
        tails = [fl for fl in self.flights if fl.handled]
        if tails:
            mobs = [m for fl in tails for m in (fl.msg, fl.cross) if m is not None]
            for fl in tails:
                fl.gone = True
                self.flights.remove(fl)
            self.play(*[FadeOut(m) for m in mobs], run_time=0.3)
        super().wait(*args, **kwargs)

    # ---------- Animations in sim time ----------
    def play_in_sim(self, *anims, duration=0.4, start=0.0):
        """Run manim animations in sim time: they progress while run() lets time pass, so
        messages in flight keep moving (no stop and go at each arrival). For the routine
        reaction to an arrival; use self.play for a moment that deserves a pause.

        An animation of a mobject that is still animated in sim time first jumps to the end
        of the older one. A pause (play, wait) brings pending ones to their end on the way."""
        from manim.animation.animation import prepare_animation
        anims = [prepare_animation(a) for a in anims]
        new = set().union(*[_family_ids(a) for a in anims]) if anims else set()
        for sa in [sa for sa in self.sim_anims if _family_ids(sa["anim"]) & new]:
            self._finish_sim_anim(sa)
        for a in anims:
            a._setup_scene(self)
            a.begin()
            # a part of a group already on screen (a node's circle) must not be added again:
            # on top level it would be drawn over its siblings (the node's name)
            if a.mobject not in self.get_mobject_family_members():
                self.add(a.mobject)
            self.sim_anims.append(dict(anim=a, t=self.sim_time + start, d=max(duration, 1e-6)))

    def _finish_sim_anim(self, sa):
        if sa in self.sim_anims:
            self.sim_anims.remove(sa)
            sa["anim"].finish()
            sa["anim"].clean_up_from_scene(self)

    def play(self, *anims, **kwargs):
        """Scene.play; a pause (any play outside advance) also brings animations pending in
        sim time to their end, so nothing stays half faded while sim time stands still"""
        if not self._advancing:
            n = sum(1 for fl in self.flights if not fl.handled and fl.t0 <= self.sim_time + 1e-9)
            if n:
                d = kwargs.get("run_time") or max([getattr(a, "run_time", 1.0) for a in anims] or [1.0])
                self.flight_pauses.append((self.renderer.time, self.sim_time, d, n))
        if self._advancing or not self.sim_anims:
            return super().play(*anims, **kwargs)
        mobs = set().union(*[_family_ids(a) for a in anims if isinstance(a, Animation)]) if anims else set()
        pending = list(self.sim_anims)
        done = []
        for sa in pending:
            if _family_ids(sa["anim"]) & mobs:
                self._finish_sim_anim(sa)
            else:
                done.append(sa)
        extra = []
        for sa in done:
            a0 = min(1.0, max(0.0, (self.sim_time - sa["t"]) / sa["d"]))
            extra.append(UpdateFromAlphaFunc(sa["anim"].mobject,
                                             lambda m, x, sa=sa, a0=a0: sa["anim"].interpolate(a0 + (1 - a0) * x),
                                             run_time=0.3))
        result = super().play(*anims, *extra, **kwargs)
        for sa in done:
            self._finish_sim_anim(sa)
        return result

    def pass_time(self, duration):
        """Time passes; messages underway move on and arrive"""
        self.run(until=self.sim_time + duration)
