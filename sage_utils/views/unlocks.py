"""How a player reaches content the command bar does not show up front: what unlocks a button
the engine hides until an upgrade is owned, whether the unit presses that button by itself once
the upgrade arrives (`DoCommandUpgrade`), and which objects turn into a given form.

Every name here is read from the raw fields, so an unloaded target still names itself and a
lazy conversion never aborts the view. Indexes over the whole game are built once and cached on
the `Game` (a fresh one per load, so they never go stale)."""

from dataclasses import dataclass, field

from sage_ini.model.behaviors import (
    DoCommandUpgrade,
    PlayerUpgradeSpecialPower,
    ToggleMountedSpecialAbilityUpdate,
)
from sage_ini.model.state import command_set_names, levels_for_names
from sage_utils.views.base import upgrade_names
from sage_utils.views.text import display_name, localize, upgrade_label

__all__ = [
    "ButtonUnlock",
    "TransformSource",
    "UpgradeSource",
    "auto_press_upgrades",
    "button_unlock",
    "describe_source",
    "describe_unlock",
    "effective_modules",
    "form_buttons",
    "power_grants",
    "transform_sources",
    "upgrade_sources",
    "upgrade_transforms",
]

# Commands whose button names the special power it fires.
_POWER_COMMANDS = ("SPECIAL_POWER", "SPELL_BOOK")
_RESEARCH_COMMANDS = ("OBJECT_UPGRADE", "PLAYER_UPGRADE")


@dataclass(frozen=True, slots=True)
class UpgradeSource:
    """One way to come by an upgrade. `kind` is `spellbook` (a spellbook power grants it),
    `power` (a unit's ability grants it), `research` (bought from a button on `obj`) or `rank`
    (the unit reaches `rank`). `label` is the in-game name of the power or research button;
    `obj` the object to open for it (None for a spellbook power)."""

    kind: str
    label: str
    obj: str | None = None
    rank: float | None = None


@dataclass(frozen=True, slots=True)
class ButtonUnlock:
    """What stands between the player and a command button. `needed` holds the upgrades its
    `NeededUpgrade` names, each `(name, label, sources)`; `hidden` is True when the engine hides
    the button until then (`HIDE_WHILE_DISABLED`); `auto` the upgrades on whose arrival the
    unit presses the button by itself."""

    needed: list[tuple[str, str, list[UpgradeSource]]] = field(default_factory=list)
    hidden: bool = False
    auto: list[tuple[str, str, list[UpgradeSource]]] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class TransformSource:
    """An object that turns into the form being viewed: `obj` presses `button` (labelled
    `label`) to fire `power`; `unlock` is what gates that button, or None when it is free."""

    obj: str
    power: str
    button: str
    label: str
    unlock: ButtonUnlock | None


def _raw_tokens(block, name: str) -> list[str]:
    return upgrade_names(block._fields.get(name)) if block is not None else []


def _raw_token(block, name: str) -> str | None:
    tokens = _raw_tokens(block, name)
    return tokens[0] if tokens else None


def effective_modules(obj):
    """The behavior modules `obj` actually runs: its own, then each parent's whose ModuleTag
    no nearer template redeclares (a ChildObject replaces a parent module by reusing its tag)."""
    seen: set[str] = set()
    owner = obj
    while owner is not None:
        for module in getattr(owner, "modules", ()):
            tag = getattr(module, "tag", None)
            if tag:
                if tag in seen:
                    continue
                seen.add(tag)
            yield module
        owner = getattr(owner, "parent", None)


def _set_buttons(game, set_name: str) -> list[str]:
    command_set = game.commandsets.get(set_name)
    if command_set is None:
        return []
    names = []
    for slot, raw in command_set.fields.items():
        if slot.isdigit():
            names.append(str(raw[-1] if isinstance(raw, list) else raw))
    return names


def _object_buttons(game, obj) -> list[str]:
    """Every button name any command set `obj` can show holds, first-seen order."""
    names: list[str] = []
    for set_name in command_set_names(obj):
        for name in _set_buttons(game, set_name):
            if name not in names:
                names.append(name)
    return names


@dataclass(slots=True)
class _Index:
    # power -> the buttons that fire it
    power_buttons: dict[str, list[str]]
    # button -> the objects whose command sets hold it
    button_owners: dict[str, list[str]]
    # upgrade -> the powers whose PlayerUpgradeSpecialPower grants it
    upgrade_powers: dict[str, list[str]]
    # upgrade -> the research buttons that buy it
    upgrade_buttons: dict[str, list[str]]
    # form -> (object, power) pairs whose ToggleMounted module swaps into it
    form_sources: dict[str, list[tuple[str, str]]]
    # upgrade -> (object, button) pairs a DoCommandUpgrade presses when it arrives
    auto_presses: dict[str, list[tuple[str, str]]]


def _build_index(game) -> _Index:
    power_buttons: dict[str, list[str]] = {}
    upgrade_buttons: dict[str, list[str]] = {}
    for name, button in game.commandbuttons.items():
        command = _raw_token(button, "Command")
        if command in _POWER_COMMANDS or (command or "").startswith("SPECIAL_POWER"):
            power = _raw_token(button, "SpecialPower")
            if power:
                power_buttons.setdefault(power, []).append(name)
        elif command in _RESEARCH_COMMANDS:
            upgrade = _raw_token(button, "Upgrade")
            if upgrade:
                upgrade_buttons.setdefault(upgrade, []).append(name)

    button_owners: dict[str, list[str]] = {}
    upgrade_powers: dict[str, list[str]] = {}
    form_sources: dict[str, list[tuple[str, str]]] = {}
    auto_presses: dict[str, list[tuple[str, str]]] = {}
    set_cache: dict[str, list[str]] = {}
    for obj in game.objects.values():
        for set_name in command_set_names(obj):
            if set_name not in set_cache:
                set_cache[set_name] = _set_buttons(game, set_name)
            for button_name in set_cache[set_name]:
                owners = button_owners.setdefault(button_name, [])
                if obj.name not in owners:
                    owners.append(obj.name)
        for module in effective_modules(obj):
            power = _raw_token(module, "SpecialPowerTemplate")
            if isinstance(module, PlayerUpgradeSpecialPower):
                for upgrade in _raw_tokens(module, "UpgradeName"):
                    powers = upgrade_powers.setdefault(upgrade, [])
                    if power and power not in powers:
                        powers.append(power)
            elif isinstance(module, ToggleMountedSpecialAbilityUpdate) and power:
                form = _raw_token(module, "MountedTemplate")
                if form and form != obj.name:
                    form_sources.setdefault(form, []).append((obj.name, power))
            elif isinstance(module, DoCommandUpgrade):
                pressed = _raw_token(module, "GetUpgradeCommandButtonName")
                if pressed:
                    for upgrade in _raw_tokens(module, "TriggeredBy"):
                        auto_presses.setdefault(upgrade, []).append((obj.name, pressed))
    return _Index(
        power_buttons, button_owners, upgrade_powers, upgrade_buttons, form_sources, auto_presses
    )


def _index(game) -> _Index:
    index = getattr(game, "_unlock_index", None)
    if index is None:
        index = _build_index(game)
        game._unlock_index = index
    return index


def _button_label(game, name: str) -> str:
    button = game.commandbuttons.get(name)
    if button is None:
        return name
    return localize(game, button._fields.get("TextLabel")) or name


def _object_label(game, name: str) -> str:
    obj = game.objects.get(name)
    return (display_name(game, obj) if obj is not None else None) or name


def _add_source(game, sources: list[UpgradeSource], source: UpgradeSource) -> None:
    """Append `source` unless one already reads the same - internal copies of a building share
    its name and button, and one entry speaks for all."""
    shown = _object_label(game, source.obj or "")
    for kept in sources:
        if (kept.kind, kept.label, _object_label(game, kept.obj or "")) == (
            source.kind,
            source.label,
            shown,
        ):
            return
    sources.append(source)


def upgrade_sources(game, upgrade: str, obj=None) -> list[UpgradeSource]:
    """The ways to come by `upgrade`: the spellbook powers and abilities that grant it, the
    objects that research it, and - when `obj` is given - the rank at which `obj` is handed it.
    Empty when nothing in the game data grants it."""
    index = _index(game)
    sources: list[UpgradeSource] = []
    for power in index.upgrade_powers.get(upgrade, []):
        for button_name in index.power_buttons.get(power, []):
            # A button no palette holds can never be pressed.
            if not index.button_owners.get(button_name):
                continue
            button = game.commandbuttons.get(button_name)
            label = _button_label(game, button_name)
            if _raw_token(button, "Command") == "SPELL_BOOK":
                source = UpgradeSource("spellbook", label)
                if source not in sources:
                    sources.append(source)
                continue
            for owner in index.button_owners.get(button_name, []):
                _add_source(game, sources, UpgradeSource("power", label, owner))
    for button_name in index.upgrade_buttons.get(upgrade, []):
        label = _button_label(game, button_name)
        for owner in index.button_owners.get(button_name, []):
            _add_source(game, sources, UpgradeSource("research", label, owner))
    if obj is not None:
        for level in levels_for_names(game, {obj.name}):
            if upgrade in _raw_tokens(level, "Upgrades"):
                rank_raw = _raw_token(level, "Rank")
                try:
                    rank = float(rank_raw) if rank_raw is not None else None
                except ValueError:
                    rank = None
                sources.append(UpgradeSource("rank", _object_label(game, obj.name), obj.name, rank))
                break
    return sources


def auto_press_upgrades(obj, button_name: str) -> list[str]:
    """The upgrades on whose arrival `obj` presses `button_name` by itself (a `DoCommandUpgrade`
    naming it in `GetUpgradeCommandButtonName`), first-seen order."""
    upgrades: list[str] = []
    for module in effective_modules(obj):
        if not isinstance(module, DoCommandUpgrade):
            continue
        if _raw_token(module, "GetUpgradeCommandButtonName") != button_name:
            continue
        for upgrade in _raw_tokens(module, "TriggeredBy"):
            if upgrade not in upgrades:
                upgrades.append(upgrade)
    return upgrades


def _with_sources(game, names: list[str], obj) -> list[tuple[str, str, list[UpgradeSource]]]:
    return [(name, upgrade_label(game, name), upgrade_sources(game, name, obj)) for name in names]


def button_unlock(game, obj, button_name: str) -> ButtonUnlock | None:
    """What gates `button_name` on `obj`: the upgrades it needs (`NEED_UPGRADE` +
    `NeededUpgrade`) with where each comes from, whether the engine hides it until then, and
    the upgrades that make `obj` press it by itself. None when the button is neither gated nor
    pressed automatically."""
    button = game.commandbuttons.get(button_name)
    options = {token.upper() for token in _raw_tokens(button, "Options")}
    needed = _raw_tokens(button, "NeededUpgrade") if "NEED_UPGRADE" in options else []
    auto = auto_press_upgrades(obj, button_name) if obj is not None else []
    if not needed and not auto:
        return None
    return ButtonUnlock(
        needed=_with_sources(game, needed, obj),
        hidden=bool(needed) and "HIDE_WHILE_DISABLED" in options,
        auto=_with_sources(game, auto, obj),
    )


def transform_sources(game, name: str) -> list[TransformSource]:
    """The objects that turn into `name` through a button of their own (a
    `ToggleMountedSpecialAbilityUpdate` whose `MountedTemplate` is `name`), each with the button
    that fires it and what unlocks that button. An object that inherits the module but shows no
    button for its power is left out - it can never make the change."""
    index = _index(game)
    sources: list[TransformSource] = []
    seen_labels: set[tuple[str, str]] = set()
    for obj_name, power in index.form_sources.get(name, []):
        obj = game.objects.get(obj_name)
        if obj is None:
            continue
        held = _object_buttons(game, obj)
        for button_name in index.power_buttons.get(power, []):
            if button_name not in held:
                continue
            # Internal copies of a unit share its name and button; one entry speaks for all.
            key = (_object_label(game, obj_name), button_name)
            if key in seen_labels:
                break
            seen_labels.add(key)
            sources.append(
                TransformSource(
                    obj=obj_name,
                    power=power,
                    button=button_name,
                    label=_button_label(game, button_name),
                    unlock=button_unlock(game, obj, button_name),
                )
            )
            break
    return sources


def form_buttons(game, obj) -> list[tuple[str, str | None]]:
    """Each form `obj` can turn into (a `ToggleMountedSpecialAbilityUpdate`'s `MountedTemplate`)
    with the button of its own palette that fires it, or None when none of its buttons does.
    Module order, one entry per form."""
    index = _index(game)
    held = _object_buttons(game, obj)
    forms: list[tuple[str, str | None]] = []
    seen: set[str] = set()
    for module in effective_modules(obj):
        if not isinstance(module, ToggleMountedSpecialAbilityUpdate):
            continue
        form = _raw_token(module, "MountedTemplate")
        if not form or form == obj.name or form in seen:
            continue
        seen.add(form)
        power = _raw_token(module, "SpecialPowerTemplate")
        buttons = index.power_buttons.get(power, []) if power else []
        forms.append((form, next((b for b in buttons if b in held), None)))
    return forms


def power_grants(game, power: str) -> list[str]:
    """The upgrades a `PlayerUpgradeSpecialPower` firing `power` grants, wherever the module
    lives (a spellbook's powers often sit on a shared system object)."""
    index = _index(game)
    return [upgrade for upgrade, powers in index.upgrade_powers.items() if power in powers]


def upgrade_transforms(game, upgrade: str) -> list[str]:
    """The forms units turn into by themselves when `upgrade` arrives: a `DoCommandUpgrade` it
    triggers presses a button whose power swaps the unit into a `MountedTemplate`. First-seen
    order, so a spellbook power granting the upgrade can link to the form it produces."""
    index = _index(game)
    forms: list[str] = []
    for obj_name, button_name in index.auto_presses.get(upgrade, []):
        obj = game.objects.get(obj_name)
        if obj is None:
            continue
        for form, button in form_buttons(game, obj):
            if button == button_name and form not in forms:
                forms.append(form)
    return forms


def describe_source(game, source: UpgradeSource) -> str:
    """One way to unlock, phrased for a player: `cast the spellbook power "X"`."""
    if source.kind == "spellbook":
        return f'cast the spellbook power "{source.label}"'
    if source.kind == "power":
        return f'use the "{source.label}" ability of {_object_label(game, source.obj or "")}'
    if source.kind == "research":
        return f'research "{source.label}" at {_object_label(game, source.obj or "")}'
    if source.rank is not None:
        return f"reach rank {source.rank:g}"
    return "level up"


def _ways(game, entries: list[tuple[str, str, list[UpgradeSource]]]) -> str:
    """The ways to obtain any of `entries`, joined with "or"; an upgrade with no known source
    is named by its label and raw template name instead."""
    ways: list[str] = []
    for name, label, sources in entries:
        if sources:
            phrases = [describe_source(game, source) for source in sources]
        elif label != name:
            phrases = [f'get "{label}" ({name})']
        else:
            phrases = [f"get {name}"]
        for phrase in phrases:
            if phrase not in ways:
                ways.append(phrase)
    return " or ".join(ways)


def describe_unlock(game, unlock: ButtonUnlock) -> list[str]:
    """The steps a player follows to reach a gated button, as sentences: how to unlock it and
    whether it then fires by itself."""
    lines: list[str] = []
    if unlock.needed:
        state = "Hidden in game" if unlock.hidden else "Greyed out"
        lines.append(f"{state} until you {_ways(game, unlock.needed)}.")
    if unlock.auto:
        needed = {name for name, _label, _sources in unlock.needed}
        auto = {name for name, _label, _sources in unlock.auto}
        if auto <= needed:
            lines.append("It then fires by itself - nothing to click.")
        else:
            lines.append(f"Fires by itself once you {_ways(game, unlock.auto)}.")
    return lines
