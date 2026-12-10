# ContextCon — Phase 2 Log (RecallDesk v0.2)

- **Date:** 2026-12-11 (KST)
- **Deadline:** 2027-01-18 (Mon) 16:59 KST (2027-01-17 23:59 PT) — HackerEarth
- **Prize:** $10,000 total (Grand $4,000 / 2nd $2,500 / 3rd $1,500 / Best use of shared memory $1,000 / People's choice $1,000)
- **Platform:** HackerEarth (NOT Devpost) — https://www.hackerearth.com/lp/challenges/contextcon
- **Work dir:** `~/workspace/hackathons/contextcon/`

## What Phase 2 did

### 1. Meko integration — implemented & verified as far as possible without a key
- Rewrote `MekoCloudClient` to the **documented** MCP signatures (verified
  against docs.mekodata.ai/reference/mcp-server/ on 2026-12-11). v0.1 sent
  wrong args (`content`/`kind` for `memory_add`, no `agent_id`) and lacked
  most of the interface, so cloud mode silently degraded (no seeding, no
  promotion, no trace, wrong baseline). v0.2 has full parity with
  `LocalDatapack`: `memory_add` (`text` + `agent_id` + metadata),
  `memory_promote` (`memory_ids=[...]`), `memory_get_all` (promoted paging),
  `context_search` (buckets + `match_quality`), `knowledgebase_search` /
  `knowledgebase_upload_document` (presigned-URL runbook upload),
  `conversation_create` (`session_id` dedup) / `conversation_add_message`
  (`input`/`output`), `artifact_put`/`artifact_get` (content hash),
  `datapack_list`/`datapack_search` (`verify()`), `track_token_usage`.
  SSE-framed MCP responses are unwrapped; free-tier limit errors are
  raised naming the meter, never swallowed.
- **Verification without a key:** 14 new tests in `tests/test_phase2.py`
  drive the cloud client against a mocked MCP transport (param names,
  bucket normalization, promote list, role→input/output mapping,
  full agent flow, missing-key error). All pass.
- **Live endpoint probe:** GET `https://mcp.mekodata.ai/mcp` → 405
  (POST-only, expected). Unauthenticated POST `initialize` returned
  nothing within 15s (no 401 observed) — auth behaviour unverified.
- **Real cloud run: BLOCKED on Park** — no account, API key, or datapack
  exists yet, and agents must not create them. `MEKO_MODE=cloud` without
  a key fails loudly with a clear message (verified). Cloud re-measurement
  is the first post-key step (`docs/SUBMISSION_GUIDE.md` §3).

### 2. Token saving — re-measured, honestly
- New `app/benchmark.py`: fresh datapack every run (numbers are
  state-dependent — re-running on a dirty DB changes them; that also
  explains the earlier 36.9% reading on a reused DB vs 44.2% fresh).
- Results (local mode, ~4 chars/token, fresh datapack):

  | Run | Tickets | Resolved | Reused | Tokens | Saving |
  |---|---|---|---|---|---|
  | T-101+T-102 demo pair | 2 | 2 | 1 | 577 → 322 | 44.2% (v0.1 figure reproduced exactly) |
  | Seeded T-101..T-105 | 5 | 5 | 1 | 1,771 → 593 | **66.5%** |
  | Seeded + 10 repeat logins | 15 | 15 | 11 (73.3%) | 7,131 → 2,883 | **59.6%** |

- Word-based cross-check (final state): −64.0% — agrees, so the saving
  is not a counting artefact. Per-ticket table: `docs/benchmark-v0.2.json`.
- Baseline definition (stated in README + script, not hidden): whole
  runbook + ALL shared memories stuffed per ticket; Meko sends top
  2 memories + 2 KB slices only. These are local estimates, not billed
  LLM usage and not Meko's published 93% pilot figure.

### 3. v0.2 implementation
- `app/tokens.py`: char-based primary estimator + word-based cross-check.
- Auditor now writes a versioned resolution-report artifact per promoted
  fix; conversations save the assistant reply as well as the user turn.
- Server/UI v0.2: `/api/status`, `/api/handle-all`, `/api/reset`,
  custom-ticket handling, `/api/artifacts`, metrics cards, baseline-vs-Meko
  bars, mode badge (local vs cloud), `RECALLDESK_DB` override.
- **Bug found & fixed during v0.2 testing:** two processes sharing
  `data/recalldesk.db` wedged on a SQLite commit (server + CLI). Fixed
  with WAL + `busy_timeout=30s` + request serialization (`RLock`) +
  `daemon_threads`; test server now uses an isolated temp DB. Verified by
  running the CLI demo while the server served requests — no hang.
- Submission scaffolding: `.gitignore` (excludes `data/*.db*`, `.env`),
  MIT `LICENSE`.

### 4. Submission artefacts
- `README.md` rewritten (v0.2, measured table, cloud setup, quotas).
- `docs/ARCHITECTURE.md` rewritten (corrected MCP tool reference, quotas,
  honest limits, v0.2 changelog).
- `docs/DEMO_VIDEO_SCRIPT.md` — 2:45 script (limit < 5:00), shot-by-shot.
- `docs/SUBMISSION_GUIDE.md` — HackerEarth steps, cloud re-measure
  procedure, paste-ready submission text, pre-submission checklist.
- `docs/benchmark-v0.2.json` — measured numbers.

## Test results (2026-12-11, final run)

| Suite | Result |
|---|---|
| `python3 tests/test_recall.py` (Phase 1) | **5/5 PASS** |
| `python3 tests/test_phase2.py` (Phase 2) | **14/14 PASS** |
| `python3 -m app.benchmark` | 15/15 resolved, −59.6% (see table above) |
| `python3 -m app.demo` (fresh DB) | 44.2% — v0.1 figure reproduced |
| Server smoke (curl: status, handle-all, custom ticket, artifacts, reset) | PASS, incl. CLI demo running concurrently |
| `MEKO_MODE=cloud` without key | Fails loudly: `MEKO_API_KEY is not set` (by design) |

## Evaluator loop (EVALUATION.md, independent review 2026-12-11 01:45–01:53 KST)

An independent evaluator reviewed the v0.2 snapshot mid-edit (score 38/60,
win probability 3/10 — submission not yet possible: no repo, video, registration,
or Meko account). Its actionable findings were fixed in this same Phase 2
and locked in with tests (now 17 Phase-2 + 5 Phase-1 tests, all passing):

| Evaluator find | Fix |
|---|---|
| Seed duplicated runbooks (search for single word "login" never matched the ≥2-word threshold) | `list_knowledge()` + title-based dedup in `seed()`; test `test_seed_does_not_duplicate_runbook` (stays 4 rows across instances) |
| 2nd demo run broke the story: T-101 "reused" its own fix | Triage filters out memories whose `source_ticket` is the ticket itself; demo warns on dirty DB + `--fresh` flag; test `test_second_run_does_not_self_reuse` |
| Server restart zeroed metrics while memories/traces survived | Tickets persisted in a local `tickets` table and restored in `seed()`; test `test_tickets_persist_across_restart` |
| `test_server_api` timed out (handle-all ~3.8s vs 5s client timeout) | Client timeout 5s → 15s; plus WAL/RLock fix from the earlier hang |
| `benchmark --db` could delete the project's live DB | Refuses to delete an existing `--db` outside the temp dir unless `--force` |
| README/ARCHITECTURE drifted from v0.2 | Both rewritten for v0.2 (benchmark, `/api/reset`, cloud parity, artifacts no longer "next step") |
| T-104 sends only 43 tokens — per-ticket variance | Noted in benchmark notes + README: report totals, not single tickets |

Not fixed by agent (Park steps): real Meko Cloud run, public GitHub repo,
demo video recording, HackerEarth registration — these are what keep the
evaluator's 3/10 from rising. The evaluator's weighted judge score on the
reviewed snapshot was 6.55/10 (Meko 6, Impact 7, Execution 7, Innovation 6,
Presentation 7).

## Park steps (direct actions only — agents must not do these)

| # | Step | Status |
|---|---|---|
| 1 | HackerEarth account + ContextCon registration (name, email, company, LinkedIn, GitHub) | ☐ Park 대기 |
| 2 | Meko Cloud account + datapack (`recalldesk`) creation | ☐ Park 대기 |
| 3 | Meko API key issuance → pass as `MEKO_API_KEY` env var only (never in chat / never commit) | ☐ Park 대기 |
| 4 | GitHub public repo creation + push of this folder | ☐ Park 대기 (code ready) |
| 5 | Demo video recording + upload (< 5 min; script ready) | ☐ 미착수 |
| 6 | HackerEarth final submission (video link + repo link + docs) | ☐ 미착수 — 마감 2027-01-18 16:59 KST |
| 7 | (Optional) Discord join — mekodata.ai/discord | ☐ 선택 |

## Next actions (in order)
1. **Park:** HackerEarth registration + Meko account/datapack/API key (steps 1–3 above).
2. **Agent (once key exists):** `MEKO_MODE=cloud` verify → `app.benchmark` cloud
   re-measurement → update `docs/benchmark-v0.2.json` + README figures.
3. **Park:** GitHub public repo push.
4. **Park (+ agent script):** record demo video per `docs/DEMO_VIDEO_SCRIPT.md`.
5. **Park:** HackerEarth submission — ideally a day early (by 2027-01-17).
6. Judging 2027-01-18–01-24; Final Demo Day TBD (online, finalists only).

## Open / unconfirmed (unchanged from Phase 1)
- HackerEarth restricted-country list; Korea prize-payout procedure/tax/payment method.
- Whether one entry can win two prizes (e.g. Grand + Best use of shared memory).
- People's choice voting method/period; Final Demo Day date/timezone.
- Meko Free-tier credit top-up procedure (Discord channel per 2nd-hand sources, unconfirmed).
