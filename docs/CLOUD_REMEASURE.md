# Cloud re-measurement runbook (Loop 3, 2026-12-11)

## Status: ready to run, blocked on one Park step

Everything that can be done without a Meko API key is done:

- `MEKO_MODE=cloud` with no key fails loudly with a clear message
  (verified; `tests/test_loop3.py::test_cloud_without_key_still_fails_loudly`).
- The full cloud path — `MekoCloudClient` + `RecallDesk` + `app.benchmark`
  — runs end-to-end against a mocked MCP transport
  (`tests/test_loop3.py::test_cloud_mode_end_to_end_with_mocked_transport`,
  `FakeMCP` backed by a local datapack): verify() ok, T-101→T-102 reuse,
  20-ticket benchmark, 4 shared memories, no duplicates. The only
  unverified piece is the real endpoint + a real key.
- One-command script: `scripts/cloud_remeasure.sh` (below).

## Run this the moment the key exists (Park step)

```bash
MEKO_API_KEY=... MEKO_DATAPACK_ID=recalldesk bash scripts/cloud_remeasure.sh
```

The key is passed as an env var only — never paste it into chat, a
file, or the script. The script runs, in order:

1. `verify()` — lists datapacks, confirms `recalldesk` is visible.
2. `python3 -m app.benchmark --json docs/benchmark-cloud.json` —
   the same A/B/C phases as the local benchmark, against Meko Cloud.
3. `python3 -m app.demo --fresh` — the T-101→T-102 story on cloud.

## After the run (agent step)

- Compare `docs/benchmark-cloud.json` with `docs/benchmark-v0.4.json`
  (local). Report both, labelled: local figures stay "local-mode
  estimates", cloud figures become the headline.
- Update README's measured table, `docs/SUBMISSION_GUIDE.md`'s
  paste-ready submission text, and `docs/DEMO_VIDEO_SCRIPT.md` if any
  figure moved.
- Record Meko's `track_token_usage` real model usage if available —
  that replaces the estimator range with billed usage for the demo.

## Caveats

- The cloud datapack must be fresh (or the benchmark numbers will
  reflect accumulated memories, exactly as in local mode — see the
  benchmark docstring). If a previous cloud run seeded it, create a
  fresh datapack or ask Park to reset it in the Meko portal first.
- Cloud traces live in the Meko portal, not via MCP
  (`MekoCloudClient` keeps a local mirror only) — see
  `docs/ARCHITECTURE.md` honest limits.
- Free-tier quotas (Meko MCP reference): context searches 1,000
  (one-time), memory searches 1,000, KB searches 1,000, memory adds
  10,000, conversation turns 1,000. One benchmark + demo run is far
  below these; a `free_tier_limit_reached` error surfaces loudly,
  never swallowed.
