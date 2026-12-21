"""Data-free tests for the W3D viewer's Qt-free catalogue (`sage_w3d.viewer.library`) and its
saved settings: synthetic models written to a temporary art tree, the way a mod lays out a unit
(a model, its skeleton in a separate file, and animation files named after the skeleton)."""

from pathlib import Path

import pytest

from sage_w3d.animation import Animation, AnimationChannel, AnimationHeader
from sage_w3d.binary import FixedString, Vec3ListChunk
from sage_w3d.chunks import (
    W3D_CHUNK_HLOD_LOD_ARRAY,
    W3D_CHUNK_VERTEX_NORMALS,
    W3D_CHUNK_VERTICES,
    Version,
)
from sage_w3d.hierarchy import Hierarchy, HierarchyHeader, HierarchyPivot, Pivots
from sage_w3d.hlod import HLOD, HLODArrayHeader, HLODHeader, HLODSubObject, HLODSubObjectArray
from sage_w3d.mesh import Mesh, MeshHeader, Triangle, Triangles
from sage_w3d.render.scene import DirectoryResolver
from sage_w3d.viewer.library import (
    ArtSources,
    AssetKind,
    AssetLibrary,
    describe,
    find_art_root,
)
from sage_w3d.viewer.settings import MAX_RECENT, ViewerSettings
from sage_w3d.w3d import W3DFile, write_w3d_to_path


def _hierarchy(name: str) -> Hierarchy:
    pivots = [
        HierarchyPivot(
            name=FixedString.from_value(pivot, 16),
            parent_id=parent,
            translation=(0.0, 0.0, float(index)),
            euler_angles=(0.0, 0.0, 0.0),
            rotation=(0.0, 0.0, 0.0, 1.0),
        )
        for index, (pivot, parent) in enumerate((("ROOTTRANSFORM", -1), ("BODY", 0)))
    ]
    header = HierarchyHeader(
        flagged=False,
        version=Version(4, 1),
        name=FixedString.from_value(name, 16),
        num_pivots=len(pivots),
        center_pos=(0.0, 0.0, 0.0),
    )
    return Hierarchy(flagged=True, chunks=[header, Pivots(False, pivots)])


def _mesh(container: str, name: str) -> Mesh:
    header = MeshHeader(
        flagged=False,
        version=Version(4, 2),
        attrs=0,
        mesh_name=FixedString.from_value(name, 16),
        container_name=FixedString.from_value(container, 16),
        face_count=1,
        vert_count=3,
        matl_count=0,
        damage_stage_count=0,
        sort_level=0,
        prelit_version=0,
        future_count=0,
        vert_channel_flags=0,
        face_channel_flags=0,
        min_corner=(0.0, 0.0, 0.0),
        max_corner=(1.0, 1.0, 0.0),
        sph_center=(0.0, 0.0, 0.0),
        sph_radius=1.0,
    )
    vertices = [(0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)]
    triangle = Triangle(vert_ids=(0, 1, 2), surface_type=0, normal=(0.0, 0.0, 1.0), distance=0.0)
    return Mesh(
        flagged=True,
        chunks=[
            header,
            Vec3ListChunk(W3D_CHUNK_VERTICES, False, vertices),
            Vec3ListChunk(W3D_CHUNK_VERTEX_NORMALS, False, [(0.0, 0.0, 1.0)] * 3),
            Triangles(False, [triangle]),
        ],
    )


def _hlod(model: str, skeleton: str, mesh_name: str) -> HLOD:
    header = HLODHeader(
        flagged=False,
        version=Version(1, 0),
        lod_count=1,
        model_name=FixedString.from_value(model, 16),
        hierarchy_name=FixedString.from_value(skeleton, 16),
    )
    lod = HLODSubObjectArray(
        chunk_type=W3D_CHUNK_HLOD_LOD_ARRAY,
        flagged=True,
        chunks=[
            HLODArrayHeader(False, 1, 1000.0),
            HLODSubObject(False, 1, FixedString.from_value(mesh_name, 32)),
        ],
    )
    return HLOD(flagged=True, chunks=[header, lod])


def _animation(name: str, skeleton: str) -> Animation:
    header = AnimationHeader(
        flagged=False,
        version=Version(4, 1),
        name=FixedString.from_value(name, 16),
        hierarchy_name=FixedString.from_value(skeleton, 16),
        num_frames=3,
        frame_rate=30,
    )
    channel = AnimationChannel(
        flagged=False,
        first_frame=0,
        last_frame=2,
        vector_len=1,
        channel_type=0,
        pivot=1,
        pad=0,
        data=[0.0, 1.0, 2.0],
        trailing=b"",
    )
    return Animation(flagged=True, chunks=[header, channel])


@pytest.fixture
def art(tmp_path: Path) -> Path:
    """`<tmp>/art/w3d/un/`: a unit model on a skeleton kept in its own file, two animations
    for that skeleton and one for another skeleton sharing the name prefix."""
    folder = tmp_path / "art" / "w3d" / "un"
    folder.mkdir(parents=True)
    write_w3d_to_path(W3DFile(chunks=[_hierarchy("UNIT_SKL")]), folder / "unit_skl.w3d")
    model = W3DFile(chunks=[_mesh("UNIT", "BODY"), _hlod("UNIT", "UNIT_SKL", "UNIT.BODY")])
    write_w3d_to_path(model, folder / "unit.w3d")
    for anim in ("UNIT_ATKA", "UNIT_IDLA"):
        write_w3d_to_path(
            W3DFile(chunks=[_animation(anim, "UNIT_SKL")]), folder / f"{anim.lower()}.w3d"
        )
    write_w3d_to_path(
        W3DFile(chunks=[_animation("UNIT_SKLX_A", "UNIT_SKLX")]), folder / "unit_sklx_a.w3d"
    )
    return folder


def test_find_art_root_is_the_nearest_art_folder(art: Path) -> None:
    assert find_art_root(art / "unit.w3d") == art.parents[1]
    assert find_art_root(Path("/somewhere/else/model.w3d")) is None


def test_directory_resolver_lists_files_by_stem_prefix(art: Path) -> None:
    found = DirectoryResolver(art).find_files("UNIT_", ".W3D")
    assert [p.name for p in found] == [
        "unit_atka.w3d",
        "unit_idla.w3d",
        "unit_skl.w3d",
        "unit_sklx_a.w3d",
    ]


def test_opening_a_model_lists_its_entries_by_kind(art: Path) -> None:
    library = AssetLibrary()
    added = library.open(art / "unit.w3d")

    assert {(a.kind, a.name) for a in added} == {
        (AssetKind.HLOD, "UNIT"),
        (AssetKind.MESH, "UNIT.BODY"),
    }
    assert [a.name for a in library.assets(AssetKind.MESH)] == ["UNIT.BODY"]
    assert library.assets(AssetKind.HIERARCHY) == []


def test_a_name_loaded_twice_keeps_the_later_file(art: Path, tmp_path: Path) -> None:
    library = AssetLibrary()
    library.open(art / "unit.w3d")
    copy = tmp_path / "copy.w3d"
    copy.write_bytes((art / "unit.w3d").read_bytes())
    library.open(copy)

    [hlod] = library.assets(AssetKind.HLOD)
    assert hlod.source == str(copy)


def test_prepare_places_the_model_on_a_skeleton_from_its_folder(art: Path) -> None:
    library = AssetLibrary()
    [hlod] = [a for a in library.open(art / "unit.w3d") if a.kind is AssetKind.HLOD]

    prepared = library.prepare(hlod)

    assert prepared.scene.hierarchy is not None
    assert prepared.scene.hierarchy.name == "UNIT_SKL"
    assert prepared.polygon_count == 1
    # The mesh hangs off BODY, which sits one unit up the Z axis.
    assert prepared.scene.meshes[0].positions[2] == pytest.approx(1.0)
    assert prepared.notes == []


def test_find_animations_loads_only_those_for_the_skeleton(art: Path) -> None:
    library = AssetLibrary()
    [hlod] = [a for a in library.open(art / "unit.w3d") if a.kind is AssetKind.HLOD]

    added = library.find_animations(hlod)

    assert sorted(a.name for a in added) == ["UNIT_ATKA", "UNIT_IDLA"]
    assert [a.name for a in library.animations_for("unit_skl")] == ["UNIT_ATKA", "UNIT_IDLA"]
    # A second search finds nothing new.
    assert library.find_animations(hlod) == []


def test_prepare_with_an_animation_gives_an_evaluator(art: Path) -> None:
    library = AssetLibrary()
    [hlod] = [a for a in library.open(art / "unit.w3d") if a.kind is AssetKind.HLOD]
    library.find_animations(hlod)
    animation = library.animations_for("UNIT_SKL")[0]

    prepared = library.prepare(hlod, animation)

    assert prepared.evaluator is not None
    assert prepared.evaluator.num_frames == 3
    pose = prepared.evaluator.evaluate(2.0)
    # BODY's rest Z of 1 plus the channel's 2 on X at frame 2.
    assert pose.world_matrices[1][0][3] == pytest.approx(2.0)


def test_a_mesh_entry_shows_that_mesh_alone(art: Path) -> None:
    library = AssetLibrary()
    [mesh] = [a for a in library.open(art / "unit.w3d") if a.kind is AssetKind.MESH]

    prepared = library.prepare(mesh)

    assert [m.name for m in prepared.scene.meshes] == ["UNIT.BODY"]


def test_a_skeleton_entry_is_framed_on_its_bones(art: Path) -> None:
    library = AssetLibrary()
    [skeleton] = library.open(art / "unit_skl.w3d")

    prepared = library.prepare(skeleton)

    assert skeleton.kind is AssetKind.HIERARCHY
    assert prepared.scene.meshes == []
    assert prepared.scene.bounds == ((0.0, 0.0, 0.0), (0.0, 0.0, 1.0))


def test_a_missing_skeleton_is_reported_not_raised(tmp_path: Path) -> None:
    path = tmp_path / "lonely.w3d"
    write_w3d_to_path(
        W3DFile(chunks=[_mesh("L", "M"), _hlod("L", "NOWHERE_SKL", "L.M")]),
        path,
    )
    library = AssetLibrary(ArtSources(auto_art_root=False))
    [hlod] = [a for a in library.open(path) if a.kind is AssetKind.HLOD]

    prepared = library.prepare(hlod)

    assert prepared.scene.hierarchy is None
    assert any("no skeleton" in note for note in prepared.notes)


def test_describe_lists_mesh_and_animation_details(art: Path) -> None:
    library = AssetLibrary()
    [mesh] = [a for a in library.open(art / "unit.w3d") if a.kind is AssetKind.MESH]
    [animation] = library.open(art / "unit_atka.w3d")

    mesh_rows = dict(describe(mesh))
    animation_rows = dict(describe(animation))

    assert mesh_rows["Vertices"] == "3"
    assert mesh_rows["Type"] == "normal"
    assert animation_rows["Skeleton"] == "UNIT_SKL"
    assert animation_rows["Frames"] == "3"


def test_settings_round_trip_and_keep_recent_files_short(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))
    settings = ViewerSettings.load()
    for index in range(MAX_RECENT + 3):
        settings.add_recent(f"C:/models/{index}.w3d")
    settings.add_recent("c:/MODELS/5.w3d")
    settings.archives = ["C:/Game/w3d.big"]
    settings.background = [0.5, 0.5, 0.5]
    settings.save()

    loaded = ViewerSettings.load()

    assert len(loaded.recent_files) == MAX_RECENT
    assert loaded.recent_files[0] == "c:/MODELS/5.w3d"
    assert sum(p.lower() == "c:/models/5.w3d" for p in loaded.recent_files) == 1
    assert loaded.archives == ["C:/Game/w3d.big"]
    assert loaded.background == [0.5, 0.5, 0.5]


def test_settings_ignore_values_of_the_wrong_type(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APPDATA", str(tmp_path))
    folder = tmp_path / "pySAGE" / "sage_w3d_viewer"
    folder.mkdir(parents=True)
    (folder / "settings.json").write_text(
        '{"recent_files": "not a list", "wireframe": 1, "speed": "fast", "lighting": "Moody"}',
        encoding="utf-8",
    )

    loaded = ViewerSettings.load()

    assert loaded.recent_files == []
    assert loaded.wireframe is False
    assert loaded.speed == 1.0
    assert loaded.lighting == "Moody"
