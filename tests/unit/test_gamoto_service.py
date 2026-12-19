# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from bcsfe.core.game.gamoto.base_materials import Material
from bcsfe.core.game.gamoto.ototo import Cannon, Cannons
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.gamoto import GamotoCatalog, GamotoService


@pytest.fixture
def cat():
    return GamotoCatalog(
        engineers_max=5, material_names=["a", "b"],
        gamatoto_xp_needed=[100, 300, 700, 1500], gamatoto_max_level=4,
        shrine_boundaries=[10, 30, 60],
        cannon_names={0: "기본", 1: "슬로우"},
        cannon_max={(0, 0): 10, (1, 0): 20, (1, 1): 5, (1, 2): 5},
    )


@pytest.fixture
def svc(opened):
    s = opened.save
    s.ototo.base_materials.materials = [Material(0), Material(0)]
    s.ototo.cannons = Cannons({0: Cannon(3, [0]), 1: Cannon(0, [0, 0, 0])}, [])
    return GamotoService(opened)


def test_engineers_limit_and_undo(svc, opened, cat):
    assert svc.set_engineers(5, cat) == 1 and svc.engineers() == 5
    with pytest.raises(StudioError):
        svc.set_engineers(6, cat)
    opened.tracker.undo()
    assert svc.engineers() == 0


def test_materials(svc):
    assert svc.set_materials({0: 7, 1: 9}) == 2 and svc.materials() == [7, 9]
    with pytest.raises(StudioError):
        svc.set_materials({5: 1})


def test_gamatoto_level_xp(svc, cat):
    assert svc.gamatoto_level(0, cat) == 1 and svc.gamatoto_level(100, cat) == 2
    assert svc.gamatoto_level(10**6, cat) == 4
    svc.set_gamatoto_level(3, cat)
    assert svc.gamatoto_xp() == 300      # upstream get_xp_from_level quirk, kept
    with pytest.raises(StudioError):
        svc.set_gamatoto_level(9, cat)
    svc.set_gamatoto_xp(5)
    assert svc.gamatoto_xp() == 5


def test_shrine(svc, opened, cat):
    svc.set_shrine_level(3, cat)
    assert svc.shrine_xp() == 30 and opened.save.cat_shrine.dialogs == 2
    svc.set_shrine_xp(0, cat)
    assert opened.save.cat_shrine.dialogs == 0
    svc.set_shrine_visible(False)
    assert not svc.shrine_visible()
    svc.set_shrine_visible(True)
    assert svc.shrine_visible()
    with pytest.raises(StudioError):
        svc.set_shrine_xp(61, cat)


def test_cannon_levels_and_development(svc, cat):
    svc.set_cannon(1, cat, development=2)
    assert svc.cannons()[1][0] == 2
    svc.set_cannon(1, cat, levels=[20, 5, 3])
    dev, lv = svc.cannons()[1]
    assert dev == 3 and lv == [20, 5, 3]            # stored part 0 = 19
    assert svc.save.ototo.cannons.cannons[1].levels[0] == 19
    with pytest.raises(StudioError):
        svc.set_cannon(1, cat, levels=[21, 0, 0])
    with pytest.raises(StudioError):
        svc.set_cannon(0, cat, development=1)
    with pytest.raises(StudioError):
        svc.set_cannon(9, cat, development=1)
