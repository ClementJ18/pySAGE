"""`weapon_set_view`: a `Weapon = PRIMARY None` slot is an empty slot, not a weapon."""

import sage_ini.model.definitions  # noqa: F401  (register classes)
from sage_ini.model.game import Game
from sage_ini.parser.blockparser import parse
from sage_utils.views.weapons import weapon_set_view

FIXTURE = """
Weapon Bow
  AttackRange = 300
End
Object Tower
  WeaponSet
    Conditions = None
    Weapon = PRIMARY None
  End
  WeaponSet
    Conditions = PLAYER_UPGRADE
    Weapon = PRIMARY Bow
  End
End
"""


def _game() -> Game:
    game = Game()
    result = parse(FIXTURE, file="t.ini")
    assert not result.diagnostics
    game.load_document(result.document)
    return game


def test_none_weapon_slot_is_skipped():
    default, upgraded = _game().objects["Tower"].WeaponSet
    assert weapon_set_view(default) == []
    assert [w["name"] for w in weapon_set_view(upgraded)] == ["Bow"]
