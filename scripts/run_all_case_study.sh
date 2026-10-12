#!/usr/bin/env bash
# Run all 6 case-study arms sequentially (3 seeds × evolve/control).
# Uses the pre-registered authorization gate string.

set -euo pipefail

AUTH_STRING='I authorize this exact case-study experiment: Provider: local Ollama only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Evolution benchmark: IFEval train (400 tasks) from benchmarks/ifeval_train.yaml; Final evaluation: IFEval test (141 held-out tasks) from benchmarks/ifeval_test.yaml + GSM8K-150 from benchmarks/gsm8k_150.yaml; Evolution parameters: population 6, generations <= 8, elite 1, tournament 3, mutation independent rate 0.2, minibatch 12 (resampled per generation, seed-keyed), early stop on 2 consecutive flat best-fitness generations, timeout 45 s per call for IFEval, max_tokens 128, retries 1, cache ON per-arm; Random control: K = 6 × 8 = 48 random genomes per seed, scored on the same per-genome minibatch of 12 tasks, same timeout/token/retry settings, cache ON per-arm; Seeds: 42, 43, 44; ThreadPool parallelism max_workers=2; OLLAMA_NUM_PARALLEL=2 validated on pilot. No cloud or paid fallback is permitted. Pre-registered claim: evolved > naive on IFEval strict (held-out), 3 seeds, paired bootstrap 95% CI lower bound > 0.'

SCRIPT="scripts/run_case_study.py"

for seed in 42 43 44; do
    echo "=== Seed $seed: evolve ==="
    python "$SCRIPT" evolve --seed "$seed" --authorize "$AUTH_STRING"

    echo "=== Seed $seed: control ==="
    python "$SCRIPT" control --seed "$seed" --authorize "$AUTH_STRING"
done

echo "All 6 runs completed. Results in results/case_study/seed_{42,43,44}/{evolved,random}/"