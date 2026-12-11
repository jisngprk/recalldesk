# RecallDesk — Demo Video Script (2:45, limit < 5:00)

Target: a judge who has never seen the project understands in under
3 minutes why shared memory matters. Record the screen (UI at
http://127.0.0.1:8080) with voiceover; no facecam needed. Keep every
claim on screen — show the memory, the trace, and the numbers, don't
just say them.

## 0:00–0:20 — The problem (UI: empty desk, then T-101 arrives)
> "Support teams solve the same problem over and over. Every agent
> starts from zero, re-reads the whole runbook, and bills the customer
> — in tokens and in waiting — for what a colleague already learned
> yesterday. RecallDesk fixes that with one shared Meko datapack."

On screen: click **T-101** ("Can't log in — 2FA code keeps failing").

## 0:20–1:00 — First time: learn (UI: ticket card + traces)
> "Ticket one is the slow path. Triage searches Meko *before* solving —
> no shared memory yet, so it pulls the 2FA runbook instead. The
> Resolver fixes the clock-skew loop. Then the Auditor — the part most
> memory demos skip — checks the fix against the runbook and only then
> promotes it to collective memory, with confidence 0.9 and the source
> ticket attached. Guesses never get promoted."

On screen: trace list shows triage → resolver → auditor/promote;
Shared memory panel gains one entry, "from T-101". Point at the
baseline vs Meko bar for T-101 (244 → 68 tokens).

## 1:00–1:40 — Second time: reuse (UI: T-102)
> "Same symptom, different user. This time Triage finds yesterday's
> fix in shared memory and the Resolver reuses it — citing the ticket
> it came from. No re-reading the runbook, no re-deriving the fix."

On screen: click **T-102**. Ticket card shows the "reused" badge and
the resolution starting "Reused shared memory from T-101". Metrics
update live.

## 1:40–2:20 — Prove it with numbers (UI: metrics + bars)
> "Local-mode estimates on a fresh datapack, five seeded tickets:
> five resolved, tokens 1,771 down to 431 — a 74.2–75.7% reduction (char/word/cl100k_base BPE estimators). Add ten
> repeat login tickets and eleven of fifteen reuse shared memory, for
> 67.9–71.5% overall (char/word/cl100k_base BPE estimators). The baseline is honest: it's what a no-memory agent
> pays, stuffing the whole runbook plus every shared memory into the
> prompt — and it grows as memory grows, while Meko stays flat. Counted
> three ways — characters, words, and a real BPE tokenizer — the saving
> lands in a tight 67.9–71.5% range, so it isn't one counting rule's
> artefact. Full table in docs/benchmark-v0.4.json."

On screen: metrics cards + the baseline-vs-Meko bars. The metrics cards
now show the saving per estimator (char / word / real BPE), so the range
is visible on screen. Mention the
numbers are local-mode estimates; real Meko Cloud
numbers replace them once the datapack is live — see README.

## 2:20–2:45 — Why it maps to Meko (UI: memory + artifacts + traces)
> "Every agent call goes through Meko: context_search, memory_search,
> memory_add, memory_promote, conversations, knowledge, artifacts —
> the resolution report you just saw is saved as a datapack artifact —
> and decision traces, so any answer can show its work. One datapack,
> three agents, retrieved resolutions with source-ticket citations. That's RecallDesk."

On screen: scroll through Shared memory → Traces → Artifacts panels.
End card: repo URL + "ContextCon — Track 02 Agentic Support,
Track 08 Token Efficiency".

## Recording checklist
- [ ] Fresh DB first: `POST /api/reset` (or delete `data/recalldesk.db*`)
      so the numbers match the script (55.0–60.5% across char/word/cl100k_base BPE estimators for the two-ticket T-101+T-102 pair).
- [ ] Run `python3 -m app.demo` once off-camera to confirm the flow.
- [ ] 1080p screen capture, UI font legible; zoom to the metrics cards
      for the 1:40 segment.
- [ ] Export < 5:00 (target 2:45). Upload unlisted to YouTube (or any
      link HackerEarth accepts) — Park step.
- [ ] Captions/subtitles on; title the video "RecallDesk — ContextCon
      (Meko shared memory for support agents)".
