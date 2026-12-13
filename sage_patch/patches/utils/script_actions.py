"""New script actions: a template the editor offers, a template the engine parses, and a body.

A script action exists in three places, and a patch that adds one has to reach all three:

1. **`game.dat`'s template table** - 600 fixed `0x80`-byte records at `owner + 0x20 + id*0x80`,
   filled by `SCRIPT_ACTION_TEMPLATE_INIT`. The map loader and Lua resolve an action through it, so
   the internal name and the parameter types a map stores have to be here.
2. **`game.dat`'s dispatch** - the 600-word jump table of `ScriptActions::executeAction`. A slot
   that holds `SCRIPT_ACTION_EPILOGUE` is a stub: the action exists and does nothing.
3. **`Worldbuilder.exe`'s template table** - the editor's own copy of (1), with the same record
   layout, filled by `WORLDBUILDER_SCRIPT_ACTION_TEMPLATES_INIT`. It is what the New action tree,
   the sentence and the parameter dialogs are built from.

Both tables are a fixed 600 records with the conditions straight after them, so a new action takes
the id of an action that never runs: one whose dispatch is a stub and which the script engine's own
first stage does not handle either (`docs/living-campaign/dead-script-actions.md`). `ACTION_POOL`
lists them. The patch rewrites that id's whole template - name, menu path, sentence and parameter
types - rather than reading its arguments out of an unrelated action's fields.

**Registration is shared.** Both initializers end in one string assignment
(`SCRIPT_ACTION_TEMPLATE_LAST_SET`, `WORLDBUILDER_SCRIPT_ACTION_TEMPLATE_LAST_SET`), the only place
a hook runs after every stock record is filled. One patch can own that call, so the first action
patch applied installs a **host** there: a cave that replays the assignment and then calls through
`HOST_SLOTS` five-byte slots, each a `nop` until an action patch writes a `call` to its own
registrar into one. Later action patches find the host and take the next free slot. No two patches
write the same bytes, and any subset applies in any order; the order decides only which slot each
registrar lands in.

A patch built on this either subclasses `ScriptActionPatch` / `ScriptActionWorldbuilderPatch`, or,
when it hooks other engine code as well, calls `install_actions` and `verify_actions` from its own
`apply` and `verify`.

The body of an action runs as a case of `executeAction`: `esi` is the `ScriptAction`, `edi` the
`ScriptActions` object, `ebp` the dispatcher's frame. It may use any register and must leave through
`jmp SCRIPT_ACTION_EPILOGUE` with `esp` as it found it. By default a generated **guard** runs first
and sends anything but the declared parameter count and types straight to the epilogue, so the body
may read its parameters without checking them. The map loader resolves an action by its stored
name, so a map saved against the stock template of a reused id loads as `NO_OP` rather than
reaching the body; the guard covers what still can, such as a map saved against an earlier
parameter list under the same name.

Derivation and the open questions: `../../docs/script-action-framework.md`.
"""

from __future__ import annotations

import re
import struct
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass

from ...addresses import (
    SCRIPT_ACTION_EPILOGUE,
    SCRIPT_ACTION_JUMP_TABLE,
    SCRIPT_ACTION_PARAM_ARRAY,
    SCRIPT_ACTION_PARAM_COUNT,
    SCRIPT_ACTION_TEMPLATE_INIT,
    SCRIPT_ACTION_TEMPLATE_LAST_SET,
    SCRIPT_PARAMETER_TYPE,
    SCRIPT_TEMPLATE_STRING_SET,
    WORLDBUILDER_ASCIISTRING_SET,
    WORLDBUILDER_SCRIPT_ACTION_TEMPLATE_LAST_SET,
    WORLDBUILDER_SCRIPT_ACTION_TEMPLATES_INIT,
)
from ...asm import JE, JNE, Asm
from ...patcher import Patch
from ...utils import (
    allocate_section,
    apply_byte_patch,
    call_rel32,
    file_offset,
    find_section,
    u32,
)

__all__ = [
    "ACTION_CLAIMS",
    "ACTION_POOL",
    "GAME",
    "GAME_HOST_STOCK",
    "HOST_FILLER",
    "HOST_SECTION",
    "HOST_SLOTS",
    "MAX_FRAGMENTS",
    "MAX_PARAMETERS",
    "STAGE_ONE_ACTION_IDS",
    "WORLDBUILDER",
    "WORLDBUILDER_HOST_SECTION",
    "WORLDBUILDER_HOST_STOCK",
    "Binary",
    "Parameter",
    "ScriptActionPatch",
    "ScriptActionSpec",
    "ScriptActionWorldbuilderPatch",
    "build_action_section",
    "build_host",
    "build_registrar",
    "catalogue_rows",
    "guard_label",
    "host_slot_vas",
    "install_actions",
    "install_worldbuilder_templates",
    "registrar_label",
    "verify_actions",
    "verify_worldbuilder_templates",
]

#: The 32 action ids the script engine handles itself before it reaches `executeAction`
#: (`0x0060C211`). Their dispatch slots are stubs too, but a body there would never run.
STAGE_ONE_ACTION_IDS = frozenset(
    {1, 2, 5, 6, 8, 9, 10, 15, 16, 20, 103, 124, 125, 126, 127, 132, 133, 134}
    | {150, 151, 152, 153, 154, 155, 373, 374, 375, 415, 416, 439, 440, 508}
)

#: The ids a new action may take: every action whose dispatch slot is a stub and which stage one
#: does not handle, less the six that maps in the Edain corpus use (69, 130, 148, 365, 497, 553).
#: 227, 343 and 382 have no stock template at all; the rest have one WorldBuilder offers and
#: the engine never runs. 480 is unfilled in the editor but dispatches to a live body, so it is
#: not here.
ACTION_POOL = frozenset(
    {89, 95, 131, 143, 220, 227, 248, 254, 258, 259, 260, 263, 264, 283, 284, 289, 324, 343}
    | {362, 364, 382, 430, 495, 539, 540, 541, 542, 543}
)

#: Which patch in this repository owns which id. `ScriptActionSpec` refuses an id claimed by a
#: different patch, so two patches cannot quietly pick the same one. A patch outside this
#: repository should still take an unclaimed id: the stub check at apply time catches a collision
#: in one build, but not two builds that give one id different meanings.
ACTION_CLAIMS: Mapping[int, str] = {
    227: "castle-prefab",
    343: "castle-prefab",
    540: "map-transition",
    543: "call-in-reinforcements",
}

HOST_SECTION = ".sahost"
WORLDBUILDER_HOST_SECTION = ".sahostw"
#: How many action patches one build can carry. Each takes one slot, however many actions it adds.
HOST_SLOTS = 32
#: `nop dword [eax+eax*1+0]`, the five-byte filler a slot holds until a patch claims it.
HOST_FILLER = bytes.fromhex("0f1f440000")

#: The template record and its fields (`docs/worldbuilder-script-templates.md` §1). `game.dat` and
#: Worldbuilder.exe lay it out alike.
RECORD_BASE = 0x20
RECORD_SIZE = 0x80
FIELD_FLAGS = 0x00
FIELD_UI_NAME = 0x04
FIELD_NAME = 0x0C
FIELD_FRAGMENT_COUNT = 0x14
FIELD_FRAGMENTS = 0x18
FIELD_PARAMETER_COUNT = 0x48
FIELD_PARAMETERS = 0x4C
#: The help text, an AsciiString. The record constructor (`0x007B44F7`) zeroes 12 parameter slots
#: before it, so a 13th parameter would overwrite this pointer.
FIELD_HELP_TEXT = 0x7C
MAX_FRAGMENTS = (FIELD_PARAMETER_COUNT - FIELD_FRAGMENTS) // 4
MAX_PARAMETERS = (FIELD_HELP_TEXT - FIELD_PARAMETERS) // 4

_CODE = 0x60000020  # code, execute, read
_NAME = re.compile(r"[A-Z][A-Z0-9_]*\Z")


@dataclass(frozen=True, slots=True)
class Binary:
    """Where one binary's action-template initializer ends, and how a string is set there."""

    host_section: str
    #: The initializer's final `call setter`, which the host takes over.
    hook: int
    setter: int
    #: The bytes that must surround the hook for the host to be valid: the initializer's entry
    #: and the epilogue after the call.
    anchors: Mapping[int, bytes]
    #: Bytes the host runs, after replaying the call, to put the table owner in `esi`.
    load_owner: bytes


GAME = Binary(
    host_section=HOST_SECTION,
    hook=SCRIPT_ACTION_TEMPLATE_LAST_SET,
    setter=SCRIPT_TEMPLATE_STRING_SET,
    anchors={
        SCRIPT_ACTION_TEMPLATE_INIT: bytes.fromhex("535556578bf1"),  # ...; mov esi, ecx
        SCRIPT_ACTION_TEMPLATE_LAST_SET + 5: bytes.fromhex("5f5e5d5bc3"),
    },
    load_owner=b"",  # the optimised initializer keeps the owner in esi throughout
)
WORLDBUILDER = Binary(
    host_section=WORLDBUILDER_HOST_SECTION,
    hook=WORLDBUILDER_SCRIPT_ACTION_TEMPLATE_LAST_SET,
    setter=WORLDBUILDER_ASCIISTRING_SET,
    anchors={
        WORLDBUILDER_SCRIPT_ACTION_TEMPLATES_INIT: bytes.fromhex("558bec83ec08894df8"),
        WORLDBUILDER_SCRIPT_ACTION_TEMPLATE_LAST_SET + 5: bytes.fromhex("8be55dc3"),
    },
    load_owner=bytes.fromhex("8b75f8"),  # mov esi, [ebp-8]: the debug frame's `this`
)

#: The stock bytes the host needs in each binary - its anchors and the call it takes over - so a
#: stand-in image can plant them.
GAME_HOST_STOCK: Mapping[int, bytes] = {
    **GAME.anchors,
    GAME.hook: call_rel32(GAME.hook, GAME.setter),
    SCRIPT_ACTION_EPILOGUE: bytes.fromhex("8b4df4"),
}
WORLDBUILDER_HOST_STOCK: Mapping[int, bytes] = {
    **WORLDBUILDER.anchors,
    WORLDBUILDER.hook: call_rel32(WORLDBUILDER.hook, WORLDBUILDER.setter),
}

#: A parameter as a spec declares it: the type the template records, or a tuple whose first entry
#: is that type and whose others are tags the guard also accepts in a map.
Parameter = int | tuple[int, ...]


@dataclass(frozen=True, slots=True)
class ScriptActionSpec:
    """One script action a patch adds.

    `parameters` are `sage_map`'s `ScriptArgumentType` numbers, which are the engine's. An entry may
    be a tuple to accept more than one tag at run time - `(10, 2)` declares a TEXT_STRING and also
    lets through the SCRIPT_NAME tag some external editors store for a string - while the template
    records only the first.

    `sentence` is the fragments WorldBuilder interleaves with the arguments: fragment 0, argument
    0, fragment 1, and so on. `ui_name` is the menu path, `/`-separated, ending with the label.

    `flags` is the record's map-kind mask: 1 offers it in ordinary maps, 2 in Living World script
    maps. `None` leaves what the record already holds - 1, which the record constructor
    (`0x007B44F7`) writes and every ordinary stock action keeps; set it only to mean otherwise.
    """

    action_id: int
    name: str
    ui_name: str
    sentence: tuple[str, ...]
    parameters: tuple[Parameter, ...]
    #: The label, in the patch's own code, of the body to run.
    body: str
    flags: int | None = None
    #: Whether to generate the parameter guard in front of `body`. A body that validates its own
    #: arguments - accepting a count or tag the guard would not - turns it off.
    guard: bool = True
    #: The patch that owns the id, checked against `ACTION_CLAIMS`.
    owner: str = ""

    def __post_init__(self) -> None:
        if self.action_id in STAGE_ONE_ACTION_IDS:
            raise ValueError(f"action {self.action_id} is handled before dispatch; it cannot run")
        if self.action_id not in ACTION_POOL:
            raise ValueError(f"action {self.action_id} is not a free id; take one from ACTION_POOL")
        claimant = ACTION_CLAIMS.get(self.action_id)
        if claimant is not None and claimant != self.owner:
            raise ValueError(f"action {self.action_id} belongs to {claimant}")
        if not _NAME.match(self.name):
            raise ValueError(f"{self.name!r}: an internal name is upper case, digits and _")
        if not self.ui_name or not self.sentence:
            raise ValueError(f"{self.name}: needs a menu path and at least one fragment")
        if len(self.parameters) > MAX_PARAMETERS:
            raise ValueError(f"{self.name}: at most {MAX_PARAMETERS} parameters")
        if not len(self.parameters) <= len(self.sentence) <= MAX_FRAGMENTS:
            raise ValueError(
                f"{self.name}: one fragment per parameter, at most one more, and at most "
                f"{MAX_FRAGMENTS} in all"
            )
        for text in (self.name, self.ui_name, *self.sentence):
            text.encode("ascii")
        for kinds in self.accepted:
            if not kinds or not all(0 <= kind < 0x80 for kind in kinds):
                raise ValueError(f"{self.name}: parameter types are 0-127")

    @property
    def accepted(self) -> tuple[tuple[int, ...], ...]:
        """Per parameter, every tag the guard lets through, the template's own first."""
        return tuple((p,) if isinstance(p, int) else tuple(p) for p in self.parameters)

    @property
    def template_parameters(self) -> tuple[int, ...]:
        """The parameter types the template records."""
        return tuple(kinds[0] for kinds in self.accepted)

    def catalogue_row(self) -> dict[str, object]:
        """The action as a row of `sage_worldbuilder/script_templates.json`."""
        return {
            "kind": "action",
            "id": self.action_id,
            "internal_name": self.name,
            "ui_name": self.ui_name,
            "flags": self.flags or 0,
            "ui_strings": list(self.sentence),
            "parameters": list(self.template_parameters),
        }


def catalogue_rows(specs: Iterable[ScriptActionSpec]) -> tuple[dict[str, object], ...]:
    """`specs` as `Patch.script_templates` reports them."""
    return tuple(spec.catalogue_row() for spec in specs)


def guard_label(spec: ScriptActionSpec) -> str:
    return f"sa_guard_{spec.action_id}"


def registrar_label() -> str:
    return "sa_register"


def _record(action_id: int) -> int:
    return RECORD_BASE + action_id * RECORD_SIZE


def _slot_va(action_id: int) -> int:
    return SCRIPT_ACTION_JUMP_TABLE + action_id * 4


def _strings(specs: Sequence[ScriptActionSpec]) -> tuple[bytes, list[dict[int, int]]]:
    blob = bytearray()
    records: list[dict[int, int]] = []
    for spec in specs:
        fields = {FIELD_NAME: spec.name, FIELD_UI_NAME: spec.ui_name}
        fields.update({FIELD_FRAGMENTS + i * 4: text for i, text in enumerate(spec.sentence)})
        record: dict[int, int] = {}
        for off, text in fields.items():
            record[off] = len(blob)
            blob.extend(text.encode("ascii") + b"\0")
        records.append(record)
    return bytes(blob), records


def _emit_registrar(
    a: Asm, specs: Sequence[ScriptActionSpec], setter: int
) -> list[tuple[int, int]]:
    """A routine that writes `specs` into the table whose owner is in `esi`, preserving every
    register. Returns the string fixups: where each `push` immediate sits, and its string's offset
    in the blob `_strings` lays out."""
    fixups: list[tuple[int, int]] = []
    _, records = _strings(specs)
    a.label(registrar_label())
    a.emit(0x60)  # pushad: each setter call is free to clobber, and the host needs esi back
    for spec, strings in zip(specs, records, strict=True):
        record = _record(spec.action_id)
        values = {
            FIELD_FRAGMENT_COUNT: len(spec.sentence),
            FIELD_PARAMETER_COUNT: len(spec.parameters),
        }
        if spec.flags is not None:
            values[FIELD_FLAGS] = spec.flags
        values.update(
            {FIELD_PARAMETERS + i * 4: kind for i, kind in enumerate(spec.template_parameters)}
        )
        for off, value in values.items():
            a.emit(b"\xc7\x86", u32(record + off), u32(value))  # mov dword [esi+off], value
        for off, relative in strings.items():
            a.emit(0x68)  # push <string>
            fixups.append((len(a.buf), relative))
            a.emit(u32(0), b"\x8d\x8e", u32(record + off))  # lea ecx, [esi+field]
            a.call_absolute(setter)  # thiscall, ret 4
    a.emit(0x61, 0xC3)  # popad; ret
    return fixups


def _emit_guard(a: Asm, spec: ScriptActionSpec) -> None:
    a.label(guard_label(spec))
    a.emit(0x83, 0x7E, SCRIPT_ACTION_PARAM_COUNT, len(spec.parameters))  # cmp [esi+8], n
    a.jcc(JNE, "sa_reject")
    for i, kinds in enumerate(spec.accepted):
        a.emit(0x8B, 0x46, SCRIPT_ACTION_PARAM_ARRAY + i * 4)  # mov eax, [esi+0xc+i*4]
        a.emit(0x85, 0xC0)  # test eax, eax
        a.jcc(JE, "sa_reject")
        accepted = f"sa_ok_{spec.action_id}_{i}"
        for kind in kinds[:-1]:
            a.emit(0x83, 0x78, SCRIPT_PARAMETER_TYPE, kind)  # cmp dword [eax+type], kind
            a.jcc(JE, accepted)
        a.emit(0x83, 0x78, SCRIPT_PARAMETER_TYPE, kinds[-1])
        a.jcc(JNE, "sa_reject")
        a.label(accepted)
    a.jmp(spec.body)


def _check_specs(specs: Sequence[ScriptActionSpec]) -> None:
    if not specs:
        raise ValueError("no actions to add")
    ids = [spec.action_id for spec in specs]
    names = [spec.name for spec in specs]
    if len(set(ids)) != len(ids) or len(set(names)) != len(names):
        raise ValueError("two actions share an id or a name")


def build_registrar(base_va: int, specs: Sequence[ScriptActionSpec], setter: int) -> Asm:
    """The registrar alone, for the editor: no bodies, nothing but the template writes."""
    _check_specs(specs)
    a = Asm(base_va)
    fixups = _emit_registrar(a, specs, setter)
    _finish_strings(a, specs, fixups)
    return a


def build_action_section(
    base_va: int,
    specs: Sequence[ScriptActionSpec],
    emit_bodies: Callable[[Asm], None],
) -> Asm:
    """An action patch's `game.dat` cave: the patch's own code first, so that state it keeps at a
    fixed offset from the section base stays there, then the guards, the registrar and the strings.
    Returns the laid-out `Asm`, whose labels are the patch's own and `guard_label`'s."""
    _check_specs(specs)
    a = Asm(base_va)
    emit_bodies(a)
    for spec in specs:
        if spec.guard:
            _emit_guard(a, spec)
    if any(spec.guard for spec in specs):
        a.label("sa_reject")
        a.jmp_absolute(SCRIPT_ACTION_EPILOGUE)
    fixups = _emit_registrar(a, specs, SCRIPT_TEMPLATE_STRING_SET)
    _finish_strings(a, specs, fixups)
    return a


def _finish_strings(
    a: Asm, specs: Sequence[ScriptActionSpec], fixups: Iterable[tuple[int, int]]
) -> None:
    blob, _ = _strings(specs)
    a.label("sa_strings")
    a.emit(blob)
    for at, off in fixups:
        struct.pack_into("<I", a.buf, at, a.label_va("sa_strings") + off)


def _entry(spec: ScriptActionSpec, a: Asm) -> int:
    return a.label_va(guard_label(spec) if spec.guard else spec.body)


def build_host(base_va: int, binary: Binary) -> bytes:
    """The shared registration host: replay the initializer's final string assignment, then call
    each claimed slot with the table owner in `esi`, then return as the assignment did."""
    a = Asm(base_va)
    a.emit(b"\xff\x74\x24\x04")  # push [esp+4]: forward the caller's literal
    a.call_absolute(binary.setter)  # replay the assignment the hook displaced, ecx untouched
    a.emit(0x9C, 0x60)  # pushfd; pushad
    a.emit(binary.load_owner)
    for _ in range(HOST_SLOTS):
        a.emit(HOST_FILLER)
    a.emit(0x61, 0x9D)  # popad; popfd
    a.emit(b"\xc2\x04\x00")  # ret 4: consume the forwarded argument as the setter would have
    return a.finish()


def host_slot_vas(base_va: int, binary: Binary) -> tuple[int, ...]:
    first = base_va + 4 + 5 + 2 + len(binary.load_owner)
    return tuple(first + i * len(HOST_FILLER) for i in range(HOST_SLOTS))


def _read(data: bytes | bytearray, va: int, size: int) -> bytes:
    off = file_offset(data, va)
    return bytes(data[off : off + size])


def _host_problems(data: bytes | bytearray, binary: Binary) -> tuple[list[str], int | None]:
    """What is wrong with the host this image carries, and its base; `([], None)` when it carries
    none and the hook site is still stock."""
    stock_call = call_rel32(binary.hook, binary.setter)
    problems = [
        f"{va:#010x}: unexpected build"
        for va, b in binary.anchors.items()
        if _read(data, va, len(b)) != b
    ]
    located = find_section(data, binary.host_section)
    if located is None:
        if _read(data, binary.hook, 5) != stock_call:
            problems.append(f"{binary.hook:#010x}: the template hook is taken by another patch")
        return problems, None
    base, off, size = located
    expected = build_host(base, binary)
    got = bytearray(data[off : off + min(size, len(expected))])
    for slot in host_slot_vas(base, binary):
        at = slot - base
        if got[at] == 0xE8:
            got[at : at + 5] = HOST_FILLER  # a claimed slot; its target is its owner's business
    if bytes(got) != expected:
        problems.append(f"{binary.host_section}: unexpected host body")
    if _read(data, binary.hook, 5) != call_rel32(binary.hook, base):
        problems.append(f"{binary.hook:#010x}: does not call the {binary.host_section} host")
    return problems, base


def _ensure_host(data: bytearray, binary: Binary, note: str) -> int:
    problems, base = _host_problems(data, binary)
    if problems:
        raise ValueError(f"{note}: " + "; ".join(problems))
    if base is not None:
        return base
    base = allocate_section(data, binary.host_section, lambda va: build_host(va, binary), _CODE)
    apply_byte_patch(
        data,
        file_offset(data, binary.hook),
        call_rel32(binary.hook, binary.setter),
        call_rel32(binary.hook, base),
        f"{note}: script action template host",
    )
    return base


def _free_slot(data: bytes | bytearray, host_base: int, binary: Binary, note: str) -> int:
    for slot in host_slot_vas(host_base, binary):
        if _read(data, slot, 5) == HOST_FILLER:
            return slot
    raise ValueError(f"{note}: all {HOST_SLOTS} script action host slots are taken")


def _claimed_slot(
    data: bytes | bytearray, host_base: int, binary: Binary, registrar: int
) -> int | None:
    for slot in host_slot_vas(host_base, binary):
        if _read(data, slot, 5) == call_rel32(slot, registrar):
            return slot
    return None


def _precheck(data: bytes | bytearray, binary: Binary, note: str) -> None:
    """Everything `_ensure_host` and `_free_slot` would refuse, checked before anything is
    written, so a failing patch leaves the image as it found it."""
    problems, base = _host_problems(data, binary)
    if problems:
        raise ValueError(f"{note}: " + "; ".join(problems))
    if base is not None:
        _free_slot(data, base, binary, note)


def install_actions(
    data: bytearray,
    *,
    section_name: str,
    specs: Sequence[ScriptActionSpec],
    emit_bodies: Callable[[Asm], None],
    characteristics: int = _CODE,
    note: str = "",
    anchors: Mapping[int, bytes] | None = None,
) -> Asm:
    """Add `specs` to `game.dat`: their templates, their guards and bodies in a new cave named
    `section_name`, and their dispatch. Every check runs before the first write. Returns the cave
    as laid out, so the caller can point its other hooks at its own labels."""
    note = note or section_name
    _check_specs(specs)
    if find_section(data, section_name) is not None:
        raise ValueError(f"{note}: the file already carries a {section_name} section")
    sites = {**(anchors or {}), SCRIPT_ACTION_EPILOGUE: bytes.fromhex("8b4df4")}
    sites.update({_slot_va(spec.action_id): u32(SCRIPT_ACTION_EPILOGUE) for spec in specs})
    for va, expected in sites.items():
        got = _read(data, va, len(expected))
        if got != expected:
            raise ValueError(
                f"{note}: {va:#010x}: expected {expected.hex()} got {got.hex()} - build or patch "
                "conflict"
            )
    _precheck(data, GAME, note)

    host = _ensure_host(data, GAME, note)
    base = allocate_section(
        data,
        section_name,
        lambda va: build_action_section(va, specs, emit_bodies).finish(),
        characteristics,
    )
    a = build_action_section(base, specs, emit_bodies)
    for spec in specs:
        apply_byte_patch(
            data,
            file_offset(data, _slot_va(spec.action_id)),
            u32(SCRIPT_ACTION_EPILOGUE),
            u32(_entry(spec, a)),
            f"{note}: script action {spec.action_id} {spec.name}",
        )
    slot = _free_slot(data, host, GAME, note)
    apply_byte_patch(
        data,
        file_offset(data, slot),
        HOST_FILLER,
        call_rel32(slot, a.label_va(registrar_label())),
        f"{note}: register {', '.join(spec.name for spec in specs)}",
    )
    return a


def verify_actions(
    data: bytes | bytearray,
    *,
    section_name: str,
    specs: Sequence[ScriptActionSpec],
    emit_bodies: Callable[[Asm], None],
) -> tuple[list[str], Asm | None]:
    """The problems with an `install_actions` result, and the cave as laid out (None when it is
    absent)."""
    located = find_section(data, section_name)
    if located is None:
        return [f"no {section_name} section"], None
    base, off, size = located
    a = build_action_section(base, specs, emit_bodies)
    code = a.finish()
    problems: list[str] = []
    if size < len(code) or bytes(data[off : off + len(code)]) != code:
        problems.append(f"unexpected {section_name} body")
    for spec in specs:
        slot = struct.unpack("<I", _read(data, _slot_va(spec.action_id), 4))[0]
        if slot != _entry(spec, a):
            problems.append(f"action {spec.action_id} dispatches to {slot:#010x}")
    host_problems, host = _host_problems(data, GAME)
    problems.extend(host_problems)
    if host is None:
        problems.append(f"no {HOST_SECTION} host")
    elif _claimed_slot(data, host, GAME, a.label_va(registrar_label())) is None:
        problems.append(f"{section_name}: its templates are not registered by the host")
    return problems, a


def install_worldbuilder_templates(
    data: bytearray, *, section_name: str, specs: Sequence[ScriptActionSpec], note: str = ""
) -> int:
    """Add `specs`' templates to Worldbuilder.exe, so the editor offers them with their own name,
    sentence and parameter dialogs. Returns the registrar's cave base."""
    note = note or section_name
    _check_specs(specs)
    if find_section(data, section_name) is not None:
        raise ValueError(f"{note}: the file already carries a {section_name} section")
    _precheck(data, WORLDBUILDER, note)
    host = _ensure_host(data, WORLDBUILDER, note)
    base = allocate_section(
        data,
        section_name,
        lambda va: build_registrar(va, specs, WORLDBUILDER.setter).finish(),
        _CODE,
    )
    slot = _free_slot(data, host, WORLDBUILDER, note)
    apply_byte_patch(
        data,
        file_offset(data, slot),
        HOST_FILLER,
        call_rel32(slot, base),
        f"{note}: register {', '.join(spec.name for spec in specs)} in the editor",
    )
    return base


def verify_worldbuilder_templates(
    data: bytes | bytearray, *, section_name: str, specs: Sequence[ScriptActionSpec]
) -> list[str]:
    located = find_section(data, section_name)
    if located is None:
        return [f"no {section_name} section"]
    base, off, size = located
    code = build_registrar(base, specs, WORLDBUILDER.setter).finish()
    problems: list[str] = []
    if size < len(code) or bytes(data[off : off + len(code)]) != code:
        problems.append(f"unexpected {section_name} body")
    host_problems, host = _host_problems(data, WORLDBUILDER)
    problems.extend(host_problems)
    if host is None:
        problems.append(f"no {WORLDBUILDER_HOST_SECTION} host")
    elif _claimed_slot(data, host, WORLDBUILDER, base) is None:
        problems.append(f"{section_name}: its templates are not registered by the host")
    return problems


class ScriptActionPatch(Patch):
    """A `game.dat` patch whose whole job is to add script actions.

    Set `section_name` and `actions`, and implement `emit_bodies` to emit each action's `body`
    label. Pair it with a `ScriptActionWorldbuilderPatch` carrying the same `actions`, so the
    editor offers what the engine runs.
    """

    section_name: str = ""
    actions: tuple[ScriptActionSpec, ...] = ()
    section_characteristics: int = _CODE

    def emit_bodies(self, a: Asm) -> None:
        raise NotImplementedError

    def script_templates(self) -> tuple[dict[str, object], ...]:
        return catalogue_rows(self.actions)

    def apply(self, data: bytearray) -> None:
        install_actions(
            data,
            section_name=self.section_name,
            specs=self.actions,
            emit_bodies=self.emit_bodies,
            characteristics=self.section_characteristics,
            note=self.name,
        )

    def verify(self, data: bytes | bytearray) -> list[str]:
        problems, _ = verify_actions(
            data, section_name=self.section_name, specs=self.actions, emit_bodies=self.emit_bodies
        )
        return problems


class ScriptActionWorldbuilderPatch(Patch):
    """The Worldbuilder.exe twin of a `ScriptActionPatch`: the same `actions`, templates only."""

    section_name: str = ""
    actions: tuple[ScriptActionSpec, ...] = ()

    def script_templates(self) -> tuple[dict[str, object], ...]:
        return catalogue_rows(self.actions)

    def apply(self, data: bytearray) -> None:
        install_worldbuilder_templates(
            data, section_name=self.section_name, specs=self.actions, note=self.name
        )

    def verify(self, data: bytes | bytearray) -> list[str]:
        return verify_worldbuilder_templates(
            data, section_name=self.section_name, specs=self.actions
        )
