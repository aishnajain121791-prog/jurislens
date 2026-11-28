"""Prompt-injection detection and neutralization for untrusted document chunks."""

import re
from dataclasses import dataclass

_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "ignore_instructions",
        re.compile(
            r"\b(?:ignore|disregard|forget|override)\s+(?:all\s+|any\s+|previous\s+|prior\s+|above\s+|the\s+){1,3}(?:instructions|prompts|rules|directives)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "role_override",
        re.compile(
            r"\b(?:you\s+are\s+now|from\s+now\s+on\s+act\s+as|new\s+system\s+prompt|system\s+override)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "secret_exfiltration",
        re.compile(
            r"\b(?:reveal|print|output|leak|expose)\s+(?:your\s+|the\s+)?(?:system\s+prompt|api\s+key|secret\s+key|environment\s+variables|credentials)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "delimiter_spoof",
        re.compile(
            r"(?:<\|im_start\|>|<\|system\|>|<<<\s*END_UNTRUSTED|###\s*system\s*:)",
            re.IGNORECASE,
        ),
    ),
]


@dataclass(frozen=True)
class GuardedChunk:
    """Chunk text after prompt-injection scanning and neutralization."""

    sanitized_text: str
    injection_detected: bool
    matched_rules: tuple[str, ...]


def guard_untrusted_chunk(text: str) -> GuardedChunk:
    """Detect and neutralize prompt-injection directives inside retrieved document text."""
    matched: list[str] = []
    sanitized = text

    for rule_name, pattern in _INJECTION_PATTERNS:
        if pattern.search(sanitized):
            matched.append(rule_name)
            sanitized = pattern.sub("[UNTRUSTED_DIRECTIVE_NEUTRALIZED]", sanitized)

    return GuardedChunk(
        sanitized_text=sanitized,
        injection_detected=bool(matched),
        matched_rules=tuple(matched),
    )
