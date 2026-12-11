# ContextCon — HackerEarth Submission Guide (RecallDesk v0.4)

Official page: https://www.hackerearth.com/lp/challenges/contextcon
(Platform is **HackerEarth, not Devpost** — see RESEARCH.md §0.)
Deadline: **2027-01-17 23:59 PT = 2027-01-18 (Mon) 16:59 KST. Strict.**

## What the judges need (official checklist, verified 2026-12-11)

| # | Item | Status (v0.4) |
|---|---|---|
| 1 | Recorded demo — video link, **under 5 minutes** | Script ready: `docs/DEMO_VIDEO_SCRIPT.md` (2:45). Recording/upload = Park step |
| 2 | GitHub repository — public/open-source, with setup instructions | Code ready in `~/workspace/hackathons/contextcon/`; repo creation + push = Park step |
| 3 | Documentation (optional, recommended) — architecture, Meko usage, measured token/relevance metrics | Ready: `README.md`, `docs/ARCHITECTURE.md`, `docs/benchmark-v0.4.json`, `docs/retrieval-v0.4.json`, `docs/LLM_DECISION.md`, `RESEARCH.md` |

## Park steps, in order (agents must NOT do these)

### 1. HackerEarth account + registration (do first — it is free and quick)
- Go to https://www.hackerearth.com/lp/challenges/contextcon → "Register to build".
- Needed: name, email, company, LinkedIn profile, GitHub profile.
- Solo entry, team of 1. Registration closes with submissions (2027-01-17 PT).

### 2. Meko Cloud account + datapack + API key (do before the cloud re-measure)
- Sign up at https://cloud.mekodata.ai, create a datapack (suggested name: `recalldesk`).
- Settings → API Keys → create a key (`mko_tkn_…`, shown once). **Never paste the
  key into chat or commit it.** Pass it only as an environment variable.
- Free-tier quotas that bound the demo (MCP reference): context searches
  1,000 (one-time), memory searches 1,000, KB searches 1,000, memory adds
  10,000, conversation turns 1,000. Our full benchmark uses ~30 context
  searches — far inside the allowance. If a limit is ever hit, the app
  raises `Meko free-tier limit reached: <meter>` instead of silently degrading.

### 3. Cloud re-measurement (agent does this once the key exists)
One command (see `docs/CLOUD_REMEASURE.md` for the full runbook):
```bash
MEKO_API_KEY=... MEKO_DATAPACK_ID=recalldesk bash scripts/cloud_remeasure.sh
```
It runs `verify()` first, then the cloud benchmark
(`docs/benchmark-cloud.json`) and the cloud demo. The key is an env var
only — never paste it into chat or a file. The mocked end-to-end cloud
benchmark already passes (`tests/test_loop3.py`, `FakeMCP`), so the only
unverified piece is the real endpoint + key.
- If the datapack id is unknown, `datapack_search("recalldesk")` finds it.
- Then update `docs/benchmark-cloud.json` + README with the real numbers and
  note the local estimates they replace. Expect different (likely better)
  retrieval: Meko does hybrid semantic/keyword/entity search, the local
  stand-in does TF-scored keyword overlap only.

### 4. Public GitHub repo (push-ready — see PHASE2.md "공개 repo 준비 상태")
- Repo: `jisngprk/recalldesk` → https://github.com/jisngprk/recalldesk
  (remote `origin` already set locally; **not pushed yet** — push needs
  Park's auth: either Park creates the empty public repo on GitHub and
  gives Muse a fine-grained PAT (contents: write, this repo only), or
  Park runs `gh auth login` / pushes from his own machine).
- Push from the project folder once the repo exists and auth is ready:
  `git push -u origin main` (first push; default branch `main`).
- Check the repo's README renders, and that `python3 -m app.demo` works
  from a clean checkout with no keys (local mode).
- License: MIT (`LICENSE` file included).

### 5. Demo video (< 5 min)
- Follow `docs/DEMO_VIDEO_SCRIPT.md` (2:45). Record after step 3 if the
  cloud numbers are in, otherwise record the local-mode run and say so
  on screen (the UI labels local mode explicitly).
- Upload (YouTube unlisted is the usual choice) and keep the link.

### 6. Submit on HackerEarth (before 2027-01-18 16:59 KST)
- Submission form fields (per the official checklist): demo video link,
  GitHub repo link, documentation link/attachment.
- Suggested submission text (paste-ready):
  > RecallDesk — multi-agent support desk (Triage → Resolver → Auditor)
  > sharing one Meko datapack. Track 02 Agentic Support + Track 08 Token
  > Efficiency. A verified fix is promoted to collective memory once,
  > then reused with its source ticket cited; decision traces show why
  > each answer was given. Measured on a fresh datapack: 5/5 tickets
  > resolved, tokens 1,771 → 431 (74.2–75.7% reduction, char/word/cl100k_base BPE estimators); 15 tickets incl. 10 repeats:
  > 11 reused, reduction range 67.9–71.5% across char/word/real-BPE
  > estimators. Retrieval precision on 11 labelled cases: precision@2
  > 0.857, recall@2 1.0, false-reuse rate 0.2. Local-mode estimates; cloud
  > re-measurement pending Park’s key; local results in docs/benchmark-v0.4.json.
- Submit at least a day early if possible — HackerEarth + video upload
  are the two things that can still go wrong late.

### 7. After submitting
- Judging 2027-01-18–01-24 (Yugabyte experts). Final Demo Day date TBD,
  online live demo — finalists only; Park presents (agent can prep slides).
- Winners announced Feb 2027. People's choice ($1,000) is community-voted;
  voting method/period is still unconfirmed — check the HackerEarth page
  in January.

## Known unknowns (check before submitting)
- [ ] HackerEarth restricted-country list / Korea prize-payout procedure,
      tax forms, payout method (PayPal/bank). Not on the landing page.
- [ ] Whether one entry can win two prizes (e.g. Grand + Best use of shared memory).
- [ ] People's choice voting mechanics.
- [ ] Final Demo Day date/timezone.

## Pre-submission checklist (run the day before)
- [ ] `python3 tests/test_recall.py` — 5/5
- [ ] `python3 tests/test_phase2.py` — 18/18
- [ ] `python3 tests/test_loop2.py` — 8/8 (with tiktoken installed for the BPE checks; without it the BPE test skips and the rest still pass)
- [ ] `python3 tests/test_loop3.py` — 12/12 (retrieval precision, mocked cloud e2e, LLM layer)
- [ ] `python3 -m app.benchmark` — fresh numbers recorded
- [ ] `python3 -m app.retrieval_eval` — precision numbers recorded
- [ ] `python3 -m app.server` — UI loads, handle-all + custom ticket + reset work
- [ ] No API key, no `.db` file, no personal data in the repo (`git status` clean of secrets)
- [ ] README token figures match `docs/benchmark-v0.4.json`
- [ ] Video < 5:00, link opens without login
