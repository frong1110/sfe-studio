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
