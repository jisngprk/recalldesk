# RecallDesk — Architecture

## Flow (every ticket)

```
Customer ticket
  -> Triage: context_search(ticket) FIRST — memory + knowledge, one call
  -> Resolver: reuse best shared memory if any; else runbook; else escalate
  -> Auditor: promote ONLY verified, grounded fixes to collective memory
        (confidence 0.9, source ticket attached); escalations never promoted
        + write a resolution report as a datapack artifact (v0.2)
  -> Trace: every step recorded with agent, action, detail, tokens_in
  -> Conversation: user turn + agent reply saved, so Meko can extract
        durable facts from the full exchange (v0.2)
```

## Why this maps to Meko / YugabyteDB

- One datapack (`recalldesk`) holds conversations, memories, knowledge,
  artifacts and traces — the Meko isolation unit. Agents select it by
  `datapack_id` on each MCP call; there is no per-agent store.
- Meko MCP tools used (signatures verified against
  docs.mekodata.ai/reference/mcp-server/, 2026-12-11; v0.1 sent wrong
  argument names and has been corrected):
  `context_search` (query, limit, datapack_id, agent_id — returns
  separate memory / knowledge_base / conversation buckets + match_quality),
  `memory_search`, `memory_add` (text, agent_id, metadata{kind,
  source_ticket, confidence}), `memory_promote` (memory_ids=[...]),
  `memory_get_all` (promoted=true paging), `knowledgebase_search`,
  `knowledgebase_upload_document` (presigned-URL upload for runbooks),
  `conversation_create` (session_id=ticket_id, dedup key) /
  `conversation_add_message` (input/output), `artifact_put` /
  `artifact_get` (content_base64 / content_hash), `datapack_list` /
  `datapack_search` (verify), `track_token_usage` (record real model usage).
- Underneath, YugabyteDB unifies SQL + vector + graph + full-text + RAG in
  one engine; the demo's local SQLite stand-in deliberately does NOT claim
  to be that — it only mirrors the tool-level flow for offline work.
- Token-efficiency measurement: baseline = whole runbook stuffed into the
  prompt (what a no-memory agent pays); Meko = only retrieved slices.
  Reported as estimates in local mode — three estimators per ticket
  (char ~4/token, word ~1.33/word, real cl100k_base BPE via optional
  `tiktoken`), with the saving reported as the range across them
  (v0.3, Loop 2); with real Meko the trace's `tokens_in` should be
  replaced by the model's actual usage via `track_token_usage`.
  Local retrieval is TF-scored whole-word overlap with a stopword list
  (v0.4, Loop 3): memory matches need TF score >= 4 plus >= 2 words
  shared with the original ticket subject; runbook matches need TF
  score >= 2 plus >= 1 title word. Measured on a labelled set of 11
  cases (`python3 -m app.retrieval_eval`): memory precision@2 0.857,
  recall@2 1.0, false-reuse rate 0.2 (one documented negation residual),
  KB precision@2 0.6 — see `docs/retrieval-v0.4.json`.

## Honest limits (v0.4, documented not hidden)

1. **No real Meko run yet** — blocked on Park's account + API key + datapack.
   Cloud mode refuses to start without them and never silently falls back.
   The cloud client is verified against a mocked MCP transport
   (tests/test_phase2.py) plus a mocked end-to-end cloud benchmark
   (tests/test_loop3.py `FakeMCP`) and the published tool reference.
   One-command runbook once the key exists: `docs/CLOUD_REMEASURE.md`
   / `scripts/cloud_remeasure.sh`.
2. **No list-traces MCP tool exists.** Cloud `trace()` keeps a local
   in-process mirror so the UI/tests work; the Meko portal is the
   authoritative trace store.
3. **MCP endpoint probe (2026-12-11):** GET on `https://mcp.mekodata.ai/mcp`
   returns 405 (POST-only, as expected); an unauthenticated POST
   `initialize` did not return within 15s — no 401 was observed in that
   window, so auth behaviour is unverified until the real key is tried.
4. **Local retrieval is TF-scored keyword overlap;** real Meko is hybrid
   semantic/keyword/entity — cloud numbers will differ; re-measure.
   Known residual: keyword retrieval cannot see negation (R-404 in
   `docs/retrieval-v0.4.json`).
5. **Resolver is rule-based by default** so tests are deterministic.
   An optional LLM draft layer (`app/llm.py`, `RECALLDESK_LLM=off` by
   default; decision in `docs/LLM_DECISION.md`) can rephrase a grounded
   resolution; its tokens are tracked separately and it has never been
   live-verified (no provider key in this environment).

## Free-tier quotas (MCP reference, 2026-12-11)

Context searches 1,000 / memory searches 1,000 / KB searches 1,000 /
memory adds 10,000 / conversation turns 1,000 — one-time allowances on
Free. The benchmark uses ~30 context searches. A hit raises
`Meko free-tier limit reached: <meter>`; it is never swallowed.

## Judging-criteria mapping

| Criterion (weight) | How RecallDesk scores it |
|---|---|
| Use of Meko 30% | All 5 context layers used; promotion = learnings flow; sharing is the product, not a feature |
| Impact 25% | Support re-solves: measurable repeat-ticket saving, synthetic but realistic tickets |
| Technical execution 20% | Working CLI + benchmark + web UI + 31 tests, stdlib-only (+optional tiktoken for BPE), no keys to run |
| Innovation 15% | Auditor gate (verified-only promotion + confidence) prevents memory rot — most memory demos skip this |
| Presentation 10% | UI shows the exact memory + trace behind each answer; <5 min demo script + submission guide |

## Risks / next steps

1. **Real Meko swap (blocked on Park):** account + API key + datapack.
   Then run the same benchmark in cloud mode and record real token numbers.
2. **Demo video (<5 min):** script ready (`docs/DEMO_VIDEO_SCRIPT.md`, 2:45).
   Recording/upload is a Park step.
3. **Public GitHub repo:** not yet created — Park's GitHub account needed
   for submission; code is submission-ready in this folder.
4. **HackerEarth submission:** guide ready (`docs/SUBMISSION_GUIDE.md`).
   Deadline 2027-01-18 16:59 KST.

## v0.4 changes (2026-12-11, Loop 3)

- Retrieval precision measured on a labelled set (`app/retrieval_eval.py`,
  `docs/retrieval-v0.4.json`): memory precision@2 0.857, recall@2 1.0,
  false-reuse rate 0.2 (one documented negation residual), KB
  precision@2 0.6.
- Retrieval scoring changed from set overlap to TF (occurrences) +
  subject-overlap guard (memories) and title-word guard (runbooks).
  This fixed a real defect: T-105's SSO ticket resolved from the 2FA
  runbook on a 2–2 tie and its wrong fix was promoted as shared memory.
  Side effect: spurious second slices are no longer sent, so benchmark
  savings rose (A+B 54.6–59.0% → 67.9–71.5%) across char/word/cl100k_base BPE estimators, 15 tickets, with the baseline unchanged.
- Optional LLM reply layer (`app/llm.py`, off by default;
  `docs/LLM_DECISION.md`): stub + OpenAI-compatible providers,
  grounding check, LLM-drafted promotions at confidence 0.7, LLM tokens
  tracked separately and excluded from the headline.
- Cloud readiness without a key: mocked end-to-end cloud benchmark
  (`tests/test_loop3.py` `FakeMCP`) + one-command runbook
  (`docs/CLOUD_REMEASURE.md`, `scripts/cloud_remeasure.sh`).
- Tests: 12 new (Loop 3), 43 total.

## v0.2 changes (2026-12-11)

- Cloud client rewritten to the documented MCP signatures (v0.1's
  `content`/`kind` args were wrong; `memory_promote`, `memory_get_all`,
  `knowledgebase_upload_document`, `artifact_*`, `datapack_*`,
  `track_token_usage` were missing). Full backend parity incl. SSE
  response unwrapping and free-tier error surfacing.
- `app/benchmark.py`: fresh-datapack measurement (A: 5 seeded, B: 10 repeats,
  C: 5 diversity incl. one out-of-scope escalation), three token estimators
  + per-estimator range, JSON output.
- Auditor writes a resolution artifact per promoted fix; conversations
  save the assistant reply as well as the user turn.
- Server/UI v0.2: `/api/status`, `/api/handle-all`, `/api/reset`,
  custom-ticket handling, artifacts endpoint, metrics cards + token bars,
  mode badge. SQLite WAL + busy timeout + request serialization fixed a
  real cross-process commit hang found during v0.2 testing.
- Tests: 14 new (mocked cloud client, artifacts, custom tickets, HTTP API).
