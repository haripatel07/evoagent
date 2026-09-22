"""
Command-line entry point for the Phase 12 OpenCode pilot.

Subcommands:

    python -m evoagent.pilot prepare
        Writes the proposed results/phase12_opencode_pilot/config.json.
        Safe: makes no provider call and requires no environment.

    python -m evoagent.pilot run [--authorized] [--output DIR]
        Prints the authorization sheet, then:
          * without --authorized, writes an honest STOPPED_BEFORE_CALLS
            result.json and exits nonzero;
          * with --authorized (only after explicit user confirmation of the
            exact sheet, per docs/authorization.md), runs the pilot against
            the local Ollama provider.

Required environment for an authorized run:
    EVOAGENT_LLM_MODEL      model served by the endpoint (default qwen2.5:1.5b)
    EVOAGENT_LLM_BASE_URL   OpenAI-compatible endpoint; MUST be loopback
                            (default http://localhost:11434)

No cloud or paid fallback is permitted.
"""

import argparse
import os
import sys

from evoagent.experiments.pilot import (
    PILOT_CONFIG_PATH,
    PILOT_MODEL_DEFAULT,
    PILOT_RESULT_DIR,
    PILOT_RESULT_PATH,
    PilotError,
    prepare_pilot,
    run_pilot_experiment,
)
from evoagent.experiments.runner_support import MODEL_ENV_VAR


def _print_auth_sheet(output: str) -> None:
    print()
    print("EvoAgent — Phase 12 OpenCode Pilot Authorization Sheet")
    print("=" * 60)
    print()
    print(f"Provider:   local Ollama only (loopback required)")
    print(f"Endpoint:   http://localhost:11434  (EVOAGENT_LLM_BASE_URL)")
    print(f"Model:      {PILOT_MODEL_DEFAULT}  (EVOAGENT_LLM_MODEL)")
    print(f"Task:       coding_001  print(2 + 3 * 4) -> 14 (exactly one)")
    print(f"Population: 2")
    print(f"Generations:1")
    print(f"Seed:       42")
    print(f"Max calls:  5")
    print(f"Timeout:    30 s")
    print(f"Retries:    1")
    print(f"Cache:      disabled")
    print(f"Output:     {output}")
    print(f"Cloud/paid fallback: FORBIDDEN")
    print()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m evoagent.pilot",
        description=(
            "Phase 12 OpenCode pilot: smallest authorized local-LLM run "
            "(exactly one arithmetic task)."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser(
        "prepare",
        help="write the proposed config.json (no provider calls)",
    )

    run_parser = sub.add_parser(
        "run",
        help="print the authorization sheet and run the pilot",
    )
    run_parser.add_argument(
        "--authorized",
        action="store_true",
        help=(
            "confirm the exact authorization sheet; REQUIRED for any "
            "provider call (granted only after explicit user confirmation)"
        ),
    )
    run_parser.add_argument(
        "--output",
        type=str,
        default=PILOT_RESULT_DIR,
        help=f"output directory (default: {PILOT_RESULT_DIR})",
    )
    run_parser.add_argument(
        "--verbose",
        action="store_true",
        help="print execution details",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()

    if args.command == "prepare":
        config = prepare_pilot(result_dir=PILOT_RESULT_DIR)
        print()
        print("EvoAgent — Pilot prepared (no provider calls)")
        print("=" * 48)
        print()
        print(f"Status:   {config['status']}")
        print(f"Model:    {config['model']}")
        print(f"Task:     {config['task_ids'][0]}  ({config['task_category']})")
        print(f"Expected: {config['task_expected_output']}")
        print(f"Config:   pop={config['config']['pop']}, "
              f"gens={config['config']['gens']}, "
              f"seed={config['config']['seed']}, "
              f"budget_max={config['config']['budget_max']}, "
              f"timeout={config['config']['timeout_sec']}s, "
              f"retry={config['config']['retry_max']}, "
              f"cache={config['config']['cache_enabled']}")
        print(f"Config saved to {PILOT_CONFIG_PATH}")
        print()
        return

    # run
    _print_auth_sheet(args.output)

    if not args.authorized:
        try:
            run_pilot_experiment(
                result_dir=args.output,
                authorized=False,
            )
        except PilotError as exc:
            print(f"  {exc}")
            print()
            print(
                "No provider call was made. To run, the user must confirm "
                "the exact authorization sheet in this session and re-run "
                "with --authorized."
            )
            print()
            raise SystemExit(1) from exc

    env_model = os.environ.get(MODEL_ENV_VAR, PILOT_MODEL_DEFAULT)

    try:
        result = run_pilot_experiment(
            model=env_model,
            result_dir=args.output,
            authorized=True,
        )
    except PilotError as exc:
        print()
        print("EvoAgent — Phase 12 Pilot FAILED (no result fabricated)")
        print("=" * 60)
        print()
        print(f"  {exc}")
        print()
        raise SystemExit(1) from exc

    metadata = result.metadata or {}
    stats = metadata.get("llm_execution", {})

    print()
    print("EvoAgent — Phase 12 OpenCode Pilot")
    print("=" * 48)
    print()
    print(
        f"Provider:   {metadata.get('executor', 'unknown')} "
        f"({metadata.get('provider', {}).get('base_url', '-')})"
    )
    print(
        f"Model:      "
        f"{metadata.get('provider', {}).get('model', '-')}"
    )
    print(
        f"Task:       "
        f"{metadata.get('configuration', {}).get('task_ids', '-')}"
    )
    print(
        f"Population: "
        f"{metadata.get('configuration', {}).get('population_size', '-')}"
    )
    print(
        f"Generations:"
        f"{metadata.get('configuration', {}).get('generations', '-')}"
    )
    print(
        f"Seed:       "
        f"{metadata.get('configuration', {}).get('seed', '-')}"
    )
    print()

    for generation in result.generations:
        print(
            f"Generation {generation.generation}: "
            f"best={generation.best_fitness:.2f}, "
            f"average={generation.average_fitness:.2f}"
        )

    print()
    print(f"Best fitness achieved: {result.best_fitness:.2f}")
    print()

    if stats:
        print("Provider execution:")
        for key in (
            "successful_calls",
            "failed_calls",
            "retries",
            "cache_hits",
            "cache_misses",
        ):
            print(f"  {key}: {stats.get(key)}")
        print(
            f"  budget: {stats.get('budget_used_calls')} used / "
            f"{stats.get('budget_max_calls')} allowed"
        )
        print()
        print(
            "  status: COMPLETED "
            f"(calls_successful={stats.get('successful_calls')})"
        )
        print()

    if args.output != PILOT_RESULT_DIR:
        print(f"Results saved to {args.output}/result.json")
    else:
        print(f"Results saved to {PILOT_RESULT_PATH}")
    print()


if __name__ == "__main__":
    main()