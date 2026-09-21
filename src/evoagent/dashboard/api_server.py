"""Stage 2 — Lightweight local read-only API service (standard library only)."""
import json
import urllib.parse
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Any

from .registry import ExperimentRegistry
from .result_loader import ResultLoader


HOST_DEFAULT = "127.0.0.1"
PORT_DEFAULT = 8765
MAX_BODY = 1024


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
    registry = ExperimentRegistry()
    loader = ResultLoader()

    # Read-only: only GET allowed
    ALLOWED_METHODS = {"GET"}

    # No logging noise; suppress default output
    def log_message(self, format, *args):
        pass

    def _send_json(self, status: int, body_bytes: bytes, content_type="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body_bytes)))
        self.send_header("X-Read-Only", "true")
        self.end_headers()
        self.wfile.write(body_bytes)

    def do_GET(self):
        try:
            parsed = urllib.parse.urlparse(self.path)
            path = urllib.parse.unquote(parsed.path)
            # Reject empty or malformed
            if not path or not path.startswith("/"):
                self._send_json(400, JSONResponder.error(400, "Malformed URL", "bad_request"))
                return

            # Route parsing (no arbitrary file access)
            segments = [s for s in path.split("/") if s != ""]

            # Health / status
            if len(segments) == 1 and segments[0] == "health":
                self._handle_health()
                return

            # Experiment listing
            if len(segments) == 1 and segments[0] == "experiments":
                self._handle_list()
                return

            # Experiment detail — only synthetic experiment IDs from registry
            if len(segments) == 2 and segments[0] == "experiments":
                exp_id = segments[1]
                self._handle_detail(exp_id)
                return

            # Optional metadata / result summary (only if supported cleanly)
            if len(segments) == 3 and segments[0] == "experiments" and segments[2] == "summary":
                exp_id = segments[1]
                self._handle_summary(exp_id)
                return

            # Unknown route
            self._send_json(404, JSONResponder.error(404, "Not found", "not_found"))
        except Exception:
            # Never expose stack traces; generic safe error
            self._send_json(500, JSONResponder.error(500, "Internal server error", "server_error"))

    def _handle_health(self):
        self._send_json(200, JSONResponder.ok({
            "status": "ok",
            "service": "evoagent-dashboard-api",
            "read_only": True,
            "version": "stage2",
            "note": "Local development service only; not production-secure.",
        }))

    def _handle_list(self):
        try:
            experiments = self.registry.discover()
            # Do not expose filesystem paths; only validated registry metadata
            for e in experiments:
                e.pop("filename", None)  # safety: don't ship internal filenames
            self._send_json(200, JSONResponder.ok({
                "experiments": experiments,
                "count": len(experiments),
                "read_only": True,
            }))
        except Exception:
            self._send_json(500, JSONResponder.error(500, "Failed to list experiments", "list_error"))

    def _handle_detail(self, exp_id: str):
        # Reject traversal / absolute / path-ish inputs
        if not exp_id or "/" in exp_id or "\\" in exp_id or ".." in exp_id or exp_id.startswith("/"):
            self._send_json(400, JSONResponder.error(400, "Invalid experiment ID", "invalid_id"))
            return
        # Only accept IDs that exist in registry (do not construct files from input)
        try:
            registry_items = self.registry.discover()
            valid_ids = {item.get("id") for item in registry_items}
        except Exception:
            valid_ids = set()
        if exp_id not in valid_ids:
            self._send_json(404, JSONResponder.error(404, "Unknown experiment ID", "unknown_id"))
            return
        try:
            data = self.loader.load(exp_id + ".json")
            # Honest handling: do not invent missing fields
            result = {
                "id": exp_id,
                "read_only": True,
                "available": isinstance(data, dict),
                "status": "available" if isinstance(data, dict) else "invalid",
                "keys": list(data.keys())[:10] if isinstance(data, dict) else [],
                "note": "Phase 8 artifacts labeled incomplete_real_llm_required.",
            }
            # Only include a limited data summary; never full unbounded payload
            if isinstance(data, dict):
                # Keep it bounded; do not expose arbitrary deep fields
                safe_summary = {}
                for k in list(data.keys())[:8]:
                    v = data[k]
                    if isinstance(v, (str, int, float, bool, type(None))):
                        safe_summary[k] = v
                    elif isinstance(v, (list, dict)):
                        # Cap nested size
                        safe_summary[k] = "<nested>" if isinstance(v, dict) else f"<{len(v)} items>"
                result["summary"] = safe_summary
            self._send_json(200, JSONResponder.ok(result))
        except FileNotFoundError:
            self._send_json(404, JSONResponder.error(404, "Result file not found", "file_missing"))
        except ValueError as ve:
            self._send_json(400, JSONResponder.error(400, str(ve), "load_error"))
        except Exception:
            self._send_json(500, JSONResponder.error(500, "Failed to load experiment", "load_error"))

    def _handle_summary(self, exp_id: str):
        # Clean metadata-only endpoint; only if supported cleanly
        if not exp_id or "/" in exp_id or "\\" in exp_id or ".." in exp_id or exp_id.startswith("/"):
            self._send_json(400, JSONResponder.error(400, "Invalid experiment ID", "invalid_id"))
            return
        try:
            registry_items = self.registry.discover()
            valid_ids = {item.get("id") for item in registry_items}
        except Exception:
            valid_ids = set()
        if exp_id not in valid_ids:
            self._send_json(404, JSONResponder.error(404, "Unknown experiment ID", "unknown_id"))
            return
        self._send_json(200, JSONResponder.ok({
            "id": exp_id,
            "read_only": True,
            "note": "Summary endpoint exposes only registry metadata; result data requires /experiments/{id}.",
            "status": "supported",
        }))

    # Reject unsupported methods explicitly
    def do_POST(self): self._method_not_allowed()
    def do_PUT(self): self._method_not_allowed()
    def do_PATCH(self): self._method_not_allowed()
    def do_DELETE(self): self._method_not_allowed()
    def do_HEAD(self): self._method_not_allowed()
    def do_OPTIONS(self): self._method_not_allowed()

    def _method_not_allowed(self):
        self.send_response(405)
        self.send_header("Content-Type", "application/json")
        self.send_header("Allow", "GET")
        self.send_header("X-Read-Only", "true")
        self.end_headers()
        body = JSONResponder.error(405, "Method not allowed; only GET is supported.", "method_not_allowed")
        self.wfile.write(body)


def run_server(host=HOST_DEFAULT, port=PORT_DEFAULT):
    server = HTTPServer((host, port), ReadOnlyAPIHandler)
    server.allow_reuse_address = True
    return server
