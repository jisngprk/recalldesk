"""CLI demo: T-101 (learn) then T-102 (reuse). Prints the judged story.

Run on a FRESH datapack for the canonical numbers
(577 -> 322 tokens, -44.2%): `python3 -m app.demo --fresh`.
Re-running on a dirty DB changes the numbers (the baseline grows as
shared memory accumulates) — the demo warns you when that is the case.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.agents import RecallDesk, Ticket
from app.knowledge import TICKETS
from app.meko_client import get_datapack


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fresh", action="store_true",
                    help="delete the local DB first (local mode only)")
    ap.add_argument("--db", default=None)
    args = ap.parse_args()
    mode = os.environ.get("MEKO_MODE", "local")
    db = args.db or os.environ.get("RECALLDESK_DB", "data/recalldesk.db")
    if args.fresh:
        if mode != "local":
            print("--fresh is local-mode only; in cloud mode clear the datapack in the portal.")
            sys.exit(2)
        for suffix in ("", "-wal", "-shm"):
            try:
                os.remove(db + suffix)
            except FileNotFoundError:
                pass
    dp = get_datapack(mode, db_path=db)
    desk = RecallDesk(dp)
    shared_before = dp.list_memories(shared_only=True) if hasattr(dp, "list_memories") else []
    if shared_before:
        print(f"WARNING: datapack already holds {len(shared_before)} shared "
              f"memories — numbers will differ from the canonical fresh run. "
              f"Use --fresh (or POST /api/reset) for the demo story.")
    by_id = {t[0]: t for t in TICKETS}
    for tid in ["T-101", "T-102"]:
        t = by_id[tid]
        ticket = desk.handle(Ticket(*t))
        print(f"\n== {ticket.id}: {ticket.subject} ==")
        print(f"   status={ticket.status}  reused_memory={ticket.reused_memory_id}")
        print(f"   tokens baseline={ticket.tokens_baseline}  meko={ticket.tokens_meko}")
        print(f"   resolution: {ticket.resolution[:220]}")
    print("\n== Metrics ==")
    print(desk.metrics())
    print("\n== Shared memories in datapack ==")
    for m in dp.list_memories(shared_only=True):
        print(f" - [{m['id']}] {m['content'][:160]} (from {m['source_ticket']})")
    print("\n== Traces ==")
    for tr in dp.list_traces():
        print(f" - {tr['ticket_id']} {tr['agent']}: {tr['action']} — {tr['detail']}")


if __name__ == "__main__":
    main()
