"""A software renderer for a `Scene`: draws it to an RGBA image with numpy, no GPU, display or Qt,
so it runs on any thread and in tests. It draws what `viewport.py` draws - opaque meshes, then
translucent ones by `sort_level` with depth writes off, back faces culled unless a mesh is
two-sided, textures sampled with `GL_REPEAT` and the V axis flipped as OpenGL's bottom-left
origin flips it - plus the three material flags the viewport leaves out: alpha test, additive
blending and unlit meshes.

The camera is orthographic and orbits the model's vertical (+Z) axis: `azimuth` 0 looks from +X
towards -X, `elevation` tilts it down onto the model. The light follows the camera, so every
angle of a turntable is lit the same way. The background is transparent.

`skin_arrays` is the CPU linear blend skinning pose playback uses (the viewport re-skins with it
too); `posed_meshes` applies a `Pose` to a whole scene with it.

Needs numpy (the `w3d-view` extra); Pillow only to decode textures (`decode_texture`)."""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from sage_w3d.render.pose import Pose
from sage_w3d.render.scene import RenderMesh, Scene
from sage_w3d.render.textures import decode_texture

__all__ = [
    "FRAME_MARGIN",
    "Camera",
    "PosedMesh",
    "Turntable",
    "bounds_center",
    "posed_meshes",
    "projected_bounds",
    "render",
    "skin_arrays",
    "turntable",
]

_AMBIENT = 0.55
_DIFFUSE = 0.75
# The light, in camera space (right, up, towards the camera): above, left and in front.
_LIGHT = (-0.45, 0.6, 0.66)
_ALPHA_TEST = 0.5


def skin_arrays(
    local_positions: np.ndarray,
    local_normals: np.ndarray,
    bone_indices: np.ndarray,
    bone_weights: np.ndarray,
    matrices: np.ndarray,
    local_positions_2: np.ndarray | None = None,
    local_normals_2: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Linear blend skinning for every vertex at once: `p = w0*(B[i0] @ v) + w1*(B[i1] @ v2)`.
    Each slot transforms its own copy of the vertex - `local_positions` (`VERTICES`, first-bone
    space) by slot 0's bone, `local_positions_2` (`VERTICES_2`, extra-bone space) by slot 1's -
    because a two-bone W3D vertex is stored once per bone; left out, the second copy is the
    first. Positions take the full `4x4` (rotation and translation), normals its rotation block
    only, then are renormalized. A row with `w0 + w1 == 0` (`MeshSkin`'s "no valid influence"
    convention) stays at its local position - the same fallback `scene._skin_vertex` bakes into
    the rest pose. Position/normal arrays are `(N, 3)`, `bone_indices`/`bone_weights` are
    `(N, 2)` - `MeshSkin`'s flat per-vertex arrays reshaped for numpy; `matrices` is `(P, 4, 4)`,
    one row-major matrix per hierarchy pivot (`Pose.world_matrices` as an array)."""
    if local_positions_2 is None:
        local_positions_2 = local_positions
    if local_normals_2 is None:
        local_normals_2 = local_normals
    bone0 = matrices[bone_indices[:, 0]]  # (N, 4, 4)
    bone1 = matrices[bone_indices[:, 1]]
    weight0, weight1 = bone_weights[:, 0:1], bone_weights[:, 1:2]

    positions = (
        np.einsum("nij,nj->ni", bone0[:, :3, :3], local_positions) + bone0[:, :3, 3]
    ) * weight0 + (
        np.einsum("nij,nj->ni", bone1[:, :3, :3], local_positions_2) + bone1[:, :3, 3]
    ) * weight1
    normals = (
        np.einsum("nij,nj->ni", bone0[:, :3, :3], local_normals) * weight0
        + np.einsum("nij,nj->ni", bone1[:, :3, :3], local_normals_2) * weight1
    )

    no_influence = (bone_weights[:, 0] + bone_weights[:, 1]) <= 0.0
    if np.any(no_influence):
        positions[no_influence] = local_positions[no_influence]
        normals[no_influence] = local_normals[no_influence]

    lengths = np.linalg.norm(normals, axis=1, keepdims=True)
    safe_lengths = np.where(lengths == 0.0, 1.0, lengths)  # a zero-length normal divides by 1
    normals = normals / safe_lengths

    return positions.astype(np.float32), normals.astype(np.float32)


@dataclass(frozen=True, slots=True)
class PosedMesh:
    """A `RenderMesh` with the positions and normals to draw it at, as `(N, 3)` arrays, and
    whether the pose shows it."""

    mesh: RenderMesh
    positions: np.ndarray
    normals: np.ndarray
    visible: bool = True


def _array(values: Sequence[float], width: int, dtype: type = np.float32) -> np.ndarray:
    return np.asarray(values, dtype=dtype).reshape(-1, width)


def posed_meshes(scene: Scene, pose: Pose | None = None) -> list[PosedMesh]:
    """The scene's meshes at `pose`, or at rest when it is None. A mesh without skin data (no
    skeleton resolved) stays at rest; a rigid mesh is hidden while the pose hides its bone."""
    if pose is None:
        return [PosedMesh(m, _array(m.positions, 3), _array(m.normals, 3)) for m in scene.meshes]
    matrices = np.array(pose.world_matrices, dtype=np.float32)
    posed: list[PosedMesh] = []
    for mesh in scene.meshes:
        skin = mesh.skin
        if skin is None:
            posed.append(PosedMesh(mesh, _array(mesh.positions, 3), _array(mesh.normals, 3)))
            continue
        positions, normals = skin_arrays(
            _array(skin.local_positions, 3),
            _array(skin.local_normals, 3),
            _array(skin.bone_indices, 2, np.int32),
            _array(skin.bone_weights, 2),
            matrices,
            _array(skin.local_positions_2, 3),
            _array(skin.local_normals_2, 3),
        )
        bone = mesh.rigid_bone
        visible = (
            bone is None or not 0 <= bone < len(pose.pivot_visible) or pose.pivot_visible[bone]
        )
        posed.append(PosedMesh(mesh, positions, normals, visible))
    return posed


@dataclass(frozen=True, slots=True)
class Camera:
    """An orthographic view: `azimuth` and `elevation` in degrees, `center` the world point at
    the middle of the image and `scale` image pixels per world unit."""

    azimuth: float
    elevation: float
    center: tuple[float, float, float]
    scale: float

    def axes(self) -> np.ndarray:
        """The camera's right, up and towards-the-camera axes in world space, as rows."""
        a, e = math.radians(self.azimuth), math.radians(self.elevation)
        return np.array(
            [
                (-math.sin(a), math.cos(a), 0.0),
                (-math.sin(e) * math.cos(a), -math.sin(e) * math.sin(a), math.cos(e)),
                (math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)),
            ],
            dtype=np.float64,
        )


class _Textures:
    """Decoded textures by name, as `(H, W, 4)` float arrays in 0..1, flipped so row 0 is V=0."""

    def __init__(self, lookup: Callable[[str], bytes | None]) -> None:
        self._lookup = lookup
        self._cache: dict[str, np.ndarray | None] = {}

    def get(self, name: str | None) -> np.ndarray | None:
        if not name:
            return None
        key = name.lower()
        if key not in self._cache:
            data = self._lookup(name)
            image: np.ndarray | None = None
            if data is not None:
                try:
                    width, height, rgba = decode_texture(data)
                except (OSError, ValueError):  # a texture Pillow cannot read draws untextured
                    rgba = b""
                if rgba:
                    pixels = np.frombuffer(rgba, dtype=np.uint8).reshape(height, width, 4)
                    image = np.flipud(pixels).astype(np.float32) / 255.0
            self._cache[key] = image
        return self._cache[key]


def _sample(texture: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Bilinear samples of `texture` at texture coordinates `u`, `v`, wrapping (`GL_REPEAT`)."""
    height, width = texture.shape[:2]
    x = u * width - 0.5
    y = v * height - 0.5
    x0 = np.floor(x)
    y0 = np.floor(y)
    fx = (x - x0)[:, None]
    fy = (y - y0)[:, None]
    x0i = x0.astype(np.int64) % width
    y0i = y0.astype(np.int64) % height
    x1i = (x0i + 1) % width
    y1i = (y0i + 1) % height
    top = texture[y0i, x0i] * (1 - fx) + texture[y0i, x1i] * fx
    bottom = texture[y1i, x0i] * (1 - fx) + texture[y1i, x1i] * fx
    return top * (1 - fy) + bottom * fy


class _Canvas:
    """Premultiplied colour, coverage and depth buffers of one image."""

    def __init__(self, width: int, height: int) -> None:
        self.width = width
        self.height = height
        self.color = np.zeros((height, width, 3), dtype=np.float32)
        self.alpha = np.zeros((height, width), dtype=np.float32)
        self.depth = np.full((height, width), -np.inf, dtype=np.float32)

    def image(self) -> np.ndarray:
        """The canvas as straight-alpha RGBA bytes, `(H, W, 4)` uint8."""
        alpha = np.clip(self.alpha, 0.0, 1.0)
        safe = np.where(alpha > 0.0, alpha, 1.0)[..., None]
        rgb = np.clip(self.color / safe, 0.0, 1.0)
        out = np.concatenate([rgb, alpha[..., None]], axis=2)
        return (out * 255.0 + 0.5).astype(np.uint8)


def _draw_mesh(
    canvas: _Canvas,
    posed: PosedMesh,
    camera: Camera,
    textures: _Textures,
    translucent_pass: bool,
) -> None:
    mesh = posed.mesh
    if not posed.visible or not mesh.indices:
        return
    axes = camera.axes()
    relative = posed.positions.astype(np.float64) - np.asarray(camera.center)
    view = relative @ axes.T  # (N, 3): right, up, towards the camera
    screen_x = view[:, 0] * camera.scale + canvas.width / 2
    screen_y = canvas.height / 2 - view[:, 1] * camera.scale
    depth = view[:, 2]
    normals = posed.normals.astype(np.float64) @ axes.T  # camera space
    light = np.asarray(_LIGHT) / np.linalg.norm(_LIGHT)

    texture = textures.get(mesh.texture) if mesh.uvs is not None else None
    uvs = _array(mesh.uvs, 2) if texture is not None and mesh.uvs is not None else None
    base = np.asarray(mesh.color, dtype=np.float32)

    triangles = np.asarray(mesh.indices, dtype=np.int64).reshape(-1, 3)
    triangles = triangles[(triangles < len(screen_x)).all(axis=1)]
    for a, b, c in triangles:
        x0, y0, x1, y1, x2, y2 = (
            screen_x[a],
            screen_y[a],
            screen_x[b],
            screen_y[b],
            screen_x[c],
            screen_y[c],
        )
        # Twice the signed area with y pointing down: negative is counter-clockwise on screen,
        # OpenGL's front face.
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if area == 0.0 or (area > 0.0 and not mesh.two_sided):
            continue
        left = max(int(math.floor(min(x0, x1, x2))), 0)
        right = min(int(math.ceil(max(x0, x1, x2))), canvas.width - 1)
        top = max(int(math.floor(min(y0, y1, y2))), 0)
        bottom = min(int(math.ceil(max(y0, y1, y2))), canvas.height - 1)
        if left > right or top > bottom:
            continue
        px, py = np.meshgrid(
            np.arange(left, right + 1, dtype=np.float64) + 0.5,
            np.arange(top, bottom + 1, dtype=np.float64) + 0.5,
        )
        w0 = ((x1 - px) * (y2 - py) - (x2 - px) * (y1 - py)) / area
        w1 = ((x2 - px) * (y0 - py) - (x0 - px) * (y2 - py)) / area
        w2 = 1.0 - w0 - w1
        inside = (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
        if not inside.any():
            continue
        rows, cols = np.nonzero(inside)
        rows += top
        cols += left
        w0, w1, w2 = w0[inside], w1[inside], w2[inside]
        z = w0 * depth[a] + w1 * depth[b] + w2 * depth[c]
        closer = z > canvas.depth[rows, cols]
        if not closer.any():
            continue
        rows, cols, z = rows[closer], cols[closer], z[closer]
        w0, w1, w2 = w0[closer, None], w1[closer, None], w2[closer, None]

        if uvs is not None and texture is not None:
            uv = w0 * uvs[a] + w1 * uvs[b] + w2 * uvs[c]
            texel = _sample(texture, uv[:, 0], uv[:, 1])
            rgb, alpha = texel[:, :3], texel[:, 3]
        else:
            rgb = np.broadcast_to(base[:3], (len(rows), 3))
            alpha = np.full(len(rows), base[3], dtype=np.float32)

        if mesh.alpha_test:
            keep = alpha >= _ALPHA_TEST
            rows, cols, z, rgb = rows[keep], cols[keep], z[keep], rgb[keep]
            w0, w1, w2 = w0[keep], w1[keep], w2[keep]
            alpha = np.ones(len(rows), dtype=np.float32)
        if not len(rows):
            continue

        if not mesh.unlit:
            normal = w0 * normals[a] + w1 * normals[b] + w2 * normals[c]
            normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
            # A face seen from behind (a two-sided cape) is lit from its visible side.
            normal *= np.where(normal[:, 2:3] < 0.0, -1.0, 1.0)
            shade = _AMBIENT + _DIFFUSE * np.clip(normal @ light, 0.0, 1.0)
            rgb = np.clip(rgb * shade[:, None], 0.0, 1.0)

        if not translucent_pass:
            canvas.color[rows, cols] = rgb
            canvas.alpha[rows, cols] = 1.0
            canvas.depth[rows, cols] = z
        elif mesh.additive:
            canvas.color[rows, cols] += rgb * alpha[:, None]
            glow = rgb.max(axis=1) * alpha
            canvas.alpha[rows, cols] = np.minimum(1.0, canvas.alpha[rows, cols] + glow)
        else:
            behind = 1.0 - alpha
            canvas.color[rows, cols] = (
                rgb * alpha[:, None] + canvas.color[rows, cols] * behind[:, None]
            )
            canvas.alpha[rows, cols] = alpha + canvas.alpha[rows, cols] * behind


def render(
    meshes: Sequence[PosedMesh],
    camera: Camera,
    size: tuple[int, int],
    textures: Callable[[str], bytes | None],
    supersample: int = 2,
) -> np.ndarray:
    """The meshes seen through `camera` as a `(height, width, 4)` uint8 straight-alpha RGBA
    image of `size` (width, height). `textures` returns a texture's file bytes by name, or None
    to draw the mesh in its material colour. Each pixel averages `supersample` squared samples."""
    return _render(meshes, camera, size, _Textures(textures), supersample)


def _render(
    meshes: Sequence[PosedMesh],
    camera: Camera,
    size: tuple[int, int],
    textures: _Textures,
    supersample: int,
) -> np.ndarray:
    factor = max(1, supersample)
    width, height = size
    canvas = _Canvas(width * factor, height * factor)
    big = Camera(camera.azimuth, camera.elevation, camera.center, camera.scale * factor)
    opaque = [p for p in meshes if not p.mesh.translucent and not p.mesh.additive]
    blended = sorted(
        (p for p in meshes if p.mesh.translucent or p.mesh.additive),
        key=lambda p: p.mesh.sort_level,
    )
    for posed in opaque:
        _draw_mesh(canvas, posed, big, textures, translucent_pass=False)
    for posed in blended:
        _draw_mesh(canvas, posed, big, textures, translucent_pass=True)
    if factor == 1:
        return canvas.image()
    # Average premultiplied colour and coverage, so edges fade into the transparent background.
    color = canvas.color.reshape(height, factor, width, factor, 3).mean(axis=(1, 3))
    alpha = canvas.alpha.reshape(height, factor, width, factor).mean(axis=(1, 3))
    small = _Canvas(width, height)
    small.color, small.alpha = color, alpha
    return small.image()


@dataclass(frozen=True, slots=True)
class Turntable:
    """The frames of one orbit, all framed alike, each `(height, width, 4)` uint8 RGBA."""

    frames: list[np.ndarray]
    size: tuple[int, int]
    elevation: float


def projected_bounds(
    meshes: Sequence[PosedMesh],
    azimuths: Sequence[float],
    elevation: float,
    center: Sequence[float],
) -> tuple[float, float, float]:
    """How far the visible meshes reach from `center` in the image, in world units, over every
    azimuth: to either side, up and down."""
    points = np.concatenate([p.positions for p in meshes if p.visible and len(p.positions)])
    relative = points.astype(np.float64) - np.asarray(center, dtype=np.float64)
    side = up = down = 1e-6
    for azimuth in azimuths:
        axes = Camera(azimuth, elevation, (0.0, 0.0, 0.0), 1.0).axes()
        view = relative @ axes[:2].T
        side = max(side, float(np.abs(view[:, 0]).max()))
        up = max(up, float(view[:, 1].max()))
        down = max(down, float(-view[:, 1].min()))
    return side, up, down


def bounds_center(meshes: Sequence[PosedMesh]) -> tuple[float, float, float]:
    """The centre of the visible meshes' bounding box."""
    points = np.concatenate([p.positions for p in meshes if p.visible and len(p.positions)])
    center = (points.min(axis=0) + points.max(axis=0)) / 2.0
    return float(center[0]), float(center[1]), float(center[2])


FRAME_MARGIN = 0.94  # the share of the image the model's widest extent fills


def _framing(
    meshes: Sequence[PosedMesh], azimuths: Sequence[float], elevation: float, size: tuple[int, int]
) -> tuple[tuple[float, float, float], float]:
    """The centre and scale that keep the model inside the image at every azimuth: the model's
    projected extent is measured at each angle about a fixed centre, and the widest wins."""
    center = bounds_center(meshes)
    side, up, down = projected_bounds(meshes, azimuths, elevation, center)
    width, height = size
    scale = FRAME_MARGIN * min(width / (2 * side), height / (2 * max(up, down)))
    return center, scale


def turntable(
    meshes: Sequence[PosedMesh],
    frames: int,
    size: tuple[int, int],
    textures: Callable[[str], bytes | None],
    elevation: float = 15.0,
    start_azimuth: float = 0.0,
    supersample: int = 2,
    progress: Callable[[int, int], None] | None = None,
    framing: tuple[Sequence[float], float] | None = None,
) -> Turntable:
    """`frames` images of the model orbited once, `360 / frames` degrees apart, starting at
    `start_azimuth`. The model keeps one centre and scale throughout, so it turns in place:
    `framing` (centre, pixels per world unit) when given, else the one that fits it.
    `progress(done, total)` is called after each frame."""
    if frames < 1:
        raise ValueError("a turntable needs at least one frame")
    step = 360.0 / frames
    azimuths = [start_azimuth + i * step for i in range(frames)]
    visible = [p for p in meshes if p.visible and len(p.positions)]
    if not visible:
        empty = np.zeros((size[1], size[0], 4), dtype=np.uint8)
        return Turntable([empty.copy() for _ in azimuths], size, elevation)
    if framing is None:
        center, scale = _framing(visible, azimuths, elevation, size)
    else:
        center = (float(framing[0][0]), float(framing[0][1]), float(framing[0][2]))
        scale = framing[1]
    cache = _Textures(textures)
    images: list[np.ndarray] = []
    for index, azimuth in enumerate(azimuths):
        camera = Camera(azimuth, elevation, center, scale)
        images.append(_render(visible, camera, size, cache, supersample))
        if progress is not None:
            progress(index + 1, frames)
    return Turntable(images, size, elevation)
