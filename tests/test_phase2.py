"""Phase 2 tests: cloud-client parsing (mocked MCP), v0.2 agent behaviour,
and the HTTP API. No network, no API key needed.
Run: python3 tests/test_phase2.py   (also pytest-compatible)
"""
import io
import json
import os
import sys
import tempfile
import threading
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.agents import RecallDesk, Ticket
from app.knowledge import TICKETS
from app.meko_client import LocalDatapack, MekoCloudClient, _parse_mcp_result
from app.tokens import estimate_tokens, estimate_tokens_words

T = {t[0]: t for t in TICKETS}


def fresh():
    return RecallDesk(LocalDatapack(os.path.join(tempfile.mkdtemp(), "t.db")))


# --- MCP response parsing -------------------------------------------------
def _mcp_envelope(payload):
    return json.dumps({"jsonrpc": "2.0", "id": "1",
                       "result": {"content": [{"type": "text", "text": json.dumps(payload)}]}}).encode()


class _FakeResp:
    def __init__(self, data):
        self._data = data

    def read(self):
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _mock_client(calls):
    """MekoCloudClient whose _call is faked from a {method: payload} map."""
    client = MekoCloudClient.__new__(MekoCloudClient)
    client.api_key = "mko_tkn_fake"
    client.datapack_id = "recalldesk"
    client.mcp_url = "https://mcp.mekodata.ai/mcp"
    client.agent_id = "recalldesk"
    client._traces = []

    def fake_call(method, params):
        calls.append((method, params))
        return {"content": [{"type": "text", "text": json.dumps(calls_payload[method])}]}
    calls_payload = {}
    client._call = fake_call
    client._calls_payload = calls_payload
    return client, calls_payload


def test_parse_plain_jsonrpc():
    result = _parse_mcp_result(_mcp_envelope({"ok": True}))
    assert result["content"][0]["text"] == '{"ok": true}'


def test_parse_sse_framed():
    raw = b'data: {"jsonrpc":"2.0","id":"1","result":{"content":[{"type":"text","text":"{}"}]}}\n\n'
    result = _parse_mcp_result(raw)
    assert "content" in result


def test_parse_rpc_error_raises():
    try:
        _parse_mcp_result(json.dumps({"jsonrpc": "2.0", "error": {"message": "bad"}}).encode())
    except RuntimeError:
        return
    raise AssertionError("expected RuntimeError")


def test_cloud_memory_add_uses_documented_params():
    calls = []
    client, payloads = _mock_client(calls)
    payloads["memory_add"] = {"memory_id": "mem123"}
    mid = client.memory_add("fix text", agent="auditor", kind="fix",
                            source_ticket="T-101", confidence=0.9)
    assert mid == "mem123"
    method, params = calls[0]
    assert method == "memory_add"
    assert params["text"] == "fix text"            # NOT 'content' (v0.1 bug)
    assert params["agent_id"] == "recalldesk-auditor"
    assert params["metadata"]["source_ticket"] == "T-101"
    assert params["datapack_id"] == "recalldesk"


def test_cloud_context_search_normalizes_buckets():
    calls = []
    client, payloads = _mock_client(calls)
    payloads["context_search"] = {
        "memory": [{"id": "m1", "text": "2FA clock skew fix", "score": 0.9}],
        "knowledge_base": [{"document_id": "k1", "title": "2FA login loop", "text": "sync clock"}],
        "match_quality": "high", "agent_hint": "reuse memory"}
    out = client.context_search("2FA loop")
    assert out["memories"][0]["content"] == "2FA clock skew fix"
    assert out["knowledge"][0]["title"] == "2FA login loop"
    assert out["match_quality"] == "high"
    assert out["tokens_sent_estimate"] > 0


def test_cloud_promote_uses_memory_ids_list():
    calls = []
    client, payloads = _mock_client(calls)
    payloads["memory_promote"] = {"ok": True}
    client.memory_promote("mem123")
    assert calls[0][1]["memory_ids"] == ["mem123"]


def test_cloud_missing_key_raises():
    os.environ.pop("MEKO_API_KEY", None)
    os.environ.pop("MEKO_DATAPACK_ID", None)
    try:
        MekoCloudClient(api_key="", datapack_id="x")
    except RuntimeError as e:
        assert "MEKO_API_KEY" in str(e)
        return
    raise AssertionError("expected RuntimeError")


def test_cloud_conversation_message_maps_roles():
    calls = []
    client, payloads = _mock_client(calls)
    payloads["conversation_add_message"] = {"ok": True}
    client.conversation_add_message("conv1", "user", "customer", "hello ticket")
    assert calls[0][1]["input"] == "hello ticket"
    client.conversation_add_message("conv1", "assistant", "resolver", "fixed it")
    assert calls[1][1]["output"] == "fixed it"


def test_cloud_full_flow_with_mock():
    """End-to-end agent flow against the mocked cloud client."""
    calls = []
    client, payloads = _mock_client(calls)
    state = {"memories": []}
    orig_tool = client._tool

    def tool(method, params):
        if method == "knowledgebase_search":
            return [{"document_id": "k1", "title": "2FA login loop",
                     "text": "confirm device clock is synced (TOTP drifts with clock skew)"}]
        if method == "memory_search":
            return {"results": []}
        if method == "context_search":
            mems = state["memories"]
            return {"memory": mems, "knowledge_base": [
                {"document_id": "k1", "title": "2FA login loop",
                 "text": "confirm device clock is synced"}]}
        if method == "memory_add":
            state["memories"].append({"id": "m1", "text": params["text"],
                                     "metadata": params.get("metadata", {})})
            return {"memory_id": "m1"}
        if method == "memory_promote":
            return {"ok": True}
        if method == "memory_get_all":
            return {"memories": state["memories"] if params.get("promoted") else []}
        if method == "conversation_create":
            return {"conversation_id": "c1"}
        if method == "conversation_add_message":
            return {"ok": True}
        if method == "artifact_put":
            return {"content_hash": "abc123"}
        return {}
    client._tool = tool
    desk = RecallDesk(client)
    # knowledge_add is not used in this flow (KB pre-seeded via search stub);
    # seed() calls knowledgebase_search then knowledge_add only if empty.
    first = desk.handle(Ticket(*T["T-101"]))
    assert first.status == "resolved"
    assert client._traces, "cloud trace mirror must record steps"
    assert first.artifact_id == "abc123"


# --- v0.2 agent behaviour (local backend) ---------------------------------
def test_seed_does_not_duplicate_runbook():
    """Evaluator find: the old seed check never matched, so every new
    RecallDesk instance re-inserted all 4 runbooks."""
    path = os.path.join(tempfile.mkdtemp(), "t.db")
    RecallDesk(LocalDatapack(path)).handle(Ticket(*T["T-101"]))
    RecallDesk(LocalDatapack(path)).handle(Ticket(*T["T-102"]))
    assert len(LocalDatapack(path).list_knowledge()) == 4


def test_second_run_does_not_self_reuse():
    """Evaluator find: re-running the demo made T-101 'reuse' its own fix."""
    desk = fresh()
    first = desk.handle(Ticket(*T["T-101"]))
    assert first.reused_memory_id is None
    again = desk.handle(Ticket(*T["T-101"]))
    assert again.reused_memory_id is None, "a ticket must not reuse its own memory"
    assert "runbook" in again.resolution


def test_second_run_does_not_duplicate_shared_memory():
    """Loop fix (2026-12-11): re-running the demo used to promote a second
    copy of T-101's fix under a new id (same content, 2 shared memories)."""
    desk = fresh()
    first = desk.handle(Ticket(*T["T-101"]))
    again = desk.handle(Ticket(*T["T-101"]))
    assert again.reused_memory_id is None
    shared = desk.dp.list_memories(shared_only=True)
    assert len(shared) == 1, f"expected 1 shared memory, got {len(shared)}"


def test_tickets_persist_across_restart():
    """Evaluator find: server restart zeroed metrics while memories lived on."""
    path = os.path.join(tempfile.mkdtemp(), "t.db")
    desk = RecallDesk(LocalDatapack(path))
    desk.handle(Ticket(*T["T-101"]))
    desk.handle(Ticket(*T["T-102"]))
    desk2 = RecallDesk(LocalDatapack(path))
    desk2.seed()  # restore happens in seed()
    assert desk2.metrics()["tickets"] == 2
    assert desk2.metrics()["reused_memory"] == 1


def test_auditor_writes_resolution_artifact():
    desk = fresh()
    t = desk.handle(Ticket(*T["T-101"]))
    assert t.artifact_id, "promotion should persist a resolution artifact"
    art = desk.dp.artifact_get(t.artifact_id)
    assert art and "T-101" in art["body"] and "0.9" in art["body"]


def test_custom_ticket_reuses_shared_memory():
    desk = fresh()
    desk.handle(Ticket(*T["T-101"]))
    custom = Ticket("C-TEST", "zoe@example.com",
                    "Authenticator code loops me back to login",
                    "My authenticator code is right but login keeps looping back.",
                    "login")
    out = desk.handle(custom)
    assert out.reused_memory_id, "a paraphrased repeat should reuse T-101's fix"
    assert out.status == "resolved"


def test_metrics_include_rates():
    desk = fresh()
    desk.handle(Ticket(*T["T-101"]))
    desk.handle(Ticket(*T["T-102"]))
    m = desk.metrics()
    assert m["resolved_rate_pct"] == 100.0
    assert m["reuse_rate_pct"] == 50.0


def test_token_estimators_agree_on_direction():
    text = "If a user is stuck in a 2FA loop after entering a correct code: confirm the device clock is synced."
    assert estimate_tokens(text) > 0 and estimate_tokens_words(text) > 0
    assert abs(estimate_tokens(text) - estimate_tokens_words(text)) <= 10


# --- HTTP API smoke test ----------------------------------------------------
def test_server_api():
    import http.client
    os.environ["PORT"] = "18099"
    # Isolated DB: the test must not share data/recalldesk.db with any
    # other server/CLI process (shared-file sqlite writes wedged v0.2
    # testing until WAL + test isolation landed).
    os.environ["RECALLDESK_DB"] = os.path.join(tempfile.mkdtemp(), "srv.db")
    # Import server module fresh in-process (it binds on __main__ only).
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "recall_server", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                      "app", "server.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    from http.server import ThreadingHTTPServer
    ThreadingHTTPServer.daemon_threads = True
    httpd = ThreadingHTTPServer(("127.0.0.1", 18099), mod.Handler)
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", 18099, timeout=15)
        conn.request("GET", "/api/status")
        status = json.loads(conn.getresponse().read())
        assert status["version"] == "0.2" and status["mode"] == "local"
        conn.request("POST", "/api/handle-all", body="{}", headers={"Content-Type": "application/json"})
        handled = json.loads(conn.getresponse().read())
        assert len(handled) == 5 and all(h["status"] == "resolved" for h in handled)
        conn.request("GET", "/api/metrics")
        m = json.loads(conn.getresponse().read())
        assert m["tickets"] == 5 and m["token_reduction_pct"] > 0
        conn.request("POST", "/api/handle", body=json.dumps(
            {"subject": "2FA loop again", "body": "authenticator code correct but loops back to login"}),
            headers={"Content-Type": "application/json"})
        custom = json.loads(conn.getresponse().read())
        assert custom["reused_memory_id"], custom
        conn.request("POST", "/api/reset", body="{}", headers={"Content-Type": "application/json"})
        assert json.loads(conn.getresponse().read())["ok"] is True
        conn.request("GET", "/api/metrics")
        assert json.loads(conn.getresponse().read())["tickets"] == 0
    finally:
        httpd.shutdown()
        httpd.server_close()


if __name__ == "__main__":
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_"):
            fn()
            print(f"PASS {name}")
    print("All Phase 2 tests passed.")
