# Check-code table and status contract

The engine emits issues with stable codes from six sources: geometry/QC (`validate.py`),
task audit (`audit.py`), source evidence (`evidence.py`), chart consistency (`chart.py`),
export verification (`export.py`) and draft editing (`draft.py`). Levels:
`error` = the figure cannot be trusted; `warning` = needs attention; `info` = documented.

## Status contract

`result.json.status` is decided by evidence, **not by the number of warnings**:

| status | condition |
|---|---|
| `failed` | no drawable content was extracted, or the editable source is unusable |
| `partial` | a required `output_contract` field is missing, a required export is missing/invalid, or a **content-critical** check failed — `status_blockers` lists exactly which |
| `success` | every contract field filled, editable SVG valid, at least one real PNG/PDF export valid, no error and no content-critical warning |

Advisory layout warnings (overlap, text overflow, isolated node, …) are reported in
`warnings` and **never** downgrade the status. If the case's `output_contract` declares a
status vocabulary (e.g. `complete` / `incomplete` / `failed`), the runner maps its internal
value onto that vocabulary.

## Content-critical codes (block `success`)

| Code | Level | Source | Meaning / action |
|---|---|---|---|
| `missing_source` | warning | validate | node/edge has no locator+quote; add the source |
| `port_direction` | warning | validate | edge leaves an `in` port or enters an `out` port |
| `port_mismatch` | error | validate | `from_port`/`to_port` does not exist on the node |
| `dangling_edge` | error | validate | edge references an unknown node |
| `broken_stream` | warning | audit | edge references a missing node |
| `step_number_gap` | warning | audit | step numbers are not 1..n in source order |
| `reversed_step_flow` | warning | audit | `precedes` edge points backwards |
| `source_not_verified` | warning | evidence | quote is not verbatim at the locator |
| `source_file_missing` | warning | evidence | referenced material is absent |
| `numeric_not_in_quote` | warning | chart | drawn value absent from the source quote |
| `chart_length_mismatch` / `chart_error_length_mismatch` | warning | chart | values/errors do not align with categories |
| `chart_values_overflow` / `chart_column_unbound` / `chart_y_out_of_range` | warning | chart/audit | data mapping inconsistent |
| `chart_missing_layers` / `missing_layer` / `no_provenance_attrs` | warning | chart/validate | SVG layer/provenance contract incomplete |
| `raster_embedded` / `raster_smuggled` / `not_svg` / `no_text` / `svg_unreadable` | error | validate/chart | the editable source is not real vector text |

## Advisory codes (reported in `warnings`, never block)

| Code | Level | Meaning |
|---|---|---|
| `node_overlap` | warning | two node boxes overlap |
| `text_overflow` | warning | label wider than its box |
| `out_of_canvas` | warning | node partly outside the canvas |
| `self_loop` | warning | edge starts and ends on the same node |
| `isolated_node` | warning | node has no connections |
| `unported_connection` | info | connection not anchored to ports |
| `quantity_noted` | info | `qty > 1` drawn as one symbol with `×N` |
| `unmerged_branch` | info | branch without a matching merge |
| `same_kind_unit_unindexed` | info | same-kind units lack a distinguishing tag |
| `material_endpoint` | info | material stream ends without a sink/product/waste role |
| `loop_exit_unstated` / `merge_logic_unstated` | info | loop exit condition / AND-OR logic not stated |
| `missing_unit` | info | numeric attribute without a unit |
| `source_not_file_located` | info | locator has no file reference (not machine-checked) |
| `evidence_report` | info | summary of verified/unverified claims |
| `untouched_preserved` / `untouched_unverified` | info/warning | draft-mode preservation proof |
| `edit_<status>` | info/error | per-edit outcome in draft mode (`applied`, `not_found`, `old_value_mismatch`) |

## Where to look

- `result.json.checks.issues` — every finding with level/code/message/hint.
- `result.json.status_blockers` — the subset that kept the status below `success`.
- `result.json.warnings` — advisory findings only.
- `result.json.compliance_checks` — the same findings as per-check `pass`/`warn`/`fail` items.
- `audit_report.json`, `evidence_report.json`, `gain_report.json` — the standalone evidence.
