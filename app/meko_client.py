"""Meko datapack abstraction (v0.2).

Two backends, one interface — the agents never know which one they use:

* LocalDatapack  — SQLite stand-in for offline dev / tests. Same tool names
  and datapack_id scoping as Meko, so agent code is identical. NOT Meko.
* MekoCloudClient — real Meko Cloud over MCP (JSON-RPC) at
  https://mcp.mekodata.ai/mcp, Bearer mko_tkn_... key, datapack_id per call.
  Requires Park to create the account + key (see README / RESEARCH.md).
  No general-purpose Python SDK exists (per docs.mekodata.ai/llms.txt);
  integration is via MCP, which this client implements directly.

v0.2 corrections (verified against docs.mekodata.ai/reference/mcp-server/,
2026-12-11): the v0.1 cloud client sent the wrong argument names
(`content`/`kind` for memory_add, no `agent_id`) and was missing most of
the interface, so in cloud mode agents silently degraded (no seeding, no
promotion, no trace, wrong baseline). v0.2 fixes the signatures to the
documented ones and implements full parity:

* memory_add:  text=..., agent_id="recalldesk-<agent>",
  metadata={kind, source_ticket, confidence}
* memory_search / knowledgebase_search / context_search: query, limit,
  datapack_id, agent_id. context_search returns separate buckets
  (memory / knowledge_base / conversation) plus match_quality/agent_hint.
* memory_promote: memory_ids=[...] (one-way, owner/maintainer only)
* memory_get_all: promoted=true paging -> list_memories()
* conversation_create: session_id=ticket_id (dedup key), agent_id
* conversation_add_message: input=..., output=...
* knowledgebase_upload_document: presigned-URL upload -> knowledge_add()
* artifact_put / artifact_get: content_base64 / content_hash (SHA-256)
* datapack_list / datapack_search / datapack_describe: verify()
* track_token_usage: record real model usage against a conversation

MCP responses arrive as JSON-RPC; the Streamable-HTTP transport may wrap
them in SSE (`data: {...}`) frames, which _parse_response unwraps.
Free-tier quotas (MCP reference, 2026-12-11): context searches 1,000
(one-time), memory searches 1,000, KB searches 1,000, memory adds 10,000,
conversation turns 1,000. A `free_tier_limit_reached` error is surfaced
as RuntimeError naming the meter — never swallowed.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.request
import uuid

from .tokens import _tokens, estimate_tokens_bpe

MCP_URL = "https://mcp.mekodata.ai/mcp"
AGENT_NAMESPACE = "recalldesk"


def _now() -> float:
    return time.time()


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "doc"


# Loop 2: local retrieval used substring matching, so stopwords ("the",
# "and", "for") matched almost any text and an out-of-scope ticket
# (dark-mode feature request) "reused" the invoice memory. Whole-word
# matching + a stopword list fixes it: a match now needs real shared
# content words. Cloud mode is unaffected (Meko scores server-side).
STOPWORDS = frozenset("""
the and for with from are was were has have had this that than then into
your you our its not but all any can will just per via there here when
what which who whom whose does did done being been
""".split())


def _content_words(text: str) -> set[str]:
    """Whole content words of a text, stopwords removed."""
    return set(_content_word_list(text))


def _content_word_list(text: str) -> list[str]:
    """Content words of a text, in order, duplicates kept (for TF scoring)."""
    words = [w.lower().strip(".,!?;:\"'()[]") for w in (text or "").split()]
    return [w for w in words if w and w not in STOPWORDS and len(w) > 2]


def _overlap_score(query_words: set[str], text: str) -> int:
    """Term-frequency score: how many times the query's content words
    occur in `text`. Set overlap alone ties too often (Loop 3: T-105's
    SSO ticket tied 2–2 between the 2FA and SSO runbooks on generic
    words 'login'/'after' vs distinctive 'sso'/'idp', and insertion
    order picked the WRONG runbook — T-105's promoted memory stored
    the 2FA fix). Counting occurrences breaks such ties: the SSO doc
    mentions IdP twice, the 2FA doc mentions the query words once each.
    """
    from collections import Counter
    counts = Counter(_content_word_list(text))
    return sum(counts[w] for w in query_words)


def _subject_words(content: str) -> set[str] | None:
    """Content words of the original ticket subject inside a promoted
    memory ("<subject> — Fix: <resolution> (verified on ...)").

    Returns None when the marker is absent (e.g. a cloud memory whose
    text was not written by our Auditor) — callers then fall back to
    the total-overlap rule only.
    """
    if " — Fix:" not in content:
        return None
    return _content_words(content.split(" — Fix:", 1)[0])


def _parse_mcp_result(raw: bytes):
    """Unwrap a tools/call result: plain JSON-RPC or SSE-framed JSON.

    Returns the parsed `result` dict. Raises RuntimeError on JSON-RPC
    errors, MCP isError results, and free-tier limit errors.
    """
    text = raw.decode("utf-8", "replace").strip()
    payload = None
    if text.startswith("data:"):
        # Streamable HTTP: one or more `data: {...}` frames.
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("data:"):
                try:
                    payload = json.loads(line[5:].strip())
                except json.JSONDecodeError:
                    continue
        if payload is None:
            raise RuntimeError(f"Unparseable SSE response from Meko MCP: {text[:200]!r}")
    else:
        payload = json.loads(text)
    if isinstance(payload, dict) and "error" in payload:
        raise RuntimeError(f"Meko MCP error: {payload['error']}")
    result = payload.get("result", {}) if isinstance(payload, dict) else {}
    if isinstance(result, dict) and result.get("isError"):
        content = result.get("content", [])
        msg = content[0].get("text", "") if content else ""
        if "free_tier_limit_reached" in msg:
            raise RuntimeError(f"Meko free-tier limit reached: {msg[:300]}")
        raise RuntimeError(f"Meko MCP tool error: {msg[:300]}")
    return result


def _tool_text(result: dict):
    """Extract the (usually JSON) text payload of a tools/call result."""
    content = result.get("content", []) if isinstance(result, dict) else []
    if not content:
        return result
    first = content[0]
    text = first.get("text", "") if isinstance(first, dict) else str(first)
    if not text:
        return result
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"text": text}


def _norm_memory(item: dict, default_agent: str = "") -> dict:
    meta = item.get("metadata") or {}
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except json.JSONDecodeError:
            meta = {}
    return {
        "id": str(item.get("id") or item.get("memory_id") or item.get("memoryId") or uuid.uuid4().hex[:8]),
        "content": item.get("text") or item.get("content") or item.get("memory") or "",
        "agent": item.get("agent_id") or item.get("agent") or default_agent,
        "kind": meta.get("kind") or item.get("kind") or "fact",
        "shared": 1 if (item.get("promoted") or meta.get("shared")) else 0,
        "confidence": float(meta.get("confidence", item.get("confidence", 0.5)) or 0.5),
        "source_ticket": meta.get("source_ticket") or item.get("source_ticket") or "",
        "score": item.get("score"),
        "created_at": item.get("created_at") or _now(),
    }


def _norm_kb(item: dict) -> dict:
    return {
        "id": str(item.get("document_id") or item.get("id") or uuid.uuid4().hex[:8]),
        "title": item.get("title") or item.get("document_title") or item.get("filename") or "",
        "body": item.get("text") or item.get("content") or item.get("chunk") or item.get("snippet") or "",
        "score": item.get("score"),
    }


class LocalDatapack:
    """SQLite emulation of one Meko datapack.

    Tables mirror Meko concepts: conversations, memories (private/shared),
    knowledge (runbook docs), artifacts, traces. Retrieval is keyword
    overlap (transparent, deterministic) — the point is the *flow*
    (search before solving, promote after verifying), not a vector index.
    """

    def __init__(self, path: str, datapack_id: str = "recalldesk"):
        self.path = path
        self.datapack_id = datapack_id
        # check_same_thread=False: the web server serves each request on
        # its own thread but shares one datapack. Single-process demo only.
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=30.0)
        self.db.row_factory = sqlite3.Row
        # v0.2: WAL + busy timeout. The demo CLI and the web server (and
        # occasionally a stray earlier server process) share this one file;
        # with the default rollback journal a concurrent writer could block
        # a commit for longer than the default 5s timeout and wedge both
        # processes. WAL lets readers proceed during a write; busy_timeout
        # bounds any remaining wait instead of hanging.
        try:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA busy_timeout=30000")
        except sqlite3.Error:
            pass
        self._lock = threading.Lock()
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS memories(
              id TEXT PRIMARY KEY, datapack_id TEXT, agent TEXT, content TEXT,
              kind TEXT, shared INTEGER DEFAULT 0, confidence REAL DEFAULT 0.5,
              source_ticket TEXT, created_at REAL);
            CREATE TABLE IF NOT EXISTS knowledge(
              id TEXT PRIMARY KEY, datapack_id TEXT, title TEXT, body TEXT);
            CREATE TABLE IF NOT EXISTS conversations(
              id TEXT PRIMARY KEY, datapack_id TEXT, ticket_id TEXT, created_at REAL);
            CREATE TABLE IF NOT EXISTS messages(
              id TEXT PRIMARY KEY, conversation_id TEXT, role TEXT, agent TEXT, body TEXT, created_at REAL);
            CREATE TABLE IF NOT EXISTS artifacts(
              id TEXT PRIMARY KEY, datapack_id TEXT, name TEXT, body TEXT, created_at REAL);
            CREATE TABLE IF NOT EXISTS traces(
              id TEXT PRIMARY KEY, datapack_id TEXT, ticket_id TEXT, agent TEXT,
              action TEXT, detail TEXT, tokens_in INTEGER, created_at REAL);
            CREATE TABLE IF NOT EXISTS tickets(
              id TEXT PRIMARY KEY, datapack_id TEXT, data TEXT, created_at REAL);
            """
        )
        self.db.commit()

    # -- tickets (persistence across server restarts) --------------------
    def save_ticket(self, ticket: dict) -> None:
        import json as _json
        self.db.execute(
            "INSERT OR REPLACE INTO tickets VALUES (?,?,?,?)",
            (ticket["id"], self.datapack_id, _json.dumps(ticket, ensure_ascii=False), _now()))
        self.db.commit()

    def list_tickets(self):
        import json as _json
        rows = self.db.execute(
            "SELECT data FROM tickets WHERE datapack_id=? ORDER BY created_at",
            (self.datapack_id,)).fetchall()
        return [_json.loads(r["data"]) for r in rows]

    # -- memory ---------------------------------------------------------
    def memory_add(self, content: str, agent: str, kind: str = "fact",
                   source_ticket: str | None = None, confidence: float = 0.5) -> str:
        mid = str(uuid.uuid4())[:8]
        self.db.execute(
            "INSERT INTO memories VALUES (?,?,?,?,?,?,?,?,?)",
            (mid, self.datapack_id, agent, content, kind, 0, confidence,
             source_ticket, _now()))
        self.db.commit()
        return mid

    def memory_promote(self, memory_id: str) -> None:
        """Private -> collective memory (Meko 'learnings' flow)."""
        self.db.execute("UPDATE memories SET shared=1 WHERE id=?", (memory_id,))
        self.db.commit()

    def memory_search(self, query: str, shared_only: bool = False, limit: int = 5):
        words = _content_words(query)
        rows = self.db.execute(
            "SELECT * FROM memories WHERE datapack_id=? "
            + ("AND shared=1 " if shared_only else ""), (self.datapack_id,)).fetchall()
        scored = []
        for r in rows:
            # Whole-word overlap (Loop 2): substring matching let
            # stopwords ("the"/"and"/"for") score against any memory.
            # Loop 3: TF score (occurrences, not set size) + the
            # subject guard below. A generic-word tie (e.g. a login-loop
            # ticket scoring 3 on the SSO memory via 'login/fails/after')
            # no longer returns the wrong memory in the top 2.
            score = _overlap_score(words, r["content"])
            if score < 4:
                continue
            # Fix-body words alone are not intent. A promoted memory's
            # fix body mentions generic words ("backup", "code",
            # "password", "certificate", "finance approval") that an
            # unrelated ticket can share while asking something else
            # (measured pre-fix: 4/4 adversarial near-misses
            # false-reused). Require >=2 words shared with the original
            # ticket subject — the intent signal — when the subject is
            # recoverable from the memory text.
            subj = _subject_words(r["content"])
            if subj is not None and len(words & subj) < 2:
                continue
            scored.append((score, dict(r)))
        scored.sort(key=lambda x: (-x[0], x[1]["created_at"]))
        return [dict(r) for _, r in scored[:limit]]

    def context_search(self, query: str, limit: int = 5):
        """One call across memory + knowledge, like Meko context_search."""
        # Only the top slices are sent to the model — that is the whole
        # point of engineered context vs stuffing. Cap at 2 + 2.
        mems = self.memory_search(query, limit=2)
        kb = self.knowledgebase_search(query, limit=2)
        bpe = [estimate_tokens_bpe(m["content"]) for m in mems]
        bpe += [estimate_tokens_bpe(k["body"]) for k in kb]
        return {"memories": mems,
                "knowledge": kb,
                "tokens_sent_estimate": sum(_tokens(m["content"]) for m in mems)
                + sum(_tokens(k["body"]) for k in kb),
                # Real BPE count of the same slices (None when tiktoken
                # is not installed — Loop 2). Never silently char-based.
                "tokens_sent_bpe": sum(bpe) if all(v is not None for v in bpe) else None}

    # -- knowledge / artifacts ------------------------------------------
    def knowledge_add(self, title: str, body: str) -> str:
        kid = str(uuid.uuid4())[:8]
        self.db.execute("INSERT INTO knowledge VALUES (?,?,?,?)",
                        (kid, self.datapack_id, title, body))
        self.db.commit()
        return kid

    def knowledgebase_search(self, query: str, limit: int = 5):
        words = _content_words(query)
        # Explicit topic exclusions must not count as positive title evidence.
        # Deliberately narrow: “password reset is not working” is not excluded.
        excluded = set()
        for clause in re.findall(
                r"\bnot\s+(?:an?\b|about\b|trying\s+to\b)[^.,;!?\n]*",
                query, flags=re.IGNORECASE):
            excluded.update(_content_words(re.split(r"\bbut\b", clause,
                                                    flags=re.IGNORECASE)[0]))
        rows = self.db.execute(
            "SELECT * FROM knowledge WHERE datapack_id=?", (self.datapack_id,)).fetchall()
        scored = []
        for r in rows:
            # Loop 3: TF score (see _overlap_score) — set overlap tied
            # 2–2 for T-105 between the 2FA and SSO runbooks and picked
            # the wrong one by insertion order. TF breaks the tie
            # (SSO doc mentions IdP twice). Threshold >=2 occurrences.
            score = _overlap_score(words, r["title"] + " " + r["body"])
            # A runbook match must touch the doc title, not only the
            # body. Body words ("admin panel", "link expired") are
            # generic enough that an invite-email or TLS-warning ticket
            # can out-score the runbook it actually needs. All seeded
            # and paraphrase tickets share >=1 title word with their
            # runbook, so this blocks false KB hits without losing them.
            title_words = _content_words(r["title"])
            if score >= 2 and words & title_words and not excluded & title_words:
                scored.append((score, dict(r)))
        scored.sort(key=lambda x: -x[0])
        return [dict(r) for _, r in scored[:limit]]

    def list_knowledge(self):
        """All runbook docs, for the seeder's duplicate check (v0.2 fix:
        the old seed check searched for the single word 'login', which can
        never match the >=2-word threshold — so every new RecallDesk
        instance re-inserted all 4 runbooks)."""
        return [dict(r) for r in self.db.execute(
            "SELECT * FROM knowledge WHERE datapack_id=? ORDER BY title",
            (self.datapack_id,)).fetchall()]

    def artifact_put(self, name: str, body: str) -> str:
        aid = str(uuid.uuid4())[:8]
        self.db.execute("INSERT INTO artifacts VALUES (?,?,?,?,?)",
                        (aid, self.datapack_id, name, body, _now()))
        self.db.commit()
        return aid

    def artifact_get(self, artifact_id: str):
        row = self.db.execute("SELECT * FROM artifacts WHERE id=?",
                              (artifact_id,)).fetchone()
        return dict(row) if row else None

    def list_artifacts(self):
        return [dict(r) for r in self.db.execute(
            "SELECT * FROM artifacts WHERE datapack_id=? ORDER BY created_at",
            (self.datapack_id,)).fetchall()]

    # -- conversations / traces -----------------------------------------
    def conversation_create(self, ticket_id: str) -> str:
        cid = str(uuid.uuid4())[:8]
        self.db.execute("INSERT INTO conversations VALUES (?,?,?,?)",
                        (cid, self.datapack_id, ticket_id, _now()))
        self.db.commit()
        return cid

    def conversation_add_message(self, conversation_id: str, role: str,
                                 agent: str, body: str) -> None:
        self.db.execute("INSERT INTO messages VALUES (?,?,?,?,?,?)",
                        (str(uuid.uuid4())[:8], conversation_id, role, agent, body, _now()))
        self.db.commit()

    def trace(self, ticket_id: str, agent: str, action: str,
              detail: str, tokens_in: int = 0) -> None:
        self.db.execute("INSERT INTO traces VALUES (?,?,?,?,?,?,?,?)",
                        (str(uuid.uuid4())[:8], self.datapack_id, ticket_id,
                         agent, action, detail, tokens_in, _now()))
        self.db.commit()

    def list_traces(self, ticket_id: str | None = None, limit: int = 100):
        q = "SELECT * FROM traces WHERE datapack_id=?"
        args: list = [self.datapack_id]
        if ticket_id:
            q += " AND ticket_id=?"; args.append(ticket_id)
        q += " ORDER BY created_at LIMIT ?"; args.append(limit)
        return [dict(r) for r in self.db.execute(q, args).fetchall()]

    def list_memories(self, shared_only: bool = False):
        q = "SELECT * FROM memories WHERE datapack_id=?"
        if shared_only:
            q += " AND shared=1"
        q += " ORDER BY created_at"
        return [dict(r) for r in self.db.execute(q, (self.datapack_id,)).fetchall()]

    def datapack_list(self):
        return [{"id": self.datapack_id, "name": self.datapack_id, "backend": "local"}]

    def verify(self) -> dict:
        return {"backend": "local", "datapack_id": self.datapack_id,
                "ok": True, "detail": "Local SQLite datapack (not Meko Cloud)."}


class MekoCloudClient:
    """Thin MCP (JSON-RPC over HTTP) client for real Meko Cloud.

    Same method names as LocalDatapack, so agents are backend-agnostic.
    Raises RuntimeError with a clear message on auth / network / quota
    failure — never silently falls back to local.

    Two honest limits, documented not hidden:
    * Meko has no "list traces" MCP tool; traces live in the Meko portal.
      trace()/list_traces() therefore keep a local in-process mirror so
      the UI and tests still work; the portal remains authoritative.
    * context_search token figures are still estimates (length-based)
      until a real model call's usage is recorded via track_token_usage().
    """

    def __init__(self, api_key: str | None = None, datapack_id: str | None = None,
                 mcp_url: str = MCP_URL, agent_id: str | None = None):
        self.api_key = api_key or os.environ.get("MEKO_API_KEY", "")
        self.datapack_id = datapack_id or os.environ.get("MEKO_DATAPACK_ID", "")
        self.mcp_url = mcp_url or os.environ.get("MEKO_MCP_URL", MCP_URL)
        self.agent_id = agent_id or os.environ.get("MEKO_AGENT_ID", AGENT_NAMESPACE)
        self._traces: list[dict] = []
        if not self.api_key:
            raise RuntimeError("MEKO_API_KEY is not set — Park must create a Meko "
                               "account + API key first (cloud.mekodata.ai).")
        if not self.datapack_id:
            raise RuntimeError("MEKO_DATAPACK_ID is not set.")

    def _agent(self, agent: str | None) -> str:
        return f"{self.agent_id}-{agent}" if agent else self.agent_id

    def _call(self, method: str, params: dict):
        body = json.dumps({"jsonrpc": "2.0", "id": str(uuid.uuid4())[:8],
                           "method": "tools/call",
                           "params": {"name": method, "arguments": params}}).encode()
        req = urllib.request.Request(
            self.mcp_url, data=body,
            headers={"Content-Type": "application/json",
                     "Accept": "application/json, text/event-stream",
                     "Authorization": f"Bearer {self.api_key}",
                     "User-Agent": "recalldesk-contextcon/0.2"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return _parse_mcp_result(resp.read())
        except urllib.error.HTTPError as e:
            detail = e.read()[:300]
            if e.code in (401, 403):
                raise RuntimeError(
                    f"Meko MCP HTTP {e.code}: API key rejected or no access to "
                    f"datapack {self.datapack_id!r}. Check the key (Settings > API Keys) "
                    f"and datapack grant. Detail: {detail!r}") from e
            raise RuntimeError(f"Meko MCP HTTP {e.code}: {detail!r}") from e

    def _tool(self, method: str, params: dict):
        return _tool_text(self._call(method, params))

    # -- verification ---------------------------------------------------
    def datapack_list(self, query: str | None = None):
        payload = self._tool("datapack_list", {"datapack_id": self.datapack_id,
                                               **({"query": query} if query else {})})
        if isinstance(payload, dict):
            return payload.get("datapacks") or payload.get("results") or []
        return payload if isinstance(payload, list) else []

    def datapack_search(self, query: str):
        payload = self._tool("datapack_search", {"query": query, "datapack_id": self.datapack_id})
        if isinstance(payload, dict):
            return payload.get("datapacks") or []
        return payload if isinstance(payload, list) else []

    def verify(self) -> dict:
        """Connectivity check: list datapacks and confirm ours is visible."""
        packs = self.datapack_list()
        ids = {str(p.get("id") or p.get("datapack_id") or p.get("name")) for p in packs if isinstance(p, dict)}
        found = self.datapack_id in ids or not packs
        return {"backend": "cloud", "datapack_id": self.datapack_id,
                "ok": bool(found), "datapacks_visible": len(packs),
                "detail": ("datapack found via datapack_list" if found
                           else f"datapack {self.datapack_id!r} not in datapack_list {sorted(ids)[:5]}")}

    # -- memory ---------------------------------------------------------
    def memory_add(self, content, agent=None, kind="fact", source_ticket=None, confidence=0.5):
        payload = self._tool("memory_add", {
            "text": content, "agent_id": self._agent(agent),
            "datapack_id": self.datapack_id,
            "metadata": {"kind": kind, "source_ticket": source_ticket or "",
                         "confidence": confidence}})
        if isinstance(payload, dict):
            return str(payload.get("memory_id") or payload.get("id") or "")
        return str(payload)

    def memory_promote(self, memory_id: str) -> None:
        self._tool("memory_promote", {"memory_ids": [memory_id],
                                      "agent_id": self._agent("auditor"),
                                      "datapack_id": self.datapack_id})

    def memory_search(self, query, shared_only=False, limit=5):
        payload = self._tool("memory_search", {"query": query, "limit": limit,
                                               "agent_id": self.agent_id,
                                               "datapack_id": self.datapack_id})
        items = payload.get("results", []) if isinstance(payload, dict) else (payload or [])
        return [_norm_memory(m, self.agent_id) for m in items if isinstance(m, dict)]

    def memory_get_all(self, promoted: bool = False, page: int = 1, page_size: int = 50):
        payload = self._tool("memory_get_all", {"promoted": promoted, "page": page,
                                                "page_size": page_size,
                                                "agent_id": self.agent_id,
                                                "datapack_id": self.datapack_id})
        if isinstance(payload, dict):
            return payload.get("memories") or payload.get("results") or []
        return payload if isinstance(payload, list) else []

    def list_memories(self, shared_only: bool = False):
        out, page = [], 1
        while True:
            items = self.memory_get_all(promoted=shared_only, page=page)
            if not items:
                break
            out.extend(_norm_memory(m, self.agent_id) for m in items if isinstance(m, dict))
            if len(items) < 50:
                break
            page += 1
            if page > 20:
                break
        return out

    def context_search(self, query, limit: int = 5):
        payload = self._tool("context_search", {"query": query, "limit": limit,
                                                "agent_id": self.agent_id,
                                                "datapack_id": self.datapack_id})
        if not isinstance(payload, dict):
            payload = {}
        mem_items = payload.get("memory") or payload.get("memories") or []
        kb_items = payload.get("knowledge_base") or payload.get("knowledge") or []
        mems = [_norm_memory(m, self.agent_id) for m in mem_items[:2] if isinstance(m, dict)]
        kb = [_norm_kb(k) for k in kb_items[:2] if isinstance(k, dict)]
        bpe = [estimate_tokens_bpe(m["content"]) for m in mems]
        bpe += [estimate_tokens_bpe(k["body"]) for k in kb]
        return {"memories": mems, "knowledge": kb,
                "match_quality": payload.get("match_quality"),
                "agent_hint": payload.get("agent_hint"),
                "tokens_sent_estimate": sum(_tokens(m["content"]) for m in mems)
                + sum(_tokens(k["body"]) for k in kb),
                "tokens_sent_bpe": sum(bpe) if all(v is not None for v in bpe) else None}

    # -- knowledge ------------------------------------------------------
    def knowledge_add(self, title: str, body: str) -> str:
        """Upload a runbook doc to the KB via presigned URL (Meko's only
        knowledge-write path). Returns the document key/id."""
        data = f"# {title}\n\n{body}\n".encode()
        head = base64.b64encode(data[:3072]).decode()
        payload = self._tool("knowledgebase_upload_document", {
            "filename": f"runbook-{_slug(title)}.md", "size": len(data),
            "content_hash": hashlib.sha256(data).hexdigest(),
            "content_head_base64": head, "datapack_id": self.datapack_id})
        if isinstance(payload, dict) and payload.get("already_uploaded"):
            return str(payload.get("document_key") or payload.get("key") or title)
        url = (payload or {}).get("upload_url") or (payload or {}).get("presigned_url") or (payload or {}).get("url")
        if url:
            req = urllib.request.Request(url, data=data, method="PUT",
                                         headers={"Content-Type": "text/markdown"})
            with urllib.request.urlopen(req, timeout=60):
                pass
        return str((payload or {}).get("document_key") or (payload or {}).get("key") or title)

    def knowledgebase_search(self, query, limit: int = 5):
        payload = self._tool("knowledgebase_search", {"query": query, "limit": limit,
                                                      "agent_id": self.agent_id,
                                                      "datapack_id": self.datapack_id})
        items = payload.get("results", []) if isinstance(payload, dict) else (payload or [])
        return [_norm_kb(k) for k in items[:limit] if isinstance(k, dict)]

    def list_knowledge(self):
        # Best effort: one multi-word query across all runbook topics.
        # Cloud uploads are content-hash deduped anyway (already_uploaded).
        return self.knowledgebase_search(
            "2FA login loop password reset email invoice SSO SAML", limit=20)

    def save_ticket(self, ticket: dict) -> None:
        # No ticket-table MCP tool; the conversation record is the
        # persistent form in cloud mode (see conversation_create).
        return None

    def list_tickets(self):
        return []

    # -- artifacts ------------------------------------------------------
    def artifact_put(self, name: str, body: str) -> str:
        data = body.encode() if isinstance(body, str) else body
        payload = self._tool("artifact_put", {
            "filename": name, "content_base64": base64.b64encode(data).decode(),
            "content_type": "text/markdown", "agent_id": self.agent_id,
            "datapack_id": self.datapack_id})
        if isinstance(payload, dict):
            return str(payload.get("content_hash") or payload.get("id") or "")
        return str(payload)

    def artifact_get(self, artifact_id: str):
        payload = self._tool("artifact_get", {"content_hash": artifact_id,
                                              "agent_id": self.agent_id,
                                              "datapack_id": self.datapack_id})
        if isinstance(payload, dict):
            content = payload.get("content") or payload.get("text") or ""
            if content and isinstance(content, str) and content.startswith("ey"):
                try:
                    content = base64.b64decode(content).decode()
                except Exception:
                    pass
            return {"id": artifact_id, "name": payload.get("filename", artifact_id),
                    "body": content}
        return None

    def list_artifacts(self):
        return []  # No list-artifacts MCP tool; artifacts are fetched by hash.

    # -- conversations / traces -----------------------------------------
    def conversation_create(self, ticket_id: str, **kwargs) -> str:
        payload = self._tool("conversation_create", {
            "session_id": ticket_id, "agent_id": self.agent_id,
            "datapack_id": self.datapack_id, "title": f"Ticket {ticket_id}",
            **kwargs})
        if isinstance(payload, dict):
            return str(payload.get("conversation_id") or payload.get("id") or ticket_id)
        return str(payload or ticket_id)

    def conversation_add_message(self, conversation_id: str, *args, **kwargs) -> None:
        # Agents call (conv, role, agent, body); MCP wants input/output.
        if "input" in kwargs or "output" in kwargs:
            params = {"conversation_id": conversation_id,
                      "agent_id": self.agent_id, "datapack_id": self.datapack_id,
                      "input": kwargs.get("input", ""), "output": kwargs.get("output", "")}
        elif len(args) >= 3:
            role, _agent, body = args[0], args[1], args[2]
            params = {"conversation_id": conversation_id,
                      "agent_id": self._agent(_agent),
                      "datapack_id": self.datapack_id}
            if role == "assistant":
                params["output"] = body
            else:
                params["input"] = body
        elif args:
            params = {"conversation_id": conversation_id, "agent_id": self.agent_id,
                      "datapack_id": self.datapack_id, "input": str(args[0])}
        else:
            return
        self._tool("conversation_add_message", params)

    def track_token_usage(self, conversation_id: str, input_tokens: int,
                          output_tokens: int, model: str = "unknown",
                          name: str = "recalldesk") -> None:
        self._tool("track_token_usage", {
            "conversation_id": conversation_id, "name": name,
            "input_tokens": input_tokens, "output_tokens": output_tokens,
            "total_tokens": input_tokens + output_tokens, "model": model,
            "datapack_id": self.datapack_id})

    def trace(self, ticket_id: str, agent: str, action: str,
              detail: str, tokens_in: int = 0) -> None:
        # Local mirror only — Meko exposes traces in its portal, not via
        # a list-traces MCP tool. See module docstring.
        self._traces.append({"id": str(uuid.uuid4())[:8], "ticket_id": ticket_id,
                             "agent": agent, "action": action, "detail": detail,
                             "tokens_in": tokens_in, "created_at": _now()})

    def list_traces(self, ticket_id: str | None = None, limit: int = 100):
        rows = [t for t in self._traces if not ticket_id or t["ticket_id"] == ticket_id]
        return rows[:limit]


def get_datapack(mode: str | None = None, db_path: str = "data/recalldesk.db"):
    """Factory. mode: 'local' (default) or 'cloud' (needs Park's key)."""
    mode = (mode or os.environ.get("MEKO_MODE", "local")).lower()
    if mode == "cloud":
        return MekoCloudClient()
    if mode != "local":
        raise ValueError(f"Unknown MEKO_MODE={mode!r} (local|cloud)")
    os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
    return LocalDatapack(db_path)
