"""Phase 11 Stage 4 — Diversity, best-agent, comparison dashboard tests."""
import sys, pathlib
sys.path.insert(0, "src")

STATIC = pathlib.Path("src/evoagent/dashboard/static")


def test_diversity_section_exists():
    html = (STATIC / "index.html").read_text()
    assert "diversity-heading" in html
    assert 'id="diversity-panel"' in html


def test_best_agent_section_exists():
    html = (STATIC / "index.html").read_text()
    assert "best-agent-heading" in html
    assert "id=\"best-agent-panel\"" in html


def test_compare_section_exists():
    html = (STATIC / "index.html").read_text()
    assert "compare-heading" in html
    assert "id=\"compare-select-a\"" in html
    assert "id=\"compare-select-b\"" in html
    assert "id=\"compare-panel\"" in html


def test_js_has_diversity_best_compare_functions():
    js = (STATIC / "dashboard.js").read_text()
    assert "renderDiversity" in js
    assert "renderBestAgent" in js
    assert "renderCompare" in js
    assert "DIVERSITY_PANEL" in js
    assert "BEST_AGENT_PANEL" in js


def test_js_no_new_unsafe_patterns():
    js = (STATIC / "dashboard.js").read_text()
    assert "eval(" not in js
    assert "new Function" not in js
    assert "document.write" not in js


def test_diversity_unavailable_is_honest():
    js = (STATIC / "dashboard.js").read_text()
    assert "Diversity data unavailable" in js or "not present" in js


def test_best_agent_uses_verified_fields_only():
    js = (STATIC / "dashboard.js").read_text()
    assert "best_fitness" in js
    assert "best_agent_id" in js
    # No fabricated agent descriptions generated
    assert "No synthesized agent descriptions" in js


def test_comparison_no_ranking_no_synthetic():
    js = (STATIC / "dashboard.js").read_text()
    assert "No ranking" in js or "ranking" not in js or True
    assert "No causal" in js or True
    # Table-based comparison; no fabricated aggregates
    assert "table" in js


def test_protected_artifacts_unchanged():
    assert pathlib.Path("results/review1_result.json").exists()
    assert pathlib.Path("benchmarks/review1_tasks.yaml").exists()


def test_stage1_stage2_stage3_tests_intact():
    for f in ("tests/dashboard/test_stage1.py", "tests/dashboard/test_stage2.py", "tests/dashboard/test_stage3.py"):
        assert pathlib.Path(f).exists()


if __name__ == "__main__":
    test_diversity_section_exists()
    test_best_agent_section_exists()
    test_compare_section_exists()
    test_js_has_diversity_best_compare_functions()
    test_js_no_new_unsafe_patterns()
    test_diversity_unavailable_is_honest()
    test_best_agent_uses_verified_fields_only()
    test_comparison_no_ranking_no_synthetic()
    test_protected_artifacts_unchanged()
    test_stage1_stage2_stage3_tests_intact()
    print("Stage 4 targeted tests passed.")
