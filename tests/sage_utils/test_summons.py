"""`summon_tree` / `summoned_units`: eggs opened, hordes unpacked, effects told apart."""

import sage_ini.model.definitions  # noqa: F401  (register classes)
from sage_ini.model.game import Game
from sage_ini.parser.blockparser import parse
from sage_utils.views import SummonedUnit, summon_tree, summoned_units

FIXTURE = """
Object Scout
  KindOf = SELECTABLE INFANTRY
  DisplayName = OBJECT:Scout
  Behavior = LifetimeUpdate ModuleTag_Life
    MinLifetime = 60000
    MaxLifetime = 60000
  End
End
Object ScoutHorde
  KindOf = SELECTABLE HORDE
  DisplayName = OBJECT:Scout
  Behavior = HordeContain ModuleTag_Horde
    InitialPayload = Scout 1
  End
End
Object Captain
  KindOf = SELECTABLE HERO
  DisplayName = OBJECT:Captain
End
Object Rider
  KindOf = SELECTABLE CAVALRY
  DisplayName = OBJECT:Rider
End
Object Skeleton
  KindOf = SELECTABLE
  DisplayName = OBJECT:Skeleton
End
Object SkeletonArcher
  KindOf = SELECTABLE
  DisplayName = OBJECT:SkeletonArcher
End
Object Ping
  KindOf = INERT UNATTACKABLE
  Behavior = LifetimeUpdate ModuleTag_Life
    MinLifetime = 1000
    MaxLifetime = 1000
  End
End
Object Dragon
  KindOf = SELECTABLE MONSTER
  DisplayName = OBJECT:Dragon
  Behavior = LifetimeUpdate ModuleTag_Life
    MinLifetime = 90000
    MaxLifetime = 90000
  End
  Behavior = CreateObjectDie ModuleTag_Hoard
    CreationList = OCL_Hoard
  End
End
Object Gold
  KindOf = SELECTABLE
  DisplayName = OBJECT:Gold
End
ObjectCreationList OCL_Hoard
  CreateObject
    ObjectNames = Gold
  End
End
Object UpgradeEgg
  KindOf = INERT UNATTACKABLE
  Behavior = DeletionUpdate ModuleTag_Hatch
    MinLifetime = 1000
    MaxLifetime = 1000
  End
  Behavior = ObjectCreationUpgrade ModuleTag_Spawn
    TriggeredBy = Upgrade_Always
    ThingToSpawn = Rider
  End
End
Object DeathEgg
  KindOf = INERT UNATTACKABLE
  Behavior = LifetimeUpdate ModuleTag_Life
    MinLifetime = 0
    MaxLifetime = 0
  End
  Behavior = CreateObjectDie ModuleTag_Hatch
    CreationList = OCL_Hatch
  End
End
ObjectCreationList OCL_Hatch
  CreateObject
    ObjectNames = UpgradeEgg
    Count = 2
  End
End
Object Spawner
  KindOf = INERT UNATTACKABLE
  Behavior = DeletionUpdate ModuleTag_Gone
    MinLifetime = 5000
    MaxLifetime = 5000
  End
  Behavior = SpawnBehavior ModuleTag_Spawn
    SpawnNumber = 4
    SpawnTemplateName = Skeleton
  End
End
Object StandingSpawner
  KindOf = STRUCTURE UNATTACKABLE
  Behavior = SpawnBehavior ModuleTag_Spawn
    SpawnNumber = 1
    SpawnTemplateName = Dragon
  End
End
Object Lair
  KindOf = STRUCTURE UNATTACKABLE
  DisplayName = OBJECT:Lair
  Behavior = SpawnBehavior ModuleTag_Spawn
    SpawnNumber = 1
    SpawnTemplateName = Dragon
  End
End
ObjectCreationList OCL_Standing
  CreateObject
    ObjectNames = StandingSpawner
  End
  CreateObject
    ObjectNames = Lair
  End
End
Object Camp
  KindOf = SELECTABLE STRUCTURE
  DisplayName = OBJECT:Camp
End
ModifierList FortifyCamp
  Category = SPELL
  Duration = 1000
End
Weapon FortifyWeapon
  AttackRange = 50.0
  AttributeModifierNugget
    AttributeModifier = FortifyCamp
    Radius = 42
    SpecialObjectFilter = ANY +Camp +STRUCTURE ALLIES
  End
End
Object FortifyPing
  KindOf = INERT UNATTACKABLE
  Behavior = LifetimeUpdate ModuleTag_Life
    MinLifetime = 0
    MaxLifetime = 0
  End
  Behavior = SlowDeathBehavior ModuleTag_Hatch
    DestructionDelay = 0
    Weapon = FINAL FortifyWeapon
  End
End
ObjectCreationList OCL_Fortify
  CreateObject
    ObjectNames = FortifyPing
  End
End
ObjectCreationList OCL_Summon
  CreateObject
    ObjectNames = ScoutHorde
    Count = 6
  End
  CreateObject
    ObjectNames = Captain
  End
  CreateObject
    ObjectNames = Ping
  End
End
ObjectCreationList OCL_Eggs
  CreateObject
    ObjectNames = DeathEgg
    Count = 3
  End
  CreateObject
    ObjectNames = Spawner
  End
End
ObjectCreationList OCL_Random
  CreateObject
    ObjectNames = Skeleton SkeletonArcher
    Count = 5
  End
  CreateObject
    ObjectNames = Skeleton SkeletonArcher
    Count = 5
  End
  CreateObject
    ObjectNames = Dragon
    RequiredUpgrades = Upgrade_Level_5
  End
End
"""


def _game() -> Game:
    game = Game()
    result = parse(FIXTURE, file="t.ini")
    assert not result.diagnostics
    game.load_document(result.document)
    return game


def test_hordes_carry_members_and_effects_are_marked():
    game = _game()
    tree = summon_tree(game, game.objectcreationlists["OCL_Summon"])
    assert [(n.name, n.count, n.role) for n in tree] == [
        ("ScoutHorde", 6, "horde"),
        ("Captain", 1, "unit"),
        ("Ping", 1, "effect"),
    ]
    # The horde has no timer of its own; its members' is the summon's.
    assert tree[0].members == (("Scout", 1),)
    assert tree[0].lifetime == 60
    assert summoned_units(tree) == [
        SummonedUnit(("ScoutHorde",), 6, "horde", (("Scout", 1),), 60.0),
        SummonedUnit(("Captain",), 1, "unit"),
    ]


def test_eggs_open_through_death_upgrade_and_spawn_hatches():
    game = _game()
    tree = summon_tree(game, game.objectcreationlists["OCL_Eggs"])
    death, spawner = tree
    assert (death.role, death.count) == ("egg", 3)
    [upgrade_egg] = death.children
    assert (upgrade_egg.name, upgrade_egg.role, upgrade_egg.count) == ("UpgradeEgg", "egg", 2)
    [rider] = upgrade_egg.children
    assert (rider.name, rider.requires) == ("Rider", ("Upgrade_Always",))
    assert rider.source == "UpgradeEgg ObjectCreationUpgrade ModuleTag_Spawn"
    assert spawner.role == "egg"
    # Counts multiply through every egg: 3 death eggs x 2 upgrade eggs x 1 rider.
    assert summoned_units(tree) == [
        SummonedUnit(("Rider",), 6, "unit", requires=("Upgrade_Always",)),
        SummonedUnit(("Skeleton",), 4, "unit"),
    ]


def test_random_picks_merge_and_a_selectable_unit_is_never_an_egg():
    game = _game()
    tree = summon_tree(game, game.objectcreationlists["OCL_Random"])
    assert tree[0].role == "choice"
    assert [c.name for c in tree[0].children] == ["Skeleton", "SkeletonArcher"]
    # A selectable unit with a timer and a death OCL is a unit that drops something, not an egg.
    assert (tree[2].role, tree[2].requires) == ("unit", ("Upgrade_Level_5",))
    assert summoned_units(tree) == [
        SummonedUnit(("Skeleton", "SkeletonArcher"), 10, "unit"),
        SummonedUnit(("Dragon",), 1, "unit", lifetime=90.0, requires=("Upgrade_Level_5",)),
    ]


def test_an_unnamed_spawner_that_stays_hatches_its_spawn():
    game = _game()
    spawner, lair = summon_tree(game, game.objectcreationlists["OCL_Standing"])
    assert spawner.role == "egg"
    assert [(c.name, c.source) for c in spawner.children] == [
        ("Dragon", "StandingSpawner SpawnBehavior ModuleTag_Spawn")
    ]
    # A named spawner is something the player sees: a lair, not a placeholder.
    assert lair.role == "unit"
    assert summoned_units([spawner]) == [SummonedUnit(("Dragon",), 1, "unit", lifetime=90.0)]


def test_an_effect_links_the_objects_its_weapon_names():
    [ping] = summon_tree(_game(), _game().objectcreationlists["OCL_Fortify"])
    # The death weapon's filter names the camp; the KindOf flag beside it is no link.
    assert (ping.role, ping.targets) == ("effect", ("Camp",))
    assert summoned_units([ping]) == []


def test_a_missing_ocl_summons_nothing():
    assert summon_tree(_game(), None) == []
