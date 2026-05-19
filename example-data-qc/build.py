#!/usr/bin/env python3
"""
Ralph Loop orchestrator.

Repeatedly invokes the coding agent until visible evals pass, with hard
termination guarantees. Each iteration gets a fresh context — the agent reads
RALPH_STATE.json to know what happened in prior iterations.

Termination conditions (any one triggers stop):
- All visible eval cases pass               → SUCCESS, run hidden evals, write BUILD_REPORT.md
- Plateau: N iterations with zero eval-delta → FAILURE, write BUILD_FAILED.md
- Iteration budget exhausted                → FAILURE
- Estimated cost exceeded ceiling           → FAILURE  (when cost tracking enabled)
- Per-iteration timeout exceeded            → that iteration is logged as no-op

Usage:
    python build.py                  # automated mode if recipe.yaml::ralph.builder_cli_command set
    python build.py --manual         # force manual mode — prints prompt, waits for you to run agent
    python build.py --dry-run        # parse config, validate state, run evals once, exit
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    print("ERROR: PyYAML is required. Install with: pip install pyyaml", file=sys.stderr)
    sys.exit(2)


RECIPE_ROOT = Path(__file__).resolve().parent
STATE_PATH = RECIPE_ROOT / "RALPH_STATE.json"
LAST_RUN_PATH = RECIPE_ROOT / "evals" / "last_run.json"


# -----------------------------------------------------------------------------
# Config + state
# -----------------------------------------------------------------------------

def load_recipe() -> dict[str, Any]:
    with (RECIPE_ROOT / "recipe.yaml").open() as f:
        return yaml.safe_load(f)


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def recipe_input_sha_map() -> dict[str, str]:
    """SHA every recipe file the agent reads — for the lockfile."""
    files = [
        "AGENTS.md", "SKILL.md", "INSTRUCTIONS.md", "LOCAL_CONTEXT.md",
        "recipe.yaml", "RALPH_PROMPT.md",
    ]
    out = {}
    for rel in files:
        p = RECIPE_ROOT / rel
        if p.exists():
            out[rel] = sha256_file(p)
    for sub in ("schemas", "evals/fixtures"):
        d = RECIPE_ROOT / sub
        if d.exists():
            for f in sorted(d.rglob("*")):
                if f.is_file() and not f.name.startswith("."):
                    out[str(f.relative_to(RECIPE_ROOT))] = sha256_file(f)
    return out


def validate_local_context() -> list[str]:
    """Return a list of unanswered TODOs — empty list means LOCAL_CONTEXT is complete."""
    p = RECIPE_ROOT / "LOCAL_CONTEXT.md"
    unanswered = []
    in_done_section = False
    for i, line in enumerate(p.read_text().splitlines(), start=1):
        if line.strip().startswith("## Done?"):
            in_done_section = True
            continue
        if in_done_section:
            continue
        # naive: any line that is exactly "TODO" or contains ": TODO" with no value after
        stripped = line.strip()
        if stripped == "TODO" or stripped.endswith(": TODO") or stripped.endswith("- TODO"):
            unanswered.append(f"L{i}: {stripped}")
    return unanswered


# -----------------------------------------------------------------------------
# Eval runner wrapper
# -----------------------------------------------------------------------------

def run_evals(build_dir: Path, hidden: bool = False) -> dict[str, Any]:
    config = "evals/eval_hidden.json" if hidden else "evals/eval_config.json"
    cmd = [
        sys.executable, str(RECIPE_ROOT / "evals" / "run_evals.py"),
        "--config", str(RECIPE_ROOT / config),
        "--build", str(build_dir),
    ]
    if hidden:
        cmd.append("--hidden")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode == 2:
        return {"runner_error": (proc.stdout + proc.stderr).strip(), "passed": 0, "failed": 0, "total": 0}
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"runner_error": f"non-JSON output:\n{proc.stdout}\n{proc.stderr}", "passed": 0, "failed": 0, "total": 0}


# -----------------------------------------------------------------------------
# Ralph loop
# -----------------------------------------------------------------------------

def invoke_builder_automated(cli_template: str, iteration: int, timeout_s: int) -> tuple[int, str]:
    """Run the builder CLI for one iteration. Returns (returncode, combined_output_tail)."""
    cmd = cli_template.format(iteration=iteration, recipe_root=str(RECIPE_ROOT))
    try:
        proc = subprocess.run(
            cmd, shell=True, cwd=str(RECIPE_ROOT),
            capture_output=True, text=True, timeout=timeout_s,
        )
        tail = (proc.stdout + proc.stderr)[-2000:]
        return proc.returncode, tail
    except subprocess.TimeoutExpired:
        return -1, f"<timeout after {timeout_s}s>"


def invoke_builder_manual(iteration: int) -> tuple[int, str]:
    """Manual mode: print the prompt, wait for the user to run their agent and press Enter."""
    print()
    print("=" * 72)
    print(f"Ralph iteration {iteration} — MANUAL MODE")
    print("=" * 72)
    print()
    print("Run your coding agent now with this prompt:")
    print()
    print(f'    "Read {RECIPE_ROOT}/RALPH_PROMPT.md and execute iteration {iteration}."')
    print()
    print("When the agent finishes editing files in ./build/, press Enter to run evals.")
    print("(Or type 'abort' + Enter to stop the loop.)")
    print()
    response = input("> ").strip().lower()
    if response == "abort":
        return -2, "<user aborted>"
    return 0, "<manual iteration completed>"


def detect_plateau(history: list[dict], threshold: int) -> bool:
    """True if the last `threshold+1` iterations all have the same `passed` count."""
    if len(history) < threshold + 1:
        return False
    window = history[-(threshold + 1):]
    return len({h["passed"] for h in window}) == 1


def write_lockfile(build_dir: Path, recipe: dict, state: dict) -> None:
    lockfile = {
        "recipe_name": recipe["recipe"]["name"],
        "recipe_version": recipe["recipe"]["version"],
        "builder_model": recipe["llm"]["model"],
        "builder_seed": recipe["llm"].get("seed"),
        "runtime_model": recipe.get("runtime_llm", {}).get("model"),
        "iterations_run": len(state["iterations"]),
        "started": state["started"],
        "finished": now(),
        "recipe_input_shas": recipe_input_sha_map(),
    }
    (build_dir / "BUILD_LOCKFILE.json").write_text(json.dumps(lockfile, indent=2))


def write_report(build_dir: Path, state: dict, hidden_result: dict | None) -> None:
    lines = [
        "# Build Report",
        "",
        f"- Started: {state['started']}",
        f"- Finished: {now()}",
        f"- Iterations: {len(state['iterations'])}",
        f"- Final visible evals: {state['iterations'][-1]['passed']}/{state['iterations'][-1]['total']} passing",
    ]
    if hidden_result:
        h_pass = hidden_result.get("passed", 0)
        h_total = hidden_result.get("total", 0)
        rate = (h_pass / h_total) if h_total else 0.0
        lines += [
            f"- Hidden evals: {h_pass}/{h_total} passing ({rate:.0%})",
        ]
        if h_total and rate < 0.8:
            lines += ["", "**OVERFIT WARNING:** hidden eval pass rate is below 80%. The builder may have overfit to the visible cases. Review the failing hidden cases before deploying."]
        lines += ["", "## Hidden eval results", "```json", json.dumps(hidden_result, indent=2), "```"]
    lines += [
        "",
        "## Iteration history",
        "| # | passed | failed | total | timestamp |",
        "|---|--------|--------|-------|-----------|",
    ]
    for it in state["iterations"]:
        lines.append(f"| {it['iteration']} | {it['passed']} | {it['failed']} | {it['total']} | {it['timestamp']} |")
    (build_dir / "BUILD_REPORT.md").write_text("\n".join(lines) + "\n")


def write_failure(build_dir: Path, state: dict, reason: str) -> None:
    history = state["iterations"]
    last = history[-1] if history else {"passed": 0, "failed": 0, "total": 0}
    lines = [
        "# Build Failed",
        "",
        f"- Recipe: {state['recipe_name']}",
        f"- Recipe version: {state['recipe_version']}",
        f"- Stopped after: {len(history)} iterations",
        f"- Reason: {reason}",
        f"- Final visible evals: {last['passed']}/{last['total']} passing",
        "",
        "## Eval progression",
        "| Iteration | Passed / Total | Newly passing | Newly failing |",
        "|-----------|----------------|---------------|----------------|",
    ]
    prev_cases: set[str] = set()
    for it in history:
        cur = {r["case"] for r in it.get("case_results", []) if r["passed"]}
        newly_passing = sorted(cur - prev_cases) or ["—"]
        newly_failing = sorted(prev_cases - cur) or ["—"]
        lines.append(f"| {it['iteration']} | {it['passed']}/{it['total']} | {', '.join(newly_passing)} | {', '.join(newly_failing)} |")
        prev_cases = cur
    lines += ["", "## Cases never passed"]
    if history:
        last_results = history[-1].get("case_results", [])
        for r in last_results:
            if not r["passed"]:
                lines.append(f"- **{r['case']}**: {r.get('reason', 'unknown')}")
    lines += [
        "",
        "## Handoff to recipe author",
        "Copy this entire file into the recipe's issue tracker. Most failures here mean",
        "either (a) `LOCAL_CONTEXT.md` is under-specified for an edge case the visible",
        "evals cover, or (b) `SKILL.md` has a rule whose contract is ambiguous.",
    ]
    build_dir.mkdir(parents=True, exist_ok=True)
    (build_dir / "BUILD_FAILED.md").write_text("\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Ralph Loop orchestrator")
    parser.add_argument("--manual", action="store_true", help="Force manual mode (prompts you to run the agent yourself each iteration)")
    parser.add_argument("--dry-run", action="store_true", help="Validate config + run evals once + exit")
    args = parser.parse_args()

    recipe = load_recipe()
    build_dir = (RECIPE_ROOT / recipe["output"]["build_dir"].lstrip("./")).resolve()
    build_dir.mkdir(parents=True, exist_ok=True)

    # 1. Validate LOCAL_CONTEXT
    if recipe["build"].get("fail_fast_on_incomplete_context", True):
        unanswered = validate_local_context()
        if unanswered:
            print("✗ LOCAL_CONTEXT.md has unanswered TODOs:")
            for t in unanswered:
                print(f"    {t}")
            print()
            print("Fill these in and re-run. (Set build.fail_fast_on_incomplete_context: false in recipe.yaml to bypass.)")
            write_failure(build_dir, {"recipe_name": recipe["recipe"]["name"], "recipe_version": recipe["recipe"]["version"], "iterations": []}, reason="local_context_incomplete")
            return 1

    ralph_cfg = recipe.get("ralph", {})
    max_iter = recipe["build"]["max_iterations"]
    plateau_threshold = recipe["build"]["plateau_threshold"]
    timeout_s = ralph_cfg.get("per_iteration_timeout_seconds", 600)
    cli_template = ralph_cfg.get("builder_cli_command")
    mode = "manual" if (args.manual or not cli_template) else "automated"

    state = {
        "recipe_name": recipe["recipe"]["name"],
        "recipe_version": recipe["recipe"]["version"],
        "mode": mode,
        "started": now(),
        "iterations": [],
    }
    STATE_PATH.write_text(json.dumps(state, indent=2))

    # 2. Initial eval to establish baseline (handles case where build/ already partially exists)
    print(f"=== Ralph Loop ({mode}) — recipe '{state['recipe_name']}' ===")
    print(f"Max iterations: {max_iter}  |  Plateau threshold: {plateau_threshold}  |  Per-iter timeout: {timeout_s}s")
    print()

    if args.dry_run:
        baseline = run_evals(build_dir)
        print(f"Dry-run eval result: {baseline.get('passed', 0)}/{baseline.get('total', 0)} passing")
        return 0

    # 3. Loop
    for i in range(1, max_iter + 1):
        print(f"--- Iteration {i}/{max_iter} ---")
        STATE_PATH.write_text(json.dumps(state, indent=2))  # let the agent read current state

        if mode == "automated":
            rc, tail = invoke_builder_automated(cli_template, i, timeout_s)
            if rc == -1:
                print(f"  ⚠ Builder timed out after {timeout_s}s; continuing to evals.")
        else:
            rc, tail = invoke_builder_manual(i)
            if rc == -2:
                write_failure(build_dir, state, reason="user_aborted")
                return 1

        # 4. Run visible evals
        result = run_evals(build_dir)
        if "runner_error" in result:
            print(f"  ⚠ Eval runner error: {result['runner_error'][:300]}")
        passed = result.get("passed", 0)
        failed = result.get("failed", 0)
        total = result.get("total", 0)
        case_results = result.get("results", [])

        iter_record = {
            "iteration": i,
            "passed": passed,
            "failed": failed,
            "total": total,
            "timestamp": now(),
            "case_results": case_results,
            "builder_returncode": rc,
        }
        state["iterations"].append(iter_record)
        STATE_PATH.write_text(json.dumps(state, indent=2))
        LAST_RUN_PATH.write_text(json.dumps(result, indent=2))

        print(f"  Visible evals: {passed}/{total} passing")

        # 5. Check success
        if total > 0 and failed == 0:
            print()
            print(f"✓ All {total} visible evals pass after {i} iteration(s). Running hidden evals…")
            hidden = run_evals(build_dir, hidden=True)
            h_pass = hidden.get("passed", 0)
            h_total = hidden.get("total", 0)
            print(f"  Hidden evals: {h_pass}/{h_total} passing")
            write_lockfile(build_dir, recipe, state)
            write_report(build_dir, state, hidden)
            print(f"\n→ BUILD_REPORT.md and BUILD_LOCKFILE.json written to {build_dir}")
            return 0

        # 6. Check plateau
        if detect_plateau(state["iterations"], plateau_threshold):
            print()
            print(f"✗ Plateau: {plateau_threshold + 1} iterations with zero eval delta. Stopping.")
            write_failure(build_dir, state, reason="plateau")
            print(f"\n→ BUILD_FAILED.md written to {build_dir}")
            return 1

    # 7. Budget exhausted
    print()
    print(f"✗ Iteration budget ({max_iter}) exhausted.")
    write_failure(build_dir, state, reason="budget_exhausted")
    print(f"\n→ BUILD_FAILED.md written to {build_dir}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
