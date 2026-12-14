"""Which SUPERSEDES edges rest on weak evidence. Used by the citation checker to say "possibly superseded"
instead of "superseded"; the benchmark graph and its frozen numbers are unchanged.

The rule extractor adds A SUPERSEDES B when A cites older B and rescission wording appears anywhere in A.
A hand audit of 50 random edges (benchmark/results/supersedes_hand_audit.json) found the wrong ones are
references: a master circular for one entity type pointing at another master circular or a cross-cutting
framework ("IAs are advised to refer to ..."). An edge is weak when, at every place B is cited in A,
- no rescission word appears within 300 characters before or 200 after, and
- B is a master circular on another topic, or the citation is introduced by "refer to".
Master-circular editions (same topic, later date) are always strong. Rule fitted on the 50 audited edges and
checked on 35 fresh ones (18 of 20 kept edges right, 15 of 15 flagged edges wrong); see the README.

    python -m sebigraph.graph.edge_strength   # rewrites edge_strength.json
"""

import json
import re
from functools import cache
from pathlib import Path

from sebigraph.graph.edges import master_topic

PATH = Path(__file__).with_name("edge_strength.json")
NEAR = re.compile(r"supersed|rescind|withdrawn|repeal", re.IGNORECASE)
REFER = re.compile(r"\brefer(?:red)? to\b|kindly refer", re.IGNORECASE)


def _is_master(subject: str, text: str) -> bool:
    s = subject.strip().lower()
    return s.startswith("master circular") or (s in ("", "nan") and "master circular" in text[:300].lower())


def build() -> list[tuple[str, str]]:
    from sebigraph.graph.extractor import SebiExtractor

    x = SebiExtractor()
    corp = x.corpus.set_index("circular_number")
    weak = []
    for src, text in zip(x.corpus["circular_number"], x.corpus["text"].fillna(""), strict=True):
        edges, _ = x.edges(src, text)
        flat = re.sub(r"\s+", " ", text)
        for e in edges:
            if e.type != "SUPERSEDES" or x.previous_edition.get(src) == e.target:
                continue
            raws = {re.sub(r"\s+", " ", r) for r, t in x.references.get(src, []) if t == e.target}
            pos = [m.start() for r in raws for m in re.finditer(re.escape(r), flat)]
            if any(NEAR.search(flat[max(0, p - 300) : p + 200]) for p in pos):
                continue
            tsub, ssub = str(corp.at[e.target, "subject"]), str(corp.at[src, "subject"])
            other_master = _is_master(tsub, str(corp.at[e.target, "text"])) and master_topic(ssub) != master_topic(tsub)
            referred = bool(pos) and all(REFER.search(flat[max(0, p - 120) : p]) for p in pos)
            if other_master or referred:
                weak.append((src, e.target))
    return sorted(weak)


@cache
def weak_edges() -> frozenset[tuple[str, str]]:
    return frozenset(tuple(p) for p in json.loads(PATH.read_text(encoding="utf-8"))["weak"])


if __name__ == "__main__":
    w = build()
    PATH.write_text(json.dumps({"_about": __doc__.strip().splitlines()[0], "weak": w}, indent=1) + "\n", encoding="utf-8")
    print(len(w), "weak SUPERSEDES edges")
