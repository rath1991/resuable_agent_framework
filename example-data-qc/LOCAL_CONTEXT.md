# LOCAL_CONTEXT.md — Project-Specific Context

> **SME: fill in every `TODO` before running the build.** Leaving any TODO unanswered will cause the builder to stop at iteration 0 with `reason: "LOCAL_CONTEXT incomplete"`. This is intentional — under-specified context is the #1 cause of bad generated agents.
>
> This file is the **only** thing that differs between projects. Project A's team and Project B's team share the rest of the recipe but each writes their own LOCAL_CONTEXT.md.

---

## 1. Project identity

- **Project name:** TODO  *(e.g., "Project A — internal customer onboarding records")*
- **Project lead / SME:** TODO
- **Data domain:** TODO  *(short description of what this data represents in business terms)*
- **Contact for escalation:** TODO

## 2. Input data

- **Input file format:** TODO  *(one of: `csv` | `parquet` | `jsonl`)*
- **Input schema file:** `schemas/TODO.json`  ←  *replace with the path to your schema, and put the file in `schemas/`*
- **Expected row count range:** TODO  *(e.g., "1,000 – 500,000")*
- **Sample input file:** TODO  *(path to a representative 100–1000 row sample, dropped in `evals/fixtures/`)*
- **Encoding (if CSV):** TODO  *(default: utf-8)*
- **Delimiter (if CSV):** TODO  *(default: `,`)*

## 3. Controlled vocabularies

For each categorical field that has a fixed set of allowed values, list the field name and its vocabulary source.

```
field_name: <comma-separated list>  |  path/to/vocab.csv  |  free-text-with-LLM-validation
```

**Examples (delete and replace):**
```
category: alpha, beta, gamma, delta
subcategory: vocab/subcategory.csv
description: free-text-with-LLM-validation
```

**Your vocabularies:**

TODO

### Case sensitivity per field
```
category: case_sensitive | case_insensitive
```
TODO

## 4. Numeric and date ranges

For each numeric field that has a hard or soft range, declare the bounds.

```
field_name: <min>..<max>  severity=ERROR|WARN
```

Examples:
```
measurement_value: 0..10000  severity=ERROR
optional_score: 0..1  severity=WARN
event_timestamp: 2020-01-01..2030-12-31  severity=ERROR
```

**Your ranges:**

TODO

## 5. Project-specific business rules

> Add any rules that extend SKILL.md. Use the exact form below — the builder parses this section into custom check files.

For each rule:
- `RULE:` <plain English description>
- `WHY:` <reason this matters in your project>
- `SEVERITY:` `ERROR` | `WARN`
- `SCOPE:` <which fields/checks this affects>

**Example (delete and replace):**
```
RULE: measurement_value must be in metric units, not imperial
WHY: Project A standardized on SI units in 2024; legacy imperial data is a data-entry error
SEVERITY: ERROR
SCOPE: measurement_value
```

**Your rules:**

TODO

## 6. Null-rate thresholds (per nullable field)

For each nullable field, the WARN threshold for null-rate (as a percentage):

```
field_name: <threshold_percent>
```

Example:
```
description: 30
subcategory: 5
```

**Your thresholds:**

TODO

## 7. Composite keys and relationships

- **Primary composite key (must be unique per row):** TODO  *(e.g., `(parent_id, record_id)` or `(parent_id, sequence_index)`)*
- **Parent → child relationships (for referential integrity):** TODO
  - *Example: `parents.parent_id ← children.parent_id`*
- **Monotonic sequencing:** TODO  *(e.g., `monotonic_within: parent_id, on: sequence_index` — leave empty to disable check 3)*

## 8. Cross-field consistency rules

For each interval or ordering rule:

```
<rule_type>: <field_a> < <field_b>  severity=ERROR|WARN
```

Examples:
```
interval: range_start < range_end  severity=ERROR
ordering: created_at <= updated_at  severity=ERROR
```

**Your rules:**

TODO

## 9. Output expectations

- **Output format:** TODO  *(`json` | `html` | `both`)*
- **Where to write the report (relative to caller's cwd):** TODO  *(e.g., `./qc_report.json`)*
- **Failure semantics:** TODO  *(`WARN_ok_FAIL_aborts` | `WARN_aborts` | `report_only`)*

## 10. Known data quirks to tolerate

> Things you already know about your data that the agent should not flag as errors.

Examples:
- Trailing whitespace in `parent_id` strings from legacy CSV exports
- Some rows have `category = "Unknown"` — treat as missing, not invalid

**Your known quirks:**

TODO

---

## Done?

- [ ] All TODOs above answered
- [ ] Real schema dropped in `schemas/` and referenced in section 2
- [ ] 1–3 sample files dropped in `evals/fixtures/`
- [ ] At least 3 project-specific cases added to `evals/eval_config.json` (1 valid, ≥2 invalid)
- [ ] LLM API key set in env

When all boxes are checked, the build is ready.
