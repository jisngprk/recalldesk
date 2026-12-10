"""Token estimation for RecallDesk measurements (v0.3, Loop 2).

Three estimators, reported together so the headline saving is a *range*,
not a single counting rule:

* char  — primary, ~4 chars = 1 token (Phase 1 definition; keeps v0.1/v0.2
  numbers comparable). Always available, stdlib-only.
* word  — cross-check, ~1.33 tokens per whitespace word. Always available.
* bpe   — rigorous, real cl100k_base BPE tokenization (OpenAI's tokenizer
  family, the one most LLM APIs bill against). Needs the optional
  `tiktoken` package (`pip install tiktoken`); when it is absent the
  estimator returns None and every caller degrades to char+word with the
  gap labelled, never silently. The project stays stdlib-only at runtime.

None of these is billed LLM usage. Real Meko Cloud runs should replace
`tokens_in` with the model's actual usage (see
MekoCloudClient.track_token_usage / docs/ARCHITECTURE.md).
"""
from __future__ import annotations

import re

_WORD_RE = re.compile(r"\S+")

_ENCODER = None          # cached tiktoken encoder, or False if unavailable
_ENCODER_TRIED = False


def estimate_tokens(text: str) -> int:
    """Primary estimator: ~4 chars per token (Phase 1 definition)."""
    return max(1, len(text) // 4)


def estimate_tokens_words(text: str) -> int:
    """Cross-check estimator: ~1.33 tokens per whitespace-separated word."""
    words = len(_WORD_RE.findall(text or ""))
    return max(1, round(words * 1.33))


def bpe_available() -> bool:
    """True when a real BPE tokenizer (tiktoken) can be loaded."""
    return _get_encoder() is not None


def _get_encoder():
    """Lazily load the cl100k_base encoder; cache the miss as well.

    tiktoken downloads the BPE vocab once (cached under ~/.cache or
    TIKTOKEN_CACHE_DIR) and works offline afterwards. Any failure
    (not installed, no network on first run) -> None, never raises.
    """
    global _ENCODER, _ENCODER_TRIED
    if _ENCODER_TRIED:
        return _ENCODER
    _ENCODER_TRIED = True
    try:
        import tiktoken
        _ENCODER = tiktoken.get_encoding("cl100k_base")
    except Exception:
        _ENCODER = None
    return _ENCODER


def estimate_tokens_bpe(text: str) -> int | None:
    """Real BPE token count (cl100k_base), or None if tiktoken is missing."""
    enc = _get_encoder()
    if enc is None:
        return None
    return max(1, len(enc.encode(text or "")))


def estimate_tokens_range(text: str) -> dict:
    """All estimators for one text, plus the uncertainty interval.

    Returns {"char": int, "word": int, "bpe": int|None,
             "min": int, "max": int, "spread_pct": float}.
    spread_pct = (max-min)/min * 100 — how much the answer depends on
    which counting rule you pick. A small spread means the figure is
    robust to the estimator; the benchmark reports it per phase.
    """
    vals = {"char": estimate_tokens(text), "word": estimate_tokens_words(text)}
    bpe = estimate_tokens_bpe(text)
    vals["bpe"] = bpe
    counted = [v for v in vals.values() if v is not None]
    lo, hi = min(counted), max(counted)
    vals["min"] = lo
    vals["max"] = hi
    vals["spread_pct"] = round(100 * (hi - lo) / lo, 1) if lo else 0.0
    return vals


def reduction_range(baseline: dict, meko: dict) -> dict:
    """Reduction % per estimator + the interval across estimators.

    baseline/meko are {"char": int, "word": int, "bpe": int|None} totals.
    Returns {"char": float|None, "word": float|None, "bpe": float|None,
             "min": float|None, "max": float|None} where min/max bound
    the saving whichever estimator you trust.
    """
    out: dict = {}
    for key in ("char", "word", "bpe"):
        b, m = baseline.get(key), meko.get(key)
        out[key] = round(100 * (b - m) / b, 1) if b and m is not None else None
    reds = [v for v in (out["char"], out["word"], out["bpe"]) if v is not None]
    out["min"] = min(reds) if reds else None
    out["max"] = max(reds) if reds else None
    return out


# Backwards-compatible alias (agents.py imports _tokens from meko_client).
def _tokens(text: str) -> int:
    return estimate_tokens(text)
