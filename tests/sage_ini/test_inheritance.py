"""The modules and draws a `ChildObject` ends up with, as the engine assembles them."""

import pytest

from sage_ini.loader import load_game
from sage_ini.model.inheritance import inherited_modules, object_draws, object_modules

_INI = """
Object Parent
    Draw = W3DScriptedModelDraw ModuleTag_Draw
        DefaultModelConditionState
            Model = ParentModel
        End
    End
    Draw = W3DScriptedModelDraw ModuleTag_Floor
        DefaultModelConditionState
            Model = FloorModel
        End
    End
    Body = ActiveBody ModuleTag_Body
        MaxHealth = 100
    End
    Behavior = LifetimeUpdate ModuleTag_Life
        MinLifetime = 1
        MaxLifetime = 1
    End
    Behavior = SlavedUpdate ModuleTag_Slave
    End
End

ChildObject Redeclarer Parent
    Draw = W3DScriptedModelDraw ModuleTag_Draw
        DefaultModelConditionState
            Model = ChildModel
        End
    End
    Body = ActiveBody ModuleTag_Body
        MaxHealth = 200
    End
    Behavior = StealthUpdate ModuleTag_Own
    End
End

ChildObject GrandChild Redeclarer
End

ChildObject Editor Parent
    RemoveModule ModuleTag_Slave
    ReplaceModule ModuleTag_Life
        Behavior = LifetimeUpdate ModuleTag_Life2
            MinLifetime = 5
            MaxLifetime = 5
        End
    End
    AddModule
        Behavior = StealthUpdate ModuleTag_Added
        End
    End
End
"""


@pytest.fixture(scope="module")
def game(tmp_path_factory):
    root = tmp_path_factory.mktemp("mod")
    ini = root / "data" / "ini" / "object" / "inherited.ini"
    ini.parent.mkdir(parents=True)
    ini.write_text(_INI, encoding="utf-8")
    return load_game(root).game


def _tags(modules) -> list[str]:
    return [module.tag for module in modules]


def _models(draws) -> list[str]:
    return [str(draw.DefaultModelConditionState[0].Model[0]).split()[0] for draw in draws]


def test_a_redeclared_draw_takes_the_inherited_ones_place(game):
    child = game.objects["Redeclarer"]
    assert _models(object_draws(child)) == ["ChildModel", "FloorModel"]
    assert _models(object_draws(game.objects["GrandChild"])) == ["ChildModel", "FloorModel"]


def test_a_redeclared_module_replaces_the_inherited_one(game):
    modules = object_modules(game.objects["Redeclarer"])
    assert _tags(modules) == [
        "ModuleTag_Body",
        "ModuleTag_Life",
        "ModuleTag_Slave",
        "ModuleTag_Own",
    ]
    assert modules[0] in game.objects["Redeclarer"].modules


def test_removed_replaced_and_added_modules_are_applied(game):
    tags = _tags(object_modules(game.objects["Editor"]))
    assert tags == ["ModuleTag_Body", "ModuleTag_Life2", "ModuleTag_Added"]


def test_inherited_modules_lists_the_objects_own_first(game):
    tags = _tags(inherited_modules(game.objects["Redeclarer"]))
    assert tags == ["ModuleTag_Body", "ModuleTag_Own", "ModuleTag_Life", "ModuleTag_Slave"]


def test_no_object_has_no_modules():
    assert list(inherited_modules(None)) == []
    assert object_draws(None) == []
