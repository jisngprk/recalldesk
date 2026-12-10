"""Tests for the judged behaviour: search-before-solving, promotion,
traceability, and token saving. Run: python3 tests/test_recall.py"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.agents import RecallDesk, Ticket
from app.knowledge import TICKETS
from app.meko_client import LocalDatapack

T = {t[0]: t for t in TICKETS}


def fresh():
    path = os.path.join(tempfile.mkdtemp(), "test.db")
    return RecallDesk(LocalDatapack(path))


def test_second_ticket_reuses_first_fix():
    desk = fresh()
    desk.handle(Ticket(*T["T-101"]))
    second = desk.handle(Ticket(*T["T-102"]))
    assert second.reused_memory_id, "T-102 should reuse T-101's promoted fix"
    assert second.status == "resolved"
    assert "T-101" in second.resolution or "earlier ticket" in second.resolution


def test_promotion_only_for_verified_fixes():
    desk = fresh()
    desk.handle(Ticket(*T["T-101"]))
    shared = desk.dp.list_memories(shared_only=True)
    assert len(shared) >= 1
    assert all(m["confidence"] >= 0.9 for m in shared)


def test_trace_records_every_step():
    desk = fresh()
    desk.handle(Ticket(*T["T-101"]))
    traces = desk.dp.list_traces("T-101")
    agents = {t["agent"] for t in traces}
    assert {"triage", "resolver", "auditor"} <= agents, traces


def test_meko_uses_fewer_tokens_than_baseline():
    desk = fresh()
    desk.handle(Ticket(*T["T-101"]))
    desk.handle(Ticket(*T["T-102"]))
    m = desk.metrics()
    assert m["tokens_meko"] < m["tokens_baseline"], m
    assert m["token_reduction_pct"] > 0, m


def test_unrelated_ticket_does_not_reuse_login_fix():
    desk = fresh()
    desk.handle(Ticket(*T["T-101"]))
    billing = desk.handle(Ticket(*T["T-104"]))
    assert billing.reused_memory_id is None, "billing must not reuse a login fix"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("All tests passed.")
