# RecallDesk — ContextCon (Yugabyte / Meko)

Multi-agent support desk that stores verified resolutions and retrieves them by keyword overlap.

- **Track (primary):** 02 Agentic Support — "Never Solve It Twice"
- **Track (secondary, measured):** 08 Token Efficiency — "Do More With Fewer Tokens"
- **Core tech (required):** Meko Context Engine on YugabyteDB, via one MCP endpoint
  (`https://mcp.mekodata.ai/mcp`), one datapack per workspace.
- **Agents:** Triage → Resolver → Auditor, all sharing the same datapack.
- **Demo story (60 seconds):** Ticket #1 (login 2FA loop) is solved slowly, the fix is
  promoted to collective memory. Ticket #2 (same symptom, different user) is solved
  by reusing that memory — fewer tokens, faster, with a visible decision trace
  citing the first ticket.
- **Status:** v0.4 (2026-12-11, Loop 3: retrieval precision measured + TF scoring + optional LLM layer). Tests 43/43 (5 Phase-1 + 18 Phase-2 + 8 Loop-2 + 12 Loop-3). Submission
  guide: `docs/SUBMISSION_GUIDE.md`. Demo script: `docs/DEMO_VIDEO_SCRIPT.md`.
  Public repo (push-ready, not yet pushed): https://github.com/jisngprk/recalldesk — see PHASE2.md "공개 repo 준비 상태".

## Measured results — ESTIMATES, not billed LLM tokens (fresh datapack, local mode — see "What the numbers mean")

| Run | Tickets | Resolved | Reused | Tokens baseline → Meko (char) | Word-estimator tokens | BPE (cl100k_base) | Range (char/word/cl100k_base BPE) |
|---|---|---|---|---|---|---|---|
| Demo pair T-101+T-102 | 2 | 2 | 1 | 577 → 228 | See benchmark JSON | 553 → 249 | 55.0–60.5% |
| Seeded T-101..T-105 | 5 | 5 | 1 | 1,771 → 431 | See benchmark JSON | 1,714 → 440 | 74.2–75.7% |
| Seeded + 10 repeat logins | 15 | 15 | 11 (73.3%) | 7,341 → 2,031 | See benchmark JSON | 6,844 → 2,200 | 67.9–71.5% |
| Diversity T-301..T-305 (Loop 2) | 5 | 4 (+1 escalated by design) | 4 | 2,725 → 572 | See benchmark JSON | 2,608 → 564 | 78.4–79.0% |

Retrieval precision (Loop 3, labelled set of 11 cases on a fresh
datapack — seeded + repeats + paraphrases + 4 adversarial near-misses,
`python3 -m app.retrieval_eval`, full table in
`docs/retrieval-v0.4.json`): memory **precision@2 0.857**, **recall@2
1.0**, **false-reuse rate 0.2** (1 of 5 no-relevant cases: R-404, a
negation trap — its body says "not a password reset", so the words
are present and keyword retrieval cannot see the negation; documented
residual, not hidden). Wave 2 KB precision@2 is 0.857 (6/7), recall@2 1.0 (6/6), on the same 11 cases
(`docs/retrieval-wave2.json`), up from 0.6 precision. The title guard now
rejects explicitly excluded topics; P-303 still returns an extra 2FA runbook. Before Loop 3
the same probe false-reused 4/4 adversarial cases; the fix is TF
(term-frequency) scoring + a subject-overlap guard for memories and a
title-word guard for runbooks (`app/meko_client.py`), which also fixed
a real defect: T-105's SSO ticket used to resolve from the 2FA runbook
on a 2–2 set-overlap tie and its *wrong* fix was promoted as shared
memory.

Every ticket is counted three ways — char (~4 chars/token, Phase-1
definition), word (~1.33 tokens/word, per ticket), and real BPE
(cl100k_base via optional `tiktoken`; `pip install tiktoken`, otherwise
that column is null and the range covers char+word only). The three
estimators agree within ~5 points on every run, so the saving is a
range, not one counting rule's artefact. Full per-ticket table:
`docs/benchmark-v0.4.json` (`python3 -m app.benchmark`; v0.3 file kept
for history — the v0.4 numbers are higher because the Loop 3 retrieval
fix stopped sending spurious second slices, not because the counting
changed: A+B Meko-side tokens fell 3,009 → 2,031 on the same baseline).

**What the numbers mean.** All token figures on this page are **estimates
in local mode — not measured LLM usage and not Meko's published pilot figures.**
Char is the Phase-1 definition (~4 chars/token); BPE is a real tokenizer
count; the range across all three is the honest claim. Baseline = whole runbook + ALL shared memories
stuffed into the prompt per ticket (what a no-memory agent pays; it grows as
memory grows). Meko = top 2 memories + 2 KB slices only. Numbers are
state-dependent: re-running the demo on a dirty DB changes them (second run
on the same DB produced different char-estimator token counts), which is why the benchmark always uses a
fresh datapack and the demo warns on a dirty DB (`--fresh` for canonical
numbers). v0.3 also fixed local retrieval: it used substring matching, so
stopwords ("the"/"and"/"for") scored against any memory and an out-of-scope
ticket "reused" the invoice fix; retrieval is now whole-word overlap with a
stopword list (Loop 2, locked in by `tests/test_loop2.py`), which also
tightened T-101 to the one relevant runbook slice. v0.4 (Loop 3) went
further: TF scoring + a subject-overlap guard for memories and a
title-word guard for runbooks (see "Retrieval precision" above), and an
optional LLM reply layer (`app/llm.py`, `RECALLDESK_LLM=off` by default;
decision in `docs/LLM_DECISION.md`) whose tokens are tracked separately
and excluded from the headline. Real Meko Cloud retrieval is hybrid
semantic/keyword/entity, not keyword overlap — re-measure in cloud mode
after Park creates the key (below) and expect the numbers to move; the
one-command runbook is `docs/CLOUD_REMEASURE.md`.

## Run (no keys needed — local mode)

```bash
python3 -m app.demo --fresh  # seeded demo: ticket 1 then ticket 2, prints metrics
python3 -m app.benchmark     # fresh-datapack measurement (A: 5 seeded, B: 10 repeats, C: 5 diversity)
python3 -m app.server        # http://127.0.0.1:8080  (web UI + JSON API)
python3 tests/test_recall.py # 5/5
python3 tests/test_phase2.py # 18/18 (cloud-client mocks, artifacts, API)
python3 tests/test_loop2.py  # 8/8 (BPE estimator, range, retrieval fix, Phase C)
python3 tests/test_loop3.py  # 12/12 (retrieval precision, mocked cloud e2e, LLM layer)
python3 -m app.retrieval_eval # labelled precision: precision@2, recall@2, false-reuse rate
```

Local mode uses `data/recalldesk.db` (SQLite, WAL) as a faithful stand-in for a Meko
datapack: same tool names (`memory_add`, `memory_search`, `context_search`,
`conversation_create`, `artifact_put`, `trace`), same `datapack_id` scoping.
It is **not** Meko — it exists so the demo, tests and UI work before Park
creates a Meko account. See `app/meko_client.py`.

## Run with real Meko (Park step — NOT done by agent)

1. Park signs up at https://cloud.mekodata.ai and creates a datapack (suggested name: `recalldesk`).
2. Park creates an API key (Settings → API Keys, `mko_tkn_…`, shown once).
3. Set env and restart — no code change:
   ```bash
   export MEKO_API_KEY='mko_tkn_…'        # never commit this
   export MEKO_DATAPACK_ID='recalldesk'    # or the datapack id from the portal
   export MEKO_MODE=cloud
   python3 -m app.demo
   ```
   The cloud client talks MCP (JSON-RPC) to `https://mcp.mekodata.ai/mcp`
   with `Authorization: Bearer <key>`. If the key is absent/invalid the app
   refuses cloud mode and tells you so; it never silently falls back in a
   submission run — use `MEKO_MODE=local` explicitly for offline demos.
   Verify first: `python3 -c "from app.meko_client import MekoCloudClient; print(MekoCloudClient().verify())"`.
   Free-tier quotas: context searches 1,000, memory searches 1,000, KB searches
   1,000, memory adds 10,000, conversation turns 1,000 (one-time on Free).
   The full benchmark uses ~30 context searches.

## Layout

| File | What it is |
|---|---|
| `app/meko_client.py` | Datapack abstraction: `LocalDatapack` (SQLite, WAL) + `MekoCloudClient` (MCP, full tool parity in v0.2) |
| `app/tokens.py` | Token estimators: char primary + word cross-check + real BPE (cl100k_base, optional tiktoken) + per-estimator range |
| `app/agents.py` | Triage / Resolver / Auditor agents, all via the datapack; Auditor also writes a resolution artifact; optional LLM draft layer (`RECALLDESK_LLM`, off by default) |
| `app/knowledge.py` | Seeded runbook + synthetic tickets (no real customer data) |
| `app/llm.py` | Optional LLM reply layer: stub + OpenAI-compatible providers, grounding check, separate token accounting (Loop 3) |
| `app/demo.py` | CLI demo + baseline-vs-Meko token measurement |
| `app/benchmark.py` | Fresh-datapack benchmark (A: 5 seeded, B: 10 repeats, C: 5 diversity), writes `docs/benchmark-v0.4.json` |
| `app/retrieval_eval.py` | Labelled retrieval evaluation (precision@2, recall@2, false-reuse rate), writes `docs/retrieval-v0.4.json` |
| `app/server.py` | stdlib-only web UI + JSON API (`/api/status`, `/api/tickets`, `/api/memory`, `/api/metrics`, `/api/traces`, `/api/artifacts`, `/api/handle`, `/api/handle-all`, `/api/reset`) |
| `app/static/index.html` | Single-page UI: metrics cards (incl. BPE + word estimators), baseline-vs-Meko bars, custom-ticket form, tickets, memory, traces, artifacts |
| `tests/test_recall.py` | Recall, promotion, trace and token-saving tests (5/5) |
| `tests/test_phase2.py` | MCP parsing, cloud-client signatures, artifacts, custom tickets, HTTP API, duplicate-promotion guard (18/18) |
| `tests/test_loop2.py` | BPE estimator + fallback, estimator range, stopword/whole-word retrieval fix, benchmark Phase C (8/8) |
| `tests/test_loop3.py` | Retrieval precision, mocked cloud end-to-end, LLM layer (12/12) |
| `scripts/cloud_remeasure.sh` | One-command cloud re-measurement once Park's key exists (see `docs/CLOUD_REMEASURE.md`) |
| `RESEARCH.md` | Verified rules, eligibility, Park steps, idea, progress |
| `docs/ARCHITECTURE.md` | Architecture + judging-criteria mapping + corrected MCP tool reference |
| `docs/SUBMISSION_GUIDE.md` | HackerEarth submission steps + pre-submission checklist |
| `docs/DEMO_VIDEO_SCRIPT.md` | 2:45 demo video script (limit < 5:00) |
| `docs/benchmark-v0.4.json` | Measured numbers behind the README table (v0.3 file kept for history) |
| `docs/retrieval-v0.4.json` | Labelled retrieval precision (precision@2, recall@2, false-reuse rate) |
| `docs/LLM_DECISION.md` | Optional LLM layer: adopt/reject reasoning, cost arithmetic, hallucination mitigations |
| `docs/CLOUD_REMEASURE.md` | Cloud re-measurement runbook (blocked on Park's key) |
| `PHASE2.md` | Phase-2 work log (incl. LOOP 2, LOOP 3) |

## Judging fit (why this wins points)

- **Use of Meko 30%:** every agent call goes through `context_search` /
  `memory_search`; conversations, memories, knowledge, artifacts and traces
  are all in the datapack; private memory is explicitly promoted to collective
  memory by the Auditor (the Meko "learnings" flow, `memory_promote`).
- **Impact 25%:** support teams really do re-solve the same issue; the demo
  measures it instead of claiming it.
- **Technical execution 20%:** working demo + benchmark + tests (31/31), stdlib-only, no LLM key required.
- **Innovation 15%:** the Auditor promotes only *verified* fixes, with a
  confidence + expiry, so shared memory does not rot.
- **Presentation 10%:** UI shows the exact memory + trace behind each answer;
  demo script and submission guide included.
