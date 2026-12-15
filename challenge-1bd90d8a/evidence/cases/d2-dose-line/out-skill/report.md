# Figure report

- case_id: EVID-2
- chart type: line
- series: Inhibition ()
- source files: data.csv

## Caption

line of Inhibition (). Inhibition () (n=6; error bars show SEM). Verification: 28 pass, 0 warn, 0 fail.
Statistics: source is summary format (mean ± error); significance statements are quoted from the source text, no statistical test is invented from aggregates.

## Verification summary

- [PASS] value_matches_source: 6 marks compared (0 censored), 0 mismatches (rel_tol=1e-09, abs_tol=1e-12)
- [PASS] category_matches_source: 6 category labels compared, 0 mismatches
- [PASS] error_bars_match_source: 0 error values compared, 0 mismatches
- [PASS] bar_geometry_reconstructs_value: no bar marks on this chart type — check satisfied vacuously
- [PASS] point_geometry_reconstructs_value: 6 point marks compared against SVG-tick scale, 0 deviate (abs_tol=2.5 pt)
- [PASS] mark_x_position_matches: 6 numeric-x marks compared against SVG x-tick scale, 0 deviate (abs_tol=2.5 pt)
- [PASS] box_geometry_reconstructs_stats: no box marks on this chart type — check satisfied vacuously
- [PASS] label_glyphs_renderable: all rendered labels resolve to real glyphs under the configured font chain (no missing-glyph charges)
- [PASS] data_within_axes: all data marks lie within the axes limits
- [PASS] n_annotation_matches_source: no n annotations drawn — check satisfied vacuously
- [PASS] axis_unit_present: no unit carried by source columns — axis label kept clean
- [PASS] legend_series_correspond: single series: legend correctly omitted (no legend to verify)
- [PASS] category_order_preserved: 6 categories, order matches source = True
- [PASS] significance_source_valid: no notes supplied; no significance statements claimed — none drawn
- [PASS] labels_rendered_as_text: 7 key labels; 0 not found in SVG text
- [PASS] axis_baseline_zero: baseline appropriate for chart type/scale
- [PASS] label_overlap_heuristic: category count/length within heuristic threshold
- [PASS] exports_complete: formats svg/png/pdf present = True
- [PASS] null_and_negative_handled: 0 null marks skipped explicitly, 0 negative values retained
- [PASS] values_complete: 6/6 source cells handled (6 plotted, 0 explicitly isolated)
- [PASS] marks_present: 6 data marks drawn
- [PASS] pptx_valid_and_editable: pptx package valid=True, slide text present=True (11 parts)
- [PASS] svg_no_raster: delivered SVG contains no embedded raster <image>
- [PASS] pdf_font_embedded: PDF font embedding: embedded=yes, Type3=no
- [PASS] png_dpi_and_nonblank: PNG dpi=299.9994 (target 300.0), pixel_std=35.34
- [PASS] glyph_coverage: 0 characters not covered by any family in the font chain
- [PASS] statistics_reported: summary-only source (mean ± error): statistics not computed from aggregates; significance markers come from source notes verbatim
- [PASS] bidirectional_mapping_resolvable: 6 plotted marks resolve to 6 source cells; reverse index written to cell_index.json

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
