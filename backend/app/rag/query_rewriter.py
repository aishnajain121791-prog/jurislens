"""Conversation-aware query rewriting for multi-turn legal retrieval."""

import re

_REFERENTIAL_RE = re.compile(
    r"\b(it|its|they|their|them|this|that|these|those|the clause|the section|"
    r"above|same|such|thereof|thereto|former|latter)\b",
    re.IGNORECASE,
)


def rewrite_query_with_history(
    query: str,
    history: list[tuple[str, str]],
) -> str:
    """Expand short or referential follow-up questions with recent conversation context."""
    cleaned_query = " ".join(query.strip().split())
    if not cleaned_query or not history:
        return cleaned_query

    prior_user_turns = [
        content.strip()
        for role, content in history
        if role == "user" and content.strip()
    ]
    if not prior_user_turns:
        return cleaned_query

    is_short = len(cleaned_query.split()) <= 6
    has_reference = _REFERENTIAL_RE.search(cleaned_query) is not None
    if not (is_short or has_reference):
        return cleaned_query

    anchor = " ".join(prior_user_turns[-2:])
    # Keep total rewritten query compact while preserving exact legal terms
    anchor_words = anchor.split()[:24]
    return f"{cleaned_query} (context: {' '.join(anchor_words)})"
