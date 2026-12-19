# SPDX-License-Identifier: GPL-3.0-or-later
"""Server features (Phase 4, slice 21; ROADMAP D1). HIGH RISK - official game servers.

What upstream does (read from `core/server/server_handler.py`, `cli/save_management.py`):

* `save_upload`  : (optional STRICT_BAN_PREVENTION: new account first) `get_codes()` ->
                   auth token -> save key -> upload the save -> transfer code + confirmation PIN;
* `unban_account`/`create_new_account`: new inquiry code from the backups server, password and
                   auth token, managed items update. Replaces the account the save belongs to;
* `upload_items` : `upload_meta_data()` uploads the save + managed items (items edits made here);
* account fields : `inquiry_code`, `password_refresh_token` can be edited directly.

Studio's rules (all enforced here, not only in the GUI):

1. **Off by default.** Nothing is sent unless `server_enabled` is set AND the user gave consent
   (`server_consent >= CONSENT_VERSION`). Otherwise `StudioError("server.error.disabled")`.
2. **Work on a deep copy.** ServerHandler mutates the save (inquiry code, tokens kept in
   `order_ids`, ban flag...). The call runs on a copy in a worker thread; only the touched fields
   (`SERVER_FIELDS`) are applied back as ONE tracked, undoable edit, and only on success.
3. **No secrets in logs.** Upstream's `ServerHandler.log_error` writes request/response headers
   and bodies (tokens, codes) to its log; during every call it is replaced by a masked version.
4. Tokens that upstream stores inside the save (`_bcsfe:password|auth_token|save_key` entries of
   `order_ids`) are credentials: JSON exports drop them unless credentials are included.
5. Tests only use the mock server in `tests/support/mock_server.py`. No real account is used.
"""

from __future__ import annotations

import contextlib
import copy
import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from bcsfe_studio.service.changes import Composite, SetValue
from bcsfe_studio.service.errors import StudioError
from bcsfe_studio.service.redact import redact
from bcsfe_studio.service.session import SessionContext

log = logging.getLogger(__name__)

CONSENT_VERSION = 1
SERVER_FIELDS = ("inquiry_code", "password_refresh_token", "energy_penalty_timestamp",
                 "show_ban_message", "order_ids")
SECRET_ORDER_PREFIXES = ("_bcsfe:password", "_bcsfe:auth_token", "_bcsfe:save_key")
MAX_ACCOUNT_FIELD_LEN = 256


def is_secret_order_id(entry: str) -> bool:
    return entry.startswith(SECRET_ORDER_PREFIXES)


def mask(value: str, keep: int = 4) -> str:
    """Display form of a secret: first `keep` characters and the length."""
    if not value:
        return ""
    return f"{value[:keep]}… ({len(value)})"


@dataclass(frozen=True)
class ServerPolicy:
    """Reads the two opt-in flags from Studio settings."""
    enabled: bool
    consent: int

    @property
    def allowed(self) -> bool:
        return self.enabled and self.consent >= CONSENT_VERSION


class ServerGate:
    def __init__(self, settings: Any) -> None:
        self.settings = settings

    def policy(self) -> ServerPolicy:
        return ServerPolicy(bool(self.settings.get("server_enabled")),
                            int(self.settings.get("server_consent")))

    def require(self) -> None:
        if not self.policy().allowed:
            raise StudioError("server.error.disabled")

    def grant(self) -> None:
        """Called only after the user accepted the risk notice."""
        self.settings.set("server_consent", CONSENT_VERSION)
        self.settings.set("server_enabled", True)
        log.warning("server features enabled by the user (consent v%d)", CONSENT_VERSION)

    def revoke(self) -> None:
        self.settings.set("server_enabled", False)
        log.info("server features disabled")


def _masked_log_error(key: str, result: Any) -> None:
    """Replacement for `ServerHandler.log_error`: status only, secrets masked."""
    if "EXPECT_THIS_TO_FAIL" in str(getattr(result, "data", "")):
        return
    resp = getattr(result, "response", None)
    status = getattr(resp, "status_code", None)
    host = str(getattr(result, "url", "")).split("?")[0]
    log.error("server request failed: %s host=%s status=%s", key,
              redact(host.split("/")[2] if host.count("/") >= 2 else host), status)


@contextlib.contextmanager
def masked_server_logging() -> Iterator[None]:
    from bcsfe import core

    original = core.ServerHandler.__dict__["log_error"]
    core.ServerHandler.log_error = staticmethod(_masked_log_error)  # type: ignore[method-assign]
    try:
        yield
    finally:
        core.ServerHandler.log_error = original  # type: ignore[method-assign]


def _handler(save: Any) -> Any:
    from bcsfe import core

    return core.ServerHandler(save, print=False)


def _strict_ban_prevention() -> bool:
    from bcsfe import core

    return bool(core.core_data.config.get_bool(core.ConfigKey.STRICT_BAN_PREVENTION))


def _guarded(fn: Any) -> Any:
    """Upstream raises raw exceptions on unexpected replies (e.g. a non-JSON error page). Turn
    them into StudioError without copying the message (it may contain request data)."""
    import functools

    @functools.wraps(fn)
    def wrapper(*a: Any, **k: Any) -> Any:
        try:
            return fn(*a, **k)
        except StudioError:
            raise
        except Exception as e:
            log.error("server operation %s failed: %s", fn.__name__, type(e).__name__)
            raise StudioError("server.error.unexpected", type(e).__name__,
                              kind=type(e).__name__) from None

    return wrapper


@dataclass
class UploadResult:
    transfer_code: str
    confirmation_code: str


# --- blocking operations: run in a worker thread on a COPY of the save --------------------------
@_guarded
def op_upload_save(save: Any) -> UploadResult:
    with masked_server_logging():
        if _strict_ban_prevention():
            if not _handler(save).create_new_account():
                raise StudioError("server.error.account")
        result = _handler(save).get_codes()
    if result is None:
        raise StudioError("server.error.upload")
    return UploadResult(result[0], result[1])


_CODE_RX = re.compile(r"^[0-9A-Za-z]{4,32}$")
_PIN_RX = re.compile(r"^[0-9A-Za-z]{3,12}$")


def clean_transfer_codes(transfer_code: str, confirmation_code: str) -> tuple[str, str]:
    tc, pin = transfer_code.strip().replace(" ", ""), confirmation_code.strip().replace(" ", "")
    if not _CODE_RX.match(tc) or not _PIN_RX.match(pin):
        raise StudioError("server.error.codes")
    return tc, pin


@dataclass
class DownloadedSave:
    data: bytes          # verified, serialized save (what will be written)
    cc: str
    game_version: str


@_guarded
def op_download_save(transfer_code: str, confirmation_code: str, cc: str,
                     game_version: int) -> DownloadedSave:
    """Receive a save from the server by transfer code + PIN. Touches no open save and writes no
    file: the caller decides where it goes. The codes are never logged."""
    from bcsfe import core
    from bcsfe_studio.service.save_service import serialize_verified

    tc, pin = clean_transfer_codes(transfer_code, confirmation_code)
    country = core.CountryCode.from_code(cc)
    gv = core.GameVersion(game_version)
    with masked_server_logging():
        handler, result = core.ServerHandler.from_codes(tc, pin, country, gv, print=False,
                                                        save_backup=False)
    if handler is None:
        # (None, None) = no connection; (None, result) = the server refused the codes
        raise StudioError("server.error.download" if result is not None
                          else "server.error.network")
    data = serialize_verified(handler.save_file)
    return DownloadedSave(data, cc, handler.save_file.game_version.to_string())


@_guarded
def op_new_account(save: Any) -> None:
    with masked_server_logging():
        ok = _handler(save).create_new_account()
    if not ok:
        raise StudioError("server.error.account")


@_guarded
def op_upload_items(save: Any) -> None:
    with masked_server_logging():
        if _strict_ban_prevention() and not _handler(save).create_new_account():
            raise StudioError("server.error.account")
        ok = _handler(save).upload_meta_data()
    if not ok:
        raise StudioError("server.error.items")


@_guarded
def op_download_event_data(save: Any, kind: str = "gatya") -> bytes | None:
    """Anonymous download: upstream uses a throw-away save (new account on the server)."""
    from bcsfe import core

    temp = core.SaveFile(cc=save.cc, gv=save.game_version)
    with masked_server_logging():
        h = _handler(temp)
        data = {"gatya": h.download_gatya_data, "item": h.download_item_data,
                "sale": h.download_sale_data}[kind]()
    raw = None if data is None else bytes(data.data)
    return raw or None             # upstream does not check the status code: empty = failure


class ServerService:
    def __init__(self, session: SessionContext, gate: ServerGate) -> None:
        self.session = session
        self.gate = gate

    # --- copy / apply ---------------------------------------------------------------------------
    def prepare(self) -> Any:
        """Gate check + deep copy of the open save (UI thread, before starting the worker)."""
        self.gate.require()
        return copy.deepcopy(self.session.save)

    def apply(self, worked_on: Any, label: str) -> int:
        """Copy the server-touched fields of `worked_on` back as one undoable edit."""
        save = self.session.save
        cmds: list[SetValue] = []
        for name in SERVER_FIELDS:
            new = copy.deepcopy(getattr(worked_on, name))
            if getattr(save, name) == new:
                continue
            cmds.append(SetValue(f"server.{name}", f"server.{name}",
                                 lambda n=name: copy.deepcopy(getattr(save, n)),
                                 lambda v, n=name: setattr(save, n, copy.deepcopy(v)), new))
        if cmds:
            self.session.tracker.execute(Composite(label, list(cmds)))
        return len(cmds)

    # --- receive a save by transfer code ---------------------------------------------------------
    def require_download(self) -> None:
        self.gate.require()

    def store_download(self, dl: DownloadedSave, target: Any, backups: Any) -> Any:
        """Write a downloaded save to a NEW/chosen file (never to the open save).

        The received bytes are first kept in the backup folder (label `transfer`), an existing
        target is backed up as `pre-save`, and the write is atomic.
        """
        from pathlib import Path

        from bcsfe_studio.service.backup_service import atomic_write
        from bcsfe_studio.service.save_service import parse_bytes

        target = Path(target)
        parse_bytes(dl.data)                                   # last check before touching disk
        backups.create(dl.data, "transfer", target.name)
        if target.exists():
            try:
                backups.create(target.read_bytes(), "pre-save", target.name)
            except OSError as e:
                raise StudioError("error.file.read", str(e), path=str(target)) from e
        try:
            atomic_write(target, dl.data)
        except OSError as e:
            raise StudioError("error.save.write_failed", str(e), path=str(target)) from e
        log.info("downloaded save written to %s (%d bytes)", target.name, len(dl.data))
        return target

    # --- tracked, local edits of the account fields ---------------------------------------------
    def account(self) -> tuple[str, str]:
        s = self.session.save
        return str(s.inquiry_code), str(s.password_refresh_token)

    @staticmethod
    def _validate_field(value: str) -> str:
        v = value.strip()
        if len(v) > MAX_ACCOUNT_FIELD_LEN or any(ord(c) < 33 or ord(c) > 126 for c in v):
            raise StudioError("server.error.field")
        return v

    def set_account_field(self, name: str, value: str) -> bool:
        if name not in ("inquiry_code", "password_refresh_token"):
            raise StudioError("server.error.field")
        v = self._validate_field(value)
        save = self.session.save
        if getattr(save, name) == v:
            return False
        self.session.tracker.execute(SetValue(
            f"server.{name}", f"server.{name}", lambda: getattr(save, name),
            lambda x: setattr(save, name, x), v))
        log.warning("account field %s edited (value not logged)", name)
        return True


