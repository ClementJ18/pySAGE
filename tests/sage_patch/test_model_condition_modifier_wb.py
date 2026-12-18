"""Exercise the editor registration, field table and repeated modifier parser."""

from __future__ import annotations

import struct

import pytest

from sage_patch import ModelConditionModifierWorldbuilderPatch
from sage_patch.addresses import worldbuilder as wb
from sage_patch.patches.experimental.model_condition_modifier import BLOCK, NEVER
from sage_patch.patches.experimental.model_condition_modifier_wb import SECTION
from sage_patch.registry import PATCHES
from sage_patch.utils import file_offset, find_section
from tests.sage_patch.synthetic import _sparse_image

pytest.importorskip("unicorn")
pytest.importorskip("pefile")

from tests.sage_patch.save_machine import RETURN, Machine  # noqa: E402

_SITE = wb.WORLDBUILDER_MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_CALL
_PREFIX = wb.WORLDBUILDER_MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_PREFIX
_STOCK = wb.WORLDBUILDER_MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_BYTES


@pytest.fixture
def image() -> bytearray:
    return _sparse_image(
        {
            **wb.WORLDBUILDER_MODEL_CONDITION_MODIFIER_ANCHORS,
            _SITE - len(_PREFIX): _PREFIX + _STOCK,
        }
    )


def test_registered_and_fingerprinted(image: bytearray) -> None:
    patch = ModelConditionModifierWorldbuilderPatch()
    assert PATCHES[patch.name] is ModelConditionModifierWorldbuilderPatch
    bad = bytearray(image)
    bad[file_offset(bad, wb.WORLDBUILDER_INI_PARSE_MODEL_CONDITIONS)] ^= 1
    before = bytes(bad)
    with pytest.raises(ValueError, match="Worldbuilder model-condition modifier anchor"):
        patch.apply(bad)
    assert bytes(bad) == before
    patch.apply(image)
    assert patch.verify(image) == []
    assert patch.detect(image) is not None
    with pytest.raises(ValueError, match="overlapping"):
        patch.apply(image)


class Editor:
    def __init__(self, data: bytearray):
        ModelConditionModifierWorldbuilderPatch().apply(data)
        assert find_section(data, SECTION) is not None
        self.m = m = Machine(bytes(data))
        self.argv: list[tuple[int, ...]] = []
        self.free: list[int] = []
        self.strings: dict[int, int] = {}
        self.keys: dict[bytes, int] = {}
        self.tokens: list[int] = []
        self.table = 0
        self.field_builder = 0
        self.native_data = 0
        self.original_data_vtable = wb.WORLDBUILDER_AUTO_FIND_HEALING_DATA_VTABLE
        m.ensure(wb.WORLDBUILDER_NAME_KEY_GENERATOR)
        m.write32(wb.WORLDBUILDER_NAME_KEY_GENERATOR, m.alloc(4))
        m.stub(wb.WORLDBUILDER_OBJECT_IMAGE_UPGRADE_REGISTER, self._register)
        m.stub(wb.WORLDBUILDER_OBJECT_IMAGE_UPGRADE_ASCIISTRING_CTOR, self._make_string)
        m.stub(wb.WORLDBUILDER_OBJECT_IMAGE_UPGRADE_ASCIISTRING_DTOR, self._drop_string)
        m.stub(wb.WORLDBUILDER_OBJECT_IMAGE_UPGRADE_OPERATOR_NEW, self._allocate)
        m.stub(wb.WORLDBUILDER_OBJECT_IMAGE_UPGRADE_REGISTER_CLEANUP, self._set_data_parser)
        m.stub(wb.WORLDBUILDER_OBJECT_IMAGE_UPGRADE_APPEND_FIELD_TABLE, self._add_fields)
        m.stub(wb.WORLDBUILDER_AUTO_FIND_HEALING_FACTORY, self._instance)
        m.stub(wb.WORLDBUILDER_AUTO_FIND_HEALING_DATA_CTOR, self._data_ctor)
        m.stub(wb.WORLDBUILDER_AUTO_FIND_HEALING_DATA_DELETE, self._data_delete)
        m.stub(wb.WORLDBUILDER_NAME_KEY_FROM_CSTR, self._name_to_key)
        m.stub(wb.WORLDBUILDER_OPERATOR_DELETE, self._delete)
        m.stub(wb.WORLDBUILDER_INI_GET_NEXT_TOKEN, self._token)
        m.stub(wb.WORLDBUILDER_INI_FORMAT_ERROR, lambda m: m.ret())
        m.stop_at(wb.WORLDBUILDER_CXX_THROW_EXCEPTION)
        hook = file_offset(data, _SITE)
        target = _SITE + 5 + struct.unpack_from("<i", data, hook + 1)[0]
        m.call(target, 1, 2, 3, 4, 5, 6, ecx=0xABC)
        assert m.stopped_at == RETURN
        self.instance_factory, self.data_factory = self.argv[1][:2]
        self.module_data = m.call(self.data_factory, 1)
        assert self.module_data == self.native_data
        assert m.stopped_at == RETURN

    def _cstring(self, ptr: int) -> bytes:
        m = self.m
        value = bytearray()
        while True:
            byte = bytes(m.uc.mem_read(ptr + len(value), 1))
            if byte == b"\0":
                return bytes(value)
            value += byte

    def _register(self, m: Machine) -> None:
        self.argv.append(tuple(m.arg(i) for i in range(6)))
        if len(self.argv) == 2:
            assert self._cstring(self.strings[m.arg(4)]) == BLOCK.encode("ascii")
        m.ret(24)

    def _make_string(self, m: Machine) -> None:
        field = m.reg("ecx")
        self.strings[field] = m.arg(0)
        m.ret(4, field)

    def _drop_string(self, m: Machine) -> None:
        del self.strings[m.reg("ecx")]
        m.ret()

    def _allocate(self, m: Machine) -> None:
        size = m.arg(0)
        m.ret(value=m.alloc(size, b"\xff" * size))

    def _instance(self, m: Machine) -> None:
        obj, data = m.arg(0), m.arg(1)
        instance = m.alloc(0x24)
        m.write32(instance + 4, data)
        m.write32(instance + 8, obj)
        m.ret(value=instance)

    def _data_ctor(self, m: Machine) -> None:
        self.native_data = m.reg("ecx")
        m.write32(self.native_data, self.original_data_vtable)
        m.write32(self.native_data + 0x10, 0x3F733333)
        m.ret(value=self.native_data)

    def _data_delete(self, m: Machine) -> None:
        assert m.reg("ecx") == self.module_data
        assert m.arg(0) == 1
        self.free.append(m.reg("ecx"))
        m.ret(4, m.reg("ecx"))

    def _name_to_key(self, m: Machine) -> None:
        name = self._cstring(m.arg(0))
        m.ret(4, self.keys.setdefault(name, len(self.keys) + 1))

    def _delete(self, m: Machine) -> None:
        self.free.append(m.arg(0))
        m.ret()

    def _set_data_parser(self, m: Machine) -> None:
        assert m.arg(0) == self.native_data
        assert m.reg("ecx") == 1
        self.field_builder = m.arg(1)
        m.ret(8)

    def _add_fields(self, m: Machine) -> None:
        assert m.reg("ecx") == 1
        assert m.arg(1) == 0
        self.table = m.arg(0)
        m.ret(8)

    def load_fields(self) -> dict[str, tuple[int, int]]:
        m = self.m
        m.call(self.field_builder, 1)
        assert m.stopped_at == RETURN
        fields = {}
        for i in range(7):
            row = self.table + i * 16
            name, parser, userdata, offset = struct.unpack("<4I", m.uc.mem_read(row, 16))
            assert userdata == 0
            if name == 0:
                assert parser == offset == 0
                break
            fields[self._cstring(name).decode("ascii")] = (parser, offset)
        assert len(fields) == 6
        return fields

    def _token(self, m: Machine) -> None:
        m.ret(4, self.tokens.pop(0) if self.tokens else 0)

    def parse(self, parser: int, field: int, *tokens: bytes) -> None:
        m = self.m
        self.tokens = [m.alloc(len(token) + 1, token + b"\0") for token in tokens]
        m.call(parser, 1, self.module_data, field, 0)


def test_native_registration_layout_and_idle_update(image: bytearray) -> None:
    editor = Editor(image)
    m = editor.m
    assert editor.argv[0] == (1, 2, 3, 4, 5, 6)
    assert editor.argv[1][2:4] == (0, 0)
    assert editor.argv[1][5] == 1
    assert not editor.strings

    fields = editor.load_fields()
    assert fields["ModelCondition"] == (wb.WORLDBUILDER_INI_PARSE_MODEL_CONDITIONS, 0x18)
    assert fields["TriggeredBy"] == (wb.WORLDBUILDER_INI_PARSE_UPGRADE_MASK, 0x64)
    assert fields["ConflictsWith"] == (wb.WORLDBUILDER_INI_PARSE_UPGRADE_MASK, 0xF4)
    assert fields["RequiresAllTriggers"] == (wb.WORLDBUILDER_INI_PARSE_BOOL, 0x184)
    assert fields["RequiresAllConflictingTriggers"] == (wb.WORLDBUILDER_INI_PARSE_BOOL, 0x185)
    assert fields["Modifier"][1] == 0x188
    assert m.read32(editor.module_data + 0x10) == 0x3F733333
    assert bytes(m.uc.mem_read(editor.module_data + 0x18, 0x174)) == bytes(0x174)

    instance = m.call(editor.instance_factory, 0x1234, editor.module_data)
    assert m.read32(instance + 4) == editor.module_data
    assert m.read32(instance + 8) == 0x1234
    primary, update = m.read32(instance), m.read32(instance + 0x10)
    name = m.call(m.read32(primary + 8), ecx=instance)
    assert editor._cstring(name) == BLOCK.encode("ascii")
    assert m.call(m.read32(primary + 16), ecx=instance) == editor.keys[BLOCK.encode("ascii")]
    assert m.call(m.read32(update), ecx=instance + 0x10) == NEVER


def test_repeated_modifier_rows_and_native_cleanup(image: bytearray) -> None:
    editor = Editor(image)
    m = editor.m
    parser, offset = editor.load_fields()["Modifier"]
    field = editor.module_data + offset
    for name, delay in ((b"StageOne", b"0"), (b"StageTwo", b"2000")):
        editor.parse(parser, field, name, delay)
        assert m.stopped_at == RETURN
    first = m.read32(field)
    second = m.read32(first)
    assert m.read32(first + 8) == 0
    assert m.read32(second + 8) == 2000
    assert m.read32(second) == 0

    for tokens in ((b"StageOne", b"200"), (b"StageThree", b"-1"), (b"StageThree", b"1", b"2")):
        editor.parse(parser, field, *tokens)
        assert m.stopped_at == wb.WORLDBUILDER_CXX_THROW_EXCEPTION
    m.call(m.read32(m.read32(editor.module_data)), 1, ecx=editor.module_data)
    assert m.read32(field) == 0
    assert editor.free == [first, second, editor.module_data]
