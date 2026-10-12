"""CLI coverage for `python -m evoagent` (eval | analyze | demo | run).

Everything here is offline: the demo/run/eval subcommands use the deterministic
MockExecutor and analyze only reads artifacts. No test opens an authorization
gate or contacts a provider.
"""

import json
from pathlib import Path

import pytest

from evoagent import __main__ as cli


def test_no_arguments_defaults_to_demo(capsys):
    assert cli.main([]) == 0
    out = capsys.readouterr().out
    assert "EvoAgent — Review 1 Evolution Experiment" in out
    assert "Best fitness achieved:" in out
    assert "Results saved to results/review1_result.json" in out


def test_demo_subcommand_matches_bare_invocation(capsys):
    assert cli.main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "Generation 4: best=1.00, average=0.80" in out


def test_run_subcommand_saves_result(tmp_path, capsys):
    output = tmp_path / "run.json"
    exit_code = cli.main(
        [
            "run",
            "--seed", "7",
            "--population", "4",
            "--generations", "2",
            "--output", str(output),
        ]
    )
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "EvoAgent — Evolution Run" in out
    assert "Generation 1:" in out
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert len(saved["generations"]) == 2


def test_run_rejects_invalid_population(tmp_path, capsys):
    exit_code = cli.main(
        ["run", "--population", "0", "--output", str(tmp_path / "x.json")]
    )
    assert exit_code == 2
    assert "error:" in capsys.readouterr().err


def test_run_missing_benchmark_returns_error(tmp_path, capsys):
    exit_code = cli.main(
        ["run", "--benchmark", str(tmp_path / "nope.yaml"),
         "--output", str(tmp_path / "x.json")]
    )
    assert exit_code == 2
    assert "error:" in capsys.readouterr().err


def test_eval_subcommand_naive_preset(capsys):
    assert cli.main(["eval", "--limit", "5"]) == 0
    out = capsys.readouterr().out
    assert "EvoAgent — Genome Evaluation" in out
    assert "Mean score:" in out
    assert "Strict (== 1.0):" in out
    assert "Tasks:       5" in out


def test_eval_subcommand_cot_preset(capsys):
    assert cli.main(["eval", "--preset", "cot", "--limit", "3"]) == 0
    out = capsys.readouterr().out
    assert "Preset:      cot" in out
    assert "Tasks:       3" in out


def test_eval_is_deterministic(capsys):
    assert cli.main(["eval", "--limit", "4"]) == 0
    first = capsys.readouterr().out
    assert cli.main(["eval", "--limit", "4"]) == 0
    second = capsys.readouterr().out
    assert first == second


def test_eval_rejects_out_of_range_temperature(capsys):
    assert cli.main(["eval", "--temperature", "9"]) == 2
    assert "error:" in capsys.readouterr().err


def test_eval_naive_zero_scores_carry_landscape_note(capsys):
    assert cli.main(["eval", "--limit", "5"]) == 0
    out = capsys.readouterr().out
    assert "MockExecutor uses a fixed quality landscape" in out


def test_eval_perfect_mock_genome_scores_one(capsys):
    assert cli.main(
        ["eval", "--preset", "cot", "--temperature", "0.4", "--limit", "5"]
    ) == 0
    out = capsys.readouterr().out
    assert "Mean score:      1.0000" in out
    assert "fixed quality landscape" not in out


def test_analyze_reads_generation_stats(tmp_path, capsys):
    result = tmp_path / "result.json"
    result.write_text(
        json.dumps(
            {
                "generations": [
                    {"generation": 0, "best_fitness": 0.5,
                     "average_fitness": 0.25},
                    {"generation": 1, "best_fitness": 0.75,
                     "average_fitness": 0.5},
                ],
                "stopped_early": False,
            }
        ),
        encoding="utf-8",
    )
    assert cli.main(["analyze", "--result", str(result)]) == 0
    out = capsys.readouterr().out
    assert "Generations:   2" in out
    assert "Stopped early: False" in out
    assert "Best fitness per generation:" in out
    assert "0.500  0.750" in out
    assert "mean" in out


def test_analyze_default_result_file_exists():
    # The demo artifact ships in the repo; analyze must accept it.
    assert cli.main(["analyze"]) == 0


def test_analyze_missing_file_returns_2(capsys):
    assert cli.main(["analyze", "--result", "/does/not/exist.json"]) == 2
    assert "not found" in capsys.readouterr().err


def test_analyze_invalid_json_returns_2(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    assert cli.main(["analyze", "--result", str(bad)]) == 2
    assert "cannot read" in capsys.readouterr().err


def test_analyze_no_generations_returns_2(tmp_path, capsys):
    empty = tmp_path / "empty.json"
    empty.write_text(json.dumps({"generations": []}), encoding="utf-8")
    assert cli.main(["analyze", "--result", str(empty)]) == 2
    assert "no generation fitness" in capsys.readouterr().err


def test_unknown_subcommand_exits_with_code_2():
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["bogus"])
    assert excinfo.value.code == 2


def test_help_lists_all_subcommands(capsys):
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["--help"])
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    for subcommand in ("demo", "run", "eval", "analyze"):
        assert subcommand in out


def test_cli_opens_no_authorization_gates():
    module_source = Path(cli.__file__).read_text(encoding="utf-8")
    for marker in (
        "CASE_STUDY_CONFIRMATION",
        "E16_AUTHORIZATION_GRANTED",
        "OPENAI_API_KEY",
    ):
        assert marker not in module_source
