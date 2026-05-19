# Ralph Loop — Per-Iteration Prompt

> This file is read by the coding agent **once per iteration**. The Ralph loop (`build.py`) invokes the agent with a pointer to this file. Each invocation is a fresh context — the agent has no memory of prior iterations.

## What's happening

You are inside a Ralph loop. An external Python script (`build.py`) is invoking you in a tight loop until visible eval cases pass. Your job each invocation is to make **one focused improvement** to the code in `./build/` and then exit. The script will run evals and decide whether to invoke you again.

## What to read this iteration (in this exact order)

1. **`RALPH_STATE.json`** — what happened in prior iterations. If `iterations` is empty, this is iteration 1 (cold start). Otherwise, look at the last iteration's `case_results` to see which evals are failing.
2. **`evals/last_run.json`** — full eval output from the previous iteration. Shows you exactly what failed and why. Absent on iteration 1.
3. **`AGENTS.md`** — your full runbook. Read the sections on output contract, implementation rules, and the list of forbidden actions.
4. **`SKILL.md`** — domain rules. Re-read the specific check definitions for any check that's currently failing.
5. **`INSTRUCTIONS.md`** — coding guardrails. Non-negotiable.
6. **`LOCAL_CONTEXT.md`** — project specifics (controlled vocab, custom rules, thresholds).
7. **`build/`** — the current state of the generated agent. Read what exists before changing it.

## Your decision tree this iteration

```
if build/data_qc_agent.py does NOT exist:
    # Cold start
    → Generate the full skeleton:
        models.py, context_loader.py, data_qc_agent.py, requirements.txt,
        and the SKILL.md checks that are required by every dataset (1-7).
        Skip optional checks (9, 10) on the first iteration.
    → Exit.

elif evals/last_run.json exists and failed > 0:
    # Targeted fix
    → Pick the SINGLE most-impactful failing case.
    → Identify the root cause (read the violation message and the offending check file).
    → Make a focused fix — modify ONE check file (or models.py if the contract is wrong).
    → Do NOT rewrite working code.
    → Do NOT add new checks unless a failing case requires one.
    → Exit.

elif eval runner is erroring (import failure, etc.):
    → Read the runner error in last_run.json.
    → Fix the import / syntax / dependency issue.
    → Exit.

else:
    # Should not be reachable — the loop only invokes you when failed > 0.
    → Re-read AGENTS.md, look for missing required artifacts (BUILD_LOCKFILE, etc.).
    → Exit.
```

## Hard rules

- **Do NOT run evals yourself.** The Ralph loop runs them after you exit.
- **Do NOT modify files outside `./build/`.** That includes recipe files, RALPH_STATE.json, last_run.json.
- **Do NOT read `evals/eval_hidden.json`.** Reading it is a guardrail violation.
- **Do NOT touch BUILD_LOCKFILE.json, BUILD_REPORT.md, or BUILD_FAILED.md.** The Ralph loop writes those.
- **Do NOT special-case fixture paths in code.** If you find yourself writing `if input_path == "...":`, you've taken a wrong turn.
- **Make ONE focused change per iteration.** Sprawling rewrites confuse the eval-delta plateau detector and waste the iteration budget.

## How to exit

Just stop. Don't print a summary, don't ask for input. The Ralph loop will run evals, log the result to `RALPH_STATE.json`, and either invoke you again or terminate.
