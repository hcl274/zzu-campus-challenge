# apparatus-route-diagram

Turn real research material (PDF, protocol, device list, table, or an existing figure) into
an **editable, source-grounded apparatus diagram or technical-route diagram**, with verified
PNG/PDF export and per-element provenance. Pure standard library; optional matplotlib/PIL
fallbacks.

## Quick start

```bash
# 1. read /input/case.json + /input/task.md, copy cited materials to /app/work/materials/
# 2. write /app/work/spec.json  (nodes + ports + edges, or draft + edits, or chart)
# 3. run
python3 /skills/weekly-skill/src/runner.py \
  --case /input/case.json --task /input/task.md \
  --spec /app/work/spec.json --work /app/work --out /app/output
```

A minimal `spec.json` is in `SKILL.md` §2; the full field reference is in
`references/figure-schema.md`.

## Outputs (in `/app/output`)

| File | Content |
|---|---|
| `diagram.svg` | layered editable source: `layer-nodes/-edges/-ports/-legend`, stable ids, `data-*` provenance, embedded model |
| `diagram.png` / `diagram.pdf` | real rendered export (300 dpi PNG; PDF with embedded fonts) |
| `result.json` | mirrors **every** `output_contract` field at the root, plus `status`, `status_blockers`, `warnings`, `checks`, `compliance_checks`, `content_map`, `sources`, `uncertainty`, `changelog` |
| `evidence_report.json` | every source quote re-verified against the real file, with SHA-256 |
| `audit_report.json` | task-level audit (connectivity, numbering, flow logic) |
| `element_map.json` / `provenance.json` | SVG id ↔ model object ↔ source locator |
| `gain_report.json` / `comparison.png` | in-run naive-baseline comparison on the same spec |
| `probe.json` | toolchain, CJK fonts, input hashes |
| `data_map.json` | (charts) every mark ↔ table row/column/value |

## Dependencies and fallbacks

- **Required**: Python 3 standard library only.
- **Rendering**: cairosvg → rsvg-convert → inkscape → LibreOffice + poppler/ghostscript →
  matplotlib. The renderer actually used is recorded in `result.json.exports`; if no renderer
  exists the SVG is still delivered and the missing export is reported honestly.
- **Fonts**: SVG text lists `Noto Sans CJK SC` and falls back to `sans-serif`; the matplotlib
  fallback picks the first installed CJK family.
- **PDF text**: `pdftotext` (poppler) for evidence re-verification; without it a PDF locator is
  reported `not_verified` instead of silently passing.
- **Draft edit**: `pdftocairo` converts a PDF draft to SVG; without it the runner reports
  `draft_unavailable`.

## Self-check

```bash
python3 /skills/weekly-skill/src/runner.py --selfcheck
```

## Scope

In scope: apparatus/setup diagrams, process flows, technical routes, biological
mechanism/pathway figures, and bar/line/scatter charts of tabular source data. Out of scope:
numerical fitting, judging whether an experiment is scientifically sound, poster/cover art,
and paper writing. Layout is deterministic; unusual topologies may need one `move` edit.
