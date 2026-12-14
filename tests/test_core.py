"""Core claims: split integrity, replay integrity, graph-arm ordering, paired statistics."""

import hashlib
import json

import numpy as np
import pandas as pd
import pytest

from sebigraph.answer import SYSTEM, Evidence
from sebigraph.config import RAW
from sebigraph.eval.answer_eval import paired
from sebigraph.evidence import GRAPH_ARMS, cache_path, evidence_from_lines
from sebigraph.graph.arm import GraphArm
from sebigraph.retrieval.index import Hit
from tests.fixtures import _graph

HAVE_DATA = (RAW / "golden.parquet").exists()
REPORTED_ARMS = ["dense", "hybrid_rerank", "hybrid_rerank_inforce", "graph_supersession", "graph_supersession_nolines"]


def test_system_prompt_is_frozen():
    """Every cached reply was produced with this prompt; editing it must be a deliberate, visible change."""
    assert hashlib.sha256(SYSTEM.encode()).hexdigest()[:16] == "45784a5261385c46"


def test_cache_key_is_arm_and_query():
    p = cache_path("hybrid_rerank", "q")
    assert p.parent.name == "hybrid_rerank"
    assert p.stem == hashlib.sha256(b"hybrid_rerank\nq").hexdigest()


@pytest.mark.skipif(not HAVE_DATA, reason="needs `make data`")
def test_split_is_disjoint_complete_and_reproducible():
    from sebigraph import data, split

    dev, test = split.ids("dev"), split.ids("test")
    assert (len(dev), len(test)) == (65, 195)
    assert not set(dev) & set(test)
    assert set(dev) | set(test) == set(data.golden()["id"])
    on_disk = json.loads(split.SPLIT_PATH.read_text())
    assert split.make_split()["test"] == on_disk["test"]


@pytest.mark.skipif(not HAVE_DATA, reason="needs `make data`")
def test_every_reported_test_prompt_is_replayable():
    from sebigraph import data, split

    g = data.golden().set_index("id")
    missing = [(a, q) for a in REPORTED_ARMS for q in split.ids("test") if not cache_path(a, g.at[q, "query"]).exists()]
    assert not missing


@pytest.mark.skipif(not HAVE_DATA, reason="needs `make data`")
def test_demo_examples_are_not_test_questions():
    from sebigraph import data, split
    from sebigraph.web.server import EXAMPLES

    test_q = set(data.golden().set_index("id").loc[split.ids("test"), "query"])
    assert not set(EXAMPLES) & test_q


class _VecIndex:
    """Four chunks: C/2015 (retired by B, then A), B/2020, A/2024 (in force), X (unrelated)."""

    circular = np.array(["CIR/C/2015", "CIR/B/2020", "CIR/A/2024", "CIR/X/2019"])
    chunks = pd.DataFrame({"circular_number": list(circular), "issue_date": ["2015", "2020", "2024", "2019"]})
    vectors = np.eye(4, dtype=np.float32)

    def embed_query(self, q):
        return np.array([0.9, 0.1, 0.5, 0.2], dtype=np.float32)

    def circulars(self, hits):
        return list(dict.fromkeys(self.circular[h.chunk] for h in hits))


def test_successor_goes_right_before_retired_circular():
    g = _graph()
    g.insert.facts({"entities": [{"id": "circular:cir-x-2019", "type": "Circular", "name": "CIR/X/2019"}],
                    "relations": []})
    arm = GraphArm(_VecIndex(), graph=g)
    base = [Hit(0, 0.9), Hit(3, 0.8)]
    res = arm("q", base=base)
    assert [h.chunk for h in res.hits] == [2, 0, 3]  # A inserted before C; C kept; X untouched
    assert any("supersedes" in line for line in res.lines)
    after = arm("q", mode="after", base=base)
    assert [h.chunk for h in after.hits] == [0, 2, 3]


def test_proof_lines_are_numbered_first_and_cite_the_newer_circular():
    ev = evidence_from_lines(["CIR/A/2024 supersedes CIR/B/2020 (issued 2024-01-01)"])
    assert ev == [Evidence(1, "CIR/A/2024", "CIR/A/2024 supersedes CIR/B/2020 (issued 2024-01-01)", "GRAPH")]
    assert GRAPH_ARMS["graph_supersession_nolines"].lines is False


def test_paired_sign_test_and_holm():
    df = pd.DataFrame({"id": list("abcd") * 3,
                       "arm": ["g"] * 4 + ["x"] * 4 + ["y"] * 4,
                       "correct": [1, 1, 1, 0] + [0, 0, 0, 0] + [1, 1, 1, 0]})
    out = paired("g", df)
    assert (out["x"]["wins"], out["x"]["losses"]) == (3, 0)
    assert out["x"]["mcnemar_p"] == pytest.approx(0.25)
    assert out["y"]["mcnemar_p"] == 1.0
    assert out["x"]["holm_p"] == pytest.approx(0.5)  # 2 comparisons
