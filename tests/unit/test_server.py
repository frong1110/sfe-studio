# SPDX-License-Identifier: GPL-3.0-or-later
"""Server features, tested ONLY against tests/support/mock_server.py (never a real server)."""

import logging
from types import SimpleNamespace

import pytest

from bcsfe_studio.service import server as srv
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.features.event_tickets import (
    EventTicketService,
    TicketRow,
    build_rows,
    load_event_tickets,
)
from bcsfe_studio.service.json_io import export_dict
from bcsfe_studio.service.server import ServerGate, ServerService
from tests.support import mock_server as ms


class FakeSettings:
    def __init__(self, enabled=False, consent=0):
        self.v = {"server_enabled": enabled, "server_consent": consent}

    def get(self, k):
        return self.v[k]

    def set(self, k, v):
        self.v[k] = v


@pytest.fixture
def mock(monkeypatch):
    return ms.MockServer().install(monkeypatch)


@pytest.fixture
def svc(core, session, tmp_path):
    sf = core.SaveFile(cc=core.CountryCode("en"), gv=core.GameVersion(150000))
    sf.inquiry_code = "OLDIQ12345"
    sf.password_refresh_token = "OLDREFRESHTOKEN"
    p = tmp_path / "SAVE_DATA"
    p.write_bytes(sf.to_data().data)
    session.open(p)
    return ServerService(session, ServerGate(FakeSettings(True, srv.CONSENT_VERSION)))


# --- gate ---------------------------------------------------------------------------------------
def test_disabled_by_default_sends_nothing(core, session, tmp_path, mock):
    sf = core.SaveFile(cc=core.CountryCode("en"), gv=core.GameVersion(150000))
    p = tmp_path / "S"
    p.write_bytes(sf.to_data().data)
    session.open(p)
    for settings in (FakeSettings(), FakeSettings(True, 0), FakeSettings(False, 1)):
        s = ServerService(session, ServerGate(settings))
        with pytest.raises(StudioError) as e:
            s.prepare()
        assert e.value.message_key == "server.error.disabled"
    assert mock.requests == []


def test_grant_and_revoke(core):
    st = FakeSettings()
    g = ServerGate(st)
    assert not g.policy().allowed
    g.grant()
    assert g.policy().allowed
    g.revoke()
    assert not g.policy().allowed and st.v["server_consent"] == srv.CONSENT_VERSION


# --- save upload ---------------------------------------------------------------------------------
def test_upload_save_flow_and_tracked_apply(svc, session, mock, caplog):
    caplog.set_level(logging.DEBUG)
    work = svc.prepare()
    assert work is not session.save                       # operates on a copy
    result = srv.op_upload_save(work)
    assert (result.transfer_code, result.confirmation_code) == (ms.TRANSFER_CODE, ms.PIN)
    assert mock.hosts() <= ms.KNOWN_HOSTS and mock.uploads == 1
    assert session.save.inquiry_code == "OLDIQ12345"      # live save untouched until apply
    assert not session.modified
    assert svc.apply(work, "server.upload") > 0
    assert session.modified and any("_bcsfe:auth_token" in x for x in session.save.order_ids)
    session.tracker.undo()
    assert not any("_bcsfe:auth_token" in x for x in session.save.order_ids)
    assert not session.modified


def test_failed_upload_leaves_live_save_untouched(svc, session, mock):
    mock.fail.add("aws")
    work = svc.prepare()
    with pytest.raises(StudioError) as e:
        srv.op_upload_save(work)
    assert e.value.message_key == "server.error.upload"
    assert session.save.inquiry_code == "OLDIQ12345" and not session.modified


def test_no_secrets_in_logs_even_on_failure(svc, mock, caplog, tmp_path):
    caplog.set_level(logging.DEBUG)
    mock.fail.add("transfer")
    work = svc.prepare()
    with pytest.raises(StudioError):
        srv.op_upload_save(work)
    text = "\n".join(r.getMessage() for r in caplog.records)
    for secret in (ms.PASSWORD, ms.REFRESH_TOKEN, "OLDIQ12345", "OLDREFRESHTOKEN", "MOCKIQ"):
        assert secret not in text
    from bcsfe import core
    log_file = core.core_data.logger.log_file
    if log_file.exists():
        data = log_file.read().data.decode("utf-8", "ignore")
        for secret in (ms.PASSWORD, ms.REFRESH_TOKEN):
            assert secret not in data


def test_log_error_is_restored_after_call(core, svc, mock):
    before = core.ServerHandler.__dict__["log_error"]
    srv.op_new_account(svc.prepare())
    assert core.ServerHandler.__dict__["log_error"] is before


# --- account / items --------------------------------------------------------------------------------
def test_new_account_replaces_inquiry_code(svc, session, mock):
    work = svc.prepare()
    srv.op_new_account(work)
    assert mock.accounts_created >= 1
    svc.apply(work, "server.account")
    assert session.save.inquiry_code.startswith("MOCKIQ")
    assert session.save.show_ban_message is False


def test_account_creation_failure(svc, session, mock):
    mock.fail.add("account")
    with pytest.raises(StudioError) as e:
        srv.op_new_account(svc.prepare())
    assert e.value.message_key in ("server.error.account", "server.error.unexpected")
    assert session.save.inquiry_code == "OLDIQ12345"


def test_upload_items(svc, session, mock):
    work = svc.prepare()
    srv.op_upload_items(work)
    assert any(p == "/v2/backups" for p in mock.paths())
    mock.fail.add("backups")
    with pytest.raises(StudioError) as e:
        srv.op_upload_items(svc.prepare())
    assert e.value.message_key == "server.error.items"


def test_strict_ban_prevention_creates_account_first(core, svc, mock, monkeypatch):
    monkeypatch.setattr(srv, "_strict_ban_prevention", lambda: True)
    srv.op_upload_save(svc.prepare())
    assert mock.accounts_created >= 1
    first_account = next(i for i, r in enumerate(mock.requests) if "createAccount" in r.url)
    first_transfer = next(i for i, r in enumerate(mock.requests) if r.url.endswith("/v2/transfers"))
    assert first_account < first_transfer


# --- account field edit --------------------------------------------------------------------------
def test_edit_account_fields(svc, session):
    assert svc.set_account_field("inquiry_code", " NEWCODE_123 ") is True
    assert session.save.inquiry_code == "NEWCODE_123"
    assert svc.set_account_field("inquiry_code", "NEWCODE_123") is False
    for bad in ("has space", "한글", "x" * 300):
        with pytest.raises(StudioError):
            svc.set_account_field("password_refresh_token", bad)
    with pytest.raises(StudioError):
        svc.set_account_field("catfood", "1")
    session.tracker.undo()
    assert session.save.inquiry_code == "OLDIQ12345"
    assert srv.mask("ABCDEFGH1234") == "ABCD… (12)" and srv.mask("") == ""


# --- credentials inside order_ids never leak through JSON export ----------------------------------
def test_json_export_drops_stored_tokens(svc, session, mock):
    work = svc.prepare()
    srv.op_upload_save(work)
    svc.apply(work, "server.upload")
    dumped = str(export_dict(session.save))
    assert "_bcsfe:password" not in dumped and "_bcsfe:auth_token" not in dumped
    assert ms.PASSWORD not in dumped
    full = str(export_dict(session.save, include_credentials=True))
    assert "_bcsfe:password" in full


# --- event tickets ---------------------------------------------------------------------------------
def _gatya_tsv(number=5):
    row = ["20261201", "1100", "20261215", "1100", "0", "999999999", "7", "0", "1", "1",
           str(number), "0", "0", "0", *(["0", "0"] * 5), "Lucky 티켓<br>이벤트"]
    return ("[start]\n" + "\t".join(row) + "\n[end]\n").encode()


def test_event_data_download_is_anonymous_and_parsed(core, svc, mock):
    mock.gatya_tsv = _gatya_tsv()
    raw = srv.op_download_event_data(svc.session.save)
    assert raw == mock.gatya_tsv
    parsed = core.ServerGatyaData.from_data(core.Data(raw))
    assert parsed is not None and parsed.items[0].sets[0].number == 5
    assert all("OLDIQ12345" not in r.url and "OLDIQ12345" not in r.body.decode("utf-8", "ignore")
               for r in mock.requests)                    # the user's account is not used
    mock.gatya_tsv = None
    assert srv.op_download_event_data(svc.session.save) is None


def test_load_event_tickets_errors(core, svc):
    with pytest.raises(StudioError):
        load_event_tickets(svc.session.save, None)
    with pytest.raises(StudioError):
        load_event_tickets(svc.session.save, b"garbage")


class _Buy:
    def __init__(self):
        self.items = {10: SimpleNamespace(id=10, category=21, index=1),
                      11: SimpleNamespace(id=11, category=1, index=0)}

    def get(self, i):
        return self.items.get(i)


def test_build_rows_and_edit(core, svc, session, mock, monkeypatch):
    GIC = core.GatyaItemCategory
    monkeypatch.setattr(GIC.EVENT_TICKETS, "_value_", GIC.EVENT_TICKETS.value, raising=False)
    buy = _Buy()
    buy.items[10].category = GIC.EVENT_TICKETS.value
    data = core.ServerGatyaData.from_data(core.Data(_gatya_tsv()))
    opt = SimpleNamespace(get=lambda n: SimpleNamespace(ticket_item_id=10) if n == 5 else None)
    names = SimpleNamespace(get_name=lambda i: "이벤트 티켓" if i == 10 else None)
    save = session.save
    save.event_capsules = [0, 3, 0]
    rows = build_rows(save, data, {"r": opt}, buy, names)
    assert rows == [TicketRow(10, "이벤트 티켓", ["2026-12-01 11:00 -> 2026-12-15 11:00 - Lucky 티켓 이벤트"])]
    # editing goes through the game-data item table: stub it
    monkeypatch.setattr(core.core_data, "get_gatya_item_buy", lambda s: buy)
    t = EventTicketService(session)
    assert t.amount(10) == 3
    assert t.set_amounts({10: 9}) == 1 and save.event_capsules[1] == 9
    with pytest.raises(StudioError):
        t.set_amounts({10: -1})
    with pytest.raises(StudioError):
        t.set_amounts({99: 1})
    session.tracker.undo()
    assert save.event_capsules[1] == 3


# --- receive a save by transfer code ------------------------------------------------------------
@pytest.fixture
def remote_save(core, mock):
    sf = core.SaveFile(cc=core.CountryCode("en"), gv=core.GameVersion(150000))
    sf.catfood = 4321
    mock.transfer_save = sf.to_data().data
    return mock


def test_download_requires_the_gate(svc, core):
    off = ServerService(svc.session, ServerGate(FakeSettings()))
    with pytest.raises(StudioError) as e:
        off.require_download()
    assert e.value.message_key == "server.error.disabled"


def test_download_by_codes_and_store_to_a_new_file(svc, remote_save, tmp_path):
    from bcsfe_studio.service.save_service import parse_bytes

    dl = srv.op_download_save(f" {ms.TRANSFER_CODE} ", ms.PIN, "en", 150000)
    assert parse_bytes(dl.data).catfood == 4321
    assert remote_save.hosts() == {ms.SAVE}
    live_before = svc.session.save.catfood
    target = tmp_path / "새 폴더" / "RECEIVED"
    svc.store_download(dl, target, svc.session.backups)
    assert parse_bytes(target.read_bytes()).catfood == 4321
    assert svc.session.save.catfood == live_before and not svc.session.modified   # open save untouched
    assert any(b.label == "transfer" for b in svc.session.backups.list())
    svc.store_download(dl, target, svc.session.backups)                            # overwrite -> backup
    assert any(b.label == "pre-save" for b in svc.session.backups.list())


def test_download_wrong_codes_and_no_server(svc, remote_save):
    with pytest.raises(StudioError) as e:
        srv.op_download_save(ms.TRANSFER_CODE, "0000", "en", 150000)
    assert e.value.message_key == "server.error.download"
    with pytest.raises(StudioError) as e:
        srv.op_download_save("bad code!", ms.PIN, "en", 150000)
    assert e.value.message_key == "server.error.codes"
    remote_save.fail.add("reception")
    with pytest.raises(StudioError) as e:
        srv.op_download_save(ms.TRANSFER_CODE, ms.PIN, "en", 150000)
    assert e.value.message_key == "server.error.download"


def test_download_never_logs_codes(svc, remote_save, caplog):
    caplog.set_level(logging.DEBUG)
    srv.op_download_save(ms.TRANSFER_CODE, ms.PIN, "en", 150000)
    with pytest.raises(StudioError):
        srv.op_download_save(ms.TRANSFER_CODE, "9999", "en", 150000)
    text = caplog.text
    assert ms.TRANSFER_CODE not in text and ms.PIN not in text
    assert ms.PASSWORD not in text and ms.REFRESH_TOKEN not in text


def test_downloaded_save_keeps_server_credentials_out_of_json_export(svc, remote_save, core):
    from bcsfe_studio.service.save_service import parse_bytes

    dl = srv.op_download_save(ms.TRANSFER_CODE, ms.PIN, "en", 150000)
    d = export_dict(parse_bytes(dl.data))
    assert ms.PASSWORD not in str(d) and ms.REFRESH_TOKEN not in str(d)
