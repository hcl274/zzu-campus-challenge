# Failure modes, check codes and status semantics

`result.json` reports every machine check with a level. **Only `error` blocks a
`success` status**; `warning` and `info` are advisory and are listed again in
`human_confirm` and `anomalies`. This file is the lookup table for both.

## 1. Status model

| status | when | what you must do |
|---|---|---|
| `success` | every `output_contract` field filled, no error-level check, SVG plus at least one valid export | deliver; explain remaining warnings in `human_confirm` |
| `partial` | an error remains, an export failed, or the material is incomplete | deliver what exists and state the limit in `uncertainty` + `human_confirm` |
| `failed` | no entity could be extracted at all | still write `result.json`; never fabricate a figure |

`quality` refines it: `clean` (no error, no warning), `with_warnings`,
`with_errors`. `status_basis` in result.json repeats this rule verbatim.

## 2. Check codes

| code | level | meaning | action |
|---|---|---|---|
| `no_entities` | error | spec has no entity | read the material again; if truly empty → `failed` |
| `bad_entity`, `bad_arrow`, `unknown_relation_type` | error | malformed spec entry | fix the JSON |
| `missing_label` | error | entity without a label | add the material's own wording |
| `unsourced` / `missing_source` | error / warning | no `sources` on an entity or relation | add `{locator, quote}` |
| `dangling_relation` | error | relation points at a missing id | fix the id |
| `receptor_off_membrane` | error | membrane-role entity outside a membrane compartment **when the figure has one** | set `compartment` to the membrane |
| `not_svg`, `svg_unreadable`, `no_text`, `raster_embedded`, `dangling_marker` | error | the emitted SVG is not editable/parseable | re-run; SVG is always text |
| `quote_not_found` | warning | quote is not a verbatim substring of the material | replace with a real quote (Greek letters, `...` and dashes are normalised) |
| `number_not_in_materials` | error | a number in `attrs` is absent from the material | fix or drop it; `derived:true` for computed values |
| `missing_unit` | info | number without a unit | add the unit if the source has one |
| `direction_corrected` | info | the audit rewrote a wrong arrow and recorded the original | read it; keep when it matches the source |
| `direction_not_established` | info | the quote cannot settle direction (pronoun, one endpoint, event nominal) | declared direction stands; improve the quote if possible |
| `direction_unverified` | warning | relation has no quote at all | grey dashed edge with `?`; add a quote |
| `legend_mismatch` | warning | a custom colour/width is unexplained | add it to `data_encoding` |
| `coverage_missing` | info | a `spec.required` item is not in the figure | add it, or drop the requirement if it was a guess |
| `over_dense`, `edges_cross`, `node_overlap`, `text_overflow`, `out_of_canvas`, `edge_through_entity` | warning / info | layout pressure | shorten labels, enlarge canvas, drop secondary entities |
| `same_label_diff_category` | info | two entities share a label but not a category | keep separate ids, or merge if they are the same object |
| `isolated_entity`, `compartment_empty`, `no_compartment` | warning / info | entity with no relation, empty or missing compartment | connect it or remove it |
| `self_loop` | warning | entity regulates itself | legitimate for feedback; explain in `human_confirm` |
| `undirected_unexpected` | warning | undirected type on a directed edge | switch type |
| `wcag_low_contrast` | warning | label/fill contrast below 4.5:1 | lighten the fill |
| `putative_edge` | info | low-confidence evidence tier | keep the dashed style, cite the evidence |
| `membrane_not_stated` | info | membrane-role entity but the source gives no compartments | nothing to fix; do not invent a membrane |
| `edit_op_not_found` | info | an edit op had no matching target | re-read the draft, adjust the id/label |
| `edit_input_unsupported_format` | info | draft is not SVG | rebuild an editable SVG and say so |
| `edit_only_mode` | info | draft is the deliverable, no new entities | expected in edit tasks |

## 3. Anomaly taxonomy (`result.json.anomalies`)

`direction_unknown` (direction_* codes) · `name_ambiguity`
(same_label_diff_category, unknown_category) · `contradiction` (opposite_sign,
bidirectional regulation, negations) · `font_export` (renderer fallbacks,
missing_layer, wcag) · `export_failed` (invalid exports) · `too_dense`
(over_dense, edges_cross, node_overlap, text_overflow).

## 4. Editing an existing draft

| draft format | handling |
|---|---|
| SVG | `--edit-input draft.svg` + `spec.edits`; matches by `id`, then `data-label`, then `<text>` content |
| draw.io / pptx / docx | do not pass `--edit-input`; rebuild an editable SVG from the draft's content and record it |
| PNG / JPG | rebuild the editable SVG, deliver the raster as the visual reference, note it in `human_confirm` |

## 5. Export chain and reproducibility

cairosvg → rsvg-convert → inkscape → LibreOffice → matplotlib; each attempt is
validated by magic bytes, size and page count, and the renderer actually used is
recorded in `export_params`. `verification` carries `spec_sha256`,
`svg_sha256`, `layout_fingerprint`, `pipeline_seconds`, `n_checks_run`,
`n_relations_audited`, `n_quotes_anchored`, `capabilities_used`. A repeated run
with the same spec produces a byte-identical SVG.

## 6. Same-input control

Every run also renders the same spec with a naive matplotlib plot and writes
`gain_report.json` + `baseline_naive.png` next to the figure. It is a self-run
control (editable text, addressable ids, provenance entries, legend items,
layers), **not** a platform benchmark score, and it says so in the file.
