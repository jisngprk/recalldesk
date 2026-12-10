"""Three agents, one shared datapack. Rule-based reasoning on purpose:
the demo must run and be testable with no LLM key; the *memory* behaviour
(search before solving, promote after verifying) is the judged part.
An LLM can replace `_draft_reply` later without changing the flow.
"""
from __future__ import annotations

import re

from .knowledge import RUNBOOK
from .llm import llm_layer_from_env
from .meko_client import _content_words, _tokens
from .tokens import estimate_tokens_bpe, estimate_tokens_words


def _keywords(text: str) -> set[str]:
    # Same whole-word + stopword rule as LocalDatapack retrieval (Loop 2).
    return _content_words(text)


class Ticket:
    def __init__(self, ticket_id, user, subject, body, category):
        self.id, self.user, self.subject, self.body, self.category = (
            ticket_id, user, subject, body, category)
        self.status = "open"
        self.resolution = ""
        self.reused_memory_id = None
        self.artifact_id = None
        self.conversation_id = None
        self.tokens_baseline = 0
        self.tokens_meko = 0
        # Loop 2: same sides counted with real BPE (cl100k_base) when
        # tiktoken is installed; None when it is not (never silently
        # char-based). Word counts are always available. metrics()
        # turns these into per-estimator reduction %s + a range.
        self.tokens_baseline_bpe = None
        self.tokens_meko_bpe = None
        self.tokens_baseline_words = 0
        self.tokens_meko_words = 0
        # Loop 3: optional LLM reply layer (off by default). Tokens the
        # LLM spent are tracked separately and NEVER folded into the
        # Track 08 headline — a drafted reply costs output tokens.
        self.llm_used = False
        self.llm_tokens_in = 0
        self.llm_tokens_out = 0

    def text(self):
        return f"{self.subject} {self.body}"


class RecallDesk:
    """Orchestrates Triage -> Resolver -> Auditor over one datapack."""

    def __init__(self, datapack, llm=None):
        self.dp = datapack
        self.tickets: dict[str, Ticket] = {}
        self._seeded = False
        # Optional LLM reply layer (Loop 3): off by default
        # (RECALLDESK_LLM unset). Tests inject a stub via `llm=`.
        self.llm = llm if llm is not None else llm_layer_from_env()

    def seed(self):
        if self._seeded:
            return
        self._seeded = True
        if hasattr(self.dp, "knowledge_add"):
            # Duplicate-safe: compare by title, not by a search that can
            # never match (v0.2 evaluator find: searching the single word
            # 'login' never met the >=2-word threshold, so every new
            # RecallDesk instance re-inserted all 4 runbooks).
            existing_titles = set()
            if hasattr(self.dp, "list_knowledge"):
                try:
                    existing_titles = {k.get("title") for k in self.dp.list_knowledge()}
                except Exception:
                    existing_titles = set()
            elif not self.dp.knowledgebase_search("login password reset", limit=1):
                existing_titles = set()
            else:
                return
            for title, body in RUNBOOK:
                if title not in existing_titles:
                    self.dp.knowledge_add(title, body)
        # Restore tickets persisted by an earlier process (local backend),
        # so a server restart does not zero the metrics while memories
        # and traces survive in the DB.
        if hasattr(self.dp, "list_tickets"):
            try:
                for d in self.dp.list_tickets():
                    t = Ticket(d["id"], d.get("user", ""), d.get("subject", ""),
                               d.get("body", ""), d.get("category", ""))
                    t.status = d.get("status", "resolved")
                    t.resolution = d.get("resolution", "")
                    t.reused_memory_id = d.get("reused_memory_id")
                    t.artifact_id = d.get("artifact_id")
                    t.tokens_baseline = d.get("tokens_baseline", 0)
                    t.tokens_meko = d.get("tokens_meko", 0)
                    t.tokens_baseline_bpe = d.get("tokens_baseline_bpe")
                    t.tokens_meko_bpe = d.get("tokens_meko_bpe")
                    t.tokens_baseline_words = d.get("tokens_baseline_words", 0)
                    t.tokens_meko_words = d.get("tokens_meko_words", 0)
                    t.llm_used = d.get("llm_used", False)
                    t.llm_tokens_in = d.get("llm_tokens_in", 0)
                    t.llm_tokens_out = d.get("llm_tokens_out", 0)
                    self.tickets[t.id] = t
            except Exception:
                pass

    # -- Triage ---------------------------------------------------------
    def triage(self, ticket: Ticket) -> dict:
        """Search shared memory FIRST (the rule every agent follows)."""
        ctx = self.dp.context_search(ticket.text())
        mems = ctx["memories"] if isinstance(ctx, dict) else []
        kb = ctx["knowledge"] if isinstance(ctx, dict) else []
        # Word count of exactly the slices context_search returned (same
        # slices as the char/BPE counts — computed before the self-filter
        # below, so all three estimators stay on identical inputs).
        raw_mems = list(mems)
        ticket.tokens_meko_words = (
            sum(estimate_tokens_words(m.get("content", "")) for m in raw_mems)
            + sum(estimate_tokens_words(k.get("body", "")) for k in kb))
        # Never "reuse" a memory this ticket itself created: on a second
        # demo run T-101 would otherwise cite its own fix as prior art and
        # the learn-then-reuse story breaks (v0.2 evaluator find).
        mems = [m for m in mems if m.get("source_ticket") != ticket.id]
        ticket.tokens_meko = ctx.get("tokens_sent_estimate", 0) if isinstance(ctx, dict) else 0
        ticket.tokens_meko_bpe = ctx.get("tokens_sent_bpe") if isinstance(ctx, dict) else None
        # Baseline: stuffing the whole runbook + ALL shared memories into
        # the prompt (what a no-memory agent pays; it grows over time).
        all_text = " ".join(b for _, b in RUNBOOK)
        if hasattr(self.dp, "list_memories"):
            all_text += " " + " ".join(m["content"] for m in self.dp.list_memories(shared_only=True))
        ticket.tokens_baseline = _tokens(all_text) + _tokens(ticket.text())
        ticket.tokens_baseline_bpe = estimate_tokens_bpe(all_text)
        if ticket.tokens_baseline_bpe is not None:
            ticket.tokens_baseline_bpe += estimate_tokens_bpe(ticket.text()) or 0
        ticket.tokens_baseline_words = (estimate_tokens_words(all_text)
                                        + estimate_tokens_words(ticket.text()))
        if hasattr(self.dp, "trace"):
            self.dp.trace(ticket.id, "triage", "context_search",
                          f"found {len(mems)} memories, {len(kb)} KB docs",
                          tokens_in=ticket.tokens_meko)
        return {"memories": mems, "knowledge": kb}

    # -- Resolver -------------------------------------------------------
    def resolve(self, ticket: Ticket, triage_result: dict) -> Ticket:
        mems = triage_result["memories"]
        kb = triage_result["knowledge"]
        if mems:
            best = mems[0]
            ticket.reused_memory_id = best.get("id")
            ticket.resolution = (
                f"Reused shared memory from {best.get('source_ticket', 'an earlier ticket')}: "
                f"{best.get('content', '')}")
        elif kb:
            doc = kb[0]
            ticket.resolution = f"From runbook '{doc.get('title', '')}': {doc.get('body', '')}"
        else:
            ticket.resolution = ("No matching memory or runbook entry — escalated to a "
                                 "human with the full ticket text attached.")
        ticket.status = "resolved" if mems or kb else "escalated"
        # Loop 3: optional LLM draft. Only when something was retrieved
        # (there is ground to stand on) and the layer is enabled; an
        # ungrounded draft, a provider error, or ESCALATE falls back to
        # the rule-based resolution above — the ticket is never left
        # without an answer, and never answered from thin air.
        if ticket.status == "resolved" and self.llm.enabled:
            slices = " ".join(m.get("content", "") for m in mems)
            slices += " " + " ".join(k.get("body", "") for k in kb)
            draft = self.llm.draft_reply(ticket.text(), slices)
            if draft is not None:
                ticket.resolution = draft["text"]
                ticket.llm_used = True
                ticket.llm_tokens_in = draft["tokens_in"]
                ticket.llm_tokens_out = draft["tokens_out"]
                if hasattr(self.dp, "trace"):
                    self.dp.trace(ticket.id, "resolver", "llm-draft",
                                  f"provider={self.llm.provider_name} "
                                  f"grounded={draft['grounded_words'][:5]} "
                                  f"llm_tokens={draft['tokens_in'] + draft['tokens_out']}")
        if hasattr(self.dp, "trace"):
            self.dp.trace(ticket.id, "resolver", "resolve",
                          f"status={ticket.status} reused={ticket.reused_memory_id} "
                          f"llm={ticket.llm_used}",
                          tokens_in=ticket.tokens_meko)
        return ticket

    # -- Auditor --------------------------------------------------------
    def audit(self, ticket: Ticket) -> str | None:
        """Promote a verified fix to collective memory; reject guesses.

        Promotion rule (stated in the UI + docs so judges can check it):
        only resolutions grounded in a runbook doc or a reused memory are
        promoted, with confidence 0.9 (0.7 when LLM-drafted, Loop 3) and
        the source ticket attached. Escalations are never promoted.
        """
        if ticket.status != "resolved" or not ticket.resolution:
            if hasattr(self.dp, "trace"):
                self.dp.trace(ticket.id, "auditor", "reject",
                              "not promoted: unresolved or ungrounded")
            return None
        if ticket.reused_memory_id:
            # Already in collective memory — promoting again would duplicate it.
            if hasattr(self.dp, "trace"):
                self.dp.trace(ticket.id, "auditor", "skip",
                              f"already shared as {ticket.reused_memory_id}; no duplicate")
            return ticket.reused_memory_id
        # Idempotency: re-handling the same ticket (e.g. a second demo run
        # on a dirty DB) must not promote a second copy of the same fix.
        # Triage already filters out this ticket's own memory, so without
        # this check the Auditor would re-promote identical content under
        # a new id (observed 2026-12-11: two shared memories, same fix).
        if hasattr(self.dp, "list_memories"):
            try:
                for m in self.dp.list_memories(shared_only=True):
                    if m.get("source_ticket") == ticket.id:
                        if hasattr(self.dp, "trace"):
                            self.dp.trace(ticket.id, "auditor", "skip",
                                          f"already shared as {m.get('id')} "
                                          f"(source_ticket={ticket.id}); no duplicate")
                        return m.get("id")
            except Exception:
                pass  # list unavailable (cloud) — fall through and promote
        content = (f"{ticket.subject} — Fix: {ticket.resolution} "
                   f"(verified on {ticket.id})")
        # Loop 3: an LLM-drafted resolution promotes at lower confidence
        # (0.7, not 0.9) — the draft was grounding-checked, but its
        # wording was not written by the verified rule path.
        confidence = 0.7 if ticket.llm_used else 0.9
        mid = self.dp.memory_add(content, agent="auditor", kind="fix",
                                 source_ticket=ticket.id, confidence=confidence)
        if hasattr(self.dp, "memory_promote"):
            self.dp.memory_promote(mid)
        if hasattr(self.dp, "trace"):
            self.dp.trace(ticket.id, "auditor", "promote",
                          f"memory {mid} shared (confidence {confidence}"
                          f"{', llm-drafted' if ticket.llm_used else ''})")
        # v0.2: persist a versioned resolution report as a datapack
        # artifact, so a later agent can read the full fix back whole
        # (knowledge search returns slices; artifacts return the file).
        # Artifact failure must never lose the promotion above.
        if hasattr(self.dp, "artifact_put"):
            try:
                ticket.artifact_id = self.dp.artifact_put(
                    f"resolution-{ticket.id}.md",
                    f"# Resolution {ticket.id}\n\n- Subject: {ticket.subject}\n"
                    f"- Category: {ticket.category}\n- Status: {ticket.status}\n"
                    f"- Reused memory: {ticket.reused_memory_id or 'none (runbook)'}\n"
                    f"- Shared memory id: {mid}\n- Confidence: {confidence}\n"
                    f"- LLM-drafted: {'yes' if ticket.llm_used else 'no'}\n\n"
                    f"## Fix\n\n{ticket.resolution}\n")
            except Exception:
                ticket.artifact_id = None
        return mid

    def handle(self, ticket: Ticket) -> Ticket:
        self.seed()
        self.tickets[ticket.id] = ticket
        if hasattr(self.dp, "conversation_create"):
            conv = self.dp.conversation_create(ticket.id)
            ticket.conversation_id = conv
            self.dp.conversation_add_message(conv, "user", "customer", ticket.text())
        tri = self.triage(ticket)
        self.resolve(ticket, tri)
        self.audit(ticket)
        # Save the agent's reply as the conversation's assistant turn so
        # Meko can extract durable facts from the full exchange.
        if ticket.conversation_id and hasattr(self.dp, "conversation_add_message"):
            try:
                self.dp.conversation_add_message(
                    ticket.conversation_id, "assistant", "resolver", ticket.resolution)
            except Exception:
                pass
        # Persist the ticket (local backend) so metrics survive restarts.
        if hasattr(self.dp, "save_ticket"):
            try:
                self.dp.save_ticket({
                    "id": ticket.id, "user": ticket.user, "subject": ticket.subject,
                    "body": ticket.body, "category": ticket.category,
                    "status": ticket.status, "resolution": ticket.resolution,
                    "reused_memory_id": ticket.reused_memory_id,
                    "artifact_id": ticket.artifact_id,
                    "tokens_baseline": ticket.tokens_baseline,
                    "tokens_meko": ticket.tokens_meko,
                    "tokens_baseline_bpe": ticket.tokens_baseline_bpe,
                    "tokens_meko_bpe": ticket.tokens_meko_bpe,
                    "tokens_baseline_words": ticket.tokens_baseline_words,
                    "tokens_meko_words": ticket.tokens_meko_words,
                    "llm_used": ticket.llm_used,
                    "llm_tokens_in": ticket.llm_tokens_in,
                    "llm_tokens_out": ticket.llm_tokens_out})
            except Exception:
                pass
        return ticket

    def metrics(self) -> dict:
        done = list(self.tickets.values())
        reused = sum(1 for t in done if t.reused_memory_id)
        saved = sum(max(0, t.tokens_baseline - t.tokens_meko) for t in done)
        base = sum(t.tokens_baseline for t in done)
        # Loop 2: BPE totals over the same tickets (None when tiktoken
        # is not installed, or when any ticket predates BPE tracking).
        bpe_base = [t.tokens_baseline_bpe for t in done]
        bpe_meko = [t.tokens_meko_bpe for t in done]
        if bpe_base and all(v is not None for v in bpe_base + bpe_meko):
            bb, bm = sum(bpe_base), sum(bpe_meko)
            bpe_saved = sum(max(0, a - b) for a, b in zip(bpe_base, bpe_meko))
            bpe = {"tokens_baseline_bpe": bb, "tokens_meko_bpe": bm,
                   "tokens_saved_bpe": bpe_saved,
                   "token_reduction_bpe_pct": round(100 * bpe_saved / bb, 1) if bb else 0.0}
        else:
            bpe = {"tokens_baseline_bpe": None, "tokens_meko_bpe": None,
                   "tokens_saved_bpe": None, "token_reduction_bpe_pct": None}
        out = {"tickets": len(done),
                "resolved": sum(1 for t in done if t.status == "resolved"),
                "resolved_rate_pct": round(100 * sum(1 for t in done if t.status == "resolved") / len(done), 1) if done else 0.0,
                "reused_memory": reused,
                "reuse_rate_pct": round(100 * reused / len(done), 1) if done else 0.0,
                "tokens_baseline": base,
                "tokens_meko": sum(t.tokens_meko for t in done),
                "tokens_saved": saved,
                "token_reduction_pct": round(100 * saved / base, 1) if base else 0.0,
                # Word estimator, per ticket (replaces the old final-state
                # proxy in the benchmark — same slices, same tickets).
                "tokens_baseline_words": sum(t.tokens_baseline_words for t in done),
                "tokens_meko_words": sum(t.tokens_meko_words for t in done),
                "token_reduction_words_pct": round(
                    100 * sum(max(0, t.tokens_baseline_words - t.tokens_meko_words) for t in done)
                    / sum(t.tokens_baseline_words for t in done), 1)
                if sum(t.tokens_baseline_words for t in done) else 0.0,
                # Loop 3: LLM spend, kept separate from the Track 08
                # headline (see app/llm.py). A drafted reply costs
                # output tokens; folding it in would hide that cost.
                "llm_drafted": sum(1 for t in done if t.llm_used),
                "llm_tokens": sum(t.llm_tokens_in + t.llm_tokens_out for t in done)}
        out.update(bpe)
        return out
