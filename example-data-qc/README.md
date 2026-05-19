# Recipe: Data QC Agent (Tabular Datasets)

Builds a runtime agent that validates a tabular dataset against schema, range, monotonicity, cross-field, null, controlled-vocabulary, duplicate, and referential-integrity rules. Project-specific rules (whatever **Project A**, **Project B**, etc. care about) are declared by the SME in `LOCAL_CONTEXT.md` and become additional checks the builder generates.

The runtime agent is plain Python — no infra needed to deploy.

## Quick start (for the project SME)

1. **Fill `LOCAL_CONTEXT.md`.** Every `TODO` must be answered. Leaving any blank will fail the build fast.
2. **Replace `schemas/input_schema.example.json`** with your real schema.
3. **Drop 1–3 sample data files** into `evals/fixtures/` (CSV / Parquet / JSONL matching your schema).
4. **Extend `evals/eval_config.json`** with at least 3 project-specific cases (1 valid, 2 invalid that you know should fail).
5. **Set your LLM API key** as an env var (`ANTHROPIC_API_KEY` or `OPENAI_API_KEY` depending on `recipe.yaml`).
6. **Configure the builder CLI** in `recipe.yaml::ralph.builder_cli_command` (Claude Code is the default; templates for Aider / Codex / manual mode are included as comments).
7. **Run the Ralph loop:**
   ```bash
   pip install pyyaml pandas pydantic
   python build.py
   ```
   The loop re-invokes the coding agent with a fresh context each iteration until all visible evals pass — or it hits the plateau / iteration-budget / cost-ceiling termination conditions defined in `recipe.yaml`. Hidden evals run automatically on success. Output lands in `./build/`.

### Manual mode (any IDE-based agent: Cursor, Copilot Chat, etc.)

If your agent doesn't have a non-interactive CLI:
```bash
python build.py --manual
```
The loop will print the per-iteration prompt, you run your agent yourself, hit Enter when it's done, and the loop runs evals and decides whether to continue.

## What you'll get in `./build/`

```
build/
├── data_qc_agent.py        # entrypoint — call `run_qc(input_path) -> QCReport`
├── checks/                 # one file per check
├── models.py               # pydantic models for input + QCReport
├── requirements.txt        # pinned deps
├── BUILD_LOCKFILE.json     # graph topology + model + seed (for reproducibility)
└── BUILD_REPORT.md         # what was built, visible eval pass rate, hidden eval pass rate
```

## How to deploy it (no infra needed)

The generated agent is a Python module. Run it however you want:
- `python build/data_qc_agent.py path/to/data.csv` (CLI)
- `from build.data_qc_agent import run_qc; run_qc("path/to/data.csv")` (import)
- Wrap in your team's Lambda / Airflow DAG / Databricks notebook / cron job — the recipe doesn't care.

## If the build fails

You'll see `build/BUILD_FAILED.md` instead of `BUILD_REPORT.md`. It's written by the Ralph loop (not the agent) and contains a structured failure report:
- Termination reason: `plateau`, `budget_exhausted`, `local_context_incomplete`, `user_aborted`
- Per-iteration eval progression (which cases newly passed / newly failed each iteration)
- Cases that never passed and the last error for each
- Copy-paste-ready handoff for the recipe author

Do **not** try to manually patch the generated code. Update `LOCAL_CONTEXT.md` (most failures are missing or under-specified context) and re-run `python build.py`. The Ralph loop will start from scratch.

## Iteration history

While the loop is running, `RALPH_STATE.json` (next to `build.py`) is updated after every iteration with the current eval-passing count and timestamps. Tail it with:
```bash
watch -n 2 'jq ".iterations | last" RALPH_STATE.json'
```

## A note on project naming

This recipe is generic. Throughout the docs you'll see references to **"Project A"** and **"Project B"** — these are placeholders for "whatever project is consuming this recipe." The same recipe folder ships once; each project (A, B, C, …) fills its own `LOCAL_CONTEXT.md` and gets its own built agent against its own data. None of the recipe files mention any specific domain — that's intentional.
