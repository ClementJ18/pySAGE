"""Tests for the ranged-stand-off patch.

The cave decides one byte, so what matters is who gets it: archers with any goal, everyone else only
with a position goal, as stock. The gate is run under Unicorn from its first instruction to the end
of the blocked-wait override, over the synthetic stand-in, so the hook, the cave and the stock code
it returns into are tested together. The `MeleeWeapon` clear after it must stay untouched - it is
what makes an archer horde with its swords out walk to contact.
"""

from __future__ import annotations

import pytest

from sage_patch.addresses import (
    ATTACK_APPROACH_MAY_STOP_GATE,
    ATTACK_APPROACH_MAY_STOP_GATE_BYTES,
    ATTACK_APPROACH_MAY_STOP_OFFSET,
    WEAPON_IS_MELEE,
)
from sage_patch.patches.experimental.ranged_stand_off import (
    ANCHORS,
    HOOK_BYTES,
    HOOK_RESUME_VA,
    HOOK_VA,
    SECTION_NAME,
    RangedStandOffPatch,
)
from sage_patch.registry import PATCHES
from sage_patch.utils import find_section, va_to_offset

from .synthetic import ranged_stand_off_image

MELEE_CLEAR_VA = 0x00749DBE
#: The instruction after the blocked-wait override: the gate is done.
GATE_END_VA = 0x00749D9A


def disassemble(blob: bytes, base: int):
    capstone = pytest.importorskip("capstone")
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    return list(md.disasm(blob, base))


def run_gate(*, archer: bool, object_goal: bool, blocked: bool, patched: bool = True) -> int:
    """The state's may-stop byte after the gate, for one attacker."""
    pytest.importorskip("unicorn")
    pytest.importorskip("pefile")
    from unicorn.x86_const import UC_X86_REG_EDI, UC_X86_REG_ESI  # noqa: PLC0415

    from .save_machine import HEAP, Machine  # noqa: PLC0415

    data = ranged_stand_off_image()
    if patched:
        RangedStandOffPatch().apply(data)
    machine = Machine(bytes(data))
    state, ai, unit, template = (HEAP + i * 0x1000 for i in range(4))
    machine.write32(ai + 0x08, unit)
    machine.write32(unit + 0x04, template)
    # Every other KindOf of the two bytes around ARCHER's is set or clear the opposite way.
    machine.uc.mem_write(template + 0x117, bytes([0xFF, 0x20 if archer else 0xDF, 0xFF]))
    machine.uc.mem_write(ai + 0x3B2, bytes([object_goal]))
    machine.uc.mem_write(state + 0x71, bytes([blocked]))
    machine.uc.mem_write(state + ATTACK_APPROACH_MAY_STOP_OFFSET, b"\xcc")
    machine.uc.reg_write(UC_X86_REG_ESI, state)
    machine.uc.reg_write(UC_X86_REG_EDI, ai)
    machine.uc.emu_start(ATTACK_APPROACH_MAY_STOP_GATE, GATE_END_VA, count=50)
    assert machine.uc.reg_read(UC_X86_REG_ESI) == state
    assert machine.uc.reg_read(UC_X86_REG_EDI) == ai
    return machine.uc.mem_read(state + ATTACK_APPROACH_MAY_STOP_OFFSET, 1)[0]


class TestWhoMayStop:
    def test_an_archer_may_stop_on_the_way_to_its_target(self):
        assert run_gate(archer=True, object_goal=True, blocked=False) == 1

    def test_the_same_archer_may_not_in_a_stock_image(self):
        assert run_gate(archer=True, object_goal=True, blocked=False, patched=False) == 0

    @pytest.mark.parametrize("object_goal", [False, True])
    @pytest.mark.parametrize("blocked", [False, True])
    def test_everyone_else_is_as_stock(self, object_goal: bool, blocked: bool):
        case = {"archer": False, "object_goal": object_goal, "blocked": blocked}
        assert run_gate(**case) == run_gate(**case, patched=False)

    @pytest.mark.parametrize(("object_goal", "blocked"), [(False, False), (True, True)])
    def test_an_archer_that_could_already_stop_still_can(self, object_goal: bool, blocked: bool):
        assert run_gate(archer=True, object_goal=object_goal, blocked=blocked) == 1


class TestTheSite:
    def test_it_follows_the_cmp_of_the_gate(self):
        assert HOOK_VA == ATTACK_APPROACH_MAY_STOP_GATE + 7
        assert ATTACK_APPROACH_MAY_STOP_GATE_BYTES[7:14] == HOOK_BYTES

    def test_it_covers_whole_instructions(self):
        insns = disassemble(HOOK_BYTES, HOOK_VA)
        assert [i.mnemonic for i in insns] == ["sete", "cmp"]
        assert insns[-1].address + insns[-1].size == HOOK_RESUME_VA

    def test_the_gate_reads_the_goal_is_object_flag(self):
        insns = disassemble(ATTACK_APPROACH_MAY_STOP_GATE_BYTES, ATTACK_APPROACH_MAY_STOP_GATE)
        assert insns[0].mnemonic == "cmp"
        assert "0x3b2" in insns[0].op_str


class TestMeleeStillCloses:
    def test_it_calls_the_melee_weapon_getter_and_then_clears_the_state_byte(self):
        insns = disassemble(ANCHORS[MELEE_CLEAR_VA], MELEE_CLEAR_VA)
        assert [int(i.op_str, 16) for i in insns if i.mnemonic == "call"] == [WEAPON_IS_MELEE]
        clear = insns[-1]
        assert clear.mnemonic == "mov"
        assert clear.op_str == f"byte ptr [esi + 0x{ATTACK_APPROACH_MAY_STOP_OFFSET:x}], 0"

    def test_the_patch_does_not_overlap_the_clear(self):
        assert HOOK_RESUME_VA <= MELEE_CLEAR_VA


class TestTheExitsItUnblocks:
    @pytest.mark.parametrize("va", [0x00749F1A, 0x0074A231])
    def test_each_arm_opens_by_testing_the_state_byte(self, va: int):
        """Both range exits are gated on the same byte, which is why one site fixes both."""
        insns = disassemble(ANCHORS[va], va)
        assert insns[0].mnemonic == "cmp"
        assert insns[0].op_str == f"byte ptr [esi + 0x{ATTACK_APPROACH_MAY_STOP_OFFSET:x}], 0"


class TestApply:
    def test_it_applies_and_verifies(self):
        data = ranged_stand_off_image()
        RangedStandOffPatch().apply(data)
        assert RangedStandOffPatch().verify(data) == []

    def test_the_hook_jumps_to_the_cave(self):
        data = ranged_stand_off_image()
        RangedStandOffPatch().apply(data)
        located = find_section(data, SECTION_NAME)
        off = va_to_offset(data, HOOK_VA)
        assert located is not None and off is not None
        jump = disassemble(bytes(data[off : off + 5]), HOOK_VA)[0]
        assert (jump.mnemonic, int(jump.op_str, 16)) == ("jmp", located[0])

    def test_it_leaves_every_anchor_untouched(self):
        data = ranged_stand_off_image()
        RangedStandOffPatch().apply(data)
        for va, expected in ANCHORS.items():
            off = va_to_offset(data, va)
            assert off is not None
            assert bytes(data[off : off + len(expected)]) == expected

    def test_a_stock_image_does_not_verify(self):
        assert RangedStandOffPatch().verify(ranged_stand_off_image()) != []

    def test_it_is_detected_once_applied(self):
        data = ranged_stand_off_image()
        RangedStandOffPatch().apply(data)
        assert RangedStandOffPatch.detect(data) is not None

    def test_it_is_not_detected_in_a_stock_image(self):
        assert RangedStandOffPatch.detect(ranged_stand_off_image()) is None

    def test_applying_twice_raises(self):
        data = ranged_stand_off_image()
        RangedStandOffPatch().apply(data)
        with pytest.raises(ValueError):
            RangedStandOffPatch().apply(data)

    @pytest.mark.parametrize("va", sorted(ANCHORS))
    def test_a_moved_anchor_refuses_the_build(self, va: int):
        data = ranged_stand_off_image()
        off = va_to_offset(data, va)
        assert off is not None
        data[off] ^= 0xFF
        with pytest.raises(ValueError, match="unexpected build"):
            RangedStandOffPatch().apply(data)

    def test_a_moved_site_refuses_the_build(self):
        data = ranged_stand_off_image()
        off = va_to_offset(data, HOOK_VA)
        assert off is not None
        data[off] ^= 0xFF
        with pytest.raises(ValueError):
            RangedStandOffPatch().apply(data)

    def test_an_unmapped_image_is_reported_not_crashed(self):
        assert RangedStandOffPatch().verify(bytearray(0x200)) != []

    def test_it_is_registered_as_experimental(self):
        assert PATCHES[RangedStandOffPatch.name] is RangedStandOffPatch
        assert RangedStandOffPatch.experimental
