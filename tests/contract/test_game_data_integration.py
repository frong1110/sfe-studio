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


@pytest.fixture(scope="module")
def kr16(core):
    """Download the real KR 16.0.0 pack once through the Studio service (needs network)."""
    from bcsfe.core.game.catbase.cat import Cat
    from bcsfe_studio.service import game_data as gd

    meta = gd.fetch_metadata()
    kr = next(a for a in gd.available(meta) if a.cc == "kr")
    assert "16.0.0" in kr.versions
    pack = gd.download("kr", "16.0.0", meta=meta)
    assert pack.size > 1_000_000
    sf = core.SaveFile(cc=core.CountryCode("kr"), gv=core.GameVersion(160000))
    sf.cats.cats = [Cat.init(i) for i in range(10)]
    for c in sf.cats.cats:
        c.talents = []
    return gd, sf


def test_download_listed_and_matches_save(kr16):
    gd, sf = kr16
    assert gd.used_for("kr", 160000) == ("16.0.0", True)
    assert gd.used_for("kr", 159999) == ("16.0.0", False)
    assert any(p.cc == "kr" and p.version == "16.0.0" for p in gd.downloaded())


def test_all_loaders_with_16_0_0(kr16):
    _gd, sf = kr16
    from bcsfe_studio.service.features import gamoto, items, maps, misc_data, special_stages, story
    from bcsfe_studio.service.features.cats import load_core_catalog

    cat = load_core_catalog(sf)
    assert cat.has_names and cat.has_stats and cat.meta[0].names[0]
    names = story.load_story_names(sf)
    assert len(names["chapters"]) == 9 and names["stages"].get(0)
    assert names["treasure"]
    g = story.load_treasure_groups(sf, 0)["groups"]
    assert g and all(isinstance(ids, list) for _n, ids in g)
    cp = maps.load_map_catalog(sf, maps.BY_KEY["gauntlet"])
    assert cp.names
    gc = gamoto.load_gamoto_catalog(sf)
    assert gc.gamatoto_xp_needed and gc.shrine_boundaries and gc.cannon_names
    assert misc_data.load_medal_names(sf)
    assert misc_data.load_rank_gifts(sf)
    assert misc_data.load_enemy_info(sf)["names"]
    assert special_stages.load_aku_names(sf)
    sf.missions.clear_states = {k: 0 for k in range(0, 40)}
    assert isinstance(misc_data.load_missions(sf), list)
    sf.catamins, sf.catseyes = [0] * 3, [0] * 3
    nm = items.load_names(sf)
    assert len(nm["catamins"]) == 3 and not nm["catamins"][0].startswith("#")
    sc = misc_data.load_scheme_items(sf)
    assert sc and all(t and "%@" not in t for _i, t in sc)
    bn = items.load_battle_names(sf)
    assert len(bn) == 6 and not bn[0].startswith("#")
