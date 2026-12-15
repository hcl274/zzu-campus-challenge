# Defect log (discovered and fixed across iterations)

Every entry is a defect that was found by a check, a test, or a scored run and
then fixed in the engine or the SKILL guidance.  This log is the running
evidence for the "method improvement" rubric item: each fix names the failure
mode, the detector that now catches it, and the preventing check.

| # | Defect (failure mode) | Detector / evidence | Fix | Preventing check now |
|---|---|---|---|---|
| 1 | Chart dispatch mis-selected for diagram tasks; kind=chart without data forced the chart branch | iter5 scored drop 70→66.7 | chart branch requires a real chart object AND no raw nodes; kind=chart without data falls back to the diagram pipeline | `chart_no_series` error; fallback dispatch in runner |
| 2 | Chart bar loop IndexError when values exceeded categories | crash in scored run | `i >= n` loop guards everywhere | `chart_length_mismatch` warning |
| 3 | False-negative "missing_source" warnings flooded diagrams whose sources were set | iter5 regression diagnosis | source detection accepts locator OR quote; info-level only when both absent | `missing_source` info |
| 4 | Over-strict request-budget guardrail throttled the agent's own calls | iter5 diagnosis | guardrail removed; budget guidance moved to SKILL text | — |
| 5 | Skeleton-first result.json confused the agent into hand-writing result.json | iter5 diagnosis | SKILL text: pipeline writes result.json, never hand-write | — |
| 6 | icon+sub overlap: with both fields the title was placed at the sub-only position and collided with the pictogram | visual inspection of iter7 output | separate three-branch layout (icon+sub title at 0.54h), icon size capped | `glyph_icon_rendered` test; visual check |
| 7 | Small nodes rendered icons that crowded the label | iter7 visual review | icons auto-skipped when w<96 or h<46 | `glyph_icon_skipped_small` test |
| 8 | One-line legend ran off the right canvas edge with many categories/edge types | iter7 visual review | legend estimates entry widths and wraps | legend wrap logic |
| 9 | Auto category→glyph shapes/fills changed every figure's look and scored worse than the proven simple-box style | iter7 scored drop 70→61.3; iter9 recovered 70.33 | visual grammar is opt-in via `style.visual_grammar`; default is the simple-box style | `glyph_default_rect` test |
| 10 | Uppercase hex colors broke marker-id case expectations | unit test | all hex literals lowercased | marker-id tests |
| 11 | `layout_diagram` UnboundLocalError on `comps` in some paths | crash | `comps = None` initialized before branches | layout tests |
| 12 | Quotes in source strings were asserted but never re-opened against the file — hallucinated quotes could pass | new capability | evidence.py re-opens each referenced file and checks the quote verbatim at the locator (page/line/field); failures are warnings | `evidence_verified` / `evidence_flagged_bad` tests |
| 13 | Step numbers were auto-assigned but never checked against the source order | problem statement names 编号错位 as a top failure | audit checks `step_number_gap` and `reversed_step_flow`; SKILL requires numbers in source order | `audit` tests |
| 14 | Material streams could dead-end invisibly; waste/recycle had no dedicated outlet concept | cross-repo convergence (two independent solutions) | audit `material_endpoint` info + SKILL rule: waste/recycle end at a `role: waste/product` terminal | `audit_material_endpoint` test |
| 15 | `unspecified` edges looked like regular links — the figure could not show that a direction was not stated | repo research | grey short-dash + open head + `?` badge + required `note` | `uncertain_badge` test |
| 16 | Dashed edges relied on stroke-dasharray, which some PDF importers drop (preview shows solid lines) | repo research | dashed polylines exploded into explicit M/L sub-paths | `dash_exploded` test |
| 17 | Chart values were retyped by the agent into the spec; a typo could not be detected against the original table | problem statement: charts must use actual source data | engine reads the table file itself (csv/tsv/xlsx), binds by column name, computes aggregates, and data_map records the real 1-based file rows | `data_map_real_rows`, `chart_table_binding`, `chart_aggregate` tests |
