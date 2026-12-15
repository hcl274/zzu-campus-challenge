# apparatus-route-diagram — 实验装置图与技术路线图 Skill

Source-grounded, editable SVG generation for experimental-setup and
technical-route figures (Bohrium Campus Challenge · challenge-9034312d).

- `SKILL.md` — agent contract: extraction rules, schemas, pipeline, checks
- `src/` — deterministic engine: extract → layout → SVG → checks → evidence →
  audit → PNG/PDF → result.json (stdlib only)
- `references/` — machine-readable figure schema, QC-code table, worked patterns
- `validation/` — baseline-vs-skill comparison harness + 17-entry defect log

Run: `python3 src/runner.py --case /input/case.json --task /input/task.md
--spec /app/work/spec.json --work /app/work --out /app/output`

Outputs: editable `diagram.svg` (layers, stable ids, per-element provenance),
`diagram.png` (300 dpi), `diagram.pdf` (embedded fonts), `result.json` plus
`probe.json`, `evidence_report.json`, `audit_report.json`,
`element_map.json`, `provenance.json` (charts additionally `data_map.json`).
