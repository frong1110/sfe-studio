# SPDX-License-Identifier: GPL-3.0-or-later
"""Real game-data path (network). Opt-in: SFE_INTEGRATION=1 pytest tests/contract -k game_data."""

import os

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("SFE_INTEGRATION") != "1",
                                reason="network test; set SFE_INTEGRATION=1")


def test_catalog_from_real_game_data(core):
    from bcsfe.core.game.catbase.cat import Cat
    from bcsfe_studio.service.features.cats import load_core_catalog

    sf = core.SaveFile(cc=core.CountryCode("kr"), gv=core.GameVersion(150000))
    sf.cats.cats = [Cat.init(i) for i in range(10)]
    for c in sf.cats.cats:
        c.talents = []
    cat = load_core_catalog(sf)
    assert cat.has_names and cat.has_stats
    assert cat.meta[0].names[0] and cat.meta[0].rarity == 0 and cat.meta[0].max_base >= 20
