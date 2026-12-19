# SPDX-License-Identifier: GPL-3.0-or-later
from bcsfe_studio.service.redact import redact


def test_masks_secrets():
    assert "hunter2" not in redact("password=hunter2")
    assert "abcdef123456" not in redact("inquiry_code: abcdef123456")
    assert "abcd***" in redact("inquiry_code: abcdef123456")
    jwt = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abc"
    assert jwt not in redact(f"token {jwt}")


def test_plain_text_untouched():
    assert redact("loaded save en 15.0.0") == "loaded save en 15.0.0"
