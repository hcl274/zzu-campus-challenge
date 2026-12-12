# Example outputs (synthetic, clearly labeled)

These files are one complete run of `figskill` on the synthetic fixture
`tests/fixtures/case_bar` (values are invented and labeled `SYNTH-`, NOT an
official case or experimental result). They exist only so reviewers can inspect
the deliverable format without running the pipeline.

- `result.json` — mirrors every `output_contract` field plus the structured audit
- `figure.svg` — editable source: labels are real `<text>`, bars carry `data-*` bindings
- `figure.png` / `figure.pdf` — real rendered exports
- `mapping.csv` / `mapping.json` — element -> source row/column
- `checks.json` — 18 automated audit checks (all pass)
- `caption.txt` / `report.md` — human-readable summary
- `reproduce.json` — library versions + per-export sha256

The matching input (synthetic `expression.csv` + `material.md` + `case.json`) is
under `tests/fixtures/case_bar/`; reproduce with
`python3 -m figskill.run --input tests/fixtures/case_bar --work /tmp/w --out /tmp/o`.
