from selfgraph import KuzuStore

from sebigraph.graph.arm import GraphArm
from sebigraph.graph.build import circular_id, regulation_id
from sebigraph.graph.edges import regulation_key
from tests.fixtures import _graph, _StubIndex


def test_transitive_successor_is_current_law():
    arm = GraphArm(_StubIndex(), graph=_graph())
    current, proof = arm.current_successors("CIR/C/2015")
    assert current == ["CIR/A/2024"]
    assert proof  # a line explaining why C is retired
    assert arm.current_successors("CIR/A/2024") == ([], [])


def test_repealed_regulation_line():
    arm = GraphArm(_StubIndex(), graph=_graph())
    lines = arm.regulation_lines("CIR/C/2015")
    assert lines and "repealed" in lines[0] and "2026" in lines[0]


def test_regulation_key_merges_pdf_spacing():
    assert regulation_key("Mutual Funds") == regulation_key("MutualFund")
    assert regulation_key("Depositories and Participants") == regulation_key("Depositoriesand Participants")


def test_regulation_line_skipped_after_replacement():
    """A circular issued after the replacing regulation does not 'rely on' the repealed one."""
    g = _graph()
    g.insert.facts({"entities": [], "relations": [{"from_entity": circular_id("CIR/A/2024"), "type": "UNDER_REGULATION",
                    "to_entity": regulation_id("SEBI (Mutual Funds) Regulations, 1996")}]})
    arm = GraphArm(_StubIndex(), graph=g)
    arm.issued["CIR/A/2024"] = "2026-06-01"
    assert arm.regulation_lines("CIR/A/2024") == []



def test_extractor_runs_inside_selfgraph_insert_text():
    """SelfGraph turns circular text into the graph: insert.text calls the rule extractor, facts land with ids."""
    import asyncio

    from selfgraph import SelfGraph

    from sebigraph.graph.edges import Edge
    from sebigraph.graph.extractor import SebiExtractor

    x = SebiExtractor()
    x.__dict__.update(issued={"CIR/NEW/2024": "2024-01-01", "CIR/OLD/2019": "2019-01-01"},
                      references={"CIR/NEW/2024": [("CIR/OLD/2019", "CIR/OLD/2019")]}, previous_edition={})
    text = "Circular CIR/OLD/2019 is hereby rescinded. Issued under SEBI (Mutual Funds) Regulations, 1996."
    edges, _ = x.edges("CIR/NEW/2024", text)
    assert Edge("CIR/NEW/2024", "SUPERSEDES", "CIR/OLD/2019", "2024-01-01") in edges
    assert x.edges("CIR/NEW/2024", "Circular CIR/OLD/2019 is referred to.")[0] == [
        Edge("CIR/NEW/2024", "CITES", "CIR/OLD/2019", "2024-01-01")]

    async def run():
        async with SelfGraph(store=KuzuStore(":memory:"), namespace="t", extractor=x) as g:
            await g.insert.text(text, source_id="CIR/NEW/2024", metadata={"circular": "CIR/NEW/2024"})
            res = await g.neighbors(circular_id("CIR/NEW/2024"), direction="out", types=["SUPERSEDES"])
            return [r.to_entity for r in res.relations]

    assert asyncio.run(run()) == [circular_id("CIR/OLD/2019")]


def test_master_topic_and_regulation_key():
    from sebigraph.graph.edges import master_topic

    assert master_topic("Master Circular for Mutual Funds For effective regulation of ...") == "mutualfunds"
    assert master_topic("Circular on something else") is None
    # Plural- and spacing-insensitive, so PDF variants of one regulation share a key.
    assert regulation_key("Stock Brokers") == regulation_key("Stock  Broker")
    assert regulation_key("CIR/abc") is None  # running text caught by the regex, not a name


def test_llm_extraction_endpoints_map_to_corpus_circulars(monkeypatch):
    import pandas as pd

    from sebigraph.graph import extract

    corp = pd.DataFrame({"circular_number": ["CIR/CFD/DIL3/18/2015", "CIR/CFD/DIL3/18/2015/1"],
                         "issue_date": ["2015-01-01", "2016-01-01"]})
    monkeypatch.setattr(extract.data, "load", lambda name: corp)
    facts = {"entities": [{"id": "a", "name": "This circular"}, {"id": "b", "name": "Circular No. CIR/CFD/DIL3/18/2015"}],
             "relations": [{"from_entity": "a", "type": "SUPERSEDES", "to_entity": "b",
                            "evidence": [{"source_id": "CIR/CFD/DIL3/18/2015/1"}]}]}
    # "This circular" resolves to the document the fact came from; the target maps by its letters and digits.
    assert extract.to_edges(facts) == [{"source": "CIR/CFD/DIL3/18/2015/1", "type": "SUPERSEDES",
                                        "target": "CIR/CFD/DIL3/18/2015", "event_time": "2016-01-01"}]


def test_depth_limits_supersession_hops():
    arm = GraphArm(_StubIndex(), graph=_graph())
    assert arm.current_successors("CIR/C/2015", depth=1)[0] == ["CIR/B/2020"]  # direct successor only
    assert arm.current_successors("CIR/C/2015", depth=4)[0] == ["CIR/A/2024"]  # the chain's current end
