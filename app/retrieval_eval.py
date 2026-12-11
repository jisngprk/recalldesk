"""RecallDesk retrieval evaluation (v0.4, Loop 3) — labelled precision.

Loop 2 proved reuse survives rewording but never measured *precision*:
the local stand-in is keyword overlap, and the pre-fix probe showed
4/4 adversarial near-miss tickets false-reusing a shared memory
(their words matched a fix *body*, not the issue). This module turns
that probe into a repeatable labelled set.

Method: build a FRESH datapack, handle the benchmark flow (seeded
T-101..T-105 + 10 repeats) so the 4 shared memories exist, then probe
each case retrieval-only (triage, no handling/promotion — probing must
not mutate the datapack). Each case carries the expected relevant
memory (by source_ticket) or None, and the expected runbook title or
None. Reported: memory precision@2 (micro), recall@2 (over cases that
have a relevant memory), false-reuse rate (no-relevant cases that
returned any memory), and KB precision@2 as a secondary metric.

Usage: python3 -m app.retrieval_eval [--db PATH] [--json PATH]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.agents import RecallDesk, Ticket
from app.benchmark import REPEATS
from app.knowledge import TICKETS
from app.meko_client import get_datapack

# (ticket row, expected source_ticket or None, expected runbook title or None)
CASES: list[tuple[tuple, str | None, str | None]] = [
    (("P-102", "ben2@example.com", "2FA loop again, different account",
      "Same as my colleague — authenticator code accepted then back to login. "
      "Tried twice, code is definitely right.", "login"),
     "T-101", "2FA login loop"),
    ((("P-201", "user1b@example.com",
       "2FA code keeps failing after login",
       "Authenticator code is correct but it loops back to the login screen again.",
       "login")),
     "T-101", "2FA login loop"),
    ((("P-301", "fay@example.com",
       "Login keeps looping after I enter my authenticator code",
       "I type the correct code from the authenticator app and the page sends "
       "me back to the login screen. Tried three times now.", "login")),
     "T-101", "2FA login loop"),
    ((("P-302", "gus@example.com",
       "No password reset mail arrived",
       "I asked for a reset link twice and nothing came, not even in spam. "
       "I need to get in today.", "login")),
     "T-103", "Password reset email missing"),
    ((("P-303", "hal@example.com",
       "SSO redirect breaks since IdP switch",
       "After IT moved us to a new identity provider, single sign-on redirects "
       "and then fails. Normal password login still works.", "login")),
     "T-105", "SSO / SAML failure"),
    ((("P-304", "ivy@example.com",
       "Why was I charged twice for Pro?",
       "My invoice shows the Pro plan billed two times this month. "
       "Did the plan change mid-cycle?", "billing")),
     "T-104", "Invoice charge looks wrong"),
    ((("P-305", "jay@example.com",
       "Feature request: dark mode for the dashboard",
       "Please add a dark theme option to the dashboard. My eyes hurt at night "
       "and there is no toggle anywhere.", "general")),
     None, None),
    # Adversarial near-misses: share fix-body words with a stored memory
    # but ask something else. Pre-fix, all four false-reused.
    ((("R-401", "r401@example.com",
       "How do I export my authenticator backup codes?",
       "My authenticator app stores the backup code list in one place. I want "
       "to export the backup code list to my password manager before I switch "
       "phones. Nothing is broken, I just need the export steps.", "general")),
     None, None),
    ((("R-402", "r402@example.com",
       "Browser warns the site certificate expired",
       "When I open the dashboard Chrome says the certificate expired and "
       "mentions a clock skew warning. I am not trying to log in with SSO, "
       "I just want to know if the site is safe.", "general")),
     None, None),
    ((("R-403", "r403@example.com",
       "Do I need finance approval to upgrade mid-cycle?",
       "Our team wants to upgrade the plan mid-cycle and finance approval is "
       "required first. Can support confirm the process? This is not about "
       "a charge on an invoice.", "billing")),
     None, None),
    ((("R-404", "r404@example.com",
       "Resend the invite email to a new hire",
       "The admin panel link expired before the new hire opened it. Please "
       "resend the invite email from the admin panel. This is an invitation, "
       "not a password reset.", "general")),
     None, None),
]


def run(db_path: str | None = None):
    path = db_path or os.path.join(tempfile.mkdtemp(), "retrieval.db")
    if db_path and os.path.exists(db_path):
        os.remove(db_path)
    desk = RecallDesk(get_datapack("local", db_path=path))
    for row in list(TICKETS) + REPEATS:
        desk.handle(Ticket(*row))
    assert len(desk.dp.list_memories(shared_only=True)) == 4, \
        "expected 4 shared memories after seeding (A+B)"

    rows = []
    for row, expected_mem, expected_kb in CASES:
        t = Ticket(*row)
        tri = desk.triage(t)
        mems = tri["memories"][:2]
        kb = tri["knowledge"][:2]
        got_mem = [m.get("source_ticket") for m in mems]
        got_kb = [k.get("title") for k in kb]
        rows.append({
            "id": t.id, "expected_memory": expected_mem, "got_memories": got_mem,
            "memory_hit": expected_mem in got_mem if expected_mem else None,
            "expected_kb": expected_kb, "got_kb": got_kb,
            "kb_hit": expected_kb in got_kb if expected_kb else None,
            "false_reuse": bool(mems) if expected_mem is None else False,
        })

    relevant = [r for r in rows if r["expected_memory"]]
    no_relevant = [r for r in rows if not r["expected_memory"]]
    retrieved = sum(len(r["got_memories"]) for r in rows)
    relevant_retrieved = sum(
        1 for r in rows if r["expected_memory"] and r["expected_memory"] in r["got_memories"])
    kb_retrieved = sum(len(r["got_kb"]) for r in rows)
    kb_relevant = sum(
        1 for r in rows if r["expected_kb"] and r["expected_kb"] in r["got_kb"])
    return {
        "cases": len(rows),
        "rows": rows,
        "memory_precision_at_2": round(relevant_retrieved / retrieved, 3) if retrieved else 1.0,
        "memory_recall_at_2": round(
            sum(1 for r in relevant if r["memory_hit"]) / len(relevant), 3) if relevant else 1.0,
        "false_reuse_rate": round(
            sum(1 for r in no_relevant if r["false_reuse"]) / len(no_relevant), 3)
        if no_relevant else 0.0,
        "kb_precision_at_2": round(kb_relevant / kb_retrieved, 3) if kb_retrieved else 1.0,
        "kb_recall_at_2": round(kb_relevant / sum(bool(r["expected_kb"]) for r in rows), 3),
        "shared_memories": len(desk.dp.list_memories(shared_only=True)),
        "notes": ("Probes are retrieval-only (triage, no handle/promote) on a "
                  "fresh datapack seeded by benchmark phases A+B. Memory "
                  "precision@2 is micro (relevant retrieved / retrieved). "
                  "KB precision@2 is secondary: explicit topic exclusions "
                  "now veto title matches; P-303 still retrieves an extra "
                  "2FA runbook. Local keyword retrieval only; Meko's hybrid "
                  "search will score differently in cloud mode."),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=None)
    ap.add_argument("--json", default=None)
    args = ap.parse_args()
    result = run(db_path=args.db)
    print(f"cases: {result['cases']}  shared memories: {result['shared_memories']}")
    print(f"memory precision@2: {result['memory_precision_at_2']}")
    print(f"memory recall@2:    {result['memory_recall_at_2']}")
    print(f"false-reuse rate:   {result['false_reuse_rate']}")
    print(f"KB precision@2:     {result['kb_precision_at_2']} (secondary)")
    print(f"KB recall@2:        {result['kb_recall_at_2']}")
    for r in result["rows"]:
        print(f"  {r['id']:<6} expected={str(r['expected_memory']):<6} "
              f"got={r['got_memories']} kb={r['got_kb']}")
    out = args.json or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                    "docs", "retrieval-v0.4.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
