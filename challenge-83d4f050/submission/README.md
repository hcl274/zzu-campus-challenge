# bio-mechanism-pathway — quick start

Turn a real paper, caption or case description into a checkable biological
mechanism / pathway figure: a layered editable SVG, real PNG/PDF previews, a
draw.io second source, a proven edit-and-re-export round-trip and a
contract-complete `result.json`.

## Input

- `/input/case.json` (`case_id`, material paths, `output_contract`) and
  `/input/task.md`; the material files are the only source of facts.
- Optional: an existing draft to edit (SVG, draw.io, PNG/JPG/PDF).

## One command

```bash
python3 /skills/weekly-skill/src/runner.py \
  --spec /app/work/spec.json --work /app/work --out /app/output
```

`spec.json` is written by the agent from the material (entities, relations,
optional compartments/attrs/required/edits — see `SKILL.md` and
`references/spec_format.md`). Add `--extra-material /app/work/materials_extracted.txt`
when the material is a PDF and `--edit-input draft.svg` when editing an SVG draft.
`--selfcheck` verifies the package itself.

## Output (`/app/output`)

| file | content |
|---|---|
| `diagram.svg` | layered editable source: real `<text>`, stable ids, `data-*` provenance per element, no base64 |
| `diagram.png` / `diagram.pdf` | real renders (150 dpi / vector) |
| `diagram.drawio` | mxGraph second source, same layout |
| `editability_proof.json` | change a label → re-export → pixel comparison |
| `gain_report.json`, `baseline_naive.png` | same-input control vs a naive plot (self-run, not a benchmark score) |
| `result.json` | `status`, `quality`, `checks`, `direction_audit`, `legend.rationale`, `coverage`, `anomalies`, `efficiency`, `gain_compare`, `uncertainty`, `human_confirm` |

## Dependencies and fallbacks

Standard library only for the pipeline. Exports try cairosvg → rsvg-convert →
inkscape → LibreOffice → matplotlib and record the renderer used; if every
renderer is missing the SVG is still delivered and `status` becomes `partial`
with the reason. Fonts fall back to sans-serif and are reported in
`human_confirm`. No network access, no API keys.

## Status semantics

`success` = contract fields filled + no error-level check + a valid export.
Warnings are advisory (`quality: with_warnings`) and never demote the run on
their own; `partial` means something is really missing and the limit is written
into `uncertainty` and `human_confirm`.

## Package layout

```
SKILL.md                    workflow, spec minimum, validation, failure modes, budget
references/spec_format.md   full entity taxonomy, relation grammar, fields, examples
references/lexicon_cn.md    Chinese verb → relation type table and CJK phrasing rules
references/failure_modes.md every check code, anomaly taxonomy, edit and export rules
src/                        model, extract (audit), layout, svg, drawio, icons, validate, export, runner
```

Local checks: `python3 src/runner.py --selfcheck` and (outside the package)
`python3 tests/run_tests.py`.
