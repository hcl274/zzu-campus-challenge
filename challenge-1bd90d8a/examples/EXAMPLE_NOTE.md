# Example outputs (synthetic, clearly labeled)

These files are one complete run of `figskill` on the synthetic fixture
`tests/fixtures/case_bar` (values are invented and labeled `SYNTH-`, NOT an
official case or experimental result). They exist only so reviewers can inspect
the deliverable format without running the pipeline.

- `result.json` — mirrors every `output_contract` field plus the structured audit
- `figure.svg` — editable source: labels are real `<text>`, bars carry `data-*` bindings
- `figure.png` / `figure.pdf` — real rendered exports
- `mapping.csv` / `mapping.json` — element -> source row/column
- `checks.json` — 12 automated audit checks (all pass)
- `caption.txt` / `report.md` — human-readable summary
