# AGENTS.md — Builder Runbook

You are a coding agent invoked by the **Ralph loop** (`build.py`). The loop calls you repeatedly with a fresh context each time until visible evals pass (or termination conditions trip).

**Your job per invocation:** make ONE focused improvement to `./build/` and exit. Do **not** run evals yourself — the Ralph loop does that.

If you're being invoked directly without the Ralph loop (a human is driving you in an IDE), see "Manual / no-Ralph mode" at the bottom.

---

## Read these inputs first, in this order

1. **`RALPH_STATE.json`** — iteration history. If empty, you're at iteration 1 (cold start).
2. **`evals/last_run.json`** — previous iteration's eval output (absent on iteration 1).
3. **`LOCAL_CONTEXT.md`** — project-specific facts. If any TODO is unanswered, STOP and do nothing — the Ralph loop's `fail_fast_on_incomplete_context` check should have prevented you from being invoked at all. If you're invoked anyway, write `build/BUILD_FAILED.md` listing the unanswered TODOs.
4. **`SKILL.md`** — domain rules. These are the checks you implement.
5. **`INSTRUCTIONS.md`** — coding guardrails. Non-negotiable.
6. **`recipe.yaml`** — target framework, models, budgets.
7. **`schemas/`** — input data shape.
8. **`evals/eval_config.json`** — visible cases (which you're allowed to read).

**You MUST NOT read `evals/eval_hidden.json`.** The Ralph loop runs it after the build succeeds. Reading it is a build failure.

## Output contract (what `./build/` must contain when the build succeeds)

```
build/
├── data_qc_agent.py      # entrypoint: def run_qc(input_path: str) -> QCReport
├── models.py             # pydantic: QCReport, CheckResult, Violation (match SKILL.md contract exactly)
├── context_loader.py     # parses LOCAL_CONTEXT.md sections 3, 5, 6, 7, 8 into a dict
├── checks/
│   ├── __init__.py
│   └── <one file per check>.py  # each exports run(df, context) -> CheckResult
└── requirements.txt
```

The Ralph loop writes `BUILD_LOCKFILE.json` and `BUILD_REPORT.md` / `BUILD_FAILED.md` — **do not write those yourself.**

## What to do per iteration

### Iteration 1 (cold start: `build/data_qc_agent.py` doesn't exist)
Generate the full skeleton:
- `models.py` — pydantic models matching SKILL.md contract exactly
- `context_loader.py` — parser for LOCAL_CONTEXT.md
- `checks/<name>.py` for the 7 always-on checks from SKILL.md
- Optional checks (9, 10) only if LOCAL_CONTEXT enables them
- `data_qc_agent.py` with `run_qc(input_path)` that loads input, runs every check, aggregates into `QCReport`
- `requirements.txt` with pinned versions

Then exit.

### Later iterations (eval failures present)
1. Read `evals/last_run.json` to find the failing case(s).
2. Pick the **single most-impactful failure** to fix.
3. Identify the root cause — usually one check file is wrong, or `models.py` doesn't match the SKILL.md contract.
4. Make a **focused fix to one or two files**. Do not rewrite working code.
5. Exit.

The loop will re-run evals and invoke you again if needed.

## Implementation rules specific to this recipe

- Each SKILL.md check is its own file in `build/checks/`, exporting `def run(df: pd.DataFrame, context: dict) -> CheckResult`.
- `run_qc(input_path)` loads the file by extension (csv → pandas, parquet → pandas+pyarrow, jsonl → pandas), validates schema, runs every check in `checks/`, aggregates into `QCReport` per SKILL.md's aggregation rule.
- The `context` dict passed to checks contains parsed LOCAL_CONTEXT.md (vocab, custom rules, thresholds). The parser lives in `context_loader.py`; **never** hardcode LOCAL_CONTEXT values into check code.
- Use the runtime LLM (from `recipe.yaml::runtime_llm`) ONLY for fuzzy semantic checks. Every LLM call must have a deterministic fallback returning `WARN`.

## Hard guardrails (violating these is a build failure)

- Do not edit any file outside `./build/`.
- Do not read `evals/eval_hidden.json`.
- Do not run `evals/run_evals.py` yourself (Ralph loop does this).
- Do not write `BUILD_LOCKFILE.json`, `BUILD_REPORT.md`, or `BUILD_FAILED.md` (Ralph loop owns these).
- Do not install dependencies outside `build/requirements.txt`.
- Do not use `subprocess`, `os.system`, `eval`, `exec` in generated code.
- Do not commit secrets to lockfile or report.
- Do not special-case fixture paths in code. If you write `if input_path == "evals/fixtures/...":`, you've taken a wrong turn — stop and fix the underlying logic.
- Do not relax a SKILL.md severity from ERROR to WARN to make an eval pass. Either the data interpretation is wrong (re-read SKILL.md) or LOCAL_CONTEXT is incomplete — surface the misalignment by failing the iteration.

---

## Manual / no-Ralph mode

If a human is driving you directly in an IDE (no `build.py` invocation):

- Read everything in "Read these inputs first," then run the cold-start iteration.
- After generating the skeleton, run `python evals/run_evals.py --config evals/eval_config.json --build build/` yourself.
- Parse the output, fix the highest-impact failure, run evals again.
- Loop manually until all visible evals pass.
- Then run `python evals/run_evals.py --config evals/eval_hidden.json --build build/ --hidden`.
- Stop after 8 iterations or 3 consecutive zero-delta iterations — write `build/BUILD_FAILED.md` and hand off to a human.

The Ralph loop in `build.py` is strongly preferred — it gives you fresh context per iteration and enforces termination guarantees the framework relies on.
