"""Register ModelConditionModifierUpdate in the editor.

INI contract and editor addresses: ../docs/model-condition-modifier.md.
"""

from __future__ import annotations

import struct

from ...addresses import worldbuilder as wb
from ...asm import JE, Asm
from ...patcher import Patch
from ...utils import (
    allocate_section,
    apply_byte_patch,
    call_rel32,
    find_section,
    read_bytes,
    u32,
    va_to_offset,
)
from ..utils import name_tables, tooltip_twin
from .model_condition_modifier import (
    BLOCK,
    DATA_LIST,
    DATA_SIZE,
    FIELDS,
    NEVER,
    _emit_free_list,
    _emit_parser,
    _ModifierParserABI,
    _push_label,
)

__all__ = ["ModelConditionModifierWorldbuilderPatch"]

SECTION = ".wbmcmod"
_PRIMARY_SLOTS = 13
_UPDATE_SLOTS = 3
_DATA_SLOTS = 30

# AutoFindHealingUpdate's ModuleData uses the first 0x18 bytes. The native editor
# field parsers use the same mask widths as the game, so the extra fields follow it.
_FIELD_SHIFT = 0x10
_DATA_LIST = DATA_LIST + _FIELD_SHIFT
_DATA_SIZE = DATA_SIZE + _FIELD_SHIFT
_PARSERS = (
    wb.WORLDBUILDER_INI_PARSE_MODEL_CONDITIONS,
    0,
    wb.WORLDBUILDER_INI_PARSE_UPGRADE_MASK,
    wb.WORLDBUILDER_INI_PARSE_UPGRADE_MASK,
    wb.WORLDBUILDER_INI_PARSE_BOOL,
    wb.WORLDBUILDER_INI_PARSE_BOOL,
)
_PARSER_ABI = _ModifierParserABI(
    next_token=wb.WORLDBUILDER_INI_GET_NEXT_TOKEN,
    name_key_generator=wb.WORLDBUILDER_NAME_KEY_GENERATOR,
    name_to_key=wb.WORLDBUILDER_NAME_KEY_FROM_CSTR,
    allocate=wb.WORLDBUILDER_OBJECT_IMAGE_UPGRADE_OPERATOR_NEW,
    format_error=wb.WORLDBUILDER_INI_FORMAT_ERROR,
    error_type=wb.WORLDBUILDER_INI_ERROR_TYPE,
    throw_error=wb.WORLDBUILDER_CXX_THROW_EXCEPTION,
)


def _emit_registration(
    a: Asm, name: int, table: int, primary: int, update: int, module_data: int
) -> None:
    a.label("register")
    a.emit(bytes.fromhex("558bec56578bf1"))
    for displacement in (0x1C, 0x18, 0x14, 0x10, 0x0C, 0x08):
        a.emit(0xFF, 0x75, displacement)
    a.emit(bytes.fromhex("8bce"))
    a.call_absolute(wb.WORLDBUILDER_OBJECT_IMAGE_UPGRADE_REGISTER)
    a.emit(bytes.fromhex("6a008bfc"), 0x68, u32(name), bytes.fromhex("8bcf"))
    a.call_absolute(wb.WORLDBUILDER_OBJECT_IMAGE_UPGRADE_ASCIISTRING_CTOR)
    a.emit(bytes.fromhex("6a01576a006a00"))  # Update interface mask, name, two null arguments
    _push_label(a, "data_factory")
    _push_label(a, "instance_factory")
    a.emit(bytes.fromhex("8bce"))
    a.call_absolute(wb.WORLDBUILDER_OBJECT_IMAGE_UPGRADE_REGISTER)
    a.emit(bytes.fromhex("8bcf"))
    a.call_absolute(wb.WORLDBUILDER_OBJECT_IMAGE_UPGRADE_ASCIISTRING_DTOR)
    a.emit(bytes.fromhex("83c4045f5e5dc21800"))

    a.label("instance_factory")
    a.emit(bytes.fromhex("ff742408ff742408"))
    a.call_absolute(wb.WORLDBUILDER_AUTO_FIND_HEALING_FACTORY)
    a.emit(bytes.fromhex("83c40885c0"))
    a.jcc(JE, "instance_done")
    a.emit(bytes.fromhex("c700"), u32(primary), bytes.fromhex("c74010"), u32(update))
    a.label("instance_done")
    a.emit(0xC3)

    a.label("data_factory")
    a.emit(bytes.fromhex("5657"), 0x68, u32(_DATA_SIZE))
    a.call_absolute(wb.WORLDBUILDER_OBJECT_IMAGE_UPGRADE_OPERATOR_NEW)
    a.emit(bytes.fromhex("598bf085f6"))
    a.jcc(JE, "data_done")
    a.emit(bytes.fromhex("8bfe33c0b9"), u32(_DATA_SIZE // 4), bytes.fromhex("f3ab8bce"))
    a.call_absolute(wb.WORLDBUILDER_AUTO_FIND_HEALING_DATA_CTOR)
    a.emit(bytes.fromhex("c706"), u32(module_data))
    a.emit(bytes.fromhex("8b4c240c85c9"))
    a.jcc(JE, "data_done")
    _push_label(a, "build_fields")
    a.emit(0x56)
    a.call_absolute(wb.WORLDBUILDER_OBJECT_IMAGE_UPGRADE_REGISTER_CLEANUP)
    a.label("data_done")
    a.emit(bytes.fromhex("8bc65f5ec3"))

    a.label("build_fields")
    a.emit(bytes.fromhex("8b4c24046a00"), 0x68, u32(table))
    a.call_absolute(wb.WORLDBUILDER_OBJECT_IMAGE_UPGRADE_APPEND_FIELD_TABLE)
    a.emit(0xC3)

    a.label("data_delete")
    a.emit(bytes.fromhex("518d89"), u32(_DATA_LIST))
    a.call("free_list")
    a.emit(0x59)
    a.jmp_absolute(wb.WORLDBUILDER_AUTO_FIND_HEALING_DATA_DELETE)

    a.label("snapshot_name")
    a.emit(0xB8, u32(name), 0xC3)
    a.label("name_key")
    a.emit(0x68, u32(name), bytes.fromhex("8b0d"), u32(wb.WORLDBUILDER_NAME_KEY_GENERATOR))
    a.call_absolute(wb.WORLDBUILDER_NAME_KEY_FROM_CSTR)
    a.emit(0xC3)

    a.label("sleep")
    a.emit(0xB8, u32(NEVER), 0xC3)


def _build(data: bytes | bytearray, base: int) -> tuple[bytes, int]:
    update = base + _PRIMARY_SLOTS * 4
    module_data = update + _UPDATE_SLOTS * 4
    table = module_data + _DATA_SLOTS * 4
    strings_start = table + (len(FIELDS) + 1) * tooltip_twin.FIELD_ROW_SIZE
    strings = bytearray()

    def string_va(value: str) -> int:
        va = strings_start + len(strings)
        strings.extend(value.encode("ascii") + b"\0")
        return va

    name = string_va(BLOCK)
    error = string_va("Expected Modifier = <unique ModifierList> <nonnegative delay in ms>")
    row_names = [string_va(field[0]) for field in FIELDS]
    strings.extend(bytes(-len(strings) % 4))
    a = Asm(strings_start + len(strings))
    _emit_registration(a, name, table, base, update, module_data)
    _emit_parser(a, error, _PARSER_ABI)
    _emit_free_list(a, wb.WORLDBUILDER_OPERATOR_DELETE)
    code = tooltip_twin.resolve_immediates(
        a,
        [(f"imm_{name}", name) for name in ("data_factory", "instance_factory", "build_fields")],
    )

    out = bytearray(read_bytes(data, wb.WORLDBUILDER_AUTO_FIND_HEALING_VTABLE, _PRIMARY_SLOTS * 4))
    out += read_bytes(data, wb.WORLDBUILDER_AUTO_FIND_HEALING_UPDATE_VTABLE, _UPDATE_SLOTS * 4)
    out += read_bytes(data, wb.WORLDBUILDER_AUTO_FIND_HEALING_DATA_VTABLE, _DATA_SLOTS * 4)
    for slot, method in (
        (2, "snapshot_name"),
        (4, "name_key"),
        (_PRIMARY_SLOTS, "sleep"),
        (_PRIMARY_SLOTS + _UPDATE_SLOTS, "data_delete"),
    ):
        struct.pack_into("<I", out, slot * 4, a.label_va(method))
    out += tooltip_twin.field_table(
        [
            (row_name, parser or a.label_va("parse_modifier"), field[2] + _FIELD_SHIFT)
            for row_name, parser, field in zip(row_names, _PARSERS, FIELDS, strict=True)
        ]
    )
    out += strings
    assert a.base_va == base + len(out)
    out += code
    return bytes(out), a.label_va("register")


class ModelConditionModifierWorldbuilderPatch(Patch):
    """Teach Worldbuilder to load object templates with ModelConditionModifierUpdate."""

    name = "model-condition-modifier-wb"
    author = "Ostkannit"
    experimental = True
    description = (
        "Worldbuilder.exe (not game.dat): load ModelConditionModifierUpdate and its "
        "repeatable Modifier rows in the editor"
    )

    @staticmethod
    def _anchor_problems(data: bytes | bytearray) -> list[str]:
        return [
            f"unexpected Worldbuilder model-condition modifier anchor at {va:#010x}"
            for va, expected in wb.WORLDBUILDER_MODEL_CONDITION_MODIFIER_ANCHORS.items()
            if read_bytes(data, va, len(expected)) != expected
        ]

    def apply(self, data: bytearray) -> None:
        name_tables.check_not_rebased(data)
        site = wb.WORLDBUILDER_MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_CALL
        original = wb.WORLDBUILDER_MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_BYTES
        tooltip_twin.check_registration(
            data,
            site,
            wb.WORLDBUILDER_MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_PREFIX,
            original,
            "Worldbuilder build: ModelConditionSpecialAbilityUpdate",
        )
        problems = self._anchor_problems(data)
        if problems:
            raise ValueError(problems[0])
        base = allocate_section(
            data, SECTION, lambda va: _build(data, va)[0], tooltip_twin.CHARACTERISTICS
        )
        _, registration = _build(data, base)
        apply_byte_patch(
            data,
            va_to_offset(data, site) or 0,
            original,
            call_rel32(site, registration),
            "register ModelConditionModifierUpdate in Worldbuilder",
        )

    def verify(self, data: bytes | bytearray) -> list[str]:
        found = find_section(data, SECTION)
        if found is None:
            return [f"no {SECTION} section: the file does not carry this patch"]
        base, offset, _ = found
        expected, registration = _build(data, base)
        problems = self._anchor_problems(data)
        if data[offset : offset + len(expected)] != expected:
            problems.append(f"unexpected contents in {SECTION}")
        site = wb.WORLDBUILDER_MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_CALL
        hook = call_rel32(site, registration)
        if read_bytes(data, site, len(hook)) != hook:
            problems.append(f"Worldbuilder ModelConditionModifierUpdate does not reach {SECTION}")
        return problems
