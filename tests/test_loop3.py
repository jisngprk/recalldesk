"""Loop 3 tests (v0.4): retrieval precision, mocked cloud end-to-end,
optional LLM reply layer.

Run: python3 tests/test_loop3.py  (TMPDIR must be usable; /tmp is full
on this VM, so run with TMPDIR=<writable dir>.)
"""
from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.agents import RecallDesk, Ticket
from app.benchmark import REPEATS, run as bench_run
from app.knowledge import RUNBOOK, TICKETS
from app.llm import LLMLayer, OpenAICompatibleProvider, StubProvider, llm_layer_from_env
from app.meko_client import LocalDatapack, MekoCloudClient, get_datapack
from app.retrieval_eval import CASES, run as retrieval_run


def fresh(llm=None):
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    os.remove(path)
    return RecallDesk(get_datapack("local", db_path=path), llm=llm)


def _seeded_desk(llm=None):
    desk = fresh(llm=llm)
    for row in list(TICKETS) + REPEATS:
        desk.handle(Ticket(*row))
    return desk


# --- retrieval precision ----------------------------------------------------

def test_retrieval_eval_numbers():
    r = retrieval_run()
    assert r["cases"] == 11, r
    assert r["memory_recall_at_2"] == 1.0, r
    # 6 of 7 retrieved memories relevant; the single miss is R-404
    # (a negation trap — see test below), not a ranking failure.
    assert r["memory_precision_at_2"] == 0.857, r
    assert r["false_reuse_rate"] == 0.2, r  # 1 of 5 no-relevant cases
    assert r["kb_precision_at_2"] == 0.857, r  # 6/7 after exclusion guard
    assert r["kb_recall_at_2"] == 1.0, r
    assert r["shared_memories"] == 4, r


def test_adversarial_near_misses_do_not_reuse_except_negation_trap():
    desk = _seeded_desk()
    bad = {}
    for row, expected_mem, _kb in CASES:
        t = Ticket(*row)
        if expected_mem is not None:
            continue
        tri = desk.triage(t)
        if tri["memories"]:
            bad[t.id] = [m.get("source_ticket") for m in tri["memories"]]
    # R-404 is the documented residual: its body says "not a password
    # reset", so the words 'password/reset/email' ARE present and the
    # keyword guard cannot see the negation. Keyword retrieval's known
    # limit — recorded in docs/retrieval-v0.4.json, not hidden.
    assert bad == {"R-404": ["T-103"]}, bad


def test_t105_promotes_sso_fix_not_2fa():
    desk = fresh()
    for row in TICKETS:
        desk.handle(Ticket(*row))
    mems = [m for m in desk.dp.list_memories(shared_only=True)
            if m.get("source_ticket") == "T-105"]
    assert len(mems) == 1, mems
    assert "SSO / SAML failure" in mems[0]["content"], mems[0]["content"]
    assert "2FA login loop" not in mems[0]["content"], mems[0]["content"]


def test_tf_scoring_breaks_kb_tie_for_t105():
    desk = fresh()
    desk.seed()
    hits = desk.dp.knowledgebase_search(
        "SSO login fails after IdP change After our IT team changed identity "
        "providers, SSO redirects and fails. Regular login still works.")
    assert hits and hits[0]["title"] == "SSO / SAML failure", hits


# --- mocked cloud end-to-end -------------------------------------------------

class FakeMCP:
    """In-memory MCP transport backed by a LocalDatapack.

    Lets the real MekoCloudClient + RecallDesk + benchmark run in
    'cloud' mode with no key and no network, so the only unverified
    piece left is the real endpoint + a real key.
    """

    def __init__(self):
        fd, path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        os.remove(path)
        self.local = LocalDatapack(path)

    def _mem(self, m):
        return {"id": m["id"], "text": m["content"], "agent_id": m["agent"],
                "promoted": bool(m["shared"]),
                "metadata": {"kind": m["kind"], "source_ticket": m["source_ticket"] or "",
                             "confidence": m["confidence"]}}

    def _kb(self, k):
        return {"document_id": k["id"], "title": k["title"], "text": k["body"]}

    def __call__(self, method, params):
        if method == "datapack_list":
            return {"datapacks": [{"id": "recalldesk"}]}
        if method == "datapack_search":
            return {"datapacks": [{"id": "recalldesk"}]}
        if method == "memory_add":
            md = params.get("metadata") or {}
            mid = self.local.memory_add(
                params["text"], agent=params.get("agent_id", ""),
                kind=md.get("kind", "fact"),
                source_ticket=md.get("source_ticket") or None,
                confidence=md.get("confidence", 0.5))
            return {"memory_id": mid}
        if method == "memory_promote":
            for mid in params.get("memory_ids", []):
                self.local.memory_promote(mid)
            return {}
        if method == "memory_search":
            rows = self.local.memory_search(params["query"], limit=params.get("limit", 5))
            return {"results": [self._mem(m) for m in rows]}
        if method == "memory_get_all":
            rows = self.local.list_memories(shared_only=bool(params.get("promoted")))
            return {"memories": [self._mem(m) for m in rows]}
        if method == "context_search":
            ctx = self.local.context_search(params["query"])
            return {"memory": [self._mem(m) for m in ctx["memories"]],
                    "knowledge_base": [self._kb(k) for k in ctx["knowledge"]]}
        if method == "knowledgebase_search":
            rows = self.local.knowledgebase_search(params["query"], limit=params.get("limit", 5))
            return {"results": [self._kb(k) for k in rows]}
        if method == "knowledgebase_upload_document":
            head = base64.b64decode(params.get("content_head_base64", "")).decode()
            lines = head.splitlines()
            title = lines[0].lstrip("# ").strip() if lines else params.get("filename", "")
            body = "\n".join(lines[2:]).strip() if len(lines) > 2 else ""
            self.local.knowledge_add(title, body)
            return {"document_key": title}
        if method == "conversation_create":
            return {"conversation_id": params.get("session_id")}
        if method == "conversation_add_message":
            return {}
        if method == "artifact_put":
            body = base64.b64decode(params.get("content_base64", "")).decode()
            return {"content_hash": self.local.artifact_put(params.get("filename", ""), body)}
        if method == "artifact_get":
            row = self.local.artifact_get(params.get("content_hash", ""))
            return {"content": row["body"], "filename": row["name"]} if row else {}
        if method == "track_token_usage":
            return {}
        raise AssertionError(f"unexpected MCP method {method!r}")


def test_cloud_mode_end_to_end_with_mocked_transport():
    saved_key = os.environ.get("MEKO_API_KEY")
    saved_dp = os.environ.get("MEKO_DATAPACK_ID")
    saved_tool = MekoCloudClient._tool
    fake = FakeMCP()
    try:
        os.environ["MEKO_API_KEY"] = "mko_tkn_fake"
        os.environ["MEKO_DATAPACK_ID"] = "recalldesk"
        MekoCloudClient._tool = fake
        client = MekoCloudClient()
        assert client.verify()["ok"] is True, client.verify()
        # Full agent flow over the mocked cloud client.
        desk = RecallDesk(client)
        t1 = desk.handle(Ticket(*TICKETS[0]))
        t2 = desk.handle(Ticket(*TICKETS[1]))
        assert t1.status == "resolved" and t2.status == "resolved"
        assert t2.reused_memory_id, "T-102 must reuse T-101 over mocked cloud"
        # Full benchmark over the mocked cloud client.
        result = bench_run(mode="cloud")
        rows = {r["id"]: r for r in result["rows"]}
        assert rows["T-305"]["status"] == "escalated", rows["T-305"]
        assert rows["T-301"]["reused"] and rows["T-304"]["reused"]
        assert result["shared_memories"] == 4, result
        assert result["total_ab_metrics"]["token_reduction_pct"] > 40, result
    finally:
        MekoCloudClient._tool = saved_tool
        if saved_key is None:
            os.environ.pop("MEKO_API_KEY", None)
        else:
            os.environ["MEKO_API_KEY"] = saved_key
        if saved_dp is None:
            os.environ.pop("MEKO_DATAPACK_ID", None)
        else:
            os.environ["MEKO_DATAPACK_ID"] = saved_dp


def test_cloud_without_key_still_fails_loudly():
    saved_key = os.environ.pop("MEKO_API_KEY", None)
    saved_dp = os.environ.pop("MEKO_DATAPACK_ID", None)
    try:
        try:
            get_datapack("cloud")
        except RuntimeError as e:
            assert "MEKO_API_KEY" in str(e), str(e)
        else:
            raise AssertionError("cloud mode without a key must raise")
    finally:
        if saved_key is not None:
            os.environ["MEKO_API_KEY"] = saved_key
        if saved_dp is not None:
            os.environ["MEKO_DATAPACK_ID"] = saved_dp


# --- optional LLM reply layer -------------------------------------------------

class _GarbageProvider:
    name = "garbage"

    def draft(self, prompt, slices):
        return "The weather is nice today, purple elephants dance.", 10, 12


def test_llm_off_by_default():
    assert "RECALLDESK_LLM" not in os.environ, "test env must not set RECALLDESK_LLM"
    desk = fresh()
    assert desk.llm.enabled is False
    desk.handle(Ticket(*TICKETS[0]))
    desk.handle(Ticket(*TICKETS[1]))
    m = desk.metrics()
    assert m["llm_drafted"] == 0 and m["llm_tokens"] == 0, m


def test_llm_stub_drafts_grounded_reply_and_promotes_at_0_7():
    desk = fresh(llm=LLMLayer(StubProvider()))
    out = desk.handle(Ticket(*TICKETS[0]))
    assert out.llm_used is True, out.resolution
    assert out.resolution.startswith("Based on our shared memory:"), out.resolution
    assert out.llm_tokens_in > 0 and out.llm_tokens_out > 0, out
    mems = [m for m in desk.dp.list_memories(shared_only=True)
            if m.get("source_ticket") == "T-101"]
    assert len(mems) == 1 and mems[0]["confidence"] == 0.7, mems
    m = desk.metrics()
    assert m["llm_drafted"] == 1 and m["llm_tokens"] > 0, m
    # LLM spend is tracked separately: the retrieval token figure is the
    # same as the rule-based path for the same tickets.
    off = fresh()
    off.handle(Ticket(*TICKETS[0]))
    assert desk.metrics()["tokens_meko"] == off.metrics()["tokens_meko"]


def test_llm_ungrounded_draft_falls_back_to_rule_based():
    desk = fresh(llm=LLMLayer(_GarbageProvider()))
    out = desk.handle(Ticket(*TICKETS[0]))
    assert out.llm_used is False
    assert out.resolution.startswith("From runbook '2FA login loop'"), out.resolution
    assert out.status == "resolved"


def test_llm_openai_without_key_raises():
    saved = os.environ.pop("RECALLDESK_LLM_API_KEY", None)
    os.environ["RECALLDESK_LLM"] = "openai"
    try:
        try:
            llm_layer_from_env()
        except RuntimeError as e:
            assert "RECALLDESK_LLM_API_KEY" in str(e), str(e)
        else:
            raise AssertionError("openai mode without a key must raise")
    finally:
        os.environ.pop("RECALLDESK_LLM", None)
        if saved is not None:
            os.environ["RECALLDESK_LLM_API_KEY"] = saved


def test_llm_unknown_mode_raises():
    os.environ["RECALLDESK_LLM"] = "bogus"
    try:
        try:
            llm_layer_from_env()
        except ValueError as e:
            assert "bogus" in str(e), str(e)
        else:
            raise AssertionError("unknown RECALLDESK_LLM must raise")
    finally:
        os.environ.pop("RECALLDESK_LLM", None)


def test_llm_openai_provider_against_local_stub_server():
    payload = {"choices": [{"message": {"content":
                "Check the device clock sync, then use a backup code."}}],
               "usage": {"prompt_tokens": 120, "completion_tokens": 15}}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            assert self.path == "/chat/completions", self.path
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
            assert body["model"] == "stub-model", body
            assert body["messages"][0]["role"] == "system", body
            data = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        provider = OpenAICompatibleProvider(
            api_key="test-key-only-for-local-stub",
            base_url=f"http://127.0.0.1:{server.server_address[1]}",
            model="stub-model")
        text, usage_in, usage_out = provider.draft(
            "2FA loop", "device clock sync backup code")
        assert "clock sync" in text, text
        assert (usage_in, usage_out) == (120, 15), (usage_in, usage_out)
    finally:
        server.shutdown()


def test_kb_exclusions_preserve_affirmative_failures_and_clause_boundaries():
    desk = fresh()
    desk.seed()
    for query in ("Password reset email is not working",
                  "Not a browser issue, password reset email missing",
                  "Not an invoice issue but password reset email missing"):
        assert "Password reset email missing" in {
            r["title"] for r in desk.dp.knowledgebase_search(query)}
    for query in ("This is not a password reset", "Not about an invoice charge",
                  "Not trying to log in with SSO"):
        assert not desk.dp.knowledgebase_search(query)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("All Loop 3 tests passed.")
