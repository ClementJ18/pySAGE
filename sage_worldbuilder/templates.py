"""The script action and condition templates: what "New action" and "New condition" offer.

`script_templates.json` is extracted from WorldBuilder by `tools/extract_script_templates.py`.
Each template gives the id and internal name a map stores, the menu path, the sentence
fragments shown around the parameters, and each parameter's type. The table is kept as
WorldBuilder builds it: a slot its own source declared but never filled is `None`.

A patched `game.dat` can add templates, or replace a stock one at the same id
(`sage_patch.patches.utils.script_actions`). `use_patches` lays the templates a set of patches
reports over the stock ones, so the catalogue describes the game the map is written for; every
lookup here reads the combined table.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from importlib.resources import files

from sage_map.assets.player_scripts import ScriptArgumentType
from sage_patch.patcher import Patch

__all__ = [
    "LIVING_WORLD_ONLY",
    "ParameterType",
    "ScriptTemplate",
    "TemplateKind",
    "named_values",
    "offered_templates",
    "parameter_values",
    "script_templates",
    "template",
    "template_named",
    "use_patches",
    "use_templates",
]

# A template's `flags` say which maps offer it: bit 0 ordinary maps, bit 1 Living World script
# maps. `EditAction::OnInitDialog` and its condition twin walk all 600 records and keep the ones
# whose flags meet a mask the dialog is given (`0x004EC95B`), so the tree a mapper sees is not the
# whole catalogue. The six templates the builders write `2` for are the Living World ones - the
# `_Army`, `_Region` and `_Player` folders - and they are what an ordinary map leaves out.
LIVING_WORLD_ONLY = 2

# A parameter type `sage_map` names, or the bare number for one it does not (the Living World
# reference types WorldBuilder itself cannot display), or `None` for a slot never filled.
ParameterType = ScriptArgumentType | int | None


class TemplateKind(StrEnum):
    ACTION = "action"
    CONDITION = "condition"


@dataclass(frozen=True)
class ScriptTemplate:
    kind: TemplateKind
    id: int
    internal_name: str
    ui_name: str
    flags: int
    ui_strings: tuple[str | None, ...]
    parameters: tuple[ParameterType, ...]

    @property
    def path(self) -> tuple[str, ...]:
        """The menu path, folder by folder, ending with the template's own label."""
        return tuple(part.strip() for part in self.ui_name.split("/"))

    def sentence(self, arguments: Sequence[str]) -> str:
        """The template read as a sentence: each fragment followed by the matching argument's
        text, as WorldBuilder lists a script's conditions and actions."""
        pieces: list[str] = []
        for index, fragment in enumerate(self.ui_strings):
            pieces.append(fragment or "")
            if index < len(self.parameters) and index < len(arguments):
                pieces.append(arguments[index])
        return "".join(pieces)


def _parameter_type(value: int | None) -> ParameterType:
    if value is None:
        return None
    try:
        return ScriptArgumentType(value)
    except ValueError:
        return value


@cache
def _catalogue() -> dict:
    text = files("sage_worldbuilder").joinpath("script_templates.json").read_text(encoding="utf-8")
    return json.loads(text)


@cache
def parameter_values(parameter_type: int) -> tuple[str, ...] | None:
    """The names of an enum parameter's values, in value order, as WorldBuilder prints them
    (Comparison: `Less Than`, ...), or `None` for a type whose value is not a small enum."""
    names = _catalogue()["parameter_values"].get(str(int(parameter_type)))
    return tuple(names) if names is not None else None


@cache
def named_values(parameter_type: int) -> tuple[str, ...] | None:
    """The names WorldBuilder's parameter dialog offers for a type stored by name rather than by
    index (object panel flags: `Enabled`, ...), or `None` when its own tables list none."""
    names = _catalogue()["named_values"].get(str(int(parameter_type)))
    return tuple(names) if names is not None else None


def _template(row: Mapping[str, object]) -> ScriptTemplate:
    parameters = row["parameters"]
    ui_strings = row["ui_strings"]
    assert isinstance(parameters, Sequence) and isinstance(ui_strings, Sequence)
    return ScriptTemplate(
        kind=TemplateKind(str(row["kind"])),
        id=int(row["id"]),  # type: ignore[call-overload]
        internal_name=str(row["internal_name"]),
        ui_name=str(row["ui_name"]),
        flags=int(row["flags"]),  # type: ignore[call-overload]
        ui_strings=tuple(ui_strings),
        parameters=tuple(_parameter_type(value) for value in parameters),
    )


# The templates the active patches add or replace, laid over the stock catalogue.
_patched: tuple[ScriptTemplate, ...] = ()


@cache
def script_templates() -> tuple[ScriptTemplate, ...]:
    """Every template: the stock catalogue with the active patches' templates over it, an added
    one in its id's place and a replacing one in the place of the stock template it replaces."""
    table = {(entry.kind, entry.id): entry for entry in map(_template, _catalogue()["templates"])}
    table.update({(entry.kind, entry.id): entry for entry in _patched})
    kinds = list(TemplateKind)
    return tuple(sorted(table.values(), key=lambda entry: (kinds.index(entry.kind), entry.id)))


def use_templates(rows: Iterable[Mapping[str, object]]) -> None:
    """Lay `rows` - in the shape of `script_templates.json` - over the stock catalogue, replacing
    whatever an earlier call laid. An empty `rows` restores the stock catalogue."""
    global _patched
    _patched = tuple(map(_template, rows))
    for cached in (script_templates, _by_id, _by_name):
        cached.cache_clear()


def use_patches(patches: Iterable[Patch]) -> None:
    """Lay the templates `patches` add over the stock catalogue (`Patch.script_templates`)."""
    use_templates(row for patch in patches for row in patch.script_templates())


def offered_templates(kind: TemplateKind, living_world: bool = False) -> tuple[ScriptTemplate, ...]:
    """The templates of `kind` the New action / New condition tree offers a map, in table order.

    A Living World script map is offered them all; an ordinary one is not offered the Living World
    templates (`LIVING_WORLD_ONLY`), whose `_Army`, `_Region` and `_Player` folders mean nothing to
    it. The other direction - whether a Living World map is offered only its own and the core
    scripting set, which is what a mask of 2 would give - rests on the flags the record builders
    never write, so nothing is hidden on it."""
    return tuple(
        entry
        for entry in script_templates()
        if entry.kind is kind and (living_world or entry.flags != LIVING_WORLD_ONLY)
    )


@cache
def _by_id() -> dict[tuple[TemplateKind, int], ScriptTemplate]:
    return {(entry.kind, entry.id): entry for entry in script_templates()}


@cache
def _by_name() -> dict[tuple[TemplateKind, str], ScriptTemplate]:
    # Actions 552 and 553 share `MAP_REVEAL_IN_TRIGGER` (553's sentence says "shrouded"); the
    # lowest id keeps the name, and it is the one maps store.
    by_name: dict[tuple[TemplateKind, str], ScriptTemplate] = {}
    for entry in script_templates():
        by_name.setdefault((entry.kind, entry.internal_name), entry)
    return by_name


def template(kind: TemplateKind, content_type: int) -> ScriptTemplate | None:
    """The template a map's `content_type` selects."""
    return _by_id().get((kind, content_type))


def template_named(kind: TemplateKind, internal_name: str) -> ScriptTemplate | None:
    return _by_name().get((kind, internal_name))
