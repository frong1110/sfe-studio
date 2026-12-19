# SPDX-License-Identifier: GPL-3.0-or-later
"""Mask secrets (inquiry codes, passwords, tokens) before anything is logged."""

from __future__ import annotations

import logging
import re

_PATTERNS = [
    (re.compile(r"(?i)(password|refresh[_ -]?token|auth[_ -]?token|authorization|bearer|jwt)([\"':= ]+)[^\s,\"'}]+"), r"\1\2***"),
    (re.compile(r"(?i)(inquiry[_ -]?code[\"':= ]+)([A-Za-z0-9]{4})[A-Za-z0-9]+"), r"\1\2***"),
    (re.compile(r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*"), "***jwt***"),
]


def redact(text: str) -> str:
    for pat, rep in _PATTERNS:
        text = pat.sub(rep, text)
    return text


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(record.getMessage())
        record.args = ()
        return True
