"""The script action framework on stand-in images: specs, install, verify, and composition."""

from __future__ import annotations

import struct

import pytest

from sage_patch import addresses as ad
from sage_patch.asm import Asm
from sage_patch.patches.experimental import castle_prefab as cp
from sage_patch.patches.experimental.map_transition import MapTransitionPatch
from sage_patch.patches.utils import script_actions as sa
from sage_patch.registry import PATCHES
from sage_patch.utils import file_offset, find_section, u32

from .synthetic import _sparse_image


def _spec(action_id: int, name: str, **overrides: object) -> sa.ScriptActionSpec:
    fields: dict[str, object] = {
        "action_id": action_id,
        "name": name,
        "ui_name": f"Test/{name}",
        "sentence": ("Do ", " now."),
        "parameters": (11,),
        "body": "body",
    }
    fields.update(overrides)
    return sa.ScriptActionSpec(**fields)  # type: ignore[arg-type]


def _body(a: Asm) -> None:
    """A trivial action body: jump straight to the epilogue."""
    a.label("body")
    a.jmp_absolute(ad.SCRIPT_ACTION_EPILOGUE)


class FirstPatch(sa.ScriptActionPatch):
    name = "test-first"
    section_name = ".tfirst"
    actions = (_spec(382, "TEST_FIRST"),)

    def emit_bodies(self, a: Asm) -> None:
        _body(a)


class SecondPatch(sa.ScriptActionPatch):
    name = "test-second"
    section_name = ".tsecond"
    actions = (_spec(89, "TEST_SECOND_A"), _spec(95, "TEST_SECOND_B", parameters=()))

    def emit_bodies(self, a: Asm) -> None:
        _body(a)


class FirstWorldbuilderPatch(sa.ScriptActionWorldbuilderPatch):
    name = "test-first-wb"
    section_name = ".tfirstw"
    actions = FirstPatch.actions


class SecondWorldbuilderPatch(sa.ScriptActionWorldbuilderPatch):
    name = "test-second-wb"
    section_name = ".tsecondw"
    actions = SecondPatch.actions


def _slot(action_id: int) -> int:
    return ad.SCRIPT_ACTION_JUMP_TABLE + action_id * 4


def _game_image(*ids: int) -> bytearray:
    planted = dict(sa.GAME_HOST_STOCK)
    planted.update({_slot(i): u32(ad.SCRIPT_ACTION_EPILOGUE) for i in ids})
    return _sparse_image(planted)


def _dispatch(data: bytes | bytearray, action_id: int) -> int:
    return int(struct.unpack_from("<I", data, file_offset(data, _slot(action_id)))[0])


@pytest.mark.parametrize(
    "overrides,message",
    [
        ({"action_id": 5}, "before dispatch"),  # NO_OP, handled by stage one
        ({"action_id": 38}, "not a free id"),  # MOVE_NAMED_UNIT_TO, live
        ({"action_id": 227}, "castle-prefab"),
        ({"name": "lower_case"}, "internal name"),
        ({"sentence": ("one",), "parameters": (11, 11)}, "fragment"),
        ({"parameters": (11,) * 13, "sentence": ("x",) * 12}, "at most"),
        ({"parameters": (200,)}, "0-127"),
    ],
)
def test_spec_refuses_what_cannot_work(overrides: dict[str, object], message: str) -> None:
    fields = {"action_id": 382, "name": "TEST", **overrides}
    with pytest.raises(ValueError, match=message):
        _spec(**fields)  # type: ignore[arg-type]


def test_claimed_id_is_accepted_from_its_owner() -> None:
    assert _spec(227, "TEST", owner="castle-prefab").action_id == 227


def test_pool_has_no_stage_one_or_live_corpus_ids() -> None:
    assert not sa.ACTION_POOL & sa.STAGE_ONE_ACTION_IDS
    assert not sa.ACTION_POOL & {69, 130, 148, 365, 480, 497, 553}
    assert set(sa.ACTION_CLAIMS) <= sa.ACTION_POOL


def test_install_and_verify() -> None:
    data = _game_image(382)
    patch = FirstPatch()
    patch.apply(data)
    assert patch.verify(data) == []
    host = find_section(data, sa.HOST_SECTION)
    cave = find_section(data, ".tfirst")
    assert host is not None and cave is not None
    a = sa.build_action_section(cave[0], FirstPatch.actions, _body)
    assert _dispatch(data, 382) == a.label_va(sa.guard_label(FirstPatch.actions[0]))
    assert FirstPatch.detect(data) is not None
    assert SecondPatch().verify(data) != []


@pytest.mark.parametrize("reverse", [False, True])
def test_two_action_patches_share_one_host_in_either_order(reverse: bool) -> None:
    data = _game_image(382, 89, 95)
    patches: list[sa.ScriptActionPatch] = [FirstPatch(), SecondPatch()]
    if reverse:
        patches.reverse()
    for patch in patches:
        patch.apply(data)
    for patch in patches:
        assert patch.verify(data) == []
    host = find_section(data, sa.HOST_SECTION)
    assert host is not None
    claimed = [
        slot for slot in sa.host_slot_vas(host[0], sa.GAME) if data[file_offset(data, slot)] == 0xE8
    ]
    assert len(claimed) == 2


@pytest.mark.parametrize("reverse", [False, True])
def test_worldbuilder_twins_share_one_host(reverse: bool) -> None:
    data = _sparse_image(dict(sa.WORLDBUILDER_HOST_STOCK))
    patches: list[sa.ScriptActionWorldbuilderPatch] = [
        FirstWorldbuilderPatch(),
        SecondWorldbuilderPatch(),
    ]
    if reverse:
        patches.reverse()
    for patch in patches:
        patch.apply(data)
    for patch in patches:
        assert patch.verify(data) == []
    assert find_section(data, sa.WORLDBUILDER_HOST_SECTION) is not None


def test_framework_composes_with_castle_prefab() -> None:
    planted = {**sa.GAME_HOST_STOCK, **cp.ANCHORS}
    planted.update({va: entry[0] for va, entry in cp.HOOKS.items()})
    planted.update({_slot(i): u32(ad.SCRIPT_ACTION_EPILOGUE) for i in (*cp.ACTION_IDS, 382)})
    data = _sparse_image(planted)
    for patch in (FirstPatch(), cp.CastlePrefabPatch()):
        patch.apply(data)
    assert FirstPatch().verify(data) == []
    assert cp.CastlePrefabPatch().verify(data) == []


def test_taken_dispatch_slot_fails_before_any_write() -> None:
    data = _game_image(89)  # 95 is not a stub here: someone else already took it
    struct.pack_into("<I", data, file_offset(data, _slot(95)), 0x12345678)
    before = bytes(data)
    with pytest.raises(ValueError, match="conflict"):
        SecondPatch().apply(data)
    assert bytes(data) == before


def test_template_hook_owned_elsewhere_fails_before_any_write() -> None:
    data = _game_image(382)
    struct.pack_into("<I", data, file_offset(data, sa.GAME.hook + 1), 0x0BADF00D)
    before = bytes(data)
    with pytest.raises(ValueError, match="taken by another patch"):
        FirstPatch().apply(data)
    assert bytes(data) == before


def test_applying_twice_is_refused() -> None:
    data = _game_image(382)
    FirstPatch().apply(data)
    with pytest.raises(ValueError):
        FirstPatch().apply(data)


def test_full_host_fails_before_any_write() -> None:
    data = _game_image(382, 89, 95)
    FirstPatch().apply(data)
    host = find_section(data, sa.HOST_SECTION)
    assert host is not None
    for slot in sa.host_slot_vas(host[0], sa.GAME):
        off = file_offset(data, slot)
        if bytes(data[off : off + 5]) == sa.HOST_FILLER:
            data[off : off + 5] = b"\xe8" + u32(0)
    before = bytes(data)
    with pytest.raises(ValueError, match="slots are taken"):
        SecondPatch().apply(data)
    assert bytes(data) == before


def test_catalogue_row_matches_the_extracted_shape() -> None:
    spec = _spec(382, "TEST_ROW", parameters=((10, 2),), flags=1)
    assert spec.catalogue_row() == {
        "kind": "action",
        "id": 382,
        "internal_name": "TEST_ROW",
        "ui_name": "Test/TEST_ROW",
        "flags": 1,
        "ui_strings": ["Do ", " now."],
        "parameters": [10],
    }


def test_action_patches_report_their_templates() -> None:
    assert [row["internal_name"] for row in SecondPatch().script_templates()] == [
        "TEST_SECOND_A",
        "TEST_SECOND_B",
    ]
    assert SecondWorldbuilderPatch().script_templates() == SecondPatch().script_templates()
    assert [row["id"] for row in cp.CastlePrefabPatch().script_templates()] == [227, 343]
    assert [row["internal_name"] for row in MapTransitionPatch().script_templates()] == [
        "TRANSITION_TO_MAP"
    ]
    assert PATCHES["hero-mana"]().script_templates() == ()
