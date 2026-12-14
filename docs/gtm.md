# Go-to-market

## Who needs it
Compliance officers and legal teams at SEBI-regulated entities: stock brokers, mutual fund
AMCs, portfolio managers (418 registered as of 30.06.2023, taxtmi), investment advisers,
research analysts, RTAs, depositories, custodians, listed companies (LODR). Secondary:
law firms with capital-markets practice; RegTech vendors who could embed it.

## The pain (from the data itself)
- 728 circulars in the corpus; 461 sit in supersession chains, the longest 11 hops.
- SEBI re-issues every master circular roughly yearly (Mutual Funds master: 2010, 2012,
  2013, 2014, 2016, 2018, 2020, 2023, 2024, 2026). Each one rescinds dozens of circulars.
- Citing a rescinded circular in a policy, an audit reply, or a client disclosure is an
  inspection finding. Today staff trace "is this still in force?" by hand.
- Our measurement: the dataset's own in-force flag, used as a filter, halves retrieval
  recall (R@5 .86 -> .50) because history questions need the old circular. A naive
  "only current law" index is wrong; you need the chain.

## Product
Ask a question -> answer + the current circular + the supersession path (dated hops) +
source lines. Offline mode with a local model for firms that cannot send documents out.

## Would they pay
Indian compliance SaaS already sells at INR 8,000-35,000/month per org (ComplyView Silver
INR 8,000/mo; Complinity INR 15,000-35,000/mo, per GetApp listings; vendor-sourced, verify).
Those tools track obligations and due dates; none we found answer "which circular governs
this today, and prove it". Pricing hypothesis: INR 15,000/mo per entity for brokers/AMCs,
higher for law firms (multi-client). Unit cost: ~$0.0012 per question on gpt-4.1-mini.

## Alternatives today (web search)
| Option | What it gives | Gap |
|---|---|---|
| sebi.gov.in + master-circular appendices | the authoritative text | status is buried in each new circular's rescission annexure; tracing a chain is manual |
| Taxmann / legal databases | circular text, editorial "in force" guides | editorial and per-document; no machine-checkable chain or proof export |
| Free trackers (javajack broking-kyc reference, rhnvrm stock-market-circulars) | hand-labelled in force / superseded tags | hand-maintained, unofficial, one segment each; they warn renumbering breaks them |
| Compliance SaaS (ComplyView, Complinity, TeamLease RegTech) | obligation calendars, update feeds | track due dates, do not answer "which circular governs this today, and prove it" |

Live example of the pain: SEBI (Stock Brokers) Regulations, 1992 were repealed on 7 Jan 2026 by the
Stock Brokers Regulations, 2026 (KPMG flash news). Every broker policy citing a circular "issued under
the 1992 Regulations" now needs re-checking: exactly the `UNDER_REGULATION` -> `REPLACED_BY` path.

## Pricing hypothesis (to validate with 5 compliance officers)
- Solo IA / RA: INR 2,999/mo, citation checker + 200 questions.
- Broker / AMC / PMS: INR 15,000/mo per entity, unlimited checks, policy-document bulk check, proof export.
- Law firm: per seat, multi-client workspaces.
Unit cost: ~$0.0014 per answered question; the citation checker costs nothing per use (no LLM).

## Distribution
Industry bodies (ANMI for brokers, AMFI for AMCs, APMI for PMS) circulate SEBI changes to
members already; partner channel. Compliance consultants who serve many small IAs/RAs.

## Risks
SEBI's own tooling (SUPCOMS, 2026) is communications, not retrieval. Incumbent RegTech
vendors could add graph lineage; our moat is the evaluated lineage graph + proof format.

Sources (web search, generic queries only):
- https://www.taxmann.com/post/blog/sebi-circular-in-force-master-circulars
- https://javajack.github.io/broking-kyc/reference/regulatory-circulars/
- https://rhnvrm.github.io/stock-market-circulars/tags/regulatory-framework/
- https://www.in.kpmg.com/taxflashnews/KPMG-Flash-News-SEBI-Notifies-Stock-Brokers-Regulations-2026-and-modification-of-Technical-Glitch-Framework.pdf
- https://www.taxtmi.com/article/detailed?id=11574
- https://www.getapp.com/operations-management-software/a/complinity/
- https://www.getapp.com/finance-accounting-software/a/comply-view
- https://www.taxmann.com/post/blog/sebi-launches-supcoms-e-adjudication-ai-c-sac-to-streamline-cybersecurity
