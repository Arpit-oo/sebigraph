"""Web app guards and the deterministic checker, with a stub state (no index, no graph server, no model)."""

import pytest
from fastapi.testclient import TestClient

import sebigraph.web.server as srv
from sebigraph.answer import parse

FVCI = "SEBI (Foreign Venture Capital Investors) Regulations, 2000"
SB = "SEBI (Stock Brokers) Regulations, 1992"


class _Arm:
    def current_successors(self, c, depth=4):
        return (["CIR/NEW/2025"], ["CIR/NEW/2025 supersedes CIR/OLD/2020 (issued 2025-01-01)"]) if c == "CIR/OLD/2020" else ([], [])

    def direct_supersessors(self, c):
        return ["CIR/NEW/2025"] if c == "CIR/OLD/2020" else []

    def regulation_lines(self, c):
        return [f"{c} relies on {SB}, which was repealed and replaced by SEBI (Stock Brokers) Regulations, 2026",
                (f"{c} relies on {FVCI}, which was repealed and replaced by "
                 "SEBI (Foreign Venture Capital Investors) Regulations, 2024")] if c == "CIR/OLD/2020" else []


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(srv, "SPEND_FILE", tmp_path / "spend.json")
    s = srv.State()
    s.meta = {c: {"subject": "s", "date": "2020-01-01", "url": "javascript:alert(1)", "dept": ""}
              for c in ("CIR/OLD/2020", "CIR/NEW/2025", "CIR/A/B/2021/57")}
    s.set_norms()
    s.by_date = {"2020-01-01": ["CIR/OLD/2020", "CIR/NEW/2025", "CIR/A/B/2021/57"], "2021-10-22": ["CIR/A/B/2021/57"]}
    s.graph_arm, s.cutoff, s.ready = _Arm(), "2026-08-12", True
    monkeypatch.setattr(srv, "S", s)
    monkeypatch.setattr(srv, "PILOT_FILE", tmp_path / "pilot.jsonl")
    return TestClient(srv.app)  # no `with`: the lifespan (index + graph load) does not run


def test_check_finds_status_flags_unknown_and_drops_audited_wrong_repeal(client):
    r = client.post("/api/check", json={"text": "Per sebi/ cir/old/2020 and CIR/XYZ/ABC/2021/577."}).json()
    row = r["circulars"][0]
    assert r["found"] == 1 and row["status"] == "superseded" and row["successors"] == ["CIR/NEW/2025"]
    assert [x["old"] for x in row["regulations"]] == [SB]  # stock brokers repeal: confirmed in the corpus
    assert row["regulations"][0]["evidence"] == "corpus"
    assert "amendment" in row["regulation_notes"][0]  # FVCI 2024 was an amendment: not claimed
    assert r["unknown"] == ["CIR/XYZ/ABC/2021/577"]


def test_check_input_is_capped(client):
    assert client.post("/api/check", json={"text": "x" * 20_001}).status_code == 422


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(srv, "PER_MIN", 2)
    codes = [client.post("/api/check", json={"text": "CIR/OLD/2020"}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_forwarded_for_is_ignored_without_trusted_proxy(client, monkeypatch):
    monkeypatch.setattr(srv, "PER_MIN", 1)
    h = lambda ip: {"x-forwarded-for": ip}
    assert client.post("/api/check", json={"text": "abc"}, headers=h("1.1.1.1")).status_code == 200
    assert client.post("/api/check", json={"text": "abc"}, headers=h("2.2.2.2")).status_code == 429
    monkeypatch.setattr(srv, "PROXY_HOPS", 1)  # behind one proxy: the last entry is the client
    assert client.post("/api/check", json={"text": "abc"}, headers=h("evil, 3.3.3.3")).status_code == 200


def test_over_budget_answers_from_cache_only_and_outages_are_not_pinned(client, monkeypatch):
    seen = []
    monkeypatch.setattr(srv, "retrieve_both", lambda q, compare: {"graph_supersession": ([], 0.1)})

    def fake_answer(q, ev, offline=False):
        seen.append(offline)
        raise RuntimeError("cache miss")

    monkeypatch.setattr(srv, "answer", fake_answer)
    srv.S.spend = srv.DAILY_USD  # cap reached
    r = client.post("/api/ask", json={"question": "anything new?"})
    assert r.status_code == 200 and seen == [True] and "unavailable" in r.json()["arms"][0]
    assert not srv.S.recent  # an unavailable answer is not cached


def test_cached_question_skips_rate_limit(client, monkeypatch):
    monkeypatch.setattr(srv, "PER_MIN", 0)
    srv.S.recent[("why?", True)] = {"question": "why?", "arms": []}
    assert client.post("/api/ask", json={"question": "why?"}).status_code == 200


def test_circular_cited_by_date_is_offered_as_candidate(client):
    rows = client.post("/api/check", json={"text": "As per SEBI circular dated October 22, 2021 we ..."}).json()["circulars"]
    assert [(r["circular"], r["matched_by_date"]) for r in rows] == [("CIR/A/B/2021/57", "dated October 22, 2021")]
    rows = client.post("/api/check", json={"text": "the circular dated 22nd Oct 2021 and CIR/A/B/2021/57"}).json()["circulars"]
    assert [r["circular"] for r in rows] == ["CIR/A/B/2021/57"]  # already cited by number: not repeated
    assert client.post("/api/check", json={"text": "circular dated 1 Jan 2020"}).json()["found"] == 3  # up to 3 candidates


def test_spend_survives_restart(client):
    srv.S.reserve(0.004)
    srv.S.settle(0.004, 0.001)
    assert abs(srv.State().spend - 0.001) < 1e-9


def test_fresh_answer_settles_real_cost(client, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(srv, "retrieve_both", lambda q, compare: {"graph_supersession": ([], 0.1)})
    reply = SimpleNamespace(cost_usd=0.0012, cached=False, latency_s=1.0)
    monkeypatch.setattr(srv, "answer", lambda q, ev, offline=False: SimpleNamespace(
        reply=reply, answer="a", abstain=False, citations=[], cited_circulars=[]))
    assert client.post("/api/ask", json={"question": " what now? "}).json()["question"] == "what now?"
    assert abs(srv.S.spend - 0.0012) < 1e-9


def test_proxy_hops_take_the_rightmost_untrusted_address(client, monkeypatch):
    monkeypatch.setattr(srv, "PROXY_HOPS", 1)
    monkeypatch.setattr(srv, "PER_MIN", 1)
    h = {"x-forwarded-for": "6.6.6.6, 1.2.3.4"}
    assert client.post("/api/check", json={"text": "CIR/OLD/2020"}, headers=h).status_code == 200
    spoof = {"x-forwarded-for": "7.7.7.7, 1.2.3.4"}  # attacker rotates the left part; the proxy-added part is the same
    assert client.post("/api/check", json={"text": "CIR/OLD/2020"}, headers=spoof).status_code == 429


def test_strong_successors_follow_strong_edges_over_hops(client, monkeypatch):
    chain = {"A": ["B"], "B": ["C", "M"], "C": [], "M": []}  # B retires A; C retires B; M cites B only (weak)
    monkeypatch.setattr(srv.S.graph_arm, "direct_supersessors", lambda c: chain.get(c, []), raising=False)
    monkeypatch.setattr(srv, "weak_edges", lambda: frozenset({("M", "B")}))
    assert srv.strong_successors("A") == ["C"]


def test_pilot_request_is_stored_locally(client):
    ok = client.post("/api/pilot", json={"firm": "Stock broker", "policies": 12, "email": "a@b.co"})
    assert ok.status_code == 200 and "a@b.co" in srv.PILOT_FILE.read_text(encoding="utf-8")
    assert client.post("/api/pilot", json={"firm": "x", "policies": 1, "email": "nope"}).status_code == 422


def test_security_headers(client):
    h = client.get("/api/health").headers
    assert "script-src 'self'" in h["content-security-policy"] and h["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize(("text", "expect_error"), [
    ('{"answer": "a", "citations": [1], "abstain": false}', False),
    ('Sure: {"answer": "a", "citations": [2], "abstain": false}', False),
    ('["not", "an", "object"]', True),
    ('{"answer": "a", "citations": "1"}', False),
])
def test_parse_never_raises(text, expect_error):
    obj, err = parse(text)
    assert err is expect_error and isinstance(obj, dict) and isinstance(obj.get("citations", []), list)


def test_number_inside_a_longer_number_is_not_a_match(client):
    r = client.post("/api/check", json={"text": "See CIR/A/B/2021/577 and CIR/A/B/2021/57."}).json()
    assert [c["circular"] for c in r["circulars"]] == ["CIR/A/B/2021/57"]
    assert r["unknown"] == ["CIR/A/B/2021/577"]  # a longer number is not 'known' because a corpus number is its prefix


def test_spend_is_reserved_before_the_call(monkeypatch, tmp_path):
    monkeypatch.setattr(srv, "SPEND_FILE", tmp_path / "spend.json")
    s = srv.State()
    n = sum(s.reserve(srv.RESERVE_USD) for _ in range(10_000))
    assert n == int(srv.DAILY_USD / srv.RESERVE_USD + 1e-9)  # concurrent callers cannot all pass the cap check
    s.settle(srv.RESERVE_USD, 0.0)
    assert s.reserve(srv.RESERVE_USD)  # an unused reservation is returned


def test_disabled_llm_fails_fast_without_retrying(monkeypatch):
    import time

    from sebigraph import llm

    monkeypatch.delenv("SEBIGRAPH_ALLOW_LLM", raising=False)
    monkeypatch.setattr(llm, "_client", None)
    t = time.perf_counter()
    with pytest.raises(RuntimeError, match="disabled"):
        llm.chat("system", f"never cached {t}")
    assert time.perf_counter() - t < 1


def test_weak_only_edge_is_possibly_superseded(client, monkeypatch):
    monkeypatch.setattr(srv, "weak_edges", lambda: frozenset({("CIR/NEW/2025", "CIR/OLD/2020")}))
    row = client.post("/api/check", json={"text": "CIR/OLD/2020"}).json()["circulars"][0]
    assert row["status"] == "possibly_superseded" and row["successors"] == ["CIR/NEW/2025"]


def test_weak_edge_list_matches_hand_audit():
    """The committed weak list flags 7 of the 8 audited wrong edges and none of the 41 correct or scoped ones."""
    import json

    from sebigraph.config import ROOT
    from sebigraph.graph.edge_strength import weak_edges

    audit = json.loads((ROOT / "benchmark/results/supersedes_hand_audit.json").read_text(encoding="utf-8"))
    flagged = {v: sum((e["source"], e["target"]) in weak_edges() for e in audit["edges"] if e["verdict"] == v)
               for v in ("correct", "scoped", "wrong")}
    assert flagged == {"correct": 0, "scoped": 0, "wrong": 7}
