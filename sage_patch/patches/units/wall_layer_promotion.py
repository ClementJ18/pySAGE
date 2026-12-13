"""Stop siege engines being lifted onto walls they are pushed against.

A wall stamps its layer into every pathfind cell its polygon touches, and the pathfinder moves an
object onto a layer when the cell under its centre names one more than 10 units above it. A wide
siege engine pushed into a wall gets its centre into a stamped cell and is lifted a storey. All
three `setLayer` calls are re-aimed at a gate in a `.wallyr` section, which refuses to lift a
`MACHINE` onto a wall-height layer more than 10 units above it and moves it instead to the
nearest passable ground cell outside the wall. `validMovementPosition` also refuses a `MACHINE` on
the ground a cell the wall's footprint stamps. The locomotor's step, which is what actually moves
a siege engine and overwrites any other move that frame, keeps one on the ground from driving
into a stamped cell from outside. Siege towers and ramps are unaffected.

Derivation: `../docs/wall-layer-promotion.md`.
"""

from __future__ import annotations

import struct

from ...addresses import (
    FLOAT_TEN,
    IS_WALL_LAYER,
    IS_WALL_LAYER_ENTRY,
    KINDOF_MACHINE_BYTE,
    KINDOF_MACHINE_MASK,
    KINDOF_SIEGE_TOWER_BYTE,
    KINDOF_SIEGE_TOWER_MASK,
    LAYER_AFTER_MOVE_SET_CALL,
    LAYER_AFTER_MOVE_SET_CALL_ENTRY,
    LAYER_SET_ARGS_ENTRY,
    LOCOMOTOR_APPLY_TRANSFORM,
    LOCOMOTOR_APPLY_TRANSFORM_BYTES,
    LOCOMOTOR_APPLY_TRANSFORM_RESUME,
    LOCOMOTOR_APPLY_TRANSFORM_RESUME_BYTES,
    LOCOMOTOR_TRANSFORM,
    OBJECT_LAYER,
    OBJECT_POSITION_Z,
    OBJECT_SET_LAYER,
    OBJECT_SET_LAYER_ENTRY,
    OBJECT_SET_POSITION,
    OBJECT_SET_POSITION_ENTRY,
    OBJECT_SET_TRANSFORM_MATRIX,
    OBJECT_SET_TRANSFORM_MATRIX_ENTRY,
    PATHFINDER_ADJUST_TO_NEAREST_GROUND_CELL,
    PATHFINDER_ADJUST_TO_NEAREST_GROUND_CELL_ENTRY,
    PATHFINDER_CELL_IS_VALID,
    PATHFINDER_CELL_IS_VALID_ENTRY,
    PATHFINDER_GET_CELL,
    PATHFINDER_GET_CELL_ENTRY,
    PATHFINDER_IN_AI,
    PATHFINDER_WALL_HEIGHTS,
    PHYSICS_LAYER_SET_CALL,
    PHYSICS_LAYER_SET_CALL_ENTRY,
    TERRAIN_GET_LAYER_FOR_DESTINATION,
    THE_AI,
    VALID_MOVEMENT_GROUND,
    VALID_MOVEMENT_GROUND_BYTES,
    VALID_MOVEMENT_INVALID,
    VALID_MOVEMENT_INVALID_BYTES,
    VALID_MOVEMENT_WALL_CELL,
    VALID_MOVEMENT_WALL_CELL_BYTES,
    VALID_MOVEMENT_WALL_LAYER_TEST,
    VALID_MOVEMENT_WALL_LAYER_TEST_BYTES,
    WALL_LAYER_FIRST,
    WALL_LAYER_LAST,
    WALL_LAYER_PROMOTION,
    WALL_LAYER_PROMOTION_ENTRY,
    WALL_LAYER_PROMOTION_SET_ARGS,
    WALL_LAYER_PROMOTION_SET_CALL,
    WALL_LAYER_PROMOTION_SET_CALL_ENTRY,
)
from ...asm import JA, JG, JL, JNE, JNZ, JZ, Asm
from ...patcher import Patch
from ...utils import allocate_section, apply_byte_patch, find_section, va_to_offset

__all__ = [
    "ANCHORS",
    "HOOK_SITES",
    "SECTION_NAME",
    "WallLayerPromotionPatch",
    "build_code",
    "locomotor_check_va",
    "movement_check_va",
]

SECTION_NAME = ".wallyr"  # 7 chars: the PE name field is 8 bytes and truncates silently

#: Object struct offset of the `ThingTemplate *`.
_OBJECT_TEMPLATE = 0x04
#: Object struct offset of its world `Coord3D`.
_OBJECT_POSITION = 0x38
#: World units per pathfind cell.
_CELL_SIZE = 10
#: `Locomotor` offsets of its step's translation: the matrix at `+0x68`, rows `+0xC`, `+0x1C`,
#: `+0x2C`.
_STEP_X = LOCOMOTOR_TRANSFORM + 0x0C
_STEP_Y = LOCOMOTOR_TRANSFORM + 0x1C
_STEP_Z = LOCOMOTOR_TRANSFORM + 0x2C

# IMAGE_SCN_CNT_CODE | MEM_EXECUTE | MEM_READ - the cave is pure code and is never written.
_CHARACTERISTICS = 0x20 | 0x20000000 | 0x40000000

#: Every `setLayer` call that can put a moving object on a wall, as
#: `(call va, its stock five bytes, the va of the three bytes that set its arguments)`. All
#: three share the `push eax; mov ecx, esi` prologue, so one cave serves them all.
HOOK_SITES = (
    (
        WALL_LAYER_PROMOTION_SET_CALL,
        WALL_LAYER_PROMOTION_SET_CALL_ENTRY,
        WALL_LAYER_PROMOTION_SET_ARGS,
    ),
    (
        LAYER_AFTER_MOVE_SET_CALL,
        LAYER_AFTER_MOVE_SET_CALL_ENTRY,
        LAYER_AFTER_MOVE_SET_CALL - 3,
    ),
    (PHYSICS_LAYER_SET_CALL, PHYSICS_LAYER_SET_CALL_ENTRY, PHYSICS_LAYER_SET_CALL - 3),
)

#: The first instruction at each address the cave jumps to, plus the two sites whose register use
#: the cave depends on, as a `{va: bytes}` map. A build whose layout moved fails here instead of
#: on a wild jump or a gate that tests the wrong object.
ANCHORS = {
    WALL_LAYER_PROMOTION: WALL_LAYER_PROMOTION_ENTRY,  # the `h > z + 10` promotion
    TERRAIN_GET_LAYER_FOR_DESTINATION: bytes.fromhex("558bec5151"),  # the resolver feeding 2 & 3
    OBJECT_SET_LAYER: OBJECT_SET_LAYER_ENTRY,  # the call the cave stands in front of
    OBJECT_SET_POSITION: OBJECT_SET_POSITION_ENTRY,  # the push back out
    PATHFINDER_ADJUST_TO_NEAREST_GROUND_CELL: PATHFINDER_ADJUST_TO_NEAREST_GROUND_CELL_ENTRY,
    PATHFINDER_CELL_IS_VALID: PATHFINDER_CELL_IS_VALID_ENTRY,
    IS_WALL_LAYER: IS_WALL_LAYER_ENTRY,  # replayed by the movement check
    VALID_MOVEMENT_WALL_CELL: VALID_MOVEMENT_WALL_CELL_BYTES,
    VALID_MOVEMENT_INVALID: VALID_MOVEMENT_INVALID_BYTES,
    VALID_MOVEMENT_GROUND: VALID_MOVEMENT_GROUND_BYTES,
    PATHFINDER_GET_CELL: PATHFINDER_GET_CELL_ENTRY,
    OBJECT_SET_TRANSFORM_MATRIX: OBJECT_SET_TRANSFORM_MATRIX_ENTRY,
    LOCOMOTOR_APPLY_TRANSFORM_RESUME: LOCOMOTOR_APPLY_TRANSFORM_RESUME_BYTES,
    **{args_va: LAYER_SET_ARGS_ENTRY for _va, _stock, args_va in HOOK_SITES},
}


def build_code(base_va: int) -> bytes:
    """The section: the layer gate at its start, then the movement and locomotor checks."""
    return _build(base_va)[0]


def movement_check_va(base_va: int) -> int:
    """Where the movement check starts, for a section at `base_va`."""
    return _build(base_va)[1]


def locomotor_check_va(base_va: int) -> int:
    """Where the locomotor check starts, for a section at `base_va`."""
    return _build(base_va)[2]


def _build(base_va: int) -> tuple[bytes, int, int]:
    """The gate. Entered by `call`, so it leaves the stack exactly as `setLayer` would.

    On entry `ecx` is the `Object *` and `[esp+4]` is the layer about to be set, at all three
    sites. `eax`, `edx` and `xmm0` are free: every resume point reloads what it needs, and all
    three are caller-clobbered across the call this stands in for. The refusal saves the `esi` and
    `edi` it uses.
    """
    a = Asm(base_va)
    a.emit(0x8B, 0x44, 0x24, 0x04)  # mov eax, [esp+4]      ; the layer about to be set

    # Layer 16 is the ramp, and everything below it is ground or a slot layer. Only a wall-height
    # layer can be the teleport, so anything else goes through untouched whatever the object is -
    # this is what keeps a siege engine's climb up a ramp working.
    a.emit(0x83, 0xF8, WALL_LAYER_FIRST)  # cmp eax, 0x11
    a.jcc(JL, "allow")
    a.emit(0x83, 0xF8, WALL_LAYER_LAST)  # cmp eax, 0x40
    a.jcc(JG, "allow")

    # A wall-height layer. Is this a siege engine? `Object+0x04` is the `ThingTemplate` and the
    # `KindOf` mask lives inside it, so the test is two loads and no call.
    a.emit(0x8B, 0x51, _OBJECT_TEMPLATE)  # mov edx, [ecx+4]      ; ThingTemplate *
    a.emit(0x85, 0xD2)  # test edx, edx
    a.jcc(JZ, "allow")  # no template: leave the engine's behaviour alone
    a.emit(0xF6, 0x82, *struct.pack("<I", KINDOF_MACHINE_BYTE), KINDOF_MACHINE_MASK)
    a.jcc(JZ, "allow")  # test byte [edx+0x109], 0x08   ; not MACHINE

    # A siege engine being put on a wall. Is it already up there, or is this the teleport? The
    # engine's own answer to "near enough to the same level" is 10 units, and it is the constant
    # used by both arms of the promotion, so the gate reuses it rather than inventing a threshold.
    # Measured: arriving off a ramp is +0.0, the glitch is +53.4.
    a.emit(0xA1, *struct.pack("<I", THE_AI))  # mov eax, [TheAI]
    a.emit(0x85, 0xC0)  # test eax, eax
    a.jcc(JZ, "allow_reload")
    a.emit(0x8B, 0x50, PATHFINDER_IN_AI)  # mov edx, [eax+0x10]   ; the Pathfinder
    a.emit(0x85, 0xD2)  # test edx, edx
    a.jcc(JZ, "allow_reload")
    a.emit(0x8B, 0x44, 0x24, 0x04)  # mov eax, [esp+4]      ; the layer again
    # movss xmm0, [edx + eax*4 + 0x1BE78]   ; that layer's flat surface height
    a.emit(0xF3, 0x0F, 0x10, 0x84, 0x82, *struct.pack("<I", PATHFINDER_WALL_HEIGHTS))
    a.emit(0xF3, 0x0F, 0x5C, 0x41, OBJECT_POSITION_Z)  # subss xmm0, [ecx+0x40]   ; - obj->z
    a.emit(0x0F, 0x2F, 0x05, *struct.pack("<I", FLOAT_TEN))  # comiss xmm0, [10.0f]
    a.jcc(JA, "refuse")  # more than a step above: the teleport

    a.label("allow_reload")
    a.label("allow")
    # Tail-call the engine's own `setLayer`: its `ret 4` pops the argument and returns straight to
    # the instruction after the hooked call, so the stack is identical to the stock path.
    a.jmp_absolute(OBJECT_SET_LAYER)

    a.label("refuse")
    # Leave the layer alone and put the siege engine back on the ground outside the wall: the
    # nearest ground-layer cell that is not water, cliff, obstacle or impassable. Left where it
    # is, its centre stays inside the wall's footprint, whose cells are clear at ground level, so
    # it could drive on through the wall. No such cell within the search: leave it where it is.
    a.emit(0x56)  # push esi
    a.emit(0x57)  # push edi
    a.emit(0x8B, 0xF1)  # mov esi, ecx              ; the Object
    a.emit(0x83, 0xEC, 0x10)  # sub esp, 0x10       ; Coord3D at [esp], Pathfinder slot at +0xC
    for disp in (0, 4, 8):
        a.emit(0x8B, 0x46, _OBJECT_POSITION + disp)  # mov eax, [esi+0x38+disp]
        a.emit(0x89, 0x44, 0x24, disp)  # mov [esp+disp], eax
    a.emit(0xA1, *struct.pack("<I", THE_AI))  # mov eax, [TheAI]
    a.emit(0x8B, 0x78, PATHFINDER_IN_AI)  # mov edi, [eax+0x10]   ; checked non-null above
    a.emit(0x89, 0x7C, 0x24, 0x0C)  # mov [esp+0xc], edi      ; the slot the cell test reads
    a.emit(0x54)  # push esp                         ; &pos
    a.emit(0x8B, 0xCF)  # mov ecx, edi
    a.call_absolute(PATHFINDER_ADJUST_TO_NEAREST_GROUND_CELL)  # ret 4, al = found
    a.emit(0x84, 0xC0)  # test al, al
    a.jcc(JZ, "stay")
    # The found cell, back from the position it was written as (cell * 10 + 1, never negative).
    a.emit(0xB9, *struct.pack("<I", _CELL_SIZE))  # mov ecx, 10
    a.emit(0xF3, 0x0F, 0x2C, 0x44, 0x24, 0x04)  # cvttss2si eax, [esp+4]   ; y
    a.emit(0x99)  # cdq
    a.emit(0xF7, 0xF9)  # idiv ecx
    a.emit(0x50)  # push eax                         ; cellY
    a.emit(0xB9, *struct.pack("<I", _CELL_SIZE))  # mov ecx, 10
    a.emit(0xF3, 0x0F, 0x2C, 0x44, 0x24, 0x04)  # cvttss2si eax, [esp+4]   ; x
    a.emit(0x99)  # cdq
    a.emit(0xF7, 0xF9)  # idiv ecx
    a.emit(0x50)  # push eax                         ; cellX
    a.emit(0x8D, 0x4C, 0x24, 0x14)  # lea ecx, [esp+0x14]    ; the Pathfinder slot
    a.call_absolute(PATHFINDER_CELL_IS_VALID)  # ret 8, al = valid
    a.emit(0x84, 0xC0)  # test al, al
    a.jcc(JZ, "stay")
    a.emit(0x54)  # push esp                         ; &pos
    a.emit(0x8B, 0xCE)  # mov ecx, esi
    a.call_absolute(OBJECT_SET_POSITION)  # ret 4
    a.label("stay")
    a.emit(0x83, 0xC4, 0x10)  # add esp, 0x10
    a.emit(0x5F)  # pop edi
    a.emit(0x5E)  # pop esi
    # Drop the argument the way `setLayer` would have.
    a.emit(0xC2, 0x04, 0x00)  # ret 4

    # `validMovementPosition`, after `getCell`: `esi` the cell (not null), `[ebp+0xc]` the layer,
    # `[ebp+0x14]` the object. Replays the wall-layer test, then adds the ground rule the engine
    # lacks: a siege engine on the ground may not stand on a cell a wall's footprint stamps.
    movement = a.va
    a.emit(0xFF, 0x75, 0x0C)  # push dword [ebp+0xc]
    a.call_absolute(IS_WALL_LAYER)
    a.emit(0x59)  # pop ecx
    a.emit(0x84, 0xC0)  # test al, al
    a.jcc(JZ, "not_wall_layer")
    a.jmp_absolute(VALID_MOVEMENT_WALL_CELL)  # stock: the cell must be this wall's
    a.label("not_wall_layer")
    a.emit(0x83, 0x7D, 0x0C, 0x01)  # cmp dword [ebp+0xc], 1   ; the ground layer
    a.jcc(JNE, "ground_checks")
    a.emit(0x8B, 0x46, 0x0C)  # mov eax, [esi+0xc]
    a.emit(0xC1, 0xE8, 0x04)  # shr eax, 4
    a.emit(0x83, 0xE0, 0x3F)  # and eax, 0x3f                ; the layer stamped on the cell
    a.emit(0x83, 0xF8, WALL_LAYER_FIRST)  # cmp eax, 0x11
    a.jcc(JL, "ground_checks")
    a.emit(0x83, 0xF8, WALL_LAYER_LAST)  # cmp eax, 0x40
    a.jcc(JG, "ground_checks")
    a.emit(0x8B, 0x45, 0x14)  # mov eax, [ebp+0x14]       ; the object
    a.emit(0x85, 0xC0)  # test eax, eax
    a.jcc(JZ, "ground_checks")
    a.emit(0x8B, 0x40, _OBJECT_TEMPLATE)  # mov eax, [eax+4]
    a.emit(0x85, 0xC0)  # test eax, eax
    a.jcc(JZ, "ground_checks")
    a.emit(0xF6, 0x80, *struct.pack("<I", KINDOF_MACHINE_BYTE), KINDOF_MACHINE_MASK)
    a.jcc(JNZ, "wall_cell_for_machine")  # test byte [eax+0x109], 0x08   ; MACHINE
    a.label("ground_checks")
    a.jmp_absolute(VALID_MOVEMENT_GROUND)
    a.label("wall_cell_for_machine")
    a.jmp_absolute(VALID_MOVEMENT_INVALID)

    # The locomotor writing its step: `esi` the Object, `edi` the Locomotor, whose own matrix is
    # the step. It is the only thing that drives a siege engine, and it overwrites any other move
    # made that frame, the push-out included. A siege engine on the ground may not step from
    # outside a wall's footprint into it: the step keeps its turn but not its translation. One
    # already inside may drive, so it can leave. Siege towers drive up to walls on purpose.
    locomotor = a.va
    a.emit(0x83, 0xBE, *struct.pack("<I", OBJECT_LAYER), 0x01)  # cmp dword [esi+0x428], 1
    a.jcc(JNE, "apply_step")
    a.emit(0x8B, 0x46, _OBJECT_TEMPLATE)  # mov eax, [esi+4]
    a.emit(0x85, 0xC0)  # test eax, eax
    a.jcc(JZ, "apply_step")
    a.emit(0xF6, 0x80, *struct.pack("<I", KINDOF_MACHINE_BYTE), KINDOF_MACHINE_MASK)
    a.jcc(JZ, "apply_step")  # not MACHINE
    a.emit(0xF6, 0x80, *struct.pack("<I", KINDOF_SIEGE_TOWER_BYTE), KINDOF_SIEGE_TOWER_MASK)
    a.jcc(JNZ, "apply_step")  # SIEGE_TOWER
    a.emit(0xF3, 0x0F, 0x10, 0x47, _STEP_X)  # movss xmm0, [edi+0x74]
    a.emit(0xF3, 0x0F, 0x10, 0x8F, *struct.pack("<I", _STEP_Y))  # movss xmm1, [edi+0x84]
    a.call("stamped")
    a.emit(0x84, 0xC0)  # test al, al
    a.jcc(JZ, "apply_step")  # the step lands outside every wall
    a.emit(0xF3, 0x0F, 0x10, 0x46, _OBJECT_POSITION)  # movss xmm0, [esi+0x38]
    a.emit(0xF3, 0x0F, 0x10, 0x4E, _OBJECT_POSITION + 4)  # movss xmm1, [esi+0x3c]
    a.call("stamped")
    a.emit(0x84, 0xC0)  # test al, al
    a.jcc(JNZ, "apply_step")  # already inside
    for disp, step in ((0, _STEP_X), (4, _STEP_Y), (8, _STEP_Z)):
        a.emit(0x8B, 0x46, _OBJECT_POSITION + disp)  # mov eax, [esi+0x38+disp]
        a.emit(0x89, 0x87, *struct.pack("<I", step))  # mov [edi+step], eax
    a.label("apply_step")
    a.emit(0x8D, 0x47, LOCOMOTOR_TRANSFORM)  # lea eax, [edi+0x68]   ; the stock write
    a.emit(0x50)  # push eax
    a.emit(0x8B, 0xCE)  # mov ecx, esi
    a.call_absolute(OBJECT_SET_TRANSFORM_MATRIX)
    a.jmp_absolute(LOCOMOTOR_APPLY_TRANSFORM_RESUME)

    # `al` = 1 when the ground cell under (xmm0, xmm1) is stamped with a wall-height layer.
    # Clobbers eax, ecx, edx, xmm0, xmm1.
    a.label("stamped")
    a.emit(0x8B, 0x0D, *struct.pack("<I", THE_AI))  # mov ecx, [TheAI]
    a.emit(0x85, 0xC9)  # test ecx, ecx
    a.jcc(JZ, "not_stamped")
    a.emit(0x8B, 0x49, PATHFINDER_IN_AI)  # mov ecx, [ecx+0x10]   ; the Pathfinder
    a.emit(0x85, 0xC9)  # test ecx, ecx
    a.jcc(JZ, "not_stamped")
    a.emit(0xF3, 0x0F, 0x5E, 0x05, *struct.pack("<I", FLOAT_TEN))  # divss xmm0, [10.0f]
    a.emit(0xF3, 0x0F, 0x5E, 0x0D, *struct.pack("<I", FLOAT_TEN))  # divss xmm1, [10.0f]
    a.emit(0xF3, 0x0F, 0x2C, 0xC1)  # cvttss2si eax, xmm1
    a.emit(0x50)  # push eax                         ; cellY
    a.emit(0xF3, 0x0F, 0x2C, 0xC0)  # cvttss2si eax, xmm0
    a.emit(0x50)  # push eax                         ; cellX
    a.emit(0x6A, 0x01)  # push 1                     ; the ground grid
    a.call_absolute(PATHFINDER_GET_CELL)  # ret 0xc, null off the grid
    a.emit(0x85, 0xC0)  # test eax, eax
    a.jcc(JZ, "not_stamped")
    a.emit(0x8B, 0x40, 0x0C)  # mov eax, [eax+0xc]
    a.emit(0xC1, 0xE8, 0x04)  # shr eax, 4
    a.emit(0x83, 0xE0, 0x3F)  # and eax, 0x3f               ; the layer stamped on the cell
    a.emit(0x83, 0xF8, WALL_LAYER_FIRST)  # cmp eax, 0x11
    a.jcc(JL, "not_stamped")
    a.emit(0x83, 0xF8, WALL_LAYER_LAST)  # cmp eax, 0x40
    a.jcc(JG, "not_stamped")
    a.emit(0xB0, 0x01)  # mov al, 1
    a.emit(0xC3)  # ret
    a.label("not_stamped")
    a.emit(0x33, 0xC0)  # xor eax, eax
    a.emit(0xC3)  # ret
    return a.finish(), movement, locomotor


def _movement_hook(section_va: int) -> bytes:
    """The 8 bytes at `VALID_MOVEMENT_WALL_LAYER_TEST`: a `jmp` to the movement check, `nop`s."""
    site = VALID_MOVEMENT_WALL_LAYER_TEST
    jump = bytes([0xE9]) + struct.pack("<i", movement_check_va(section_va) - (site + 5))
    return jump + b"\x90" * (len(VALID_MOVEMENT_WALL_LAYER_TEST_BYTES) - len(jump))


def _locomotor_hook(section_va: int) -> bytes:
    """The 11 bytes at `LOCOMOTOR_APPLY_TRANSFORM`: a `jmp` to the locomotor check, `nop`s."""
    site = LOCOMOTOR_APPLY_TRANSFORM
    jump = bytes([0xE9]) + struct.pack("<i", locomotor_check_va(section_va) - (site + 5))
    return jump + b"\x90" * (len(LOCOMOTOR_APPLY_TRANSFORM_BYTES) - len(jump))


class WallLayerPromotionPatch(Patch):
    name = "wall-layer-promotion"
    author = "officialNecro"
    runtime_verified = ""
    description = (
        "Stop siege engines being teleported onto walls they walked past, or driving inside a "
        "wall's footprint: one pushed into a wall is put back on the nearest passable ground "
        "outside it. Ramps still work. No INI change"
    )

    def apply(self, data: bytearray) -> None:
        for va, _stock, _args in HOOK_SITES:
            if va_to_offset(data, va) is None:
                raise ValueError(f"{va:#010x} is not mapped - not the expected build")
        self._check_anchors(data)
        section_va = allocate_section(data, SECTION_NAME, build_code, _CHARACTERISTICS)
        for va, stock, _args in HOOK_SITES:
            off = va_to_offset(data, va)
            assert off is not None  # checked above, before anything was written
            # Each hook stays a `call` - only its target moves - so the cave is entered with the
            # engine's return address already on the stack.
            call = bytes([0xE8]) + struct.pack("<i", section_va - (va + 5))
            apply_byte_patch(
                data,
                off,
                stock,
                call,
                f"setLayer at {va:#010x} -> wall-layer-promotion gate",
            )
        off = va_to_offset(data, VALID_MOVEMENT_WALL_LAYER_TEST)
        if off is None:
            raise ValueError(f"{VALID_MOVEMENT_WALL_LAYER_TEST:#010x} is not mapped")
        apply_byte_patch(
            data,
            off,
            VALID_MOVEMENT_WALL_LAYER_TEST_BYTES,
            _movement_hook(section_va),
            "validMovementPosition -> siege engines off wall cells",
        )
        off = va_to_offset(data, LOCOMOTOR_APPLY_TRANSFORM)
        if off is None:
            raise ValueError(f"{LOCOMOTOR_APPLY_TRANSFORM:#010x} is not mapped")
        apply_byte_patch(
            data,
            off,
            LOCOMOTOR_APPLY_TRANSFORM_BYTES,
            _locomotor_hook(section_va),
            "locomotor step -> siege engines kept out of walls",
        )

    @staticmethod
    def _check_anchors(data: bytes | bytearray) -> None:
        for va, expected in ANCHORS.items():
            off = va_to_offset(data, va)
            if off is None:
                raise ValueError(f"{va:#010x} is not mapped - not the expected build")
            got = bytes(data[off : off + len(expected)])
            if got != expected:
                raise ValueError(
                    f"{va:#010x} holds {got.hex()}, expected {expected.hex()} - the wall-layer "
                    "promotion's layout is not this build's, so the gate would test the wrong "
                    "object or return to the wrong place"
                )

    def verify(self, data: bytes | bytearray) -> list[str]:
        problems: list[str] = []
        located = find_section(data, SECTION_NAME)
        if located is None:
            return [f"{SECTION_NAME} section is absent"]
        section_va, section_off, _ = located
        for va, _stock, _args in HOOK_SITES:
            off = va_to_offset(data, va)
            if off is None:
                problems.append(f"{va:#010x} is not mapped by any section")
                continue
            if data[off] != 0xE8:
                problems.append(f"{va:#010x} is not a call - that hook is not installed")
                continue
            target = va + 5 + struct.unpack_from("<i", data, off + 1)[0]
            if target != section_va:
                problems.append(
                    f"hook at {va:#010x} calls {target:#010x}, expected {section_va:#010x}"
                )
        off = va_to_offset(data, VALID_MOVEMENT_WALL_LAYER_TEST)
        hook = _movement_hook(section_va)
        if off is None or bytes(data[off : off + len(hook)]) != hook:
            problems.append("the validMovementPosition hook is not installed")
        off = va_to_offset(data, LOCOMOTOR_APPLY_TRANSFORM)
        hook = _locomotor_hook(section_va)
        if off is None or bytes(data[off : off + len(hook)]) != hook:
            problems.append("the locomotor hook is not installed")
        code = build_code(section_va)
        if bytes(data[section_off : section_off + len(code)]) != code:
            problems.append(f"the {SECTION_NAME} cave does not hold the expected gate")
        return problems
