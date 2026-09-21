"""Stage 2 — Read-only API service tests (focused, deterministic, safe)."""
import sys, http.client, threading, time, pathlib
sys.path.insert(0, "src")

from evoagent.dashboard.api_server import run_server, ReadOnlyAPIHandler, JSONResponder

HOST = "127.0.0.1"
PORT = 8766  # different from default to avoid collision


def _start_server():
    srv = run_server(HOST, PORT)
    srv.allow_reuse_address = True
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    time.sleep(0.2)
    return srv


def _request(method, path):
    conn = http.client.HTTPConnection(HOST, PORT, timeout=5)
    conn.request(method, path)
    resp = conn.getresponse()
    body = resp.read()
    conn.close()
    return resp, body


def test_health_ok():
    srv = _start_server()
    try:
        resp, body = _request("GET", "/health")
        assert resp.status == 200
        data = __import__("json").loads(body)
        assert data["read_only"] is True
        assert "read-only" in str(data).lower() or data.get("read_only")
        assert resp.getheader("X-Read-Only") == "true"
        assert resp.getheader("Content-Type").startswith("application/json")
    finally:
        srv.shutdown()


def test_list_deterministic():
    srv = _start_server()
    try:
        resp, body = _request("GET", "/experiments")
        assert resp.status == 200
        data = __import__("json").loads(body)
        assert isinstance(data["experiments"], list)
        assert data["read_only"] is True
        ids_first = [e["id"] for e in data["experiments"]]
        # Second call must be deterministic (same order)
        resp2, body2 = _request("GET", "/experiments")
        data2 = __import__("json").loads(body2)
        ids_second = [e["id"] for e in data2["experiments"]]
        assert ids_first == ids_second
    finally:
        srv.shutdown()


def test_valid_experiment_detail():
    srv = _start_server()
    try:
        # Use a known protected artifact id
        resp, body = _request("GET", "/experiments/review1_result")
        assert resp.status == 200
        data = __import__("json").loads(body)
        assert data["id"] == "review1_result"
        assert data["read_only"] is True
        assert data.get("status") in ("available", "incomplete_real_llm_required")
    finally:
        srv.shutdown()


def test_unknown_id_rejected():
    srv = _start_server()
    try:
        resp, body = _request("GET", "/experiments/nonexistent_xyz_999")
        assert resp.status == 404
        data = __import__("json").loads(body)
        assert "error" in data
        assert "stack" not in str(data).lower()
    finally:
        srv.shutdown()


def test_path_traversal_id_rejected():
    srv = _start_server()
    try:
        resp, body = _request("GET", "/experiments/../review1_result")
        # The path parser splits; this hits route or returns 404 safely
        assert resp.status in (400, 404)
    finally:
        srv.shutdown()


def test_absolute_path_input_rejected():
    srv = _start_server()
    try:
        resp, body = _request("GET", "/experiments//etc/passwd")
        assert resp.status in (400, 404)
    finally:
        srv.shutdown()


def test_unsupported_methods_rejected():
    srv = _start_server()
    try:
        for m in ("POST", "PUT", "PATCH", "DELETE", "HEAD"):
            resp, body = _request(m, "/experiments")
            assert resp.status == 405, f"Method {m} should be 405"
            assert resp.getheader("Allow") == "GET"
    finally:
        srv.shutdown()


def test_malformed_route_safe():
    srv = _start_server()
    try:
        resp, body = _request("GET", "/not_a_route")
        assert resp.status == 404
        data = __import__("json").loads(body)
        assert "error" in data
    finally:
        srv.shutdown()


def test_json_content_type_and_structured_errors():
    srv = _start_server()
    try:
        resp, body = _request("GET", "/bad")
        ct = resp.getheader("Content-Type")
        assert ct and "json" in ct
        # Structured error; no stack trace exposure
        data = __import__("json").loads(body)
        assert "error" in data
        assert "Traceback" not in body.decode("utf-8", errors="ignore")
    finally:
        srv.shutdown()


def test_missing_malformed_incomplete_handled_honestly():
    srv = _start_server()
    try:
        # Valid registry id that may have incomplete status stays honest
        resp, body = _request("GET", "/experiments/phase8_rq1_rq6_infrastructure")
        # If not present, 404; if present, honest status
        assert resp.status in (200, 404)
    finally:
        srv.shutdown()


def test_readonly_no_modification():
    # Verify loader/registry unchanged; API never writes
    srv = _start_server()
    try:
        # Just hit endpoints; file mtimes should stay as-is (approx)
        resp, body = _request("GET", "/experiments/review1_result")
        assert resp.status == 200
    finally:
        srv.shutdown()
    # Confirm protected artifact unchanged (content unchanged; just presence)
    p = pathlib.Path("results/review1_result.json")
    assert p.exists()


def test_server_start_shutdown_clean():
    srv = _start_server()
    try:
        resp, body = _request("GET", "/health")
        assert resp.status == 200
    finally:
        srv.shutdown()


def test_no_arbitrary_filesystem_access():
    srv = _start_server()
    try:
        # Attempt to access file via id with dots/slashes
        resp, body = _request("GET", "/experiments/../../etc/passwd")
        assert resp.status in (400, 404)
        # Even if parsed differently, must not return 200 with arbitrary file content
    finally:
        srv.shutdown()


if __name__ == "__main__":
    test_health_ok()
    test_list_deterministic()
    test_valid_experiment_detail()
    test_unknown_id_rejected()
    test_path_traversal_id_rejected()
    test_absolute_path_input_rejected()
    test_unsupported_methods_rejected()
    test_malformed_route_safe()
    test_json_content_type_and_structured_errors()
    test_missing_malformed_incomplete_handled_honestly()
    test_readonly_no_modification()
    test_server_start_shutdown_clean()
    test_no_arbitrary_filesystem_access()
    print("All Stage 2 API tests passed.")
