"""What an ObjectCreationList summons, as the player meets it.

`summon_tree` follows an OCL's `CreateObject` blocks into a tree of `SummonNode`s. Each created
object gets a role:

- an **egg** is a placeholder that is not selectable, removes itself (a `LifetimeUpdate` or
  `DeletionUpdate`) and hatches a payload: a death OCL (`CreateObjectDie`, `SlowDeathBehavior`),
  an `ObjectCreationUpgrade.ThingToSpawn` or a `SpawnBehavior`'s slaves. An unnamed spawner that
  stays (an invisible structure whose `SpawnBehavior` makes the summon) is an egg too. Its
  children are what it hatches;
- an **effect** is an object that is neither selectable nor named: a ping, an aura holder, a
  storm. It carries the ability's mechanics, not a summon. Its `targets` are the objects its
  weapons name in a nugget's `SpecialObjectFilter` (`+AmrothKnappenlager`): what it acts on;
- a **horde** carries its `InitialPayload` members;
- a **unit** is anything else the player gets.

A `CreateObject` that names several objects creates one of them, picked at random, per `Count`:
a **choice** node whose children are the candidates.

`summoned_units` flattens a tree to what the player ends up with: eggs opened, effects dropped,
counts multiplied through every egg, identical summons merged.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace

from sage_ini.model.behaviors import (
    CreateObjectDieBehavior,
    DeletionUpdate,
    FireWeaponUpdate,
    FireWeaponWhenDeadBehavior,
    HordeContain,
    LifetimeUpdate,
    ObjectCreationUpgrade,
    SlowDeathBehavior,
    SpawnBehavior,
)
from sage_utils.views.base import all_modules, safe, upgrade_names

__all__ = [
    "ROLE_CHOICE",
    "ROLE_EFFECT",
    "ROLE_EGG",
    "ROLE_HORDE",
    "ROLE_MISSING",
    "ROLE_UNIT",
    "SummonNode",
    "SummonedUnit",
    "summon_tree",
    "summoned_units",
]

ROLE_UNIT = "unit"
ROLE_HORDE = "horde"
ROLE_EGG = "egg"
ROLE_EFFECT = "effect"
ROLE_CHOICE = "choice"
ROLE_MISSING = "missing"

# Eggs can hatch eggs; a chain deeper than this is a cycle the per-path guard missed.
_MAX_DEPTH = 8


@dataclass(frozen=True, slots=True)
class SummonNode:
    """One created object (or, for a choice, one random pick among `children`).

    `count` is per creation of the parent, not multiplied out. `source` names the INI that
    creates it (`OCL <name>`, or `<egg> <module>`). `requires` / `forbids` are the upgrades the
    creation needs or must not have: a `CreateObject`'s `RequiredUpgrades` / `ForbiddenUpgrades`,
    or the hatching module's `TriggeredBy`. `members` are a horde's `(object, count)` payload.
    `lifetime` is in seconds: the object's own `LifetimeUpdate`, else its members'. `targets`
    are the objects an effect's weapons name in their filters."""

    name: str
    count: int
    role: str
    source: str
    requires: tuple[str, ...] = ()
    forbids: tuple[str, ...] = ()
    members: tuple[tuple[str, int], ...] = ()
    lifetime: float | None = None
    children: tuple["SummonNode", ...] = ()
    targets: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SummonedUnit:
    """A unit or horde the player ends up with. `names` holds one object, or several when one is
    picked at random per `count`. `count` is multiplied through every egg on the way, and
    `requires` / `forbids` gather every condition along it."""

    names: tuple[str, ...]
    count: int
    role: str
    members: tuple[tuple[str, int], ...] = ()
    lifetime: float | None = None
    requires: tuple[str, ...] = ()
    forbids: tuple[str, ...] = ()


def _kinds(obj) -> set[str]:
    return {getattr(k, "name", str(k)) for k in safe(lambda: obj.KindOf, []) or []}


def _is_named(obj) -> bool:
    return bool(safe(lambda: obj.DisplayName))


def _object_name(entry) -> str:
    return getattr(entry, "name", None) or str(entry).split()[0]


def _lifetime(obj) -> float | None:
    for module in all_modules(obj):
        if isinstance(module, LifetimeUpdate):
            value = safe(lambda m=module: m.MaxLifetime) or safe(lambda m=module: m.MinLifetime)
            seconds = safe(lambda v=value: float(v) / 1000)
            if seconds:
                return seconds
    return None


def _members(obj) -> tuple[tuple[str, int], ...]:
    for module in all_modules(obj):
        if isinstance(module, HordeContain):
            payload = safe(lambda m=module: m.InitialPayload, []) or []
            return tuple(
                (_object_name(entry[0]), int(safe(lambda e=entry: e[1], 1) or 1))
                for entry in payload
            )
    return ()


@dataclass(frozen=True, slots=True)
class _Hatch:
    """One way an egg creates its payload: an OCL, or a single object `count` times."""

    source: str
    ocl: object = None
    names: tuple[str, ...] = ()
    count: int = 1
    requires: tuple[str, ...] = ()


def _module_label(obj, module) -> str:
    return f"{obj.name} {module.name}"


def _hatches(obj) -> list[_Hatch]:
    hatches: list[_Hatch] = []
    for module in all_modules(obj):
        label = _module_label(obj, module)
        if isinstance(module, CreateObjectDieBehavior):
            ocl = safe(lambda m=module: m.CreationList)
            if ocl is not None:
                hatches.append(_Hatch(label, ocl=ocl))
        elif isinstance(module, SlowDeathBehavior):
            grouped = safe(lambda m=module: m.OCL, {}) or {}
            for bucket in grouped.values():
                hatches.extend(_Hatch(label, ocl=ocl) for ocl in bucket if ocl is not None)
        elif isinstance(module, ObjectCreationUpgrade):
            thing = module._fields.get("ThingToSpawn")
            if thing is not None:
                token = thing[-1] if isinstance(thing, list) else thing
                hatches.append(
                    _Hatch(
                        label,
                        names=(_object_name(token),),
                        requires=tuple(upgrade_names(module._fields.get("TriggeredBy"))),
                    )
                )
        elif isinstance(module, SpawnBehavior):
            templates = safe(lambda m=module: m.SpawnTemplateName, []) or []
            names = tuple(_object_name(entry) for entry in templates)
            if names:
                hatches.append(
                    _Hatch(
                        label,
                        names=names,
                        count=int(safe(lambda m=module: m.SpawnNumber) or 1),
                        requires=tuple(upgrade_names(module._fields.get("TriggeredBy"))),
                    )
                )
    return hatches


def _effect_weapons(obj) -> list:
    """The weapons an effect object fires: on a timer (`FireWeaponUpdate`) or as it dies
    (`FireWeaponWhenDead`, a `SlowDeathBehavior` phase weapon)."""
    weapons = []
    for module in all_modules(obj):
        if isinstance(module, FireWeaponUpdate):
            weapons.append(safe(lambda m=module: m.Weapon))
        elif isinstance(module, FireWeaponWhenDeadBehavior):
            weapons.append(safe(lambda m=module: m.DeathWeapon))
        elif isinstance(module, SlowDeathBehavior):
            grouped = safe(lambda m=module: m.Weapon, {}) or {}
            for bucket in grouped.values():
                weapons.extend(bucket if isinstance(bucket, list) else [bucket])
    return [w for w in weapons if w is not None]


def _targets(game, obj) -> tuple[str, ...]:
    """The objects `obj`'s weapons name with `+Object` in a nugget's `SpecialObjectFilter`,
    in first-seen order. KindOf flags and `NONE` filters (whose entries are exclusions) are
    left out."""
    names: list[str] = []
    for weapon in _effect_weapons(obj):
        for nugget in safe(lambda w=weapon: w.Nuggets, []) or []:
            object_filter = safe(lambda n=nugget: n.SpecialObjectFilter)
            if object_filter is None:
                continue
            if getattr(getattr(object_filter, "descriptor", None), "name", None) == "NONE":
                continue
            for member in getattr(object_filter, "inclusion", ()) or ():
                name = getattr(member, "name", None) or str(member)
                if name in game.objects:
                    names.append(name)
    return tuple(dict.fromkeys(names))


def _is_egg(obj) -> bool:
    """Not selectable and hatching something, and either gone by itself or an unnamed spawner:
    a placeholder, not a unit that merely drops debris or spawns guards."""
    if "SELECTABLE" in _kinds(obj):
        return False
    modules = list(all_modules(obj))
    vanishes = any(isinstance(m, LifetimeUpdate | DeletionUpdate) for m in modules)
    spawner = not _is_named(obj) and any(isinstance(m, SpawnBehavior) for m in modules)
    return (vanishes or spawner) and bool(_hatches(obj))


def _node(game, name: str, count: int, source: str, path: frozenset[str], **conditions):
    obj = game.objects.get(name)
    if obj is None:
        return SummonNode(name, count, ROLE_MISSING, source, **conditions)
    if _is_egg(obj):
        children: list[SummonNode] = []
        if name not in path and len(path) < _MAX_DEPTH:
            for hatch in _hatches(obj):
                children.extend(_hatch_nodes(game, hatch, path | {name}))
        return SummonNode(
            name,
            count,
            ROLE_EGG,
            source,
            lifetime=_lifetime(obj),
            children=tuple(children),
            **conditions,
        )
    if "SELECTABLE" not in _kinds(obj) and not _is_named(obj):
        return SummonNode(
            name,
            count,
            ROLE_EFFECT,
            source,
            lifetime=_lifetime(obj),
            targets=_targets(game, obj),
            **conditions,
        )
    members = _members(obj)
    lifetime = _lifetime(obj)
    if lifetime is None and members:
        found = [t for m, _n in members if (o := game.objects.get(m)) and (t := _lifetime(o))]
        lifetime = min(found) if found else None
    role = ROLE_HORDE if any(isinstance(m, HordeContain) for m in all_modules(obj)) else ROLE_UNIT
    return SummonNode(name, count, role, source, members=members, lifetime=lifetime, **conditions)


def _created(game, names, count, source, path, **conditions) -> SummonNode:
    if len(names) == 1:
        return _node(game, names[0], count, source, path, **conditions)
    picks = tuple(_node(game, name, 1, source, path) for name in names)
    return SummonNode("", count, ROLE_CHOICE, source, children=picks, **conditions)


def _ocl_nodes(game, ocl, path: frozenset[str], requires=()) -> list[SummonNode]:
    nodes = []
    source = f"OCL {ocl.name}"
    for create in safe(lambda: ocl.CreateObject, []) or []:
        names = tuple(_object_name(e) for e in safe(lambda c=create: c.ObjectNames, []) or [])
        if not names:
            continue
        count = int(safe(lambda c=create: c.Count) or 1)
        needs = (*requires, *upgrade_names(create._fields.get("RequiredUpgrades")))
        forbids = tuple(upgrade_names(create._fields.get("ForbiddenUpgrades")))
        nodes.append(
            _created(game, names, count, source, path, requires=tuple(needs), forbids=forbids)
        )
    return nodes


def _hatch_nodes(game, hatch: _Hatch, path: frozenset[str]) -> list[SummonNode]:
    if hatch.ocl is not None:
        return [
            replace(n, source=f"{hatch.source} -> {n.source}")
            for n in _ocl_nodes(game, hatch.ocl, path)
        ]
    return [_created(game, hatch.names, hatch.count, hatch.source, path, requires=hatch.requires)]


def summon_tree(game, ocl) -> list[SummonNode]:
    """What `ocl` (an `ObjectCreationList`, or None) creates, one node per `CreateObject`."""
    if ocl is None:
        return []
    return _ocl_nodes(game, ocl, frozenset())


def _flatten(
    nodes: Iterable[SummonNode], factor: int, requires: tuple[str, ...], forbids: tuple[str, ...]
) -> Iterable[SummonedUnit]:
    for node in nodes:
        needs = tuple(dict.fromkeys((*requires, *node.requires)))
        bans = tuple(dict.fromkeys((*forbids, *node.forbids)))
        total = factor * node.count
        if node.role == ROLE_EGG:
            yield from _flatten(node.children, total, needs, bans)
        elif node.role == ROLE_CHOICE:
            picks = [c for c in node.children if c.role in (ROLE_UNIT, ROLE_HORDE, ROLE_MISSING)]
            if picks:
                yield SummonedUnit(
                    tuple(c.name for c in picks),
                    total,
                    picks[0].role,
                    lifetime=picks[0].lifetime,
                    requires=needs,
                    forbids=bans,
                )
            for egg in (c for c in node.children if c.role == ROLE_EGG):
                yield from _flatten(egg.children, total, needs, bans)
        elif node.role != ROLE_EFFECT:
            yield SummonedUnit(
                (node.name,), total, node.role, node.members, node.lifetime, needs, bans
            )


def summoned_units(nodes: Iterable[SummonNode]) -> list[SummonedUnit]:
    """The units and hordes a summon tree leaves the player with, in first-seen order. Two
    entries for the same objects under the same conditions are merged, their counts added."""
    merged: dict[tuple, SummonedUnit] = {}
    for unit in _flatten(nodes, 1, (), ()):
        key = (unit.names, unit.requires, unit.forbids)
        known = merged.get(key)
        merged[key] = unit if known is None else replace(known, count=known.count + unit.count)
    return list(merged.values())
