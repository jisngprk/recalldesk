"""Token estimation for RecallDesk measurements.

Primary estimator is the one Phase 1 used (~4 chars = 1 token) so v0.2
numbers stay comparable with the v0.1 report. A second, word-based
estimator (1 word ~= 1.33 tokens) is provided as a cross-check in the
benchmark: if both estimators agree on the direction and rough size of
the saving, the headline is not an artefact of one counting rule.

Neither is a billed LLM usage figure. Real Meko Cloud runs should
replace `tokens_in` with the model's actual usage (see
MekoCloudClient.track_token_usage / docs/ARCHITECTURE.md).
"""
from __future__ import annotations

import re

_WORD_RE = re.compile(r"\S+")


def estimate_tokens(text: str) -> int:
    """Primary estimator: ~4 chars per token (Phase 1 definition)."""
    return max(1, len(text) // 4)


def estimate_tokens_words(text: str) -> int:
    """Cross-check estimator: ~1.33 tokens per whitespace-separated word."""
    words = len(_WORD_RE.findall(text or ""))
    return max(1, round(words * 1.33))


# Backwards-compatible alias (agents.py imports _tokens from meko_client).
def _tokens(text: str) -> int:
    return estimate_tokens(text)
