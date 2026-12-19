# SPDX-License-Identifier: GPL-3.0-or-later
"""In-process mock of the official game servers. The ONLY way tests may exercise server code.

`install()` replaces `requests.get` / `requests.post` (what `core.RequestHandler` calls) with a
router. Any host that is not one of the six known hosts raises, and no packet ever leaves the
process. Every request is recorded in `.requests` so tests can assert what was (not) sent.
"""

from __future__ import annotations

import base64
import json
import time
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlparse

import jwt
import requests

AUTH = "nyanko-auth.ponosgames.com"
SAVE = "nyanko-save.ponosgames.com"
BACKUPS = "nyanko-backups.ponosgames.com"
AWS = "nyanko-service-data-prd.s3.amazonaws.com"
ITEMS = "nyanko-managed-item.ponosgames.com"
EVENTS = "nyanko-events.ponosgames.com"
KNOWN_HOSTS = {AUTH, SAVE, BACKUPS, AWS, ITEMS, EVENTS}

PASSWORD = "MOCK-PASSWORD-VALUE"
REFRESH_TOKEN = "MOCK-REFRESH-TOKEN-VALUE"
TRANSFER_CODE = "MOCKTRANSFER1"
PIN = "4321"


@dataclass
class Recorded:
    method: str
    url: str
    headers: dict[str, str]
    body: bytes
    has_files: bool


@dataclass
class MockServer:
    gatya_tsv: bytes | None = None
    transfer_save: bytes | None = None      # what /v2/transfers/<code>/reception returns
    fail: set[str] = field(default_factory=set)        # route names that should answer failure
    requests: list[Recorded] = field(default_factory=list)
    accounts_created: int = 0
    uploads: int = 0
    _iq: str = "MOCKIQ0001"

    # --- plumbing ---------------------------------------------------------------------------
    def install(self, monkeypatch: Any) -> MockServer:
        monkeypatch.setattr(requests, "get", self._get)
        monkeypatch.setattr(requests, "post", self._post)
        return self

    @staticmethod
    def _resp(status: int, body: Any = b"", headers: dict[str, str] | None = None) -> requests.Response:
        r = requests.Response()
        r.status_code = status
        r._content = body if isinstance(body, bytes) else json.dumps(body).encode()
        r.headers.update(headers or {})
        r.reason = "OK" if status < 400 else "ERR"
        return r

    def _record(self, method: str, url: str, headers: Any, data: Any, files: Any) -> Any:
        host = urlparse(url).netloc
        if host not in KNOWN_HOSTS:
            raise AssertionError(f"mock server: unexpected host {host!r}")
        body = data if isinstance(data, bytes) else (data or b"")
        if isinstance(body, str):
            body = body.encode()
        self.requests.append(Recorded(method, url, dict(headers or {}), body, bool(files)))
        return urlparse(url)

    def _ok(self, payload: dict[str, Any] | None = None, **extra: Any) -> requests.Response:
        return self._resp(200, {"statusCode": 1, "payload": payload or {}, **extra})

    def _bad(self) -> requests.Response:
        return self._resp(200, {"statusCode": 0, "payload": {}})

    # --- routes -----------------------------------------------------------------------------
    def _get(self, url: str, headers: Any = None, timeout: Any = None, stream: Any = None,
             files: Any = None, **_k: Any) -> requests.Response:
        u = self._record("GET", url, headers, None, files)
        if u.netloc == BACKUPS and "createAccount" in u.query:
            if "account" in self.fail:
                return self._resp(500, b"err")
            self.accounts_created += 1
            self._iq = f"MOCKIQ{self.accounts_created:04d}"
            return self._resp(200, {"accountId": self._iq})
        if u.netloc == SAVE and u.path == "/v2/save/key":
            if "save_key" in self.fail:
                return self._bad()
            policy = base64.b64encode(json.dumps(
                {"expiration": "2099-01-01T00:00:00.000Z"}).encode()).decode()
            return self._ok({"url": f"https://{AWS}/", "key": f"save/1/{self._iq}/file",
                             "policy": policy, "signature": "sig"})
        if u.netloc == EVENTS:
            assert "jwt" in parse_qs(u.query)
            if self.gatya_tsv is None:
                return self._resp(404, b"")
            return self._resp(200, self.gatya_tsv)
        raise AssertionError(f"mock server: unrouted GET {url}")

    def _post(self, url: str, headers: Any = None, data: Any = None, timeout: Any = None,
              files: Any = None, **_k: Any) -> requests.Response:
        u = self._record("POST", url, headers, data, files)
        body = json.loads(data) if (u.netloc != AWS and data) else {}
        if u.netloc == AUTH and u.path == "/v1/users":
            if "password" in self.fail:
                return self._bad()
            return self._ok({"password": PASSWORD, "passwordRefreshToken": REFRESH_TOKEN,
                             "accountCode": body["accountCode"]}, timestamp="1700000000")
        if u.netloc == AUTH and u.path == "/v1/user/password":
            return self._bad()                      # refresh with a stale token fails (as in game)
        if u.netloc == AUTH and u.path == "/v1/tokens":
            if "token" in self.fail:
                return self._bad()
            token = jwt.encode({"exp": int(time.time()) + 3600,
                                "accountCode": body["accountCode"]}, "k", algorithm="HS256")
            return self._ok({"token": token})
        if u.netloc == AWS:
            self.uploads += 1
            return self._resp(500 if "aws" in self.fail else 204, b"")
        if u.netloc == SAVE and u.path == "/v2/transfers":
            if "transfer" in self.fail:
                return self._bad()
            return self._ok({"transferCode": TRANSFER_CODE, "pin": PIN})
        if u.netloc == SAVE and u.path.startswith("/v2/transfers/") and u.path.endswith("/reception"):
            code = u.path.split("/")[3]
            if "reception" in self.fail or code != TRANSFER_CODE or body.get("pin") != PIN:
                return self._resp(404, {"statusCode": 0},
                                  {"content-type": "application/json"})
            return self._resp(200, self.transfer_save or b"", {
                "content-type": "application/octet-stream", "Nyanko-Password": PASSWORD,
                "Nyanko-Password-Refresh-Token": REFRESH_TOKEN})
        if u.netloc == SAVE and u.path == "/v2/backups":
            return self._bad() if "backups" in self.fail else self._ok()
        if u.netloc == ITEMS:
            return self._bad() if "items" in self.fail else self._ok()
        raise AssertionError(f"mock server: unrouted POST {url}")

    # --- helpers for assertions -----------------------------------------------------------------
    def paths(self) -> list[str]:
        return [urlparse(r.url).path for r in self.requests]

    def hosts(self) -> set[str]:
        return {urlparse(r.url).netloc for r in self.requests}
