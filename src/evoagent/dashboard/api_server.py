"""Local read-only JSON API + static host for the EvoAgent research dashboard.

Standard library only. Safety properties are structural, not conventional:

  * GET is the only method accepted; every other method returns 405 with Allow: GET.
  * Artifacts come from an allowlisted discovery set; a request id is matched
    against that set and never joined onto a filesystem path.
  * Static hosting only serves files inside ``frontend/dist`` with a fixed
    extension allowlist, and the resolved path must stay inside that directory.
  * Errors are structured JSON without stack traces.

Run with: ``python -m evoagent.dashboard.api_server`` (serves the built dashboard
at http://127.0.0.1:8765/ when ``frontend/dist`` exists).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Optional

from . import content
from .registry import ExperimentRegistry

HOST_DEFAULT = "127.0.0.1"
PORT_DEFAULT = 8765

REPOSITORY_ROOT = pathlib.Path(__file__).resolve().parents[3]
FRONTEND_DIST = REPOSITORY_ROOT / "frontend" / "dist"
STATIC_EXTENSIONS = {".html", ".js", ".css", ".svg", ".png", ".ico", ".json", ".map", ".woff2"}

_REGISTRY: Optional[ExperimentRegistry] = None


def _registry() -> ExperimentRegistry:
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = ExperimentRegistry()
    return _REGISTRY


class JSONResponder:
    @staticmethod
    def ok(data: Any) -> bytes:
        return json.dumps(data, ensure_ascii=False).encode("utf-8")

    @staticmethod
    def error(status: int, message: str, code: str = None) -> bytes:
        payload = {"error": message}
        if code:
            payload["code"] = code
        return json.dumps(payload, ensure_ascii=False).encode("utf-8")


class ReadOnlyAPIHandler(BaseHTTPRequestHandler):
    # Read-only: only GET allowed.
    ALLOWED_METHODS = {"GET"}

    def log_message(self, format, *args):
        pass

    # -- response helpers --------------------------------------------------

    def _send_json(self, status: int, body_bytes: bytes, content_type="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body_bytes)))
        self.send_header("X-Read-Only", "true")
        # Local, credential-free GET API: allow the Vite dev server to read it.
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body_bytes)

    def _send_bytes(self, status: int, body: bytes, content_type: str):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Read-Only", "true")
        self.end_headers()
        self.wfile.write(body)

    def _not_found_json(self, message="Not found", code="not_found"):
        self._send_json(404, JSONResponder.error(404, message, code))

    # -- routing -----------------------------------------------------------

    def do_GET(self):
        try:
            parsed = urllib.parse.urlparse(self.path)
            path = urllib.parse.unquote(parsed.path)
            if not path or not path.startswith("/"):
                self._send_json(400, JSONResponder.error(400, "Malformed URL", "bad_request"))
                return

            segments = [s for s in path.split("/") if s != ""]
            if segments and segments[0] == "api":
                self._route_api(segments[1:], path)
                return
            if segments and segments[0] == "experiments":
                # Legacy routes kept so older notes and clients keep working.
                self._route_experiments(segments[1:])
                return
            if len(segments) == 1 and segments[0] == "health":
                self._handle_health()
                return
            self._route_static(path)
        except Exception:
            # Never expose stack traces; generic safe error.
            self._send_json(500, JSONResponder.error(500, "Internal server error", "server_error"))

    def _route_api(self, segments: list[str], raw_path: str):
        if not segments:
            self._not_found_json()
            return
        head = segments[0]
        if head == "health" and len(segments) == 1:
            self._handle_health()
        elif head == "summary" and len(segments) == 1:
            self._handle_summary()
        elif head == "experiments" and len(segments) == 1:
            self._handle_list()
        elif head == "experiments" and len(segments) == 2:
            self._handle_detail(segments[1])
        elif head == "research-questions" and len(segments) == 1:
            self._handle_research_questions()
        elif head == "evidence" and len(segments) == 1:
            self._handle_evidence()
        elif head == "limitations" and len(segments) == 1:
            self._handle_limitations()
        elif head == "case-study" and len(segments) == 1:
            self._handle_case_study()
        elif head == "router" and len(segments) == 1:
            self._handle_router()
        elif head == "system" and len(segments) == 1:
            self._handle_system()
        else:
            self._not_found_json()

    def _route_experiments(self, segments: list[str]):
        if not segments:
            self._handle_list()
        elif len(segments) == 1:
            self._handle_detail(segments[0])
        else:
            self._not_found_json()

    # -- API handlers ------------------------------------------------------

    def _handle_health(self):
        self._send_json(
            200,
            JSONResponder.ok(
                {
                    "status": "ok",
                    "service": "evoagent-dashboard-api",
                    "read_only": True,
                    "version": content.build_system()["version"],
                    "methods": ["GET"],
                    "note": "Local read-only research dashboard; not production-secure.",
                }
            ),
        )

    def _handle_summary(self):
        try:
            summary = content.build_summary(_registry())
            self._send_json(200, JSONResponder.ok(summary))
        except Exception:
            self._send_json(500, JSONResponder.error(500, "Failed to build summary", "summary_error"))

    def _handle_list(self):
        try:
            experiments = _registry().discover_summaries()
            self._send_json(
                200,
                JSONResponder.ok(
                    {
                        "experiments": experiments,
                        "count": len(experiments),
                        "read_only": True,
                    }
                ),
            )
        except Exception:
            self._send_json(500, JSONResponder.error(500, "Failed to list experiments", "list_error"))

    def _handle_detail(self, experiment_id: str):
        # Ids are matched against the discovered set; request input is never a path.
        if not experiment_id or "/" in experiment_id or "\\" in experiment_id or ".." in experiment_id:
            self._send_json(400, JSONResponder.error(400, "Invalid experiment ID", "invalid_id"))
            return
        record = _registry().get(experiment_id)
        if record is None:
            self._not_found_json("Unknown experiment ID", "unknown_id")
            return
        payload = dict(record)
        payload["read_only"] = True
        payload["available"] = True
        payload["status_note"] = content.note_for(payload.get("experiment", ""))
        self._send_json(200, JSONResponder.ok(payload))

    def _handle_research_questions(self):
        try:
            self._send_json(200, JSONResponder.ok(content.build_research_questions(_registry())))
        except Exception:
            self._send_json(
                500, JSONResponder.error(500, "Failed to build research questions", "rq_error")
            )

    def _handle_evidence(self):
        try:
            self._send_json(200, JSONResponder.ok(content.build_evidence(_registry())))
        except Exception:
            self._send_json(500, JSONResponder.error(500, "Failed to build evidence", "evidence_error"))

    def _handle_limitations(self):
        self._send_json(200, JSONResponder.ok(content.build_limitations()))

    def _handle_case_study(self):
        try:
            self._send_json(200, JSONResponder.ok(content.build_case_study()))
        except Exception:
            self._send_json(
                500, JSONResponder.error(500, "Failed to build case study", "case_study_error")
            )

    def _handle_router(self):
        try:
            self._send_json(200, JSONResponder.ok(content.build_router()))
        except Exception:
            self._send_json(
                500, JSONResponder.error(500, "Failed to build router view", "router_error")
            )

    def _handle_system(self):
        self._send_json(200, JSONResponder.ok(content.build_system()))

    # -- static hosting ----------------------------------------------------

    def _route_static(self, path: str):
        relative = path.lstrip("/")
        if relative == "":
            relative = "index.html"
        candidate = (FRONTEND_DIST / relative).resolve()
        try:
            candidate.relative_to(FRONTEND_DIST.resolve())
        except ValueError:
            self._not_found_json("Not found", "not_found")
            return
        if not candidate.is_file() or candidate.suffix.lower() not in STATIC_EXTENSIONS:
            # Unknown route: fall back to the SPA entry point so deep links work
            # after a client-side navigation refresh.
            entry = FRONTEND_DIST / "index.html"
            if entry.is_file() and _wants_html(path):
                self._send_bytes(200, entry.read_bytes(), "text/html; charset=utf-8")
                return
            self._not_found_json("Dashboard bundle not built. Run: npm --prefix frontend run build",
                                 "bundle_missing")
            return
        self._send_bytes(200, candidate.read_bytes(), _content_type(candidate.suffix))

    # -- unsupported methods ----------------------------------------------

    def do_POST(self):
        self._method_not_allowed()

    def do_PUT(self):
        self._method_not_allowed()

    def do_PATCH(self):
        self._method_not_allowed()

    def do_DELETE(self):
        self._method_not_allowed()

    def do_HEAD(self):
        self._method_not_allowed()

    def do_OPTIONS(self):
        self._method_not_allowed()

    def _method_not_allowed(self):
        self.send_response(405)
        self.send_header("Content-Type", "application/json")
        self.send_header("Allow", "GET")
        self.send_header("X-Read-Only", "true")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET")
        self.end_headers()
        self.wfile.write(JSONResponder.error(405, "Method not allowed; only GET is supported.", "method_not_allowed"))


def _wants_html(path: str) -> bool:
    return not pathlib.PurePosixPath(path).suffix


def _content_type(suffix: str) -> str:
    return {
        ".html": "text/html; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".json": "application/json",
        ".svg": "image/svg+xml",
        ".png": "image/png",
        ".ico": "image/x-icon",
        ".map": "application/json",
        ".woff2": "font/woff2",
    }.get(suffix.lower(), "application/octet-stream")


def run_server(host=HOST_DEFAULT, port=PORT_DEFAULT):
    server = HTTPServer((host, port), ReadOnlyAPIHandler)
    server.allow_reuse_address = True
    return server


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m evoagent.dashboard.api_server",
        description="Serve the read-only EvoAgent research dashboard (API + built frontend).",
    )
    parser.add_argument("--host", default=HOST_DEFAULT, help="bind address (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=PORT_DEFAULT, help="port (default 8765)")
    args = parser.parse_args(argv)

    server = run_server(args.host, args.port)
    bundle = "served" if (FRONTEND_DIST / "index.html").is_file() else "missing (npm --prefix frontend run build)"
    print(f"EvoAgent read-only dashboard: http://{args.host}:{args.port}/")
    print(f"  API      : /api/health, /api/summary, /api/experiments, "
          f"/api/research-questions, /api/evidence, /api/limitations, /api/system")
    print(f"  Frontend : {bundle}")
    print("  Methods  : GET only (read-only)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
