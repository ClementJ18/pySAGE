"""The W3D viewer's asset catalogue, free of Qt so it is testable without a display.

Every opened `.w3d` (and loose `.dds`/`.tga`) goes into one `AssetLibrary`, which lists what the
files hold by kind - materials, textures, meshes, skeletons, HLOD models, animations and
collision boxes - the way the original W3D Viewer's tree does, and turns any entry into a
`Prepared` view: the `Scene` to draw, the texture bytes it names and, for an animation, a
`PoseEvaluator`. Skeletons, textures and animation files a model refers to are looked up through
`ArtSources`: the opened file's own folder, the `art` folder above it, then the folders and
`.big` archives the user configured, in that order."""

import math
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from enum import Enum
from functools import partial
from pathlib import Path
from typing import Protocol

from sage_w3d.animation import Animation
from sage_w3d.chunks import W3DError
from sage_w3d.compressed_animation import CompressedAnimation
from sage_w3d.hierarchy import Hierarchy
from sage_w3d.hlod import HLOD
from sage_w3d.mesh import (
    GEOMETRY_TYPE_CAMERA_ALIGNED,
    GEOMETRY_TYPE_CAMERA_ORIENTED,
    GEOMETRY_TYPE_CAST_SHADOW,
    GEOMETRY_TYPE_HIDDEN,
    GEOMETRY_TYPE_SKIN,
    GEOMETRY_TYPE_TWO_SIDED,
    Mesh,
    ShaderMaterial,
    Texture,
    VertexMaterial,
)
from sage_w3d.objects import CollisionBox
from sage_w3d.render.math3d import Vec3
from sage_w3d.render.pose import AnimationSource, PoseEvaluator
from sage_w3d.render.scene import DirectoryResolver, RenderMesh, Scene, build_scene
from sage_w3d.render.textures import decode_texture
from sage_w3d.w3d import W3DFile, parse_w3d, parse_w3d_from_path

__all__ = [
    "MODEL_SUFFIX",
    "TEXTURE_SUFFIXES",
    "TREE_KINDS",
    "ArtSources",
    "Asset",
    "AssetKind",
    "AssetLibrary",
    "Prepared",
    "describe",
    "find_art_root",
]

MODEL_SUFFIX = ".w3d"
TEXTURE_SUFFIXES = (".dds", ".tga")
# A skeleton's name with this suffix shares the rest with its animation files.
_SKELETON_SUFFIX = "_skl"
# More candidate animation files than this for one skeleton means the prefix is too loose to
# be a single unit's animation set; stop rather than parse half the art folder.
_MAX_ANIMATION_CANDIDATES = 400


class AssetKind(Enum):
    MATERIAL = "Materials"
    TEXTURE = "Textures"
    MESH = "Mesh"
    HIERARCHY = "Hierarchy"
    HLOD = "H-LOD"
    ANIMATION = "Animation"
    BOX = "Collision boxes"


# The tree's top-level categories, in the order shown. Animations are listed under the skeleton
# and models they play on rather than on their own.
TREE_KINDS = (
    AssetKind.MATERIAL,
    AssetKind.TEXTURE,
    AssetKind.MESH,
    AssetKind.HIERARCHY,
    AssetKind.HLOD,
    AssetKind.BOX,
)

AssetChunk = (
    Mesh | Hierarchy | HLOD | Animation | CompressedAnimation | CollisionBox | VertexMaterial
)


@dataclass(frozen=True, slots=True, eq=False)
class Asset:
    """One entry of the tree. `source` is the file it came from (a path, or `archive.big:entry`);
    `model` is that file's parse and `chunk` the part of it this entry is, both `None` for a
    texture, which is looked up by `name`."""

    kind: AssetKind
    name: str
    source: str
    model: W3DFile | None = None
    chunk: AssetChunk | None = None

    @property
    def key(self) -> tuple[AssetKind, str]:
        return (self.kind, self.name.lower())

    @property
    def hierarchy_name(self) -> str:
        """The skeleton this entry is drawn on, or `""`."""
        chunk = self.chunk
        if isinstance(chunk, Hierarchy):
            return chunk.name
        if isinstance(chunk, (Animation, CompressedAnimation)):
            header = chunk.header
            return header.hierarchy_name.value if header is not None else ""
        if self.model is None:
            return ""
        if self.model.hierarchy is not None:
            return self.model.hierarchy.name
        hlod = self.model.hlod
        return hlod.hierarchy_name if hlod is not None else ""


@dataclass(slots=True)
class Prepared:
    """What the viewport needs to show one entry. `evaluator` is set when an animation was asked
    for and the skeleton it plays on was found."""

    asset: Asset
    scene: Scene
    textures: dict[str, bytes]
    evaluator: PoseEvaluator | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def polygon_count(self) -> int:
        return sum(len(mesh.indices) // 3 for mesh in self.scene.meshes)


def find_art_root(path: Path) -> Path | None:
    """The nearest folder above `path` named `art` (any case): a mod's or game's art tree, which
    holds the skeletons and textures its models name."""
    for parent in path.parents:
        if parent.name.lower() == "art":
            return parent
    return None


class _Source(Protocol):
    label: str

    def find_hierarchy(self, name: str) -> W3DFile | None: ...

    def find_texture(self, name: str) -> bytes | None: ...

    def model_files(self, stem_prefix: str) -> list[tuple[str, Callable[[], bytes]]]: ...


class _DirectorySource:
    def __init__(self, directory: Path) -> None:
        self.label = str(directory)
        self._resolver = DirectoryResolver(directory)

    def find_hierarchy(self, name: str) -> W3DFile | None:
        try:
            return self._resolver.find_hierarchy(name)
        except W3DError:
            return None

    def find_texture(self, name: str) -> bytes | None:
        return self._resolver.find_texture(name)

    def model_files(self, stem_prefix: str) -> list[tuple[str, Callable[[], bytes]]]:
        return [
            (str(path), path.read_bytes)
            for path in self._resolver.find_files(stem_prefix, MODEL_SUFFIX)
        ]


class _ArchiveSource:
    """A `.big` archive, read through pyBIG (the `ui` extra), indexed once by lowercase stem."""

    def __init__(self, archive_path: Path) -> None:
        try:
            import pyBIG  # noqa: PLC0415 - optional: only needed when a .big is configured
        except ImportError as exc:
            raise ImportError(
                'reading a .big archive needs pyBIG - install the "ui" extra: '
                'pip install "pysage-tools[ui]"'
            ) from exc
        self.label = str(archive_path)
        self._archive = pyBIG.InDiskArchive(str(archive_path))
        self._by_stem: dict[str, list[str]] = {}
        for entry in self._archive.file_list():
            stem = Path(entry.replace("\\", "/")).stem.lower()
            self._by_stem.setdefault(stem, []).append(entry)
        self._hierarchies: dict[str, W3DFile | None] = {}

    def _entries(self, stem: str, suffix: str) -> list[str]:
        return [e for e in self._by_stem.get(stem, ()) if e.lower().endswith(suffix)]

    def _read(self, entry: str) -> bytes:
        return bytes(self._archive.read_file(entry))

    def find_hierarchy(self, name: str) -> W3DFile | None:
        stem = Path(name).stem.lower()
        if stem not in self._hierarchies:
            found: W3DFile | None = None
            for entry in self._entries(stem, MODEL_SUFFIX):
                try:
                    found = parse_w3d(self._read(entry))
                except W3DError:
                    continue
                break
            self._hierarchies[stem] = found
        return self._hierarchies[stem]

    def find_texture(self, name: str) -> bytes | None:
        stem = Path(name).stem.lower()
        requested = Path(name).suffix.lower()
        order = [requested] if requested else []
        order += [ext for ext in TEXTURE_SUFFIXES if ext not in order]
        for ext in order:
            for entry in self._entries(stem, ext):
                return self._read(entry)
        return None

    def model_files(self, stem_prefix: str) -> list[tuple[str, Callable[[], bytes]]]:
        prefix = stem_prefix.lower()
        found: list[tuple[str, Callable[[], bytes]]] = []
        for stem in sorted(self._by_stem):
            if stem.startswith(prefix):
                for entry in self._entries(stem, MODEL_SUFFIX):
                    found.append((f"{self.label}:{entry}", partial(self._read, entry)))
        return found


class ArtSources:
    """Where a model's skeleton, textures and animation files are looked up: the folder of the
    file being viewed, the `art` folder above it (when `auto_art_root`), then `directories` and
    `archives` in order. Each folder or archive is indexed once, on first use, and kept."""

    def __init__(
        self,
        directories: Iterable[str | Path] = (),
        archives: Iterable[str | Path] = (),
        auto_art_root: bool = True,
    ) -> None:
        self.directories = [Path(d) for d in directories]
        self.archives = [Path(a) for a in archives]
        self.auto_art_root = auto_art_root
        self._cache: dict[Path, _Source] = {}
        self.errors: list[str] = []

    def _source(self, path: Path, archive: bool) -> _Source | None:
        key = path.resolve()
        if key not in self._cache:
            try:
                self._cache[key] = _ArchiveSource(key) if archive else _DirectorySource(key)
            except (ImportError, OSError, ValueError) as exc:
                self.errors.append(f"{path}: {exc}")
                return None
        return self._cache[key]

    def sources(self, near: Path | None) -> list[_Source]:
        """The lookup chain for a file at `near` (`None` for one that is not on disk)."""
        chain: list[_Source] = []
        dirs: list[Path] = []
        if near is not None:
            root = find_art_root(near) if self.auto_art_root else None
            # The art folder's index already covers the file's own folder.
            dirs.append(root if root is not None else near.parent)
        dirs += [d for d in self.directories if d.is_dir()]
        seen: set[Path] = set()
        for directory in dirs:
            if directory.resolve() in seen:
                continue
            seen.add(directory.resolve())
            source = self._source(directory, archive=False)
            if source is not None:
                chain.append(source)
        for archive in self.archives:
            if archive.is_file():
                source = self._source(archive, archive=True)
                if source is not None:
                    chain.append(source)
        return chain


class _ChainResolver:
    """The `AssetResolver` `build_scene` uses: skeletons already open in the library first, then
    every art source in order."""

    def __init__(self, library: "AssetLibrary", sources: list[_Source]) -> None:
        self._library = library
        self._sources = sources

    def find_hierarchy(self, name: str) -> W3DFile | None:
        loaded = self._library.hierarchy_file(name)
        if loaded is not None:
            return loaded
        for source in self._sources:
            found = source.find_hierarchy(name)
            if found is not None and found.hierarchy is not None:
                return found
        return None

    def find_texture(self, name: str) -> bytes | None:
        return self._library.texture_data(name, self._sources)


def _near(source: str) -> Path | None:
    path = Path(source)
    return path if path.is_file() else None


class AssetLibrary:
    """Every file opened in the viewer, in load order, and the entries they hold. A name loaded
    twice keeps the later file's entry, as the game's own lookup does."""

    def __init__(self, sources: ArtSources | None = None) -> None:
        self.sources = sources if sources is not None else ArtSources()
        self._models: dict[str, W3DFile] = {}
        self._loose_textures: dict[str, tuple[str, bytes]] = {}
        self._texture_cache: dict[str, bytes | None] = {}

    @property
    def files(self) -> list[str]:
        return [*self._models, *(source for source, _ in self._loose_textures.values())]

    def set_sources(self, sources: ArtSources) -> None:
        self.sources = sources
        self._texture_cache.clear()

    def clear(self) -> None:
        self._models.clear()
        self._loose_textures.clear()
        self._texture_cache.clear()

    def open(self, path: Path) -> list[Asset]:
        """Load `path` (a `.w3d`, or a `.dds`/`.tga` shown as a texture) and return the entries
        it added. Raises `W3DError` or `OSError` for a file that cannot be read."""
        if path.suffix.lower() in TEXTURE_SUFFIXES:
            data = path.read_bytes()
            self._loose_textures[path.stem.lower()] = (str(path), data)
            self._texture_cache.pop(path.stem.lower(), None)
            return [Asset(AssetKind.TEXTURE, path.name, str(path))]
        return self.add_model(str(path), parse_w3d_from_path(path))

    def add_model(self, source: str, model: W3DFile) -> list[Asset]:
        self._models.pop(source, None)
        self._models[source] = model
        return list(_file_assets(source, model))

    def assets(self, kind: AssetKind) -> list[Asset]:
        by_key: dict[tuple[AssetKind, str], Asset] = {}
        for source, model in self._models.items():
            for asset in _file_assets(source, model):
                if asset.kind is kind:
                    by_key[asset.key] = asset
        if kind is AssetKind.TEXTURE:
            for source, _ in self._loose_textures.values():
                asset = Asset(AssetKind.TEXTURE, Path(source).name, source)
                by_key[asset.key] = asset
        return sorted(by_key.values(), key=lambda a: a.name.lower())

    def animations_for(self, hierarchy_name: str) -> list[Asset]:
        """The open animations that play on the skeleton `hierarchy_name`."""
        wanted = hierarchy_name.lower()
        if not wanted:
            return []
        return [a for a in self.assets(AssetKind.ANIMATION) if a.hierarchy_name.lower() == wanted]

    def hierarchy_file(self, name: str) -> W3DFile | None:
        """The open file holding the skeleton `name`, the latest one loaded."""
        wanted = Path(name).stem.lower()
        found: W3DFile | None = None
        for model in self._models.values():
            hierarchy = model.hierarchy
            if hierarchy is not None and hierarchy.name.lower() == wanted:
                found = model
        return found

    def texture_data(self, name: str, sources: list[_Source]) -> bytes | None:
        stem = Path(name).stem.lower()
        loose = self._loose_textures.get(stem)
        if loose is not None:
            return loose[1]
        if stem not in self._texture_cache:
            found: bytes | None = None
            for source in sources:
                found = source.find_texture(name)
                if found is not None:
                    break
            self._texture_cache[stem] = found
        return self._texture_cache[stem]

    def find_animations(self, asset: Asset) -> list[Asset]:
        """Look through the art sources for the animation files of the skeleton `asset` is
        drawn on (its name without `_skl`, then `_`, starts their names), load those that play on
        it, and return the animations added. Slow on a large art tree: run it off the UI thread."""
        hierarchy_name = asset.hierarchy_name
        if not hierarchy_name:
            return []
        base = hierarchy_name.lower()
        prefix = base[: -len(_SKELETON_SUFFIX)] + "_" if base.endswith(_SKELETON_SUFFIX) else base
        known = {a.source for a in self.animations_for(hierarchy_name)}
        candidates: list[tuple[str, Callable[[], bytes]]] = []
        for source in self.sources.sources(_near(asset.source)):
            candidates += source.model_files(prefix)
            if len(candidates) > _MAX_ANIMATION_CANDIDATES:
                break
        added: list[Asset] = []
        seen: set[str] = set()
        for label, read in candidates[:_MAX_ANIMATION_CANDIDATES]:
            if label in known or Path(label).name.lower() in seen:
                continue
            seen.add(Path(label).name.lower())
            try:
                model = parse_w3d(read())
            except (W3DError, OSError):
                continue
            animations: list[AnimationSource] = [*model.animations, *model.compressed_animations]
            if not any(_plays_on(anim, base) for anim in animations):
                continue
            added += [a for a in self.add_model(label, model) if a.kind is AssetKind.ANIMATION]
        return added

    def prepare(self, asset: Asset, animation: Asset | None = None) -> Prepared:
        """The scene for `asset`, and an evaluator for `animation` when given. Pure Python
        skinning of a large model takes a moment: run it off the UI thread."""
        sources = self.sources.sources(_near(asset.source))
        resolver = _ChainResolver(self, sources)
        notes: list[str] = []
        scene = self._scene(asset, resolver, notes)
        textures: dict[str, bytes] = {}
        for mesh in scene.meshes:
            if mesh.texture is None or mesh.texture in textures:
                continue
            data = resolver.find_texture(mesh.texture)
            if data is None:
                notes.append(f"texture not found: {mesh.texture}")
            else:
                textures[mesh.texture] = data
        evaluator = None
        if animation is not None and isinstance(animation.chunk, (Animation, CompressedAnimation)):
            if scene.hierarchy is None:
                notes.append(f"no skeleton to play {animation.name} on")
            else:
                evaluator = PoseEvaluator(scene.hierarchy, animation.chunk)
                notes += evaluator.diagnostics
        notes += scene.diagnostics
        return Prepared(asset, scene, textures, evaluator, notes)

    def _scene(self, asset: Asset, resolver: _ChainResolver, notes: list[str]) -> Scene:
        chunk = asset.chunk
        model = asset.model
        if asset.kind is AssetKind.TEXTURE:
            return self._texture_scene(asset, resolver, notes)
        if isinstance(chunk, VertexMaterial):
            info = chunk.info
            color = (
                (info.diffuse.r / 255, info.diffuse.g / 255, info.diffuse.b / 255, info.opacity)
                if info is not None
                else (1.0, 1.0, 1.0, 1.0)
            )
            return _single_mesh_scene(_sphere_mesh(asset.name, color))
        if isinstance(chunk, CollisionBox):
            return _single_mesh_scene(_box_mesh(chunk))
        if isinstance(chunk, Hierarchy):
            return _with_bone_bounds(build_scene(W3DFile(chunks=[chunk])))
        if model is None:
            return _single_mesh_scene(None)
        scene = build_scene(model, resolver)
        if isinstance(chunk, Mesh):
            wanted = asset.name.lower()
            meshes = [m for m in scene.meshes if m.name.lower() == wanted]
            header = chunk.header
            if not meshes and header is not None and header.attrs & GEOMETRY_TYPE_HIDDEN:
                notes.append(f"{asset.name} is hidden: the game does not draw it")
            scene = Scene(
                meshes=meshes,
                bounds=_mesh_bounds(meshes),
                bones=scene.bones,
                diagnostics=[d for d in scene.diagnostics if d.lower().startswith(wanted)],
                hierarchy=scene.hierarchy,
            )
        return _with_bone_bounds(scene)

    def _texture_scene(self, asset: Asset, resolver: _ChainResolver, notes: list[str]) -> Scene:
        data = resolver.find_texture(asset.name)
        width = height = 1
        if data is None:
            notes.append(f"texture not found: {asset.name}")
        else:
            try:
                width, height, _ = decode_texture(data)
            except (OSError, ValueError) as exc:
                notes.append(f"{asset.name}: cannot decode ({exc})")
        aspect = width / height if height else 1.0
        return _single_mesh_scene(_quad_mesh(asset.name, aspect))


def _plays_on(animation: AnimationSource, hierarchy_name: str) -> bool:
    header = animation.header
    return header is not None and header.hierarchy_name.value.lower() == hierarchy_name


def _mesh_texture_names(mesh: Mesh) -> Iterator[str]:
    textures = mesh.textures
    if textures is not None:
        for entry in textures.chunks:
            if isinstance(entry, Texture) and entry.name:
                yield entry.name
    materials = mesh.shader_materials
    if materials is not None:
        for material in materials.chunks:
            if isinstance(material, ShaderMaterial):
                for prop in material.properties:
                    value = prop.value
                    if isinstance(value, str) and value.lower().endswith(TEXTURE_SUFFIXES):
                        yield value


def _file_assets(source: str, model: W3DFile) -> Iterator[Asset]:
    hlod = model.hlod
    if hlod is not None:
        yield Asset(AssetKind.HLOD, hlod.model_name or Path(source).stem, source, model, hlod)
    hierarchy = model.hierarchy
    if hierarchy is not None:
        yield Asset(AssetKind.HIERARCHY, hierarchy.name, source, model, hierarchy)
    materials: set[str] = set()
    textures: set[str] = set()
    for mesh in model.meshes:
        name = f"{mesh.container_name}.{mesh.name}" if mesh.container_name else mesh.name
        yield Asset(AssetKind.MESH, name, source, model, mesh)
        vertex_materials = mesh.vertex_materials
        if vertex_materials is not None:
            for material in vertex_materials.chunks:
                if isinstance(material, VertexMaterial) and material.name:
                    if material.name.lower() not in materials:
                        materials.add(material.name.lower())
                        yield Asset(AssetKind.MATERIAL, material.name, source, model, material)
        for texture in _mesh_texture_names(mesh):
            if texture.lower() not in textures:
                textures.add(texture.lower())
                yield Asset(AssetKind.TEXTURE, texture, source)
    animations: list[AnimationSource] = [*model.animations, *model.compressed_animations]
    for animation in animations:
        yield Asset(
            AssetKind.ANIMATION, animation.name or Path(source).stem, source, model, animation
        )
    for box in model.boxes:
        yield Asset(AssetKind.BOX, box.name.value or "box", source, model, box)


def _mesh_bounds(meshes: list[RenderMesh]) -> tuple[Vec3, Vec3]:
    lo = [math.inf, math.inf, math.inf]
    hi = [-math.inf, -math.inf, -math.inf]
    for mesh in meshes:
        positions = mesh.positions
        for axis in range(3):
            values = positions[axis::3]
            if values:
                lo[axis] = min(lo[axis], min(values))
                hi[axis] = max(hi[axis], max(values))
    if lo[0] == math.inf:
        return ((0.0, 0.0, 0.0), (0.0, 0.0, 0.0))
    return ((lo[0], lo[1], lo[2]), (hi[0], hi[1], hi[2]))


def _with_bone_bounds(scene: Scene) -> Scene:
    """`scene` framed on its skeleton when it draws nothing: a bare skeleton, or a model whose
    meshes are all hidden."""
    if scene.meshes or not scene.bones:
        return scene
    points = [(m[0][3], m[1][3], m[2][3]) for _, m in scene.bones]
    lo = tuple(min(p[axis] for p in points) for axis in range(3))
    hi = tuple(max(p[axis] for p in points) for axis in range(3))
    scene.bounds = ((lo[0], lo[1], lo[2]), (hi[0], hi[1], hi[2]))
    return scene


def _single_mesh_scene(mesh: RenderMesh | None) -> Scene:
    meshes = [mesh] if mesh is not None else []
    return Scene(meshes=meshes, bounds=_mesh_bounds(meshes), bones=[], diagnostics=[])


def _quad_mesh(texture: str, aspect: float) -> RenderMesh:
    """A texture laid on an upright quad facing the default camera (which looks along +Y with +Z
    up), `aspect` wide for 1 high, scaled to 10 units on its long side."""
    width, height = (10.0, 10.0 / aspect) if aspect >= 1 else (10.0 * aspect, 10.0)
    x, z = width / 2, height / 2
    return RenderMesh(
        name=texture,
        positions=[-x, 0.0, -z, x, 0.0, -z, x, 0.0, z, -x, 0.0, z],
        normals=[0.0, -1.0, 0.0] * 4,
        uvs=[0.0, 0.0, 1.0, 0.0, 1.0, 1.0, 0.0, 1.0],
        indices=[0, 1, 2, 0, 2, 3],
        texture=texture,
        color=(1.0, 1.0, 1.0, 1.0),
        two_sided=True,
        translucent=True,
        sort_level=0,
        unlit=True,
    )


def _sphere_mesh(name: str, color: tuple[float, float, float, float]) -> RenderMesh:
    rings, segments, radius = 16, 24, 5.0
    positions: list[float] = []
    normals: list[float] = []
    for ring in range(rings + 1):
        theta = math.pi * ring / rings
        for segment in range(segments + 1):
            phi = 2 * math.pi * segment / segments
            n = (math.sin(theta) * math.cos(phi), math.sin(theta) * math.sin(phi), math.cos(theta))
            normals.extend(n)
            positions.extend(c * radius for c in n)
    indices: list[int] = []
    row = segments + 1
    for ring in range(rings):
        for segment in range(segments):
            a = ring * row + segment
            b = a + row
            indices += [a, a + 1, b, a + 1, b + 1, b]
    return RenderMesh(
        name=name,
        positions=positions,
        normals=normals,
        uvs=None,
        indices=indices,
        texture=None,
        color=color,
        two_sided=False,
        translucent=color[3] < 1.0,
        sort_level=0,
    )


# The six faces of a unit cube: outward normal, and the two axes spanning the face.
_BOX_FACES: tuple[tuple[Vec3, Vec3, Vec3], ...] = (
    ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
    ((-1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0)),
    ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)),
    ((0.0, -1.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)),
    ((0.0, 0.0, 1.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)),
    ((0.0, 0.0, -1.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)),
)


def _box_mesh(box: CollisionBox) -> RenderMesh:
    center, extend = box.center, box.extend
    positions: list[float] = []
    normals: list[float] = []
    indices: list[int] = []
    for normal, u, v in _BOX_FACES:
        base = len(positions) // 3
        for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            for axis in range(3):
                unit = normal[axis] + su * u[axis] + sv * v[axis]
                positions.append(center[axis] + unit * extend[axis])
            normals.extend(normal)
        indices += [base, base + 1, base + 2, base, base + 2, base + 3]
    color = box.color
    return RenderMesh(
        name=box.name.value or "box",
        positions=positions,
        normals=normals,
        uvs=None,
        indices=indices,
        texture=None,
        color=(color.r / 255, color.g / 255, color.b / 255, 0.5),
        two_sided=True,
        translucent=True,
        sort_level=0,
    )


# The geometry type is a field of the attribute word, not a set of bits: match it whole.
_GEOMETRY_TYPE_FIELD = 0x00FF0000
_GEOMETRY_TYPE_NAMES = {
    0: "normal",
    GEOMETRY_TYPE_CAMERA_ALIGNED: "camera-aligned",
    GEOMETRY_TYPE_SKIN: "skin",
    0x30000: "axis-aligned box",
    0x40000: "oriented box",
    GEOMETRY_TYPE_CAMERA_ORIENTED: "camera-oriented",
    0x70000: "camera-z-oriented",
}


def _geometry_flags(attrs: int) -> str:
    geometry = attrs & _GEOMETRY_TYPE_FIELD
    flags = [_GEOMETRY_TYPE_NAMES.get(geometry, hex(geometry))]
    if attrs & GEOMETRY_TYPE_HIDDEN:
        flags.append("hidden")
    if attrs & GEOMETRY_TYPE_TWO_SIDED:
        flags.append("two-sided")
    if attrs & GEOMETRY_TYPE_CAST_SHADOW:
        flags.append("casts shadow")
    return ", ".join(flags)


def _vec(v: Iterable[float]) -> str:
    return "(" + ", ".join(f"{c:.3g}" for c in v) + ")"


def describe(asset: Asset) -> list[tuple[str, str]]:
    """The properties shown for `asset`, as (label, value) rows."""
    rows: list[tuple[str, str]] = [("Name", asset.name), ("File", asset.source)]
    chunk = asset.chunk
    if isinstance(chunk, Mesh):
        header = chunk.header
        if header is not None:
            rows += [
                ("Vertices", str(header.vert_count)),
                ("Triangles", str(header.face_count)),
                ("Type", _geometry_flags(header.attrs)),
                ("Sort level", str(header.sort_level)),
                ("Bounds min", _vec(header.min_corner)),
                ("Bounds max", _vec(header.max_corner)),
            ]
        rows.append(("Material passes", str(len(chunk.material_passes))))
        for index, texture in enumerate(_mesh_texture_names(chunk)):
            rows.append((f"Texture {index}", texture))
        shaders = chunk.shaders
        if shaders:
            shader = shaders[0]
            rows += [
                ("Blend (src, dest)", f"{shader.src_blend}, {shader.dest_blend}"),
                ("Alpha test", "yes" if shader.alpha_test else "no"),
            ]
    elif isinstance(chunk, HLOD):
        rows.append(("Skeleton", chunk.hierarchy_name or "(none)"))
        for index, lod in enumerate(chunk.lod_arrays):
            lod_header = lod.header
            size = (
                f", max screen size {lod_header.max_screen_size:g}"
                if lod_header is not None
                else ""
            )
            rows.append((f"LOD {index}", f"{len(lod.sub_objects)} sub-objects{size}"))
            for sub in lod.sub_objects:
                rows.append((f"  bone {sub.bone_index}", sub.identifier.value))
        aggregate = chunk.aggregate_array
        if aggregate is not None:
            for sub in aggregate.sub_objects:
                rows.append((f"Aggregate (bone {sub.bone_index})", sub.identifier.value))
    elif isinstance(chunk, Hierarchy):
        rows.append(("Bones", str(len(chunk.pivots))))
        for index, pivot in enumerate(chunk.pivots):
            rows.append((f"  {index}", f"{pivot.name.value}  (parent {pivot.parent_id})"))
    elif isinstance(chunk, (Animation, CompressedAnimation)):
        anim_header = chunk.header
        if anim_header is not None:
            rows += [
                ("Skeleton", anim_header.hierarchy_name.value),
                ("Frames", str(anim_header.num_frames)),
                ("Frame rate", f"{anim_header.frame_rate} fps"),
            ]
        if isinstance(chunk, CompressedAnimation):
            flavor = chunk.header.flavor if chunk.header is not None else -1
            rows.append(("Compression", {0: "time-coded", 1: "adaptive delta"}.get(flavor, "?")))
        else:
            rows.append(("Compression", "none"))
    elif isinstance(chunk, VertexMaterial):
        info = chunk.info
        if info is not None:
            for label, color in (
                ("Ambient", info.ambient),
                ("Diffuse", info.diffuse),
                ("Specular", info.specular),
                ("Emissive", info.emissive),
            ):
                rows.append((label, f"{color.r}, {color.g}, {color.b}"))
            rows += [
                ("Shininess", f"{info.shininess:g}"),
                ("Opacity", f"{info.opacity:g}"),
                ("Translucency", f"{info.translucency:g}"),
            ]
        if chunk.args0:
            rows.append(("Mapper args 0", chunk.args0))
        if chunk.args1:
            rows.append(("Mapper args 1", chunk.args1))
    elif isinstance(chunk, CollisionBox):
        rows += [
            ("Center", _vec(chunk.center)),
            ("Half extents", _vec(chunk.extend)),
            ("Box type", str(chunk.box_type)),
            ("Collision types", hex(chunk.collision_types)),
        ]
    return rows
