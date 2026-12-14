from sebigraph.eval.retrieval_eval import score_query
from sebigraph.retrieval.index import Hit, Index


def test_recall_mrr_and_leak():
    s = score_query(["A", "B", "C", "D", "E", "F"], gold=["B", "Z"], must_not=["E"])
    assert s["recall@1"] == 0.0
    assert s["recall@5"] == 0.5
    assert s["mrr"] == 0.5
    assert s["leak@5"] == 1.0


def test_no_gold_skips_recall():
    assert score_query(["A"], gold=[], must_not=[]) == {}


def test_rrf_rewards_agreement():
    fused = Index.rrf([Hit(1, 9), Hit(2, 8)], [Hit(2, 0.9), Hit(3, 0.8)])
    assert fused[0].chunk == 2


def _q(**kw):
    base = {"relevant_circulars": ["G"], "must_contain": ["15 per cent"], "must_not_contain": [],
            "must_not_cite": ["OLD"], "abstain": False}
    return {**base, **kw}


def test_answer_scoring():
    from sebigraph.answer import Answer
    from sebigraph.eval.answer_eval import score

    ok = Answer("Interest at 15% per annum", [1], False, ["G"])
    assert score(_q(), ok)["correct"] == 1.0
    leaky = Answer("Interest at 15% per annum", [1, 2], False, ["G", "OLD"])
    assert score(_q(), leaky)["correct"] == 0.0
    assert score(_q(abstain=True), Answer("", [], True))["correct"] == 1.0
    assert score(_q(), Answer("", [], True))["correct"] == 0.0


def test_llm_disabled_by_default(monkeypatch):
    import pytest

    from sebigraph import llm

    monkeypatch.delenv("SEBIGRAPH_ALLOW_LLM", raising=False)
    monkeypatch.setattr(llm, "_client", None)
    with pytest.raises(RuntimeError, match="disabled"):
        llm._get_client()
