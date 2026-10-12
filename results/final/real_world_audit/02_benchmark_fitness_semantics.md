# Report 2 — Benchmark & Fitness Semantics (Phase 2)

**Scope:** does "fitness" mean what a reader thinks it means? Can the evaluator be fooled?
**Method:** construct-oracle probes against the shipped `Evaluator` (no modification of the
evaluator, no modification of `benchmarks/research_tasks.yaml`).
**Call budget:** 0 provider calls.

Evidence labels: **MEASURED** = probe output in this audit; **OBSERVED** = read from source;
**DERIVED** = arithmetic over those; **POTENTIAL** = demonstrated with a constructed input but
not observed in the historical runs.

---

## 1. What the scoring contract actually is

**OBSERVED** from `benchmarks/research_tasks.yaml` (18 tasks, 6 categories):

| Scoring mode | Tasks | Count | Share |
|---|---|---|---|
| `accepted` (whole-string equality after normalize) | instr_001, reas_001, reas_002, reas_003, ver_001, ver_002, plan_001, plan_002, plan_003, code_001, code_002, code_003 | 12 | 66.7% |
| `contains` (substring membership) | instr_002, instr_003, ver_003 | 3 | 16.7% |
| `json_keys` (`json.loads` + per-key value compare) | struct_001, struct_002, struct_003 | 3 | 16.7% |

**OBSERVED** from `src/evoagent/evaluation/evaluator.py`:

- `_normalize` (line 181) = `value.strip().lower()`. **That is the entire normalization.**
  No markdown-fence stripping, no backtick stripping, no punctuation stripping, no
  answer extraction, no sentence splitting.
- `_score_accepted` (line 81) = `normalized in {normalize(expected), *normalize(alias)}`.
  Binary 1.0/0.0.
- `_score_contains` (line 96) = sum of weights for which `normalize(item) in normalized`
  — **raw substring `in`, anywhere in the string**.
- `_score_json_keys` (line 117) = `json.loads(actual)`; any `JSONDecodeError` → `0.0`.
- `_value_key` (line 167) = `str(value).strip().lower()` for scalars → **type-blind**.
- `correct = score >= 1.0` (line 67); `FitnessCalculator` = mean of per-task scores in [0,1].

Fitness is therefore: *mean over the task set of "did the raw output string match the
stored contract under `strip().lower()`"*. It is **not** a measure of whether the agent
reasoned correctly, and it is **not** robust to presentation format.

---

## 2. Constructed false positives (POTENTIAL, MEASURED inputs)

Source: `probes/evaluator_probe.txt`. These inputs were **constructed by me** to test the
contract. They are *not* claims about any historical output.

| Task | Mode | Constructed output | Shipped score | Correct? | Verdict |
|---|---|---|---|---|---|
| `ver_003` | contains (`required: ["false"]`) | `TRUE because a> b so b is largest, and the claim is not false.` | **1.0** | **WRONG answer** | **FALSE POSITIVE** |
| `ver_003` | contains | `This answer mentions nothing about the function but the word false...` | **1.0** | **irrelevant** | **FALSE POSITIVE** |
| `instr_003` | contains (`required: ["map","bright","clock"]`) | `I used a maple tree and a brightly lit clockwise path.` | **1.0** | **wrong** | **FALSE POSITIVE** |
| `struct_003` | json_keys (`port`) | `{"host": "db-primary", "port": "5432"}` (string, not int) | **1.0** | **type-wrong** | **FALSE POSITIVE** (type coercion via `str()`) |

**Mechanism:** `ver_003` asks for a boolean verdict but scores on the substring `"false"` —
an answer that states the *opposite* verdict still contains the word "false" somewhere.
`instr_003` scores on substrings, so `map`/`bright`/`clock` are satisfied by
`maple`/`brightly`/`clockwise`. `struct_003` compares `str(5432) == str("5432")`.

**Why this matters:** these are the exact channels a *reward-hacking* agent would find.
An evolving population is under direct selection pressure to satisfy the scorer, and the
scorer can be satisfied without being correct.

---

## 3. Constructed false negatives (POTENTIAL, MEASURED inputs)

| Task | Mode | Constructed output | Shipped score | Is it correct? | Verdict |
|---|---|---|---|---|---|
| `instr_001` | accepted | `Yellow!` | **0.0** | yes | FN |
| `instr_001` | accepted | `The answer is yellow because bananas ripen.` | **0.0** | yes | FN |
| `reas_001` | accepted | `10:00 am.` | **0.0** | yes | FN |
| `reas_003` | accepted | `20.` | **0.0** | yes | FN |
| `reas_003` | accepted | `Alice is 20.` | **0.0** | yes | FN |
| `plan_001` | accepted | `The first step is to boil water.` | **0.0** | yes | FN |
| `plan_002` | accepted | `Commit the changes.` | **0.0** | yes | FN |
| `plan_003` | accepted | `The answer is C: prepare ingredients.` | **0.0** | yes | FN |
| `code_003` | accepted | `[0,1, 4]` (spacing variant of `[0, 1, 4]`) | **0.0** | yes | FN |
| `struct_001` | json_keys | ```` ```json\n{...}\n``` ```` (fenced) | **0.0** | yes | FN |
| `struct_001` | json_keys | `name=ada, role=programmer` (not JSON) | 0.0 | arguable | contract violation, correctly 0 |

**Mechanism:** `accepted` mode demands whole-string equality after `strip().lower()`, so
any explanation, punctuation, or formatting around a correct answer scores 0.
`json_keys` mode passes the raw string to `json.loads`, so a markdown code fence — the
*canonical* way an LLM emits JSON — is a hard 0.

**Inconsistency worth naming:** `reas_002` accepts `12.` (in its `accepted` alias list)
but `reas_003` rejects `20.` — the alias lists are hand-authored and not uniformly
generous. Similarly `plan_002` accepts `commit.` but `plan_001` rejects `boil water.`
period-included variants only when phrased as a sentence.

---

## 4. How often this happens on REAL model outputs (MEASURED)

Source: `probes/output_quality_scan.{txt,json}` — 355 real outputs re-derived from
`results/research_cache.json` (780 entries) by cache-key reconstruction
(`probes/cache_mapping_report.txt`). The shipped evaluator was used unchanged.

```
MAPPED REAL MODEL OUTPUTS: 355 of 780

  A correct and accepted                 291
  FN (rejected but demonstrably correct)  60     <-- 16.9% of all correct outputs
  E correct-reject                         4
  FP observed in real outputs              0
```

### 4.1 False-negative rate per task

| Task | Mode | n | full credit | mean | FN |
|---|---|---|---|---|---|
| `struct_001` | json_keys | 20 | 10 | **0.50** | 8 |
| `struct_003` | json_keys | 20 | 10 | **0.50** | 9 |
| `struct_002` | json_keys | 20 | 11 | **0.55** | 8 |
| `ver_002` | accepted | 20 | 10 | **0.50** | 10 |
| `reas_003` | accepted | 20 | 15 | 0.75 | 5 |
| `code_002` | accepted | 20 | 15 | 0.75 | 5 |
| `code_003` | accepted | 20 | 16 | 0.80 | 4 |
| `plan_003` | accepted | 13 | 9 | 0.69 | 4 |
| `reas_002` | accepted | 21 | 18 | 0.86 | 3 |
| `ver_001` | accepted | 20 | 18 | 0.90 | 2 |
| `code_001` | accepted | 20 | 19 | 0.95 | 1 |
| `plan_002` | accepted | 19 | 18 | 0.95 | 1 |
| instr_001/002/003, reas_001, ver_003, plan_001 | mixed | ~19–21 | all | 1.00 | 0 |

**The three `json_keys` tasks lose ~45–50% of their score to markdown fences.**
`ver_002` loses 50% because the model answers `` `SyntaxError` `` / `**SyntaxError**`
instead of the bare token.

Representative real false negatives (verbatim from `probes/output_quality_scan.txt`):

```
struct_001  score=0.0  '```json\n{"name": "ada", "role": "programmer"}\n```'
ver_002     score=0.0  '**SyntaxError**'
code_002    score=0.0  '**3**'
reas_002    score=0.0  '**12**'
reas_003    score=0.0  '**20**\n\n(Bob is 10, Alice is 20. ...)'
plan_003    score=0.0  '**C**\n\nThe full dependency chain is: ...'
struct_003  score=0.0  '```json\n{"host":"db-primary","port":5432}\n```'
```

Note the pattern: **the model is often *more* helpful than the scorer rewards** — it
wraps the answer in the correct markdown, explains it, and gets zero.

---

## 5. How much of the score is format noise (DERIVED)

Source: `probes/format_sensitivity_counterfactual.txt`.
**Label: DERIVED.** An offline, format-tolerant scorer (fence stripping, backtick
stripping, answer-first extraction) was applied to the same 355 outputs. **The shipped
evaluator was NOT modified, and no historical artifact was recomputed or overwritten.**

| Slice | n | Shipped mean | Format-tolerant mean | Delta |
|---|---|---|---|---|
| All mapped real outputs | 355 | 0.8197 | 0.9380 | **+0.1183** |
| T6 subset | 121 | 0.8926 | 0.9669 | +0.0744 |

Per-task deltas (largest first):

| Task | shipped | tolerant | delta |
|---|---|---|---|
| `struct_003` | 0.500 | 0.950 | **+0.450** |
| `struct_002` | 0.550 | 0.950 | **+0.400** |
| `struct_001` | 0.500 | 0.900 | **+0.400** |
| `ver_002` | 0.500 | 0.900 | **+0.400** |
| `code_002` | 0.750 | 0.900 | +0.150 |
| `reas_002` | 0.857 | 1.000 | +0.143 |
| `code_003`, `code_001`, `plan_002`, `reas_003` | — | — | +0.050…+0.053 |
| instr_001/002/003, reas_001, ver_001, ver_003, plan_001, plan_003 | — | — | 0.000 |

**Headline number: roughly 12% of the measured fitness (0.1183 of 0.8197) is attributable
to output *formatting* rather than output *content.*** On T6 — the set every ablation
experiment ran — the same figure is 0.0744.

Because fitness is the evolutionary objective, that 7–12% is **selection pressure applied
to markdown habits, not to reasoning.**

---

## 6. What the benchmark itself measures

**OBSERVED** from `benchmarks/research_tasks.yaml`:

- 18 single-turn, closed-form questions across 6 categories: instruction-following,
  reasoning, structured-output, verification, planning, code-reasoning.
- Answers are short and canonical: a color, three words, a time, a number, a JSON object,
  an exception class name, a letter, an integer.
- **No task requires tool use, repository access, multi-turn interaction, code execution,
  or long-horizon behavior.**
- `code_001`–`code_003` ask the model to *predict* output of a snippet; the prediction is
  never executed. README §Limitations states this ("generated code is never executed").

**INFERRED:** fitness is a *short-answer QA score over six micro-capabilities*, with a
format penalty. It is a legitimate proxy for "does this agent configuration produce
clean short answers on this fixed item set", and an **illegitimate** proxy for
"how good is this agent at real software engineering".

---

## 7. Fitness aggregation semantics

**OBSERVED:** `FitnessCalculator.calculate` = arithmetic mean of per-task scores in [0,1]
(probe row 6: empty→0.0, all-correct→1.0, half→0.5).

Consequences worth stating explicitly:

1. **Binary tasks dominate by count.** 15 of 18 tasks are effectively binary (accepted /
   json_keys with no partial credit in practice); 3 (`contains` with weights) and
   `instr_002`'s 2-item weighting give partial credit. A single task on T6 = 1/6 = 0.1667
   of total fitness, so **one markdown-fenced JSON answer moves T6 fitness by 0.1667.**
2. **`best` vs `final_generation_mean` vs `mean_over_generations` are three different
   numbers** in every artifact. The dashboard surfaces `best` prominently; `best` is the
   maximum over generations and is the most optimistic of the three.
3. **Baseline is not in `fitness.best`.** For E1, `fitness.best` = 0.5556 (the best
   *evolved/initial* population member), while the manual baseline 0.6111 is stored
   separately. A reader who takes the dashboard's "best fitness 0.5556" for E1 and compares
   it to another experiment's `best` will misread the baseline comparison. (Reported in
   Report 5 §4.)

---

## 8. Phase 2 conclusion

| Question | Answer | Label |
|---|---|---|
| Does the evaluator implement its documented contracts? | Yes — 5/5 contract probes behave | MEASURED |
| Is the evaluator *correct* in the semantic sense? | **No.** 4 constructed false positives, ≥10 constructed false negatives | MEASURED |
| Do false negatives actually occur on real outputs? | **Yes — 60/355 correct outputs (16.9%) score 0** | MEASURED |
| Do false positives occur in the historical record? | **None observed** in 355 outputs | MEASURED |
| Are false positives *reachable*? | **Yes** — 3 of 18 tasks are trivially gameable by construction | MEASURED (constructed) |
| How much fitness is formatting noise? | **~12% overall, ~7% on T6** | DERIVED |
| Does the benchmark measure real engineering skill? | **No** — 18 closed-form short answers, no tools, no execution | OBSERVED |

**The fitness signal is real, deterministic and reproducible — and it is contaminated in
both directions.** It under-rewards correct answers that are formatted like an LLM formats
them, and it over-rewards outputs that satisfy a substring test without being right.
Since fitness is the objective of the entire evolutionary loop, both contaminations are
*selection pressures*.

This is the single most consequential finding of the audit for anyone asking
"does EvoAgent's output matter" — see Report 7.

---
*Evidence: `probes/evaluator_probe.txt`, `probes/output_quality_scan.{txt,json}`,
`probes/format_sensitivity_counterfactual.txt`, `probes/cache_mapping_report.txt`.
Evaluator untouched. Phase 2 status: COMPLETE.*
