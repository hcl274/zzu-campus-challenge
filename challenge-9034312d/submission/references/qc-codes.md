# Check-code table (all severities, all emitters)

The engine emits issues with stable codes from four sources: geometry/QC
(validate.py), task audit (audit.py), source evidence (evidence.py) and chart
consistency (chart.py). Severities: `error` = figure cannot be trusted;
`warning` = needs attention before finalizing; `info` = documented, no action.

| Code | Level | Emitter | Meaning / action |
|---|---|---|---|
| `chart_no_series` / `chart_no_categories` / `chart_no_svg` | error | chart | no data to plot; rebuild the chart object |
| `raster_smuggled` | error | chart | `<image>` inside vector output; forbidden |
| `chart_length_mismatch` / `chart_error_length_mismatch` | warning | chart | values/errors do not align with categories |
| `numeric_not_in_quote` | warning | chart | drawn value absent from the source quote (transcribe mode only) |
| `chart_y_out_of_range` | warning | chart | value outside an explicitly sourced y-range |
| `chart_column_unbound` | warning | audit | series binds a column but no table was parsed |
| `chart_values_overflow` | warning | audit | more values than categories |
| `chart_missing_layers` | warning | chart | SVG layer contract incomplete |
| `step_number_gap` | warning | audit | step numbers not 1..n in source order |
| `reversed_step_flow` | warning | audit | a precedes edge points from a later to an earlier step |
| `broken_stream` | warning | audit | edge references a missing node |
| `source_not_verified` | warning | evidence | quote not a verbatim substring at the locator |
| `source_file_missing` | warning | evidence | referenced material file absent from work dir |
| `material_endpoint` | info | audit | material stream ends without outlet/sink role |
| `same_kind_unit_unindexed` | info | audit | multiple same-category units lack distinguishing tag |
| `loop_exit_unstated` | info | audit | feedback edge lacks an exit-condition label/note |
| `merge_logic_unstated` | info | audit | merge node lacks AND/OR note |
| `source_not_file_located` | info | evidence | locator has no file reference (quote not machine-checked) |
| `isolated_node` | warning | validate | node with no connections |
| `port_direction_violation` | warning | validate | edge against an in/out port direction |
| `unported_connection` | info | validate | edge not anchored to ports |
| `missing_source` | info | validate | element without locator/quote |
| `duplicate_id` | error | validate | non-unique ids |
| export `*_not_valid` | warning | export | PNG/PDF/SVG verification failed or renderer fell back |

Status contract (`result.json.status`): `success` = no errors and no
warnings; `partial` = warnings remain; `failed` = errors. The agent reads
`audit_report.json` + `evidence_report.json` and fixes warnings before
finalizing; info-level findings need no action.
