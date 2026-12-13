"""How a player reaches gated content: the upgrade behind a hidden button, where that upgrade
comes from, the button a unit presses by itself, and the units that turn into a form."""

import sage_ini.model.definitions  # noqa: F401  (register classes)
from sage_ini.model.game import Game
from sage_ini.parser.blockparser import parse
from sage_utils.factiongraph.powers import resolve_power
from sage_utils.views import (
    UpgradeSource,
    button_unlock,
    describe_unlock,
    form_buttons,
    power_grants,
    transform_sources,
    upgrade_sources,
    upgrade_transforms,
)

# A wizard the spellbook turns white (hidden button, pressed by itself), a fallen form behind a
# researched upgrade (greyed out, pressed by hand), and an internal copy of the wizard that must
# not show twice.
FIXTURE = """
Upgrade Upgrade_White
End
Upgrade Upgrade_Fallen
  DisplayName = UPGRADE:Fallen
End
SpecialPower SpellBookWhite
End
SpecialPower SpecialAbilityBecomeWhite
End
SpecialPower SpecialAbilityBecomeFallen
End
CommandButton Command_SpellBookWhite
  Command = SPELL_BOOK
  SpecialPower = SpellBookWhite
  TextLabel = CONTROLBAR:SpellWhite
End
CommandButton Command_SpellBookOrphan
  Command = SPELL_BOOK
  SpecialPower = SpellBookWhite
  TextLabel = CONTROLBAR:Orphan
End
CommandButton Command_BecomeWhite
  Command = SPECIAL_POWER
  SpecialPower = SpecialAbilityBecomeWhite
  TextLabel = CONTROLBAR:BecomeWhite
  Options = NEED_UPGRADE HIDE_WHILE_DISABLED
  NeededUpgrade = Upgrade_White
End
CommandButton Command_BecomeFallen
  Command = SPECIAL_POWER
  SpecialPower = SpecialAbilityBecomeFallen
  TextLabel = CONTROLBAR:Fall
  Options = NEED_UPGRADE
  NeededUpgrade = Upgrade_Fallen
End
CommandButton Command_ResearchFallen
  Command = PLAYER_UPGRADE
  Upgrade = Upgrade_Fallen
  TextLabel = CONTROLBAR:DarkArts
End
CommandButton Command_Stop
  Command = STOP
End
CommandSet SpellBookCommandSet
  1 = Command_SpellBookWhite
End
CommandSet WizardCommandSet
  1 = Command_BecomeWhite
  2 = Command_BecomeFallen
  3 = Command_Stop
End
CommandSet TowerCommandSet
  1 = Command_ResearchFallen
End
CommandSet StopOnlyCommandSet
  1 = Command_Stop
End
Object SpellBook
  CommandSet = SpellBookCommandSet
  Behavior = PlayerUpgradeSpecialPower ModuleTag_White
    SpecialPowerTemplate = SpellBookWhite
    UpgradeName = Upgrade_White
  End
End
Object Tower
  DisplayName = OBJECT:Tower
  CommandSet = TowerCommandSet
End
Object WizardWhite
  DisplayName = OBJECT:WizardWhite
End
Object WizardFallen
  DisplayName = OBJECT:WizardFallen
End
Object Wizard
  DisplayName = OBJECT:Wizard
  CommandSet = WizardCommandSet
  Behavior = ToggleMountedSpecialAbilityUpdate ModuleTag_White
    SpecialPowerTemplate = SpecialAbilityBecomeWhite
    MountedTemplate = WizardWhite
  End
  Behavior = ToggleMountedSpecialAbilityUpdate ModuleTag_Fallen
    SpecialPowerTemplate = SpecialAbilityBecomeFallen
    MountedTemplate = WizardFallen
  End
  Behavior = DoCommandUpgrade ModuleTag_AutoWhite
    TriggeredBy = Upgrade_White
    GetUpgradeCommandButtonName = Command_BecomeWhite
  End
End
ChildObject WizardCopy Wizard
End
ChildObject WizardNoButtons Wizard
  CommandSet = StopOnlyCommandSet
End
ChildObject WizardSilenced Wizard
  Behavior = DoCommandUpgrade ModuleTag_AutoWhite
  End
End
"""


STRINGS = {
    "CONTROLBAR:SpellWhite": "White Wizard",
    "CONTROLBAR:Orphan": "Orphan",
    "CONTROLBAR:BecomeWhite": "Become White",
    "CONTROLBAR:Fall": "Fall",
    "CONTROLBAR:DarkArts": "Dark Arts",
    "UPGRADE:Fallen": "Fallen",
    "OBJECT:Tower": "Dark Tower",
    "OBJECT:WizardWhite": "White Wizard",
    "OBJECT:WizardFallen": "Fallen Wizard",
    "OBJECT:Wizard": "Grey Wizard",
}


def _game(extra: str = "") -> Game:
    game = Game()
    result = parse(FIXTURE + extra, file="t.ini")
    assert not result.diagnostics
    game.load_document(result.document)
    game.strings.update(STRINGS)
    return game


def test_a_spellbook_unlocked_button_says_where_and_that_it_fires_itself():
    game = _game()
    unlock = button_unlock(game, game.objects["Wizard"], "Command_BecomeWhite")
    assert unlock is not None
    assert unlock.hidden
    # The orphan spellbook button sits in no command set, so it is no way in.
    assert unlock.needed == [
        ("Upgrade_White", "Upgrade_White", [UpgradeSource("spellbook", "White Wizard")])
    ]
    assert [name for name, _label, _sources in unlock.auto] == ["Upgrade_White"]
    assert describe_unlock(game, unlock) == [
        'Hidden in game until you cast the spellbook power "White Wizard".',
        "It then fires by itself - nothing to click.",
    ]


def test_a_researched_unlock_names_the_building_and_stays_manual():
    game = _game()
    unlock = button_unlock(game, game.objects["Wizard"], "Command_BecomeFallen")
    assert unlock is not None
    assert not unlock.hidden
    assert unlock.auto == []
    assert describe_unlock(game, unlock) == [
        'Greyed out until you research "Dark Arts" at Dark Tower.'
    ]


def test_an_ungated_button_has_no_unlock():
    game = _game()
    assert button_unlock(game, game.objects["Wizard"], "Command_Stop") is None


def test_a_redeclared_module_tag_silences_the_parents_auto_press():
    game = _game()
    unlock = button_unlock(game, game.objects["WizardSilenced"], "Command_BecomeWhite")
    assert unlock is not None
    assert unlock.auto == []


def test_upgrade_sources_include_the_rank_that_grants_it():
    game = _game(
        """
ExperienceLevel WizardLevel5
  TargetNames = Wizard
  RequiredExperience = 500
  Rank = 5
  Upgrades = Upgrade_Fallen
End
"""
    )
    sources = upgrade_sources(game, "Upgrade_Fallen", game.objects["Wizard"])
    assert [source.kind for source in sources] == ["research", "rank"]
    assert sources[1].rank == 5


def test_transform_sources_lead_back_to_the_unit_that_changes():
    game = _game()
    sources = transform_sources(game, "WizardWhite")
    # The copy shares the wizard's name and button and the buttonless child can never press it.
    assert [(s.obj, s.button, s.label) for s in sources] == [
        ("Wizard", "Command_BecomeWhite", "Become White")
    ]
    assert sources[0].unlock is not None and sources[0].unlock.hidden
    assert transform_sources(game, "Wizard") == []


def test_form_buttons_and_the_spellbook_forms():
    game = _game()
    assert form_buttons(game, game.objects["Wizard"]) == [
        ("WizardWhite", "Command_BecomeWhite"),
        ("WizardFallen", "Command_BecomeFallen"),
    ]
    assert power_grants(game, "SpellBookWhite") == ["Upgrade_White"]
    assert upgrade_transforms(game, "Upgrade_White") == ["WizardWhite"]
    power = resolve_power(game, game.objects["SpellBook"], "SpellBookWhite", "White Wizard")
    assert power.transforms_into == [("WizardWhite", "White Wizard")]
    assert power.kind == "transform"
