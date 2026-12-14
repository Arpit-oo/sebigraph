"""Answer generation over numbered evidence. Same prompt, model and budget for every arm."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .llm import Reply, chat

SYSTEM = """You answer questions about SEBI (Securities and Exchange Board of India) circulars.
Use only the numbered evidence. Quote exact wording from the evidence for names, numbers, dates and periods.
Cite evidence numbers for every claim. If a circular has been superseded or repealed and the evidence shows it, say so,
and cite the circular now in force rather than the superseded one, unless the question asks how the rules stood at an earlier date.
If the evidence does not answer the question, abstain.
Reply with JSON: {"answer": str, "citations": [int], "abstain": bool}"""

MAX_EVIDENCE_TOKENS = 3000  # same budget for every arm (approx. 4 chars per token)


@dataclass
class Evidence:
    n: int
    circular: str
    text: str
    header: str = ""


@dataclass
class Answer:
    answer: str
    citations: list[int]
    abstain: bool
    cited_circulars: list[str] = field(default_factory=list)
    reply: Reply | None = None
    parse_error: bool = False


def render(evidence: list[Evidence]) -> str:
    return "\n\n".join(f"[{e.n}] {e.header}\n{e.text}" for e in evidence)


def budget(evidence: list[Evidence], max_tokens: int = MAX_EVIDENCE_TOKENS) -> list[Evidence]:
    out, used = [], 0
    for e in evidence:
        cost = (len(e.header) + len(e.text)) // 4 + 4
        if used + cost > max_tokens:
            break
        out.append(e)
        used += cost
    return out


def parse(text: str) -> tuple[dict, bool]:
    """Model reply -> (object, parse_error). Anything that is not a JSON object becomes a plain answer."""
    fallback = {"answer": text, "citations": [], "abstain": False}
    for candidate in (text, *(m.group(0) for m in [re.search(r"\{.*\}", text, re.DOTALL)] if m)):
        try:
            obj = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            if not isinstance(obj.get("citations", []), list):
                obj["citations"] = []
            return obj, False
    return fallback, True


def answer(question: str, evidence: list[Evidence], *, offline: bool = False) -> Answer:
    evidence = budget(evidence)
    reply = chat(SYSTEM, f"Question: {question}\n\nEvidence:\n{render(evidence)}", offline=offline)
    obj, err = parse(reply.text)
    cites = [int(c) for c in obj.get("citations", []) if str(c).isdigit()]
    by_n = {e.n: e.circular for e in evidence}
    cited = list(dict.fromkeys(by_n[c] for c in cites if c in by_n))
    return Answer(
        answer=str(obj.get("answer", "")),
        citations=cites,
        abstain=bool(obj.get("abstain", False)),
        cited_circulars=cited,
        reply=reply,
        parse_error=err,
    )
