"""Rasterising an APT character: display order, settled states, colour transforms, textured
fills sampled through their uv matrix. A synthetic movie and atlas, no game files."""

import io

import pytest

pytest.importorskip("PIL", reason="the [apt]/[ui] extra (Pillow) is not installed")
pytest.importorskip("pyBIG", reason="the [apt]/[ui] extra (pyBIG) is not installed")
from xml.etree import ElementTree as ET  # noqa: E402

from PIL import Image  # noqa: E402 - after the importorskip guards

from sage_apt.geometry import Fill  # noqa: E402
from sage_apt.imagemap import parse_image_map  # noqa: E402
from sage_apt.raster import rasterize_character, settled_items  # noqa: E402
from sage_apt.textures import AptTextureResolver  # noqa: E402

SQUARE = [(0.0, 0.0, 10.0, 0.0, 10.0, 10.0), (0.0, 0.0, 10.0, 10.0, 0.0, 10.0)]
RED, BLUE, GREEN = (255, 0, 0, 255), (0, 0, 255, 255), (0, 255, 0, 255)


class _StubSource:
    def __init__(self, name: str, image: Image.Image) -> None:
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        self._data = {name: buffer.getvalue()}

    def texture_bytes(self, texture):
        return self._data.get(str(texture))


def _place(depth, character, name="", tx=0, ty=0, alpha=255, scale=1.0, move=False):
    flags = "Move|HasColorTransform" if move else "HasCharacter|HasMatrix|HasColorTransform"
    named = f'<poname name="{name}"/>' if name else ""
    flags += "|HasName" if name else ""
    return (
        f'<placeobject depth="{depth}" character="{character}" rotm00="{scale}" rotm01="0"'
        f' rotm10="0" rotm11="{scale}" tx="{tx}" ty="{ty}" red="255" green="255" blue="255"'
        f' alpha="{alpha}"><poflags value="{flags}"/>{named}</placeobject>'
    )


# Sprite 3: `_a` fades a green square in over two frames, with a twin scaled to nothing and a
# second square 20 units right; `_b` swaps in the atlas square at half alpha.
MOVIE = f"""<aptdata>
  <movieclip><frames><frame id="0"/></frames></movieclip>
  <shape id="1" geometry="1" left="0" top="0" right="10" bottom="10"/>
  <shape id="2" geometry="2" left="0" top="0" right="10" bottom="10"/>
  <sprite id="3"><frames>
    <frame id="0"><framelabel label="_a" frame="0"/>{_place(1, 1, "green", alpha=0)}
      {_place(2, 1, "other", tx=20)}{_place(3, 1, "hidden", tx=40, scale=0)}</frame>
    <frame id="1">{_place(1, -1, alpha=255, move=True)}</frame>
    <frame id="2"><framelabel label="_b" frame="2"/><removeobject depth="1"/>
      <removeobject depth="2"/>{_place(4, 2, "art", alpha=128)}</frame>
  </frames></sprite>
</aptdata>"""


@pytest.fixture
def movie():
    atlas = Image.new("RGBA", (8, 8), BLUE)
    atlas.paste(Image.new("RGBA", (4, 8), RED), (0, 0))
    geometry = {
        1: [Fill("solid", GREEN, list(SQUARE))],
        # 10 units onto the 8-pixel atlas.
        2: [Fill("textured", (255,) * 4, list(SQUARE), image_id=1, matrix=(0.8, 0, 0, 0.8, 0, 0))],
    }
    textures = AptTextureResolver(
        "Test", parse_image_map(""), _StubSource("apt_Test_1", atlas), geometry
    )
    return ET.fromstring(MOVIE), textures


def test_a_state_is_drawn_once_its_fade_has_run(movie):
    root, textures = movie
    raster = rasterize_character(root, 3, textures, labels={3: "_a"}, supersample=1)
    assert raster is not None
    assert raster.origin == (0, 0)
    assert raster.image.size == (30, 10)
    assert raster.image.getpixel((5, 5)) == GREEN
    assert raster.image.getpixel((25, 5)) == GREEN
    assert raster.image.getpixel((15, 5))[3] == 0


def test_settled_items_end_where_the_next_label_begins(movie):
    root, _ = movie
    sprite = root.find("sprite")
    assert {p.name: p.attrs["alpha"] for p in settled_items(sprite, "_a")}["green"] == "255"
    assert [p.name for p in settled_items(sprite, "_b")] == ["hidden", "art"]


def test_an_instance_scaled_to_nothing_is_not_drawn(movie):
    root, textures = movie
    raster = rasterize_character(root, 3, textures, labels={3: "_a"}, supersample=1)
    assert raster.image.width == 30  # the hidden square at x=40 would widen it


def test_a_textured_fill_samples_the_atlas_through_its_matrix(movie):
    root, textures = movie
    raster = rasterize_character(root, 3, textures, labels={3: "_b"}, supersample=1)
    red, blue = raster.image.getpixel((2, 5)), raster.image.getpixel((8, 5))
    assert red[:3] == RED[:3] and blue[:3] == BLUE[:3]


def test_the_colour_transform_multiplies_alpha(movie):
    root, textures = movie
    raster = rasterize_character(root, 3, textures, labels={3: "_b"}, supersample=1)
    assert raster.image.getpixel((2, 5))[3] == 128


def test_a_skipped_name_is_not_drawn_but_its_place_is_recorded(movie):
    root, textures = movie
    raster = rasterize_character(
        root, 3, textures, labels={3: "_a"}, skip_names={"green"}, supersample=1
    )
    assert raster.origin == (20, 0)
    assert raster.placements["green"] == (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def test_box_and_scale_map_apt_points_to_pixels(movie):
    root, textures = movie
    raster = rasterize_character(root, 3, textures, labels={3: "_a"}, scale=2, box=(-5, 0, 35, 10))
    assert raster.image.size == (80, 20)
    assert raster.to_pixels(5, 5) == (20, 10)
    assert raster.image.getpixel((20, 10)) == GREEN


def test_nothing_drawn_gives_none(movie):
    root, textures = movie
    assert (
        rasterize_character(root, 1, AptTextureResolver("Test", parse_image_map(""), None)) is None
    )
