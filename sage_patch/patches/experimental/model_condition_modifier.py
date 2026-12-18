"""Add a repeatable, condition-gated ModifierList behavior to RotWK.

Derivation and INI contract: ../docs/model-condition-modifier.md.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

from sage_ini.engine import BlockDelta, Engine, FieldDelta

from ... import addresses as addr
from ...addresses import (
    ATTRIBUTE_MODIFIER_POOL_ENTRIES,
    ATTRIBUTE_MODIFIER_POOL_ENTRY_EXPIRY,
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
from ...asm import JA, JAE, JB, JBE, JE, JLE, JNE, JS, Asm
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
from ..utils import model_conditions, tooltip_twin

__all__ = ["ModelConditionModifierPatch"]

BLOCK = "ModelConditionModifierUpdate"
SECTION = ".mcmod"
DATA_SIZE = 0x17C
INSTANCE_SIZE = 0x28
DATA_LIST = 0x178
NEVER = 0x3FFFFFFF
NO_PHASE = 0xFFFFFFFF
_JO = 0

_ANCHORS = (
    addr.MODEL_CONDITION_MODIFIER_RUNTIME_ANCHORS
    | addr.MODEL_CONDITION_MODIFIER_LOGIC_ANCHORS
    | addr.MODEL_CONDITION_MODIFIER_PLAYER_ANCHORS
    | addr.MODEL_CONDITION_MODIFIER_OBJECT_ANCHORS
)

FIELDS = (
    ("ModelCondition", addr.INI_PARSE_MODEL_CONDITIONS, 0x08, "Flags:ModelCondition"),
    ("Modifier", 0, DATA_LIST, "String[]"),
    ("TriggeredBy", addr.INI_PARSE_UPGRADE_MASK, 0x54, "Ref[]:upgrades"),
    ("ConflictsWith", addr.INI_PARSE_UPGRADE_MASK, 0xE4, "Ref[]:upgrades"),
    ("RequiresAllTriggers", addr.INI_PARSE_BOOL, 0x174, "Bool"),
    ("RequiresAllConflictingTriggers", addr.INI_PARSE_BOOL, 0x175, "Bool"),
)

# Each rule is a linked node containing the interned name and its delay. Each recipient record
# contains (next, ObjectID, store index, expected expiry, seen frame). Expiry zero is unowned.
# The list records only ObjectIDs, since a horde can replace its members while its bonus is held.
RULE_SIZE = 12
RECORD_SIZE = 20


@dataclass(frozen=True, slots=True)
class _ModifierParserABI:
    next_token: int
    name_key_generator: int
    name_to_key: int
    allocate: int
    format_error: int
    error_type: int
    throw_error: int
    logic_rate: int | None = None


_GAME_PARSER = _ModifierParserABI(
    next_token=addr.INI_NEXT_TOKEN_OR_NULL,
    name_key_generator=addr.THE_NAME_KEY_GENERATOR,
    name_to_key=addr.NAME_KEY_FROM_CSTR,
    allocate=addr.OPERATOR_NEW,
    format_error=addr.INI_FORMAT_ERROR,
    error_type=addr.INI_ERROR_TYPE,
    throw_error=addr.CXX_THROW_EXCEPTION,
    logic_rate=addr.LOGIC_FRAMES_PER_SECOND,
)


def _push_label(a: Asm, target: str) -> None:
    a.emit(0x68).label(f"imm_{target}").emit(bytes(4))


def _emit_registration(a: Asm, layout: dict[str, int]) -> None:
    a.label("register")
    a.emit(bytes.fromhex("558bec568bf1"))  # save the factory and replay the wrapped registration
    for displacement in (0x1C, 0x18, 0x14, 0x10, 0x0C, 0x08):
        a.emit(0xFF, 0x75, displacement)
    a.emit(bytes.fromhex("8bce"))
    a.call_absolute(addr.OBJECT_IMAGE_UPGRADE_REGISTER)
    a.emit(bytes.fromhex("6a008bcc"), 0x68, u32(layout["name"]))
    a.call_absolute(addr.ASCII_STRING_CTOR)
    a.emit(bytes.fromhex("6a01506a006a00"))  # interface mask 1, name, two null arguments
    _push_label(a, "data_factory")
    _push_label(a, "instance_factory")
    a.emit(bytes.fromhex("8bce"))
    a.call_absolute(addr.OBJECT_IMAGE_UPGRADE_REGISTER)
    a.emit(bytes.fromhex("8bcc"))
    a.call_absolute(addr.ASCII_STRING_DTOR)
    a.emit(bytes.fromhex("83c4045e5dc21800"))

    a.label("instance_factory")
    a.emit(bytes.fromhex("568b742408"), 0x6A, INSTANCE_SIZE)
    a.call_absolute(addr.OPERATOR_NEW)
    a.emit(bytes.fromhex("5985c0"))
    a.jcc(JE, "instance_factory_done")
    a.emit(bytes.fromhex("8bc8ff74240c56"))  # ctor(this, Thing*, ModuleData*)
    a.call_absolute(addr.UPDATE_MODULE_CTOR)
    a.emit(bytes.fromhex("c700"), u32(layout["primary"]))
    a.emit(bytes.fromhex("c74010"), u32(layout["secondary"]))
    a.emit(bytes.fromhex("c74020"), u32(NO_PHASE), bytes.fromhex("83602400"))
    a.label("instance_factory_done")
    a.emit(bytes.fromhex("5ec3"))

    a.label("data_factory")
    a.emit(bytes.fromhex("5657"), 0x68, u32(DATA_SIZE))
    a.call_absolute(addr.OPERATOR_NEW)
    a.emit(bytes.fromhex("598bf085f6"))
    a.jcc(JE, "data_factory_done")
    a.emit(bytes.fromhex("8bfe33c0b9"), u32(DATA_SIZE // 4), bytes.fromhex("f3ab"))
    a.emit(bytes.fromhex("c706"), u32(layout["data"]))
    a.emit(bytes.fromhex("8b4c240c85c9"))
    a.jcc(JE, "data_factory_done")
    _push_label(a, "build_fields")
    a.emit(0x56)
    a.call_absolute(addr.OBJECT_IMAGE_UPGRADE_REGISTER_CLEANUP)
    a.label("data_factory_done")
    a.emit(bytes.fromhex("8bc65f5ec3"))

    a.label("build_fields")
    a.emit(bytes.fromhex("8b4c24046a00"), 0x68, u32(layout["table"]))
    a.call_absolute(addr.OBJECT_IMAGE_UPGRADE_APPEND_FIELD_TABLE)
    a.emit(0xC3)

    a.label("snapshot_name")
    a.emit(0xB8, u32(layout["name"]), 0xC3)
    a.label("name_key")
    a.emit(0x68, u32(layout["name"]), bytes.fromhex("8b0d"), u32(addr.THE_NAME_KEY_GENERATOR))
    a.call_absolute(addr.NAME_KEY_FROM_CSTR)
    a.emit(0xC3)

    a.label("process_disabled")
    a.emit(bytes.fromhex("8b442404c700ffffffffc20400"))
    # The hidden output value is a bitset and need not be initialized by the caller.

    a.label("data_delete")
    a.emit(bytes.fromhex("518d89"), u32(DATA_LIST))
    a.call("free_list")
    a.emit(0x59)
    a.jmp_absolute(addr.UPDATE_MODULE_DATA_DELETE)


def _emit_parser(a: Asm, error_message: int, abi: _ModifierParserABI) -> None:
    a.label("parse_modifier")  # cdecl(INI*, instance, &ruleList, userData)
    a.emit(bytes.fromhex("558bec83ec085356578b7508"))
    a.emit(bytes.fromhex("6a008bce"))
    a.call_absolute(abi.next_token)
    a.emit(bytes.fromhex("85c0"))
    a.jcc(JE, "modifier_error")
    a.emit(bytes.fromhex("508b0d"), u32(abi.name_key_generator))
    a.call_absolute(abi.name_to_key)
    a.emit(bytes.fromhex("8bd86a008bce"))
    a.call_absolute(abi.next_token)
    a.emit(bytes.fromhex("85c0"))
    a.jcc(JE, "modifier_error")
    a.emit(bytes.fromhex("8bf833c0"))
    a.label("delay_digit")
    a.emit(bytes.fromhex("0fb61783ea3083fa09"))
    a.jcc(JA, "modifier_error")
    a.emit(bytes.fromhex("6bc00a"))
    a.jcc(_JO, "modifier_error")
    a.emit(bytes.fromhex("03c2"))
    a.jcc(_JO, "modifier_error")
    a.emit(bytes.fromhex("47803f00"))
    a.jcc(JNE, "delay_digit")
    if abi.logic_rate is not None:
        # Round up to a simulation tick, with a 64-bit intermediate.
        a.emit(bytes.fromhex("f725"), u32(abi.logic_rate))
        a.emit(0x05, u32(999), bytes.fromhex("83d200b9"), u32(1000), bytes.fromhex("f7f1"))
    a.emit(bytes.fromhex("8945fc6a008bce"))
    a.call_absolute(abi.next_token)
    a.emit(bytes.fromhex("85c0"))
    a.jcc(JNE, "modifier_error")
    a.emit(bytes.fromhex("8b7d10"))  # link in declaration order
    a.label("find_rule_link")
    a.emit(bytes.fromhex("8b0785c0"))
    a.jcc(JE, "allocate_rule")
    a.emit(bytes.fromhex("395804"))
    a.jcc(JE, "modifier_error")
    a.emit(bytes.fromhex("8bf8"))
    a.jmp("find_rule_link")
    a.label("allocate_rule")
    a.emit(0x6A, RULE_SIZE)
    a.call_absolute(abi.allocate)
    a.emit(bytes.fromhex("5985c0"))
    a.jcc(JE, "modifier_error")
    a.emit(bytes.fromhex("8320008958048b55fc89500889075f5e5bc9c3"))

    a.label("modifier_error")
    a.emit(0x68, u32(error_message), bytes.fromhex("6a038d45f850"))
    a.call_absolute(abi.format_error)
    a.emit(bytes.fromhex("83c40c"), 0x68, u32(abi.error_type), bytes.fromhex("8d45f850"))
    a.call_absolute(abi.throw_error)
    a.emit(bytes.fromhex("cc"))


def _emit_update(a: Asm) -> None:
    a.label("update")  # this = Update interface (instance + 0x10)
    a.emit(bytes.fromhex("558bec5356578d71f0a1"), u32(THE_GAME_LOGIC))
    a.emit(bytes.fromhex("85c0"))
    a.jcc(JE, "update_done")
    a.emit(bytes.fromhex("8b58"), GAME_LOGIC_FRAME, bytes.fromhex("8b7e048b4e08"))
    a.emit(bytes.fromhex("f681"), u32(OBJECT_EFFECTIVELY_DEAD_FLAG), 1)
    a.jcc(JNE, "inactive")
    a.emit(bytes.fromhex("8d47085081c1"), u32(model_conditions.MASK_OFFSET))
    a.call_absolute(addr.MODEL_CONDITION_TEST_ANY)
    a.emit(bytes.fromhex("84c0"))
    a.jcc(JE, "inactive")
    a.emit(bytes.fromhex("8bce"))
    a.call("upgrades_allow")
    a.emit(bytes.fromhex("84c0"))
    a.jcc(JE, "inactive")

    a.emit(bytes.fromhex("837e20ff"))
    a.jcc(JNE, "rules")
    a.emit(bytes.fromhex("895e20"))
    a.label("rules")
    a.emit(bytes.fromhex("8bbf"), u32(DATA_LIST))
    a.label("next_rule")
    a.emit(bytes.fromhex("85ff"))
    a.jcc(JE, "reconcile_update")
    a.emit(bytes.fromhex("8bc32b46203b4708"))  # elapsed >= delay
    a.jcc(JB, "advance_rule")
    a.emit(bytes.fromhex("ff77048b0d"), u32(THE_ATTRIBUTE_MODIFIER_STORE))
    a.call_absolute(addr.ATTRIBUTE_MODIFIER_STORE_FIND_INDEX)
    a.emit(bytes.fromhex("85c0"))
    a.jcc(JS, "advance_rule")
    a.emit(bytes.fromhex("53508bce"))
    a.call("mark_recipients")
    a.label("advance_rule")
    a.emit(bytes.fromhex("8b3f"))
    a.jmp("next_rule")

    a.label("inactive")
    a.emit(bytes.fromhex("834e20ff"))
    a.label("reconcile_update")
    a.emit(bytes.fromhex("6a00538bce"))
    a.call("reconcile")
    a.label("update_done")
    a.emit(bytes.fromhex("6a01585f5e5bc9c3"))

    a.label("upgrades_allow")  # this = complete instance
    a.emit(bytes.fromhex("56578bf18b7e048d4f54"))
    a.call_absolute(UPGRADE_MASK_ANY)
    a.emit(bytes.fromhex("84c0"))
    a.jcc(JE, "test_conflicts")
    a.emit(bytes.fromhex("0fb687"), u32(FIELDS[4][2]), bytes.fromhex("508d475450ff7608"))
    a.call("mask_held")
    a.emit(bytes.fromhex("84c0"))
    a.jcc(JE, "upgrade_gate_done")
    a.label("test_conflicts")
    a.emit(bytes.fromhex("8d8f"), u32(FIELDS[3][2]))
    a.call_absolute(UPGRADE_MASK_ANY)
    a.emit(bytes.fromhex("84c0"))
    a.jcc(JE, "upgrade_gate_open")
    a.emit(bytes.fromhex("0fb687"), u32(FIELDS[5][2]), 0x50)
    a.emit(bytes.fromhex("8d87"), u32(FIELDS[3][2]), bytes.fromhex("50ff7608"))
    a.call("mask_held")
    a.emit(bytes.fromhex("3401"))
    a.jmp("upgrade_gate_done")
    a.label("upgrade_gate_open")
    a.emit(bytes.fromhex("b001"))
    a.label("upgrade_gate_done")
    a.emit(bytes.fromhex("5f5ec3"))

    a.label("mask_held")  # stdcall(Object*, mask*, requireAll)
    a.emit(bytes.fromhex("558bec56578b7508bf"), u32(UPGRADE_MASK_TEST_ANY))
    a.emit(bytes.fromhex("837d1000"))
    a.jcc(JE, "test_object_mask")
    a.emit(0xBF, u32(UPGRADE_MASK_TEST_ALL))
    a.label("test_object_mask")
    a.emit(bytes.fromhex("ff750c8d8e"), u32(addr.OBJECT_UPGRADE_MASK), b"\xff\xd7")
    a.emit(bytes.fromhex("84c0"))
    a.jcc(JNE, "mask_held_done")
    a.emit(bytes.fromhex("8bce"))
    a.call_absolute(OBJECT_GET_CONTROLLING_PLAYER)
    a.emit(bytes.fromhex("85c0"))
    a.jcc(JE, "mask_held_done")
    a.emit(bytes.fromhex("ff750c8d88"), u32(addr.PLAYER_COMPLETED_UPGRADE_MASK), b"\xff\xd7")
    a.label("mask_held_done")
    a.emit(bytes.fromhex("5f5ec9c20c00"))


def _emit_recipients(a: Asm) -> None:
    a.label("mark_recipients")  # this = instance, stack = modifier index, frame
    a.emit(bytes.fromhex("558bec83ec0c5356578bd98b7b08"))
    a.emit(bytes.fromhex("ff750cff7508578bcb"))
    a.call("mark_target")
    a.emit(bytes.fromhex("8b8f"), u32(addr.OBJECT_CONTAIN), bytes.fromhex("85c9"))
    a.jcc(JE, "recipients_done")
    a.emit(bytes.fromhex("8b01ff50"), addr.CONTAIN_GET_HORDE_IFACE_SLOT, bytes.fromhex("8bf085f6"))
    a.jcc(JE, "recipients_done")
    a.emit(bytes.fromhex("ff75088b0d"), u32(THE_ATTRIBUTE_MODIFIER_STORE))
    a.call_absolute(addr.ATTRIBUTE_MODIFIER_STORE_GET_LIST)
    a.emit(bytes.fromhex("85c0"))
    a.jcc(JE, "recipients_done")
    a.emit(bytes.fromhex("8378"), addr.MODIFIER_LIST_CATEGORY, 6)
    a.jcc(JE, "recipients_done")  # stock HordeContain only applies this category to itself
    a.emit(bytes.fromhex("8d8e"), struct.pack("<i", addr.HORDE_IFACE_TO_CONTAIN_INTERFACE))
    a.emit(bytes.fromhex("8b018d55f452ff90"), u32(addr.HORDE_CONTAIN_MEMBER_LIST_SLOT))
    a.emit(bytes.fromhex("8b45f88b008b38"))
    a.jmp("test_member")
    a.label("mark_member")
    a.emit(bytes.fromhex("ff750cff7508ff77088bcb"))
    a.call("mark_target")
    a.emit(bytes.fromhex("8b3f"))
    a.label("test_member")
    a.emit(bytes.fromhex("8b45f83b38"))
    a.jcc(JNE, "mark_member")
    a.emit(bytes.fromhex("8b46"), addr.HORDE_IFACE_LINKED_OBJECTS, bytes.fromhex("8b7808"))
    a.jmp("test_linked")
    a.label("mark_linked")
    a.emit(bytes.fromhex("ff77108b0d"), u32(THE_GAME_LOGIC))
    a.call_absolute(GAME_LOGIC_FIND_OBJECT_BY_ID)
    a.emit(bytes.fromhex("ff750cff7508508bcb"))
    a.call("mark_target")
    a.emit(0x57)
    a.call_absolute(addr.STD_MAP_ITERATOR_INCREMENT)
    a.emit(bytes.fromhex("598bf8"))
    a.label("test_linked")
    a.emit(bytes.fromhex("3b7e"), addr.HORDE_IFACE_LINKED_OBJECTS)
    a.jcc(JNE, "mark_linked")
    a.label("recipients_done")
    a.emit(bytes.fromhex("5f5e5bc9c20800"))

    a.label("mark_target")  # this = instance, stack = Object*, modifier index, frame
    a.emit(bytes.fromhex("558bec53568d71248b450885c0"))
    a.jcc(JE, "mark_target_done")
    a.emit(bytes.fromhex("f680"), u32(OBJECT_EFFECTIVELY_DEAD_FLAG), 1)
    a.jcc(JNE, "mark_target_done")
    a.emit(bytes.fromhex("8b58"), OBJECT_ID, bytes.fromhex("85db"))
    a.jcc(JE, "mark_target_done")
    a.emit(bytes.fromhex("8b068b550c"))
    a.label("find_record")
    a.emit(bytes.fromhex("85c0"))
    a.jcc(JE, "new_record")
    a.emit(bytes.fromhex("395804"))
    a.jcc(JNE, "next_record")
    a.emit(bytes.fromhex("395008"))
    a.jcc(JE, "stamp_record")
    a.label("next_record")
    a.emit(bytes.fromhex("8bf08b00"))
    a.jmp("find_record")
    a.label("new_record")
    a.emit(0x6A, RECORD_SIZE)
    a.call_absolute(addr.OPERATOR_NEW)
    a.emit(bytes.fromhex("5985c0"))
    a.jcc(JE, "mark_target_done")
    a.emit(bytes.fromhex("83200089068958048b550c89500883600c00"))
    a.label("stamp_record")
    a.emit(bytes.fromhex("8b5510895010"))
    a.label("mark_target_done")
    a.emit(bytes.fromhex("5e5bc9c20c00"))


def _emit_pool(a: Asm) -> None:
    a.label("find_entry")  # this = pool, eax = modifier index, return entry or null
    a.emit(bytes.fromhex("8b51"), ATTRIBUTE_MODIFIER_POOL_ENTRIES)
    a.jmp("test_entry")
    a.label("check_entry")
    a.emit(bytes.fromhex("3902"))
    a.jcc(JE, "found_entry")
    a.emit(bytes.fromhex("83c210"))
    a.label("test_entry")
    a.emit(bytes.fromhex("3b51"), ATTRIBUTE_MODIFIER_POOL_ENTRIES + 4)
    a.jcc(JNE, "check_entry")
    a.emit(bytes.fromhex("33d2"))
    a.label("found_entry")
    a.emit(bytes.fromhex("8bc2c3"))

    a.label("change_pool")  # stdcall(Object*, pool*, AsciiString*, remove)
    a.emit(bytes.fromhex("558bec5356578b750833ff"))
    a.emit(bytes.fromhex("8b460483b8"), u32(addr.THING_TEMPLATE_COMMAND_POINT_BONUS), 0)
    a.jcc(JLE, "change")
    a.emit(bytes.fromhex("8bce"))
    a.call_absolute(OBJECT_GET_CONTROLLING_PLAYER)
    a.emit(bytes.fromhex("8bf885ff"))
    a.jcc(JE, "change")
    a.emit(bytes.fromhex("568bcf"))
    a.call_absolute(addr.PLAYER_REMOVE_COMMAND_POINTS_FOR_OBJECT)
    a.label("change")
    a.emit(bytes.fromhex("8b4d0c837d1400"))
    a.jcc(JNE, "remove")
    a.emit(bytes.fromhex("6a00ff7510"))  # native override 0 holds the list indefinitely
    a.call_absolute(addr.MODIFIER_HOLDER_APPLY_MODIFIER_LIST)
    a.emit(bytes.fromhex("0fb6d8"))
    a.jmp("restore_command_points")
    a.label("remove")
    a.emit(bytes.fromhex("ff7510"))
    a.call_absolute(addr.MODIFIER_HOLDER_REMOVE_MODIFIER_LIST)
    a.emit(bytes.fromhex("33db"))
    a.label("restore_command_points")
    a.emit(bytes.fromhex("85ff"))
    a.jcc(JE, "change_pool_done")
    a.emit(bytes.fromhex("568bcf"))
    a.call_absolute(addr.PLAYER_ADD_COMMAND_POINTS_FOR_OBJECT)
    a.label("change_pool_done")
    a.emit(bytes.fromhex("8bc35f5e5bc9c21000"))


def _emit_reconcile(a: Asm) -> None:
    a.label("reconcile")  # this = instance, stack = frame, destroying
    a.emit(bytes.fromhex("558bec83ec0c535657894dfc8d5924"))
    a.label("reconcile_next")
    a.emit(bytes.fromhex("8b3385f6"))
    a.jcc(JE, "reconcile_done")
    a.emit(bytes.fromhex("8b4508394610"))
    a.jcc(JNE, "untouched")
    a.emit(bytes.fromhex("8b4dfc837920ff"))
    a.jcc(JNE, "resolve_recipient")
    a.label("untouched")
    a.emit(bytes.fromhex("837e0c00"))
    a.jcc(JE, "discard")
    a.emit(bytes.fromhex("39460c"))
    a.jcc(JBE, "discard")
    a.emit(bytes.fromhex("817e0c"), u32(NEVER))
    a.jcc(JNE, "retain")  # a timed native entry, leave it to the pool
    a.label("resolve_recipient")
    a.emit(bytes.fromhex("8b4604837d0c00"))
    a.jcc(JE, "lookup_recipient")
    a.emit(bytes.fromhex("8b4dfc8b49083941"), OBJECT_ID)
    a.jcc(JE, "discard")  # owner is being destroyed, other horde recipients may survive
    a.label("lookup_recipient")
    a.emit(bytes.fromhex("508b0d"), u32(THE_GAME_LOGIC))
    a.call_absolute(GAME_LOGIC_FIND_OBJECT_BY_ID)
    a.emit(bytes.fromhex("85c0"))
    a.jcc(JE, "discard")
    a.emit(bytes.fromhex("8945f88bc8"))
    a.call_absolute(addr.OBJECT_GET_MODIFIER_HOLDER)
    a.emit(bytes.fromhex("85c0"))
    a.jcc(JE, "discard")
    a.emit(bytes.fromhex("8bf88bcf8b4608"))
    a.call("find_entry")
    a.emit(bytes.fromhex("8945f48b4e0c85c0"))
    a.jcc(JE, "entry_absent")
    a.emit(bytes.fromhex("3b48"), ATTRIBUTE_MODIFIER_POOL_ENTRY_EXPIRY)
    a.jcc(JNE, "discard")  # a preexisting or subsequently replaced native entry
    a.label("entry_absent")
    a.emit(bytes.fromhex("8b4508394610"))
    a.jcc(JNE, "release")
    a.emit(bytes.fromhex("8b4dfc837920ff"))
    a.jcc(JE, "release")
    a.emit(bytes.fromhex("8b45f485c0"))
    a.jcc(JE, "apply_modifier")
    a.emit(bytes.fromhex("c740"), ATTRIBUTE_MODIFIER_POOL_ENTRY_EXPIRY, u32(NEVER))
    a.jmp("held")

    a.label("apply_modifier")
    a.call("get_definition")
    a.emit(bytes.fromhex("85c0"))
    a.jcc(JE, "discard")
    a.emit(bytes.fromhex("83c0"), addr.MODIFIER_LIST_NAME, bytes.fromhex("6a005057ff75f8"))
    a.call("change_pool")
    a.emit(bytes.fromhex("84c0"))
    a.jcc(JE, "discard")
    a.label("held")
    a.emit(bytes.fromhex("c7460c"), u32(NEVER))
    a.jmp("retain")

    a.label("release")
    a.emit(bytes.fromhex("837df400"))
    a.jcc(JE, "discard")
    a.call("get_definition")
    a.emit(bytes.fromhex("85c0"))
    a.jcc(JE, "discard")
    a.emit(bytes.fromhex("8b50"), addr.MODIFIER_LIST_DURATION, bytes.fromhex("85d2"))
    a.jcc(JLE, "remove_now")
    a.emit(bytes.fromhex("8b4df48b450803c2"))
    a.emit(0x3D, u32(NEVER - 1))
    a.jcc(JBE, "set_expiry")
    a.emit(0xB8, u32(NEVER - 1))
    a.emit(bytes.fromhex("8bd02b5508"))
    a.label("set_expiry")
    a.emit(bytes.fromhex("8941"), ATTRIBUTE_MODIFIER_POOL_ENTRY_EXPIRY, bytes.fromhex("89460c"))
    a.emit(bytes.fromhex("3b47"), addr.ATTRIBUTE_MODIFIER_POOL_NEXT_EXPIRATION)
    a.jcc(JAE, "retain")
    a.emit(
        bytes.fromhex("8947"),
        addr.ATTRIBUTE_MODIFIER_POOL_NEXT_EXPIRATION,
        bytes.fromhex("52ff75f88bcf"),
    )
    a.call_absolute(addr.GAME_LOGIC_SCHEDULE_UPDATE)
    a.jmp("retain")

    a.label("remove_now")
    a.emit(bytes.fromhex("83c0"), addr.MODIFIER_LIST_NAME, bytes.fromhex("6a015057ff75f8"))
    a.call("change_pool")
    a.label("discard")
    a.emit(bytes.fromhex("8b06890356"))
    a.call_absolute(addr.OPERATOR_DELETE)
    a.emit(0x59)
    a.jmp("reconcile_next")
    a.label("retain")
    a.emit(bytes.fromhex("8bde"))
    a.jmp("reconcile_next")
    a.label("reconcile_done")
    a.emit(bytes.fromhex("5f5e5bc9c20800"))

    a.label("get_definition")  # esi = record, return ModifierList*
    a.emit(bytes.fromhex("ff76088b0d"), u32(THE_ATTRIBUTE_MODIFIER_STORE))
    a.call_absolute(addr.ATTRIBUTE_MODIFIER_STORE_GET_LIST)
    a.emit(0xC3)


def _emit_free_list(a: Asm, deallocate: int) -> None:
    a.label("free_list")  # this = address of first link, both node types have link at +0
    a.emit(bytes.fromhex("568b31832100"))
    a.label("delete_node")
    a.emit(bytes.fromhex("85f6"))
    a.jcc(JE, "free_list_done")
    a.emit(bytes.fromhex("568b36"))
    a.call_absolute(deallocate)
    a.emit(0x59)
    a.jmp("delete_node")
    a.label("free_list_done")
    a.emit(bytes.fromhex("5ec3"))


def _emit_snapshot(a: Asm) -> None:
    a.label("instance_delete")
    a.emit(bytes.fromhex("568bf1834e20ffa1"), u32(THE_GAME_LOGIC), bytes.fromhex("85c0"))
    a.jcc(JE, "free_records")
    a.emit(bytes.fromhex("833d"), u32(THE_ATTRIBUTE_MODIFIER_STORE), 0)
    a.jcc(JE, "free_records")
    a.emit(bytes.fromhex("6a01ff70"), GAME_LOGIC_FRAME, bytes.fromhex("8bce"))
    a.call("reconcile")
    a.label("free_records")
    a.emit(bytes.fromhex("8d4e24"))
    a.call("free_list")
    a.emit(bytes.fromhex("8bce5e"))
    a.jmp_absolute(addr.UPDATE_MODULE_DELETE)

    _emit_free_list(a, addr.OPERATOR_DELETE)

    a.label("xfer")
    a.emit(bytes.fromhex("558bec83ec0c5356578bd98b7508"))
    a.emit(bytes.fromhex("66c745f801018d45f8508bce8b06ff5028"))
    a.emit(bytes.fromhex("568bcb"))
    a.call_absolute(addr.UPDATE_MODULE_XFER)
    a.emit(bytes.fromhex("8d4320508bce8b06ff507c"))
    a.emit(bytes.fromhex("8bce8b06ff5004"))
    a.emit(bytes.fromhex("0fb6c08945f48365fc0085c0"))
    a.jcc(JNE, "count_records")
    a.emit(bytes.fromhex("8b4324"))
    a.label("count_nodes")
    a.emit(bytes.fromhex("85c0"))
    a.jcc(JE, "count_records")
    a.emit(bytes.fromhex("ff45fc8b00"))
    a.jmp("count_nodes")
    a.label("count_records")
    a.emit(bytes.fromhex("8d45fc508bce8b06ff507c"))
    a.emit(bytes.fromhex("837df400"))
    a.jcc(JE, "xfer_record_data")
    a.emit(bytes.fromhex("8d4b24"))
    a.call("free_list")
    a.emit(bytes.fromhex("8d7b24"))
    a.label("allocate_records")
    a.emit(bytes.fromhex("837dfc00"))
    a.jcc(JE, "xfer_record_data")
    a.emit(0x6A, RECORD_SIZE)
    a.call_absolute(addr.OPERATOR_NEW)
    a.emit(bytes.fromhex("59832000834810ff89078bf8ff4dfc"))
    a.jmp("allocate_records")

    a.label("xfer_record_data")
    a.emit(bytes.fromhex("8b7b24"))
    a.label("xfer_record")
    a.emit(bytes.fromhex("85ff"))
    a.jcc(JE, "xfer_done")
    for offset in (4, 8, 12):
        a.emit(bytes.fromhex("8d47"), offset, bytes.fromhex("508bce8b06ff507c"))
    a.emit(bytes.fromhex("8b3f"))
    a.jmp("xfer_record")
    a.label("xfer_done")
    a.emit(bytes.fromhex("5f5e5bc9c20400"))


def _layout(base: int) -> dict[str, int]:
    return {
        "primary": base,
        "secondary": base + 13 * 4,
        "data": base + 16 * 4,
        "table": base
        + (addr.UPDATE_MODULE_VTABLE_SLOTS + 3 + addr.UPDATE_MODULE_DATA_VTABLE_SLOTS) * 4,
    }


def _build(data: bytes | bytearray, base: int) -> tuple[bytes, int]:
    layout = _layout(base)
    strings = bytearray()

    def string_va(value: str) -> int:
        va = layout["table"] + (len(FIELDS) + 1) * tooltip_twin.FIELD_ROW_SIZE + len(strings)
        strings.extend(value.encode("ascii") + b"\0")
        return va

    layout["name"] = string_va(BLOCK)
    error = string_va("Expected Modifier = <unique ModifierList> <nonnegative delay in ms>")
    row_names = [string_va(name) for name, *_ in FIELDS]
    strings.extend(bytes(-len(strings) % 4))
    a = Asm(layout["table"] + (len(FIELDS) + 1) * tooltip_twin.FIELD_ROW_SIZE + len(strings))
    _emit_registration(a, layout)
    _emit_parser(a, error, _GAME_PARSER)
    _emit_update(a)
    _emit_recipients(a)
    _emit_pool(a)
    _emit_reconcile(a)
    _emit_snapshot(a)
    code = tooltip_twin.resolve_immediates(
        a,
        [(f"imm_{name}", name) for name in ("data_factory", "instance_factory", "build_fields")],
    )
    out = bytearray(read_bytes(data, addr.UPDATE_MODULE_VTABLE, 13 * 4))
    out += read_bytes(data, addr.UPDATE_MODULE_INTERFACE_VTABLE, 3 * 4)
    out += read_bytes(
        data, addr.UPDATE_MODULE_DATA_VTABLE, addr.UPDATE_MODULE_DATA_VTABLE_SLOTS * 4
    )
    slots = {
        0: "instance_delete",
        2: "snapshot_name",
        3: "xfer",
        4: "name_key",
        13: "update",
        14: "process_disabled",
        16: "data_delete",
    }
    for slot, method in slots.items():
        struct.pack_into("<I", out, slot * 4, a.label_va(method))
    out += tooltip_twin.field_table(
        [
            (row_name, parser or a.label_va("parse_modifier"), offset)
            for row_name, (_, parser, offset, _) in zip(row_names, FIELDS, strict=True)
        ]
    )
    out += strings
    assert base + len(out) == a.base_va
    out += code
    return bytes(out), a.label_va("register")


class ModelConditionModifierPatch(Patch):
    """Register a simulation-side behavior with timed, self-applied modifiers."""

    name = "model-condition-modifier"
    experimental = True
    author = "Ostkannit"
    description = (
        "Adds ModelConditionModifierUpdate with any-of model conditions, upgrade gates, "
        "and delayed ModifierLists whose durations start when the gate closes"
    )

    @staticmethod
    def _anchor_problems(data: bytes | bytearray) -> list[str]:
        return [
            f"unexpected RotWK model-condition modifier anchor at {va:#010x}"
            for va, expected in _ANCHORS.items()
            if read_bytes(data, va, len(expected)) != expected
        ]

    def apply(self, data: bytearray) -> None:
        tooltip_twin.check_registration(
            data,
            addr.MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_CALL,
            addr.MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_PREFIX,
            addr.MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_BYTES,
            "build: ModelConditionSpecialAbilityUpdate",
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
            va_to_offset(data, addr.MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_CALL) or 0,
            addr.MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_BYTES,
            call_rel32(addr.MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_CALL, registration),
            "register ModelConditionModifierUpdate",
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
        hook = call_rel32(addr.MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_CALL, registration)
        if read_bytes(data, addr.MODEL_CONDITION_SPECIAL_ABILITY_REGISTER_CALL, len(hook)) != hook:
            problems.append(f"ModelConditionModifierUpdate registration does not reach {SECTION}")
        return problems

    def ini_surface(self) -> Engine:
        return Engine(
            blocks=(BlockDelta(BLOCK, patch=self.name),),
            fields=tuple(
                FieldDelta(
                    BLOCK,
                    name,
                    model_type,
                    default=False if model_type == "Bool" else None,
                    patch=self.name,
                )
                for name, _, _, model_type in FIELDS
            ),
        )
