"""
Eval runner. The builder calls this between iterations.
DO NOT MODIFY in the build/ directory — this is the harness, not the agent.

Usage:
    python evals/run_evals.py --config evals/eval_config.json --build build/
    python evals/run_evals.py --config evals/eval_hidden.json --build build/ --hidden

Exit code:
    0 — all eval cases passed expectations
    1 — one or more failed
    2 — runner error (couldn't load agent, missing fixtures, etc.)
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import traceback
from pathlib import Path
from typing import Any


def load_agent(build_dir: Path):
    """Dynamically import build/data_qc_agent.py and return its run_qc callable."""
    entrypoint = build_dir / "data_qc_agent.py"
    if not entrypoint.exists():
        raise FileNotFoundError(f"Builder has not produced {entrypoint} yet.")
    spec = importlib.util.spec_from_file_location("data_qc_agent", entrypoint)
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(build_dir))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.pop(0)
    if not hasattr(module, "run_qc"):
        raise AttributeError("data_qc_agent.py must export a `run_qc(input_path)` function.")
    return module.run_qc


def check_expectation(report: dict, expected: dict, case_name: str) -> tuple[bool, str]:
    """Compare a QCReport (as dict) against expected criteria. Returns (passed, reason)."""
    # overall_verdict (exact match)
    if "overall_verdict" in expected:
        actual = report.get("overall_verdict")
        if actual != expected["overall_verdict"]:
            return False, f"overall_verdict: expected {expected['overall_verdict']}, got {actual}"

    # overall_verdict_in (membership)
    if "overall_verdict_in" in expected:
        actual = report.get("overall_verdict")
        if actual not in expected["overall_verdict_in"]:
            return False, f"overall_verdict: expected one of {expected['overall_verdict_in']}, got {actual}"

    # min_checks_run
    if "min_checks_run" in expected:
        n = len(report.get("checks", []))
        if n < expected["min_checks_run"]:
            return False, f"expected ≥{expected['min_checks_run']} checks run, got {n}"

    # max_error_violations
    if "max_error_violations" in expected:
        errors = sum(
            1 for c in report.get("checks", [])
            for v in c.get("violations", [])
            if v.get("severity") == "ERROR"
        )
        if errors > expected["max_error_violations"]:
            return False, f"expected ≤{expected['max_error_violations']} ERROR violations, got {errors}"

    # must_include_violation
    if "must_include_violation" in expected:
        want = expected["must_include_violation"]
        found = False
        for c in report.get("checks", []):
            if c.get("check_name") != want.get("check_name"):
                continue
            for v in c.get("violations", []):
                if v.get("severity") == want.get("severity"):
                    found = True
                    break
            if found:
                break
        if not found:
            return False, f"expected violation in check {want.get('check_name')} of severity {want.get('severity')} — not found"

    return True, "ok"


def run_one_case(run_qc, case: dict, recipe_root: Path) -> dict:
    fixture = recipe_root / case["input_fixture"]
    if not fixture.exists():
        return {
            "case": case["name"],
            "passed": False,
            "reason": f"fixture not found: {fixture}",
            "crashed": False,
        }
    try:
        result = run_qc(str(fixture))
        # support both pydantic models and dicts
        report = result.model_dump() if hasattr(result, "model_dump") else dict(result)
    except Exception as e:
        # The 'no_crash' expectation flips this into a failure intentionally
        if case.get("expected", {}).get("no_crash") is True:
            return {
                "case": case["name"],
                "passed": False,
                "reason": f"agent crashed: {e}",
                "crashed": True,
                "traceback": traceback.format_exc(),
            }
        return {
            "case": case["name"],
            "passed": False,
            "reason": f"agent raised: {e}",
            "crashed": True,
            "traceback": traceback.format_exc(),
        }

    passed, reason = check_expectation(report, case["expected"], case["name"])
    return {
        "case": case["name"],
        "passed": passed,
        "reason": reason,
        "crashed": False,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", required=True, help="path to eval_config.json or eval_hidden.json")
    p.add_argument("--build", required=True, help="path to build/ directory")
    p.add_argument("--hidden", action="store_true", help="this is a hidden-eval run")
    args = p.parse_args()

    config_path = Path(args.config).resolve()
    build_dir = Path(args.build).resolve()
    recipe_root = config_path.parent.parent  # evals/<file> → recipe root

    try:
        run_qc = load_agent(build_dir)
    except Exception as e:
        print(json.dumps({"runner_error": str(e)}, indent=2))
        return 2

    with config_path.open() as f:
        config = json.load(f)

    results = [run_one_case(run_qc, c, recipe_root) for c in config["cases"]]
    passed = sum(1 for r in results if r["passed"])
    failed = len(results) - passed

    summary = {
        "config": str(config_path.name),
        "hidden": args.hidden,
        "total": len(results),
        "passed": passed,
        "failed": failed,
        "results": results,
    }
    print(json.dumps(summary, indent=2))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
