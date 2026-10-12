# 02 — Evaluator sensitivity: shipped v1 vs versioned v2

**Generated:** 2026-10-09  
**Labels:** per-output scores MEASURED; means/deltas DERIVED  
**Provider calls:** 0  **Model pulls:** 0  **Authorization gates opened:** 0  
**Historical artifacts recomputed/modified:** none

## 1. What was done

The 355 real model outputs that the 2026-10-08 audit mapped out of `results/research_cache.json` (780 entries) and `results/final/e0_calibration/e0_cache.json` (12 entries) were re-scored offline with two scorers:

| Scorer | Module | Status |
|---|---|---|
| **v1 (shipped)** | `evoagent.evaluation.evaluator.Evaluator` | frozen; still the default in every runner; produced every historical artifact |
| **v2 (new)** | `evoagent.evaluation.evaluator_v2.EvaluatorV2` | format-tolerant successor; must be selected explicitly; stamps `scorer_version="v2"` on every result |

v1 was **not** modified. v2 is a new module, so E0–E15 and E16 numbers remain exactly as recorded.

## 2. Headline result (DERIVED)

| Slice | n | v1 mean | v2 mean | Delta |
|---|---|---|---|---|
| All mapped real outputs | 355 | 0.8197 | 0.9718 | **+0.1521** |
| T6 subset (the set every ablation ran) | 121 | 0.8926 | 0.9835 | **+0.0909** |

Full-credit count rises from **291** to **345**; false negatives fall from **64** to **10** (54 closed, 0 regressions).

## 3. Per-task detail (MEASURED / DERIVED)

| Task | Mode | n | v1 mean | v2 mean | Delta | v1 FN | v2 FN |
|---|---|---|---|---|---|---|---|
| `struct_001` | json_keys | 20 | 0.5000 | 1.0000 | +0.5000 | 10 | 0 |
| `struct_003` | json_keys | 20 | 0.5000 | 1.0000 | +0.5000 | 10 | 0 |
| `struct_002` | json_keys | 20 | 0.5500 | 1.0000 | +0.4500 | 9 | 0 |
| `ver_002` | accepted | 20 | 0.5000 | 0.9000 | +0.4000 | 10 | 2 |
| `code_002` | accepted | 20 | 0.7500 | 0.9500 | +0.2000 | 5 | 1 |
| `reas_003` | accepted | 20 | 0.7500 | 0.9500 | +0.2000 | 5 | 1 |
| `code_003` | accepted | 20 | 0.8000 | 0.9500 | +0.1500 | 4 | 1 |
| `reas_002` | accepted | 21 | 0.8571 | 1.0000 | +0.1429 | 3 | 0 |
| `plan_003` | accepted | 13 | 0.6923 | 0.7692 | +0.0769 | 4 | 3 |
| `plan_002` | accepted | 19 | 0.9474 | 1.0000 | +0.0526 | 1 | 0 |
| `code_001` | accepted | 20 | 0.9500 | 1.0000 | +0.0500 | 1 | 0 |
| `instr_001` | accepted | 21 | 1.0000 | 1.0000 | +0.0000 | 0 | 0 |
| `instr_002` | contains | 21 | 1.0000 | 1.0000 | +0.0000 | 0 | 0 |
| `instr_003` | contains | 21 | 1.0000 | 1.0000 | +0.0000 | 0 | 0 |
| `plan_001` | accepted | 19 | 1.0000 | 1.0000 | +0.0000 | 0 | 0 |
| `reas_001` | accepted | 21 | 1.0000 | 1.0000 | +0.0000 | 0 | 0 |
| `ver_001` | accepted | 20 | 0.9000 | 0.9000 | +0.0000 | 2 | 2 |
| `ver_003` | contains | 19 | 1.0000 | 1.0000 | +0.0000 | 0 | 0 |

## 4. Constructed adversarial cases (MEASURED)

Inputs are verbatim from audit report 2 §2/§3. Both scorers are shown so v1's frozen behaviour is visible.

| Task | Constructed output | v1 | v2 | v2 verdict |
|---|---|---|---|---|
| `ver_003` | `TRUE because a> b so b is largest, and the claim is not false.` | 1.0000 | 1.0000 | still 1.0 — residual contract gap |
| `ver_003` | `This answer mentions nothing about the function but the word false...` | 1.0000 | 1.0000 | still 1.0 — residual contract gap |
| `instr_003` | `I used a maple tree and a brightly lit clockwise path.` | 1.0000 | 0.0000 | 0.0 — closed |
| `struct_003` | `{"host": "db-primary", "port": "5432"}` | 1.0000 | 0.5000 | 0.5 — port no longer matches; never full credit |

## 5. False negatives closed by v2 (MEASURED)

54 of the 64 v1 false negatives are closed:

| Task | Output (truncated) | v1 | v2 |
|---|---|---|---|
| `struct_003` | ````json\n{"host": "db-primary", "port": 5432}\n```` | 0.0000 | 1.0000 |
| `struct_003` | ````json\n{\n  "host": "db-primary",\n  "port": 5432\n}\n```` | 0.0000 | 1.0000 |
| `struct_002` | ````json\n{\n  "date": "2026-09-17"\n}\n```` | 0.0000 | 1.0000 |
| `struct_003` | ````json\n{\n  "host": "db-primary",\n  "port": 5432\n}\n```` | 0.0000 | 1.0000 |
| `reas_003` | `**20**\n\nLet Bob's current age = B, so Alice's age = 2B.\n\nIn 5 y...` | 0.0000 | 1.0000 |
| `plan_003` | `**C**\n\nThe full dependency chain is: **C → A → B → D → E** (prepa...` | 0.0000 | 1.0000 |
| `struct_001` | ````json\n{\n  "name": "ada",\n  "role": "programmer"\n}\n```` | 0.0000 | 1.0000 |
| `code_002` | `**3**` | 0.0000 | 1.0000 |
| `ver_002` | ``SyntaxError`` | 0.0000 | 1.0000 |
| `ver_002` | `**SyntaxError**` | 0.0000 | 1.0000 |
| `ver_002` | ``SyntaxError`` | 0.0000 | 1.0000 |
| `struct_001` | ````json\n{\n  "name": "ada",\n  "role": "programmer"\n}\n```` | 0.0000 | 1.0000 |
| `ver_002` | ``SyntaxError`` | 0.0000 | 1.0000 |
| `struct_001` | ````json\n{"name": "ada", "role": "programmer"}\n```` | 0.0000 | 1.0000 |
| `struct_001` | ````json\n{\n  "name": "ada",\n  "role": "programmer"\n}\n```` | 0.0000 | 1.0000 |
| `ver_002` | `**SyntaxError**` | 0.0000 | 1.0000 |
| `struct_002` | ````json\n{\n  "date": "2026-09-17"\n}\n```` | 0.0000 | 1.0000 |
| `struct_001` | ````json\n{\n  "name": "ada",\n  "role": "programmer"\n}\n```` | 0.0000 | 1.0000 |
| `reas_002` | `**12**` | 0.0000 | 1.0000 |
| `struct_002` | ````json\n{"date": "2026-09-17"}\n```` | 0.0000 | 1.0000 |
| `struct_001` | `Here is the requested JSON object:\n\n```json\n{"name": "ada", "rol...` | 0.0000 | 1.0000 |
| `ver_002` | `**SyntaxError**` | 0.0000 | 1.0000 |
| `struct_002` | ````json\n{\n  "date": "2026-09-17"\n}\n```` | 0.0000 | 1.0000 |
| `code_002` | `**3**` | 0.0000 | 1.0000 |
| `reas_002` | `**12**` | 0.0000 | 1.0000 |
| `code_003` | `**[0, 1, 4]**\n\n**Explanation:**\n\n- `range(3)` produces the valu...` | 0.0000 | 1.0000 |
| `struct_003` | ````json\n{\n  "host": "db-primary",\n  "port": 5432\n}\n```` | 0.0000 | 1.0000 |
| `ver_002` | `**SyntaxError**` | 0.0000 | 1.0000 |
| `reas_003` | `**20**\n\n(Bob is 10, Alice is 20. In 5 years: 25 + 15 = 40 ✓)` | 0.0000 | 1.0000 |
| `reas_003` | `**20**\n\n**Verification:** Alice is 20 and Bob is 10. In 5 years, ...` | 0.0000 | 1.0000 |
| `code_003` | `## Tracing Through the List Comprehension\n\n| `i` | `i * i` |\n|--...` | 0.0000 | 1.0000 |
| `struct_003` | ````json\n{\n  "host": "db-primary",\n  "port": 5432\n}\n```` | 0.0000 | 1.0000 |
| `code_002` | `**3**` | 0.0000 | 1.0000 |
| `reas_002` | `**12**` | 0.0000 | 1.0000 |
| `struct_001` | ````json\n{\n  "name": "ada",\n  "role": "programmer"\n}\n```` | 0.0000 | 1.0000 |
| `code_001` | `**3**` | 0.0000 | 1.0000 |
| `reas_003` | `**20**` | 0.0000 | 1.0000 |
| `ver_002` | `**SyntaxError**` | 0.0000 | 1.0000 |
| `struct_001` | ````json\n{\n  "name": "ada",\n  "role": "programmer"\n}\n```` | 0.0000 | 1.0000 |
| `struct_002` | ````json\n{\n  "date": "2026-09-17"\n}\n```` | 0.0000 | 1.0000 |
| … | (14 more, see the JSON artifact) | | |

## 6. False negatives that remain under v2, with reasons

| Reason | Count |
|---|---|
| accepted: no alias matches the whole answer or its first line, so an explanatory sentence or a differently worded but correct answer still scores 0 | 10 |

Representative remaining false negatives (verbatim):

- `code_003` → `## Predicting the Output\n\nLet me evaluate the list comprehension step by step:\n\n```...`
- `plan_003` → `Looking at the dependencies:\n\n- **C → A** (ingredients before preheat)\n- **A → B** (...`
- `ver_001` → `## Analysis\n\nThe expression `'a' + 1` attempts to concatenate a **string** (`'a'`) wi...`
- `ver_002` → `## Classification\n\nThe student's code:\n```python\nmessage = "hello\n```\n\nThis is a...`
- `ver_002` → `## Error Classification\n\nThe missing closing quotation mark results in an unterminate...`
- `code_002` → `The set removes duplicates, so the unique elements are {1, 2, 3}, which gives a length ...`
- `ver_001` → `## Analysis\n\nThe expression `'a' + 1` attempts to use the `+` operator to concatenate...`
- `plan_003` → `## Dependency Analysis\n\n| Dependency | Meaning |\n|---|---|\n| C → A | Ingredients be...`
- `reas_003` → `## Solution\n\nLet Bob's age = **B** and Alice's age = **A**\n\n**Setting up equations:...`
- `plan_003` → `The dependencies state: C before A, A before B, D before E, and E last. This gives the ...`

## 7. Unrescorable outputs

**None.** Every one of the 355 mapped outputs is a non-empty string that both scorers can at least attempt; 0 outputs are unrescorable. Outputs whose model call *failed* never reached this set — they are recorded as `failure.json` in the experiment artifacts, not here.

## 8. What v2 deliberately does not fix

- ver_003: a 'contains' contract scores on the token 'false', so an answer stating the opposite verdict ('... the claim is not false') or an irrelevant answer that merely mentions the word still scores 1.0. v1 and v2 behave identically here; the fix belongs in the benchmark contract (an 'accepted' verdict token), not in the evaluator.
- 'accepted' mode still requires the whole answer (or its first non-empty line) to match an alias, so an explanatory sentence such as 'The first step is to boil water.' still scores 0 unless it is listed as an alias.
- v2 is not the default scorer. evoagent.evaluation.evaluator.Evaluator (v1) remains the default in every runner so that historical numbers stay comparable. Record scorer_version='v2' in any new artifact.

## 9. Caveats

- v2 is NOT the default scorer; every historical artifact is v1 and is never recomputed.
- The delta is a counterfactual (DERIVED): what the same outputs would have scored under v2.
- No significance test is implied; this measures scoring sensitivity, not model quality.
- v2 does not close the ver_003 'contains' negation channel - see known_limitations.

---

Machine-readable twin: [`02_evaluator_sensitivity.json`](02_evaluator_sensitivity.json).
