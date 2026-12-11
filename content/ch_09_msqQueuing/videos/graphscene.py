"""Shared building blocks for the ch_09 videos in mq.py and election_graph.py.

Nodes (circles), boxes and links at free positions; messages along straight lines
(dsscene.MessageScene does the timing). Taken over from ../../ch_08_des_pubsub/videos/pubsub.py
(GraphScene), plus small helpers: rows of cells (partitions, queues, logs) and counters.
"""
from manim import *

from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent.parent.parent / "templates" / "videos"))
from dsscene import *

REC = HPIORANGE         # records, messages, INVITEs
ACK = HPIGREEN          # acknowledgements, DONE
OFF = HPIBLUE           # offsets, commits
BAD = HPIRED


class GraphScene(MessageScene):
    """Nodes and boxes at given positions; messages along straight lines"""
    font_size = 20
    node_radius = 0.38
    msg_time = 1.1
    msg_size = 15

    def setup_graph(self):
        self.nodes, self.node_info, self.links = {}, {}, {}

    def node(self, name, pos, text=None, r=None, color=GREY_B, size=None):
        r = self.node_radius if r is None else r
        pos = np.array([pos[0], pos[1], 0.0])
        circle = Circle(r, color=color, stroke_width=4, fill_color=HPIBLACK, fill_opacity=1).move_to(pos)
        txt = self.label(name if text is None else text, size or 44 * r, color=WHITE).move_to(circle)
        node = VGroup(circle, txt)
        node.rad = r
        self.nodes[name] = node
        return node

    def box(self, name, pos, text=None, color=GREY_B, width=None, height=0.5, size=19):
        txt = self.label(name if text is None else text, size, color=WHITE)
        pos = np.array([pos[0], pos[1], 0.0])
        rect = RoundedRectangle(corner_radius=0.08, width=width or max(0.6, txt.width + 0.28), height=height,
                                color=color, stroke_width=3, fill_color=HPIBLACK, fill_opacity=1).move_to(pos)
        node = VGroup(rect, txt.move_to(rect))
        node.rad = min(rect.width, rect.height) / 2
        node.rect = rect
        self.nodes[name] = node
        return node

    def link(self, a, b, color=GREY_D, width=2):
        pa, pb = self.path(self.nodes[a], self.nodes[b])
        ln = Line(pa, pb, color=color, stroke_width=width)
        self.links[frozenset((a, b))] = ln
        return ln

    def path(self, src, dst):
        """Border to border; boxes: the point where the line leaves the rectangle"""
        a, b = src.get_center(), dst.get_center()
        d = (b - a) / np.linalg.norm(b - a)
        return a + d * self._reach(src, d), b - d * self._reach(dst, -d)

    def _reach(self, mob, d):
        rect = getattr(mob, "rect", None)
        if rect is None:
            return getattr(mob, "rad", self.node_radius)
        hw, hh = rect.width / 2, rect.height / 2
        tx = hw / abs(d[0]) if abs(d[0]) > 1e-9 else np.inf
        ty = hh / abs(d[1]) if abs(d[1]) > 1e-9 else np.inf
        return min(tx, ty)

    def send(self, color, text, src, dst, on_arrive=None, after=0.0, delay=None, payload=None, lose=False):
        lines = text if isinstance(text, list) else [text]
        return self.post(self.message(lines, color), src, dst, on_arrive=on_arrive, after=after,
                         delay=delay, payload=payload, lose=lose)

    def flash(self, name, color):
        return Indicate(self.nodes[name][0], color=color, scale_factor=1.15)

    def clear_all(self, keep=()):
        """Everything off the screen except the title and keep (between parts of a scene)"""
        for sa in list(self.sim_anims):
            self._finish_sim_anim(sa)
        keep = [self.title_mob, *keep]
        self.play(*[FadeOut(m) for m in self.mobjects if m not in keep], run_time=0.6)
        self.flights, self.fades = [], []
        self.setup_graph()


class Cells(VGroup):
    """A row of numbered cells (partition, queue, log) that grows to the right"""

    def __init__(self, scene, left, w=0.5, h=0.42, size=15, color=GREY_B):
        # no reference to the scene: manim deep-copies mobjects (animate, FadeIn)
        super().__init__()
        self.left, self.w, self.h, self.size, self.color = np.array(left), w, h, size, color
        self.cells = []

    def make(self, text, color=None):
        k = len(self.cells)
        rect = Rectangle(width=self.w, height=self.h, color=color or self.color, stroke_width=2,
                         fill_color=HPIBLACK, fill_opacity=1)
        rect.move_to(self.left + RIGHT * (self.w * (k + 0.5)))
        txt = Text(text, font=HPI_Font, font_size=self.size * 5, color=WHITE).scale(0.2).move_to(rect)
        cell = VGroup(rect, txt)
        self.cells.append(cell)
        self.add(cell)
        return cell

    def cell_center(self, k):
        return self.left + RIGHT * (self.w * (k + 0.5))

    def edge_x(self, k):
        """x of the border before cell k"""
        return self.left[0] + self.w * k


def counter_text(scene, text, size=18, color=GREY_A):
    return scene.label(text, size, color=color)
