"""RecallDesk benchmark (v0.3, Loop 2) — reproducible token measurement.

Runs on a FRESH datapack every time: the baseline grows as shared
memories accumulate, so reusing a dirty DB changes the numbers (that is
exactly how the v0.1 44.2% was re-verified: fresh DB reproduces it;
the project's data/recalldesk.db after repeated demo runs measures
lower, because both baseline and Meko slices then include old memories).

Phases:
  A. Seeded tickets T-101..T-105 (one of each story).
  B. 10 repeat login-loop tickets (T-201..T-210, new users, same symptom)
     — the scaling case: baseline keeps growing, Meko reuse stays flat.
  C. (Loop 2) 5 diversity tickets (T-301..T-305): paraphrases of the
     seeded stories in different words — reuse must survive rewording —
     plus one out-of-scope request (dark-mode feature ask) that must
     escalate and must NOT reuse any memory. C runs on the same fresh
     datapack after A+B, so its reuse proves the memories generalize.

Measurement (Loop 2): every ticket is counted three ways — char
(~4 chars/token, Phase 1 definition, headline-compatible), word
(~1.33 tokens/word, per ticket now, not the old final-state proxy),
and real BPE (cl100k_base via optional tiktoken). The report gives the
reduction % per estimator plus the min–max interval across them, so
the headline is a range, not one counting rule. BPE needs
`pip install tiktoken`; without it the BPE column is null and the
range covers char+word only (labelled, never silently substituted).

Usage: python3 -m app.benchmark [--db PATH] [--json PATH]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.agents import RecallDesk, Ticket
from app.knowledge import TICKETS
from app.meko_client import LocalDatapack, get_datapack
from app.tokens import bpe_available, estimate_tokens, estimate_tokens_words, reduction_range

REPEATS = [
    (f"T-2{i:02d}", f"user{i}@example.com",
     "2FA code keeps failing after login",
     "Authenticator code is correct but it loops back to the login screen again.",
     "login")
    for i in range(1, 11)
]

# Loop 2, Phase C — diversity: paraphrases + one out-of-scope ticket.
# Expected: C-301..C-304 resolve by reusing the seeded memories despite
# different wording; C-305 escalates with no reuse.
PHASE_C = [
    ("T-301", "fay@example.com",
     "Login keeps looping after I enter my authenticator code",
     "I type the correct code from the authenticator app and the page sends "
     "me back to the login screen. Tried three times now.", "login"),
    ("T-302", "gus@example.com",
     "No password reset mail arrived",
     "I asked for a reset link twice and nothing came, not even in spam. "
     "I need to get in today.", "login"),
    ("T-303", "hal@example.com",
     "SSO redirect breaks since IdP switch",
     "After IT moved us to a new identity provider, single sign-on redirects "
     "and then fails. Normal password login still works.", "login"),
    ("T-304", "ivy@example.com",
     "Why was I charged twice for Pro?",
     "My invoice shows the Pro plan billed two times this month. "
     "Did the plan change mid-cycle?", "billing"),
    ("T-305", "jay@example.com",
     "Feature request: dark mode for the dashboard",
     "Please add a dark theme option to the dashboard. My eyes hurt at night "
     "and there is no toggle anywhere.", "general"),
]


def _phase_range(metrics: dict) -> dict:
    """Reduction % per estimator + interval, from one metrics() snapshot."""
    baseline = {"char": metrics["tokens_baseline"],
                "word": metrics["tokens_baseline_words"],
                "bpe": metrics["tokens_baseline_bpe"]}
    meko = {"char": metrics["tokens_meko"],
            "word": metrics["tokens_meko_words"],
            "bpe": metrics["tokens_meko_bpe"]}
    return reduction_range(baseline, meko)


def _diff(after: dict, before: dict) -> dict:
    """Per-phase metrics from two cumulative metrics() snapshots."""
    keys = ("tickets", "resolved", "reused_memory", "tokens_baseline",
            "tokens_meko", "tokens_saved", "tokens_baseline_words",
            "tokens_meko_words", "tokens_baseline_bpe", "tokens_meko_bpe",
            "tokens_saved_bpe")
    out = {k: (after.get(k) or 0) - (before.get(k) or 0) for k in keys}
    out["reuse_rate_pct"] = round(100 * out["reused_memory"] / out["tickets"], 1) if out["tickets"] else 0.0
    out["token_reduction_pct"] = round(100 * out["tokens_saved"] / out["tokens_baseline"], 1) if out["tokens_baseline"] else 0.0
    out["token_reduction_words_pct"] = round(
        100 * max(0, out["tokens_baseline_words"] - out["tokens_meko_words"])
        / out["tokens_baseline_words"], 1) if out["tokens_baseline_words"] else 0.0
    out["token_reduction_bpe_pct"] = round(
        100 * max(0, (out["tokens_baseline_bpe"] or 0) - (out["tokens_meko_bpe"] or 0))
        / out["tokens_baseline_bpe"], 1) if out["tokens_baseline_bpe"] else None
    out["reduction_range_pct"] = _phase_range({
        "tokens_baseline": out["tokens_baseline"], "tokens_meko": out["tokens_meko"],
        "tokens_baseline_words": out["tokens_baseline_words"],
        "tokens_meko_words": out["tokens_meko_words"],
        "tokens_baseline_bpe": out["tokens_baseline_bpe"],
        "tokens_meko_bpe": out["tokens_meko_bpe"]})
    return out


def run(db_path: str | None = None, mode: str = "local", force: bool = False):
    path = db_path or os.path.join(tempfile.mkdtemp(), "bench.db")
    if mode == "local" and db_path and os.path.exists(db_path):
        # Guard: --db pointing at the project's live DB would wipe it.
        # Only a path under the temp dir may be auto-deleted; anything
        # else needs --force.
        under_tmp = os.path.abspath(db_path).startswith(tempfile.gettempdir())
        if not under_tmp and not force:
            raise SystemExit(
                f"Refusing to delete existing --db {db_path!r} (not under "
                f"{tempfile.gettempdir()}). Use --force if you really mean it, "
                f"or omit --db for the default temp DB.")
        os.remove(db_path)
    dp = get_datapack(mode, db_path=path) if mode == "local" else get_datapack(mode)
    desk = RecallDesk(dp)
    rows = []

    def _handle(row, phase):
        t = desk.handle(Ticket(*row))
        rows.append({"id": t.id, "status": t.status, "reused": t.reused_memory_id,
                     "baseline": t.tokens_baseline, "meko": t.tokens_meko,
                     "baseline_bpe": t.tokens_baseline_bpe, "meko_bpe": t.tokens_meko_bpe,
                     "baseline_words": t.tokens_baseline_words,
                     "meko_words": t.tokens_meko_words, "phase": phase})
        return t

    zero = desk.metrics()
    for row in TICKETS:
        _handle(row, "A seeded")
    after_a = desk.metrics()
    phase_a = _diff(after_a, zero)
    for row in REPEATS:
        _handle(row, "B repeat")
    phase_b = _diff(desk.metrics(), after_a)
    total_ab = _diff(desk.metrics(), zero)
    before_c = desk.metrics()
    for row in PHASE_C:
        _handle(row, "C diversity")
    phase_c = _diff(desk.metrics(), before_c)
    total = desk.metrics()
    return {"mode": mode, "datapack_id": dp.datapack_id, "rows": rows,
            "bpe_available": bpe_available(),
            "estimators": {
                "char": "primary, ~4 chars/token (Phase 1 definition)",
                "word": "cross-check, ~1.33 tokens/word, per ticket",
                "bpe": ("rigorous, real cl100k_base BPE via tiktoken "
                        "(optional; null when not installed)")},
            "phase_a_metrics": phase_a, "phase_b_metrics": phase_b,
            "total_ab_metrics": total_ab, "phase_c_metrics": phase_c,
            "total_metrics": total,
            "reduction_range_total_ab_pct": total_ab["reduction_range_pct"],
            "shared_memories": len(dp.list_memories(shared_only=True)),
            "notes": ("Baseline = whole runbook + ALL shared memories stuffed "
                      "per ticket (grows over time); Meko = top 2 memories + "
                      "2 KB slices only. Phase C paraphrases must reuse the "
                      "seeded memories; T-305 (dark-mode feature request) must "
                      "escalate with no reuse. Per-ticket variance is large "
                      "(T-104 sends only 43 tokens — one matching slice — vs "
                      "T-102's 207); report totals, not single tickets. "
                      "All figures are estimates, not billed LLM usage; "
                      "cloud re-measurement with real usage is still pending "
                      "on Park's Meko key.")}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--force", action="store_true",
                    help="allow deleting an existing --db outside the temp dir")
    ap.add_argument("--mode", default=os.environ.get("MEKO_MODE", "local"))
    args = ap.parse_args()
    result = run(db_path=args.db, mode=args.mode, force=args.force)
    print(f"Mode: {result['mode']}  datapack: {result['datapack_id']}  "
          f"BPE available: {result['bpe_available']}")
    print(f"{'ticket':<7} {'phase':<11} {'status':<9} {'reused':<9} {'baseline':>8} {'meko':>6} {'bpe':>10}")
    for r in result["rows"]:
        bpe = f"{r['baseline_bpe']}->{r['meko_bpe']}" if r["baseline_bpe"] is not None else "n/a"
        print(f"{r['id']:<7} {r['phase']:<11} {r['status']:<9} {str(bool(r['reused'])):<9} {r['baseline']:>8} {r['meko']:>6} {bpe:>10}")
    for label, m in (("Phase A (T-101..T-105)", result["phase_a_metrics"]),
                     ("Phase B (10 repeats)", result["phase_b_metrics"]),
                     ("Total A+B", result["total_ab_metrics"]),
                     ("Phase C (diversity)", result["phase_c_metrics"])):
        rr = m["reduction_range_pct"]
        print(f"\n{label}: {m['tickets']} tickets, {m['resolved']} resolved, "
              f"{m['reused_memory']} reused, char {m['tokens_baseline']} -> {m['tokens_meko']} "
              f"(-{m['token_reduction_pct']}%), word -{m['token_reduction_words_pct']}%, "
              f"BPE -{m['token_reduction_bpe_pct']}%, "
              f"range -{rr['min']}%..-{rr['max']}%")
    print(f"\nShared memories in datapack: {result['shared_memories']} (no duplicates)")
    out = args.json or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                    "docs", "benchmark-v0.3.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
