"""Run the script action framework's host, registrars and guards as x86, with the engine's string
setter and dispatcher epilogue stood in for."""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

import pytest

from sage_patch import addresses as ad
from sage_patch.asm import Asm
from sage_patch.patches.utils import script_actions as sa
from sage_patch.utils import call_rel32, u32

pytest.importorskip("unicorn", reason="the cave emulator requires the patch extra")
from unicorn import UC_ARCH_X86, UC_HOOK_CODE, UC_MODE_32, Uc  # noqa: E402
from unicorn.x86_const import (  # noqa: E402
    UC_X86_REG_EBP,
    UC_X86_REG_EBX,
    UC_X86_REG_ECX,
    UC_X86_REG_EDI,
    UC_X86_REG_EIP,
    UC_X86_REG_ESI,
    UC_X86_REG_ESP,
)

CAVE = 0x1000000
OWNER = 0x2000000
ACTION = 0x3000000
STACK = 0x4008000
STOP = 0x400F000
MARKER = 0x3008000


@dataclass
class Record:
    strings: dict[int, str] = field(default_factory=dict)
    dwords: dict[int, int] = field(default_factory=dict)


class Machine:
    def __init__(self, *setters: int) -> None:
        self.cpu = Uc(UC_ARCH_X86, UC_MODE_32)
        for page in {va & ~0xFFF for va in (*setters, ad.SCRIPT_ACTION_EPILOGUE)}:
            self.cpu.mem_map(page, 0x1000)
        self.cpu.mem_map(CAVE, 0x100000)
        self.cpu.mem_map(OWNER, 0x40000)
        self.cpu.mem_map(ACTION, 0x10000)
        self.cpu.mem_map(STACK & ~0xFFFF, 0x10000)
        self.setters = setters
        self.sets: list[tuple[int, str]] = []
        self.epilogue = 0
        self.cpu.hook_add(UC_HOOK_CODE, self._hook)

    def read(self, va: int) -> int:
        return int(struct.unpack("<I", self.cpu.mem_read(va, 4))[0])

    def write(self, va: int, value: int) -> None:
        self.cpu.mem_write(va, u32(value))

    def _hook(self, cpu: Uc, addr: int, size: int, user: object) -> None:
        if addr == STOP:
            cpu.emu_stop()
        elif addr == ad.SCRIPT_ACTION_EPILOGUE:
            self.epilogue += 1
            cpu.emu_stop()
        elif addr in self.setters:
            sp = cpu.reg_read(UC_X86_REG_ESP)
            text = bytes(cpu.mem_read(self.read(sp + 4), 200)).split(b"\0")[0].decode("ascii")
            self.sets.append((cpu.reg_read(UC_X86_REG_ECX), text))
            # thiscall, ret 4, clobbering what a real setter may
            cpu.reg_write(UC_X86_REG_EIP, self.read(sp))
            cpu.reg_write(UC_X86_REG_ESP, sp + 8)
            cpu.reg_write(UC_X86_REG_ECX, 0xDEAD)

    def call(self, va: int, *args: int, **registers: int) -> None:
        sp = STACK - 4 * len(args)
        self.write(sp, STOP)
        for i, value in enumerate(args):
            self.write(sp + 4 + i * 4, value)
        for name, value in {"esp": sp, **registers}.items():
            self.cpu.reg_write(globals()[f"UC_X86_REG_{name.upper()}"], value)
        self.cpu.emu_start(va, STOP, count=50000)

    def records(self) -> dict[int, Record]:
        found: dict[int, Record] = {}
        for dest, text in self.sets:
            if not OWNER <= dest < OWNER + 0x40000:
                continue  # the initializer's own assignment, replayed by the host
            index, off = divmod(dest - OWNER - sa.RECORD_BASE, sa.RECORD_SIZE)
            found.setdefault(index, Record()).strings[off] = text
        for index, record in found.items():
            base = OWNER + sa.RECORD_BASE + index * sa.RECORD_SIZE
            record.dwords = {off: self.read(base + off) for off in range(0, sa.RECORD_SIZE, 4)}
        return found


def run_registrar(a: Asm) -> dict[int, Record]:
    """Run a registrar laid out by `a` against an empty table; the records it filled, by id."""
    m = Machine(sa.GAME.setter, sa.WORLDBUILDER.setter)
    m.cpu.mem_write(a.base_va, a.finish())
    m.call(a.label_va(sa.registrar_label()), esi=OWNER, ebx=0x11, edi=0x22, ebp=0x33)
    assert m.cpu.reg_read(UC_X86_REG_ESI) == OWNER
    assert m.cpu.reg_read(UC_X86_REG_ESP) == STACK + 4
    return m.records()


def _spec(action_id: int, name: str, parameters: tuple[sa.Parameter, ...]) -> sa.ScriptActionSpec:
    return sa.ScriptActionSpec(
        action_id=action_id,
        name=name,
        ui_name=f"Test/{name}",
        sentence=tuple(f"fragment {i} " for i in range(len(parameters) + 1)),
        parameters=parameters,
        body="body",
    )


SPEC_A = _spec(382, "TEST_ACTION_A", (11, (10, 2)))
SPEC_B = _spec(89, "TEST_ACTION_B", (0,))


def _body(a: Asm) -> None:
    a.label("body")
    a.emit(0xC7, 0x05, u32(MARKER), u32(1))  # mov dword [marker], 1
    a.jmp_absolute(ad.SCRIPT_ACTION_EPILOGUE)


@pytest.mark.parametrize("binary", [sa.GAME, sa.WORLDBUILDER], ids=["game", "worldbuilder"])
def test_host_replays_the_assignment_and_runs_every_claimed_slot(binary: sa.Binary) -> None:
    m = Machine(binary.setter)
    host = CAVE
    m.cpu.mem_write(host, sa.build_host(host, binary))
    caves = []
    for i, spec in enumerate((SPEC_A, SPEC_B)):
        cave = CAVE + 0x10000 * (i + 1)
        m.cpu.mem_write(cave, sa.build_registrar(cave, [spec], binary.setter).finish())
        slot = sa.host_slot_vas(host, binary)[i * 7]  # any free slot, in any order
        m.cpu.mem_write(slot, call_rel32(slot, cave))
        caves.append(cave)
    literal = CAVE + 0xF0000
    m.cpu.mem_write(literal, b"stock last string\0")
    frame = STACK + 0x100
    m.write(frame - 8, OWNER)  # the editor's debug frame keeps `this` at [ebp-8]
    owner = 0x5555 if binary.load_owner else OWNER
    m.call(host, literal, ecx=0x4444, esi=owner, ebx=0x11, edi=0x22, ebp=frame)

    assert m.sets[0] == (0x4444, "stock last string")
    records = m.records()
    assert records[382].strings[sa.FIELD_NAME] == "TEST_ACTION_A"
    assert records[382].strings[sa.FIELD_UI_NAME] == "Test/TEST_ACTION_A"
    assert records[382].strings[sa.FIELD_FRAGMENTS + 8] == "fragment 2 "
    assert records[382].dwords[sa.FIELD_FRAGMENT_COUNT] == 3
    assert records[382].dwords[sa.FIELD_PARAMETER_COUNT] == 2
    assert records[382].dwords[sa.FIELD_PARAMETERS] == 11
    assert records[382].dwords[sa.FIELD_PARAMETERS + 4] == 10  # the template keeps the first tag
    assert records[382].dwords[sa.FIELD_FLAGS] == 0  # None leaves the record's own flags
    assert records[89].strings[sa.FIELD_NAME] == "TEST_ACTION_B"
    # The initializer's epilogue follows: its registers, and the argument popped by `ret 4`.
    assert m.cpu.reg_read(UC_X86_REG_ESI) == owner
    assert m.cpu.reg_read(UC_X86_REG_EBX) == 0x11
    assert m.cpu.reg_read(UC_X86_REG_EDI) == 0x22
    assert m.cpu.reg_read(UC_X86_REG_EBP) == frame
    assert m.cpu.reg_read(UC_X86_REG_ESP) == STACK + 4


def _action(m: Machine, count: int, tags: list[int | None]) -> None:
    m.write(ACTION + ad.SCRIPT_ACTION_PARAM_COUNT, count)
    for i, tag in enumerate(tags):
        parameter = 0
        if tag is not None:
            parameter = ACTION + 0x100 + i * 0x40
            m.write(parameter + ad.SCRIPT_PARAMETER_TYPE, tag)
        m.write(ACTION + ad.SCRIPT_ACTION_PARAM_ARRAY + i * 4, parameter)


def _dispatch(count: int, tags: list[int | None]) -> Machine:
    m = Machine(sa.GAME.setter)
    a = sa.build_action_section(CAVE, [SPEC_A], _body)
    m.cpu.mem_write(CAVE, a.finish())
    _action(m, count, tags)
    m.call(a.label_va(sa.guard_label(SPEC_A)), esi=ACTION, edi=0x22, ebp=STACK + 0x100)
    assert m.epilogue == 1
    assert m.cpu.reg_read(UC_X86_REG_ESP) == STACK  # a case leaves the stack as it found it
    return m


@pytest.mark.parametrize("second", [10, 2])
def test_guard_runs_the_body_for_the_declared_arguments(second: int) -> None:
    assert _dispatch(2, [11, second]).read(MARKER) == 1


@pytest.mark.parametrize(
    "count,tags",
    [
        (1, [11]),  # too few
        (3, [11, 10, 10]),  # too many: an old map's arguments for the stock template
        (2, [11, 0]),  # wrong tag
        (2, [0, 10]),
        (2, [11, None]),  # a null Parameter*
    ],
)
def test_guard_refuses_anything_else(count: int, tags: list[int | None]) -> None:
    assert _dispatch(count, tags).read(MARKER) == 0
