# SPDX-License-Identifier: GPL-3.0-or-later
from bcsfe_studio import i18n


def test_ko_en_have_same_keys():
    ko, en = i18n.load("ko"), i18n.load("en")
    assert set(ko) == set(en)


def test_fallback_to_en_then_key():
    i18n.set_language("ko")
    assert i18n.tr("nav.dashboard") == "대시보드"
    assert i18n.tr("no.such.key") == "no.such.key"  # never raises


def test_unknown_language_falls_back():
    i18n.set_language("xx")
    assert i18n.current_language() == "en"
    i18n.set_language("ko")


def test_format_and_bad_placeholders():
    assert "Phase 2" in i18n.tr("page.coming", phase="Phase 2")
    assert i18n.tr("page.coming")  # missing kwarg: returns raw text, no exception


def test_placeholders_match_between_languages():
    import re

    ko, en = i18n.load("ko"), i18n.load("en")
    ph = lambda s: set(re.findall(r"\{(\w+)\}", s))  # noqa: E731
    assert [k for k in ko if ph(ko[k]) != ph(en[k])] == []


def test_error_and_change_label_keys_exist():
    """Keys passed to StudioError(...) and to Composite(...) labels must be translated."""
    import pathlib
    import re

    ko = i18n.load("ko")
    src = pathlib.Path(__file__).resolve().parents[2] / "src" / "bcsfe_studio"
    missing = set()
    for p in src.rglob("*.py"):
        t = p.read_text(encoding="utf-8")
        for rx in (r"""StudioError\(\s*["']([\w.]+)["']""", r"""Composite\(\s*["']([a-z_]+\.[\w.]+)["']"""):
            missing |= {k for k in re.findall(rx, t) if k not in ko}
    assert missing == set()


def test_ko_uses_official_game_terms():
    """Terms checked against KR game data (16.0.0): the in-game names, not translations."""
    ko = i18n.load("ko")
    text = "\n".join(ko.values())
    for wrong in ("고양이 캔", "냥코 캔", "와일드캣 슬롯", "냥코 스크래처", "통솔력"):
        assert wrong not in text, wrong
    assert ko["currency.catfood"] == "고양이 통조림" and ko["currency.leadership"] == "리더십"
