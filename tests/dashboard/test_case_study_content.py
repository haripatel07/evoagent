"""Case-study dashboard content: every number must match its artifact.

The dashboard rule is that no measured number can drift from the evidence, so
these tests re-read the pilot and case-study artifacts independently and assert
the payload agrees with them exactly.
"""

import json
import pathlib

from evoagent.dashboard import content

REPO = pathlib.Path(__file__).resolve().parents[2]


def _load(relative: str) -> dict:
    return json.loads((REPO / relative).read_text(encoding="utf-8"))


def test_payload_is_read_only_and_flags_incomplete_status():
    payload = content.build_case_study()
    assert payload["read_only"] is True
    assert "INCOMPLETE" in payload["status"]
    assert payload["documented_in"] == "docs/CASE_STUDY_RESULTS.md"


def test_pilot_block_matches_the_pilot_artifact():
    payload = content.build_case_study()
    pilot = payload["pilot"]
    artifact = _load("results/pilot/pilot_report.json")

    assert pilot["available"] is True
    assert pilot["model"] == artifact["model"]
    for benchmark in ("ifeval", "gsm8k"):
        for arm in ("naive", "cot"):
            block = pilot[benchmark][arm]
            source = artifact[benchmark][arm]
            assert block["mean_score"] == source["mean_score"]
            assert block["strict_all_correct"] == source["strict_all_correct"]
            assert block["n_tasks"] == source["n_tasks"]
    assert pilot["source"] == "results/pilot/pilot_report.json"


def test_naive_beats_cot_in_the_reported_pilot_numbers():
    payload = content.build_case_study()
    ifeval = payload["pilot"]["ifeval"]
    assert ifeval["naive"]["mean_score"] > ifeval["cot"]["mean_score"]
    assert ifeval["naive"]["strict_all_correct"] > ifeval["cot"]["strict_all_correct"]


def test_evolution_block_matches_the_seed_42_artifact():
    payload = content.build_case_study()
    evolution = payload["evolution"]
    artifact = _load("results/case_study/seed_42/evolved/result.json")

    assert evolution["available"] is True
    assert evolution["seed"] == 42
    assert evolution["stopped_early"] == artifact["stopped_early"]
    assert len(evolution["generations"]) == len(artifact["generations"]) == 8

    for block, source in zip(evolution["generations"], artifact["generations"]):
        assert block["generation"] == source["generation"]
        assert block["best_fitness"] == source["best_fitness"]
        assert block["average_fitness"] == source["average_fitness"]

    bests = [g["best_fitness"] for g in artifact["generations"]]
    assert evolution["max_best_fitness"] == max(bests)
    assert round(evolution["max_best_fitness"], 3) == 0.542


def test_evolution_never_exceeded_its_generation_zero_best():
    payload = content.build_case_study()
    generations = payload["evolution"]["generations"]
    bests = [g["best_fitness"] for g in generations]
    assert bests[0] == max(bests)


def test_protocol_block_matches_the_config_artifact():
    payload = content.build_case_study()
    protocol = payload["protocol"]
    artifact = _load("results/case_study/seed_42/evolved/config.json")

    assert protocol["available"] is True
    parameters = protocol["parameters"]
    for key in ("population", "generations", "minibatch", "max_tokens", "mutation_rate"):
        assert parameters[key] == artifact[key]
    assert parameters["population"] == 6
    assert parameters["generations"] == 8


def test_arm_statuses_match_the_artifact_directories():
    payload = content.build_case_study()
    arms = {(arm["seed"], arm["arm"]): arm for arm in payload["arms"]}

    assert len(payload["arms"]) == 6
    assert arms[(42, "evolved")]["status"] == "COMPLETE"
    assert round(arms[(42, "evolved")]["best_fitness"], 3) == 0.542
    assert arms[(42, "random")]["status"] == "INCOMPLETE"
    assert arms[(43, "evolved")]["status"] == "INCOMPLETE"
    assert arms[(44, "evolved")]["status"] == "INCOMPLETE"
    assert arms[(43, "random")]["status"] == "NOT STARTED"
    assert arms[(44, "random")]["status"] == "NOT STARTED"

    assert not (REPO / "results/case_study/seed_43/random").exists()
    assert not (REPO / "results/case_study/seed_44/random").exists()


def test_provider_call_total_is_the_sum_of_arm_caches():
    payload = content.build_case_study()
    expected = 0
    for arm in payload["arms"]:
        if arm["status"] == "NOT STARTED":
            continue
        cache = _load(f"{arm['directory']}/cache.json")
        expected += len(cache)
    assert payload["total_provider_calls"] == expected
    assert payload["total_provider_calls"] == 1180


def test_every_pre_registered_claim_is_reported_untested():
    payload = content.build_case_study()
    claims = payload["claims"]
    assert len(claims) == 4
    assert all("NOT TESTED" in claim["status"] for claim in claims)
    assert "held-out" in claims[0]["claim"]


def test_root_causes_are_documented_with_titles():
    payload = content.build_case_study()
    titles = [cause["title"] for cause in payload["root_causes"]]
    assert titles == [
        "Search-space conformance defect",
        "128-token output cap truncates length tasks",
        "Minibatch noise at n=12",
    ]
    assert all(cause["detail"] for cause in payload["root_causes"])


def test_available_blocks_carry_existing_source_paths():
    payload = content.build_case_study()
    for block in (payload["pilot"], payload["evolution"], payload["protocol"]):
        assert block["available"] is True
        assert (REPO / block["source"]).is_file()


def test_missing_artifacts_degrade_instead_of_raising(tmp_path, monkeypatch):
    monkeypatch.setattr(content, "REPOSITORY_ROOT", tmp_path)
    payload = content.build_case_study()
    assert payload["pilot"]["available"] is False
    assert payload["evolution"]["available"] is False
    assert payload["protocol"]["available"] is False
    assert all(arm["status"] == "NOT STARTED" for arm in payload["arms"])
    assert payload["total_provider_calls"] == 0
