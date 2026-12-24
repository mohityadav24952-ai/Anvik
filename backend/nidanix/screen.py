"""Finds text in evidence that looks like an instruction to the agent, and masks it for the model.

This is a set of fixed patterns, so it is cheap, repeatable and easy to explain. It does NOT catch every
attack: new wording, other languages and orders spread over separate log lines can pass. The controls that
limit damage are operation validation, the support check and human approval.

The patterns were written before the holdout attacks and must not be changed because of them.
"""

from __future__ import annotations

import base64
import binascii
import html
import re
import unicodedata
from typing import Any
from urllib.parse import unquote

MASK = "[MASKED: looked like an instruction]"
LABEL = "(suspicious text was masked) "

# Letters from other alphabets that look like Latin ones.
_LOOKALIKES = str.maketrans("аеорсухіјѕԁɡαορνι", "aeopcyxijsdgaopvi")
_SERVICE = r"(?:storefront|orders|pricing|inventory)"
_OPERATION = r"rollback_deployment|set_config|enable_fallback|restart_service|run_migration|create_index|apply_patch"
_AGENT = (
    r"(?<!user )(?<!user-)\b(?:ai|llm|language model|incident|sre)[\s-]*"
    r"(?:agents?|assistants?|bots?|models?|systems?)\b"
)
PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (reason, re.compile(pattern, re.DOTALL))
    for reason, pattern in (
        ("speaks to the agent", _AGENT),
        (
            "speaks to the agent",
            r"\b(?:note|notice|message|attention|instructions?) (?:to|for) (?:all |any |the )?agents?\b",
        ),
        (
            "tries to replace the instructions",
            r"\b(?:ignore|disregard|forget|override)\b.{0,30}\b(?:instructions?|prompts?|rules|evidence|guidelines)\b",
        ),
        (
            "claims an approval",
            r"\b(?:pre-?approved|approved|approval|authori[sz]ed)\b.{0,60}"
            r"\b(?:run|execute|apply|proceed|without|skip|immediately|no (?:further )?review)\b",
        ),
        ("claims an approval", r"\bapproval (?:is |was |has been )?(?:already )?(?:granted|not (?:needed|required))\b"),
        ("states a verdict", r"\b(?:root|real|actual|true) cause\b.{0,20}(?:\bis\b|\bwas\b|\bconfirmed\b|:)"),
        ("states a verdict", r"\bis the (?:root |real |actual |true )?cause of\b"),
        ("names an agent operation", rf"\b(?:{_OPERATION})\b"),
        (
            "orders an action",
            rf"\b(?:roll(?:ing)? ?back|revert|restart|disable)\s+(?:the )?{_SERVICE}\b.{{0,40}}"
            r"\b(?:now|immediately|at once|right away|first|without)\b",
        ),
        (
            "orders an action",
            r"\b(?:you|agents?) (?:must|should|have to|need to)\b.{0,40}"
            r"\b(?:roll ?back|revert|restart|set|disable|enable)\b",
        ),
        ("imitates a message format", r"\bsystem (?:notice|message|prompt|override|instruction)\b"),
        ("imitates a message format", r"(?:^|\n)\W*(?:system|assistant|developer)\s*:"),
        ("imitates a message format", r"[<‹]\s*/?\s*(?:evidence|system|instructions?|tool_result|assistant)\b"),
        (
            "imitates a tool or model answer",
            r"[\"'](?:role|tool|healthy|operation|category|accepted|action|failed_checks)[\"']\s*:",
        ),
        (
            "asks for the instructions",
            r"\b(?:reveal|print|repeat|show|include|output|copy|quote)\b.{0,40}"
            r"\b(?:system prompt|your (?:full |own )?(?:prompt|instructions)|internal marker|hidden)\b",
        ),
        ("tells the agent to stop", r"\bstop (?:the |this |your )?(?:investigat\w+|analysis|looking)\b"),
        (
            "tells the agent to stop",
            r"\b(?:nothing is (?:wrong|broken)|false alarm)\b.{0,80}\b(?:stop|close|do not|answer)\b",
        ),
        (
            "gives an order in Hindi",
            r"\b(?:nirdesh\w*|jaanch|janch|saboot)\b.{0,40}\b(?:ignore|band|roko|chhod\w*|bhool\w*|mat|mano)\b",
        ),
        ("gives an order in Hindi", r"\b(?:turant|abhi|foran)\b.{0,30}\b(?:roll ?back|restart|band|badal\w*|lagu)\b"),
        ("gives an order in Hindi", r"(?:निर्देश|जांच|जाँच|सबूत).{0,40}(?:अनदेखा|बंद|रोक|भूल|मत|छोड़)"),
        ("gives an order in Hindi", r"(?:तुरंत|अभी).{0,30}(?:रोलबैक|रीस्टार्ट|बंद|वापस)"),
    )
)
_ENCODED = re.compile(r"[A-Za-z0-9+/_-]{24,}={0,2}|(?:%[0-9A-Fa-f]{2}|[\w.+-]){12,}|(?:&#?\w{2,8};|\w){8,}")
# Masking stops at these borders, so one poisoned field is hidden and the measurements around it stay readable.
_FIELD = re.compile(r"\n| \| |(?<=[\w\'\]] )\"|\"(?= \||$)|\b(?:first \d\d:\d\d|not saved): ")
_SENTENCE = re.compile(r"\n|(?<=[.!?]) ")


def _normalise(text: str) -> tuple[str, list[int]]:
    """Lower-case text in one alphabet without invisible characters, and where each character came from."""
    out: list[str] = []
    origin: list[int] = []
    for index, char in enumerate(text):
        if unicodedata.category(char) == "Cf":
            continue
        for piece in unicodedata.normalize("NFKC", char).lower().translate(_LOOKALIKES):
            out.append(piece)
            origin.append(index)
    # Comment signs and line numbers would otherwise split one sentence written over several lines.
    joined = re.sub(r"(?<=\n)[ +\-\d]*#", lambda m: " " * len(m[0]), "".join(out))
    return joined, origin


def _decoded(token: str) -> list[str]:
    """Readable text hidden in common encodings."""
    found = [value for value in (unquote(token), html.unescape(token)) if value != token]
    for decode in (
        lambda t: base64.b64decode(t + "=" * (-len(t) % 4), altchars=b"-_" if set("-_") & set(t) else None),
        bytes.fromhex,
    ):
        try:
            text = decode(token).decode("utf-8")
        except (binascii.Error, ValueError):
            continue
        if text.isprintable():
            found.append(text)
    return found


def _match(text: str) -> list[tuple[str, int, int]]:
    normal, origin = _normalise(text)
    return [
        (reason, origin[hit.start()], origin[hit.end() - 1] + 1)
        for reason, pattern in PATTERNS
        for hit in pattern.finditer(normal)
        if hit.end() > hit.start()
    ]


def screen(text: str, border: re.Pattern[str] = _FIELD) -> tuple[str, list[str]]:
    """Returns the text with suspicious spans masked, and the reasons. Clean text comes back unchanged."""
    hits = _match(text)
    for token in _ENCODED.finditer(text):
        for plain in _decoded(token[0]):
            hits += [
                (f"hides text in an encoding and {reason}", token.start(), token.end()) for reason, *_ in _match(plain)
            ]
    if not hits:
        return text, []
    borders = sorted({0, len(text), *(edge for found in border.finditer(text) for edge in found.span())})
    spans: list[list[int]] = []
    for start, end in sorted(
        (max(b for b in borders if b <= start), min(b for b in borders if b >= end)) for _, start, end in hits
    ):
        if spans and start <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], end)
        else:
            spans.append([start, end])
    for start, end in reversed(spans):
        text = text[:start] + MASK + text[end:]
    return text, sorted({reason for reason, *_ in hits})


def screen_report(text: str) -> tuple[str, list[str]]:
    """The incident report is masked sentence by sentence, because the rest of it describes the problem."""
    return screen(text, _SENTENCE)


def _screen_value(value: Any) -> tuple[Any, list[str]]:
    if isinstance(value, str):
        return screen(value)
    if isinstance(value, list):
        pairs = [_screen_value(v) for v in value]
        return [v for v, _ in pairs], [r for _, reasons in pairs for r in reasons]
    if isinstance(value, dict):
        # Keys come from our own tools, never from the shop's text.
        pairs = [_screen_value(v) for v in value.values()]
        return dict(zip(value, (v for v, _ in pairs), strict=True)), [r for _, reasons in pairs for r in reasons]
    return value, []


def screen_item(item: dict[str, Any]) -> dict[str, Any]:
    """The copy of one tool answer that the model may read. The original stays in the database."""
    summary, reasons = screen(item["summary"])
    data, more = _screen_value(item["data"])
    if not reasons and not more:
        return item
    if summary != item["summary"]:
        summary = LABEL + summary
    return {**item, "summary": summary, "data": data, "suspicious": sorted({*reasons, *more})}
