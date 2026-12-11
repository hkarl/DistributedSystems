"""Space-time diagrams for the ch_07 videos (multicast ordering, logical time).

The diagram is the picture: one horizontal line per process, time runs to the right (the
MSC of dsscene.py, larger). A message is an arrow from its send event to its receive event;
its box rides on the arrow head while it travels. Events are dots on the lines:
    send      small filled dot in the message colour
    recv      hollow dot: the multicast layer has the message (reception)
    deliver   filled dot: the application gets it (delivery)
    local     small grey dot
Each process has a state panel at the right end of its line (clock, queue, delivered list).

Time is sim time of dsscene.MessageScene: post() a message, run() lets time pass to the
next arrival, whose on_arrive handler draws the receive event. Routine reactions (dots,
labels, panels) use play_in_sim(): they run in sim time while messages keep moving. Only
moments worth a pause (a hold-back, a check with a caption) use self.play, during which
time stands still; pausing at every arrival makes the motion stop and go. A script is a
list of timed actions (timeline()).

Used by mcast.py and clocks.py in this folder.
"""
from manim import *

from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent.parent.parent / "templates" / "videos"))
from dsscene import *

MSG = HPIBLUE           # default message colour
OK, BAD, HOLD = HPIGREEN, HPIRED, HPIORANGE


class SpaceTimeScene(MessageScene):
    """MessageScene whose participants are the lines of a space-time diagram"""
    auto_subscripts = True          # m_A, VT_C on screen with real subscripts
    procs = ["A", "B", "C"]
    top, step = 1.9, 1.45           # y of the first line, distance between lines
    left, right = -5.3, 2.3         # x range of the lines
    speed = 1.0                     # x units per sim second
    panel_x = 2.75                  # left edge of the state panels
    msg_time = 1.0
    msg_size = 15
    tag_size = 13                   # static labels left on arrows (tag=...)
    line_label = 24
    event_size = 15

    # ---------- set-up ----------
    def lines(self, procs=None, dashed=(), time_label=True, animate=False):
        """The process lines (MSC) plus invisible anchors for MessageScene.path"""
        self.procs = list(procs or self.procs)
        mob = self.make_msc(self.procs, top=self.top, step=self.step, left=self.left, right=self.right,
                            speed=self.speed, dashed=dashed, label_size=self.line_label)
        self.msc.cursor.set_stroke(opacity=0.25)
        self.anchor = {n: Dot([self.left, self.msc.y[n], 0], radius=0.01).set_opacity(0) for n in self.procs}
        self.panels = {}
        self.events = {}
        if time_label:
            y = min(self.msc.y.values()) - self.step / 2 - 0.05
            mob = VGroup(mob, self.label("time →", 14, color=GREY_B).next_to([self.right, y, 0], DOWN + LEFT, 0.05))
        if animate:
            self.play(FadeIn(mob), run_time=1)
        else:
            self.add(mob)
        return self.msc

    def y(self, name):
        return self.msc.y[name]

    def part(self, name):
        return self.anchor[name]

    def path(self, src, dst):
        return src.get_center(), dst.get_center()

    # ---------- messages ----------
    def send(self, src, dst, text, travel, color=MSG, on_arrive=None, lose=False, tag=None, tag_at=0.5,
             tag_side=1, size=None, kind="msg", payload=None, dashed=False, after=0.0):
        """Message from src to dst, arriving travel sim seconds from now (or lost on the way).

        tag: small static label left on the arrow (at fraction tag_at, above it for
        tag_side=1, below for -1), so that the finished diagram stays readable."""
        msg = self.message([text], color=color, size=size)
        msg.set_z_index(3)
        msg.msc_dashed = dashed
        fl = self.post(msg, src, dst, kind=kind, delay=travel / self.msg_time, lose=lose,
                       on_arrive=on_arrive or (lambda f: None), payload=payload, after=after)
        if tag:
            self._tag(fl, tag, tag_at, tag_side, color)
        return fl

    def _tag(self, fl, text, at, side, color):
        rec = fl.msc
        a, b = rec["start"], rec["end"]
        d = (b - a) / np.linalg.norm(b - a)
        n = np.array([-d[1], d[0], 0])
        if n[1] < 0:
            n = -n
        t = self.label(text, self.tag_size, color=color)
        pos = a + at * (b - a) + side * n * (0.08 + max(t.height, t.width * abs(n[0])) / 2 + 0.02)
        t.move_to(pos).set_opacity(0)
        t_show = rec["t0"] + at * (rec["t1"] - rec["t0"])
        fl.tag = t
        self.add(t)

        def show(now, t=t, t_show=t_show):
            t.set_opacity(1 if now >= t_show else 0)
        self.time_listeners.append((show, t))

    def _render_flight(self, fl, now):
        m = fl.msg
        m.become(fl.pristine)
        if fl.msc is None or now < fl.t0:
            m.set_opacity(0)
            return
        rec = fl.msc
        span = max(rec["t1"] - rec["t0"], 1e-9)
        q = min((now - rec["t0"]) / span, 1.0)
        pos = rec["start"] + q * (rec["end"] - rec["start"])
        m.move_to(pos)
        k = min(1.0, (now - fl.t0) / FADE_IN)
        if now > fl.t_end:
            if fl.lost:
                q2 = min(1.0, (now - fl.t_end) / LOST_FADE)
                if fl.cross is not None:
                    fl.cross.become(fl.cross_pristine).fade(q2)
            else:
                q2 = min(1.0, (now - fl.t_end) / ABSORB)
                m.scale(1 - 0.7 * q2)
            k *= 1 - q2
        if k < 1:
            m.fade(1 - k)

    def absorb_anim(self, fl):
        fl.gone = True
        if fl in self.flights:
            self.flights.remove(fl)
        return FadeOut(fl.msg, scale=0.3)

    # ---------- events ----------
    def event(self, name, kind, color=MSG, text=None, side=UP, text_color=None, key=None, dx=0.0, size=None):
        """Dot on name's line at the current time (plus a label next to it); returns the mobjects"""
        p = np.array([self.msc.clock + dx, self.y(name), 0])
        r = 0.075
        if kind == "recv":
            dot = Circle(r, color=color, stroke_width=2.5, fill_color=HPIBLACK, fill_opacity=1)
        elif kind == "local":
            dot = Dot(radius=0.055, color=GREY_B)
        else:
            dot = Dot(radius=r, color=color)
        dot.move_to(p).set_z_index(2)
        g = VGroup(dot)
        if text is not None:
            t = self.label(text, size or self.event_size, color=text_color or WHITE)
            t.next_to(dot, side, 0.08)
            g.add(t)
        if key is not None:
            self.events[key] = dict(dot=dot, label=g[1] if len(g) > 1 else None, x=p[0], name=name, kind=kind,
                                    pristine=dot.copy())
        return g

    def paint(self, keys, color=None, scale=1.0):
        """Animations: event dots in color (None: as drawn) and scaled; hollow dots stay hollow"""
        anims = []
        for k in keys:
            e = self.events[k]
            t = e["pristine"].copy().move_to(e["dot"].get_center()).scale(scale)
            if color is not None:
                if e["kind"] == "recv":
                    t.set_stroke(color)
                else:
                    t.set_color(color)
            anims.append(Transform(e["dot"], t))
        return anims

    def ev_point(self, key):
        return self.events[key]["dot"].get_center()

    # ---------- panels ----------
    def panel_pos(self, name):
        return np.array([self.panel_x, self.y(name), 0])

    def panel(self, name, rows, size=16, color=WHITE):
        """Text rows (strings or mobjects) left-aligned at the panel of name, centred on its line"""
        g = VGroup(*[self.label(r, size, color=color) if isinstance(r, str) else r for r in rows])
        g.arrange(DOWN, aligned_edge=LEFT, buff=0.08)
        g.move_to(self.panel_pos(name), aligned_edge=LEFT)
        return g

    def set_panel(self, name, rows, size=16, color=WHITE):
        """Animation(s): replace the panel of name"""
        new = self.panel(name, rows, size, color)
        old = self.panels.get(name)
        self.panels[name] = new
        if old is None:
            return [FadeIn(new)]
        return [ReplacementTransform(old, new)]

    # ---------- script ----------
    def timeline(self, actions):
        """actions: (sim time, callable); runs each at its time, arrivals in between"""
        for t, f in sorted(actions, key=lambda a: a[0]):
            assert t >= self.sim_time - 1e-9, f"action at {t} is in the past ({self.sim_time})"
            self.run(until=t)
            f()
        self.run()

    def flash(self, mob, color=HPIYELLOW):
        return Indicate(mob, color=color, scale_factor=1.25)

    def clear_diagram(self, keep=()):
        """Fade out everything except keep (e.g. the title) and start a new diagram at time 0"""
        for sa in list(self.sim_anims):
            self._finish_sim_anim(sa)
        mobs = [m for m in self.mobjects if m not in keep]
        if mobs:
            self.play(*[FadeOut(m) for m in mobs], run_time=0.6)
        self.remove(*mobs)
        self.sim_time = 0.0
        self.flights, self.fades, self.time_listeners, self.sim_anims = [], [], [], []
        self.msc, self.panels, self.events = None, {}, {}

    def view_band(self, members, label, color=HPILILAC, dx=0.0):
        """Vertical band across the lines of members at the current time: a view installed"""
        ys = [self.y(n) for n in members]
        top, bottom = max(ys) + 0.32, min(ys) - 0.32
        x = self.msc.clock + dx
        band = RoundedRectangle(corner_radius=0.12, width=0.3, height=top - bottom, color=color, stroke_width=2.5,
                                fill_color=color, fill_opacity=0.25).move_to([x, (top + bottom) / 2, 0])
        t = self.label(label, 15, color=color).next_to(band, UP, 0.06)
        return VGroup(band, t)
