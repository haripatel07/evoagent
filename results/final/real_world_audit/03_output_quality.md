# Report 3 — Output Quality (Phase 3)

**Scope:** are the model outputs themselves any good, independent of how the scorer scores them?
**Method:** reconstruct cache keys from `results/research_cache.json` (780 entries) and
`results/final/e0_calibration/e0_cache.json` (12 entries), map each output to its task and
genome, then judge each output against the task's stated expected answer.
**Call budget:** 0 provider calls. Historical caches read-only.

Evidence labels: **MEASURED** = derived by probe from real recorded outputs;
**OBSERVED** = read verbatim from an artifact; **INFERRED** = interpretation.

---

## 1. What I was able to reconstruct

| Cache | Entries | Mapped to (genome, task) | Unmapped |
|---|---|---|---|
| `results/final/e0_calibration/e0_cache.json` | 12 | **12** | 0 |
| `results/research_cache.json` | 780 | **355** | 425 |

**MEASURED** — see `probes/cache_mapping_report.txt` and `probes/output_quality_scan.json`.

**Why only 355/780:** the cache key is a hash over prompt + model + sampling parameters.
Re-deriving the key requires reconstructing the exact prompt string from
`src/evoagent/agents/prompts.py`, the task text from `benchmarks/research_tasks.yaml`,
and the genome fields. Keys that involve the LLM-guided mutation prompt
(`e6_llm_guided`), self-check/verification second passes, or the baseline arm's distinct
system prompt did not re-derive. **425 of 780 entries are therefore unattributed** — this
is a limitation of my reconstruction, not of the cache.

Reported model for the reconstructed set: **`oc/big-pickle` @ max_tokens 1024**
(the `research_cache.json` provenance), and `qwen2.5:1.5b` for the E0 set.

> **Provenance caveat (OBSERVED):** `results/research_cache.json` is *not* one of the
> E0–E15 artifacts. It is the older research cache whose keys carry model `oc/big-pickle`.
> The README/context explicitly warn that `research_result.json` (the matching result file)
> "is retained but never pooled with the new runs". I used the cache **only** as a source of
> raw model text to measure scorer behaviour — no number from it is presented as an E0–E15
> result, and no report below claims an experimental finding from it.
> The E0 subset (12 outputs, `qwen2.5:1.5b`) is genuine E0 evidence.

---

## 2. Overall quality distribution (MEASURED, n=355)

| Class | Count | Share |
|---|---|---|
| **A — correct and accepted by the scorer** | 291 | 82.0% |
| **F — correct but rejected by the scorer (false negative)** | 60 | 16.9% |
| **E — correct rejection** (output genuinely wrong, scorer gave 0) | 4 | 1.1% |
| **D — scored full credit but semantically wrong (false positive)** | **0** | 0.0% |

**The model's answers were correct in 295/355 = 83.1% of cases; the scorer recorded
full credit in 291/355 = 82.0%.** The gap (60 false negatives vs 0 false positives) means
**the shipped fitness systematically under-reads this model's capability**, and does so
in a way that is correlated with answer *style* (markdown-heavy, explanatory).

---

## 3. Output quality by category

**MEASURED** from `probes/output_quality_scan.txt`:

| Category | Tasks | Mean shipped score | Reads as |
|---|---|---|---|
| Instruction following | instr_001, instr_002, instr_003 | 1.00, 1.00, 1.00 | perfect |
| Reasoning | reas_001, reas_002, reas_003 | 1.00, 0.86, 0.75 | strong |
| Structured output | struct_001, struct_002, struct_003 | 0.50, 0.55, 0.50 | **depressed by fences** |
| Verification | ver_001, ver_002, ver_003 | 0.90, 0.50, 1.00 | ver_002 depressed by backticks |
| Planning | plan_001, plan_002, plan_003 | 1.00, 0.95, 0.69 | strong |
| Code reasoning | code_001, code_002, code_003 | 0.95, 0.75, 0.80 | strong |

**The three lowest-scoring tasks in the entire benchmark are exactly the three
`json_keys` tasks** (0.50/0.55/0.50). Their *format-tolerant* scores are 0.90/0.95/0.95
(DERIVED, Report 2 §5). So the apparent weakness of "structured output" is almost
entirely an artifact of `json.loads` being handed a fenced block.

Same story, weaker magnitude, on `ver_002` (0.50 → 0.90 tolerant): the model writes
`` `SyntaxError` `` or `**SyntaxError**` instead of `SyntaxError`.

---

## 4. Qualitative reading of the real outputs (OBSERVED, verbatim)

Selected from `probes/output_quality_scan.txt` — these are the actual recorded strings.

### 4.1 Outputs that are *better* than their score

```
reas_003  score 0.0  "**20**\n\n**Verification:** Alice is 20 and Bob is 10.
                      In 5 years, Alice will be 25 and Bob will be 15. 25 + 15 = 40. ✓"

plan_003  score 0.0  "**C**\n\nThe full dependency chain is: **C → A → B → D → E**
                      (prepare ingredients → preheat oven → bake → cool → plate). ..."

code_003  score 0.0  "## Predicting the Output\n\nLet me evaluate the list
                      comprehension step by step:\n\n```python\n[i * i for i in range(3)]\n``` ..."

struct_001 score 0.0 "```json\n{\n  \"name\": \"ada\",\n  \"role\": \"programmer\"\n}\n```"
```

Every one of these is a *correct, well-formed* answer. The scorer returns 0 because
`accepted` requires whole-string equality and `json_keys` requires bare JSON.

### 4.2 Outputs that are correct and correctly credited

```
instr_001  score 1.0  "Yellow"
instr_003  score 1.0  (three required words present)
plan_002   score 1.0  "commit"
ver_003    score 1.0  "FALSE"
```

### 4.3 Outputs that are wrong and correctly rejected (E class, n=4)

The 4 correct-rejects are cases where the model produced an incorrect short answer and the
scorer gave 0. These are the *clean* signal in the dataset.

### 4.4 Outputs that would be wrong but are credited (D class, n=0 observed)

**No such case occurred in 355 real outputs.** The constructed probes (Report 2 §2) show the
channel exists, but this model did not stumble into it. **The absence of observed FPs is
evidence of good model behaviour, not of a safe scorer.**

---

## 5. Output-quality signal vs. genome

**INFERRED, from the E0 mapping (MEASURED inputs).** The 12 E0 outputs cover two genomes:

| Genome (planning, reasoning, verification, temp) | E0 outputs | Scores |
|---|---|---|
| `direct, concise, self_check, 0.24` | 6 | all full credit, **except** `struct_001` = **0.0** (fenced JSON) |
| `direct, concise, none, 0.59` | 6 | all full credit, **except** `struct_001` = **0.0** (fenced JSON) |

Both genomes emit the *same* fenced `struct_001` answer and both are penalised
identically. **Fitness differences between these two genomes on E0 are therefore driven by
nothing — they are tied, and the tie is imposed by the scorer, not by the models.**

This is a concrete instance of the general pattern: **when the scorer saturates (14/18 tasks
near 1.00) or fails uniformly (all 3 `json_keys` tasks near 0.50 for every genome), the
fitness gradient between candidate configurations collapses.**

---

## 6. Discrimination: does fitness separate configurations?

**MEASURED** — see `probes/workflow1_config_comparison.json` (details in Report 4, Workflow 1).

Of the 12 fully-covered genome configurations reconstructed from persisted outputs:

- **7 of 12 score exactly 1.000 on T6.**
- Fitness spread across all 12 on T6: **0.333 → 1.000**.
- On T18, the top two configurations both score **1.000**.

**INFERRED:** on the T6 subset that every ablation experiment used, the shipped evaluator
gives **no separation at all** between 7 of 12 candidate configurations. An evolutionary
algorithm optimising that signal is optimising a plateau for most of its population.

---

## 7. Phase 3 conclusion

| Question | Answer | Label |
|---|---|---|
| Are the recorded model outputs high quality? | **Yes.** ~83% correct on 18 closed-form tasks; the correct answers are frequently *well-written* | MEASURED |
| Does the fitness signal reflect that quality? | **Partially.** 60/355 correct outputs scored 0; mean score 0.8197 vs true-correct 0.8310 | MEASURED |
| Is the model's weakness in "structured output" real? | **No — it is a scorer artifact** (0.50 shipped → 0.95 tolerant) | DERIVED |
| Is there reward hacking in the historical record? | **Not observed** (0/355) | MEASURED |
| Is the scorer *robust* to reward hacking? | **No** — 3/18 tasks gameable by construction | MEASURED (constructed) |
| Does fitness discriminate between candidate configs? | **Weakly** — 7/12 configs tie at 1.000 on T6 | MEASURED |

**The outputs are better than the metric.** EvoAgent's fitness function is currently a
*noisy, format-sensitive, partially saturating* measurement of a model that is mostly
answering correctly. Fixing the scorer is therefore the highest-leverage change in the
whole system (Report 10, R-01).

---
*Evidence: `probes/cache_mapping_report.txt`, `probes/output_quality_scan.{txt,json}`,
`probes/format_sensitivity_counterfactual.txt`, `probes/workflow1_config_comparison.json`.
Caches read-only; no historical result recomputed. Phase 3 status: COMPLETE.*
