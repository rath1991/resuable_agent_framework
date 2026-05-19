# INSTRUCTIONS.md — Coding Guardrails

Non-negotiable rules for the code the builder generates inside `./build/`. Violating any of these is a build failure.

## Language and dependencies

- **Language:** Python 3.11+
- **Allowed dependencies (must be pinned in `requirements.txt`):**
  - `pydantic >= 2.0`
  - `pandas >= 2.0`
  - `pyarrow` (only if input format is parquet)
  - `python-dateutil`
  - The LLM SDK declared in `recipe.yaml::llm.provider` (`anthropic` or `openai`)
- **Forbidden dependencies:**
  - Any cloud SDK: `boto3`, `google-cloud-*`, `azure-*`
  - Any orchestration runtime: `airflow`, `prefect`, `dagster`, `kubernetes`
  - Any vector DB or embedding store
  - Any messaging: `kafka-python`, `pika`, `redis`
  - Any agent framework heavier than what's needed (don't pull in `langchain` for a rule engine)

If `recipe.yaml::target.framework` is `langgraph`, you may add `langgraph` and `langchain-core`. Otherwise, plain Python.

## Project layout (exact)

```
build/
├── data_qc_agent.py    # entrypoint, ~50-100 lines
├── models.py           # pydantic models from SKILL.md output contract
├── context_loader.py   # parses LOCAL_CONTEXT.md into a dict
├── checks/
│   ├── __init__.py
│   └── <check_name>.py  # one file per check, function `run(df, context)`
├── requirements.txt
├── BUILD_LOCKFILE.json
└── BUILD_REPORT.md (or BUILD_FAILED.md)
```

## Code style

- Type hints on every function signature.
- All data structures are pydantic models (no untyped dicts crossing module boundaries except the parsed LOCAL_CONTEXT, which is a `dict[str, Any]` and validated at use).
- One file per concern. No 500-line files.
- No global mutable state.
- Pure functions where possible; if a check needs IO, isolate it in a thin shell.

## Runtime guardrails (the generated agent must enforce these)

- **No network calls** except to the LLM provider declared in `recipe.yaml`.
- **No file writes** outside the path the caller passes in (or the build dir during construction).
- **No subprocess execution.** No `os.system`, no `subprocess.run`, no `eval`, no `exec`.
- **All LLM calls** use `temperature=0` and a declared `max_tokens`.
- **Every LLM call has a deterministic fallback** — if the LLM is unreachable, the check returns `WARN` with a clear "fuzzy check unavailable" message, not a crash.

## Error handling

- Validate the input file at the entrypoint with pydantic (parse a sample, fail fast on schema mismatch).
- Inside each check, catch all exceptions and return a `CheckResult` with `verdict="FAIL"` and a violation describing the exception. A single broken check must not crash the run.
- Never swallow errors silently.

## Logging

- Use stdlib `logging`. No `print()` in the generated code.
- Structured log lines: include `check_name`, `rows_checked`, `verdict`.
- Default level: `INFO`. Toggleable via `LOG_LEVEL` env var.

## Secrets

- Read LLM API keys from env vars (`ANTHROPIC_API_KEY` / `OPENAI_API_KEY`). Never hardcode.
- Never write secrets to `BUILD_LOCKFILE.json` or `BUILD_REPORT.md`.

## Determinism

- The LLM call (only used for fuzzy checks) must include `temperature=0` and the seed from `recipe.yaml::llm.seed` when the SDK supports it.
- `BUILD_LOCKFILE.json` must record: model name, seed, recipe version, SHA-256 of every recipe file read.

## What "done" looks like for the generated agent

A user can run, from any directory:

```bash
pip install -r build/requirements.txt
python build/data_qc_agent.py path/to/their/data.csv
```

…and get a `QCReport` JSON printed to stdout, with exit code 0 (PASS / WARN) or 1 (FAIL). No env setup beyond pip + (optional) API key.
