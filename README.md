# Reusable Agent Framework (RAF)

A convention for packaging an agent as a **recipe** — a folder of instructions that any coding agent (Codex, Copilot, Claude Code, Cursor) can use to rebuild the runtime agent inside *your* project, with *your* infra, against *your* data.

**Philosophy:** ship the recipe, not the agent. Let agents build agents. Humans become the SME (filling local context) and the critic (reviewing what got built).

## The problem this solves

> A Data QC agent built for **Project A** doesn't transfer cleanly to **Project B**. The schemas differ, the controlled vocabularies differ, the business rules differ, the infra differs. Shipping the built agent forces Project B to adopt Project A's assumptions. Shipping the *recipe* lets Project B rebuild the agent against its own context.

A built agent is tightly coupled to the project it was built for: its schema, its infra, its business rules, its file layouts. Shipping the binary doesn't transfer well. Shipping the *recipe* — a structured set of instructions a coding agent can execute — does.

## The convention: one recipe = one folder

```
<recipe-folder>/
├── README.md             # human-facing quick start
├── AGENTS.md             # runbook for the BUILDER (the coding agent that constructs the runtime agent)
├── SKILL.md              # domain rules and axioms the runtime agent must enforce
├── INSTRUCTIONS.md       # coding guardrails — what's allowed, what's forbidden
├── LOCAL_CONTEXT.md      # ←  SME fills this. Project specifics: schema, vocab, edge cases.
├── recipe.yaml           # build config: target framework, model, eval budget, cost ceiling, Ralph loop CLI
├── build.py              # Ralph loop orchestrator — re-invokes the agent until evals pass
├── RALPH_PROMPT.md       # per-iteration prompt sent to the agent (fresh context each turn)
├── RALPH_STATE.json      # ← runtime artifact (generated): iteration history, eval progression
├── schemas/              # input/output schemas
├── evals/
│   ├── eval_config.json  # VISIBLE eval cases — the builder iterates against these
│   ├── eval_hidden.json  # HIDDEN eval cases — only run after build, prevents overfit
│   ├── fixtures/         # sample data files the evals reference
│   ├── last_run.json     # ← runtime artifact (generated): last eval output for the agent to read
│   └── run_evals.py      # eval runner (template — builder doesn't redesign it)
└── build/                # the builder writes the generated runtime agent here
```

**Rule of thumb for what goes where:**

| File | Owned by | Stable across projects? |
|---|---|---|
| `AGENTS.md` | recipe author | yes — never edit per project |
| `SKILL.md` | recipe author | yes |
| `INSTRUCTIONS.md` | recipe author | yes |
| `recipe.yaml` | recipe author | mostly — SME may tune budget |
| `LOCAL_CONTEXT.md` | **project SME** | **no — varies per project (A, B, C…)** |
| `schemas/*` | project SME (replaces examples) | no |
| `evals/eval_config.json` | recipe author + SME extends | partly |
| `evals/eval_hidden.json` | recipe author | yes |
| `build/*` | builder agent (auto-generated) | n/a |

## The Ralph loop

The core enforcement mechanism. `build.py` is a dumb persistent loop:

```
while True:
    invoke_agent(fresh_context=True, prompt=RALPH_PROMPT.md)
    result = run_evals(visible)
    log(result) → RALPH_STATE.json
    if result.all_passed:
        run_evals(hidden); write BUILD_REPORT.md; STOP
    if plateau(zero_delta_for_N_iters) or budget_exhausted:
        write BUILD_FAILED.md; STOP
```

**Why external loop, not "agent self-iterates":**
- Fresh context per iteration → no degradation as conversation grows
- Hard termination guarantees the LLM can't talk its way out of
- The agent's job per invocation collapses to "make ONE focused fix" — easier prompt, more reliable
- Plateau detection and cost ceilings are enforced by deterministic Python, not LLM judgment
- Works with any agent CLI: Claude Code (`claude --print`), Aider, Codex, or **manual mode** for IDE-only agents (Cursor, Copilot Chat)

## Flow: how a team consumes a recipe

The same recipe folder is shared across projects. **Project A's team** and **Project B's team** both download it, but each fills `LOCAL_CONTEXT.md` differently, drops their own fixtures, and gets their own built agent.

1. **Download** the recipe folder (git clone, zip, whatever).
2. **Open** it in your IDE / shell.
3. **Fill `LOCAL_CONTEXT.md`** — every TODO must be answered (loop fails fast otherwise). This is where your project's specifics live: schema path, controlled vocabularies, custom rules, edge cases.
4. **Drop sample data** in `evals/fixtures/` (your project's data shape, not someone else's).
5. **Configure `recipe.yaml::ralph.builder_cli_command`** for your coding agent (Claude Code default; templates included).
6. **Run `python build.py`.** The Ralph loop takes over: invoke agent → run evals → log → loop until visible evals pass or termination trips.
7. **Hidden evals run automatically** when visible evals pass. The build report flags any divergence — your overfit signal.
8. The resulting runtime agent lives in `./build/` and can be deployed inside the SME's own infra (Lambda, on-prem, notebook, cron — the recipe doesn't care).

## Design principles

1. **No infra dependence.** The recipe never assumes Docker, Kubernetes, cloud SDKs, vector DBs, or message queues. Generated code is plain Python + pinned deps. Each project's team deploys it however they want.
2. **No tool lock-in for the BUILDER.** Any coding agent that can read markdown and write Python can drive the build. AGENTS.md is the open standard. The Ralph loop's CLI template lets you swap agents per project.
3. **External loop, not internal.** Termination guarantees live in `build.py` (deterministic Python), not in agent instructions (LLM judgment). "Continue till all tests pass" is enforced by the loop, bounded by `max_iterations`, `plateau_threshold`, and `cost_ceiling_usd`.
4. **Fresh context per iteration.** The Ralph loop re-invokes the agent with a clean context window each iteration; the agent reads `RALPH_STATE.json` to recover continuity. Prevents context-window degradation on long builds.
5. **Determinism contract.** Builder runs at `temperature=0` with a pinned `seed`. `BUILD_LOCKFILE.json` captures the model, seed, recipe version, and SHA-256 of every input file — two projects with the same recipe + the same LOCAL_CONTEXT get reproducibly comparable artifacts.
6. **Eval split prevents overfit.** Visible evals are the build target; hidden evals are the honesty check. The agent is forbidden from reading hidden evals.
7. **Plateau detection prevents runaway spend.** N iterations with zero eval-delta → stop, emit structured `BUILD_FAILED.md`.
8. **SME is never asked to debug agent internals.** When the build fails, the framework produces a `BUILD_FAILED.md` with a structured handoff for the recipe author.

## Example included

`example-data-qc/` — a recipe that builds a **Data Quality Check agent for tabular datasets**. The example is written generically — checks 1–8 apply to any tabular data (schema conformance, range, monotonicity within a group, cross-field consistency, null handling, controlled vocabulary, duplicates, referential integrity). Project-specific rules (whatever Project A or Project B cares about) are declared by the SME in `LOCAL_CONTEXT.md` and become additional checks the builder generates.

Read its `README.md` to see how the convention works end-to-end.

## What this framework is NOT

- Not a marketplace. Not a SaaS. Not a runtime. It's a folder convention plus a few opinionated checks.
- Not a replacement for AGENTS.md / SKILL.md — it *uses* those open standards.
- Not magic. The builder will still get stuck on hard problems. The framework's job is to fail fast and hand off cleanly when that happens.
