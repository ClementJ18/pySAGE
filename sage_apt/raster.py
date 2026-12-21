"""Rasterise an APT character to a Pillow image with its real artwork.

The viewer draws a movie as SVG for inspection; this draws one character - a sprite in a
chosen state, typically - the way the game composes it: children in depth order, colour
transforms multiplied down the tree, textured fills sampled from the atlas through their
uv matrix. Text, button hit areas and empty placeholders are left out, so the result is the
art alone, ready to sit under text or icons laid out elsewhere.

A sprite shows the frame its state has settled on: the last frame of the label's segment (the
frame before the next label, or the sprite's last), so a fade-in has run. Edges are
anti-aliased by drawing at `supersample` times the size and scaling down.

Needs the `[apt]` extra (Pillow), like `sage_apt.textures`."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

from PIL import Image, ImageDraw

from sage_apt.geometry import Fill, Triangle, invert_matrix
from sage_apt.textures import AptTextureResolver
from sage_apt.viewer import _accumulate_to, _frame_index_map, mat_compose, po_to_local

__all__ = ["Raster", "rasterize_character", "settled_items"]

Matrix = tuple[float, float, float, float, float, float]
_IDENTITY: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


@dataclass
class Raster:
    """A rendered character. `origin` is the APT point at the image's top-left corner and
    `scale` the pixels per APT unit, so APT point (x, y) sits at
    `((x - origin[0]) * scale, (y - origin[1]) * scale)`. `placements` maps every named
    instance met on the way down (drawn or skipped) to its world matrix."""

    image: Image.Image
    origin: tuple[float, float]
    scale: float
    placements: dict[str, Matrix] = field(default_factory=dict)

    def to_pixels(self, x: float, y: float) -> tuple[float, float]:
        return ((x - self.origin[0]) * self.scale, (y - self.origin[1]) * self.scale)


@dataclass
class _Draw:
    world: Matrix
    triangles: list[Triangle]
    color: tuple[float, float, float, float]  # 0-1 multipliers, fill tint x colour transform
    atlas: Image.Image | None = None
    uv: Matrix | None = None  # local position -> atlas pixel


def settled_items(sprite: ET.Element, label: str | None):
    """The objects on `sprite`'s stage once `label` has played out: the last frame of its
    segment. Frame 0 when `label` is None or the sprite lacks it."""
    labels, frames = _frame_index_map(sprite)
    if not frames:
        return []
    if label is None or label not in labels:
        return _accumulate_to(frames, 0)
    start = labels[label]
    later = [i for i in labels.values() if i > start]
    end = min(later) - 1 if later else len(frames) - 1
    return _accumulate_to(frames, end)


def _apply(m: Matrix, x: float, y: float) -> tuple[float, float]:
    a, b, c, d, tx, ty = m
    return (a * x + c * y + tx, b * x + d * y + ty)


def _compose(parent: Matrix, child: Matrix) -> Matrix:
    return tuple(mat_compose(list(parent), list(child)))  # type: ignore[return-value]


class _Collector:
    def __init__(
        self,
        chars: dict[int, ET.Element],
        textures: AptTextureResolver,
        labels: Mapping[int, str],
        skip_names: set[str],
    ) -> None:
        self.chars = chars
        self.textures = textures
        self.labels = labels
        self.skip_names = skip_names
        self.draws: list[_Draw] = []
        self.placements: dict[str, Matrix] = {}

    def collect(
        self, char_id: int, world: Matrix, color: tuple[float, ...], name: str, depth: int
    ) -> None:
        element = self.chars.get(char_id)
        if element is None or depth > 32:
            return
        if name:
            self.placements.setdefault(name, world)
            if name in self.skip_names:
                return
        if element.tag == "shape":
            geometry = element.get("geometry")
            for fill in self.textures.shape_fills(int(geometry)) if geometry else []:
                self._add_fill(fill, world, color)
        elif element.tag == "image":
            self._add_image(int(element.get("image", char_id)), world, color)
        elif element.tag == "sprite":
            for placed in settled_items(element, self.labels.get(char_id)):
                if placed.character < 0:
                    continue
                local = tuple(po_to_local(placed))
                child = _compose(world, local)  # type: ignore[arg-type]
                if abs(child[0] * child[3] - child[1] * child[2]) < 1e-6:
                    continue  # scaled to nothing: how a movie hides an instance
                attrs = placed.attrs
                tint = tuple(
                    c * int(attrs.get(key, 255)) / 255
                    for c, key in zip(color, ("red", "green", "blue", "alpha"), strict=True)
                )
                if tint[3] <= 0:
                    continue
                self.collect(placed.character, child, tint, placed.name, depth + 1)
        # edittext, button hit areas and empty placeholders carry no art

    def _add_fill(self, fill: Fill, world: Matrix, color: tuple[float, ...]) -> None:
        tint = tuple(c * f / 255 for c, f in zip(color, fill.color, strict=True))
        if fill.kind == "solid":
            self.draws.append(_Draw(world, fill.triangles, tint))  # type: ignore[arg-type]
            return
        if fill.image_id is None or fill.matrix is None:
            return
        atlas = self.textures.atlas_image(fill.image_id)
        if atlas is not None:
            self.draws.append(_Draw(world, fill.triangles, tint, atlas, fill.matrix))  # type: ignore[arg-type]

    def _add_image(self, image_id: int, world: Matrix, color: tuple[float, ...]) -> None:
        rect = self.textures.rect_of(image_id)
        atlas = self.textures.atlas_image(image_id)
        if rect is None or atlas is None:
            return
        x, y, w, h = rect
        quad = [(0.0, 0.0, w, 0.0, w, h), (0.0, 0.0, w, h, 0.0, h)]
        self.draws.append(_Draw(world, quad, color, atlas, (1, 0, 0, 1, x, y)))  # type: ignore[arg-type]


def _bounds(draws: Iterable[_Draw]) -> tuple[float, float, float, float] | None:
    xs: list[float] = []
    ys: list[float] = []
    for draw in draws:
        for tri in draw.triangles:
            for i in range(0, 6, 2):
                x, y = _apply(draw.world, tri[i], tri[i + 1])
                xs.append(x)
                ys.append(y)
    if not xs:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def _paint(canvas: Image.Image, draw: _Draw, to_canvas: Matrix) -> None:
    full = _compose(to_canvas, draw.world)
    points = [[_apply(full, tri[i], tri[i + 1]) for i in range(0, 6, 2)] for tri in draw.triangles]
    xs = [p[0] for poly in points for p in poly]
    ys = [p[1] for poly in points for p in poly]
    left, top = max(0, int(min(xs))), max(0, int(min(ys)))
    right, bottom = min(canvas.width, int(max(xs)) + 2), min(canvas.height, int(max(ys)) + 2)
    if right <= left or bottom <= top:
        return
    size = (right - left, bottom - top)
    mask = Image.new("L", size, 0)
    pen = ImageDraw.Draw(mask)
    for poly in points:
        pen.polygon([(x - left, y - top) for x, y in poly], fill=255)
    r, g, b, a = draw.color
    if draw.atlas is None or draw.uv is None:
        layer = Image.new("RGBA", size, tuple(round(c * 255) for c in (r, g, b, 1.0)))
        alpha = mask.point(lambda v: round(v * a))
    else:
        # Each layer pixel back to local position, then through the fill's uv matrix.
        inverse = invert_matrix(full)
        if inverse is None:
            return
        to_uv = _compose(draw.uv, _compose(inverse, (1, 0, 0, 1, left, top)))
        ua, ub, uc, ud, utx, uty = to_uv
        layer = draw.atlas.transform(
            size,
            Image.Transform.AFFINE,
            (ua, uc, utx, ub, ud, uty),
            resample=Image.Resampling.BILINEAR,
        )
        if (r, g, b) != (1.0, 1.0, 1.0):
            bands = layer.split()
            layer = Image.merge(
                "RGBA",
                [
                    *(
                        band.point(lambda v, k=k: round(v * k))
                        for band, k in zip(bands[:3], (r, g, b), strict=True)
                    ),
                    bands[3],
                ],
            )
        alpha = Image.composite(layer.getchannel("A"), Image.new("L", size, 0), mask)
        if a < 1.0:
            alpha = alpha.point(lambda v: round(v * a))
    layer.putalpha(alpha)
    canvas.alpha_composite(layer, (left, top))


def rasterize_character(
    root: ET.Element,
    char_id: int,
    textures: AptTextureResolver,
    *,
    labels: Mapping[int, str] | None = None,
    skip_names: Iterable[str] = (),
    scale: float = 1.0,
    box: tuple[float, float, float, float] | None = None,
    supersample: int = 4,
) -> Raster | None:
    """Draw character `char_id` of the movie XML `root` at the origin. `labels` names the
    state each sprite (by character id) shows; `skip_names` are instance names left undrawn,
    with everything under them (their placements are still recorded). `box` is the
    (left, top, right, bottom) APT area to draw, by default everything drawn. None when
    nothing is drawn."""
    chars = {int(c.get("id", -1)): c for c in root if c.get("id") is not None}
    collector = _Collector(chars, textures, labels or {}, set(skip_names))
    collector.collect(char_id, _IDENTITY, (1.0, 1.0, 1.0, 1.0), "", 0)
    area = box or _bounds(collector.draws)
    if area is None:
        return None
    left, top, right, bottom = area
    factor = scale * supersample
    width = max(1, round((right - left) * scale))
    height = max(1, round((bottom - top) * scale))
    canvas = Image.new("RGBA", (width * supersample, height * supersample), (0, 0, 0, 0))
    to_canvas: Matrix = (factor, 0.0, 0.0, factor, -left * factor, -top * factor)
    for draw in collector.draws:
        _paint(canvas, draw, to_canvas)
    if supersample > 1:
        # Premultiplied, so transparent pixels' colour does not bleed into the edges.
        canvas = canvas.convert("RGBa").resize((width, height), Image.Resampling.LANCZOS)
        canvas = canvas.convert("RGBA")
    return Raster(canvas, (left, top), scale, collector.placements)
