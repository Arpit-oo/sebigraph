# sebigraph: which SEBI circular is still the law?

Indian securities regulation lives in thousands of SEBI circulars. New circulars rescind old
ones, master circulars are re-issued every year and fold dozens of others in, and the
regulations they rest on get repealed and re-made. A compliance officer asking "what applies
today?" needs the circular in force, the chain that retired the old one, and a source for
every step.

Vector RAG finds the passage that looks right. It cannot tell that the passage was rescinded
in 2023. sebigraph runs every circular's text through [SelfGraph](https://github.com/hydra-db/selfgraph)
`insert.text` with a rule-based SEBI extractor (no language model), which writes the supersession graph
into [HydraDB](https://github.com/hydra-db/hydradb) with the source text of every fact. The product is a
free, deterministic citation checker: paste a policy, see which cited circulars were replaced, by what,
and when. An experimental question-answering mode puts the same graph in front of a language model.

**Who it is for.** Compliance teams at SEBI-regulated firms (brokers, AMCs, portfolio managers, advisers,
RTAs, listed companies) and the law firms that serve them. A policy or inspection reply that cites a
rescinded circular is an audit finding, and today the check is done by hand against sebi.gov.in. Live case:
the Stock Brokers Regulations, 1992 were repealed on 7 January 2026, so every broker policy resting on
circulars issued under them needs re-checking. The checker is free; the paid pilot re-checks a firm's policy
set against each new batch of circulars. Details in [Who pays for this](#who-pays-for-this).

**The result in one paragraph.** On 195 held-out questions the graph scores 0.703 against 0.662 for the
strongest vector RAG. That +4.1-point lead is not significant (p = 0.23) and is the size of seed-to-seed
noise. The one clear gain is the repeal verdict on 15 repealed-regulation questions (11 right vs 5). It
comes from `REPLACED_BY` edges inferred from regulation names, and the proof line uses the word the scorer
looks for ("repealed"). A hand audit after the run found 9 of those 11 edges correct and 2 wrong.
Scored without that keyword (every arm's answer unchanged, "repealed" dropped from the 15 golds that require it),
the graph is 0.713 and the strongest vector RAG 0.703: +1.0 point. Everything below is reproducible offline
with `make eval`.

```
$ uv run python -m sebigraph.ask "Master circular for Infrastructure Investment Trusts (InvITs)"
PATH (from the supersession graph)
  [1] SEBI/HO/DDHS-PoD-2/P/CIR/2025/102 supersedes SEBI/HO/DDHS-PoD-2/P/CIR/2024/44 (issued 2025-07-11)
  [2] SEBI/HO/DDHS-PoD-2/P/CIR/2024/44 supersedes SEBI/HO/DDHS-PoD-2/P/CIR/2023/115 (issued 2024-05-15)
  [3] SEBI/HO/DDHS-PoD-2/P/CIR/2023/115 supersedes SEBI/HO/DDHS/DDHS_Div3/P/CIR/2022/53 (issued 2023-07-06)
  ...
EVIDENCE
  [9] SEBI/HO/DDHS-PoD-2/P/CIR/2025/102 | Master Circular for Infrastructure Investment Trusts (InvITs) | issued 2025-07-11
  ...
ANSWER
  The latest Master Circular for Infrastructure Investment Trusts (InvITs) is
  SEBI/HO/DDHS-PoD-2/P/CIR/2025/102, issued on July 11, 2025. This circular supersedes all
  previous master circulars including SEBI/HO/DDHS-PoD-2/P/CIR/2024/44, ...
  sources: SEBI/HO/DDHS-PoD-2/P/CIR/2025/102, ...
  3.07s  $0.00102
```

## Try it

**Live demo: <https://sebigraph.vercel.app>.** Three tools:

- **Check citations**: paste a paragraph of your policy, or upload the file (PDF, Word .docx or text, up to
  4 MB), and get each cited circular's status, what replaced it, and whether its regulation was repealed.
  Circulars cited only by date ("SEBI circular dated May 15, 2024") are matched to candidates you confirm.
  "Possibly superseded" marks circulars that newer ones cite only as a reference (see Limitations). No
  language model is involved, so the same input always gives the same answer; download the result as an
  audit note.
- **Trace a circular**: search by number or subject words and open any circular's history: what replaced
  it, every circular it retired, the dated supersession path and the regulation it was issued under. Each
  name links to its own history (`#c=<number>` links are shareable).
- **Ask** (experimental): the graph answer next to the strongest vector-RAG answer, with the supersession
  path and each cited circular's status.

**How the hosted demo uses HydraDB.** Vercel's free tier cannot run a graph server, so the hosted site reads
HydraDB's answers to the checker's three graph queries (current successors with the dated path, direct
supersessors, regulation lines), exported for all 728 circulars by `python -m sebigraph.web.snapshot`
(110 kB). `--verify` re-asks the live HydraDB and found all 728 identical. The checker and explorer code is
the same in both modes. The Docker image (`deploy/`) runs HydraDB itself and queries it on every request; it
also serves free-text questions, which need the 2.6 GB search index and a model key, so on Vercel only the
example questions (saved runs) are answered.

Example from the demo (a dev-split question). *"What is the regulatory basis for the March 2025
circular extending timelines for submission of Mutual Fund offsite inspection data, and is that
basis regulation still current?"*

- **Vector RAG (hybrid + rerank)** finds the right circular and says its basis, the SEBI (Mutual Funds)
  Regulations, 1996, is still current.
- **HydraDB graph** finds the same circular, then follows `UNDER_REGULATION` and `REPLACED_BY`: the 1996
  Regulations were repealed and replaced by the SEBI (Mutual Funds) Regulations, 2026. The gold answer agrees.

Run the same app locally:

```bash
make hydradb graph           # HydraDB 0.5.0 on loopback; SelfGraph reads all 728 circulars (~5 min)
SEBIGRAPH_ALLOW_LLM=1 OPENAI_API_KEY=... make web    # http://127.0.0.1:8000
```

The app (`src/sebigraph/web/`) calls the same retrieval, graph arm and prompt as the benchmark.
`benchmark/scripts/web_parity.py` checks that the evidence the site shows equals the evidence
`make eval` replays.

## Results

Headline graph: the rule extractor's edges, loaded with `insert.facts` for the v1 run, and shown identical on
all 728 circulars to the later `insert.text` build (`benchmark/results/text_parity.txt`). SelfGraph's own LLM
extractor was not used by any reported arm (its result is under Limitations).

<!-- RESULTS:START -->
Test split, 195 questions, `gpt-4.1-mini-2025-04-14`, single run on the frozen config (`benchmark/results/answers_test.json`).

| Arm | Accuracy | 95% CI | $/question | p50 latency | p95 latency |
|---|---|---|---|---|---|
| `graph_supersession` | **0.703** | 0.636-0.764 | $0.0014 | 7.1 s | 10.8 s |
| `graph_supersession_nolines` | 0.646 | 0.579-0.713 | $0.0013 | 6.6 s | 9.3 s |
| `hybrid_rerank` | 0.662 | 0.595-0.728 | $0.0013 | 5.2 s | 7.6 s |
| `hybrid_rerank_inforce` | 0.503 | 0.431-0.574 | $0.0012 | 5.4 s | 7.9 s |
| `dense` | 0.626 | 0.559-0.692 | $0.0012 | 2.6 s | 4.4 s |

Accuracy by task type:

| Task | `graph_supersession` | `graph_supersession_nolines` | `hybrid_rerank` | `hybrid_rerank_inforce` | `dense` |
|---|---|---|---|---|---|
| body_paraphrase | 0.58 | 0.58 | 0.62 | 0.27 | 0.60 |
| far_negative | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| hard_negative | 0.93 | 0.90 | 0.90 | 0.90 | 0.90 |
| lineage_supersession | 0.33 | 0.33 | 0.30 | 0.30 | 0.30 |
| multi_hop | 0.67 | 0.53 | 0.60 | 0.27 | 0.60 |
| numeric_table | 0.73 | 0.64 | 0.68 | 0.36 | 0.64 |
| repealed_basis | 0.73 | 0.33 | 0.33 | 0.33 | 0.33 |
| title_direct | 0.93 | 0.93 | 0.93 | 0.83 | 0.77 |

`graph_supersession` vs each arm on the same 195 questions (paired bootstrap, exact McNemar):

| vs | Difference | 95% CI | Graph wins / losses | p |
|---|---|---|---|---|
| `graph_supersession_nolines` | +0.056 | +0.010 to +0.108 | 18 / 7 | 0.0433 |
| `hybrid_rerank` | +0.041 | -0.015 to +0.097 | 21 / 13 | 0.229 |
| `hybrid_rerank_inforce` | +0.200 | +0.133 to +0.267 | 45 / 6 | 1.83e-08 |
| `dense` | +0.077 | +0.010 to +0.144 | 29 / 14 | 0.0315 |

Supersession-sensitive slice (lineage_supersession + repealed_basis, n=45): `graph_supersession` 0.47, `graph_supersession_nolines` 0.33, `hybrid_rerank` 0.31, `hybrid_rerank_inforce` 0.31, `dense` 0.31.
<!-- RESULTS:END -->

What this says, plainly:

- **Overall, the graph ties the strongest vector RAG.** Four comparisons, so p-values are
  Holm-adjusted. Vs the strongest vector setup (hybrid + cross-encoder rerank): +4.1 (21 questions
  won, 13 lost, p = 0.23). Vs plain vector RAG: +7.7 (raw p = 0.03, Holm 0.09). The only significant
  gap, +20.0 (p < 0.001), is against the weakest arm: a filter on the dataset's own "superseded"
  metadata that by design drops the history some questions need. We do not call that beating vector RAG.
- **The gain is where the graph does work a vector index cannot.** Repealed-basis questions:
  11 of 15 vs 5 of 15 for every vector arm. The supersession-sensitive slice (n = 45): 0.47 vs
  0.31. Elsewhere it is within noise of the reranked baseline, whose first stage it reuses.
  What that slice measures: each question asks whether a circular's underlying regulation is still
  current, and the gold requires the word "repealed". Re-scored without that one word
  (`benchmark/scripts/keyword_check.py`), every arm gets 12-13 of 15: the vector arms find the right
  circular and regulation, then call the repealed regulation current. The graph's whole gain on this
  slice is the repeal verdict, which comes from its `REPLACED_BY` edges (see Limitations for how those
  are inferred). Without the slice (180 questions) the graph is 0.700 vs 0.689 for hybrid_rerank
  (14 won, 12 lost): a tie.
- **The proof lines matter.** Same graph re-ranking without the "A supersedes B" lines costs
  5.6 points (18 won, 7 lost, raw p = 0.04, Holm 0.09). The model needs the path, not just a
  different ranking.
- **It is not "more text".** Every arm gets at most 12 chunks and 3,000 evidence tokens; the
  graph also adds up to 8 one-line proof lines (about 7% more characters). Giving the vector
  baseline 2 extra chunks instead does not help it (post-v1 check below). Caveat: the 3,000-token cap
  means the 2 extra chunks change the prompt on only 119 of 195 questions. On those 119: graph 0.731,
  vector + 2 chunks 0.689, vector 0.697 (graph vs +2 chunks: 13 won, 8 lost).
- **Near-identical cost, some latency.** $0.0014 vs $0.0013 per question. In the recorded run the graph
  added about 1.8 s (p50 7.1 s vs 5.2 s): up to 20 sequential HydraDB lookups at about 78 ms each.
  They now run concurrently: live retrieval + graph reproduce the committed evidence on all 260 questions (`benchmark/results/evidence_parity.txt`, p50 4.4 s for retrieval + graph); latencies in the tables are the
  recorded ones.
- **Retrieval alone does not show it.** LLM-free circular recall@5 on test: hybrid_rerank 0.864,
  graph 0.794, dense 0.763, in-force filter 0.462 (`benchmark/results/retrieval_test.json`). The
  graph spends top-5 slots on current successors, which the (partly stale) gold does not always
  list. Its win comes at answer time, from the successor text plus the citable path.
- Lineage questions stay hard for every arm (0.30-0.33). Several have gold labels that point to
  an older edition than the newest one in the corpus (see Limitations).

<!-- POSTV1:START -->
**Post-v1 checks** (added after the headline run; configuration fixed on dev and written to
`docs/decisions.md` before their single test run; `benchmark/results/answers_test_postv1.json`):

| Arm | Test accuracy | 95% CI | Graph wins / losses vs it | p |
|---|---|---|---|---|
| `graph_supersession` (headline, unchanged) | 0.703 | 0.636-0.764 | | |
| `graph_metadata`: same algorithm over the dataset's curated `superseded_by_id` | 0.703 | 0.636-0.769 | 8 / 8 | 1.0 |
| `hybrid_rerank_more`: strongest vector setup with 14 chunks instead of 12 | 0.656 | 0.585-0.723 | 21 / 12 | 0.16 |

- The text-built edges tie the dataset's hand-curated successor field on this test (8 / 8 flips);
  equivalence is not shown.
- More vector evidence does not close the gap, so the gain is not from the extra proof-line text.
- **Seed replicate** (`SEBIGRAPH_SEED=1`, same evidence, `benchmark/results/answers_test_seed1.json`):
  graph 0.692, hybrid_rerank 0.662 (19 won, 13 lost, p = 0.38). Each arm flips 8 of 195 labels between
  seeds, the same size as the gap, so the gap over hybrid_rerank is within run-to-run noise. Pooled over
  both seeds: +3.6 points, 95% CI -1.8 to +9.2. (A dense seed-1 replicate stopped at 179 of 195 replies when
the API credits ran out; the cached replies are kept but an incomplete arm is not scored.)
<!-- POSTV1:END -->

**All 260 questions, dev included** (secondary and optimistic for the graph: the 65 dev questions chose the
configuration; `benchmark/results/answers_all260.json`): graph 0.715, hybrid_rerank 0.665, in-force filter
0.500. Graph vs hybrid_rerank +5.0 points, 95% CI 0.0 to +10.0, 29 won / 16 lost, p = 0.07. The test table
above is the result.

**Registered, not yet run** (needs LLM budget; protocol in `docs/decisions.md`, command `make eval-pending`):
`graph_depth1` (supersession followed 1 hop instead of 4: does multi-hop traversal matter?) and
`hybrid_rerank_status` (the vector arm with each chunk's graph status written into its header and no graph
retrieval: is a status lookup table enough?). Both will be reported whatever they show.

## Benchmark

- **Corpus**: [opnsrcntrbtrian/sebi-circulars](https://huggingface.co/datasets/opnsrcntrbtrian/sebi-circulars)
  (CC BY 4.0): 728 circulars 2010-2026, 78,585 section-aware chunks. Pinned to revision
  `421b59bf`; SHA-256 of every file in `data/raw/MANIFEST.json`.
- **Questions**: the dataset's `golden_v7` set (published as its `test` split): 260
  adjudicated questions with gold circulars, required answer strings, must-not-cite circulars
  (the superseded ones) and abstention labels. Task types: title lookup, paraphrase,
  numeric/table, hard and far negatives, lineage/supersession, multi-hop, repealed basis.
- **Split**: `golden_v7` is the only gold set (the 56-query `eval` config is a subset of it),
  so we carved a dev set out of it before any tuning: `data/split.json`, seed 20261213,
  stratified by task type, 65 dev / 195 test, with the gold file's SHA-256. Every design
  choice was made on dev. The configuration (retrieval, graph, prompt, evidence budget) was then fixed
  and the test split run once. The list of arms to report was written down after the test run started (the
  code was fixed before it, that list was not); all five v1 arms are reported, none dropped. `make eval`
  replays every one of the 975 test prompts from the committed cache, so the reported answers are exactly
  the ones scored.

## Scoring (deterministic, no LLM judge)

An answer is correct when it: abstains if and only if the gold says abstain; contains every
`must_contain` string (case- and "per cent"/"%"-normalized) and no `must_not_contain`; cites
at least one gold circular; and cites no `must_not_cite` circular. 95% bootstrap CIs.
Cost = provider token usage x list price. Latency = retrieval + LLM, measured per question.

## Arms: same chunks, same models, same system prompt, same evidence budget

| Arm | What it does |
|---|---|
| `dense` | plain vector RAG: bge-small-en-v1.5 cosine |
| `hybrid_rerank` | BM25 + dense (RRF), top 50 reranked by a cross-encoder. Strongest vector baseline |
| `hybrid_rerank_inforce` | the above, minus chunks the dataset's own metadata marks superseded |
| `graph_supersession` | same first stage, then the HydraDB graph inserts the current successor of every superseded circular and adds dated proof lines |
| `graph_supersession_nolines` | ablation: graph re-ranking without the proof lines |

Every arm sends the model at most 12 chunks / 3,000 evidence tokens with the same system
prompt (`src/sebigraph/answer.py`); graph arms also send up to 8 proof lines, which the model may
cite like a chunk (1 of 195 test answers was credited through a proof line alone). Model:
`gpt-4.1-mini-2025-04-14`, temperature 0, seed 0.

## What the graph does that a vector index cannot

How the graph is built, plainly: `make graph` calls SelfGraph `insert.text` on each of the 728
circulars with `SebiExtractor` (`src/sebigraph/graph/extractor.py`, SelfGraph's custom-extractor
interface), and SelfGraph stores each fact with the text it came from. The extractor is rules, not a
model: citation spans from the dataset's citation table (each checked against the text), a
rescind/supersede regex, master-circular editions from subject lines and issue dates, and a regulation
name pattern. `REPLACED_BY` edges are added with `insert.facts` because they come from the whole corpus.
No gold labels are read. The v1 test run used the same rules loaded with `insert.facts`;
`benchmark/scripts/text_parity.py` shows the `insert.text` graph answers identically on all 728
circulars (`benchmark/results/text_parity.txt`). Result: 728 `Circular` and 92 `Regulation` entities.

| Edge | Rule | Count |
|---|---|---|
| `SUPERSEDES` | A cites an older circular B and A's text uses rescind / supersede / repeal / withdrawn language; or A is the next edition of the same master circular | 813 |
| `CITES` | every in-corpus circular reference written in the text (spans from the dataset's citation table, each checked against the text) | 992 |
| `UNDER_REGULATION` | SEBI regulations named in the text, canonicalized across PDF spacing | 1,241 |
| `REPLACED_BY` | a regulation re-made under the same name (Mutual Funds 1996 -> 2026, ICDR 2009 -> 2018, Takeover 1997 -> 2011, ...) | 11 |

Every relation carries `event_time` = the issuing circular's date.

Edge quality against the dataset's lineage table (used only to score, never to build): the
text rule alone has precision 0.999 and recall 0.83. Adding the master-edition rule lifts
recall to 0.85; 39 of its 72 edges are in the lineage table and the rest are real re-issues the
table omits (e.g. ICDR master 2024/0154 replacing 2023/00094), which shows up as overall
precision 0.958. `benchmark/results/edges.json`.

That agreement overstates quality: the lineage table looks built by a similar citation-plus-keyword heuristic,
so it is not independent. An author hand audit of 50 random `SUPERSEDES` edges
(`benchmark/results/supersedes_hand_audit.json`, sample script `benchmark/scripts/supersedes_sample.py`):
29 correct, 12 scoped (a master circular for one entity type retires a shared circular only for its own
audience; the graph stores a full supersession), 8 wrong (the source cites the target only as a reference,
often another master circular, and the rule fired because rescission wording appears elsewhere in the
document), 1 unclear. Strict precision is about 0.58, or 0.82 counting scoped edges. The rule
"rescission wording anywhere in the document + a citation" is the cause.

The benchmark graph keeps that rule (changing it would change frozen evidence). The citation checker on the
site does not trust it blindly: `src/sebigraph/graph/edge_strength.py` marks an edge weak when no rescission
word sits near any citation of the target and the target is another topic's master circular or is introduced
by "refer to". A circular whose every incoming edge is weak shows as **Possibly superseded**, and only
replacements reached over strong edges are listed. The rule flags 77 of 741 non-edition edges. It was fitted on
the 50 audited edges (flags 7 of 8 wrong, 0 of 41 correct or scoped) and then checked on 35 fresh ones: 15 of 15
flagged edges were wrong, 18 of 20 kept edges right. 76 of the 77 weak edges are in the dataset's lineage
table, which is why that table cannot measure precision.

We also tried SelfGraph's LLM extractor (`src/sebigraph/graph/extract.py`, gpt-4.1-mini, a
schema with `SUPERSEDES`, run over a ±500-character window around each of 8,903 circular references
in 394 circulars, about $3). It found 93 in-corpus supersession edges: precision 0.42, recall 0.04
against the lineage table, against 0.96 / 0.85 for the rules. Master circulars list dozens of
rescinded circulars in annexure tables, which the model mostly skipped. The rules stayed; the
extraction output is committed in `benchmark/selfgraph_edges.json`.

At question time, for each of the top 10 retrieved circulars the arm asks HydraDB, through
SelfGraph `neighbors(depth=4, direction="in", types=["SUPERSEDES"])`, for the circulars that
transitively retire it, keeps the ones not themselves retired, and inserts their best chunks
right before the retired circular. The retired circular stays (history questions need it),
and the model gets dated proof lines it can cite. A similarity index has no notion of "B was
retired by A": the newest edition of a master circular and the one it replaced are
near-duplicates in embedding space. For circulars issued under a regulation that was later
re-made, the arm adds "relies on X, which was repealed and replaced by Y".

Why not just filter on "in force"? We measured it: the dataset's own status flag, used as a
filter, drops retrieval recall@5 from 0.86 to 0.50 on dev, because history, multi-hop and
repealed-basis questions need the superseded circular. The chain is the product, not the filter.

## HydraDB

`scripts/hydradb_up.sh` runs `ghcr.io/hydra-db/hydradb:0.5.0` on loopback with usage reporting
off; `make graph` sends all 728 circulars (35 MB of text) through SelfGraph into HydraDB in about
5 minutes: 820 entities, 3,057 relations. `benchmark/scripts/text_parity.py` checks that this
text-built graph answers identically to the facts-loaded graph the v1 test run used (728 of 728
circulars). `benchmark/scripts/store_parity.py` checks HydraDB against embedded Kuzu: identical,
78 ms vs 148 ms per lookup. The graph survives a container restart.

## Reproduce

```bash
uv sync
make data split        # download pinned files, verify SHA-256 and the pre-registered split
make eval              # headline numbers: replays committed evidence + LLM replies and re-scores (offline, $0)
make edges             # edge precision/recall vs lineage
make audit             # post-hoc label audit (secondary)
make graph retrieval   # HydraDB up, graph built, LLM-free retrieval metrics on test
make eval-retrieve     # re-runs retrieval against HydraDB, replays LLM replies (fails if a prompt changed)
make eval-full         # live retrieval eval, current-law check and evidence parity against HydraDB (log: benchmark/logs/eval_full.log)
make eval-fresh        # re-calls the LLM (needs OPENAI_API_KEY; sends prompts to OpenAI)
make test
```

`make eval` is a replay: it does not run HydraDB or SelfGraph, it re-scores the committed evidence and replies.
The graph is exercised by `make eval-retrieve` and `make eval-full`, which must reproduce that evidence.
No LLM call happens unless `SEBIGRAPH_ALLOW_LLM=1` is set. `make eval` reads
`benchmark/retrieval_cache/` and `benchmark/llm_cache/` and re-scores, so anyone can reproduce every
number without a key, Docker or network; `make eval-retrieve` re-runs retrieval and the graph too, and
`make eval-fresh` re-asks the model. Windows without make: each target is a single `uv run` line (see `docs/runbook.md`).

## Limitations

- 195 test questions: slice-level numbers (10-40 questions) have wide CIs.
- `golden_v7` labels are partly single-model, and some "current law" golds are stale: in 13
  of the 25 test questions that ask about the *current* rules, every gold circular is marked
  superseded by the dataset's own metadata. We did not relabel; the primary score uses the
  labels as published. A post-hoc check (`benchmark/scripts/label_audit.py`, `benchmark/results/label_audit_test.json`)
  that also accepts the dataset-listed successor for those 13 questions moves every arm up by
  0.5-2.5 points (graph 0.728, hybrid_rerank 0.682, dense 0.631) and leaves the ordering unchanged.
- `effective_date` is empty for 723/728 circulars, so time is anchored on issue dates.
- **Picking "the circular in force" alone, the graph is not better yet.** An LLM-free check
  (`benchmark/scripts/current_law_check.py`): on the 28 test questions with must-not-cite labels, take the
  vector top-1 and replace it with its newest graph successor. That matches the gold circular in 4 of 28,
  against 10 for the plain vector top-1. Two reasons, both visible in `benchmark/results/current_law_check.json`:
  10 of the 28 are "as the rules stood in <date>" questions, where the newest successor is wrong by design
  (the graph has dates; the arm does not use them yet); and one scoped circular acts as a hub (next point),
  picked 10 times. In the answer arm the model sees both the old and new circular, which is why the graph
  still helps there.
- Supersession is treated as all-or-nothing. The worst case: SEBI/HO/OIAE/OIAE_IAD-3/P/CIR/2026/12676
  ("Modified Norms for Nomination") "supersedes all the earlier circulars ... with respect to nomination",
  including a broad 2023 investor-services circular, so through that edge it becomes the "current successor"
  of many unrelated circulars. A master circular for one kind of entity (say, investment
  advisers) that rescinds an older circular "to the extent applicable" to them is stored as a full
  supersession, so the graph can call the general circular retired when it still binds other entities.
  Scoped edges (`SUPERSEDES {for: entity type}`) are the next fix.
- `REPLACED_BY` (regulation -> regulation) is inferred, not read: a regulation name that also appears
  with a later year is taken as re-made and the old one as repealed. Only 2 of the 11 edges (Stock
  Brokers 1992 -> 2026, Takeovers 1997 -> 2011) are confirmed by repeal wording in the corpus
  (`benchmark/results/keyword_check.json`). A hand audit after the test run
  (`src/sebigraph/graph/replaced_by_audit.json`, with sources) found 9 correct and 2 wrong:
  Foreign Venture Capital Investors 2000 -> 2024 (2024 was an amendment; the 2000 regulations are still in
  force) and Depositories and Participants 1996 -> 2012 (2012 was an amendment; the real successor is 2018).
  On test, those wrong edges put a proof line into 4 questions: the graph got 3 right (one, v7-rb-015, was
  credited through a line that names the wrong successor year) and 1 wrong. The benchmark has no
  "regulation still current" questions, so a rule that over-calls repeal is not penalised; the FVCI error is
  exactly that case. The benchmark graph is left as frozen; the web checker uses the audit to drop the two
  wrong edges and to say how each repeal it shows was verified.
- Edges come from rules over text. They miss supersessions stated only in annexure tables
  without a citation the normalizer catches (recall 0.85).

## Who pays for this

Compliance and legal teams at SEBI-regulated entities (brokers, AMCs, portfolio managers, advisers,
RTAs, listed companies) and the law firms that serve them. Citing a rescinded circular in a policy or
an inspection reply is an audit finding. A live case: the SEBI (Stock Brokers) Regulations, 1992 were
repealed on 7 January 2026, so every broker policy resting on a circular issued under them needs
re-checking; that is the graph's `UNDER_REGULATION` -> `REPLACED_BY` path.

| Today | Gap |
|---|---|
| sebi.gov.in and master-circular annexures | status is buried in each new circular; chains are traced by hand |
| Legal databases (e.g. Taxmann) | editorial "in force" notes per document; no checkable chain or proof file |
| Free community trackers | hand-labelled, unofficial, one segment each |
| Compliance SaaS (obligation calendars) | due dates and update feeds, not "which circular governs this today, and why" |

Pricing to test: INR 2,999/month for a solo adviser or analyst, INR 15,000/month per broker or AMC
(Indian compliance SaaS already sells at INR 8,000-35,000/month), per seat for law firms. The citation
checker costs nothing per use; an answered question about $0.0014. Details and sources: `docs/gtm.md`.

## Layout

`src/sebigraph/` (data, split, retrieval, graph, answer, eval, web), `benchmark/` (harness: protocol,
caches, results, analysis scripts; see `benchmark/README.md`), `deploy/` (one-container Docker image with
HydraDB; `vercel_stage.py` builds the serverless demo), `scripts/`,
`docs/` (design decisions, runbook, market notes).
