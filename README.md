# RecallDesk — ContextCon (Yugabyte / Meko)

Multi-agent support desk where one agent's fix becomes every agent's memory.

- **Track (primary):** 02 Agentic Support — "Never Solve It Twice"
- **Track (secondary, measured):** 08 Token Efficiency — "Do More With Fewer Tokens"
- **Core tech (required):** Meko Context Engine on YugabyteDB, via one MCP endpoint
  (`https://mcp.mekodata.ai/mcp`), one datapack per workspace.
- **Agents:** Triage → Resolver → Auditor, all sharing the same datapack.
- **Demo story (60 seconds):** Ticket #1 (login 2FA loop) is solved slowly, the fix is
  promoted to collective memory. Ticket #2 (same symptom, different user) is solved
  by reusing that memory — fewer tokens, faster, with a visible decision trace
  citing the first ticket.
- **Status:** v0.2 (2026-12-11, evaluation-loop fixes 2026-12-11). Tests 23/23 (5 Phase-1 + 18 Phase-2). Submission
  guide: `docs/SUBMISSION_GUIDE.md`. Demo script: `docs/DEMO_VIDEO_SCRIPT.md`.
  Public repo (push-ready, not yet pushed): https://github.com/jisngprk/recalldesk — see PHASE2.md "공개 repo 준비 상태".

## Measured results — ESTIMATES, not billed LLM tokens (fresh datapack, local mode — see "What the numbers mean")

| Run | Tickets | Resolved | Reused | Tokens baseline → Meko | Saving |
|---|---|---|---|---|---|
| Demo pair T-101+T-102 | 2 | 2 | 1 | 577 → 322 | **44.2%** |
| Seeded T-101..T-105 | 5 | 5 | 1 | 1,771 → 593 | **66.5%** |
| Seeded + 10 repeat logins | 15 | 15 | 11 (73.3%) | 7,131 → 2,883 | **59.6%** |

Word-based cross-check (final datapack state): −64.0% — agrees with the
char-based estimator, so the saving is not a counting artefact.
Full per-ticket table: `docs/benchmark-v0.2.json` (`python3 -m app.benchmark`).

**What the numbers mean.** All token figures on this page are **estimates
(~4 chars/token, Phase-1 definition) in local mode — not measured LLM
usage and not Meko's published pilot figures.** Baseline = whole runbook + ALL shared memories
stuffed into the prompt per ticket (what a no-memory agent pays; it grows as
memory grows). Meko = top 2 memories + 2 KB slices only. Numbers are
state-dependent: re-running the demo on a dirty DB changes them (second run
on the same DB measured 670 → 414, 38.2%, vs 44.2% fresh — the story still
holds, the headline does not), which is why the benchmark always uses a
fresh datapack and the demo warns on a dirty DB (`--fresh` for canonical
numbers). Real Meko Cloud retrieval is hybrid
semantic/keyword/entity, not keyword overlap — re-measure in cloud mode
after Park creates the key (below) and expect the numbers to move.

## Run (no keys needed — local mode)

```bash
python3 -m app.demo --fresh  # seeded demo: ticket 1 then ticket 2, prints metrics
python3 -m app.benchmark     # fresh-datapack measurement (5 seeded + 10 repeats)
python3 -m app.server        # http://127.0.0.1:8080  (web UI + JSON API)
python3 tests/test_recall.py # 5/5
python3 tests/test_phase2.py # 18/18 (cloud-client mocks, artifacts, API)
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
| `app/tokens.py` | Token estimators (char-based primary + word-based cross-check) |
| `app/agents.py` | Triage / Resolver / Auditor agents, all via the datapack; Auditor also writes a resolution artifact |
| `app/knowledge.py` | Seeded runbook + synthetic tickets (no real customer data) |
| `app/demo.py` | CLI demo + baseline-vs-Meko token measurement |
| `app/benchmark.py` | Fresh-datapack benchmark (5 seeded + 10 repeats), writes `docs/benchmark-v0.2.json` |
| `app/server.py` | stdlib-only web UI + JSON API (`/api/status`, `/api/tickets`, `/api/memory`, `/api/metrics`, `/api/traces`, `/api/artifacts`, `/api/handle`, `/api/handle-all`, `/api/reset`) |
| `app/static/index.html` | Single-page UI: metrics cards, baseline-vs-Meko bars, custom-ticket form, tickets, memory, traces, artifacts |
| `tests/test_recall.py` | Recall, promotion, trace and token-saving tests (5/5) |
| `tests/test_phase2.py` | MCP parsing, cloud-client signatures, artifacts, custom tickets, HTTP API, duplicate-promotion guard (18/18) |
| `RESEARCH.md` | Verified rules, eligibility, Park steps, idea, progress |
| `docs/ARCHITECTURE.md` | Architecture + judging-criteria mapping + corrected MCP tool reference |
| `docs/SUBMISSION_GUIDE.md` | HackerEarth submission steps + pre-submission checklist |
| `docs/DEMO_VIDEO_SCRIPT.md` | 2:45 demo video script (limit < 5:00) |
| `docs/benchmark-v0.2.json` | Measured numbers behind the README table |
| `PHASE2.md` | Phase-2 work log |

## Judging fit (why this wins points)

- **Use of Meko 30%:** every agent call goes through `context_search` /
  `memory_search`; conversations, memories, knowledge, artifacts and traces
  are all in the datapack; private memory is explicitly promoted to collective
  memory by the Auditor (the Meko "learnings" flow, `memory_promote`).
- **Impact 25%:** support teams really do re-solve the same issue; the demo
  measures it instead of claiming it.
- **Technical execution 20%:** working demo + benchmark + tests (23/23), stdlib-only, no LLM key required.
- **Innovation 15%:** the Auditor promotes only *verified* fixes, with a
  confidence + expiry, so shared memory does not rot.
- **Presentation 10%:** UI shows the exact memory + trace behind each answer;
  demo script and submission guide included.
