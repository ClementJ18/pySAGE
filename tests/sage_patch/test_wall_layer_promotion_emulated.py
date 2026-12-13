"""`wall-layer-promotion`, executed: what the cave does with a siege engine it refuses to lift.

The sibling file reads the gate's decision off the disassembly. This one runs the cave under
Unicorn, entered as `setLayer` is, with the engine routines it calls answered in Python:

- refused, a ground cell found and valid: the object is moved there with `Object::setPosition`;
- the cell found is not valid (an obstacle, water), or none is found: the object stays put;
- every way out returns with `ret 4` and keeps `esi` and `edi`;
- `validMovementPosition`: a siege engine on the ground over a wall-stamped cell is not valid;
  anything else goes on as stock;
- the locomotor's step: a siege engine on the ground stepping from outside a wall into a stamped
  cell keeps its position; any other step is applied as stock.
"""

from __future__ import annotations

import struct

import pytest

pytest.importorskip("unicorn", reason="the emulator harness needs unicorn")
pytest.importorskip("pefile", reason="the emulator harness maps the image with pefile")

from unicorn.x86_const import UC_X86_REG_EIP, UC_X86_REG_ESP  # noqa: E402

from sage_patch.addresses import (  # noqa: E402
    FLOAT_TEN,
    IS_WALL_LAYER,
    KINDOF_MACHINE_BYTE,
    KINDOF_MACHINE_MASK,
    KINDOF_SIEGE_TOWER_BYTE,
    KINDOF_SIEGE_TOWER_MASK,
    LOCOMOTOR_APPLY_TRANSFORM,
    LOCOMOTOR_APPLY_TRANSFORM_RESUME,
    LOCOMOTOR_TRANSFORM,
    OBJECT_LAYER,
    OBJECT_SET_LAYER,
    OBJECT_SET_POSITION,
    OBJECT_SET_TRANSFORM_MATRIX,
    PATHFINDER_ADJUST_TO_NEAREST_GROUND_CELL,
    PATHFINDER_CELL_IS_VALID,
    PATHFINDER_GET_CELL,
    PATHFINDER_IN_AI,
    PATHFINDER_WALL_HEIGHTS,
    THE_AI,
    VALID_MOVEMENT_GROUND,
    VALID_MOVEMENT_INVALID,
    VALID_MOVEMENT_WALL_CELL,
    VALID_MOVEMENT_WALL_LAYER_TEST,
)
from sage_patch.patches.units.wall_layer_promotion import (  # noqa: E402
    SECTION_NAME,
    WallLayerPromotionPatch,
)
from sage_patch.utils import find_section  # noqa: E402

from .save_machine import RETURN, STACK, STACK_SIZE, Machine  # noqa: E402
from .synthetic import wall_layer_promotion_image  # noqa: E402

WALL_LAYER = 18
WALL_TOP = 219.0
START = (3240.0, 3490.0, 50.0)
#: Where the stubbed search puts the object: cell (318, 346), as the engine writes it.
FOUND = (3181.0, 3461.0, 48.0)
ESI, EDI = 0x5E5E5E5E, 0xD1D1D1D1


def _run(
    *, machine: bool = True, found: bool = True, valid: bool = True, z: float = START[2]
) -> dict:
    data = wall_layer_promotion_image()
    WallLayerPromotionPatch().apply(data)
    located = find_section(data, SECTION_NAME)
    assert located is not None
    cave = located[0]
    m = Machine(bytes(data))

    template = m.alloc(0x200, b"\0" * 0x200)
    if machine:
        m.uc.mem_write(template + KINDOF_MACHINE_BYTE, bytes([KINDOF_MACHINE_MASK]))
    obj = m.alloc(0x100, b"\0" * 0x100)
    m.write32(obj + 4, template)
    m.uc.mem_write(obj + 0x38, struct.pack("<3f", START[0], START[1], z))
    pathfinder = m.alloc(0x1C000, b"\0" * 0x1C000)
    m.uc.mem_write(
        pathfinder + PATHFINDER_WALL_HEIGHTS + 4 * WALL_LAYER, struct.pack("<f", WALL_TOP)
    )
    ai = m.alloc(0x40, b"\0" * 0x40)
    m.write32(ai + PATHFINDER_IN_AI, pathfinder)
    m.ensure(FLOAT_TEN)
    m.uc.mem_write(FLOAT_TEN, struct.pack("<f", 10.0))
    m.ensure(THE_AI)
    m.write32(THE_AI, ai)

    seen: dict = {"search": None, "cell": None, "moved": None, "set_layer": False}

    def search(mm: Machine) -> None:
        at = mm.arg(0)
        seen["search"] = (mm.reg("ecx"), struct.unpack("<3f", mm.uc.mem_read(at, 12)))
        if found:
            mm.uc.mem_write(at, struct.pack("<3f", *FOUND))
        mm.ret(4, 1 if found else 0)

    def cell(mm: Machine) -> None:
        seen["cell"] = (mm.read32(mm.reg("ecx")), mm.arg(0), mm.arg(1))
        mm.ret(8, 1 if valid else 0)

    def set_position(mm: Machine) -> None:
        seen["moved"] = (mm.reg("ecx"), struct.unpack("<3f", mm.uc.mem_read(mm.arg(0), 12)))
        mm.ret(4)

    def set_layer(mm: Machine) -> None:
        seen["set_layer"] = True
        mm.ret(4)

    m.stub(PATHFINDER_ADJUST_TO_NEAREST_GROUND_CELL, search)
    m.stub(PATHFINDER_CELL_IS_VALID, cell)
    m.stub(OBJECT_SET_POSITION, set_position)
    m.stub(OBJECT_SET_LAYER, set_layer)

    try:
        m.call(cave, WALL_LAYER, ecx=obj, esi=ESI, edi=EDI)
    except Exception as exc:
        raise AssertionError(
            f"faulted at eip {m.uc.reg_read(UC_X86_REG_EIP):#x}, "
            f"unmapped {[hex(f) for f in m.faults]}"
        ) from exc
    seen.update(
        stopped=m.stopped_at,
        esi=m.reg("esi"),
        edi=m.reg("edi"),
        esp=m.uc.reg_read(UC_X86_REG_ESP),
        obj=obj,
        pathfinder=pathfinder,
    )
    return seen


def _balanced(seen: dict) -> None:
    assert seen["stopped"] == RETURN
    assert (seen["esi"], seen["edi"]) == (ESI, EDI), "esi/edi must survive the cave"
    # `call` pushed the layer and the return address; `ret 4` must pop both.
    assert seen["esp"] == STACK + STACK_SIZE - 0x1000, "the cave must return with ret 4"


def test_a_siege_engine_inside_a_wall_is_put_on_the_nearest_ground_cell() -> None:
    seen = _run()
    _balanced(seen)
    assert not seen["set_layer"]
    pf, searched_from = seen["search"]
    assert pf == seen["pathfinder"]
    assert searched_from == pytest.approx(START)
    assert seen["cell"] == (seen["pathfinder"], 318, 346)
    who, where = seen["moved"]
    assert who == seen["obj"]
    assert where == pytest.approx(FOUND)


def test_an_invalid_cell_leaves_it_where_it_is() -> None:
    seen = _run(valid=False)
    _balanced(seen)
    assert seen["cell"] is not None
    assert seen["moved"] is None
    assert not seen["set_layer"]


def test_no_ground_cell_in_reach_leaves_it_where_it_is() -> None:
    seen = _run(found=False)
    _balanced(seen)
    assert seen["cell"] is None
    assert seen["moved"] is None


def test_infantry_are_still_lifted_and_never_moved() -> None:
    seen = _run(machine=False)
    _balanced(seen)
    assert seen["set_layer"]
    assert seen["search"] is None and seen["moved"] is None


def test_a_siege_engine_already_level_with_the_wall_top_is_not_moved() -> None:
    seen = _run(z=WALL_TOP)
    _balanced(seen)
    assert seen["set_layer"]
    assert seen["search"] is None and seen["moved"] is None


def _movement(layer: int, cell_layer: int, *, machine: bool = True) -> int:
    """Enter the `validMovementPosition` hook; returns where it resumes."""
    data = wall_layer_promotion_image()
    WallLayerPromotionPatch().apply(data)
    m = Machine(bytes(data))
    template = m.alloc(0x200, b"\0" * 0x200)
    if machine:
        m.uc.mem_write(template + KINDOF_MACHINE_BYTE, bytes([KINDOF_MACHINE_MASK]))
    obj = m.alloc(0x100, b"\0" * 0x100)
    m.write32(obj + 4, template)
    cell = m.alloc(0x10, b"\0" * 0x10)
    m.write32(cell + 0xC, cell_layer << 4)
    ebp = m.frame()
    m.write32(ebp + 0xC, layer)
    m.write32(ebp + 0x14, obj)

    def is_wall_layer(mm: Machine) -> None:
        mm.ret(0, 1 if 0x11 <= mm.arg(0) <= 0x40 else 0)

    m.stub(IS_WALL_LAYER, is_wall_layer)
    m.stop_at(VALID_MOVEMENT_WALL_CELL, VALID_MOVEMENT_INVALID, VALID_MOVEMENT_GROUND)
    m.run(VALID_MOVEMENT_WALL_LAYER_TEST, ebp - 0x40, ebp=ebp, esi=cell)
    return m.stopped_at


@pytest.mark.parametrize(
    ("layer", "cell_layer", "machine", "resume", "what"),
    [
        (1, 17, True, VALID_MOVEMENT_INVALID, "a ram on the ground inside a wall's footprint"),
        (1, 63, True, VALID_MOVEMENT_INVALID, "the highest layer a cell can hold"),
        (1, 17, False, VALID_MOVEMENT_GROUND, "infantry: not this patch's business"),
        (1, 1, True, VALID_MOVEMENT_GROUND, "a ram on open ground"),
        (1, 16, True, VALID_MOVEMENT_GROUND, "a ram at the foot of a ramp"),
        (16, 17, True, VALID_MOVEMENT_GROUND, "a ram on the ramp, stepping onto the wall"),
        (17, 17, True, VALID_MOVEMENT_WALL_CELL, "a ram on the wall top: the stock wall test"),
    ],
)
def test_movement_check(layer: int, cell_layer: int, machine: bool, resume: int, what: str) -> None:
    assert _movement(layer, cell_layer, machine=machine) == resume, what


#: A wall band: ground cells with x in 320..329 are stamped with a wall-height layer.
_BAND = range(320, 330)


def _step(
    start: tuple[float, float],
    to: tuple[float, float],
    *,
    layer: int = 1,
    machine: bool = True,
    tower: bool = False,
) -> tuple[tuple[float, float, float], dict]:
    """Enter the locomotor hook with the object at `start` and the step ending at `to`; returns
    the translation `setTransformMatrix` was handed and what else was seen."""
    data = wall_layer_promotion_image()
    WallLayerPromotionPatch().apply(data)
    m = Machine(bytes(data))
    template = m.alloc(0x200, b"\0" * 0x200)
    if machine:
        m.uc.mem_write(template + KINDOF_MACHINE_BYTE, bytes([KINDOF_MACHINE_MASK]))
    if tower:
        m.uc.mem_write(template + KINDOF_SIEGE_TOWER_BYTE, bytes([KINDOF_SIEGE_TOWER_MASK]))
    obj = m.alloc(0x500, b"\0" * 0x500)
    m.write32(obj + 4, template)
    m.write32(obj + OBJECT_LAYER, layer)
    m.uc.mem_write(obj + 0x38, struct.pack("<3f", *start, 50.0))
    loco = m.alloc(0x100, b"\0" * 0x100)
    matrix = loco + LOCOMOTOR_TRANSFORM
    for row, value in enumerate((*to, 52.0)):
        m.uc.mem_write(matrix + 0x10 * row + 0xC, struct.pack("<f", value))
    pathfinder = m.alloc(0x40, b"\0" * 0x40)
    ai = m.alloc(0x40, b"\0" * 0x40)
    m.write32(ai + PATHFINDER_IN_AI, pathfinder)
    m.ensure(FLOAT_TEN)
    m.uc.mem_write(FLOAT_TEN, struct.pack("<f", 10.0))
    m.ensure(THE_AI)
    m.write32(THE_AI, ai)
    stamped = m.alloc(0x10, b"\0" * 0x10)
    m.write32(stamped + 0xC, 17 << 4)
    ground = m.alloc(0x10, b"\0" * 0x10)
    m.write32(ground + 0xC, 1 << 4)
    seen: dict = {"cells": [], "applied": None}

    def get_cell(mm: Machine) -> None:
        grid, cx, cy = mm.arg(0), mm.arg(1), mm.arg(2)
        seen["cells"].append((mm.reg("ecx"), grid, cx, cy))
        mm.ret(0xC, stamped if cx in _BAND else ground)

    def set_transform(mm: Machine) -> None:
        at = mm.arg(0)
        rows = [struct.unpack("<f", mm.uc.mem_read(at + 0x10 * r + 0xC, 4))[0] for r in range(3)]
        seen["applied"] = (mm.reg("ecx"), at, tuple(rows))
        mm.ret(4)

    m.stub(PATHFINDER_GET_CELL, get_cell)
    m.stub(OBJECT_SET_TRANSFORM_MATRIX, set_transform)
    m.stop_at(LOCOMOTOR_APPLY_TRANSFORM_RESUME)
    esp = STACK + STACK_SIZE - 0x1000
    m.run(LOCOMOTOR_APPLY_TRANSFORM, esp, esi=obj, edi=loco, ebx=0xB0B0B0B0)
    assert m.stopped_at == LOCOMOTOR_APPLY_TRANSFORM_RESUME
    assert m.uc.reg_read(UC_X86_REG_ESP) == esp, "the step must leave the stack as stock"
    assert (m.reg("esi"), m.reg("edi"), m.reg("ebx")) == (obj, loco, 0xB0B0B0B0)
    who, at, applied = seen["applied"]
    assert (who, at) == (obj, matrix), "the stock write: the locomotor's matrix, to the object"
    seen["pathfinder"] = pathfinder
    return applied, seen


def test_a_siege_engine_cannot_step_into_a_wall() -> None:
    applied, seen = _step((3195.0, 3461.0), (3201.0, 3461.0))
    assert applied == pytest.approx((3195.0, 3461.0, 50.0)), "the step keeps its position"
    assert seen["cells"][0] == (seen["pathfinder"], 1, 320, 346)


@pytest.mark.parametrize(
    ("start", "to", "kw", "what"),
    [
        ((3185.0, 3461.0), (3190.0, 3461.0), {}, "a step on open ground"),
        ((3205.0, 3461.0), (3209.0, 3461.0), {}, "already inside: it may drive out"),
        ((3195.0, 3461.0), (3201.0, 3461.0), {"machine": False}, "infantry"),
        ((3195.0, 3461.0), (3201.0, 3461.0), {"tower": True}, "a siege tower"),
        ((3195.0, 3461.0), (3201.0, 3461.0), {"layer": 16}, "on a ramp"),
        ((3195.0, 3461.0), (3201.0, 3461.0), {"layer": 17}, "on the wall top"),
    ],
)
def test_other_steps_are_applied(start, to, kw, what) -> None:
    applied, _seen = _step(start, to, **kw)
    assert applied == pytest.approx((*to, 52.0)), what
