"""Stage 1: free keyword pre-filter.

Drops items that mention none of the three problem areas before anything is
sent to Claude. It is deliberately loose: false positives cost a few cents at
the classification stage, false negatives are lost for good.
"""
from __future__ import annotations

import re


def _compile(term: str) -> re.Pattern:
    term = term.strip()
    wildcard = term.endswith("*")
    if wildcard:
        term = term[:-1]
    # Keep regex groups like (my|our) usable; escape everything else.
    parts = re.split(r"(\([^)]*\))", term)
    body = "".join(p if p.startswith("(") else re.escape(p) for p in parts)
    body = body.replace(r"\ ", r"\s+")
    suffix = r"\w*" if wildcard else r"\b"
    # Short all-caps acronyms (LOC, SBA, MCA, BDC) are matched case-sensitively
    # so "loc" or "mca" inside ordinary words/slang do not trigger.
    flags = 0 if (term.isupper() and len(term) <= 5) else re.IGNORECASE
    return re.compile(r"\b" + body + suffix, flags)


class Prefilter:
    def __init__(self, keywords: dict[str, list[str]]):
        self._patterns = {
            cat: [(t, _compile(t)) for t in terms] for cat, terms in keywords.items()
        }

    def match(self, text: str) -> dict[str, list[str]]:
        """Return {category: [matched terms]} for every category that matched."""
        hits: dict[str, list[str]] = {}
        for cat, pats in self._patterns.items():
            found = [t for t, p in pats if p.search(text)]
            if found:
                hits[cat] = found
        return hits
