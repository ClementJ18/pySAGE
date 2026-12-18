"""Exercise the installed behavior's x86 state and the engine interfaces it uses."""

from __future__ import annotations

import struct

import pytest

from sage_ini.engine import parse_type
from sage_ini.model.objects import is_multivalued
from sage_patch import ModelConditionModifierPatch
from sage_patch import addresses as addr
from sage_patch.addresses import (
    GAME_LOGIC_FIND_OBJECT_BY_ID,
    GAME_LOGIC_FRAME,
    OBJECT_EFFECTIVELY_DEAD_FLAG,
    OBJECT_GET_CONTROLLING_PLAYER,
    OBJECT_ID,
    THE_ATTRIBUTE_MODIFIER_STORE,
    THE_GAME_LOGIC,
    UPGRADE_MASK_ANY,
    UPGRADE_MASK_TEST_ALL,
    UPGRADE_MASK_TEST_ANY,
)
from sage_patch.patches.experimental.model_condition_modifier import (
    _ANCHORS,
    DATA_LIST,
    FIELDS,
    NEVER,
    SECTION,
)
from sage_patch.patches.utils.model_conditions import MASK_OFFSET
from sage_patch.registry import PATCHES
from sage_patch.utils import file_offset, find_section
from tests.sage_patch.synthetic import _sparse_image

pytest.importorskip("unicorn")
pytest.importorskip("pefile")

from tests.sage_patch.save_machine import RETURN, Machine  # noqa: E402


@pytest.fixture
def image() -> bytearray:
    return _sparse_image(
        {
            **_ANCHORS,
            addr.MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_CALL
            - len(
                addr.MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_PREFIX
            ): addr.MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_PREFIX
            + addr.MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_BYTES,
        }
    )


def test_registered_and_fingerprinted(image: bytearray) -> None:
    patch = ModelConditionModifierPatch()
    assert PATCHES[patch.name] is ModelConditionModifierPatch
    surface = patch.ini_surface()
    assert all(not parse_type(field.type)[1] for field in surface.fields)
    modifier = next(field for field in surface.fields if field.name == "Modifier")
    assert is_multivalued(parse_type(modifier.type)[0])
    bad = bytearray(image)
    bad[file_offset(bad, addr.MODIFIER_HOLDER_APPLY_MODIFIER_LIST)] ^= 1
    before = bytes(bad)
    with pytest.raises(ValueError, match="anchor"):
        patch.apply(bad)
    assert bytes(bad) == before
    patch.apply(image)
    assert patch.verify(image) == []
    assert patch.detect(image) is not None
    with pytest.raises(ValueError, match="overlapping"):
        patch.apply(image)


class World:
    def __init__(self, data: bytearray):
        ModelConditionModifierPatch().apply(data)
        found = find_section(data, SECTION)
        assert found is not None
        self.base = found[0]
        self.m = m = Machine(bytes(data))
        self.objects: dict[int, tuple[int, int]] = {}
        self.definitions: dict[int, int] = {}
        self.keys: dict[bytes, int] = {}
        self.tokens: list[int] = []
        self.events: list[tuple[str, int, int]] = []
        self.registration: list[tuple[int, ...]] = []
        self.fields: list[tuple[int, int]] = []
        self.snap: list[int] = []
        self.loading = False
        self.logic = m.alloc(0x100)
        self.player = m.alloc(0x300)
        self.current_player = self.player
        for address, value in (
            (THE_GAME_LOGIC, self.logic),
            (THE_ATTRIBUTE_MODIFIER_STORE, m.alloc(0x10)),
            (addr.THE_NAME_KEY_GENERATOR, m.alloc(0x10)),
            (addr.LOGIC_FRAMES_PER_SECOND, 5),
        ):
            m.ensure(address)
            m.write32(address, value)
        m.stub(addr.OPERATOR_NEW, lambda m: m.ret(value=m.alloc(m.arg(0))))
        m.stub(addr.OPERATOR_DELETE, lambda m: m.ret())
        m.stub(addr.UPDATE_MODULE_CTOR, self._ctor)
        m.stub(addr.UPDATE_MODULE_DELETE, lambda m: m.ret(4))
        m.stub(addr.UPDATE_MODULE_DATA_DELETE, lambda m: m.ret(4))
        m.stub(addr.ASCII_STRING_CTOR, lambda m: m.ret(4, m.reg("ecx")))
        m.stub(addr.ASCII_STRING_DTOR, lambda m: m.ret())
        m.stub(addr.OBJECT_IMAGE_UPGRADE_REGISTER, self._register)
        m.stub(addr.OBJECT_IMAGE_UPGRADE_REGISTER_CLEANUP, self._parse_table)
        m.stub(addr.OBJECT_IMAGE_UPGRADE_APPEND_FIELD_TABLE, lambda m: m.ret(8))
        m.stub(
            addr.INI_NEXT_TOKEN_OR_NULL,
            lambda m: m.ret(4, self.tokens.pop(0) if self.tokens else 0),
        )
        m.stub(addr.NAME_KEY_FROM_CSTR, self._to_key)
        m.stub(addr.INI_FORMAT_ERROR, lambda m: m.ret())
        m.stop_at(addr.CXX_THROW_EXCEPTION)
        m.stub(addr.MODEL_CONDITION_TEST_ANY, lambda m: self._test_mask(19, False))
        m.stub(UPGRADE_MASK_TEST_ANY, lambda m: self._test_mask(36, False))
        m.stub(UPGRADE_MASK_TEST_ALL, lambda m: self._test_mask(36, True))
        m.stub(UPGRADE_MASK_ANY, self._any_mask)
        m.stub(OBJECT_GET_CONTROLLING_PLAYER, lambda m: m.ret(value=self.current_player))
        m.stub(
            GAME_LOGIC_FIND_OBJECT_BY_ID, lambda m: m.ret(4, self.objects.get(m.arg(0), (0, 0))[0])
        )
        m.stub(addr.OBJECT_GET_MODIFIER_HOLDER, self._holder)
        m.stub(
            addr.ATTRIBUTE_MODIFIER_STORE_FIND_INDEX,
            lambda m: m.ret(4, m.arg(0) if m.arg(0) in self.definitions else -1),
        )
        m.stub(
            addr.ATTRIBUTE_MODIFIER_STORE_GET_LIST,
            lambda m: m.ret(4, self.definitions.get(m.arg(0), 0)),
        )
        m.stub(addr.MODIFIER_HOLDER_APPLY_MODIFIER_LIST, self._apply)
        m.stub(addr.MODIFIER_HOLDER_REMOVE_MODIFIER_LIST, self._remove)
        m.stub(addr.GAME_LOGIC_SCHEDULE_UPDATE, self._wake)
        m.stub(addr.UPDATE_MODULE_XFER, lambda m: m.ret(4))
        m.stub(addr.STD_MAP_ITERATOR_INCREMENT, lambda m: m.ret(value=m.read32(m.arg(0))))
        m.stub(addr.PLAYER_REMOVE_COMMAND_POINTS_FOR_OBJECT, lambda m: m.ret(4))
        m.stub(addr.PLAYER_ADD_COMMAND_POINTS_FOR_OBJECT, lambda m: m.ret(4))

        call = file_offset(data, addr.MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_CALL)
        target = (
            addr.MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_CALL
            + 5
            + struct.unpack_from("<i", data, call + 1)[0]
        )
        m.call(target, 1, 2, 3, 4, 5, 6, ecx=0xABC)
        assert self.registration[0] == (1, 2, 3, 4, 5, 6)
        assert self.registration[1][2:4] == (0, 0)
        assert self.registration[1][-1] == 1
        self.runtime_factory, self.data_factory = self.registration[1][:2]
        self.obj, self.pool = self.new_object(1)
        self.definition = m.call(self.data_factory, 1)
        self.first = self.modifier(b"StageOne", 0)
        self.second = self.modifier(b"StageTwo", 125)
        self.parse(b"StageOne", b"0")
        self.parse(b"StageTwo", b"2000")
        m.write32(self.definition + 8, 1)
        m.write32(self.definition + 8 + 18 * 4, 1 << 29)
        self.runtime = self.new_instance()
        assert self.fields[0][0] == self.definition
        assert m.stopped_at == RETURN

    def _ctor(self, m: Machine) -> None:
        p = m.reg("ecx")
        m.write32(p + 8, m.arg(0))
        m.write32(p + 4, m.arg(1))
        m.ret(8, p)

    def _register(self, m: Machine) -> None:
        self.registration.append(tuple(m.arg(i) for i in range(6)))
        m.ret(24)

    def _parse_table(self, m: Machine) -> None:
        self.fields.append((m.arg(0), m.arg(1)))
        m.ret(8)

    def _to_key(self, m: Machine) -> None:
        p = m.arg(0)
        value = bytearray()
        while True:
            byte = bytes(m.uc.mem_read(p + len(value), 1))
            if byte == b"\0":
                break
            value += byte
        m.ret(4, self.keys.get(bytes(value).lower(), 0))

    def _test_mask(self, count: int, all_required: bool) -> None:
        m = self.m
        held = [m.read32(m.reg("ecx") + i * 4) for i in range(count)]
        wanted = [m.read32(m.arg(0) + i * 4) for i in range(count)]
        masked = [a & b for a, b in zip(held, wanted, strict=True)]
        m.ret(4, int(masked == wanted if all_required else any(masked)))

    def _any_mask(self, m: Machine) -> None:
        m.ret(value=int(any(m.read32(m.reg("ecx") + i * 4) for i in range(36))))

    def _holder(self, m: Machine) -> None:
        m.ret(value=next((pool for obj, pool in self.objects.values() if obj == m.reg("ecx")), 0))

    def _apply(self, m: Machine) -> None:
        pool = m.reg("ecx")
        index = m.read32(m.arg(0))
        self.events.append(("apply", m.read32(pool + 8), index))
        assert m.arg(1) == 0
        assert self.expiry(pool, index) is None
        entry = m.read32(pool + 0x24)
        m.write32(entry, index)
        m.write32(entry + 8, NEVER)
        m.write32(pool + 0x24, entry + 16)
        m.ret(8, 1)

    def _remove(self, m: Machine) -> None:
        pool = m.reg("ecx")
        index = m.read32(m.arg(0))
        self.events.append(("remove", m.read32(pool + 8), index))
        begin, end = m.read32(pool + 0x20), m.read32(pool + 0x24)
        entry = next(i for i in range(begin, end, 16) if m.read32(i) == index)
        if entry + 16 < end:
            m.uc.mem_write(entry, bytes(m.uc.mem_read(entry + 16, end - entry - 16)))
        m.write32(pool + 0x24, end - 16)
        m.ret(4)

    def _wake(self, m: Machine) -> None:
        pool = m.reg("ecx")
        self.events.append(("wake", m.arg(0), m.arg(1)))
        assert m.arg(0) == m.read32(pool + 8)
        m.ret(8)

    def modifier(self, name: bytes, duration: int) -> int:
        index = len(self.definitions) + 1
        self.keys[name.lower()] = index
        p = self.m.alloc(0x20)
        self.m.write32(p + 0x10, index)
        self.m.write32(p + 0x18, duration)
        self.definitions[index] = p
        return index

    def new_object(self, obj_id: int) -> tuple[int, int]:
        m = self.m
        obj, pool, storage = m.alloc(0x600), m.alloc(0xB0), m.alloc(0x100)
        m.write32(obj + OBJECT_ID, obj_id)
        m.write32(obj + 4, m.alloc(0x640))
        m.write32(pool + 8, obj)
        m.write32(pool + 0x20, storage)
        m.write32(pool + 0x24, storage)
        m.write32(pool + 0x2C, NEVER)
        self.objects[obj_id] = (obj, pool)
        return obj, pool

    def new_instance(self) -> int:
        return self.m.call(self.runtime_factory, self.obj, self.definition)

    def parse(self, *tokens: bytes) -> None:
        m = self.m
        self.tokens = [m.alloc(len(word) + 1, word + b"\0") for word in tokens]
        table = (
            self.base
            + (addr.UPDATE_MODULE_VTABLE_SLOTS + 3 + addr.UPDATE_MODULE_DATA_VTABLE_SLOTS) * 4
        )
        parser = m.read32(table + 16 + 4)
        m.call(parser, self.logic, self.definition, self.definition + DATA_LIST, 0)

    def update(self, frame: int, moving: bool = True, alternate: bool = False) -> None:
        m = self.m
        m.write32(self.logic + GAME_LOGIC_FRAME, frame)
        m.write32(self.obj + MASK_OFFSET, int(moving))
        m.write32(self.obj + MASK_OFFSET + 18 * 4, int(alternate) << 29)
        vtable = m.read32(self.runtime + 0x10)
        assert m.call(m.read32(vtable), ecx=self.runtime + 0x10) == 1
        assert m.stopped_at == RETURN

    def expiry(self, pool: int, index: int) -> int | None:
        m = self.m
        for entry in range(m.read32(pool + 0x20), m.read32(pool + 0x24), 16):
            if m.read32(entry) == index:
                return m.read32(entry + 8)
        return None

    def xfer(self) -> None:
        m = self.m
        xfer, vtable = m.alloc(4), m.alloc(0x80)
        m.write32(xfer, vtable)
        m.write32(vtable + 4, m.stub(None, lambda m: m.ret(value=int(self.loading))))
        m.write32(vtable + 0x28, m.stub(None, lambda m: m.ret(4)))

        def value(m: Machine) -> None:
            if self.loading:
                m.write32(m.arg(0), self.snap.pop(0))
            else:
                self.snap.append(m.read32(m.arg(0)))
            m.ret(4)

        m.write32(vtable + 0x7C, m.stub(None, value))
        m.call(m.read32(m.read32(self.runtime) + 0x0C), xfer, ecx=self.runtime)
        assert m.stopped_at == RETURN

    def horde(self, member: int) -> tuple[int, int]:
        m = self.m
        horde = m.alloc(0x220) + 0x114
        member_table = m.alloc(0x11C)
        m.write32(self.obj + addr.OBJECT_CONTAIN, horde + addr.HORDE_IFACE_TO_CONTAIN_INTERFACE)
        m.write32(horde + addr.HORDE_IFACE_TO_CONTAIN_INTERFACE, member_table)
        m.write32(
            member_table + addr.CONTAIN_GET_HORDE_IFACE_SLOT,
            m.stub(None, lambda m: m.ret(value=horde)),
        )
        head, node, holder = m.alloc(16), m.alloc(16), m.alloc(4)
        m.write32(head, node)
        m.write32(node, head)
        m.write32(node + 8, member)
        m.write32(holder, head)
        linked_head = m.alloc(16)
        m.write32(horde + addr.HORDE_IFACE_LINKED_OBJECTS, linked_head)
        m.write32(linked_head + 8, linked_head)

        def get_members(m: Machine) -> None:
            m.write32(m.arg(0) + 4, holder)
            m.ret(4)

        m.write32(member_table + addr.HORDE_CONTAIN_MEMBER_LIST_SLOT, m.stub(None, get_members))
        return head, node


def test_delay_any_flags_and_duration(image: bytearray) -> None:
    world = World(image)
    world.update(10)
    assert world.expiry(world.pool, world.first) == NEVER
    for frame in range(11, 20):
        world.update(frame, moving=False, alternate=True)
    assert world.expiry(world.pool, world.second) is None
    world.update(20, moving=False, alternate=True)
    assert world.expiry(world.pool, world.second) == NEVER
    world.update(21, moving=False)
    assert world.expiry(world.pool, world.first) is None
    assert world.expiry(world.pool, world.second) == 146
    assert world.events[-1] == ("wake", world.obj, 125)
    for frame in range(22, 33):
        world.update(frame)
    assert world.expiry(world.pool, world.second) == NEVER
    assert world.events.count(("apply", world.obj, world.second)) == 1


def test_cancel_short_phase_and_recheck_upgrade_masks(image: bytearray) -> None:
    world = World(image)
    m = world.m
    m.write32(world.definition + FIELDS[2][2], 1)
    m.write32(world.definition + FIELDS[3][2], 2)
    world.update(3)
    assert world.events == []
    m.write32(world.player + addr.PLAYER_COMPLETED_UPGRADE_MASK, 1)
    world.update(4)
    assert world.expiry(world.pool, world.first) == NEVER
    m.write32(world.obj + addr.OBJECT_UPGRADE_MASK, 2)
    world.update(8)
    assert world.expiry(world.pool, world.first) is None
    assert world.expiry(world.pool, world.second) is None
    m.write32(world.obj + addr.OBJECT_UPGRADE_MASK, 0)
    world.update(10)
    world.update(19)
    assert world.expiry(world.pool, world.second) is None
    world.update(20)
    assert world.expiry(world.pool, world.second) == NEVER
    m.write32(world.obj + OBJECT_EFFECTIVELY_DEAD_FLAG, 1)
    world.update(21)
    assert world.expiry(world.pool, world.second) == 146


def test_horde_releases_departing_member_and_applies_to_reinforcement(image: bytearray) -> None:
    world = World(image)
    member, pool = world.new_object(2)
    replacement, replacement_pool = world.new_object(3)
    _, node = world.horde(member)
    world.update(1)
    world.update(11)
    assert world.expiry(world.pool, world.first) == NEVER
    assert world.expiry(pool, world.second) == NEVER
    world.m.write32(node + 8, replacement)
    world.update(12)
    assert world.expiry(pool, world.first) is None
    assert world.expiry(pool, world.second) == 137
    assert world.expiry(replacement_pool, world.second) == NEVER


def test_save_restores_pending_phase_and_owns_existing_entries(image: bytearray) -> None:
    world = World(image)
    world.update(100)
    world.update(104)
    world.xfer()
    world.runtime = world.new_instance()
    world.loading = True
    world.xfer()
    assert world.snap == []
    world.update(109)
    assert world.expiry(world.pool, world.second) is None
    world.update(110)
    assert world.expiry(world.pool, world.second) == NEVER
    world.update(111, moving=False)
    assert world.expiry(world.pool, world.first) is None
    assert world.expiry(world.pool, world.second) == 236


@pytest.mark.parametrize(
    "tokens", [(b"StageOne", b"200"), (b"Extra", b"-1"), (b"Extra", b"1", b"2"), (b"Extra",)]
)
def test_bad_modifier_rows_are_rejected(image: bytearray, tokens: tuple[bytes, ...]) -> None:
    world = World(image)
    world.modifier(b"Extra", 1)
    world.parse(*tokens)
    assert world.m.stopped_at == addr.CXX_THROW_EXCEPTION


def test_delay_rounds_up_to_logic_tick(image: bytearray) -> None:
    world = World(image)
    index = world.modifier(b"Extra", 1)
    world.parse(b"Extra", b"1")
    world.update(50)
    assert world.expiry(world.pool, index) is None
    world.update(51)
    assert world.expiry(world.pool, index) == NEVER


def test_all_upgrade_masks_are_checked_separately(image: bytearray) -> None:
    world = World(image)
    m = world.m
    m.write32(world.definition + FIELDS[2][2], 3)
    m.write32(world.definition + FIELDS[3][2], 12)
    m.write32(world.definition + FIELDS[4][2], 0x101)
    m.write32(world.obj + addr.OBJECT_UPGRADE_MASK, 1)
    m.write32(world.player + addr.PLAYER_COMPLETED_UPGRADE_MASK, 2)
    world.update(10)
    assert world.events == []
    m.write32(world.player + addr.PLAYER_COMPLETED_UPGRADE_MASK, 3)
    m.write32(world.obj + addr.OBJECT_UPGRADE_MASK, 4)
    world.update(11)
    assert world.expiry(world.pool, world.first) == NEVER
    m.write32(world.obj + addr.OBJECT_UPGRADE_MASK, 12)
    world.update(12)
    assert world.expiry(world.pool, world.first) is None


def test_preexisting_modifier_is_left_to_its_source(image: bytearray) -> None:
    world = World(image)
    m = world.m
    holder_entry = m.read32(world.pool + 0x24)
    m.write32(holder_entry, world.first)
    m.write32(holder_entry + 8, 77)
    m.write32(world.pool + 0x24, holder_entry + 16)
    world.update(10)
    world.update(11, moving=False)
    assert world.expiry(world.pool, world.first) == 77
    assert world.events == []


def test_destruction_cleans_up_surviving_horde_recipients(image: bytearray) -> None:
    world = World(image)
    member, pool = world.new_object(2)
    world.horde(member)
    world.update(1)
    world.update(11)
    world.m.call(world.m.read32(world.m.read32(world.runtime)), 1, ecx=world.runtime)
    assert world.expiry(pool, world.first) is None
    assert world.expiry(pool, world.second) == 136
