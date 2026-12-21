"""Turn a replay's order stream into English by resolving every content-bearing id
against a loaded game.

The order-space map (see `order_space_map.md`) pins how each order type's integer id
resolves to a definition: recruit (`0x417`), placement build (`0x419`), mobile-builder build
(`0x41A`), wall segment (`0x463`) and the plot unpack/build (`0x43F` - settlement/outpost
unpacks and other fixed-spot creates, no placement UI) all carry a ThingTemplate id in their
first integer (`thing_template_order` index + 1); special powers (`0x410`/`0x411`/`0x412`/
`0x456`) index `game.specialpowers` + 1; a spellbook purchase (`0x414`) carries the science in
its second integer; a building upgrade (`0x415`) indexes `game.upgrades` with a +3 offset.
`GameData` loads those tables once from a game root (use `tools/mount_game.py` to mount a live
install's `.big` archives into one), and `narrate` walks the stream turning each recognised
order into a timecoded English line. Control/camera/selection orders carry no static id and
are skipped.

Hero recruits (`0x417` flag=True) carry a *revive-submenu position*, not a static id; each
player's `ReviveList` (heroes.py) replays the submenu - the faction's `BuildableHeroesMP`
roster (the map's own, when the replay's map has a `map.ini` override and `map_file` is
given), collapsed as heroes field - to name the hero behind each position.

The horde-combine order (`0x423`, Edain horde-merge) has no static id; it names a deliberate
action from its target/primary horde ObjectId alone ("combines hordes into object #N").

A cast order's **second integer is the firing button's `Options` bitfield**; its `NEED_TARGET_*`
bits say what the power targets (the engine picks the order type to match): `NEED_TARGET_POS`
(32) → a ground **location** (`0x411`, a Position); `NEED_TARGET_ENEMY`/`NEUTRAL`/`ALLY_OBJECT`
(1/2/4) → a **target object** of that allegiance (`0x412`, the target ObjectId + Position); no
target bits → **self** (`0x410`) or a **global** cast (`0x456`). `_target_phrase` decodes it;
naming the actual target object still needs runtime ObjectId→template tracking.

Validated on RotWK+Edain: recruits, builds, powers, sciences and upgrades all resolve to
faction-consistent definitions (see the module test / the `narrate` CLI command).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from sage_ini.loader import load_game, load_map
from sage_ini.model.behaviors import CastleBehavior
from sage_ini.model.enums import CommandTypes
from sage_ini.model.game import Game
from sage_ini.model.inheritance import inherited_modules
from sage_ini.model.ini_objects import Object
from sage_ini.model.objects import IniObject
from sage_ini.parser.blockparser import parse_file
from sage_ini.subsystems import thing_template_order
from sage_replay.heroes import ReviveList
from sage_replay.idspace import UPGRADE_OFFSET
from sage_replay.replay import (
    OrderArgumentType,
    ReplayChunk,
    ReplayFile,
    first_argument,
    first_bool,
    integer_arguments,
    positions,
)
from sage_utils.clock import clock
from sage_utils.views import upgrade_names

__all__ = [
    "POWER_ORDERS",
    "GameData",
    "NarrationEvent",
    "narrate",
    "player_label",
    "render",
    "revive_resolver",
]

# The id-space offsets live in `idspace`, so the read direction here and the write direction
# in `retarget` (and in a live session) cannot drift apart. The upgrade `+3` in particular is
# still unexplained (OPEN 4), so it is a correction waiting to happen.
_UPGRADE_OFFSET = UPGRADE_OFFSET

# Order types whose first integer is a `game.specialpowers` id (self / at-location / at-object
# / untargeted). They differ only in targeting, which the argument list still carries.
POWER_ORDERS = {0x410, 0x411, 0x412, 0x456}

# A special-power order's second integer is the firing `CommandButton`'s Options bitfield; its
# NEED_TARGET_* bits say what the power targets (and the engine picks the order type to match).
# Bit values validated against a RotWK/Edain replay ↔ each button's `Options` text.
_OPT_ENEMY = 0x1
_OPT_NEUTRAL = 0x2
_OPT_ALLY = 0x4
_OPT_POS = 0x20
_OPT_OBJECT = _OPT_ENEMY | _OPT_NEUTRAL | _OPT_ALLY

# A template is player-buildable when some CommandButton with one of these `Command`s targets it
# through its `Object` field; `GameData.build_commands` records which of them reach each template.
_BUILD_COMMANDS = frozenset(
    {
        CommandTypes.DOZER_CONSTRUCT,
        CommandTypes.FOUNDATION_CONSTRUCT,
        CommandTypes.CASTLE_UNPACK,
        CommandTypes.CASTLE_UNPACK_EXPLICIT_OBJECT,
    }
)

# The two commands that unpack a pre-placed castle/camp rather than raise a new structure; a
# template reached only through these narrates as "unpacks" instead of "builds".
_UNPACK_COMMANDS = frozenset({"CASTLE_UNPACK", "CASTLE_UNPACK_EXPLICIT_OBJECT"})


@dataclass(slots=True)
class GameData:
    """The resolution tables a narration needs, loaded once from a game root."""

    object_order: list[str]  # ThingTemplate registration order; replay id = index + 1
    objects: dict[str, Object]  # name -> Object, for Side
    specialpowers: list[str]
    sciences: list[str]
    upgrades: list[str]
    displaynames: dict[str, str]  # definition code-name -> localized DisplayName (when it has one)
    # PlayerTemplate registration order -> a display label (localized faction name, else engine
    # Side); the replay slot's `faction id` indexes straight into it.
    faction_labels: list[str] = field(default_factory=list)
    # Template code name -> the build command-type names ("DOZER_CONSTRUCT", "FOUNDATION_CONSTRUCT",
    # "CASTLE_UNPACK", "CASTLE_UNPACK_EXPLICIT_OBJECT") whose CommandButtons target it. A template
    # absent here (wall pieces, castle-expansion pads) is still buildable, just not via a button.
    build_commands: dict[str, frozenset[str]] = field(default_factory=dict)
    # PlayerTemplate registration order -> the faction's `Side` token ("Men", "Imladris"), the
    # key `CastleToUnpackForFaction` rows use. Parallel to `faction_labels`.
    faction_sides: list[str] = field(default_factory=list)
    # Castle/camp/outpost plot template -> lowercased Side -> the base-layout name its
    # CastleBehavior unpacks for that faction (`CastleToUnpackForFaction = Men gondor_castle ...`).
    castle_bases: dict[str, dict[str, str]] = field(default_factory=dict)
    # PlayerTemplate registration order -> the faction's `BuildableHeroesMP` names in order -
    # the initial revive submenu a `0x417` flag=True slot id indexes (heroes.py). Parallel
    # to `faction_labels`.
    hero_rosters: list[list[str]] = field(default_factory=list)
    # Template name -> its `BuildTime` in seconds (macro-resolved) - every template that
    # carries one, so heroes that only a map's roster names still field on schedule.
    hero_build_times: dict[str, float] = field(default_factory=dict)
    # Template name -> its effective `CommandPoints` (macro-resolved, inherited through the
    # ChildObject parent chain) - the army-cap cost one fielded instance occupies, behind the
    # aggregate's CP-share weights (`aggregate.command_point_weights`).
    command_points: dict[str, int] = field(default_factory=dict)
    # Upgrade code names whose `Type = PLAYER` - the faction-wide researches (armory tech, a
    # clan pick), as opposed to the per-battalion OBJECT gear purchases that dominate the raw
    # `0x415` research stream. The aggregate paths track exactly this set by default.
    player_upgrades: frozenset[str] = frozenset()
    # Upgrade code name -> its localized DisplayName, populated regardless of `localize`
    # (unlike `displaynames`) - so the aggregate's names flow can pre-fill a tracked upgrade's
    # display string from the game's own string table without a localized load.
    upgrade_displaynames: dict[str, str] = field(default_factory=dict)
    # PlayerTemplate raw code names in registration order (parallel to `faction_labels`,
    # which may be localized) - the key a map.ini's re-opened PlayerTemplate matches on.
    faction_names: list[str] = field(default_factory=list)
    # Where a replay map's `map.ini` may live (`<source>/<map_file>/map.ini`), highest
    # priority first - lets `hero_roster_for` apply per-map roster overrides replay by
    # replay (the aggregate path, where one GameData serves maps with different rosters).
    map_sources: tuple[Path, ...] = ()
    # map_file -> its overridden rosters (None = the map has no roster override); grown
    # lazily by `hero_roster_for`, one map.ini parse per distinct map.
    map_roster_cache: dict[str, list[list[str]] | None] = field(default_factory=dict, repr=False)

    @classmethod
    def from_root(
        cls,
        root: str | Path | Sequence[str | Path],
        bases: Sequence[str | Path] = (),
        localize: bool = False,
        map_file: str | None = None,
    ) -> GameData:
        """Build from a game root holding `data/ini` (a live install must be mounted first;
        see `tools/mount_game.py`). `root` may be an ascending-priority sequence of roots (a later
        one shadows an earlier at the file level). `bases` are lower-priority base-game roots the
        mod layers over - needed when the mod relies on the base game's SubsystemLegend.ini and
        object tree (its own defs and references still win).

        `map_file` is the replay header's map path ("maps/map edain linhir"); when some root
        holds that map's `map.ini` (the mount extracts them), the map is layered on as its own
        context, so map-scoped overrides - a map's hero roster - resolve like the game did.

        `localize` resolves each definition's localized DisplayName from the string table
        ("Misty Mountains"); it is off by default, so every label stays the raw ini code name
        ("FactionWild") - deterministic and independent of the string table."""
        sources = _game_sources(root, bases)
        map_ini = _map_ini_path(map_file, sources)
        if map_ini is not None:
            game = load_map(map_ini, root, bases=tuple(bases)).game
        else:
            game = load_game(root, bases=tuple(bases)).game
        return cls.from_game(
            game,
            root,
            bases=bases,
            localize=localize,
            map_sources=sources,
            # A map loaded via `load_map` already baked its overrides into `hero_rosters`.
            map_roster_cache={map_file: None} if map_ini is not None and map_file else {},
        )

    @classmethod
    def from_game(
        cls,
        game: Game,
        root: str | Path | Sequence[str | Path],
        bases: Sequence[str | Path] = (),
        localize: bool = False,
        map_sources: Sequence[Path] = (),
        map_roster_cache: Mapping[str, list[list[str]] | None] | None = None,
    ) -> GameData:
        """Build the tables from an already-loaded `Game`, without rebuilding the object model.

        **Split out of `from_root` so one parse can serve two consumers.** A caller that also
        wants `sage_live.utils.statics.Statics` was loading the tree twice - `Statics` takes a
        `Game` and this took a path, so the only way to have both was to walk eleven thousand
        definitions twice in a row. The live bot did exactly that at every start, for about a
        minute of a match it was meant to be playing.

        **`root` is still required, and it is not a leftover.** `object_order` is the engine's
        `ThingTemplate` registration order, which `thing_template_order` reads from the tree's
        subsystem legend rather than from the built model - and it is what every order id in
        `sage_live` is an index into. A `Game` alone cannot answer it.

        `from_root` is unchanged and still the entry point for a caller holding only a path.
        """
        strings = {label.upper(): value for label, value in game.strings.items()}

        def localized(table: Mapping[str, IniObject]) -> dict[str, str]:
            if not localize:
                return {}  # labels fall back to the raw code name
            names: dict[str, str] = {}
            for name, obj in table.items():
                key = obj._fields.get("DisplayName")
                if isinstance(key, str) and key.upper() in strings:
                    names[name] = strings[key.upper()]
            return names

        faction_names = localized(game.factions)  # code name -> localized name, when it resolves

        # A modded button's `Command` may not convert to a known member; skip those rather than
        # let one bad definition sink the whole table.
        built_by: dict[str, set[str]] = defaultdict(set)
        for btn in game.commandbuttons.values():
            try:
                cmd = btn.Command
            except Exception:  # noqa: BLE001 - unknown/odd Command token; not this template's build
                continue
            if cmd in _BUILD_COMMANDS:
                target = btn._fields.get("Object")
                if isinstance(target, str):
                    built_by[target].add(cmd.name)

        # Castle/camp/outpost plot templates: their CastleBehavior's per-faction unpack rows
        # (`CastleToUnpackForFaction = Men gondor_castle <cost>`). The target names a base
        # layout, not an ini object; macro-resolve it so an unpack order can name the base
        # the clicking player's faction actually gets.
        castle_bases: dict[str, dict[str, str]] = {}
        for obj_name, obj in game.objects.items():
            for module in inherited_modules(obj):
                if not isinstance(module, CastleBehavior):
                    continue
                raw = module._fields.get("CastleToUnpackForFaction")
                if raw is None:
                    continue
                rows: dict[str, str] = {}
                for entry in raw if isinstance(raw, list) else [raw]:
                    tokens = str(entry).split()
                    if len(tokens) >= 2:
                        target = str(game.get_macro(tokens[1])).split()[0]
                        rows.setdefault(tokens[0].lower(), target)
                if rows:
                    castle_bases[obj_name] = rows

        hero_rosters = [
            upgrade_names(template._fields.get("BuildableHeroesMP"))
            for _, template in game.factions.items()
        ]
        hero_build_times: dict[str, float] = {}
        command_points: dict[str, int] = {}
        for name in game.objects:
            seconds = _build_seconds(game, name)
            if seconds is not None:
                hero_build_times[name] = seconds
            cp = _command_points(game, name)
            if cp is not None:
                command_points[name] = cp

        player_upgrades, upgrade_displaynames = _upgrade_tables(game.upgrades, strings)

        return cls(
            object_order=thing_template_order(root, bases=tuple(bases)),
            objects=dict(game.objects),
            specialpowers=list(game.specialpowers),
            sciences=list(game.sciences),
            upgrades=list(game.upgrades),
            # With `localize`, objects and upgrades carry a localized DisplayName (special powers
            # and sciences never do); otherwise every lookup falls back to the raw code name.
            displaynames={**localized(game.objects), **(upgrade_displaynames if localize else {})},
            # A faction's localized DisplayName ("Misty Mountains") under `localize`, else its raw
            # PlayerTemplate code name ("FactionWild") - in registration order.
            faction_labels=[faction_names.get(name, name) for name, _ in game.factions.items()],
            build_commands={name: frozenset(cmds) for name, cmds in built_by.items()},
            faction_sides=[
                str(template._fields.get("Side") or "") for _, template in game.factions.items()
            ],
            castle_bases=castle_bases,
            hero_rosters=hero_rosters,
            hero_build_times=hero_build_times,
            command_points=command_points,
            player_upgrades=player_upgrades,
            upgrade_displaynames=upgrade_displaynames,
            faction_names=[name for name, _ in game.factions.items()],
            map_sources=tuple(map_sources),
            map_roster_cache=dict(map_roster_cache or {}),
        )

    @staticmethod
    def _at(table: list[str], one_based: int) -> str | None:
        return table[one_based - 1] if 1 <= one_based <= len(table) else None

    def object_name(self, replay_id: int | str) -> str | None:
        # A translated replay already carries the resolved code name in this position, so a
        # `str` is the answer and passes straight through; only a raw id needs the table.
        if isinstance(replay_id, str):
            return replay_id
        return self._at(self.object_order, replay_id)

    def special_power(self, replay_id: int | str) -> str | None:
        if isinstance(replay_id, str):
            return replay_id
        return self._at(self.specialpowers, replay_id)

    def science(self, replay_id: int | str) -> str | None:
        if isinstance(replay_id, str):
            return replay_id
        return self._at(self.sciences, replay_id)

    def upgrade(self, replay_id: int | str) -> str | None:
        if isinstance(replay_id, str):
            return replay_id
        index = replay_id - _UPGRADE_OFFSET  # 0-based, unlike the 1-based spaces `_at` serves
        return self.upgrades[index] if 0 <= index < len(self.upgrades) else None

    def side_of(self, name: str) -> str | None:
        obj = self.objects.get(name)
        return obj._fields.get("Side") if obj is not None else None

    def effective_side(self, name: str | None) -> str | None:
        """The template's roster `Side`, inherited up the `ChildObject` chain when the
        template sets none of its own (`RohanKnechtHorde_Heerschau` -> `Rohan`), or None
        when unknown or the name is not a template."""
        obj = self.objects.get(name) if name is not None else None
        while obj is not None:
            side = obj._fields.get("Side")
            if side:
                return side
            obj = getattr(obj, "parent", None)
        return None

    def hero_roster(self, faction_id: int) -> list[str]:
        """The faction's `BuildableHeroesMP` names in order - the initial revive submenu a
        `0x417` flag=True slot id indexes - or [] when the faction is unknown."""
        if 0 <= faction_id < len(self.hero_rosters):
            return self.hero_rosters[faction_id]
        return []

    def is_buildable_hero(self, name: str | None) -> bool:
        """Whether `name` appears on some faction's `BuildableHeroesMP` roster - the test for a
        *real* recruitable MP hero, as opposed to a template that merely carries the HERO
        KindOf (a summoned hero, a hero-like unit). Recruits use it to bucket: only a buildable
        hero counts under heroes, everything else (HERO KindOf or not) under units."""
        return name is not None and any(name in roster for roster in self.hero_rosters)

    def hero_roster_for(self, map_file: str | None, faction_id: int) -> list[str]:
        """The faction's revive roster *on this map*: the global `BuildableHeroesMP`,
        replaced by the map's own when its `map.ini` (found under `map_sources`) re-opens
        the PlayerTemplate with one - parsed once per distinct map, so one GameData serves
        a whole corpus. Falls back to the global roster when the map or override is absent."""
        rosters = self.hero_rosters
        if map_file and self.map_sources:
            if map_file not in self.map_roster_cache:
                self.map_roster_cache[map_file] = self._map_rosters(map_file)
            rosters = self.map_roster_cache[map_file] or self.hero_rosters
        if 0 <= faction_id < len(rosters):
            return rosters[faction_id]
        return []

    def _map_rosters(self, map_file: str) -> list[list[str]] | None:
        """The global rosters with `map_file`'s `BuildableHeroesMP` overrides applied, or
        None when the map's `map.ini` is absent or overrides no faction."""
        map_ini = _map_ini_path(map_file, self.map_sources)
        if map_ini is None:
            return None
        overrides = _map_hero_overrides(map_ini)
        if not overrides:
            return None
        return [
            overrides.get(name, roster)
            for name, roster in zip(self.faction_names, self.hero_rosters, strict=False)
        ]

    def faction_label(self, faction_id: int) -> str:
        """The player's faction for display. The replay slot's `faction id` indexes the
        PlayerTemplate registration order directly (0 = Civilian ... 5 = Rohan, 12 = Angmar);
        out-of-range or an unloaded factions table yields `?`."""
        if 0 <= faction_id < len(self.faction_labels):
            return self.faction_labels[faction_id]
        return "?"

    def faction_side(self, faction_id: int) -> str | None:
        """The player's faction `Side` token ("Men", "Imladris"...) - the key
        `CastleToUnpackForFaction` rows use - or None when unknown."""
        if 0 <= faction_id < len(self.faction_sides):
            return self.faction_sides[faction_id] or None
        return None

    def castle_base(self, name: str | None, side: str | None) -> str | None:
        """The base-layout name that unpacking template `name` yields for a player of
        `side` (its CastleBehavior's `CastleToUnpackForFaction` row), or None when the
        template carries no castle table or the side has no row."""
        if name is None or side is None:
            return None
        return self.castle_bases.get(name, {}).get(side.lower())

    def label(self, name: str | None) -> str | None:
        """A definition's player-facing name: its localized DisplayName when it has one, else the
        raw code name exactly as written in the ini (never prettified). None passes through."""
        return self.displaynames.get(name, name) if name is not None else None

    def object_label(self, replay_id: int | str) -> str:
        """A recruited/built object's label - localized DisplayName or the raw template name (or a
        `<id ?>` marker when the id is out of range). A translated replay's already-resolved name
        passes through `object_name`, so a `str` yields its displayname/label directly."""
        name = self.object_name(replay_id)
        return (
            self.displaynames.get(name, name) if name is not None else f"<object id {replay_id}?>"
        )


def _game_sources(
    root: str | Path | Sequence[str | Path], bases: Sequence[str | Path]
) -> tuple[Path, ...]:
    """`from_root`'s game folders as one search list, highest priority first."""
    roots = [root] if isinstance(root, (str, Path)) else list(root)
    return tuple(Path(source) for source in (*reversed(roots), *bases))


def _map_ini_path(map_file: str | None, sources: Sequence[Path]) -> Path | None:
    """The on-disk `map.ini` of the replay's map (`<some source>/<map_file>/map.ini`),
    searched in `sources` order, or None when no source carries the map (vanilla-map
    replays, trees mounted before maps were extracted)."""
    if not map_file:
        return None
    for source in sources:
        candidate = source / map_file / "map.ini"
        if candidate.is_file():
            return candidate
    return None


def _map_hero_overrides(map_ini: Path) -> dict[str, list[str]]:
    """The `BuildableHeroesMP` rosters a map.ini's re-opened PlayerTemplates declare, by
    faction code name. The file is parsed standalone (its cross-references stay unresolved -
    only the roster fields are read), so one map costs one file parse, not a game reload."""
    game = Game()
    try:
        game.load_document(parse_file(map_ini, resolve_includes=False).document)
    except Exception:  # noqa: BLE001 - an unreadable map.ini simply means no override
        return {}
    return {
        name: upgrade_names(template._fields.get("BuildableHeroesMP"))
        for name, template in game.factions.items()
        if template._fields.get("BuildableHeroesMP") is not None
    }


def _build_seconds(game: Game, name: str) -> float | None:
    """A hero template's revive `BuildTime` in seconds, macro-resolved
    (`BuildTime = BEREGOND_BUILDTIME`), or None when the template or field is missing."""
    obj = game.objects.get(name)
    raw = obj._fields.get("BuildTime") if obj is not None else None
    if raw is None:
        return None
    token = str(raw[-1] if isinstance(raw, list) else raw).split()[0]
    try:
        return float(str(game.get_macro(token)).split()[0])
    except (ValueError, TypeError, IndexError):
        return None


def _command_points(game: Game, name: str) -> int | None:
    """A template's effective `CommandPoints`, macro-resolved (hordes carry theirs as gamedata
    macros - `CommandPoints = COMMAND_POINTS_INFANTRY_15_HORDE`): the nearest explicit value
    up the `ChildObject` parent chain (a child's own value overrides its parent's; a repeated
    field keeps the last line, matching the engine's last-wins read). None when no template in
    the chain declares one or the value doesn't resolve to a number."""
    obj = game.objects.get(name)
    while obj is not None:
        raw = obj._fields.get("CommandPoints")
        if raw is not None:
            token = str(raw[-1] if isinstance(raw, list) else raw).split()[0]
            try:
                return int(float(str(game.get_macro(token)).split()[0]))
            except (ValueError, TypeError, IndexError):
                return None
        obj = getattr(obj, "parent", None)
    return None


def _upgrade_tables(
    upgrades: Mapping[str, IniObject], strings: Mapping[str, str]
) -> tuple[frozenset[str], dict[str, str]]:
    """Two views over the game's upgrade table: the code names whose `Type` is PLAYER (the
    faction-wide researches - armory tech, a clan pick - as opposed to the per-battalion
    OBJECT gear purchases; a repeated Type keeps the last line, and a def that omits it stays
    out), and every upgrade's localized DisplayName where the string table (keyed by
    upper-cased label) resolves one."""
    player: set[str] = set()
    displaynames: dict[str, str] = {}
    for name, upgrade in upgrades.items():
        raw = upgrade._fields.get("Type")
        value = raw[-1] if isinstance(raw, list) else raw
        if str(value or "").strip().upper() == "PLAYER":
            player.add(name)
        key = upgrade._fields.get("DisplayName")
        if isinstance(key, str) and key.upper() in strings:
            displaynames[name] = strings[key.upper()]
    return frozenset(player), displaynames


def revive_resolver(
    cache: dict[str, ReviveList | None],
    replay: ReplayFile,
    chunk: ReplayChunk,
    data: GameData,
    faction_overrides: dict[str, int] | None = None,
) -> ReviveList | None:
    """The issuing player's `ReviveList`, created on first use from their faction's hero
    roster *on the replay's map* (a map.ini roster override shifts every position); None
    when the faction has no roster (hero slots then stay unresolved). `faction_overrides`
    (player name -> faction id) substitutes the slot's faction id - how the aggregate path
    supplies the faction a lobby-Random player (slot faction -1) actually rolled."""
    player = player_label(replay, chunk)
    if player not in cache:
        slot = replay.slot_for(chunk)
        faction = slot.faction if slot is not None else None
        if faction_overrides and player in faction_overrides:
            faction = faction_overrides[player]
        map_file = replay.header.metadata.map_file
        roster = data.hero_roster_for(map_file, faction) if faction is not None else []
        cache[player] = ReviveList(roster, data.hero_build_times) if roster else None
    return cache[player]


def _allegiance(options: int) -> str:
    """The target's permitted allegiance from the `Options` bits, as a word ("enemy"/"friendly"
    /"" for any) - enemy or neutral reads as enemy; ally-only as friendly (Edain mind-control)."""
    hostile = options & (_OPT_ENEMY | _OPT_NEUTRAL)
    ally = options & _OPT_ALLY
    if ally and not hostile:
        return "friendly "
    if hostile and not ally:
        return "enemy "
    return ""


def _target_phrase(
    order_type: int,
    options: int,
    position: tuple[float, float, float] | None,
    target: int | None,
) -> str:
    """How a special power is aimed, showing the raw target: at-location casts print the ground
    `Position` (x, y, z); at-object casts print the target ObjectId (with its allegiance); self /
    global casts carry no target. Order type gates it, with the `Options` bits as a fallback."""
    if order_type == 0x411 or options & _OPT_POS:
        if position is None:
            return " (at a location)"
        return f" at ({position[0]:.0f}, {position[1]:.0f}, {position[2]:.0f})"
    if order_type == 0x412 or options & _OPT_OBJECT:
        if not target:
            return " (on a target)"
        return f" on {_allegiance(options)}object #{target}"
    return ""  # 0x410 self / 0x456 global - no target


def _build_verb(code_name: str | None, build_commands: dict[str, frozenset[str]]) -> str:
    """The verb for a build order: "unpacks" when a template is reached only through a castle/camp
    unpack command, else "builds" - the default for foundation/dozer builds, mixed command sets,
    and templates with no button entry (wall pieces, castle-expansion pads)."""
    commands = build_commands.get(code_name, frozenset()) if code_name is not None else frozenset()
    if commands & _UNPACK_COMMANDS and not commands - _UNPACK_COMMANDS:
        return "unpacks"
    return "builds"


def _at_clause(position: tuple[float, float, float] | None) -> str:
    """The ` at (x, y)` placement clause for a build order (2-D, int-rounded; the z terrain height
    is dropped), or empty when the order carries no Position."""
    if position is None:
        return ""
    return f" at ({position[0]:.0f}, {position[1]:.0f})"


def _wall_span(chunk: ReplayChunk) -> str:
    """The ` from (x, y) to (x, y)` clause across a wall segment's two endpoint Positions (2-D,
    int-rounded), or empty when the endpoints are missing."""
    points = positions(chunk)
    if len(points) < 2:
        return ""
    a, b = points[0], points[1]
    return f" from ({a[0]:.0f}, {a[1]:.0f}) to ({b[0]:.0f}, {b[1]:.0f})"


def _base_clause(data: GameData, name: str | None, side: str | None) -> str:
    """When a built/unpacked template carries a CastleBehavior, the base layout the issuing
    player's faction gets (`" - unpacks the dunedain_outpost base"`), else nothing."""
    base = data.castle_base(name, side)
    return f" - unpacks the {base} base" if base else ""


def _describe(chunk: ReplayChunk, data: GameData, side: str | None = None) -> str | None:
    """The English clause for one content-bearing order, or None if it carries no static id
    (control/camera/selection, or an unmapped order type). `side` is the issuing player's
    faction Side token, used to name the base a castle/camp/outpost plot unpacks."""
    order = chunk.order_type
    ints = integer_arguments(chunk)

    if order == 0x417:  # recruit unit / buy upgrade, or (flag=True) fortress hero by slot
        if not ints:
            return None
        if first_bool(chunk):  # hero mode: the id is a command-slot, not a template
            return f"recruits a fortress hero (command slot {ints[0]})"
        return f"recruits {data.object_label(ints[0])}"

    if order in (0x419, 0x41A) and ints:  # placement build / mobile-builder construct
        name = data.object_name(ints[0])
        verb = _build_verb(name, data.build_commands)
        build_position = cast(
            "tuple[float, float, float] | None",
            first_argument(chunk, OrderArgumentType.Position),
        )
        location = _at_clause(build_position)
        return f"{verb} {data.object_label(ints[0])}{location}{_base_clause(data, name, side)}"

    if order == 0x43F and ints:  # unpack/build at a selected plot - no placement UI
        # Standard thing-template ids, same space as 0x419 (order_space_map.md `0x43F`).
        name = data.object_name(ints[0])
        label = data.label(name) if name is not None else f"<object id {ints[0]}?>"
        return f"{_build_verb(name, data.build_commands)} {label}{_base_clause(data, name, side)}"

    if order == 0x463 and ints:  # wall segment: a template raised between two endpoints
        return f"builds a wall segment: {data.object_label(ints[0])}{_wall_span(chunk)}"

    if order in POWER_ORDERS and ints:
        power = data.label(data.special_power(ints[0])) or f"special power {ints[0]}?"
        # The Options bitfield is never an id, so translation leaves it an int.
        options = ints[1] if len(ints) > 1 and isinstance(ints[1], int) else 0
        power_position = cast(
            "tuple[float, float, float] | None",
            first_argument(chunk, OrderArgumentType.Position),
        )
        power_target = cast("int | None", first_argument(chunk, OrderArgumentType.ObjectId))
        return f"uses {power}{_target_phrase(order, options, power_position, power_target)}"

    if order == 0x414 and len(ints) >= 2:  # spellbook power purchase - id is the 2nd integer
        science = data.label(data.science(ints[1])) or f"science {ints[1]}?"
        return f"acquires the spellbook power {science}"

    if order == 0x415 and ints:  # research an upgrade at a building
        upgrade = data.label(data.upgrade(ints[0])) or f"upgrade {ints[0]}?"
        return f"researches {upgrade}"

    if order == 0x457:  # toggle weapon set (bow<->sword etc.); target is a runtime unit
        return "switches weapon set"

    if order == 0x423:  # combine hordes (Edain horde-merge); arg is the target/primary horde
        combine_target = first_argument(chunk, OrderArgumentType.ObjectId)
        if combine_target:
            return f"combines hordes into object #{combine_target}"
        return "combines hordes"

    return None


@dataclass(slots=True)
class NarrationEvent:
    timecode: int
    seconds: float
    player: str
    text: str
    count: int = 1  # consecutive identical actions collapsed into one line

    @property
    def clock(self) -> str:
        return clock(self.seconds)


def player_label(replay: ReplayFile, chunk: ReplayChunk) -> str:
    slot = replay.slot_for(chunk)
    if slot is None:
        return f"#{chunk.number}"
    return slot.human_name or (
        slot.computer_difficulty.name if slot.computer_difficulty else f"#{chunk.number}"
    )


def narrate(replay: ReplayFile, data: GameData) -> list[NarrationEvent]:
    """Every content-bearing order as a `NarrationEvent`, in replay order, with consecutive
    identical actions by the same player collapsed (`recruits 3x Orc Warriors`).

    Hero recruits (`0x417` flag=True) resolve to hero names through each player's `ReviveList`
    (heroes.py); the flag=True `0x418` cancels feed the same list (a cancelled hero never
    fields) without narrating. An unresolvable slot keeps the generic command-slot line."""
    spf = replay.seconds_per_frame
    events: list[NarrationEvent] = []
    revives: dict[str, ReviveList | None] = {}
    for chunk in replay.chunks:
        slot = replay.slot_for(chunk)
        side = data.faction_side(slot.faction) if slot is not None else None
        text = _describe(chunk, data, side)
        if chunk.order_type in (0x417, 0x418) and first_bool(chunk):
            ints = integer_arguments(chunk)
            resolver = revive_resolver(revives, replay, chunk, data)
            if ints and resolver is not None:
                hero_slot = ints[0]
                if chunk.order_type == 0x417:
                    # A translated replay already carries the resolved hero name in the id slot.
                    name = (
                        hero_slot
                        if isinstance(hero_slot, str)
                        else resolver.recruit(chunk.timecode * spf, hero_slot)
                    )
                    if name is not None:
                        text = f"recruits the hero {data.label(name)}"
                elif isinstance(hero_slot, int):
                    resolver.cancel(chunk.timecode * spf, hero_slot)
        if text is None:
            continue
        player = player_label(replay, chunk)
        last = events[-1] if events else None
        if last is not None and last.player == player and last.text == text:
            last.count += 1
            continue
        events.append(NarrationEvent(chunk.timecode, chunk.timecode * spf, player, text))
    return events


def render(replay: ReplayFile, data: GameData) -> Iterator[str]:
    """The full narration as text lines: a header (game, map, duration, players and their
    factions) followed by the timecoded event log."""
    header = replay.header
    duration = header.end_time - header.start_time
    yield f"{header.game_type.name} replay - {header.metadata.map_file}"
    yield f"Duration: {duration} ({header.num_timecodes} frames)"
    yield "Players:"
    for slot in header.metadata.players:
        faction = data.faction_label(slot.faction)
        yield f"  {slot.human_name}  [{faction}]  (faction id {slot.faction}, team {slot.team})"
    yield ""

    for event in narrate(replay, data):
        times = f" x{event.count}" if event.count > 1 else ""
        yield f"[{event.clock}] {event.player}: {event.text}{times}"
