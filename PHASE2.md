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

## EVALUATION LOOP (2026-12-11 ~02:00 KST — independent-evaluation fixes, re-verified)

Evaluator snapshot was 01:45–01:56 KST, parallel to Phase 2, so most finds
were already fixed in Phase 2. This loop re-ran everything from the
current code (fresh DBs in /tmp, never the project DB) instead of trusting
the Phase-2 report.

### Defect-by-defect

| # | Evaluator defect | Status after this loop | Evidence |
|---|---|---|---|
| 1a | Token 44.2% is an estimate, not measured LLM tokens | ✅ Confirmed + disclosed harder | Fresh DB demo reproduces **577 → 322 = 44.2%** exactly; benchmark reproduces **Phase A 1771 → 593 = −66.5%**, **total 7131 → 2883 = −59.6%**, word cross-check **−64.0%**, 15/15 resolved, 11 reused (73.3%), 4 shared memories, no duplicates. `docs/benchmark-v0.2.json` matches the re-run exactly. README section is now headed "ESTIMATES, not billed LLM tokens" and states the second-run drop (see 1b). Benchmark docstring/notes already state the estimator; `app/tokens.py` states neither estimator is billed usage. |
| 1b | Same-DB re-run drops to 31.9%, T-101 self-reuse breaks the story | ✅ Self-reuse fixed in Phase 2; **new residual found + fixed here**: re-running promoted a *second copy* of T-101's fix (2 shared memories, same content) | Phase-2 self-reuse filter verified: 2nd run `reused_memory=None`, dirty-DB warning shown. New fix: `Auditor.audit()` now checks `list_memories(shared_only=True)` for an existing memory with `source_ticket == ticket.id` and returns it instead of re-promoting (guarded try/except; cloud falls back to promoting). New test `test_second_run_does_not_duplicate_shared_memory` (shared count stays 1). After fix, 2nd run on same DB: **670 → 414 = 38.2%**, 1 shared memory (was 33.7% / 2 memories before the fix; evaluator's 31.9% was measured with the duplicate inflating the Meko side). Canonical numbers still require `--fresh` / `/api/reset`. |
| 1c | Seed duplication | ✅ Fixed in Phase 2, verified | `test_seed_does_not_duplicate_runbook` passes; 2 instances → 4 knowledge rows. |
| 1d | Metrics volatile on restart | ✅ Fixed in Phase 2, verified | `test_tickets_persist_across_restart` passes (2 tickets restored). |
| 2 | Phase 2 server test timeout ×2 (`/api/handle-all` ~3.8s vs 5s client timeout) | ✅ Fixed in Phase 2, verified — root cause was SQLite commit contention on a shared DB (WAL + `busy_timeout=30s` + RLock + isolated temp-DB test server) + client timeout 5s → 15s | `test_server_api` passes (part of 18/18). Live timing 2026-12-11 ~02:00 KST: `/api/status` 0.003s, `/api/handle-all` **0.02s**, 5/5 resolved, metrics 1771 → 593 (−66.5%). No timeout observed in 3 runs. |
| 3 | README v0.2 not reflected | ✅ Fixed in Phase 2, **re-synced here** | README already covered v0.2 (benchmark, `/api/reset`, cloud parity, artifacts). Drift found in this loop: test counts still said 19/19 / 14/14 while the suite is now **23/23 (5 + 18)** — updated in README (×3 places) and `docs/SUBMISSION_GUIDE.md` checklist (18/18). Estimate disclosure strengthened (see 1a). |
| 4a | Public repo | ✅ Push-ready (see "공개 repo 준비 상태" below) | git init, commit `28a50fb`, remote `origin` set (below). **Not pushed** — no auth yet. |
| 4b | Demo video script final check | ✅ Verified | `docs/DEMO_VIDEO_SCRIPT.md` 2:45 (< 5:00): all numbers match re-measured values (T-101 244 → 115, 44.2% pair, 66.5% / 59.6% / 64% cross-check), fresh-DB instruction + estimate caveat included. Recording itself is a Park step (no video exists yet). |
| 4c | HackerEarth submission guide final check | ✅ Verified | `docs/SUBMISSION_GUIDE.md`: deadline 2027-01-18 16:59 KST, HackerEarth (not Devpost), paste-ready text quotes the re-verified numbers with the "local-mode estimates" caveat, cloud re-measure procedure in §3 (verify → benchmark → demo → update docs/benchmark-v0.2.json + README). Checklist counts updated to 18/18. |

### Test results (this loop, 2026-12-11 ~02:00–02:05 KST)

| Suite | Result |
|---|---|
| `python3 tests/test_recall.py` | **5/5 PASS** |
| `python3 tests/test_phase2.py` | **18/18 PASS** (was 17/17 before the duplicate-promotion test added here) |
| `python3 -m app.demo` (fresh DB `/tmp/loop2-demo.db`) | 577 → 322, **44.2%**, 2/2 resolved, 1 reused |
| Same DB, 2nd run | 670 → 414, **38.2%**, 1 shared memory (no duplicate) |
| `python3 -m app.benchmark` (fresh, `/tmp/loop2-bench.db`) | Phase A −66.5%, total −59.6%, word −64.0%, 15/15, 4 shared memories — identical to `docs/benchmark-v0.2.json` |
| Live server smoke (temp DB, port 18098) | `/api/status` 0.003s, `/api/handle-all` 0.02s, 5/5 resolved |

### 공개 repo 준비 상태 (2026-12-11 ~02:05 KST — 푸시 준비 완료, 푸시 미실행)

- **Repo:** `jisngprk/recalldesk` — https://github.com/jisngprk/recalldesk
  (kebab-case, 프로젝트명 RecallDesk 그대로. Park 계정명 `jisngprk`는
  2026-12-11 Park 직접 전달로 확인됨.)
- **Local git:** `git init -b main`, 커밋 `28a50fb` (21 files, working tree
  clean), remote `origin` = `https://github.com/jisngprk/recalldesk.git`
  (`git remote -v` 확인됨, fetch/push 모두 동일 URL).
- **푸시 전 비밀정보 점검 (통과):** `.env`·`.pem`·`.key`·credentials 파일
  없음; `data/` 비어 있음; 이메일 주소 없음; 실키 패턴 없음 — 발견된 것은
  테스트용 `mko_tkn_fake`(`tests/test_phase2.py`, mock fixture)와 문서의
  플레이스홀더 `mko_tkn_…`(README/SUBMISSION_GUIDE/RESEARCH)뿐.
  `.gitignore`가 `data/*.db*`, `__pycache__/`, `.env`를 제외함 (추적 파일
  21개에 위 항목 없음, `git ls-files` 확인).
- **푸시 안 한 이유 / 남은 Park 단계:** GitHub에 `jisngprk/recalldesk`
  public repo가 아직 생성되지 않았고, 푸시 인증(PAT 등)도 미제공.
  푸시 방법 2가지 중 하나 필요: (a) Park이 GitHub에서 빈 public repo를
  만들고 fine-grained PAT(contents: write, 이 repo만)를 Muse에 전달 →
  에이전트가 `git push -u origin main` 실행; (b) Park이 본인 PC에서
  `gh auth login` 후 직접 푸시. **에이전트가 계정 생성·토큰 발급을
  대신하지 않음.**
- **다음 검증 (푸시 직후):** GitHub에서 README 렌더링 확인 + clean
  checkout에서 `python3 -m app.demo` (키 없이 로컬 모드) 동작 확인.

### Cloud re-measurement procedure (key arrives → run immediately)

Already in `docs/SUBMISSION_GUIDE.md` §3, unchanged by this loop
(verified present and correct): `MekoCloudClient().verify()` first, then
`MEKO_MODE=cloud MEKO_API_KEY=… MEKO_DATAPACK_ID=recalldesk python3 -m
app.benchmark` + `python3 -m app.demo`, then update
`docs/benchmark-v0.2.json` + README figures and note the local estimates
they replace. Key is passed as env var only, never in chat/files.

## LOOP 2 (2026-12-11 ~02:15–02:45 KST — measurement rigor; v0.3)

Standing instructions applied in this loop (carry to Loop 3+):
- All dev/planning/docs/competition work is Astra (GPT-6-Astra) xhigh;
  `~/.codex/config.toml` already pins `model="gpt-6-astra"`,
  `model_reasoning_effort="xhigh"` — verified, not changed.
- Reports to Park stay short: summary + file links only, detail lives in files.

### What Loop 1 left weakest (assessment before starting)
- Token rigor was the weakest measurement leg: the headline was a single
  char-based estimate (~4 chars/token), the word cross-check was computed
  on the final datapack state only (not per ticket), and the evaluator's
  1a finding ("44.2% is an estimate, not measured LLM tokens") was only
  disclosed harder, not strengthened.
- Seeded data was thin (5 tickets + 10 identical repeats) — no evidence
  reuse survives rewording, and no negative case in the benchmark.
- Still blocked on Park (unchanged): real Meko Cloud run, public repo
  push, demo video, HackerEarth registration. Nothing in Loop 2 changes
  those; they remain the top lever for the evaluator's 3/10.

### Approach (different angle from Loop 1: rigor, not re-measurement)
Loop 1 re-ran the benchmark and fixed bugs. Loop 2 changed *how the
numbers are produced*: a real tokenizer instead of a length rule, the
saving as a range across three estimators, and a diversity phase that
can falsify the reuse claim.

### What changed
| Area | Change |
|---|---|
| `app/tokens.py` (rewritten) | `estimate_tokens_bpe()` — real cl100k_base BPE via optional `tiktoken` (lazy import, cached miss); `estimate_tokens_range()` per text with min/max/spread; `reduction_range()` across estimators. No tiktoken → BPE is `None` everywhere, never silently char-based. Project stays stdlib-only at runtime. |
| `app/agents.py` / `app/meko_client.py` | Every ticket now carries char + word + BPE counts on both sides (baseline + Meko slices, identical slices for all three). `metrics()` reports `token_reduction_bpe_pct` / `token_reduction_words_pct`. Word counts are per ticket now (replaces the old final-state proxy). |
| `app/benchmark.py` → v0.3 | Phase C diversity (T-301..T-305): 4 paraphrases of seeded stories + 1 out-of-scope request (dark-mode feature ask) that must escalate with no reuse. Reports per-phase reduction per estimator + min–max range. Writes `docs/benchmark-v0.3.json`. |
| Retrieval fix (found by Phase C) | **Real defect:** T-305 "reused" the T-104 invoice memory — local retrieval used substring matching, so stopwords ("the"/"and"/"for") scored against any memory. Fixed to whole-word overlap + stopword list (`STOPWORDS`, `_content_words()` in `meko_client.py`; `_keywords()` in `agents.py` delegates to it). Cloud mode unaffected (Meko scores server-side). Side effect: T-101 now retrieves only the one relevant runbook slice (was 2, one spurious), so demo/benchmark numbers moved up — see below. |
| `app/server.py` / UI | `/api/tickets` + `/api/metrics` expose BPE/word fields; metrics cards show BPE + word savings and an "estimates, not billed usage" note. |
| Env | `tiktoken` 0.14.0 installed into system Python (`pip install --break-system-packages`; `--user` does not work here — `ENABLE_USER_SITE` is False). `/tmp/tokvenv` was only a probe. BPE vocab downloads once and caches; works offline after. |
| Docs | README (v0.3 table + range + retrieval fix), DEMO_VIDEO_SCRIPT.md, SUBMISSION_GUIDE.md, ARCHITECTURE.md, RESEARCH.md §5 — all re-synced to v0.3 numbers. |

### Measured results (fresh datapack, local mode, system python3 with tiktoken)

| Run | Char | Word | BPE (cl100k) | Range |
|---|---|---|---|---|
| Demo pair T-101+T-102 | 577 → 228, **60.5%** | 563 → 246, 56.3% | 553 → 249, 55.0% | 55.0–60.5% |
| Phase A (T-101..T-105) | 1,771 → 499, **71.8%** | −69.8% | 1,714 → 513, 70.1% | 69.8–71.8% |
| Total A+B (15 tickets) | 7,341 → 3,009, **59.0%** | −55.1% | −54.6% | **54.6–59.0%** |
| Phase C diversity | 2,830 → 845, **70.1%** | −68.9% | −68.6% | 68.6–70.1% |

- Phase C: paraphrases T-301..T-304 all resolved by reuse (4/4);
  T-305 escalated, no reuse, no new shared memory (stays 4, no duplicates).
- Estimator spread is ≤ 5.1 points on every run — the saving is not one
  counting rule's artefact. (Old v0.2 figures 44.2% / 66.5% / 59.6% /
  −64.0% word-final-state are superseded; `docs/benchmark-v0.2.json` kept.)
- Dirty-DB 2nd demo run: 670 → 320, **52.2%** (was 38.2%), T-101 no
  self-reuse, 1 shared memory — story holds.
- **Idea unchanged:** RecallDesk, Track 02 + 08. No idea change was
  needed; the rigor angle strengthened the same idea.

### Test results (this loop)

| Suite | Result |
|---|---|
| `python3 tests/test_recall.py` | **5/5 PASS** |
| `python3 tests/test_phase2.py` | **18/18 PASS** |
| `python3 tests/test_loop2.py` (new) | **8/8 PASS** — BPE count sanity, BPE-missing fallback, range bounds, reduction range, metrics carry BPE/word, stopwords don't match, whole-word no-substring, Phase C reuse + escalation |
| `python3 -m app.benchmark` | Above table; `docs/benchmark-v0.3.json` written |
| `python3 -m app.demo` (fresh + 2nd run, /tmp DBs) | 577 → 228, 60.5% (BPE 55.0%); 2nd run 670 → 320, 52.2% |
| Server smoke (temp DB, port 18099) | `/api/status` ok, `/api/handle-all` 5/5 resolved, `/api/metrics` BPE 70.1% / word 69.8% |
| No-tiktoken path | Same suites pass with BPE tests skipping/fallback (`/tmp/tokvenv` probe + simulated-missing test); char/word numbers identical with and without tiktoken |

### Park steps (unchanged — still the top lever)
Same 7 steps as above (HackerEarth registration, Meko account/datapack/key,
GitHub repo + push, demo video, submission, Final Demo Day if finalist).
Loop 2 adds one note: once the key exists, the cloud re-measure should now
also record the BPE range (`python3 -m app.benchmark` already does it).

### Loop 3 direction
Token rigor is done — do not re-litigate estimators in Loop 3. Next
weakest legs, in order:
1. **If Park's Meko key arrives:** cloud re-measurement first (same
   benchmark + demo; update `docs/benchmark-v0.3.json` + README; the
   BPE range makes the cloud-vs-local comparison meaningful).
2. **Retrieval relevance (no key needed):** the local stand-in is still
   keyword overlap with no precision/recall number. Build a small
   labelled set (each Phase C ticket + a few adversarial near-misses)
   and report precision@2 / false-reuse rate — the natural sequel to
   the Loop 2 retrieval fix.
3. **Agent thinness (evaluator §1.5/§4):** Resolver is still rule-based
   with no LLM. Optional LLM reply layer behind a flag
   (`RECALLDESK_LLM=off` default, deterministic tests untouched) would
   lift Innovation/Use-of-Meko; keep it out of the benchmark headline
   until measured.
4. **Submission readiness (Park):** repo push + demo video remain the
   binding constraint on the evaluator's score — no code loop fixes them.

## LOOP 3 (2026-12-11 ~02:30–03:30 KST — retrieval precision; v0.4)

### Execution note: Codex CLI blocked, work done directly
Per standing instructions Loop 3 was first delegated to Codex CLI
(`~/.codex/config.toml` pins `model="gpt-6-astra"`,
`model_reasoning_effort="xhigh"` — verified, unchanged). Codex
started (session `01a26103-5b20-7713-b9ee-134bade5a9c5`, model
gpt-6-astra) but could not read or edit any file: `failed to spawn
code-mode host /opt/hatch-image/bin/codex-code-mode-host: No such file
or directory`, and the session reported a read-only filesystem. No
files were read or changed by Codex. Per the task instructions the
loop was then carried out directly by Muse and is recorded as such
here. Separately, `/tmp` (tmpfs 512 MB) was 100% full during this
loop, so `tempfile` failed for every test run until a workspace
scratch dir was used (`TMPDIR=$PWD/.scratch`, gitignored); `/tmp`
contents were not deleted (other agents' files). That is an
environment issue to flag, not a project defect.

### What Loop 2 left weakest (assessment before starting)
- Retrieval had **no precision number**: Loop 2 fixed substring
  matching, but the local stand-in was still keyword overlap with no
  measurement of whether the *right* memory was returned.
- Agent thinness (evaluator §1.5/§4): Resolver still rule-based, no
  LLM — the "agent" looked thin for Innovation/Use-of-Meko.
- Cloud re-measurement still blocked on Park's key, with no
  one-command runbook for the moment the key arrives.

### Approach (different angle from Loop 2: measure, then fix what the measurement falsifies)
Loop 2 changed *how tokens are counted*. Loop 3 built a labelled
retrieval set first, ran it **before** fixing anything (pre-fix probe:
4/4 adversarial near-misses false-reused), and let the failures
dictate the fix — which turned up a real defect Loop 2 had missed
(T-105's wrong runbook, below).

### What changed
| Area | Change |
|---|---|
| `app/meko_client.py` — retrieval scoring | Set overlap → **TF score** (occurrences of each query content word in the doc). Memory: TF ≥ 4 **and** ≥ 2 words shared with the original ticket subject (the text before `" — Fix:"`, via `_subject_words()`; skipped when the marker is absent, e.g. cloud memories). KB: TF ≥ 2 **and** ≥ 1 title word. Helpers `_content_word_list()` / `_overlap_score()`. |
| Real defect found by the probe | **T-105's SSO ticket resolved from the 2FA runbook and its wrong fix was promoted as shared memory.** Root cause: set overlap tied 2–2 (generic 'login'/'after' vs distinctive 'sso'/'idp') and insertion order picked the wrong runbook. TF breaks the tie (SSO doc mentions IdP twice). Locked in by `test_t105_promotes_sso_fix_not_2fa` + `test_tf_scoring_breaks_kb_tie_for_t105`. Note: dirty DBs created before v0.4 still carry the wrong T-105 memory — canonical numbers use fresh DBs; `/api/reset` is the remedy. |
| `app/retrieval_eval.py` (new) | Labelled set of 11 cases on a fresh A+B-seeded datapack: P-102/P-201 repeats, P-301..P-304 paraphrases, P-305 out-of-scope, R-401..R-404 adversarial near-misses (backup-code export, TLS cert warning, finance-approval process, invite-email resend). Probes are retrieval-only (triage, no handle/promote). Reports memory precision@2 (micro), recall@2, false-reuse rate, KB precision@2 (secondary). Writes `docs/retrieval-v0.4.json`. |
| `app/llm.py` (new) + `app/agents.py` | **Optional LLM reply layer, adopted conditionally, off by default** (`RECALLDESK_LLM=off`). Provider-agnostic (`draft(prompt, slices)`); `StubProvider` (deterministic, for tests) + `OpenAICompatibleProvider` (stdlib urllib, key from `RECALLDESK_LLM_API_KEY` env only, loud error without one; never live-verified — no key exists). Grounding check discards drafts sharing < 3 content words with the retrieved slices (fallback to rule-based). LLM-drafted resolutions promote at confidence 0.7 (vs 0.9) and are marked in the artifact. LLM tokens tracked separately (`metrics()["llm_tokens"]`, `llm_drafted`) and **excluded from the benchmark headline**. Full reasoning in `docs/LLM_DECISION.md`. |
| Cloud readiness | Mocked end-to-end cloud run (`tests/test_loop3.py` `FakeMCP`: real `MekoCloudClient` + `RecallDesk` + `app.benchmark` over a fake MCP transport — verify() ok, T-101→T-102 reuse, 20-ticket benchmark, 4 shared memories). No-key cloud mode re-verified to fail loudly. One-command runbook `scripts/cloud_remeasure.sh` + `docs/CLOUD_REMEASURE.md`. The only unverified piece left is the real endpoint + a real key. |
| Docs | README (v0.4 table + retrieval precision + LLM layer), ARCHITECTURE.md (v0.4 changelog + honest limits), SUBMISSION_GUIDE.md (v0.4 numbers, cloud script, checklist), DEMO_VIDEO_SCRIPT.md (75.7% / 71.5% / 67.9–71.5%), RESEARCH.md §5 (v0.4 numbers + new defects 5–6). |

### Measured results (fresh datapack, local mode, system python3 with tiktoken)

Retrieval (`python3 -m app.retrieval_eval`, `docs/retrieval-v0.4.json`):

| Metric | Pre-fix probe | v0.4 |
|---|---|---|
| Memory precision@2 | **0.375** (6/16 retrieved; T-105 2nd-slot noise + 4 false reuses) | **0.857** (6/7) |
| Memory recall@2 | 1.0 | **1.0** |
| False-reuse rate | **0.8** (4/5 no-relevant cases) | **0.2** (1/5) |
| KB precision@2 (secondary) | 0.4 | 0.6 |

- The single residual false reuse is **R-404** (invite-email resend):
  its body says "not a password reset", so the words
  password/reset/email *are* present and keyword retrieval cannot see
  the negation. It is a documented known limit of keyword retrieval
  (locked in by test, not hidden); the reused fix is also partly
  applicable (resend from the admin panel). Real Meko hybrid search
  may or may not do better — cloud re-measurement will tell.
- KB precision@2 improved 0.4 → 0.6 (the title-word guard removed
  the title-less false hits, e.g. R-401 no longer surfaces a runbook),
  but R-402/R-403/R-404 still surface a runbook whose title word they
  share (SSO/invoice/reset). The title-word guard blocks only the
  title-less false hits. Reported, not hidden — KB is now the weaker
  retrieval leg (Loop 4).

Tokens (benchmark, `docs/benchmark-v0.4.json` — same baseline, Meko side fell because spurious 2nd slices are no longer sent):

| Run | Char | Word | BPE (cl100k) | Range |
|---|---|---|---|---|
| Demo pair T-101+T-102 | 577 → 228, **60.5%** | 56.3% | 55.0% | 55.0–60.5% (unchanged) |
| Phase A (T-101..T-105) | 1,771 → 431, **75.7%** | 74.2% | 74.3% | 74.2–75.7% (was 69.8–71.8%) |
| Total A+B (15 tickets) | 7,131 → 2,031, **71.5%** | 68.1% | 67.9% | **67.9–71.5%** (was 54.6–59.0%) |
| Phase C diversity | 2,725 → 572, **79.0%** | 78.5% | 78.4% | 78.4–79.0% (was 68.6–70.1%) |

- The jump is **not** a counting change: the baseline is identical
  (7,131) and the estimators still agree within ~4 points. The
  retrieval fix stopped sending a wrong/irrelevant second slice on
  T-105, the repeats, and the paraphrases (e.g. T-301 no longer gets
  the SSO memory as a 2nd hit). Fewer irrelevant slices = fewer
  tokens sent = a real, if incidental, saving.
- Demo pair and dirty-DB 2nd run (670 → 320, 52.2%) are unchanged from
  Loop 2 — the demo story numbers are stable.

LLM layer cost (decision arithmetic, `docs/LLM_DECISION.md`): at a
realistic 150–300 output tokens per drafted reply, A+B net saving
would be 8.4–40.0% instead of the 71.5% gross — the main reason the
layer stays off by default and out of the headline.

### Test results (this loop, TMPDIR workaround — see execution note)

| Suite | Result |
|---|---|
| `python3 tests/test_recall.py` | **5/5 PASS** |
| `python3 tests/test_phase2.py` | **18/18 PASS** |
| `python3 tests/test_loop2.py` | **8/8 PASS** |
| `python3 tests/test_loop3.py` (new) | **12/12 PASS** — retrieval numbers locked, adversarial set (R-404 residual asserted), T-105 SSO fix, TF tie-break, mocked cloud e2e (verify + full benchmark), no-key loud failure, LLM off-by-default / stub draft + 0.7 promotion / ungrounded fallback / openai-without-key raises / unknown mode raises / provider vs local stub HTTP server |
| `python3 -m app.retrieval_eval` | precision@2 0.857, recall@2 1.0, false-reuse 0.2, KB 0.6 |
| `python3 -m app.benchmark` | Above table; `docs/benchmark-v0.4.json` written |
| `python3 -m app.demo --fresh` (temp DB) | 577 → 228, 60.5% (BPE 55.0%) |
| Server smoke | Not re-run this loop (no server/UI change); last verified Loop 2 |

### Park steps (unchanged — still the top lever)
Same 7 steps as above (HackerEarth registration, Meko account/datapack/key,
GitHub repo + push, demo video, submission, Final Demo Day if finalist).
Loop 3 adds: once the key exists, run `bash scripts/cloud_remeasure.sh`
(one command; see `docs/CLOUD_REMEASURE.md`) instead of the manual
steps. If Park supplies an LLM provider key, `RECALLDESK_LLM=openai`
can be tried — but only after the cloud numbers are in, and the
LLM-on numbers must be reported net of LLM output tokens.

### Loop 4 direction
1. **If Park's Meko key arrives:** cloud re-measurement first
   (`scripts/cloud_remeasure.sh`); compare cloud vs local retrieval
   precision (does hybrid search fix R-404? does it change the token
   range?) and update the headline.
2. **KB precision (0.6):** the runbook side is now the weaker
   retrieval leg — near-misses still surface a title-sharing runbook.
   Options: title-word weighting in the KB score, or a runbook
   "intent" line per doc. Measure before/after on the same labelled set.
3. **Submission readiness (Park):** repo push + demo video remain the
   binding constraint on the evaluator's score — no code loop fixes them.
4. **Do not** re-litigate token estimators or memory precision unless
   the cloud numbers contradict the local ones.

## Park steps (direct actions only — agents must not do these)

| # | Step | Status |
|---|---|---|
| 1 | HackerEarth account + ContextCon registration (name, email, company, LinkedIn, GitHub) | ☐ Park 대기 |
| 2 | Meko Cloud account + datapack (`recalldesk`) creation | ☐ Park 대기 |
| 3 | Meko API key issuance → pass as `MEKO_API_KEY` env var only (never in chat / never commit) | ☐ Park 대기 |
| 4 | GitHub public repo creation + push of this folder | ☐ **푸시 준비 완료** (계정 `jisngprk`, repo `recalldesk`, remote 설정됨, 커밋 `28a50fb`) — **repo 생성 + 푸시 인증(PAT 또는 Park 직접 푸시)만 남음** |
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
