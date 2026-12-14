"""SEBI circular text -> graph facts, as a SelfGraph custom extractor.

SelfGraph calls `extract(document)` once per `insert.text(...)`; this returns the entities and relations
found in that one circular's text. Rules, not an LLM (an LLM pass is in extract.py; it found 4% of the
supersessions these rules find, see benchmark/README.md). No gold lineage is read.

Per circular:
  CITES             every corpus circular number written in the text (span list: the dataset's citation
                    table, each span verified in this text)
  SUPERSEDES        a cited circular that is older, when the text uses rescind/supersede/repeal wording
  SUPERSEDES        the previous edition of the same master circular (subject line "Master Circular for X")
  UNDER_REGULATION  each "SEBI (...) Regulations, YYYY" in the text, merged across PDF spacing variants
"""

from __future__ import annotations

import itertools
import re
from functools import cached_property

from selfgraph.models import Extraction, ParsedDocument

from .. import data
from .edges import REGULATION, SUPERSEDE_WORDS, Edge, master_topic, regulation_name


def circular_id(number: str) -> str:
    return "circular:" + re.sub(r"[^a-z0-9]+", "-", number.lower()).strip("-")


def regulation_id(name: str) -> str:
    return "regulation:" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _flat(s: str) -> str:
    return re.sub(r"\s+", "", s.lower())


def _key(number: str) -> str:
    return re.sub(r"^sebi/", "", _flat(number))


class SebiExtractor:
    """Stateless across documents except for the corpus gazetteer (circular numbers, dates, master editions)."""

    @cached_property
    def corpus(self):
        return data.load("corpus")

    @cached_property
    def issued(self) -> dict[str, str]:
        return dict(zip(self.corpus["circular_number"], self.corpus["issue_date"].fillna("").astype(str)))

    @cached_property
    def references(self) -> dict[str, list[tuple[str, str]]]:
        """source circular -> [(reference as written, cited corpus circular)] from the dataset's citation table.

        The table is the dataset's own regex pass over the same text; it is used as a span list (which strings
        in this circular are circular numbers), and each span is checked against the text before it counts.
        Our own pattern over raw text found 27% more references but also matched truncated numbers inside
        longer ones, so the published spans are the better span detector (see benchmark/README.md).
        """
        by_key = {_key(c): c for c in self.issued}
        out: dict[str, list[tuple[str, str]]] = {}
        for ref in data.load("citations").itertuples():
            tgt = by_key.get(_key(ref.normalized_circular_number))
            if tgt:
                out.setdefault(ref.source_doc_id, []).append((ref.raw_reference, tgt))
        return out

    @cached_property
    def previous_edition(self) -> dict[str, str]:
        by_topic: dict[str, list[tuple[str, str]]] = {}
        for c, subj in zip(self.corpus["circular_number"], self.corpus["subject"].fillna("")):
            t, when = master_topic(str(subj)), self.issued[c]
            if t and when:
                by_topic.setdefault(t, []).append((when, c))
        prev = {}
        for eds in by_topic.values():
            eds.sort()
            for (_, old), (_, new) in itertools.pairwise(eds):
                prev[new] = old
        return prev

    def cited(self, circular: str, text: str) -> list[str]:
        flat = _flat(text)
        return list(dict.fromkeys(t for raw, t in self.references.get(circular, []) if _flat(raw) in flat))

    def edges(self, circular: str, text: str) -> tuple[list[Edge], list[str]]:
        when = self.issued.get(circular, "")
        out: set[Edge] = set()
        retires = bool(SUPERSEDE_WORDS.search(text))
        for tgt in self.cited(circular, text):
            if tgt == circular:
                continue
            out.add(Edge(circular, "CITES", tgt, when))
            if retires and "" < self.issued.get(tgt, "9999") < when:
                out.add(Edge(circular, "SUPERSEDES", tgt, when))
        if circular in self.previous_edition:
            out.add(Edge(circular, "SUPERSEDES", self.previous_edition[circular], when))
        regs = sorted({regulation_name(m) for m in REGULATION.finditer(text)} - {None})
        return sorted(out, key=lambda e: (e.type, e.target)), regs

    async def extract(self, document: ParsedDocument) -> Extraction:
        c = document.metadata["circular"]
        edges, regs = self.edges(c, document.text)
        when = self.issued.get(c) or None
        ents = {circular_id(c): {"id": circular_id(c), "type": "Circular", "name": c}}
        for e in edges:
            ents[circular_id(e.target)] = {"id": circular_id(e.target), "type": "Circular", "name": e.target}
        for r in regs:
            ents[regulation_id(r)] = {"id": regulation_id(r), "type": "Regulation", "name": r}
        rels = [{"from_entity": circular_id(e.source), "type": e.type, "to_entity": circular_id(e.target),
                 **({"event_time": e.event_time} if e.event_time else {})} for e in edges]
        rels += [{"from_entity": circular_id(c), "type": "UNDER_REGULATION", "to_entity": regulation_id(r),
                  **({"event_time": when} if when else {})} for r in regs]
        return Extraction.model_validate({"entities": list(ents.values()), "relations": rels})
