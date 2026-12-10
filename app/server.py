"""Stdlib-only web UI + JSON API (v0.2). No dependencies to install.

GET  /                 -> UI
GET  /api/status       -> {mode, datapack_id, backend, meko_configured}
GET  /api/tickets      -> handled tickets
GET  /api/memory       -> shared memories
GET  /api/traces       -> decision traces
GET  /api/metrics      -> token / reuse metrics
GET  /api/seed-tickets -> seeded ticket catalogue
GET  /api/knowledge    -> runbook titles (KB contents are slices, not full docs)
GET  /api/artifacts    -> resolution-report artifacts (local backend)
POST /api/handle       {"ticket_id": "T-103"} or custom
                        {"subject":..., "body":..., "category":..., "user":...}
POST /api/handle-all   -> handle all seeded tickets in order
POST /api/reset        -> fresh datapack (local mode: new empty DB file)
"""
import json
import os
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.agents import RecallDesk, Ticket
from app.knowledge import RUNBOOK, TICKETS
from app.meko_client import get_datapack

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.environ.get("RECALLDESK_DB", os.path.join(BASE, "data", "recalldesk.db"))
LOCK = threading.RLock()  # RLock: handlers nest (do_POST -> handle -> LOCK)


def make_desk(db_path: str = DB):
    return RecallDesk(get_datapack(os.environ.get("MEKO_MODE", "local"), db_path=db_path))


desk = make_desk()
SEED = {t[0]: t for t in TICKETS}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _ticket(self, t):
        return {"id": t.id, "user": t.user, "subject": t.subject,
                "category": t.category, "status": t.status,
                "resolution": t.resolution, "reused_memory_id": t.reused_memory_id,
                "artifact_id": t.artifact_id,
                "tokens_baseline": t.tokens_baseline, "tokens_meko": t.tokens_meko,
                "tokens_baseline_bpe": t.tokens_baseline_bpe,
                "tokens_meko_bpe": t.tokens_meko_bpe,
                "tokens_baseline_words": t.tokens_baseline_words,
                "tokens_meko_words": t.tokens_meko_words}

    def _status(self):
        mode = os.environ.get("MEKO_MODE", "local")
        return {"mode": mode,
                "backend": type(desk.dp).__name__,
                "datapack_id": getattr(desk.dp, "datapack_id", "recalldesk"),
                "meko_configured": bool(os.environ.get("MEKO_API_KEY")),
                "version": "0.2"}

    def do_GET(self):
        # Serialize all DB access: LocalDatapack shares one sqlite3
        # connection across handler threads (check_same_thread=False).
        with LOCK:
            self._do_get()

    def _do_get(self):
        p = urlparse(self.path).path
        try:
            if p == "/":
                with open(os.path.join(BASE, "app", "static", "index.html"), "rb") as f:
                    body = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            elif p == "/api/status":
                self._json(self._status())
            elif p == "/api/tickets":
                self._json([self._ticket(t) for t in desk.tickets.values()])
            elif p == "/api/memory":
                self._json(desk.dp.list_memories(shared_only=True))
            elif p == "/api/traces":
                self._json(desk.dp.list_traces())
            elif p == "/api/metrics":
                self._json(desk.metrics())
            elif p == "/api/knowledge":
                self._json([{"title": title, "body_preview": body[:120]} for title, body in RUNBOOK])
            elif p == "/api/artifacts":
                fn = getattr(desk.dp, "list_artifacts", None)
                self._json(fn() if fn else [])
            elif p == "/api/seed-tickets":
                self._json([{"id": t[0], "user": t[1], "subject": t[2],
                             "body": t[3], "category": t[4]} for t in TICKETS])
            else:
                self._json({"error": "not found"}, 404)
        except Exception as e:  # never hang the UI on a backend error
            self._json({"error": f"{type(e).__name__}: {e}"}, 500)

    def _read_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        try:
            return json.loads(raw or b"{}")
        except json.JSONDecodeError:
            return {}

    def do_POST(self):
        with LOCK:
            self._do_post()

    def _do_post(self):
        p = urlparse(self.path).path
        try:
            if p == "/api/reset":
                if os.environ.get("MEKO_MODE", "local") != "local":
                    return self._json({"error": "reset is local-mode only; "
                                       "in cloud mode clear the datapack in the Meko portal"}, 400)
                with LOCK:
                    global desk
                    try:
                        desk.dp.db.close()
                    except Exception:
                        pass
                    if os.path.exists(DB):
                        os.remove(DB)
                    desk = make_desk()
                return self._json({"ok": True, "status": self._status()})
            if p == "/api/handle-all":
                with LOCK:
                    out = [self._ticket(desk.handle(Ticket(*row))) for row in TICKETS]
                return self._json(out)
            if p != "/api/handle":
                return self._json({"error": "not found"}, 404)
            data = self._read_json()
            with LOCK:
                row = SEED.get(data.get("ticket_id", ""))
                if row:
                    ticket = desk.handle(Ticket(*row))
                elif data.get("subject") and data.get("body"):
                    tid = f"C-{uuid.uuid4().hex[:6].upper()}"
                    ticket = desk.handle(Ticket(
                        tid, data.get("user") or "web@example.com",
                        data["subject"], data["body"],
                        data.get("category") or "general"))
                else:
                    return self._json({"error": "provide ticket_id or subject+body"}, 400)
            self._json(self._ticket(ticket))
        except Exception as e:
            self._json({"error": f"{type(e).__name__}: {e}"}, 500)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8080"))
    print(f"RecallDesk v0.2 on http://127.0.0.1:{port}  (MEKO_MODE={os.environ.get('MEKO_MODE','local')})")
    ThreadingHTTPServer.daemon_threads = True
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
