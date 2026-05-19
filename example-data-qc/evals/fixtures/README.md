# Eval Fixtures

The recipe references fixture files by name (e.g., `dataset_valid.csv`). The recipe author ships **representative example fixtures** matching the example schema, and the SME (Project A / Project B / …) **replaces or extends them** to match their real data.

## Required fixtures (referenced by `eval_config.json`)

| Filename | What it represents |
|---|---|
| `dataset_valid.csv` | A clean dataset — all required fields, monotonic sequence per parent, valid categories, in-range values |
| `dataset_bad_sequence.csv` | Same shape as valid, but at least one parent_id group has sequence_index jumping backward |
| `dataset_bad_category.csv` | Same shape as valid, but at least one row has a category value not in the controlled vocab |
| `dataset_bad_intervals.csv` | Same shape as valid, but at least one row has range_start ≥ range_end |
| `dataset_missing_required.csv` | Same shape as valid, but at least one row has a null required field |
| `dataset_high_nulls.csv` | Nullable field null-rate exceeds LOCAL_CONTEXT threshold; no other violations |
| `dataset_duplicates.csv` | Two rows share the same (parent_id, record_id) composite key |

## Required fixtures (referenced by `eval_hidden.json`)

| Filename | What it represents |
|---|---|
| `hidden_out_of_range.csv` | A numeric field has a value above its declared max |
| `hidden_orphan_child.csv` | A child record references a non-existent parent_id |
| `hidden_whitespace_parent_id.csv` | parent_id has trailing whitespace (per "known quirks") |
| `hidden_fuzzy_category.csv` | category value with 1-char typo |
| `hidden_empty.csv` | Header only, zero data rows |

## SME action

1. **If the example schema fits your data,** generate small (5-50 row) fixtures matching the descriptions above.
2. **If your schema differs,** keep the descriptions but build fixtures matching *your* schema. Update `eval_config.json` if you need additional cases.
3. **Always add ≥3 project-specific cases** to `eval_config.json` that capture failure modes you've actually seen in your data.

Fixtures should be small, human-readable, and committed alongside the recipe so builds are reproducible.
