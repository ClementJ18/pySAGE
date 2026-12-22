"""Let archers ordered to attack a target stop as soon as it is in weapon range.

The attack-path search gives each unit a firing cell no ally has claimed, and once the cells at the
edge of the weapon's range are taken it hands out ones much closer to the target. The
attack-approach state walks there without testing range on the way. This opens its range exit for
`KindOf ARCHER`, so an archer horde stops at the edge of its range even where it overlaps another.

The cave replaces the `sete al` of the may-stop gate and the `cmp` after it. The engine's own
`MeleeWeapon` test still closes the exit downstream, so an archer horde switched to a melee weapon
walks to contact.

Derivation: `../../docs/ranged-approach-overshoot.md`.
"""

from __future__ import annotations

from ...addresses import (
    ATTACK_APPROACH_MAY_STOP_GATE,
    KINDOF_ARCHER_BIT,
    KINDOF_ARCHER_BYTE,
    OBJECT_THING_TEMPLATE,
)
from ...asm import JE, Asm
from ...patcher import Patch
from ...utils import (
    allocate_section,
    apply_byte_patch,
    file_offset,
    find_section,
    jmp_rel32,
    u32,
)

__all__ = [
    "ANCHORS",
    "HOOK_BYTES",
    "HOOK_RESUME_VA",
    "HOOK_VA",
    "SECTION_NAME",
    "RangedStandOffPatch",
    "build_cave",
]

SECTION_NAME = ".rngstop"  # <= 8 chars: the PE name field is 8 bytes and truncates silently

#: CNT_CODE | MEM_EXECUTE | MEM_READ
_CHARACTERISTICS = 0x60000020

#: `sete al` / `cmp byte [esi+0x71], 0` inside the gate: `al` becomes "this state may end because
#: the target is in range". `edi` is the `AIUpdateInterface`, `esi` the state, `ecx` is dead.
HOOK_VA = ATTACK_APPROACH_MAY_STOP_GATE + 7
HOOK_BYTES = bytes.fromhex("0f94c0807e7100")
HOOK_RESUME_VA = HOOK_VA + len(HOOK_BYTES)

#: `AIUpdateInterface::m_object`, the unit the module belongs to.
_AI_OBJECT = 0x08

#: Sites asserted but not rewritten. In order: the `cmp` whose flags the cave reads; the store and
#: the blocked-wait override it returns to; the `MeleeWeapon` clear that keeps melee closing; the
#: in-range exit this unblocks; the no-victim arm's copy of the same read; and the `setGoalObject`
#: call and stamp that make the flag one in the first place.
ANCHORS = {
    ATTACK_APPROACH_MAY_STOP_GATE: bytes.fromhex("80bfb203000000"),
    HOOK_RESUME_VA: bytes.fromhex("88466e7404c6466e01"),
    0x00749DBE: bytes.fromhex("8b4804e8937dcfff84c07404c6466e00"),
    0x00749F1A: bytes.fromhex("807e6e00742b837df8007425807dfe00"),
    0x0074A231: bytes.fromhex("807e6e00744d8b4df885c9"),
    0x00749C8D: bytes.fromhex("e8709bf1ff"),
    0x00663872: bytes.fromhex("c683b203000001"),
}


def build_cave(base: int) -> bytes:
    a = Asm(base)
    a.emit(b"\x0f\x94\xc0")  # sete al                    ; stock: the goal is a position
    a.emit(b"\x8b\x4f", _AI_OBJECT)  # mov ecx, [edi+8]    ; the attacker
    a.emit(b"\x8b\x49", OBJECT_THING_TEMPLATE)  # mov ecx, [ecx+4]
    a.emit(b"\xf6\x81", u32(KINDOF_ARCHER_BYTE), KINDOF_ARCHER_BIT)  # test byte [ecx+0x118], 0x20
    a.jcc_short(JE, "stock")
    a.emit(b"\xb0\x01")  # mov al, 1
    a.label("stock")
    a.emit(b"\x80\x7e\x71\x00")  # cmp byte [esi+0x71], 0  ; the gate branches on it after the store
    a.jmp_absolute(HOOK_RESUME_VA)
    return a.finish()


def _hook(base: int) -> bytes:
    return jmp_rel32(HOOK_VA, base, len(HOOK_BYTES))


class RangedStandOffPatch(Patch):
    """End an archer's attack approach when the target is in weapon range."""

    name = "ranged-stand-off"
    author = "officialNecro"
    experimental = True
    description = (
        "Archers (KindOf ARCHER, on the horde for a horde) given an attack order stop as soon as "
        "the target is in weapon range and in line of fire, overlapping allies if they have to, "
        "instead of walking on to a free firing position that can be far closer to the enemy. "
        "Weapons with MeleeWeapon = Yes still walk to contact. No INI change; every peer needs "
        "the same binary"
    )

    def apply(self, data: bytearray) -> None:
        self._check_anchors(data)
        if find_section(data, SECTION_NAME) is not None:
            raise ValueError(f"{SECTION_NAME} section already exists")
        site = file_offset(data, HOOK_VA)
        got = bytes(data[site : site + len(HOOK_BYTES)])
        if got != HOOK_BYTES:
            raise ValueError(
                f"unexpected build: 0x{HOOK_VA:08x} is {got.hex()}, expected {HOOK_BYTES.hex()}"
            )
        base = allocate_section(data, SECTION_NAME, build_cave, _CHARACTERISTICS)
        apply_byte_patch(data, site, HOOK_BYTES, _hook(base), f"{self.name} hook @0x{HOOK_VA:08x}")

    def verify(self, data: bytes | bytearray) -> list[str]:
        located = find_section(data, SECTION_NAME)
        if located is None:
            return [f"{SECTION_NAME} section is absent"]
        base, off, _ = located
        problems = []
        cave = build_cave(base)
        if bytes(data[off : off + len(cave)]) != cave:
            problems.append(f"the {SECTION_NAME} cave does not hold the expected code")
        site = file_offset(data, HOOK_VA)
        if bytes(data[site : site + len(HOOK_BYTES)]) != _hook(base):
            problems.append(f"the may-stop gate @0x{HOOK_VA:08x} does not jump to the cave")
        return problems

    @staticmethod
    def _check_anchors(data: bytes | bytearray) -> None:
        for va, expected in ANCHORS.items():
            off = file_offset(data, va)
            got = bytes(data[off : off + len(expected)])
            if got != expected:
                raise ValueError(
                    f"unexpected build: 0x{va:08x} is {got.hex()}, expected {expected.hex()} - "
                    "this is not the game.dat these addresses were read from"
                )
