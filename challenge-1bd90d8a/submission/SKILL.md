---
name: source-value-chart
description: >-
  Use when a scientific data chart must be generated or edited from real source
  tables (CSV/TSV/XLSX/JSON/PDF tables) or reported values and every mark must
  stay traceable to its source row and column. Produces an editable SVG with
  data-* source bindings, PNG/PDF/PPTX exports, mark-to-cell and cell-to-mark
  mapping, and a deterministic 28-check audit over the six rubric classes
  (entities, spatial relations, data encoding, legend/labels, editable source,
  export formats) with an honest status gate. Handles SD/SE/CI error bars,
  significance brackets, units and magnitudes, CJK labels, linear/log axes,
  journal style presets, data-preserving restyle, and source-preserving SVG
  edits with untouched-element proof. Statistics are computed only from raw
  replicates. Runs offline on numpy/pandas/matplotlib (PDF tables via optional
  pypdf/pdftotext).
---

# Source-bound scientific data figures

Turn a real data table into a publication-grade figure where **every mark
reaches back to a source cell**, and prove it. The pipeline is deterministic
and offline; the agent runs it, sanity-checks the inferred chart, and corrects
the spec only when the inference needs a nudge.

Two modes, one entry point:

- **Draw** (default): source table(s) → chart → audit → deliverables.
- **Edit**: an existing `figure.svg` plus a task asking for label/colour
  changes → minimal in-place edit, untouched elements proven byte-identical.
  Entered automatically when the case carries an SVG material and the task
  asks to 编辑/修改/替换/rename/recolor, or when `chart_type` is `edit`.

## Runtime contract

- Input: `/input/case.json`, `/input/task.md`, material files next to them.
- Work: `/app/work` (intermediates; never mutate `/input`). Output:
  `/app/output` (deliverables).
- The Skill files (`SKILL.md`, `figskill/`, `styles/`, `checklist.md`,
  `references/`) are installed together; run commands from that directory.
- The real files under `/input` are the only facts. Never invent data,
  statistics, scores or software state.

## Workflow

1. **Read the case.** Open `/input/case.json` (`case_id`, task,
   `materials`, optional `chart_type`, `output_contract`) and every material
   file — the actual CSV/XLSX/notes/PDF tables, not the labels.
2. **Run the pipeline once** (writes an honest early `result.json`, then the
   full deliverables):
   ```bash
   python3 -m figskill.run --input /input --task /input/task.md \
       --work /app/work --out /app/output
   # equivalent from any working directory:
   # python3 /skills/weekly-skill/run.py --input /input --work /app/work --out /app/output
   ```
   Outputs: `result.json`, editable `figure.svg`, `figure.png`, `figure.pdf`,
   `figure.pptx`, `mapping.csv/json`, `cell_index.json`, `checks.json`,
   `spec.json`, `chart_data.csv`, `run_command.txt`, `gain_report.json`,
   `caption.txt`, `report.md`, `reproduce.json`.
3. **Review the inference** (printed summary and `report.md`): chart type,
   x/y columns, units, error-bar semantics, significance markers. Correct with
   `spec.json` and re-run `--spec spec.json`. Keys: `chart_type`
   (`bar|line|scatter|box|heatmap`), `x.column`, `x.categories`,
   `series[].name/column/values/errors/error_type`, `y.label`, `y.unit`,
   `y.scale` (`linear|log`), `significance`, `style`, `export`.
4. **Fix real defects.** In `checks.json` only a `fail` of severity `hard`
   gates the status. Fix the spec and re-run until `checks_fail == 0`;
   `warn`/`unverified` findings are advisory and listed in `uncertainty`.
5. **Restyle without touching data** (only when asked):
   ```bash
   python3 -m figskill.restyle --input /input --work /app/work \
       --out /app/output --style compact --prev /app/output
   ```
   Every mark value is compared with the previous `mapping.json`; any change
   fails loudly.
6. **Confirm the deliverables** in `/app/output`: contract fields filled,
   `status` justified by `status_reason`, previews openable.

## On-demand capabilities

- **Journal presets**: `nature`, `compact`, `science`, `cell-press`, `plos`,
  `ieee`, `cn-journal` (GB/T Chinese defaults); named in the task text they are
  detected automatically; `--style-overrides` for one-off font/colour/size/DPI.
- **PDF tables**: tables inside a material PDF are recovered (pypdf →
  `pdftotext -layout`) and join the normal tables; nothing recovered is stated,
  never invented.
- **Editable deck**: `figure.pptx` — title, figure, native table and an
  embedded SVG part for vector re-import.
- **Honest statistics**: raw replicates → computed Welch t / Mann–Whitney U
  sentence in the caption (`statistics.json`); summary-only sources → no test.
- **Edge cases**: censored (`<0.01`) and missing (`N.D.`) cells isolated with a
  reason, duplicate categories kept 1:1, numeric/log x axes, asymmetric CI
  bounds, CJK glyph coverage checks.

## Validation

- **Contract**: `result.json` mirrors every `output_contract` field; a field
  left without a value is reported and blocks `complete`.
- **Deliverables**: SVG parses and keeps `<text>`, PNG decodes, PDF has header
  and trailer, PPTX is a valid OOXML package — measured in `deliverables`.
- **Data encoding**: every mark value, error bar and category label is
  compared with its source cell (`rel_tol=1e-9`); bar/point/box geometry is
  re-derived from the delivered SVG's own tick labels, not from renderer records.
- **Bidirectional mapping**: `mapping.csv` (mark → file/row/column) and
  `cell_index.json` (cell → marks); `bidirectional_mapping_resolvable` fails
  on any plotted mark without a source cell.
- **Annotations**: axis unit, legend↔series correspondence, significance
  grounded in real category labels, n against the source n column, glyph
  coverage for CJK text.
- **Honest statistics**: tests only from raw replicates; summary-only sources
  never spawn an invented test (`statistics_reported`).
- **Reproducibility**: `reproduce.json` records library versions and sha256 of
  every export; `spec.json` + `chart_data.csv` + `run_command.txt` allow an
  exact re-run; `gain_report.json` measures the same-input naive baseline.

## Failure modes

| Symptom | Action |
|---|---|
| Missing or unreadable material | Keep going from the remaining sources; record `missing_information`; never fill gaps by inference |
| Non-numeric / censored cells (`<0.01`, `N.D.`) | Isolate as `role=skipped` with a reason; never coerce to zero; counted in `values_complete` |
| Error-bar semantics unknown (SD/SE/CI) | Draw as reported spread, flag in `uncertainty`; CI low/high column pairs become asymmetric bounds |
| Significance text unparseable | Leave `significance_source_valid` `unverified` for a human glance; never guess a bracket |
| No CJK font / uncovered glyphs | Warn (`glyph_coverage`), still produce Latin output; record substitution |
| Chart inference wrong (type, columns, unit) | Write `spec.json`, re-run; the audit re-checks the corrected figure |
| Renderer missing for edit previews | Cascade cairosvg → pdftocairo → rsvg → inkscape → soffice → pdftoppm; warn if none |
| Edit targets not found | Return the figure untouched with `not_applied` reasons and `status=partial` |
| Exception during the run | `result.json` is still written with `status=failed`, the exception and the exact limit of what was produced |

## Budget

One or two Python invocations (seconds each). Write the honest early result,
then improve; a partial but truthful result beats a late one. Do not iterate
more than a few times.

Details, presets and the full check list: `references/method.md`,
`checklist.md`.
