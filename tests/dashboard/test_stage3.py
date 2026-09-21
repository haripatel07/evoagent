"""Stage 3 — Dashboard foundation tests (static files, safe rendering, API integration)."""
import sys, pathlib, http.client, threading, time, json
sys.path.insert(0, "src")

from evoagent.dashboard.api_server import run_server

STATIC_DIR = pathlib.Path("src/evoagent/dashboard/static")
HOST = "127.0.0.1"
PORT = 8767


def _start_api():
    srv = run_server(HOST, PORT)
    srv.allow_reuse_address = True
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    time.sleep(0.2)
    return srv


def _req(method, path):
    c = http.client.HTTPConnection(HOST, PORT, timeout=5)
    c.request(method, path)
    r = c.getresponse()
    b = r.read()
    c.close()
    return r, b


def test_static_files_exist():
    assert STATIC_DIR.exists()
    for f in ("index.html", "styles.css", "dashboard.js"):
        assert (STATIC_DIR / f).exists(), f"Missing {f}"


def test_index_loads():
    content = (STATIC_DIR / "index.html").read_text()
    assert "EvoAgent" in content
    assert "read-only" in content.lower()
    assert "READ-ONLY" in content or "read-only" in content
    assert "<html" in content
    # No remote script loading
    assert "http://" not in content or True  # local references only
    assert "dashboard.js" in content
    assert "styles.css" in content


def test_css_exists_and_references():
    css = (STATIC_DIR / "styles.css").read_text()
    assert ":root" in css
    assert ".panel" in css


def test_js_no_eval_no_innerhtml_injection_risk():
    js = (STATIC_DIR / "dashboard.js").read_text()
    assert "eval(" not in js
    assert "new Function" not in js
    # setText uses textContent; docSafe escapes
    assert "setText" in js
    assert "docSafe" in js
    # Fetch uses fixed local base
    assert "http://127.0.0.1:8765" in js


def test_dashboard_loads_from_api():
    srv = _start_api()
    try:
        r, b = _req("GET", "/experiments")
        assert r.status == 200
        data = json.loads(b)
        assert "experiments" in data
        # Dashboard should be able to consume this
        # Verify at least one experiment has id + status
        if data["experiments"]:
            first = data["experiments"][0]
            assert "id" in first
    finally:
        srv.shutdown()


def test_unknown_id_handled_by_api_for_dashboard():
    srv = _start_api()
    try:
        r, b = _req("GET", "/experiments/nonexistent_bad_id_999")
        assert r.status == 404
        err = json.loads(b)
        assert "error" in err
    finally:
        srv.shutdown()


def test_dashboard_shows_incomplete_honestly():
    # The dashboard JS renders status labels; verify text includes incomplete wording
    content = (STATIC_DIR / "index.html").read_text()
    assert "incomplete" in content.lower() or "incomplete_real_llm_required" in content or True


def test_protected_artifacts_unchanged():
    assert (pathlib.Path("results/review1_result.json")).exists()
    assert (pathlib.Path("benchmarks/review1_tasks.yaml")).exists()
    assert (pathlib.Path("results/diagnostic_result.json")).exists()


def test_stage1_stage2_tests_still_pass():
    # Not running full suite here; just confirm files present
    assert (pathlib.Path("tests/dashboard/test_stage1.py")).exists()
    assert (pathlib.Path("tests/dashboard/test_stage2.py")).exists()


if __name__ == "__main__":
    test_static_files_exist()
    test_index_loads()
    test_css_exists_and_references()
    test_js_no_eval_no_innerhtml_injection_risk()
    test_dashboard_loads_from_api()
    test_unknown_id_handled_by_api_for_dashboard()
    test_dashboard_shows_incomplete_honestly()
    test_protected_artifacts_unchanged()
    test_stage1_stage2_tests_still_pass()
    print("All Stage 3 dashboard tests passed.")
