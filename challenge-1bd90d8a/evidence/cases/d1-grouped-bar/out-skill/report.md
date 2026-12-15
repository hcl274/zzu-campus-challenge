# Figure report

- case_id: EVID-1
- chart type: bar
- series: Expression
- source files: data.csv

## Caption

bar of Expression in a.u.. Expression (n=5; error bars show SD). Verification: 28 pass, 0 warn, 0 fail.
Statistics: source is summary format (mean ± error); significance statements are quoted from the source text, no statistical test is invented from aggregates.

## Verification summary

- [PASS] value_matches_source: 5 marks compared (0 censored), 0 mismatches (rel_tol=1e-09, abs_tol=1e-12)
- [PASS] category_matches_source: 5 category labels compared, 0 mismatches
- [PASS] error_bars_match_source: 5 error values compared, 0 mismatches
- [PASS] bar_geometry_reconstructs_value: 5 bars measured from delivered SVG (svg_ticks scale), 0 deviate (rel_tol=0.001, abs_tol=0.5 pt)
- [PASS] point_geometry_reconstructs_value: no point/scatter marks on this chart type — check satisfied vacuously
- [PASS] mark_x_position_matches: no numeric-x point/scatter marks — check satisfied vacuously
- [PASS] box_geometry_reconstructs_stats: no box marks on this chart type — check satisfied vacuously
- [PASS] label_glyphs_renderable: all rendered labels resolve to real glyphs under the configured font chain (no missing-glyph charges)
- [PASS] data_within_axes: all data marks lie within the axes limits
- [PASS] n_annotation_matches_source: 5 n annotations, 0 disagree with the source n column
- [PASS] axis_unit_present: y-axis label 'Expression (a.u.)' should carry unit 'a.u.'
- [PASS] legend_series_correspond: single series: legend correctly omitted (no legend to verify)
- [PASS] category_order_preserved: 5 categories, order matches source = True
- [PASS] significance_source_valid: 2 significance markers; groups resolve = True
- [PASS] labels_rendered_as_text: 6 key labels; 0 not found in SVG text
- [PASS] axis_baseline_zero: baseline appropriate for chart type/scale
- [PASS] label_overlap_heuristic: category count/length within heuristic threshold
- [PASS] exports_complete: formats svg/png/pdf present = True
- [PASS] null_and_negative_handled: 2 null marks skipped explicitly, 0 negative values retained
- [PASS] values_complete: 5/5 source cells handled (5 plotted, 0 explicitly isolated)
- [PASS] marks_present: 5 data marks drawn
- [PASS] pptx_valid_and_editable: pptx package valid=True, slide text present=True (11 parts)
- [PASS] svg_no_raster: delivered SVG contains no embedded raster <image>
- [PASS] pdf_font_embedded: PDF font embedding: embedded=yes, Type3=no
- [PASS] png_dpi_and_nonblank: PNG dpi=299.9994 (target 300.0), pixel_std=72.29
- [PASS] glyph_coverage: 0 characters not covered by any family in the font chain
- [PASS] statistics_reported: summary-only source (mean ± error): statistics not computed from aggregates; significance markers come from source notes verbatim
- [PASS] bidirectional_mapping_resolvable: 5 plotted marks resolve to 5 source cells; reverse index written to cell_index.json

## Files

- figure.svg — editable vector source (labels are real <text>, marks carry data-* attributes)
- figure.png — 300 dpi raster preview
- figure.pdf — print-ready vector with embedded fonts
- mapping.csv / mapping.json — element -> source row/column
- cell_index.json — source cell -> marks (reverse lookup)
- spec.json / chart_data.csv / run_command.txt — frozen inputs for an exact re-run
- checks.json — machine-readable audit
- caption.txt — auto-generated figure caption
- gain_report.json — same-input comparison against the naive baseline (self-test)
