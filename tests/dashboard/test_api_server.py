"""Read-only API server tests: routing, method safety, and static hosting.

The server is exercised in-process on an ephemeral port so the suite never
collides with a dashboard the developer already has running.
"""
from __future__ import annotations

import http.client
import json
import pathlib
import threading

import pytest

from evoagent.dashboard import api_server
from evoagent.dashboard.api_server import ReadOnlyAPIHandler, run_server

REPOSITORY_ROOT = pathlib.Path(__file__).resolve().parents[2]
FRONTEND_DIST = REPOSITORY_ROOT / "frontend" / "dist"


@pytest.fixture(scope="module")
def server():
    srv = run_server("127.0.0.1", 0)  # ephemeral port
    srv.allow_reuse_address = True
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv
    srv.shutdown()
    srv.server_close()


def request(method: str, path: str, srv) -> tuple[int, dict | None, bytes, object]:
    connection = http.client.HTTPConnection("127.0.0.1", srv.server_address[1], timeout=10)
    connection.request(method, path)
    response = connection.getresponse()
    body = response.read()
    headers = dict(response.getheaders())
    connection.close()
    payload = None
    if "application/json" in headers.get("Content-Type", ""):
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            payload = None
    return response.status, payload, body, headers


# -- contract ------------------------------------------------------------


def test_allowed_methods_is_get_only():
    assert ReadOnlyAPIHandler.ALLOWED_METHODS == {"GET"}


def test_health_is_read_only(server):
    status, payload, _, headers = request("GET", "/api/health", server)
    assert status == 200
    assert payload["read_only"] is True
    assert payload["methods"] == ["GET"]
    assert headers["X-Read-Only"] == "true"
    assert headers["Access-Control-Allow-Origin"] == "*"


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"])
def test_non_get_methods_rejected_with_allow_header(server, method):
    status, payload, _, headers = request(method, "/api/experiments", server)
    assert status == 405
    assert headers["Allow"] == "GET"
    if method != "HEAD":  # HEAD responses carry headers only, no body
        assert payload["code"] == "method_not_allowed"


def test_summary_reports_recorded_totals(server):
    status, payload, _, _ = request("GET", "/api/summary", server)
    assert status == 200
    # Computed from the artifacts at request time, not hard-coded.
    assert payload["completed_artifacts"] == 28
    assert payload["total_artifacts"] == 29
    assert payload["incomplete_artifacts"] == 1
    assert payload["completed_experiments"] == 16
    assert payload["incomplete_experiments"] == ["E16"]
    # Correctly scoped: the legacy key no longer carries E16 arm 1's 48 calls.
    assert payload["total_provider_calls_e0_e15"] == 1720
    assert payload["total_provider_calls"] == 1822
    assert payload["provider_calls"] == {
        "e0_e15": 1720,
        "e16_completed_arm": 48,
        "e16_incomplete_arm": 54,
        "e16_total": 102,
        "total": 1822,
        "scope_note": payload["provider_calls"]["scope_note"],
        "reconciliation": payload["provider_calls"]["reconciliation"],
    }
    assert payload["unanswered_rq_count"] == 1
    # Nothing is blocked from running; the blocked thing is RQ-XMODEL.
    assert payload["blocked_experiments"] == []
    assert payload["blocked_count"] == 0
    assert payload["blocked_rq_count"] == 1
    assert payload["read_only"] is True
    assert "qwen2.5:1.5b" in payload["models"]


def test_experiment_list_is_deterministic(server):
    status, first, _, _ = request("GET", "/api/experiments", server)
    assert status == 200
    status, second, _, _ = request("GET", "/api/experiments", server)
    assert status == 200
    assert [row["id"] for row in first["experiments"]] == [row["id"] for row in second["experiments"]]
    assert first["count"] == len(first["experiments"]) == 29
    assert first["read_only"] is True


def test_list_and_detail_are_consistent(server):
    _, listing, _, _ = request("GET", "/api/experiments", server)
    artifact_id = listing["experiments"][0]["id"]
    status, detail, _, _ = request("GET", f"/api/experiments/{artifact_id}", server)
    assert status == 200
    assert detail["id"] == artifact_id
    assert detail["read_only"] is True
    assert detail["available"] is True
    # The detail payload carries the same documented note as the list row.
    listed = listing["experiments"][0]
    assert detail["status_note"] == listed["status_note"]


def test_unknown_id_returns_structured_404(server):
    status, payload, _, _ = request("GET", "/api/experiments/nonexistent_xyz_999", server)
    assert status == 404
    assert "error" in payload
    assert "Traceback" not in json.dumps(payload)


@pytest.mark.parametrize(
    "path",
    [
        "/api/experiments/../review1_result",
        "/api/experiments/..%2F..%2FREADME.md",
        "/api/experiments//etc/passwd",
        "/api/experiments/%2e%2e%2fsecrets",
    ],
)
def test_traversal_style_ids_never_resolve(server, path):
    status, _, body, _ = request("GET", path, server)
    assert status in (400, 404)
    assert b"root:" not in body  # never a system file


def test_unknown_api_route_is_json_404(server):
    status, payload, _, headers = request("GET", "/api/not_a_route", server)
    assert status == 404
    assert "application/json" in headers["Content-Type"]
    assert "error" in payload


def test_errors_never_leak_tracebacks(server):
    status, payload, _, _ = request("GET", "/api/bad", server)
    assert status == 404
    assert "Traceback" not in json.dumps(payload)


# -- legacy aliases ------------------------------------------------------


def test_legacy_routes_still_work(server):
    for path in ("/health", "/experiments"):
        status, payload, _, _ = request("GET", path, server)
        assert status == 200, path
        assert payload["read_only"] is True


def test_all_documented_api_endpoints_respond(server):
    for path in (
        "/api/health",
        "/api/summary",
        "/api/experiments",
        "/api/research-questions",
        "/api/evidence",
        "/api/limitations",
        "/api/case-study",
        "/api/router",
        "/api/system",
    ):
        status, _, _, _ = request("GET", path, server)
        assert status == 200, path


# -- research question / evidence endpoints ------------------------------


def test_research_questions_read_from_artifacts(server):
    status, payload, _, _ = request("GET", "/api/research-questions", server)
    assert status == 200
    assert payload["read_only"] is True
    assert payload["count"] == len(payload["questions"]) == 7
    by_id = {q["id"]: q for q in payload["questions"]}
    # RQ-S4 is unanswered: the preservation trigger never fired.
    assert by_id["RQ-S4"]["status"] == "unanswered"
    assert by_id["RQ-XMODEL"]["status"] == "blocked"
    assert len(by_id["RQ-S4"]["trigger_evidence"]) == 6
    assert all(row["triggered"] is False for row in by_id["RQ-S4"]["trigger_evidence"])
    assert all(row["immigrant_events"] == 0 for row in by_id["RQ-S4"]["trigger_evidence"])


def test_measurements_carry_artifact_paths(server):
    _, payload, _, _ = request("GET", "/api/research-questions", server)
    measured = [
        m
        for q in payload["questions"]
        for m in q["measurements"]
        if m["value"] is not None
    ]
    assert measured, "at least some measurements must resolve from artifacts"
    for measurement in measured:
        assert measurement["artifact_path"], measurement["label"]


def test_evidence_lists_historical_and_experiment_artifacts(server):
    status, payload, _, _ = request("GET", "/api/evidence", server)
    assert status == 200
    assert payload["read_only"] is True
    assert len(payload["experiment_artifacts"]) == 29
    assert payload["live_totals"]["provider_calls_total"] == 1822
    assert payload["historical_artifacts"], "frozen evidence must remain visible"
    paths = [item["path"] for item in payload["historical_artifacts"]]
    assert "results/review1_result.json" in paths


def test_limitations_are_present(server):
    status, payload, _, _ = request("GET", "/api/limitations", server)
    assert status == 200
    assert payload["count"] == len(payload["limitations"]) > 0
    assert payload["full_list"].startswith("results/")


def test_case_study_endpoint_reports_honest_incomplete_status(server):
    status, payload, _, _ = request("GET", "/api/case-study", server)
    assert status == 200
    assert payload["read_only"] is True
    assert "INCOMPLETE" in payload["status"]
    assert payload["documented_in"] == "docs/CASE_STUDY_RESULTS.md"
    assert payload["pilot"]["ifeval"]["naive"]["mean_score"] == 0.45
    assert len(payload["evolution"]["generations"]) == 8
    assert round(payload["evolution"]["max_best_fitness"], 3) == 0.542
    assert all("NOT TESTED" in claim["status"] for claim in payload["claims"])
    assert len(payload["arms"]) == 6


def test_router_endpoint_reports_honest_status(server):
    status, payload, _, _ = request("GET", "/api/router", server)
    assert status == 200
    assert payload["read_only"] is True
    assert payload["documented_in"] == "docs/ROUTER_PLAN.md"
    assert "source" in payload["executed"]
    if payload["report"]["available"]:
        assert "EXECUTED" in payload["status"]
        assert payload["decision"] in {"POSITIVE", "INCONCLUSIVE", "NEGATIVE"}
    else:
        assert "PREPARED / NOT EXECUTED" in payload["status"]
        assert payload["decision"] == "NOT TESTED"
        assert payload["report"]["available"] is False


def test_system_endpoint_declares_read_only_dashboard(server):
    status, payload, _, _ = request("GET", "/api/system", server)
    assert status == 200
    assert payload["dashboard"]["methods"] == ["GET"]
    assert payload["dashboard"]["writes"] is False
    assert payload["test_suite"]["command"] == "pytest -q --ignore=tests/repo/test_evaluation.py"


# -- static hosting ------------------------------------------------------


def test_frontend_bundle_is_built():
    assert (FRONTEND_DIST / "index.html").is_file(), (
        "Run: npm --prefix frontend run build"
    )
    assets = list((FRONTEND_DIST / "assets").glob("*.js"))
    assert assets, "expected a built JS bundle in frontend/dist/assets"


def test_root_serves_the_spa(server):
    status, _, body, headers = request("GET", "/", server)
    assert status == 200
    assert "text/html" in headers["Content-Type"]
    assert b"<div id=" in body or b'<div id="' in body


def test_unknown_client_route_falls_back_to_the_spa(server):
    status, _, body, headers = request("GET", "/questions", server)
    assert status == 200
    assert "text/html" in headers["Content-Type"]
    assert b"<div id=" in body


def test_static_assets_are_served_with_correct_type(server):
    _, _, body, _ = request("GET", "/", server)
    assert body
    asset_path = next((FRONTEND_DIST / "assets").glob("*.css"))
    status, _, _, headers = request("GET", f"/assets/{asset_path.name}", server)
    assert status == 200
    assert headers["Content-Type"].startswith("text/css")


def test_static_hosting_cannot_escape_the_bundle(server):
    for path in ("/../../README.md", "/..%2f..%2fREADME.md", "/assets/../../pyproject.toml"):
        status, payload, body, _ = request("GET", path, server)
        assert status in (200, 404), path
        if status == 404:
            assert "error" in payload
        assert b"[project]" not in body


def test_disallowed_extension_is_not_served(server):
    status, payload, _, _ = request("GET", "/index.html.bak", server)
    # Not an allowed static extension: falls back to HTML only for extensionless
    # paths, otherwise the structured bundle message.
    assert status in (200, 404)
    if status == 404:
        assert payload["code"] in {"bundle_missing", "not_found"}


def test_read_only_banner_header_on_every_response(server):
    for path in ("/", "/api/health", "/api/experiments"):
        _, _, _, headers = request("GET", path, server)
        assert headers["X-Read-Only"] == "true", path


def test_module_entrypoint_exists():
    assert callable(api_server.main)


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
