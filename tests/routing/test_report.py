"""ConfigRouter report / statistics tests (bootstrap, McNemar, oracle)."""

from __future__ import annotations

from pathlib import Path

from evoagent.routing.report import (
    ComparisonResult,
    RouterReport,
    generate_report,
    mcnemar_test,
    paired_bootstrap_ci,
    win_loss_tie,
)


class _Task:
    def __init__(self, task_id: str) -> None:
        self.id = task_id


def test_bootstrap_ci_positive_when_b_dominates() -> None:
    a = [False] * 50 + [True] * 50
    b = [True] * 100
    lower, upper = paired_bootstrap_ci(a, b, n_bootstrap=2000)
    assert lower > 0.0
    assert upper >= lower


def test_bootstrap_ci_centered_on_zero_for_identical_systems() -> None:
    a = [True, False] * 50
    lower, upper = paired_bootstrap_ci(a, list(a), n_bootstrap=2000)
    assert lower <= 0.0 <= upper


def test_mcnemar_exact_known_value() -> None:
    # 1 discordant one way, 9 the other: p = 2*(C(10,0)+C(10,1))/2^10 = 22/1024.
    a = [True] + [False] * 9
    b = [False] + [True] * 9
    stat, p = mcnemar_test(a, b)
    assert stat == 1.0
    assert abs(p - (22.0 / 1024.0)) < 1e-12


def test_mcnemar_no_discordant_pairs() -> None:
    a = [True, False, True]
    assert mcnemar_test(a, list(a)) == (0.0, 1.0)


def test_win_loss_tie_counts() -> None:
    a = [True, True, False, False]
    b = [True, False, True, False]
    # a&&b:1 tie; a&&!b:1 loss; !a&&b:1 win; !a&&!b:1 tie
    assert win_loss_tie(a, b) == (1, 1, 2)


def test_comparison_result_properties() -> None:
    c = ComparisonResult(
        system_a_name="fixed",
        system_b_name="dynamic",
        a_correct=[True, False, True, False],
        b_correct=[True, True, True, False],
        a_scores=[1.0, 0.0, 1.0, 0.0],
        b_scores=[1.0, 1.0, 1.0, 0.0],
    )
    assert c.n == 4
    assert c.a_accuracy == 0.5
    assert c.b_accuracy == 0.75
    assert c.diff == 0.25
    assert c.wins == 1
    assert c.losses == 0
    assert c.ties == 3


def test_generate_report_derives_systems_from_matrix() -> None:
    tasks = [_Task(f"t{i}") for i in range(4)]
    # 3 configs: c0 best overall, c1 wins on t1, c2 loses everywhere.
    config_scores = {
        "c0": [1.0, 0.0, 1.0, 1.0],
        "c1": [0.0, 1.0, 0.0, 0.0],
        "c2": [0.0, 0.0, 0.0, 0.0],
    }
    # Router picks c1 on the task it wins, c0 elsewhere.
    dynamic = ["c0", "c1", "c0", "c0"]
    report = generate_report(
        test_tasks=tasks,
        config_ids=["c0", "c1", "c2"],
        config_scores=config_scores,
        best_fixed_id="c0",
        dynamic_config_per_task=dynamic,
        n_bootstrap=500,
    )
    assert report.best_fixed_id == "c0"
    assert report.fixed_accuracy == 0.75
    # Dynamic picks c1 on t1 (score 1.0) so it also scores 1.0 there.
    assert report.dynamic_accuracy == 1.0
    assert report.oracle_accuracy == 1.0
    assert report.total_calls == 3 * 4
    assert report.win_loss_tie == (1, 0, 3)


def test_report_save_load_round_trip(tmp_path: Path) -> None:
    tasks = [_Task(f"t{i}") for i in range(4)]
    config_scores = {
        "c0": [1.0, 1.0, 0.0, 0.0],
        "c1": [0.0, 0.0, 1.0, 1.0],
    }
    report = generate_report(
        test_tasks=tasks,
        config_ids=["c0", "c1"],
        config_scores=config_scores,
        best_fixed_id="c0",
        dynamic_config_per_task=["c0", "c1", "c0", "c1"],
        n_bootstrap=200,
    )
    path = tmp_path / "report.json"
    report.save(path)
    loaded = RouterReport.load(path)
    assert loaded.fixed_accuracy == report.fixed_accuracy
    assert loaded.dynamic_accuracy == report.dynamic_accuracy
    assert loaded.best_fixed_id == "c0"
