"""Optional LLM reply layer (v0.4, Loop 3) — OFF by default.

Decision (see docs/LLM_DECISION.md): ADOPTED as an opt-in layer, not
as the default Resolver. The rule-based Resolver stays the default:
it is deterministic, tested, and free, and the Track 08 token headline
is measured on it. An LLM draft is only a *reply polisher*: it may
rephrase a resolution grounded in a retrieved memory or runbook, it
may never invent a fix, and the Auditor gate is unchanged (only
grounded resolutions promote — LLM-drafted ones at lower confidence).

Shape:
  * Provider-agnostic: any callable object with
    ``draft(prompt, slices) -> (text, usage_in, usage_out)``.
  * ``RECALLDESK_LLM=off`` (default) — no LLM, zero behaviour change.
  * ``RECALLDESK_LLM=stub`` — deterministic canned draft, for tests
    and for showing the wiring without a key.
  * ``RECALLDESK_LLM=openai`` — OpenAI-compatible ``/chat/completions``
    endpoint (``RECALLDESK_LLM_BASE_URL``, default api.openai.com,
    ``RECALLDESK_LLM_MODEL``, ``RECALLDESK_LLM_API_KEY``). No key ->
    loud RuntimeError at construction; the key is never logged or
    written anywhere. No live provider call has been verified in this
    environment (no key exists) — the provider is tested against a
    local stub HTTP server in tests/test_loop3.py.
  * Grounding check: a draft that shares < 3 content words with the
    retrieved slices is discarded and the rule-based reply is used.
  * LLM tokens are tracked separately (``Ticket.llm_tokens_in/out``,
    ``metrics()["llm_tokens"]``) and are EXCLUDED from the benchmark
    headline — an LLM reply costs output tokens, which partly offsets
    the Track 08 saving (see LLM_DECISION.md for the arithmetic).

Stdlib only (urllib). No provider SDK, no key in any file.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from .meko_client import _content_words
from .tokens import estimate_tokens

# A draft must share at least this many content words with the retrieved
# slices, or it is treated as ungrounded and discarded.
GROUNDING_MIN_SHARED_WORDS = 3


class StubProvider:
    """Deterministic draft for tests: rephrases the first retrieved slice.

    Never used in production; exists so the layer's wiring, grounding
    check, fallback, and token accounting are testable with no key.
    """

    name = "stub"

    def draft(self, prompt: str, slices: str) -> tuple[str, int, int]:
        first = slices.split(". ")[0].strip() or slices.strip()
        text = f"Based on our shared memory: {first}."
        usage_in = estimate_tokens(prompt) + estimate_tokens(slices)
        return text, usage_in, estimate_tokens(text)


class OpenAICompatibleProvider:
    """Minimal OpenAI-compatible chat/completions client (stdlib urllib).

    No key is ever stored: it is read from ``RECALLDESK_LLM_API_KEY``
    at construction and held only in memory for the Authorization
    header of the single request.
    """

    name = "openai"

    def __init__(self, api_key: str | None = None, base_url: str | None = None,
                 model: str | None = None):
        self.api_key = api_key or os.environ.get("RECALLDESK_LLM_API_KEY", "")
        if not self.api_key:
            raise RuntimeError(
                "RECALLDESK_LLM=openai needs RECALLDESK_LLM_API_KEY "
                "(a provider key Park must supply; never commit it).")
        self.base_url = (base_url or os.environ.get(
            "RECALLDESK_LLM_BASE_URL", "https://api.openai.com/v1")).rstrip("/")
        self.model = model or os.environ.get("RECALLDESK_LLM_MODEL", "gpt-5-mini")

    def draft(self, prompt: str, slices: str) -> tuple[str, int, int]:
        body = json.dumps({
            "model": self.model,
            "messages": [
                {"role": "system", "content":
                 "You are a support agent. Answer ONLY from the retrieved "
                 "context below. If the context does not contain the answer, "
                 "reply exactly: ESCALATE. Do not invent steps, links, or "
                 "error codes."},
                {"role": "user", "content":
                 f"Retrieved context:\n{slices}\n\nCustomer ticket:\n{prompt}"},
            ],
            "temperature": 0,
        }).encode()
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions", data=body,
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {self.api_key}"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                payload = json.load(resp)
        except urllib.error.HTTPError as e:
            raise RuntimeError(
                f"LLM provider HTTP {e.code}: {e.read()[:200]!r}") from e
        text = ((payload.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        usage = payload.get("usage") or {}
        return (text.strip(), int(usage.get("prompt_tokens") or 0),
                int(usage.get("completion_tokens") or 0))


class LLMLayer:
    """The opt-in layer: provider + grounding gate + token accounting."""

    def __init__(self, provider=None):
        self.provider = provider
        self.enabled = provider is not None

    @property
    def provider_name(self) -> str:
        return getattr(self.provider, "name", "none") if self.provider else "none"

    def draft_reply(self, ticket_text: str, slices: str) -> dict | None:
        """Return a grounded draft dict, or None (caller falls back).

        None means: layer off, provider error, empty draft, an
        explicit ESCALATE, or < 3 shared content words with the
        retrieved slices (ungrounded — the hallucination guard).
        """
        if not self.enabled or not slices.strip():
            return None
        try:
            text, usage_in, usage_out = self.provider.draft(ticket_text, slices)
        except Exception:
            return None
        text = (text or "").strip()
        if not text or text.upper().startswith("ESCALATE"):
            return None
        shared = _content_words(text) & _content_words(slices)
        if len(shared) < GROUNDING_MIN_SHARED_WORDS:
            return None
        return {"text": text, "tokens_in": usage_in, "tokens_out": usage_out,
                "grounded_words": sorted(shared)}


def llm_layer_from_env() -> LLMLayer:
    """Build the layer from RECALLDESK_LLM (off | stub | openai).

    Unknown values fail loudly — a typo must not silently disable or
    enable the layer.
    """
    mode = (os.environ.get("RECALLDESK_LLM", "off") or "off").lower()
    if mode in ("off", "none", ""):
        return LLMLayer(None)
    if mode == "stub":
        return LLMLayer(StubProvider())
    if mode == "openai":
        return LLMLayer(OpenAICompatibleProvider())
    raise ValueError(f"Unknown RECALLDESK_LLM={mode!r} (off|stub|openai)")
