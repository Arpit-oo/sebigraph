"""SelfGraph LLM extraction: circular text -> SUPERSEDES / ISSUED_UNDER / REPLACES facts.

For every circular whose text talks about rescinding, superseding or repealing, SelfGraph's
`insert.text` reads those passages with a schema-constrained LLM and writes the facts into a
scratch namespace. The extracted circular->circular edges are mapped onto corpus circular numbers
and saved to benchmark/selfgraph_edges.json (committed), so the graph can be rebuilt without a
key. No gold data is read here.

    SEBIGRAPH_ALLOW_LLM=1 OPENAI_API_KEY=... uv run python -m sebigraph.graph.extract [--limit N]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import shutil
from pathlib import Path

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")  # litellm: no remote price-map fetch

from selfgraph import KuzuStore, LLMConfig, SelfGraph

from .. import data
from ..config import BENCH, DATA, write_atomic
from ..llm import MODEL

OUT = BENCH / "selfgraph_edges.json"
STORE = DATA / "selfgraph-extract.kuzu"
MAX_CHARS = 16_000  # per circular; the longest master-circular rescission lists are cut here
WINDOW = 500  # characters of context on each side of a circular reference


SCHEMA = {
    "name": "sebi-supersession",
    "entities": [
        {"name": "Circular", "description": "A SEBI circular, named by its circular number exactly as written, "
                                            "e.g. SEBI/HO/MRD/DP/CIR/P/2016/96 or CIR/MRD/DP/16/2013."},
        {"name": "Regulation", "description": "A SEBI regulation named with its year, e.g. "
                                              "SEBI (Mutual Funds) Regulations, 1996."},
    ],
    "relations": [
        {"type": "SUPERSEDES", "from": {"types": ["Circular"]}, "to": {"types": ["Circular"]},
         "aliases": ["RESCINDS", "WITHDRAWS", "REPLACES_CIRCULAR", "SUPERCEDES", "REPEALS"],
         "description": "The newer circular rescinds, supersedes, withdraws or replaces the older circular."},
        {"type": "ISSUED_UNDER", "from": {"types": ["Circular"]}, "to": {"types": ["Regulation"]},
         "description": "The circular is issued under, or relies on, the regulation."},
        {"type": "REPLACES", "from": {"types": ["Regulation"]}, "to": {"types": ["Regulation"]},
         "description": "The newer regulation repeals and replaces the older regulation."},
    ],
}
INSTRUCTIONS = {
    "entities": "Name every circular by its circular number exactly as printed. Name regulations as "
                "'SEBI (<name>) Regulations, <year>'. Ignore people, companies and departments.",
    "relations": "Only state SUPERSEDES when the text says the older circular is rescinded, superseded, "
                 "withdrawn, repealed or replaced (fully or by a master circular). Merely citing or "
                 "modifying a circular is not superseding it. The circular this text belongs to is named "
                 "in its first line.",
}


def passages() -> dict[str, tuple[str, str, str]]:
    """circular -> (issue date, subject, text): every place the circular mentions another circular,
    with WINDOW characters of context on each side, so the LLM sees the rescind/supersede wording."""
    ch = data.load("chunks")
    corp = data.load("corpus").set_index("circular_number")
    cites = data.load("citations")
    text_of = ch.groupby("circular_number")["text"].apply(lambda t: "\n".join(t)).to_dict()
    out = {}
    for c, grp in cites.groupby("source_doc_id", sort=True):
        full = text_of.get(c, "")
        if not full or c not in corp.index:
            continue
        spans: list[tuple[int, int]] = []
        for ref in dict.fromkeys(grp["raw_reference"]):
            for m in re.finditer(re.escape(ref), full):
                spans.append((max(0, m.start() - WINDOW), min(len(full), m.end() + WINDOW)))
        merged: list[list[int]] = []
        for lo, hi in sorted(spans):
            if merged and lo <= merged[-1][1]:
                merged[-1][1] = max(merged[-1][1], hi)
            else:
                merged.append([lo, hi])
        text = "\n...\n".join(full[lo:hi] for lo, hi in merged)[:MAX_CHARS]
        out[c] = (str(corp.at[c, "issue_date"]), str(corp.at[c, "subject"]), text)
    return out


async def extract(limit: int | None) -> dict:
    if os.environ.get("SEBIGRAPH_ALLOW_LLM") != "1":
        raise SystemExit("LLM calls are disabled. Set SEBIGRAPH_ALLOW_LLM=1.")
    key = os.environ.get("SEBIGRAPH_LLM_API_KEY") or os.environ["OPENAI_API_KEY"]
    done_path = DATA / "selfgraph_done.json"  # resumable: circulars already extracted into STORE
    if os.environ.get("SEBIGRAPH_EXTRACT_FRESH") == "1":
        for p in (STORE, Path(f"{STORE}.wal"), done_path):
            if p.exists():
                shutil.rmtree(p) if p.is_dir() else p.unlink()
    done = set(json.loads(done_path.read_text())) if done_path.exists() else set()
    llm = LLMConfig(provider="openai", model=MODEL, api_key=key, temperature=0.0, concurrency=6)
    docs = [d for d in list(passages().items())[:limit] if d[0] not in done]
    sem = asyncio.Semaphore(6)
    async with SelfGraph(store=KuzuStore(str(STORE)), namespace="sebi_extract", llm=llm,
                         schema=SCHEMA, schema_mode="warn") as g:
        async def one(c: str, date: str, subject: str, text: str) -> None:
            async with sem:
                head = f"This text is from SEBI circular {c}, issued {date}, titled: {subject}\n\n"
                try:
                    await g.insert.text(head + text, source_id=c, event_time=date, instructions=INSTRUCTIONS)
                    done.add(c)
                    write_atomic(done_path, json.dumps(sorted(done)))
                except Exception as e:  # noqa: BLE001 -- one bad document must not stop the run
                    print("failed", c, repr(e)[:200])

        await asyncio.gather(*(one(c, *v) for c, v in docs))
        return await g.export_facts()


def _alnum(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def to_edges(facts: dict) -> list[dict]:
    """Extracted relations mapped onto corpus circular numbers.

    The LLM names endpoints loosely ("Circular No. CIR/CFD/DIL3/18/2015"), so an endpoint maps to the
    longest corpus circular number contained in its letters and digits; unmapped targets are dropped. A source
    that names no circular ("This circular") is the circular the text came from (SelfGraph evidence source_id).
    """
    corp = data.load("corpus")
    norms = sorted(((_alnum(c), c) for c in corp["circular_number"]), key=lambda x: -len(x[0]))
    issued = dict(zip(corp["circular_number"], corp["issue_date"].fillna("").astype(str)))

    def circular(name: str) -> str | None:
        n = _alnum(name)
        return next((c for k, c in norms if k in n), None)

    def origin(r: dict) -> str | None:
        # The circular whose text the fact came from ("This circular", "the Master Circular", "Appendix ...").
        ev = r.get("evidence") or []
        sid = ev[0].get("source_id") if ev and isinstance(ev[0], dict) else None
        return sid if sid in issued else None

    name = {e["id"]: e["name"] for e in facts.get("entities", [])}
    out = {}
    for r in facts.get("relations", []):
        src, dst = name.get(r.get("from_entity")), name.get(r.get("to_entity"))
        if not src or not dst:
            continue
        if r["type"] == "SUPERSEDES":
            s_, t_ = circular(src) or origin(r), circular(dst)
            if s_ and t_ and s_ != t_:
                out[(s_, "SUPERSEDES", t_)] = issued.get(s_, "")
        elif r["type"] in ("ISSUED_UNDER", "REPLACES"):
            out[(src, r["type"], dst)] = ""
    return [{"source": s_, "type": t, "target": d, "event_time": w} for (s_, t, d), w in sorted(out.items())]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()
    facts = asyncio.run(extract(args.limit))
    (DATA / "selfgraph_facts.json").write_text(json.dumps(facts, indent=1, default=str), encoding="utf-8")
    uniq = to_edges(facts)
    OUT.write_text(json.dumps(uniq, indent=1), encoding="utf-8")
    by_type: dict[str, int] = {}
    for e in uniq:
        by_type[e["type"]] = by_type.get(e["type"], 0) + 1
    print(f"{len(uniq)} edges {by_type} -> {OUT}")


if __name__ == "__main__":
    main()
