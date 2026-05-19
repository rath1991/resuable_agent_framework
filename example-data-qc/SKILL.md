# SKILL.md — Data Quality Checks for Tabular Datasets

The runtime agent built from this recipe must enforce the rules below against a tabular input (CSV / Parquet / JSONL). The builder implements one function per check. All rules are domain-agnostic — they apply equally to **Project A**, **Project B**, or any tabular dataset. Domain-specific extensions are declared by the SME in `LOCAL_CONTEXT.md` and become additional check files the builder generates.

## Output contract (every check returns this exact shape)

```python
class Violation(BaseModel):
    row_index: int | None      # None for dataset-level violations
    field: str | None
    message: str
    severity: Literal["ERROR", "WARN"]

class CheckResult(BaseModel):
    check_name: str
    verdict: Literal["PASS", "FAIL", "WARN"]
    violations: list[Violation]
    rows_checked: int
    rows_violated: int
    notes: str | None = None

class QCReport(BaseModel):
    overall_verdict: Literal["PASS", "FAIL", "WARN"]
    checks: list[CheckResult]
    summary: dict        # {"total_rows": N, "total_violations": M, "errors": E, "warns": W}
```

`overall_verdict` aggregation rule: any ERROR → FAIL. Any WARN, no ERROR → WARN. Otherwise PASS.

## Core checks (apply to every dataset)

### 1. `schema_conformance`
Every row matches the declared schema (`schemas/<file>.json`):
- All required fields present
- Types match (string / number / int / bool / date)
- Enum values within declared set
- Severity: ERROR

### 2. `range_check`
- Numeric fields fall within `[min, max]` declared per field in LOCAL_CONTEXT (e.g., `measurement_value: 0..max`)
- Date/timestamp fields fall within `[earliest, latest]` declared per field
- Severity: ERROR for declared hard ranges, WARN for soft/advisory ranges

### 3. `monotonic_sequence`
For datasets that have a grouping key + a sequence key (declared in LOCAL_CONTEXT as e.g. `monotonic_within: parent_id, on: sequence_index`):
- Within each group, the sequence field must be strictly monotonically increasing
- Severity: ERROR
- Violation message must include the group key value and the first non-monotonic row index

### 4. `cross_field_consistency`
- For every declared `(start_field, end_field)` interval pair: `start < end`
- For every declared `(parent_value, child_value)` ordering rule: parent comes before child (or whatever ordering the SME declared)
- Severity: ERROR

### 5. `null_handling`
- Required fields cannot be null → ERROR
- Nullable fields may be null, but if null-rate exceeds the LOCAL_CONTEXT threshold per field → WARN

### 6. `categorical_validity`
Values in categorical fields must match the controlled vocabulary declared in LOCAL_CONTEXT.
- Exact match → PASS
- Fuzzy match within 1 edit distance → WARN with suggested correction
- No match → ERROR
- If LOCAL_CONTEXT specifies `<field>_source: "free-text-with-LLM-validation"` for a field, use the LLM to assess plausibility against the project's domain description; otherwise require exact match.

### 7. `duplicate_detection`
The composite key declared in LOCAL_CONTEXT (e.g., `(parent_id, record_id)` or `(parent_id, sequence_index)`) must be unique across all rows.
- Severity: ERROR

### 8. `referential_integrity`
Every child record must reference an existing parent (e.g., `child.parent_id` must exist in the parents dataset).
- Only runs if LOCAL_CONTEXT declares parent/child relationships.
- Severity: ERROR

## Custom checks (project-specific, declared in LOCAL_CONTEXT)

If LOCAL_CONTEXT declares rules under "Project-specific business rules" (section 5), the builder MUST generate one additional check file per rule. Naming: `checks/custom_<slug>.py`.

Example LOCAL_CONTEXT entry → generated check:
```
RULE: measurement_value must be in metric units, not imperial
WHY: Project A standardized on SI in 2024
SEVERITY: ERROR
SCOPE: measurement_value
```
→ `checks/custom_measurement_unit_check.py`

This is the **extension point**. Anything domain-specific that **Project A** vs **Project B** care about — unit-system rules, medical record validity, financial reconciliation rules, supply-chain constraints, regulatory thresholds — lives in the SME's LOCAL_CONTEXT and becomes a custom check. It is NOT in this SKILL.md, because this SKILL.md is shared across all projects.

## What the builder is allowed to add

- One file per check from sections 1–8 (gated on whether LOCAL_CONTEXT enables them — e.g., `referential_integrity` only if relationships are declared).
- One `checks/custom_<slug>.py` per rule in LOCAL_CONTEXT section 5.

## What the builder must NOT do

- Do not add checks not justified by SKILL.md or LOCAL_CONTEXT.
- Do not relax a severity from ERROR to WARN to make an eval pass — fix the data interpretation or surface the misalignment in BUILD_FAILED.md.
- Do not hardcode domain knowledge into checks. All domain specifics flow through LOCAL_CONTEXT.
