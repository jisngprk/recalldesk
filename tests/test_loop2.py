"""Loop 2 tests (v0.3): rigorous token measurement + retrieval robustness.

Run with either interpreter:
  python3 tests/test_loop2.py            # stdlib only: BPE tests skip gracefully
  /tmp/tokvenv/bin/python tests/test_loop2.py   # with tiktoken: BPE tests run
"""
from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.agents import RecallDesk, Ticket
from app.benchmark import run as bench_run
from app.knowledge import RUNBOOK, TICKETS
from app.meko_client import LocalDatapack, get_datapack
from app.tokens import (
    bpe_available, estimate_tokens, estimate_tokens_bpe,
    estimate_tokens_range, estimate_tokens_words, reduction_range,
)


def fresh():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    os.remove(path)
    return RecallDesk(get_datapack("local", db_path=path))


# --- BPE estimator ---------------------------------------------------------

def test_bpe_counts_real_tokens_when_available():
    if not bpe_available():
        print("  (skip: tiktoken not installed in this interpreter)")
        return
    text = " ".join(b for _, b in RUNBOOK)
    bpe = estimate_tokens_bpe(text)
    char = estimate_tokens(text)
    word = estimate_tokens_words(text)
    assert bpe and bpe > 0, bpe
    # Real BPE on English prose lands near the char rule (~4 chars/token)
    # and the word rule — if it diverged wildly, one of them would be lying.
    for other in (char, word):
        assert abs(bpe - other) / other < 0.25, (bpe, char, word)


def test_bpe_falls_back_to_none_without_tiktoken():
    import app.tokens as tok
    saved_enc, saved_tried = tok._ENCODER, tok._ENCODER_TRIED
    try:
        tok._ENCODER, tok._ENCODER_TRIED = None, True  # simulate "not installed"
        assert tok.bpe_available() is False
        assert tok.estimate_tokens_bpe("hello world") is None
        r = tok.estimate_tokens_range("hello world, this is a test")
        assert r["bpe"] is None and r["min"] == min(r["char"], r["word"])
    finally:
        tok._ENCODER, tok._ENCODER_TRIED = saved_enc, saved_tried


def test_estimate_range_bounds_all_estimators():
    text = ("If a user is stuck in a 2FA loop after entering a correct code: "
            "confirm the device clock is synced (TOTP drifts with clock skew).")
    r = estimate_tokens_range(text)
    counted = [v for v in (r["char"], r["word"], r["bpe"]) if v is not None]
    assert r["min"] == min(counted) and r["max"] == max(counted)
    assert 0 <= r["spread_pct"] < 50, r  # estimators must roughly agree


def test_reduction_range_bounds_estimators():
    rr = reduction_range(
        {"char": 7341, "word": 7100, "bpe": 7200},
        {"char": 3009, "word": 3200, "bpe": 3270})
    assert rr["char"] > 0 and rr["word"] > 0 and rr["bpe"] > 0
    assert rr["min"] == min(rr["char"], rr["word"], rr["bpe"])
    assert rr["max"] == max(rr["char"], rr["word"], rr["bpe"])
    # No BPE available: range still works on char+word.
    rr2 = reduction_range({"char": 100, "word": 90, "bpe": None},
                          {"char": 40, "word": 40, "bpe": None})
    assert rr2["bpe"] is None and rr2["min"] is not None


# --- metrics carry all three estimators ------------------------------------

def test_metrics_include_bpe_and_word_reductions():
    desk = fresh()
    desk.handle(Ticket(*TICKETS[0]))
    desk.handle(Ticket(*TICKETS[1]))
    m = desk.metrics()
    assert m["token_reduction_words_pct"] > 0, m
    if bpe_available():
        assert m["token_reduction_bpe_pct"] is not None, m
        assert m["token_reduction_bpe_pct"] > 0, m
        assert m["tokens_baseline_bpe"] > m["tokens_meko_bpe"], m
    else:
        assert m["token_reduction_bpe_pct"] is None, m


# --- retrieval: stopwords must not match ------------------------------------

def test_stopwords_do_not_match_memories():
    desk = fresh()
    desk.handle(Ticket(*TICKETS[0]))   # promote T-101 fix
    desk.handle(Ticket(*TICKETS[3]))   # promote T-104 (invoice) fix
    # "the / and / for" alone must not retrieve anything.
    assert desk.dp.memory_search("the and for with from") == []
    # The dark-mode request shares only stopwords with every memory.
    assert desk.dp.memory_search(
        "Feature request dark mode dashboard please add theme option "
        "eyes hurt night toggle anywhere") == []


def test_whole_word_matching_no_substring_false_positives():
    dp = LocalDatapack(os.path.join(tempfile.mkdtemp(), "w.db"))
    dp.memory_add("Invoice charge looks wrong — check the invoice by ID.",
                  agent="auditor", kind="fix", source_ticket="T-104")
    dp.memory_promote(dp.list_memories()[0]["id"])
    # "mode" must not match "model"-style substrings; "charge" is a real word.
    assert dp.memory_search("dark mode dashboard") == []
    assert len(dp.memory_search("invoice charge wrong")) == 1


# --- benchmark Phase C -------------------------------------------------------

def test_benchmark_phase_c_paraphrases_reuse_and_out_of_scope_escalates():
    result = bench_run()
    rows = {r["id"]: r for r in result["rows"]}
    for tid in ("T-301", "T-302", "T-303", "T-304"):
        assert rows[tid]["status"] == "resolved", (tid, rows[tid])
        assert rows[tid]["reused"], f"{tid} should reuse a seeded memory"
    assert rows["T-305"]["status"] == "escalated", rows["T-305"]
    assert not rows["T-305"]["reused"], "out-of-scope ticket must not reuse memory"
    assert result["shared_memories"] == 4, "Phase C must not add duplicate memories"
    # All three estimators agree on the direction and rough size.
    rr = result["reduction_range_total_ab_pct"]
    assert rr["min"] is not None and rr["min"] > 40, rr
    assert rr["max"] - rr["min"] < 10, f"estimator spread too wide: {rr}"
    if result["bpe_available"]:
        assert result["total_ab_metrics"]["token_reduction_bpe_pct"] > 40


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("All Loop 2 tests passed.")
