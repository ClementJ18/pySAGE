"""Special-power and modifier views: which module drives a power, what it does (fired
weapon, summon tree, attribute modifier, or condition flags it switches on),
its cooldown, and the mounted-form toggle."""

from sage_ini.model.behaviors import (
    ActivateModuleSpecialPower,
    HeroModeSpecialAbilityUpdate,
    OCLSpecialPower,
    SpecialPowerModule,
    ToggleMountedSpecialAbilityUpdate,
    WeaponFireSpecialAbilityUpdate,
)
from sage_ini.model.game import Game
from sage_ini.model.state import MOUNTED_CONDITION, modifier_entries
from sage_utils.views.base import all_modules, safe
from sage_utils.views.summons import summon_tree
from sage_utils.views.weapons import weapon_nuggets

# The weapon-set flag (and model condition) a HeroModeSpecialAbilityUpdate sets while active.
HERO_MODE_CONDITION = "WEAPONSET_HERO_MODE"


def _trigger_conditions(module) -> set[str]:
    """The model conditions a special ability's `TriggerModelCondition` sets, written as
    `ModelConditionState:FLAG [FLAG ...]` (e.g. hero mode switching to the sword set)."""
    raw = module._fields.get("TriggerModelCondition")
    if raw is None:
        return set()
    tokens = raw if isinstance(raw, list) else str(raw).split()
    flags = set()
    for token in tokens:
        flag = str(token).rsplit(":", 1)[-1].strip().upper()
        if flag:
            flags.add(flag)
    return flags


def _modifier_name(raw) -> str:
    """The ModifierList name in a raw `AttributeModifier`-style field."""
    return str(raw[-1] if isinstance(raw, list) else raw).split()[0]


def _area_buffs(game, obj, module) -> list[dict]:
    """The buffs an ActivateModuleSpecialPower hands out: each `TriggerSpecialPower` module
    tag resolved to the SpecialPowerModule on `obj` (own module first, then inherited)
    whose `AttributeModifier` it fires. Each entry is `{"modifier", "modifier_name",
    "range", "affects", "affects_self"}`; `modifier` is None when the list isn't loaded."""
    by_tag: dict[str, object] = {}
    for candidate in all_modules(obj):
        # A module's name is its header, `<Class> <ModuleTag>`; the tag is the last token.
        tokens = str(candidate.name).split()
        if tokens:
            by_tag.setdefault(tokens[-1], candidate)
    raw = module._fields.get("TriggerSpecialPower")
    entries = raw if isinstance(raw, list) else [raw] if raw is not None else []
    buffs = []
    for entry in entries:
        tokens = str(entry).split()
        target = by_tag.get(tokens[0]) if tokens else None
        if not isinstance(target, SpecialPowerModule):
            continue
        mod_raw = target._fields.get("AttributeModifier")
        if mod_raw is None:
            continue
        name = _modifier_name(mod_raw)
        affects = target._fields.get("AttributeModifierAffects")
        buffs.append(
            {
                "modifier": game.modifiers.get(name),
                "modifier_name": name,
                "range": safe(lambda t=target: t.AttributeModifierRange),
                "affects": " ".join(affects) if isinstance(affects, list) else affects,
                "affects_self": bool(safe(lambda t=target: t.AttributeModifierAffectsSelf)),
            }
        )
    return buffs


def modifier_duration(modifier_list) -> float | None:
    """A ModifierList's `Duration` in seconds (stored in ms, `#define`s resolved), or None
    when it declares none (a permanent / aura-refreshed modifier)."""
    if modifier_list is None:
        return None
    raw = modifier_list._fields.get("Duration")
    if raw is None:
        return None
    value = raw[-1] if isinstance(raw, list) else raw
    game = getattr(modifier_list, "_game", None)
    resolved = game.get_macro(str(value)) if game is not None else value
    milliseconds = safe(lambda: float(resolved))
    return None if milliseconds is None else milliseconds / 1000


def _special_power_modules(obj, name) -> list:
    """Every behavior module on `obj` driven by the SpecialPower `name` (matched on its
    raw `SpecialPowerTemplate` token), in object order. A power is usually wired by
    several modules sharing the template - an enabler, a paused starter and the module
    carrying the effect - so the caller picks the one it renders."""
    modules = []
    owner = obj
    while owner is not None:
        for module in getattr(owner, "modules", ()):
            raw = module._fields.get("SpecialPowerTemplate")
            if raw is None:
                continue
            token = raw[-1] if isinstance(raw, list) else raw
            if str(token).split()[0] == name:
                modules.append(module)
        owner = getattr(owner, "parent", None)
    return modules


def _special_weapon_view(game, module) -> dict | None:
    """A WeaponFireSpecialAbilityUpdate's SpecialWeapon as a weapon-list entry, or None
    when it names none. Range/melee/nuggets are filled only when the `Weapon` block is
    loaded (it may live in another source)."""
    raw = module._fields.get("SpecialWeapon")
    name = raw[-1] if isinstance(raw, list) else raw
    if not name:
        return None
    name = str(name).split()[0]
    weapon = game.weapons.get(name)
    return {
        "name": name,
        "melee": bool(safe(lambda: weapon.MeleeWeapon)) if weapon is not None else False,
        "range": safe(lambda: float(weapon.AttackRange)) if weapon is not None else None,
        "nuggets": weapon_nuggets(weapon) if weapon is not None else [],
    }


def special_power_cooldown(game: Game, name: str) -> float | None:
    """A SpecialPower's recharge time in whole seconds (its `ReloadTime`, stored in
    milliseconds), or None when the power isn't loaded or declares no reload."""
    power = game.specialpowers.get(name)
    if power is None:
        return None
    reload_ms = safe(lambda: power.ReloadTime)
    return None if reload_ms is None else reload_ms / 1000


def special_power_view(game: Game, obj, name: str) -> dict:
    """How a SPECIAL_POWER button's effect should render, resolved from the module on
    `obj` the named SpecialPower drives. `kind` selects the UI handling and the matching
    payload field is filled, the rest left empty:

    - "weapon" - a WeaponFireSpecialAbilityUpdate fires `weapon`.
    - "modifier" - a SpecialPowerModule's `AttributeModifier`, or a
      HeroModeSpecialAbilityUpdate's `HeroAttributeModifier` (with `WEAPONSET_HERO_MODE` and
      its `TriggerModelCondition` flags in `conditions`), applies `modifier`.
    - "condition" - an in-place ToggleMountedSpecialAbilityUpdate (no `MountedTemplate`)
      switches on the `MOUNTED` condition.
    - "transform" - a ToggleMountedSpecialAbilityUpdate with a `MountedTemplate` swaps the
      unit for another object; `transforms_into` lists those raw object names.
    - "summon" - an OCLSpecialPower spawns `summoned`, a `summon_tree` of `SummonNode`s.
    - "area_buff" - an ActivateModuleSpecialPower fires SpecialPowerModules whose
      AttributeModifiers buff the units around the target (`area_buffs`, see `_area_buffs`).
    - "" - nothing resolvable; only `name` is known.

    `conditions` are the model-condition / weapon-set flags the power holds on while active
    (they pick the Armor/Weapon/LocomotorSet and CommandSet). `cooldown` is the recharge
    time in seconds, or None.
    """
    view: dict = {
        "name": name,
        "kind": "",
        "weapon": None,
        "modifier": None,
        "conditions": set(),
        "summoned": [],
        "area_buffs": [],
        "transforms_into": [],
        "cooldown": special_power_cooldown(game, name),
    }
    modules = _special_power_modules(obj, name)
    # Prefer a concrete effect (a fired weapon or a summon) over a plain
    # attribute-modifier buff when several modules share the template.
    for module in modules:
        if isinstance(module, WeaponFireSpecialAbilityUpdate):
            weapon = _special_weapon_view(game, module)
            if weapon is not None:
                view["kind"] = "weapon"
                view["weapon"] = weapon
                return view
    for module in modules:
        if isinstance(module, OCLSpecialPower):
            view["kind"] = "summon"
            ocl = safe(lambda m=module: m.OCL)
            view["summoned"] = summon_tree(game, ocl)
            return view
    for module in modules:
        if isinstance(module, ActivateModuleSpecialPower):
            buffs = _area_buffs(game, obj, module)
            if buffs:
                view["kind"] = "area_buff"
                view["area_buffs"] = buffs
                return view
    for module in modules:
        # Matched on the raw field so it classifies even when the ModifierList block
        # lives in another (unloaded) source; the resolved list may then be None.
        if isinstance(module, SpecialPowerModule):
            raw = module._fields.get("AttributeModifier")
            if raw is None:
                continue
            mod_name = str(raw[-1] if isinstance(raw, list) else raw).split()[0]
            view["kind"] = "modifier"
            view["modifier"] = game.modifiers.get(mod_name)
            return view
    for module in modules:
        if isinstance(module, HeroModeSpecialAbilityUpdate):
            raw = module._fields.get("HeroAttributeModifier")
            if raw is not None:
                mod_name = str(raw[-1] if isinstance(raw, list) else raw).split()[0]
                view["modifier"] = game.modifiers.get(mod_name)
            view["kind"] = "modifier"
            view["conditions"] = {HERO_MODE_CONDITION} | _trigger_conditions(module)
            return view
    forms = [
        form
        for module in modules
        if isinstance(module, ToggleMountedSpecialAbilityUpdate)
        and (form := _mounted_form(module)) is not None
    ]
    if forms:
        view["kind"] = "transform"
        view["transforms_into"] = list(dict.fromkeys(forms))
        return view
    for module in modules:
        if isinstance(module, ToggleMountedSpecialAbilityUpdate):
            view["kind"] = "condition"
            view["conditions"] = {MOUNTED_CONDITION}
            return view
    return view


def modifier_view(modifier_list) -> dict:
    """A ModifierList's name and its per-stat (label, value) rows. Each `Modifier =` line
    becomes one row: the stat key (trailing qualifier tokens folded into the label)
    paired with the value, with `#define` macros resolved to their number."""
    if modifier_list is None:
        return {"name": None, "modifiers": []}
    game = getattr(modifier_list, "_game", None)
    rows: list[tuple[str, str]] = []
    for key, value, extra in modifier_entries(modifier_list):
        resolved = str(game.get_macro(value)) if game is not None else value
        label = f"{key} ({', '.join(extra)})" if extra else key
        rows.append((label, resolved))
    return {"name": getattr(modifier_list, "name", None), "modifiers": rows}


def _mounted_form(module) -> str | None:
    """A ToggleMountedSpecialAbilityUpdate's raw `MountedTemplate` name, or None when it
    mounts in place. Read from the raw field so an unloaded target still names itself."""
    raw = module._fields.get("MountedTemplate")
    if raw is None:
        return None
    token = raw[-1] if isinstance(raw, list) else raw
    name = getattr(token, "name", None) or str(token).split()[0]
    return name or None


def mounted_templates(obj) -> list[str]:
    """The raw names of every object a unit's ToggleMountedSpecialAbilityUpdate modules
    swap it into (their `MountedTemplate`s), in module order, without duplicates. A unit
    can carry several, e.g. one per alternate form."""
    forms = [
        form
        for module in all_modules(obj)
        if isinstance(module, ToggleMountedSpecialAbilityUpdate)
        and (form := _mounted_form(module)) is not None
    ]
    return list(dict.fromkeys(forms))


def mounted_template(obj) -> str | None:
    """The first of `mounted_templates`, or None when the unit has no such module."""
    forms = mounted_templates(obj)
    return forms[0] if forms else None
