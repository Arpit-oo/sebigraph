"""FastAPI app: `uvicorn sebigraph.web.server:app`.

Same retrieval, graph arm and answer prompt as the benchmark (src/sebigraph), so what the site
shows is what was measured. Spend guard: per-IP rate limit and a daily USD cap on fresh model
calls (cached replies are free; over the cap the app answers from the cache only).

Env: SEBIGRAPH_DAILY_USD, SEBIGRAPH_RATE_PER_MIN, SEBIGRAPH_PROXY_HOPS (trusted reverse proxies in front
of the app; 0 = use the socket address), SEBIGRAPH_REPO_URL and SEBIGRAPH_CONTACT (shown on the page),
SEBIGRAPH_CACHE_WRITE (where fresh model replies go; keep it outside benchmark/llm_cache).
SEBIGRAPH_MODE=lite (serverless hosts): the checker answers from a graph snapshot exported from HydraDB
(web/snapshot.py) and the example questions from their saved answers; no index, graph server or model.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import threading
import time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..answer import answer, budget
from ..config import HF_REVISION, REPORTS, write_atomic
from ..graph.edge_strength import weak_edges
from ..graph.edges import normalize_circular

STATIC = Path(__file__).parent / "static"
MODE = os.environ.get("SEBIGRAPH_MODE", "full")
LITE_ASK = ("This hosted demo answers the example questions from their saved runs. Free-text questions need the "
            "search index and a model key, which run in the full version (Docker, see the README). "
            "The citation checker above works on any text.")
DAILY_USD = float(os.environ.get("SEBIGRAPH_DAILY_USD", "3"))
PER_MIN = int(os.environ.get("SEBIGRAPH_RATE_PER_MIN", "8"))
BROWSE_PER_MIN = 60  # circular explorer and search: cheap lookups, clicked through quickly
PROXY_HOPS = int(os.environ.get("SEBIGRAPH_PROXY_HOPS", "0"))
REPO_URL = os.environ.get("SEBIGRAPH_REPO_URL", "")
CONTACT = os.environ.get("SEBIGRAPH_CONTACT", "")
# Daily spend survives restarts (a crash loop must not reset the cap). UTC day.
SPEND_FILE = Path(os.environ.get("SEBIGRAPH_SPEND_FILE", "data/spend.json"))
DATASET_REVISION = HF_REVISION[:8]
ARM_LABELS = {"graph_supersession": "HydraDB graph", "hybrid_rerank": "Vector RAG (hybrid + rerank)"}

EXAMPLES = [  # from the dev split (tuning questions), never the held-out test split
    "What is the regulatory basis for the March 2025 circular extending timelines for submission of Mutual Fund offsite inspection data, and is that basis regulation still current?",
    "Master circular for Infrastructure Investment Trusts (InvITs)",
    "If I open a new single-holder trading account, must I name someone to inherit the holdings, or can I opt out with a declaration?",
    "What documents make up the Most Important Terms and Conditions (MITC) that stock brokers must give clients free of charge, and is the stock-broker regulation underpinning this MITC requirement still current?",
    "At what shareholding threshold does an acquirer have to make a mandatory open offer under the takeover regulations?",
    "What interest rate must an AMC pay unit holders for delay in dispatching redemption or dividend proceeds?",
]


class State:
    def __init__(self) -> None:
        self.ready = False
        self.error: str | None = None
        self.lock = threading.Lock()
        self.spend_day, self.spend = _today(), 0.0
        try:
            saved = json.loads(SPEND_FILE.read_text(encoding="utf-8"))
            if saved.get("day") == str(self.spend_day):
                self.spend = float(saved["usd"])
        except (OSError, ValueError, KeyError, TypeError):
            pass
        self.hits: dict[str, deque] = defaultdict(deque)
        self.recent: dict[tuple, dict] = {}
        self.retrieval_lock = asyncio.Lock()
        self.check_lock = asyncio.Lock()  # the checker never queues questions behind it

    def load(self) -> None:
        if MODE == "lite":
            return self.load_snapshot()
        import pandas as pd

        from .. import data
        from ..evidence import Retriever

        try:
            self.r = Retriever()
            self.index = self.r.index
            _ = self.index.vectors
            self.graph_arm = self.r.graph()
            corp = data.load("corpus")
            self.meta = {
                r.circular_number: {
                    "subject": str(r.subject),
                    "date": "" if pd.isna(r.issue_date) else str(r.issue_date),
                    "url": str(r.source_url or ""),
                    "dept": str(r.issuing_department or ""),
                }
                for r in corp.itertuples()
            }
            self.cutoff = max(m["date"] for m in self.meta.values() if m["date"])
            self.set_norms()
            self.by_date: dict[str, list[str]] = defaultdict(list)
            for c, m in self.meta.items():
                if m["date"]:
                    self.by_date[m["date"]].append(c)
            self.build_replaces()
            # Warm the reranker and embedder so the first visitor is not slow.
            self.graph_arm("warm up")
            self.ready = True
        except Exception as e:  # logged; /api/health reports that startup failed
            self.error = repr(e)
            logging.getLogger(__name__).exception("startup failed")
            raise

    def load_snapshot(self) -> None:
        from .snapshot import SnapshotLookup, load

        snap = load()
        self.graph_arm = SnapshotLookup(snap["graph"])
        self.meta, self.cutoff, self.saved = snap["meta"], snap["cutoff"], snap["answers"]
        self.snapshot_exported = snap["exported"]
        self.set_norms()
        self.by_date = defaultdict(list)
        for c, m in self.meta.items():
            if m["date"]:
                self.by_date[m["date"]].append(c)
        self.build_replaces()
        self.ready = True

    def build_replaces(self) -> None:
        """Reverse of direct_supersessors: for each circular, the older circulars it retires, newest first."""
        rep: dict[str, list[str]] = defaultdict(list)
        cs = sorted(self.meta)
        with ThreadPoolExecutor(max_workers=8) as pool:
            for c, ds in zip(cs, pool.map(self.graph_arm.direct_supersessors, cs), strict=True):
                for d in ds:
                    rep[d].append(c)
        self.replaces = {k: sorted(v, key=lambda c: self.meta.get(c, {}).get("date", ""), reverse=True)
                         for k, v in rep.items()}

    def set_norms(self) -> None:
        """One regex over every corpus number, longest first; a match must not run into more letters, digits
        or "/" (so .../2021/57 never matches inside .../2021/577)."""
        self.norms = sorted(((normalize_circular(c), c) for c in self.meta), key=lambda x: -len(x[0]))
        self.norm_set = {k for k, _ in self.norms}
        self.by_norm = dict(self.norms)
        alt = "|".join(re.escape(k) for k, _ in self.norms) or "(?!)"
        self.norm_re = re.compile(rf"(?<![a-z0-9])(?:{alt})(?![a-z0-9/])")

    def allow(self, ip: str, limit: int | None = None) -> bool:
        limit = PER_MIN if limit is None else limit  # read at call time (tests patch PER_MIN)
        now = time.time()
        with self.lock:
            if len(self.hits) > 10_000:  # drop idle clients so the table cannot grow without bound
                for k in [k for k, q in self.hits.items() if not q or now - q[-1] > 60]:
                    del self.hits[k]
            q = self.hits[ip]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True

    def reserve(self, usd: float) -> bool:
        """Book a worst-case cost before a model call; False if that would pass the daily cap."""
        with self.lock:
            if self.spend_day != _today():
                self.spend_day, self.spend = _today(), 0.0
            if self.spend + usd > DAILY_USD:
                return False
            self.spend += usd
            self._save_spend()
            return True

    def settle(self, reserved: float, actual: float) -> None:
        with self.lock:
            self.spend += actual - reserved
            self._save_spend()

    def _save_spend(self) -> None:
        try:
            write_atomic(SPEND_FILE, json.dumps({"day": str(self.spend_day), "usd": round(self.spend, 6)}))
        except OSError:
            logging.getLogger(__name__).warning("could not save spend to %s", SPEND_FILE)


def _today() -> date:
    return datetime.now(UTC).date()


S = State()


@asynccontextmanager
async def lifespan(_: FastAPI):
    if MODE != "lite":
        threading.Thread(target=S.load, daemon=True).start()  # index + graph load in the background
    yield


if MODE == "lite":  # small JSON: load at import, since serverless hosts may skip the lifespan hook
    S.load()


app = FastAPI(title="SEBIGraph", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")

CSP = ("default-src 'self'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; "
       "base-uri 'none'; form-action 'self'")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


def client_ip(request: Request) -> str:
    """Socket address, or with N trusted proxies in front (HF Spaces: 1) the Nth X-Forwarded-For entry from
    the right, which the nearest trusted proxy wrote. Entries further left are client-supplied."""
    socket_ip = request.client.host if request.client else "?"
    if PROXY_HOPS <= 0:
        return socket_ip
    xff = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    return xff[-PROXY_HOPS] if len(xff) >= PROXY_HOPS else socket_ip


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    compare: bool = True


def status_of(circular: str) -> dict:
    # "no_replacement" rather than "in force": the graph finds about 85% of replacements, so absence of an
    # incoming SUPERSEDES edge is not proof the circular still applies.
    # "possibly_superseded": every direct edge in is a weak one (a reference, not rescission wording; see
    # graph/edge_strength.py), so the checker does not claim it.
    succ, lines = S.graph_arm.current_successors(circular)
    if not succ:
        return {"status": "no_replacement", "successors": [], "path": lines}
    strong = strong_successors(circular)
    # Only successors reached over strong edges are shown as replacements: a master circular that just cites
    # this one is not its replacement. With none, show the weak candidates under "possibly superseded".
    return {"status": "superseded" if strong else "possibly_superseded", "successors": (strong or succ)[:3], "path": lines}


def strong_successors(circular: str, depth: int = 4) -> list[str]:
    """Newest circulars reached from `circular` over SUPERSEDES edges that are not weak, up to `depth` hops."""
    weak, frontier, seen, out = weak_edges(), [circular], {circular}, []
    for _ in range(depth):
        nxt = []
        for c in frontier:
            ds = [d for d in S.graph_arm.direct_supersessors(c) if (d, c) not in weak and d not in seen]
            if not ds and c != circular:
                out.append(c)
            seen.update(ds)
            nxt += ds
        frontier = nxt
    return sorted(dict.fromkeys(out + frontier))


def retrieve_both(question: str, compare: bool) -> dict[str, tuple[list, float]]:
    """The benchmark's evidence (evidence.Retriever) with the shared first stage computed once.
    Timings: the vector arm's own time, and the graph arm's total."""
    from ..evidence import first_stage

    t0 = time.perf_counter()
    base = first_stage(S.index, question)
    t1 = time.perf_counter()
    graph_ev = S.r.evidence("graph_supersession", question, base=base)
    out = {"graph_supersession": (graph_ev, time.perf_counter() - t0)}
    if compare:
        out["hybrid_rerank"] = (S.r.evidence("hybrid_rerank", question, base=base), t1 - t0)
    return out


def _evidence_view(evidence: list) -> tuple[list[str], list[dict]]:
    path = [e.text for e in evidence if e.header == "GRAPH"]
    chunks = [{"n": e.n, "circular": e.circular, "header": e.header, "text": e.text[:700],
               "subject": S.meta.get(e.circular, {}).get("subject", "")}
              for e in evidence if e.header != "GRAPH"]
    return path, chunks


# Worst case per answer: ~3,500 prompt tokens and 600 output tokens at list price (llm.PRICE_*), rounded up.
RESERVE_USD = 0.005
UNAVAILABLE = ("The language model is off on this demo right now, so here is the evidence and the supersession "
               "path it would answer from. The example questions have saved answers.")


def run_arm(name: str, question: str, evidence: list, retrieval_s: float) -> dict:
    t0 = time.perf_counter()
    evidence = budget(evidence)
    path, chunks = _evidence_view(evidence)
    out = {"arm": name, "label": ARM_LABELS.get(name, name), "path": path, "evidence": chunks}
    reserved = RESERVE_USD if S.reserve(RESERVE_USD) else 0.0  # over the daily cap: saved answers only
    try:
        a = answer(question, evidence, offline=not reserved)
    except Exception as e:  # noqa: BLE001  no key, over budget, provider down: still show what the graph found
        S.settle(reserved, 0.0)
        logging.getLogger(__name__).warning("answer unavailable for %s: %r", name, e)
        cited = list(dict.fromkeys(e.circular for e in evidence if e.header != "GRAPH"))[:6]
        return {**out, "answer": "", "abstain": False, "citations": [], "unavailable": UNAVAILABLE,
                "sources": [{"circular": c, **S.meta.get(c, {}), **status_of(c), "evidence": []} for c in cited],
                "timing": {"retrieval_s": round(retrieval_s, 3), "llm_s": 0, "total_s": round(retrieval_s, 3)},
                "cost_usd": 0, "cached": False}
    reply = a.reply
    S.settle(reserved, reply.cost_usd if reply and not reply.cached else 0.0)
    by_n = {e.n: e for e in evidence}
    sources = [{"circular": c, **S.meta.get(c, {}), **status_of(c),
                "evidence": [n for n in a.citations if n in by_n and by_n[n].circular == c]}
               for c in a.cited_circulars]
    return {
        **out, "answer": a.answer, "abstain": a.abstain, "citations": a.citations, "sources": sources,
        "timing": {"retrieval_s": round(retrieval_s, 3), "llm_s": round(reply.latency_s, 3) if reply else 0,
                   "total_s": round(retrieval_s + time.perf_counter() - t0, 3)},
        "cost_usd": round(reply.cost_usd, 6) if reply else 0,
        "cached": bool(reply and reply.cached),
    }


@app.get("/")
async def index_page() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/info")
async def info() -> dict:
    base = {"repo": REPO_URL, "contact": CONTACT, "mode": MODE}
    if MODE == "lite" and S.ready:
        base["snapshot"] = S.snapshot_exported
    return {**base, "corpus": len(S.meta), "cutoff": S.cutoff, "revision": DATASET_REVISION} if S.ready else base


@app.get("/api/health")
async def health() -> dict:
    return {"ready": S.ready, "error": "startup failed; see server log" if S.error else None}


@app.get("/api/examples")
async def examples() -> list[str]:
    return EXAMPLES


@app.get("/api/benchmark")
async def benchmark() -> JSONResponse:
    p = REPORTS / "answers_test.json"
    if not p.exists():
        raise HTTPException(404, "no test report")
    return JSONResponse(json.loads(p.read_text(encoding="utf-8")))


@app.post("/api/ask")
async def ask(body: AskIn, request: Request) -> dict:
    if not S.ready:
        raise HTTPException(503, "Index and graph are still loading, try again in a minute.")
    q = body.question.strip()  # one form for the page cache and the model cache
    key = (q, body.compare)
    if key in S.recent:
        return S.recent[key]
    if MODE == "lite":
        saved = S.saved.get(q)
        if not saved:
            raise HTTPException(503, LITE_ASK)
        return saved if body.compare else {**saved, "arms": [a for a in saved["arms"] if a["arm"] == "graph_supersession"]}
    if not S.allow(client_ip(request)):
        raise HTTPException(429, f"Rate limit: {PER_MIN} questions per minute.")
    # Retrieval is CPU-bound: one worker thread, shared first stage. Model calls run in parallel.
    async with S.retrieval_lock:
        ev = await asyncio.to_thread(retrieve_both, q, body.compare)
    results = await asyncio.gather(*(asyncio.to_thread(run_arm, n, q, *ev[n]) for n in ev))
    out = {"question": q, "arms": list(results)}
    if any("unavailable" in r for r in results):
        return out  # do not pin a transient outage to this question
    S.recent[key] = out
    while len(S.recent) > 200:
        S.recent.pop(next(iter(S.recent)))
    return out


# Anything shaped like a SEBI circular number (has a slash-separated year), to flag citations we do not hold.
CIRCULAR_LIKE = re.compile(r"\b(?:SEBI/)?[A-Z][A-Za-z0-9_\-()]*(?:/[A-Za-z0-9_\-()]+){2,}/(?:19|20)\d\d(?:/\d+)?\b")
MAX_FOUND, MAX_UNKNOWN = 50, 20
REPEAL_LINE = re.compile(r"relies on (.+?), which was repealed and replaced by (.+)$")
# Hand audit of the inferred regulation replacements (see the file's _about). The benchmark graph is unchanged;
# the checker only shows a repeal it can stand behind, and says which ones were checked and how.
REPEAL_AUDIT = json.loads((Path(__file__).parents[1] / "graph" / "replaced_by_audit.json").read_text(encoding="utf-8"))


def regulation_view(lines: list[str]) -> tuple[list[dict], list[str]]:
    """Graph regulation lines -> (repeals we claim, with how each was verified; notes on edges we reject)."""
    claimed, rejected = [], []
    for line in lines:
        m = REPEAL_LINE.search(line)
        if not m:
            continue
        audit = REPEAL_AUDIT.get(f"{m[1]} -> {m[2]}", {"verdict": "unchecked", "evidence": "inferred"})
        if audit["verdict"] == "wrong":
            rejected.append(f"{m[1]}: {audit.get('note', 'inferred repeal was wrong')}")
        else:
            claimed.append({"old": m[1], "new": m[2], "evidence": audit["evidence"], "source": audit.get("source", "")})
    return claimed, rejected


PILOT_FILE = Path(os.environ.get("SEBIGRAPH_PILOT_FILE", str(Path(__file__).parents[3] / "data" / "pilot_requests.jsonl")))


PILOT_LOCK = threading.Lock()


class PilotIn(BaseModel):
    firm: str = Field(min_length=2, max_length=60)
    policies: int = Field(ge=1, le=10_000)
    email: str = Field(min_length=5, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@app.post("/api/pilot")
def pilot(body: PilotIn, request: Request) -> dict:
    """Pilot request: appended to a local JSONL file (not committed); nothing is sent anywhere."""
    if not S.allow(client_ip(request)):
        raise HTTPException(429, f"Rate limit: {PER_MIN} requests per minute.")
    if MODE == "lite":  # serverless disk is wiped between calls: do not accept a request we would lose
        raise HTTPException(503, "Pilot requests are not stored on this host; use the contact link.")
    PILOT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with PILOT_LOCK, PILOT_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), **body.model_dump()}) + "\n")
    return {"ok": True}


def resolve(number: str) -> str | None:
    """Corpus circular number for a user-typed one (spacing, case and 'SEBI/' prefix ignored)."""
    return number if number in S.meta else S.by_norm.get(normalize_circular(number.strip()))


def _brief(c: str, weak: bool = False) -> dict:
    m = S.meta.get(c, {})
    return {"circular": c, "date": m.get("date", ""), "subject": m.get("subject", "")[:300], "url": m.get("url", ""),
            "weak": weak}


@app.get("/api/circular")
async def circular(n: str, request: Request) -> dict:
    """One circular's history from the graph: what replaced it, what it replaced, the path, its regulations."""
    if not S.ready:
        raise HTTPException(503, "Index and graph are still loading, try again in a minute.")
    if not S.allow("browse:" + client_ip(request), BROWSE_PER_MIN):
        raise HTTPException(429, f"Rate limit: {BROWSE_PER_MIN} lookups per minute.")
    c = resolve(n[:300])
    if not c:
        raise HTTPException(404, "That circular number is not in our corpus.")

    def build() -> dict:
        weak = weak_edges()
        st = status_of(c)
        regs, notes = regulation_view(S.graph_arm.regulation_lines(c))
        return {**_brief(c), "subject": S.meta[c]["subject"], "dept": S.meta[c].get("dept", ""), **st,
                "regulations": regs, "regulation_notes": notes,
                "replaced_by": [_brief(d, (d, c) in weak) for d in S.graph_arm.direct_supersessors(c)],
                "replaces": [_brief(o, (c, o) in weak) for o in S.replaces.get(c, [])],
                "cutoff": S.cutoff}

    return await asyncio.to_thread(build)


@app.get("/api/search")
async def search(q: str, request: Request) -> list[dict]:
    """Circulars whose number contains the query, or whose subject has every query word; newest first, 12 max."""
    if not S.ready:
        raise HTTPException(503, "Index and graph are still loading, try again in a minute.")
    if not S.allow("browse:" + client_ip(request), BROWSE_PER_MIN):
        raise HTTPException(429, f"Rate limit: {BROWSE_PER_MIN} lookups per minute.")
    q = q.strip()[:200]
    key, words = normalize_circular(q), re.findall(r"[a-z0-9]+", q.lower())
    if len(key) < 3 or not words:
        return []
    by_number = [c for k, c in S.norms if key in k]
    by_subject = [c for c, m in S.meta.items()
                  if c not in by_number and all(re.search(rf"\b{re.escape(w)}", m["subject"].lower()) for w in words)]
    newest = lambda cs: sorted(cs, key=lambda c: S.meta[c]["date"], reverse=True)
    hits = (newest(by_number) + newest(by_subject))[:12]
    return await asyncio.to_thread(lambda: [{**_brief(c), "subject": S.meta[c]["subject"][:200],
                                             "status": status_of(c)["status"]} for c in hits])


class CheckIn(BaseModel):
    text: str = Field(min_length=3, max_length=20_000)


def find_circulars(text: str) -> list[str]:
    """Corpus circular numbers mentioned in pasted text (spacing- and case-insensitive), in order."""
    # Join spaces around "/" and "-" (PDF line breaks inside a number) but keep word boundaries elsewhere.
    flat = re.sub(r"\s*([/\-])\s*", r"\1", text.lower())
    return list(dict.fromkeys(S.by_norm[m.group(0)] for m in S.norm_re.finditer(flat)))


MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
DATED = re.compile(  # "circular ... dated October 22, 2021" / "circular dated 22nd Oct 2021"
    rf"circular[^.;\n]{{0,80}}?\bdated\s+(?:{_MON}\s+(\d{{1,2}}),?\s+(\d{{4}})|(\d{{1,2}})(?:st|nd|rd|th)?\s+{_MON},?\s+(\d{{4}}))",
    re.IGNORECASE)


def find_by_date(text: str, skip: set[str]) -> list[dict]:
    """Circulars cited by issue date only ("SEBI circular dated 22 Oct 2021"): candidates from the corpus with
    that issue date, at most 3, so the user can confirm which one the policy means."""
    out = []
    for m in DATED.finditer(text):
        mon, day, year = (m.group(1), m.group(2), m.group(3)) if m.group(1) else (m.group(5), m.group(4), m.group(6))
        iso = f"{year}-{MONTHS[mon.lower()[:3]]:02d}-{int(day):02d}"
        cands = [c for c in S.by_date.get(iso, []) if c not in skip]
        if 0 < len(cands) <= 3:
            out.append({"phrase": m.group(0)[m.group(0).lower().rfind("dated"):], "date": iso, "candidates": sorted(cands)})
            skip.update(cands)
    return out


def find_unknown(text: str) -> list[str]:
    """Circular-shaped strings in the text that match nothing in the corpus (normalised once each)."""
    out = []
    for raw in dict.fromkeys(m.group(0).rstrip(".,;)") for m in CIRCULAR_LIKE.finditer(text)):
        u = normalize_circular(raw)
        if u in S.norm_set:
            continue
        out.append(raw)
        if len(out) >= MAX_UNKNOWN:
            break
    return out


def check_text(text: str) -> dict:
    numbers = find_circulars(text)[:MAX_FOUND]
    dated = find_by_date(text, set(numbers))
    by_date = [(c, d["phrase"]) for d in dated for c in d["candidates"]][: MAX_FOUND - len(numbers)]
    rows = []
    for n, phrase in [(n, None) for n in numbers] + by_date:
        st = status_of(n)
        regs, notes = regulation_view(S.graph_arm.regulation_lines(n))
        rows.append({"circular": n, **S.meta[n], **st, "matched_by_date": phrase,
                     "successor_meta": {s: S.meta.get(s, {}) for s in st["successors"]},
                     "regulations": regs, "regulation_notes": notes})
    return {"found": len(rows), "circulars": rows, "unknown": find_unknown(text), "corpus": len(S.meta),
            "cutoff": S.cutoff, "revision": DATASET_REVISION}


MAX_FILE_BYTES = 4_000_000  # Vercel's request limit is 4.5 MB
MAX_FILE_CHARS = 400_000


def file_text(raw: bytes) -> str:
    """Plain text of an uploaded policy: PDF (pypdf), Word .docx (its XML, tags dropped) or UTF-8 text."""
    import io
    import zipfile
    from html import unescape

    if raw.startswith(b"%PDF"):
        from pypdf import PdfReader

        return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(raw)).pages)
    if raw.startswith(b"PK"):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if "word/document.xml" not in z.namelist():
                raise ValueError("That zip file is not a Word .docx document.")
            xml = z.read("word/document.xml").decode("utf-8", "replace")
        # Paragraph and line breaks become newlines; runs inside a paragraph join directly, so a circular
        # number split across formatting runs stays whole.
        xml = re.sub(r"</w:p>|<w:br[^>]*/>|<w:tab/>", "\n", xml)
        return unescape(re.sub(r"<[^>]+>", "", xml))
    for enc in ("utf-8", "utf-16", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("Could not read that file as text.")


@app.post("/api/check-file")
async def check_file(request: Request) -> dict:
    """Citation check on an uploaded file (raw request body). Same deterministic check as /api/check."""
    if not S.ready:
        raise HTTPException(503, "Index and graph are still loading, try again in a minute.")
    if not S.allow(client_ip(request)):
        raise HTTPException(429, f"Rate limit: {PER_MIN} requests per minute.")
    raw = await request.body()
    if not raw:
        raise HTTPException(422, "The file is empty.")
    if len(raw) > MAX_FILE_BYTES:
        raise HTTPException(413, "Files up to 4 MB. Split the document or paste the relevant sections.")
    try:
        text = await asyncio.to_thread(file_text, raw)
    except Exception as e:
        raise HTTPException(422, f"Could not read that file: {e}") from e
    if not text.strip():
        raise HTTPException(422, "No text found in that file (a scanned PDF needs OCR first).")
    async with S.check_lock:
        out = await asyncio.to_thread(check_text, text[:MAX_FILE_CHARS])
    return {**out, "chars": len(text), "truncated": len(text) > MAX_FILE_CHARS}


@app.post("/api/check")
async def check(body: CheckIn, request: Request) -> dict:
    """Deterministic citation check: no model call. Status comes from the supersession graph."""
    if not S.ready:
        raise HTTPException(503, "Index and graph are still loading, try again in a minute.")
    if not S.allow(client_ip(request)):
        raise HTTPException(429, f"Rate limit: {PER_MIN} requests per minute.")
    async with S.check_lock:  # CPU-bound text scan: off the event loop, one at a time, separate from questions
        return await asyncio.to_thread(check_text, body.text)
