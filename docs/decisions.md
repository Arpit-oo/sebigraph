# Decisions

Design decisions in the order they were made, each with its reason. Everything above the first
section was fixed on the dev split before the single headline test run.

| decision | why |
|---|---|
| Domain = SEBI circular supersession (finance/legal compliance) | real docs, public gold, graph does work vectors cannot (which circular is current) |
| Benchmark = golden_v7, no self-built set | public, adjudicated, has must_not_cite + abstain labels |
| Lead with supersession, not dates | effective_date empty 723/728; only 15 questions have as_of |
| Pre-register split before tuning (65/195) | fairness; judges can verify |
| Same chunks, models, prompt, budget for every arm | fair baseline is half the engineering score |
| Baselines = dense, hybrid+rerank (strongest), hybrid+rerank+in-force filter (design point) | the in-force filter lost recall on dev (.50 vs .86); it is reported as a design point, not the strongest baseline |
| Graph edges from text regex, never from lineage table | avoid "graph read the answer key"; lineage only scores edges |
| Deterministic answer scoring, no LLM judge | rerunnable, cheap, no judge bias |
| LLM disk cache keyed by request sha256 | `make eval` replays without key or cost |
| Kuzu as an embedded fallback store, HydraDB as the store of record | HydraDB source build is heavy on Windows; the SelfGraph API is identical across stores |
| LLM = a cheap OpenAI model (gpt-4.1-mini) for every arm | speed and format reliability; the same model and prompt for all arms |
| Dense build: length-sorted blocks of 4096, resumable, batch 8, 4 threads | fits a 15 GB laptop |
| Graph arm interleaves successors before retired circulars instead of demoting | demote/filter lose gold on history questions (repealed_basis R@5 .2 -> 1.0) |
| Graph arm keeps the first-stage chunk order; successors inserted at the retired circular's first chunk | grouping by circular starved gold under the 12-chunk budget (dev .631 -> .754) |
| Master-circular reissue rule (same subject, next date -> SUPERSEDES) | text rule missed e.g. InvIT 2024 -> 2025 master; 39/72 confirmed by lineage, rest look right (lineage incomplete) |
| Regulation line only if circular predates the replacing regulation | 2024 circulars mentioning 1993 PM Regs historically were flagged as relying on repealed law |
| Prompt: cite circular in force unless question asks about an earlier date | arm-neutral (same prompt for all arms) |
| Scoring left unchanged after seeing results (e.g. "Qualified Stock Broker" vs gold "Brokers") | pre-registered; changing metric after results = tuning on test signal |
| HydraDB 0.5.0 published image, not a source build | reproducible for anyone with Docker; restart verified on the 0.5.0 local store |
| Commit retrieval evidence + LLM replies | `make eval` exact replay; ONNX float noise across CPUs could change prompts |
| Test arms: dense, hybrid_rerank, hybrid_rerank_inforce, graph_supersession, graph_supersession_nolines | plain vector RAG + strongest RAG + metadata baseline + graph + ablation |

## Post-v1 checks, registered before their test run
After the v1 test run (frozen config unchanged), two extra arms run on test once, configuration fixed on dev:
- `hybrid_rerank_more`: best vector baseline with 14 chunks instead of 12 (equal-evidence check; the graph adds up to 8 short proof lines). Dev: .662 vs .677 with 12.
- `graph_metadata`: same graph algorithm over the dataset's curated `superseded_by_id` (upper bound for edge quality). Dev: .738 vs .754 for our rules graph.
- Seed replicate: hybrid_rerank and graph_supersession rerun on test with SEBIGRAPH_SEED=1 to measure LLM run-to-run variance.
Reported separately from the v1 headline, labelled post-v1.

## Round-3 pre-registration (not yet run on test; needs LLM budget)
Two arms asked for by the round-3 engineering review, fixed here before any test run:
- `graph_depth1`: the headline graph arm with supersession followed 1 hop instead of 4. Question: does
  multi-hop traversal add accuracy over direct edges?
- `hybrid_rerank_status`: hybrid_rerank's chunks in their own order; each chunk header gets the circular's
  graph status (direct successor, repealed regulation). No re-ranking, successor chunks or proof lines.
  Question: is a key-value status table as good as graph retrieval?
Protocol: one test run each, seed 0, same model/prompt/budget, reported next to the headline whatever the
result (`make eval-pending`, output `answers_test_round3.json`). No tuning on test. Dev evidence may be
inspected for bugs only.
