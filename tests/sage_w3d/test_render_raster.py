"""Data-free tests for `sage_w3d.render.raster`: CPU skinning, and the software renderer on small
synthetic meshes - coverage, culling, depth, textures, alpha test and turntable framing."""

import io
import math

import pytest

np = pytest.importorskip("numpy", reason="the [w3d-view] extra (numpy) is not installed")
Image = pytest.importorskip("PIL.Image", reason="the [w3d-view] extra (Pillow) is not installed")

from sage_w3d.render.raster import (  # noqa: E402 - after the importorskip guard
    Camera,
    PosedMesh,
    render,
    skin_arrays,
    turntable,
)
from sage_w3d.render.scene import RenderMesh  # noqa: E402 - after the importorskip guard

_SIZE = (32, 32)


def _no_textures(_name: str) -> bytes | None:
    return None


def _quad(
    x: float = 0.0,
    color: tuple[float, float, float, float] = (1.0, 0.0, 0.0, 1.0),
    facing_camera: bool = True,
    two_sided: bool = False,
    texture: str | None = None,
    alpha_test: bool = False,
    translucent: bool = False,
) -> PosedMesh:
    """A 2x2 square in the plane `X = x`, facing +X (towards a camera at azimuth 0) when wound
    counter-clockwise as that camera sees it."""
    positions = [(x, -1.0, -1.0), (x, 1.0, -1.0), (x, 1.0, 1.0), (x, -1.0, 1.0)]
    indices = [0, 1, 2, 0, 2, 3] if facing_camera else [0, 2, 1, 0, 3, 2]
    mesh = RenderMesh(
        name="quad",
        positions=[c for p in positions for c in p],
        normals=[1.0, 0.0, 0.0] * 4,
        uvs=[0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 1.0],
        indices=indices,
        texture=texture,
        color=color,
        two_sided=two_sided,
        translucent=translucent,
        sort_level=0,
        alpha_test=alpha_test,
        unlit=True,
    )
    return PosedMesh(mesh, np.array(positions, dtype=np.float32), np.tile([1.0, 0.0, 0.0], (4, 1)))


def _front_camera(scale: float = 8.0) -> Camera:
    return Camera(azimuth=0.0, elevation=0.0, center=(0.0, 0.0, 0.0), scale=scale)


def _png(pixels: list[list[tuple[int, int, int, int]]]) -> bytes:
    height, width = len(pixels), len(pixels[0])
    image = Image.new("RGBA", (width, height))
    image.putdata([p for row in pixels for p in row])
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


class TestRender:
    def test_a_quad_facing_the_camera_covers_the_middle_and_leaves_the_corners_clear(self):
        image = render([_quad()], _front_camera(), _SIZE, _no_textures)
        assert image.shape == (32, 32, 4)
        assert tuple(image[16, 16]) == (255, 0, 0, 255)
        assert image[0, 0, 3] == 0
        assert image[31, 31, 3] == 0

    def test_a_back_face_is_culled_unless_the_mesh_is_two_sided(self):
        culled = render([_quad(facing_camera=False)], _front_camera(), _SIZE, _no_textures)
        shown = render(
            [_quad(facing_camera=False, two_sided=True)], _front_camera(), _SIZE, _no_textures
        )
        assert culled[16, 16, 3] == 0
        assert shown[16, 16, 3] == 255

    def test_the_nearer_quad_hides_the_farther_one_whatever_the_draw_order(self):
        near = _quad(x=1.0, color=(0.0, 1.0, 0.0, 1.0))
        far = _quad(x=-1.0, color=(0.0, 0.0, 1.0, 1.0))
        for meshes in ([near, far], [far, near]):
            image = render(meshes, _front_camera(), _SIZE, _no_textures)
            assert tuple(image[16, 16, :3]) == (0, 255, 0)

    def test_textures_are_sampled_with_v_flipped_as_opengl_does(self):
        # V = 0 is the bottom row of the image: red there, blue on the top row.
        texture = _png([[(0, 0, 255, 255)] * 2, [(255, 0, 0, 255)] * 2])
        image = render(
            [_quad(texture="t.tga")],
            _front_camera(),
            _SIZE,
            lambda name: texture if name == "t.tga" else None,
            supersample=1,
        )
        # The quad spans rows 8 to 24; V = 0.25 and 0.75 are the texel centres.
        bottom, top = image[20, 16], image[12, 16]
        assert bottom[0] > 200 and bottom[2] < 50
        assert top[2] > 200 and top[0] < 50

    def test_alpha_test_drops_texels_below_half_opacity(self):
        texture = _png([[(0, 255, 0, 0)] * 2] * 2)
        image = render(
            [_quad(texture="t.tga", alpha_test=True)], _front_camera(), _SIZE, lambda _: texture
        )
        assert image[16, 16, 3] == 0

    def test_a_translucent_mesh_blends_over_what_is_behind_it(self):
        behind = _quad(x=-1.0, color=(0.0, 0.0, 1.0, 1.0))
        glass = _quad(x=1.0, color=(1.0, 0.0, 0.0, 0.5), translucent=True)
        image = render([glass, behind], _front_camera(), _SIZE, _no_textures)
        r, g, b, a = (int(c) for c in image[16, 16])
        assert a == 255
        assert r == pytest.approx(128, abs=2) and b == pytest.approx(128, abs=2) and g == 0

    def test_an_unreadable_texture_draws_the_mesh_untextured(self):
        image = render([_quad(texture="t.tga")], _front_camera(), _SIZE, lambda _: b"not an image")
        assert tuple(image[16, 16]) == (255, 0, 0, 255)


class TestTurntable:
    def test_every_frame_has_the_requested_size(self):
        spin = turntable([_quad(two_sided=True)], 6, (24, 20), _no_textures)
        assert len(spin.frames) == 6
        assert all(frame.shape == (20, 24, 4) for frame in spin.frames)

    def test_a_model_away_from_the_origin_is_centred(self):
        quad = _quad(two_sided=True)
        moved = PosedMesh(quad.mesh, quad.positions + np.array([0.0, 50.0, 50.0]), quad.normals)
        frame = turntable([moved], 1, _SIZE, _no_textures, elevation=0.0).frames[0]
        rows, cols = np.nonzero(frame[..., 3])
        assert rows.mean() == pytest.approx(15.5, abs=1)
        assert cols.mean() == pytest.approx(15.5, abs=1)

    def test_the_scale_holds_across_the_turn(self):
        # A flat square narrows as it turns, but its height never changes (edge on, it vanishes).
        spin = turntable([_quad(two_sided=True)], 8, _SIZE, _no_textures, elevation=0.0)
        heights = [np.nonzero(frame[..., 3].any(axis=1))[0].size for frame in spin.frames]
        assert len({height for height in heights if height}) == 1

    def test_hidden_meshes_are_left_out(self):
        quad = _quad()
        hidden = PosedMesh(quad.mesh, quad.positions, quad.normals, visible=False)
        spin = turntable([hidden], 2, _SIZE, _no_textures)
        assert all(not frame[..., 3].any() for frame in spin.frames)

    def test_it_needs_a_frame(self):
        with pytest.raises(ValueError):
            turntable([_quad()], 0, _SIZE, _no_textures)


class TestCamera:
    def test_azimuth_zero_looks_from_plus_x_with_plus_y_to_the_right(self):
        right, up, towards = Camera(0.0, 0.0, (0.0, 0.0, 0.0), 1.0).axes()
        assert right == pytest.approx([0.0, 1.0, 0.0])
        assert up == pytest.approx([0.0, 0.0, 1.0])
        assert towards == pytest.approx([1.0, 0.0, 0.0])

    def test_elevation_tilts_the_view_down_onto_the_model(self):
        _, up, towards = Camera(0.0, 30.0, (0.0, 0.0, 0.0), 1.0).axes()
        assert towards[2] == pytest.approx(math.sin(math.radians(30)))
        assert up[2] == pytest.approx(math.cos(math.radians(30)))


class TestSkinArrays:
    """The linear-blend-skinning math, on its own."""

    def test_identity_pose_reproduces_local_arrays(self):
        local_positions = np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]], dtype=np.float32)
        local_normals = np.array([[0.0, 0.0, 1.0], [1.0, 0.0, 0.0]], dtype=np.float32)
        bone_indices = np.array([[0, 0], [0, 0]], dtype=np.int32)
        bone_weights = np.array([[1.0, 0.0], [1.0, 0.0]], dtype=np.float32)
        matrices = np.stack([np.eye(4, dtype=np.float32)])

        positions, normals = skin_arrays(
            local_positions, local_normals, bone_indices, bone_weights, matrices
        )

        assert positions == pytest.approx(local_positions)
        assert normals == pytest.approx(local_normals)

    def test_translation_only_bone_moves_its_vertices(self):
        local_positions = np.array([[1.0, 0.0, 0.0]], dtype=np.float32)
        local_normals = np.array([[0.0, 0.0, 1.0]], dtype=np.float32)
        bone_indices = np.array([[0, 0]], dtype=np.int32)
        bone_weights = np.array([[1.0, 0.0]], dtype=np.float32)
        bone = np.eye(4, dtype=np.float32)
        bone[0, 3] = 5.0
        bone[1, 3] = -2.0
        matrices = np.stack([bone])

        positions, normals = skin_arrays(
            local_positions, local_normals, bone_indices, bone_weights, matrices
        )

        assert positions[0] == pytest.approx([6.0, -2.0, 0.0])
        assert normals[0] == pytest.approx([0.0, 0.0, 1.0])  # translation doesn't rotate normals

    def test_zero_weight_rows_stay_at_rest(self):
        local_positions = np.array([[3.0, 4.0, 5.0]], dtype=np.float32)
        local_normals = np.array([[0.0, 1.0, 0.0]], dtype=np.float32)
        bone_indices = np.array([[0, 0]], dtype=np.int32)
        bone_weights = np.array([[0.0, 0.0]], dtype=np.float32)
        bone = np.eye(4, dtype=np.float32)
        bone[0, 3] = 100.0  # would move the vertex a long way if it were used
        matrices = np.stack([bone])

        positions, normals = skin_arrays(
            local_positions, local_normals, bone_indices, bone_weights, matrices
        )

        assert positions[0] == pytest.approx([3.0, 4.0, 5.0])
        assert normals[0] == pytest.approx([0.0, 1.0, 0.0])

    def test_normals_stay_unit_length_after_a_rotation(self):
        local_positions = np.array([[0.0, 0.0, 0.0]], dtype=np.float32)
        local_normals = np.array([[1.0, 0.0, 0.0]], dtype=np.float32)
        bone_indices = np.array([[0, 0]], dtype=np.int32)
        bone_weights = np.array([[1.0, 0.0]], dtype=np.float32)
        angle = math.radians(37.0)
        bone = np.eye(4, dtype=np.float32)
        bone[0, 0], bone[0, 1] = math.cos(angle), -math.sin(angle)
        bone[1, 0], bone[1, 1] = math.sin(angle), math.cos(angle)
        matrices = np.stack([bone])

        _, normals = skin_arrays(
            local_positions, local_normals, bone_indices, bone_weights, matrices
        )

        assert float(np.linalg.norm(normals[0])) == pytest.approx(1.0)

    def test_second_slot_transforms_the_second_copy(self):
        # Bone 0 at the origin, bone 1 at (2, 0, 0): the world point (3, 0, 0) is (3, 0, 0) in
        # bone 0's space and (1, 0, 0) in bone 1's. Each bone must move its own copy, so a 30/70
        # split stays on the point; applying both bones to the first copy gives (4.4, 0, 0).
        local_positions = np.array([[3.0, 0.0, 0.0]], dtype=np.float32)
        local_positions_2 = np.array([[1.0, 0.0, 0.0]], dtype=np.float32)
        local_normals = np.array([[0.0, 0.0, 1.0]], dtype=np.float32)
        bone_indices = np.array([[0, 1]], dtype=np.int32)
        bone_weights = np.array([[0.3, 0.7]], dtype=np.float32)
        moved = np.eye(4, dtype=np.float32)
        moved[0, 3] = 2.0
        matrices = np.stack([np.eye(4, dtype=np.float32), moved])

        positions, normals = skin_arrays(
            local_positions,
            local_normals,
            bone_indices,
            bone_weights,
            matrices,
            local_positions_2,
            local_normals,
        )

        assert positions[0] == pytest.approx([3.0, 0.0, 0.0])
        assert normals[0] == pytest.approx([0.0, 0.0, 1.0])
