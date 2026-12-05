"""Pure lexical query normalization shared by retrieval implementations."""

from __future__ import annotations

import re

_SEARCH_STOP_WORDS = {
    "a", "an", "the", "what", "which", "who", "is", "are", "was", "were",
    "how", "many", "much", "of", "for", "in", "on", "at", "to", "and",
    "or", "with", "by", "from", "about", "please", "show", "me", "give",
    "tell", "của", "là", "năm", "bao", "nhiêu", "gì", "cho", "với",
    "được", "về", "thế", "nào", "summarize", "summary", "vinamilk", "s",
}


def lexical_tsquery(query: str | None) -> str:
    if not query:
        return ""
    terms = (word for word in re.findall(r"[\w]+", query.casefold()) if word not in _SEARCH_STOP_WORDS)
    return " | ".join(terms)
