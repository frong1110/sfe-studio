# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from bcsfe_studio.service.core_config import BY_NAME, SETTINGS, CoreConfigService
from bcsfe_studio.service.errors import StudioError


@pytest.fixture
def svc(core):
    s = CoreConfigService()
    before = {x.name: s.get(x.name) for x in SETTINGS}
    yield s
    for name, v in before.items():
        s.set(name, v)


def test_every_exposed_key_exists_and_has_default(core, svc):
    for spec in SETTINGS:
        assert core.ConfigKey[spec.name] is not None
        assert svc.get(spec.name) is not None and svc.default(spec.name) is not None


def test_bool_set_reset_and_persist(svc, core):
    assert svc.set("DISABLE_MAXES", True) is True
    assert svc.set("DISABLE_MAXES", True) is False        # unchanged
    assert core.core_data.config.get_bool(core.ConfigKey.DISABLE_MAXES) is True
    assert svc.reset("DISABLE_MAXES") is True and svc.get("DISABLE_MAXES") is False
    with pytest.raises(StudioError):
        svc.set("DISABLE_MAXES", "yes")


def test_int_range(svc):
    assert svc.set("MAX_REQUEST_TIMEOUT", 45)
    for bad in (0, 601, "x", None):
        with pytest.raises(StudioError):
            svc.set("MAX_REQUEST_TIMEOUT", bad)
    assert svc.get("MAX_REQUEST_TIMEOUT") == 45


def test_repo_requires_https(svc):
    with pytest.raises(StudioError):
        svc.set("GAME_DATA_REPO", "http://example.com/metadata.json")
    assert svc.set("GAME_DATA_REPO", " https://example.com/metadata.json ")
    assert svc.get("GAME_DATA_REPO") == "https://example.com/metadata.json"


def test_unknown_key_rejected(svc):
    assert "IGNORE_PARSE_ERROR" not in BY_NAME            # deliberately not exposed
    with pytest.raises(StudioError):
        svc._key("IGNORE_PARSE_ERROR")
