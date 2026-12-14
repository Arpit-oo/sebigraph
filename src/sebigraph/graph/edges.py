"""Rule vocabulary for circular text: supersession wording, regulation names, master-circular topics.

The per-circular rules live in extractor.py (a SelfGraph custom extractor); extract() runs them over the
whole corpus for scoring (sebigraph.eval.edge_eval). The lineage table only scores edges, never builds them.

REPLACED_BY: regulation R (year y1) -> same-named regulation R' (year y2 > y1) when both are
mentioned anywhere in the corpus. SEBI re-issues a regulation under the same name when it
repeals the old one (Takeover 1997 -> 2011, ICDR 2009 -> 2018, Mutual Funds 1996 -> 2026).
"""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass
from functools import cache

SUPERSEDE_WORDS = re.compile(r"supersed|rescind|rescission|repeal|withdrawn", re.IGNORECASE)
REGULATION = re.compile(
    r"(?:Securities and Exchange Board of India|SEBI)\s*\(([^()]{5,120})\)\s*Regulations,?\s*(\d{4})", re.IGNORECASE
)


@dataclass(frozen=True)
class Edge:
    source: str
    type: str
    target: str
    event_time: str  # source circular issue date (ISO)


def normalize_circular(s: str) -> str:
    """Spacing-, case- and 'SEBI/'-prefix-insensitive key for a circular number."""
    return re.sub(r"^sebi/", "", re.sub(r"\s+", "", s.lower()))


def extract() -> tuple[list[Edge], dict[str, list[str]]]:
    """All circular->circular edges and circular->regulation names, via the SelfGraph extractor's rules."""
    from .extractor import SebiExtractor

    x = SebiExtractor()
    edges: list[Edge] = []
    regs: dict[str, list[str]] = {}
    for c, t in zip(x.corpus["circular_number"], x.corpus["text"].fillna("")):
        e, r = x.edges(c, t)
        edges += e
        if r:
            regs[c] = r
    return sorted(edges, key=lambda e: (e.source, e.type, e.target)), regs


MASTER = re.compile(
    r"^Master Circular (?:for|on) (.+?)(?:\s+(?:[IA]\.\s|Securities and Exchange|SEBI has|For effective)|$)", re.IGNORECASE
)


def master_topic(subject: str) -> str | None:
    """'Master Circular for Mutual Funds For effective regulation...' -> 'mutualfunds'."""
    m = MASTER.match(subject.strip())
    if not m:
        return None
    topic = re.sub(r"\(.*?\)|registered with sebi", "", m.group(1).lower())
    return re.sub(r"[^a-z]", "", topic) or None


_STOP = ("and", "of", "the")


def regulation_key(name: str) -> str | None:
    """Spacing- and plural-insensitive key for a regulation's short name."""
    k = re.sub(r"[^a-z]", "", name.lower())
    for w in _STOP:
        k = k.replace(w, "")
    k = k.replace("s", "")
    if "cir" in k or len(k) > 70 or len(k) < 4:
        return None  # regex caught running text, not a regulation name
    return k


@cache
def _canonical() -> dict[tuple[str, str], str]:
    """(key, year) -> most common display name in the corpus."""
    from collections import Counter

    from .. import data  # lazy: the hosted checker imports this module without pandas

    counts: dict[tuple[str, str], Counter] = {}
    for t in data.load("corpus")["text"].fillna(""):
        for m in REGULATION.finditer(t):
            short = " ".join(m.group(1).split())
            key = regulation_key(short)
            if key:
                counts.setdefault((key, m.group(2)), Counter())[short] += 1
    return {k: f"SEBI ({c.most_common(1)[0][0]}) Regulations, {k[1]}" for k, c in counts.items()}


def regulation_name(m: re.Match) -> str | None:
    key = regulation_key(m.group(1))
    return _canonical().get((key, m.group(2))) if key else None


def regulation_replacements() -> list[tuple[str, str, str]]:
    """(old regulation, new regulation, year of new) for same-named regulations."""
    by_key: dict[str, list[str]] = {}
    for key, year in _canonical():
        by_key.setdefault(key, []).append(year)
    out = []
    for key, years in by_key.items():
        years = sorted(set(years))
        for old, new in itertools.pairwise(years):
            out.append((_canonical()[(key, old)], _canonical()[(key, new)], new))
    return sorted(out)
