"""Hides personal data and secrets before log text is stored, shown or sent to a model.

These are fixed patterns, so unusual formats can pass. The watched app should also keep such data out of its logs.
"""

from __future__ import annotations

import re
from typing import Any

SECRET_KEYS = re.compile(
    r"name$|phone|email|token|key|secret|password|authorization|cookie|passport|aadhaar|pan_", re.I
)
SAFE_KEYS = {"event", "tool", "hook", "provider", "task", "error_type"}
_RULES = (
    (re.compile(r"(\w+://)[^\s/]+:[^\s/]+@"), r"\1<secret>@"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "<email>"),
    (re.compile(r"\b(?:gsk_|sk-|rnd_|ghp_|github_pat_|AIza|eyJ)[\w.-]{10,}"), "<secret>"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[\w.~+/=-]{8,}"), r"\1 <secret>"),
    (re.compile(r"(?i)\b(\w*(?:key|token|secret|password|passwd|pwd))(\s*[=:]\s*)[^\s,;&]+"), r"\1\2<secret>"),
    (re.compile(r"(https?://[^\s?\"']+)\?[^\s\"']+"), r"\1?<hidden>"),
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), "<id>"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "<ip>"),
    (re.compile(r"(?<![\d.])(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)"), "<phone>"),
    (re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)"), "<number>"),
)


def redact(text: str) -> str:
    for pattern, replacement in _RULES:
        text = pattern.sub(replacement, text)
    return text


def redact_value(value: Any, key: str = "") -> Any:
    if isinstance(value, dict):
        return {k: redact_value(v, str(k)) for k, v in value.items()}
    if key not in SAFE_KEYS and SECRET_KEYS.search(key) and value not in (None, ""):
        return "<hidden>"
    if isinstance(value, list):
        return [redact_value(v, key) for v in value]
    return redact(value) if isinstance(value, str) else value
