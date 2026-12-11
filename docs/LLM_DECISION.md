# LLM reply layer — decision (Loop 3, 2026-12-11)

## Decision: ADOPT, conditionally — opt-in, off by default

`app/llm.py` implements a provider-agnostic LLM reply layer behind
`RECALLDESK_LLM=off` (default). The rule-based Resolver remains the
default and the benchmark headline is measured on it. The layer is
adopted only in this restricted shape; a full switch to LLM replies
was rejected (see below).

## Why not "LLM everywhere" (what was rejected)

| Risk | Evidence / reasoning |
|---|---|
| **No key, no live verification** | No LLM API key exists in this environment, and Park has not supplied one. The OpenAI-compatible provider is tested only against a local stub HTTP server (`tests/test_loop3.py`). Any claim about live LLM quality would be unverified. |
| **Cost eats the Track 08 headline** | An LLM reply costs output tokens on top of the retrieved slices. Arithmetic on the v0.4 benchmark (baseline 7,341, Meko-side 2,031, 15 tickets): at a realistic 150–300 output tokens per drafted reply, net total becomes 2,031 + 2,250–4,500 = 4,281–6,531, i.e. a **net saving of 11.0–41.7% (char estimator, hypothetical output budget)** versus the **67.9–71.5% gross (char/word/cl100k_base BPE estimators)** saving without the LLM. (LLM *input* is roughly the slices already counted in the Meko-side figure, so it is not double-counted.) Folding LLM tokens into the headline would hide this; they are tracked separately (`metrics()["llm_tokens"]`) and excluded. |
| **Hallucination** | A free-form draft can invent steps, links, or error codes. Mitigations in the adopted shape: system prompt forbids inventing and requires the literal reply `ESCALATE` when the context lacks the answer; a grounding check discards any draft sharing < 3 content words with the retrieved slices (falls back to the rule-based reply); the Auditor gate is unchanged — only grounded resolutions promote, and LLM-drafted ones promote at confidence **0.7** instead of 0.9, with the artifact marked LLM-drafted. |
| **Determinism** | All 31 pre-existing tests are deterministic with no network. The layer is off unless `RECALLDESK_LLM` is set, so the test suite and the demo are untouched by default. |

## What the adopted shape buys (why adopt at all)

- The evaluator's §1.5/§4 finding: "Resolver is rule-based with no
  LLM … the 'agent' looks thin." An opt-in, grounding-checked draft
  layer answers that without risking the deterministic core.
- It is the honest place for an LLM in this architecture: the *memory*
  (search → reuse → promote) is the judged behaviour; the LLM only
  rephrases a grounded resolution into a customer-facing reply.
- The provider interface is one method (`draft(prompt, slices)`), so
  a different provider (local model, another API) plugs in without
  touching the agents.

## What would change this decision

- A live key + a measured A/B: draft quality judged on the labelled
  retrieval cases, and net token saving (headline minus LLM output)
  reported next to the gross figure. If net saving collapses below
  ~20% or drafts fail the grounding check often, the layer stays off
  for the submission.
- A local/small model with negligible per-ticket cost would remove
  the cost objection; the grounding + confidence rules would stay.

## Status

- Implemented: `app/llm.py` (`StubProvider`, `OpenAICompatibleProvider`,
  `LLMLayer`, `llm_layer_from_env`), wired into `app/agents.py`
  (Resolver draft path, Auditor 0.7 confidence, separate token
  accounting). Default `off`.
- Live-verified: **no**. Stub-tested only. A real provider call needs
  Park to supply `RECALLDESK_LLM_API_KEY` (env var only, never in a
  file) and set `RECALLDESK_LLM=openai`.
