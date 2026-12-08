"""Docker image layers for ch_80 (scene K3): build cache, shared read-only layers, the
container's writable layer (copy-up, whiteout), volumes.

Scene plan: k8s_scenes.org. Plain manim with the captions of
../../templates/videos/dsscene.py.

Render (480p while scenes change; -qh only for the final version):
    manim -ql layers.py ImageLayers
Subtitles (from this folder):
    ../../templates/videos/add_subtitles.sh -d media/videos/layers/480p15
"""
from manim import *

from pathlib import Path
import sys

sys.path.append(str(Path(__file__).parent.parent.parent / "templates" / "videos"))
from dsscene import *

CODE_FONT = "Menlo"

# Dockerfile of the slides, runtime stage (the long RUN line shortened); key of its layer or None
DOCKERFILE = [
    ("FROM python:3.13-slim", "base"),
    ("RUN addgroup … && adduser … app", "users"),
    ("WORKDIR /app", None),
    ("COPY --from=builder /install /usr/local", "install"),
    ("COPY app.py .", "app"),
    ("COPY templates/ templates/", "tmpl"),
    ("RUN mkdir -p data && chown app:app data", "data"),
    ('VOLUME ["/app/data"]', None),
    ("USER app", None),
    ("EXPOSE 5000", None),
    ('CMD ["python", "app.py"]', None),
]
# key: label in the slab, size (illustrative), slab height
LAYERS = {
    "base": ("python:3.13-slim", "~120 MB", 0.7),
    "users": ("user app", "~10 KB", 0.4),
    "install": ("/usr/local: flask, …", "~15 MB", 0.4),
    "app": ("/app/app.py", "8 KB", 0.4),
    "tmpl": ("/app/templates/", "20 KB", 0.4),
    "data": ("/app/data/ (empty)", "0 KB", 0.4),
}
ORDER = ["base", "users", "install", "app", "tmpl", "data"]


class ImageLayers(Captions, Scene):
    stack_x, stack_w, stack_base = 1.0, 3.2, -1.55
    rw_h = 0.3

    def construct(self):
        self.caption_end = 0.0
        self.script()

    def label(self, text, size=20, **kwargs):
        kwargs.setdefault("font", HPI_Font)
        return Text(text, font_size=size * 5, **kwargs).scale(0.2)

    def code(self, text, size=12, color=WHITE):
        return Text(text, font_size=size * 5, font=CODE_FONT, color=color).scale(0.2)

    # ---------------- pieces ----------------
    def slab(self, key, y0, color=HPIBLUE):
        name, size, h = LAYERS[key]
        r = Rectangle(width=self.stack_w, height=h, stroke_color=color, stroke_width=2,
                      fill_color=color, fill_opacity=0.25).move_to([self.stack_x, y0 + h / 2, 0])
        t = self.label(name, 14, color=WHITE).move_to(r.get_left() + RIGHT * 0.15, aligned_edge=LEFT)
        s = self.label(size, 12, color=GREY_B).move_to(r.get_right() + LEFT * 0.15, aligned_edge=RIGHT)
        return VGroup(r, t, s)

    def chip(self, text, color=WHITE, size=10):
        t = self.code(text, size, color=WHITE)
        box = RoundedRectangle(corner_radius=0.05, width=t.width + 0.16, height=t.height + 0.12,
                               stroke_color=color, stroke_width=1.5, fill_color=HPIBLACK, fill_opacity=1)
        return VGroup(box, t.move_to(box))

    def mark_line(self, k, color=HPIYELLOW):
        line = self.lines[k]
        r = Rectangle(width=4.25, height=0.3, stroke_width=0, fill_color=color, fill_opacity=0.18)
        return r.move_to(line.get_left() + RIGHT * 2.1)

    def side_note(self, key, text, color):
        return self.label(text, 13, color=color).next_to(self.slabs[key], RIGHT, 0.15)

    def rw_slab(self, k):
        w = (self.stack_w - 0.2) / 3
        x = self.stack_x - self.stack_w / 2 + w / 2 + k * (w + 0.1)
        y = self.top + 0.1 + self.rw_h / 2
        r = Rectangle(width=w, height=self.rw_h, stroke_color=HPIORANGE, stroke_width=2,
                      fill_color=HPIORANGE, fill_opacity=0.2).move_to([x, y, 0])
        name = self.label(f"container {k + 1}", 13, color=WHITE).next_to(r, UP, 0.08)
        return VGroup(r, name)

    def lookup(self, k, target, text):
        """Marker from container k's layer down to the first slab that has the file"""
        rw = self.rws[k][0]
        x = rw.get_center()[0]
        mk = Triangle(color=HPIYELLOW, fill_color=HPIYELLOW, fill_opacity=1).scale(0.09).rotate(PI)
        mk.move_to([x, rw.get_center()[1], 0])
        what = self.label(text, 14, color=HPIYELLOW).next_to(self.rws[k][1], UP, 0.1)
        self.play(FadeIn(mk), FadeIn(what), run_time=0.4)
        for key in reversed(ORDER):
            r = self.slabs[key][0]
            hit = key == target
            self.play(mk.animate.move_to([x, r.get_center()[1], 0]), run_time=0.35)
            self.play(r.animate.set_fill(HPIGREEN if hit else GREY_D, opacity=0.5), run_time=0.2)
            if hit:
                break
            self.play(r.animate.set_fill(HPIBLUE, opacity=0.25), run_time=0.15)
        return mk, what

    def unmark(self, key, *extra):
        self.play(self.slabs[key][0].animate.set_fill(HPIBLUE, opacity=0.25), *[FadeOut(m) for m in extra], run_time=0.4)

    def view(self, who, rows):
        head = self.label(f"what {who} sees", 15, color=GREY_B)
        lines = VGroup(*[self.code(r, 12, color=c) for r, c in rows]).arrange(DOWN, aligned_edge=LEFT, buff=0.14)
        g = VGroup(head, lines).arrange(DOWN, aligned_edge=LEFT, buff=0.18)
        return g.move_to([3.55, 2.85, 0], aligned_edge=UL)

    # ---------------- story ----------------
    def script(self):
        self.add(self.label("Docker images: a stack of layers", 26, color=WHITE).to_corner(UL, buff=0.3))
        head = self.label("Dockerfile (runtime stage, from the slides)", 14, color=GREY_B).move_to([-6.9, 3.15, 0], aligned_edge=LEFT)
        self.lines = VGroup(*[self.code(t, 12, color=WHITE if key else GREY_B) for t, key in DOCKERFILE])
        for k, l in enumerate(self.lines):
            l.move_to([-6.9, 2.75 - 0.36 * k, 0], aligned_edge=LEFT)
        self.add(head, self.lines)

        y, self.slabs, ys = self.stack_base, {}, {}
        for key in ORDER:
            ys[key] = y
            self.slabs[key] = self.slab(key, y)
            y += LAYERS[key][2]
        self.top = y
        cfg_head = self.label("image config, no files", 14, color=GREY_B).move_to([3.55, 2.95, 0], aligned_edge=LEFT)
        cfg_rows = VGroup()

        # ---- 1: build
        self.caption("An image is built from a Dockerfile, one instruction after the other", 4.5)
        self.caption("Every instruction that changes files adds a layer: the files it added or changed", 5.5)
        hl = None
        for k, (text, key) in enumerate(DOCKERFILE):
            r = self.mark_line(k)
            anims = [FadeIn(r)] if hl is None else [Transform(hl, r)]
            hl = hl or r
            if key:
                anims.append(GrowFromEdge(self.slabs[key], DOWN))
            else:
                row = self.code(text, 11, color=GREY_B)
                row.next_to(cfg_rows[-1] if len(cfg_rows) else cfg_head, DOWN, 0.12, aligned_edge=LEFT)
                cfg_rows.add(row)
                anims.append(FadeIn(row, shift=RIGHT * 0.1))
                if len(cfg_rows) == 1:
                    anims.append(FadeIn(cfg_head))
            self.play(*anims, run_time=0.8)
            if k == 0:
                self.caption("FROM: the layers of the base image, here python:3.13-slim, one slab in the picture", 5.5)
                self.finish_caption()
            if k == 2:
                self.caption("WORKDIR, VOLUME, USER, EXPOSE, CMD only set metadata: no layer of files", 5.5)
                self.finish_caption()
            self.wait(0.3)
        self.play(FadeOut(hl))
        self.caption("The layers are read-only, and identified by a hash of their content", 4.5)
        self.finish_caption()

        # ---- 1b: rebuild
        edit = self.label("edited", 13, color=HPIORANGE).next_to(self.lines[4], RIGHT, 0.2)
        self.caption("You change app.py and build again", 3.5)
        self.play(FadeIn(edit, scale=1.3), Indicate(self.lines[4], color=HPIORANGE))
        self.finish_caption()
        self.caption("Docker reuses each layer whose instruction and inputs are unchanged: the build cache", 5.5)
        notes = []
        rebuilt = False
        for k, (text, key) in enumerate(DOCKERFILE):
            if not key:
                continue
            rebuilt = rebuilt or key == "app"
            r = self.mark_line(k, HPIORANGE if rebuilt else HPIGREEN)
            n = self.side_note(key, "rebuilt" if rebuilt else "cached", HPIORANGE if rebuilt else HPIGREEN)
            notes += [r, n]
            anims = [FadeIn(r), FadeIn(n)]
            if rebuilt:
                anims.append(Indicate(self.slabs[key][0], color=HPIORANGE, scale_factor=1.03))
            self.play(*anims, run_time=0.7)
            if key == "app":
                self.caption("COPY app.py has new input: a new layer. Every layer above it is built anew as well", 6)
                self.finish_caption()
        self.caption("So the Dockerfile puts rarely changing steps first: dependencies before the code", 5.5)
        self.finish_caption()
        self.play(*[FadeOut(m) for m in notes], FadeOut(edit))

        # ---- 2: containers
        self.caption("Now three containers start from this image", 3.5)
        self.rws = [self.rw_slab(k) for k in range(3)]
        self.play(LaggedStart(*[FadeIn(r, shift=DOWN * 0.15) for r in self.rws], lag_ratio=0.3))
        self.caption("Each gets only a thin writable layer on top. The read-only layers below are shared", 5.5)
        disk = VGroup(self.label("disk used", 14, color=GREY_B),
                      self.label("image, once: ~135 MB", 15, color=WHITE),
                      self.label("3 writable layers: a few KB", 15, color=WHITE),
                      self.label("3 full copies would be ~405 MB", 14, color=GREY_B)).arrange(DOWN, aligned_edge=LEFT, buff=0.1)
        disk.move_to([3.55, 0.3, 0], aligned_edge=UL)
        self.play(FadeIn(disk))
        self.caption("Starting a container copies nothing: it starts in a fraction of a second", 5)
        self.finish_caption()

        # ---- 3: OverlayFS
        rows = [("/usr/local/…/flask/", WHITE), ("/app/app.py", WHITE), ("/app/templates/index.html", WHITE),
                ("/app/templates/old.html", WHITE), ("/app/data/", WHITE)]
        v1 = self.view("container 1", rows)
        self.caption("The container sees one merged file tree. OverlayFS puts the layers on top of each other", 6)
        self.play(FadeOut(cfg_head), FadeOut(cfg_rows), FadeIn(v1))
        self.finish_caption()
        self.caption("Reading /app/app.py: search from the top layer down. The first layer that has the file wins", 6)
        mk, what = self.lookup(0, "app", "read app.py")
        self.play(Indicate(v1[1][1], color=HPIGREEN))
        self.finish_caption()
        self.unmark("app", mk, what)

        self.caption("Container 1 changes templates/index.html. The file is in a read-only layer", 5.5)
        mk, what = self.lookup(0, "tmpl", "write index.html")
        chip = self.chip("index.html").move_to(self.slabs["tmpl"][0].get_center() + RIGHT * 0.9)
        self.play(FadeIn(chip))
        self.finish_caption()
        self.caption("Copy-up: first the whole file is copied into the container's writable layer, then changed there", 6.5)
        rw0 = self.rws[0][0]
        self.play(chip.animate.scale(0.9).move_to(rw0), run_time=1.2)
        changed = self.chip("index.html*", HPIORANGE).scale(0.9).move_to(rw0)
        self.play(Transform(chip, changed),
                  Transform(v1[1][2], self.code("/app/templates/index.html*", 12, color=HPIORANGE)
                            .move_to(v1[1][2], aligned_edge=LEFT)))
        self.unmark("tmpl", mk, what)
        self.caption("Containers 2 and 3 still see the original: the lower layer has not changed", 5)
        self.finish_caption()

        self.caption("Container 2 deletes templates/old.html. The read-only layer cannot change", 5)
        v2 = self.view("container 2", rows)
        self.play(FadeOut(v1), FadeIn(v2))
        wo = self.chip("old.html", HPIRED).scale(0.9).move_to(self.rws[1][0])
        strike = Line(wo.get_left(), wo.get_right(), color=HPIRED, stroke_width=2.5)
        self.finish_caption()
        self.caption("Instead, a whiteout entry in its writable layer hides the file from container 2", 5.5)
        self.play(FadeIn(wo), Create(strike))
        gone = v2[1][3]
        self.play(gone.animate.set_opacity(0.3), Create(Line(gone.get_left(), gone.get_right(), color=HPIRED, stroke_width=2)))
        self.finish_caption()
        self.caption("The image is unchanged; the deleted file still takes space in its layer", 4.5)
        self.finish_caption()

        # ---- volume
        vol_box = RoundedRectangle(corner_radius=0.08, width=3.3, height=1.05, stroke_color=HPITEAL, stroke_width=2.5)
        vol_box.move_to([5.2, -1.75, 0])
        vol_head = self.label('volume for /app/data  (VOLUME ["/app/data"])', 12, color=HPITEAL).next_to(vol_box, UP, 0.08)
        self.play(FadeOut(disk))
        self.caption("The writable layer goes away with its container. Data to keep belongs in a volume", 5.5)
        self.play(Create(vol_box), FadeIn(vol_head))
        db = self.chip("items.db", HPITEAL).move_to(self.rws[0][0].get_center() + UP * 0.6)
        self.play(FadeIn(db, scale=1.3))
        self.play(db.animate.move_to(vol_box), run_time=1.2)
        self.finish_caption()
        self.caption("Container 1 is removed: its writable layer, with its index.html, is gone. items.db stays", 6)
        self.play(FadeOut(self.rws[0]), FadeOut(chip))
        self.play(Indicate(db, color=HPITEAL))
        self.finish_caption()

        # ---- shipping
        here = self.label("on the host already", 13, color=HPIGREEN).next_to(self.slabs["base"], DOWN, 0.1)
        pulled = self.label("pulled: ~15 MB", 13, color=HPIYELLOW).next_to(self.slabs["app"], RIGHT, 0.15)
        brace = Brace(VGroup(*[self.slabs[k][0] for k in ORDER[1:]]), RIGHT, color=HPIYELLOW).shift(RIGHT * 0.0)
        pulled.next_to(brace, RIGHT, 0.1)
        self.caption("Shipping works by layer too: a host that has python:3.13-slim pulls only the layers above", 6)
        self.play(FadeIn(here), self.slabs["base"][0].animate.set_fill(HPIGREEN, opacity=0.35))
        self.play(GrowFromCenter(brace), FadeIn(pulled))
        self.finish_caption()
        self.caption("Layers make images cheap to store, to ship and to start", 4.5)
        self.finish_caption()
        self.wait(1.5)
