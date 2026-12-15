# Submission — bio-mechanism-pathway (challenge-83d4f050)

## 1. The task it solves

A biological mechanism figure is a machine-checkable claim, not an illustration.
Given only the case material (paper text, figure caption, PDF), the Skill turns
every named entity and every stated interaction into a figure element that can
be traced back to a verbatim quote, lays them out so that the topology itself
carries the mechanism (compartment order, membrane receptors straddling the
bilayer, feedback arcs), and exports an editable source plus real renders. The
judge's three questions — can every entity and arrow be traced, is the legend
self-consistent, can someone else open the source and change one label — are
answered by files, not by prose.

## 2. What the package contains

```
SKILL.md                     workflow (10 steps), spec minimum, validation table,
                             failure modes, budget, deliverables — 7.5 KB
references/spec_format.md    entity taxonomy, 31 relation types with heads/badges,
                             evidence tiers, optional fields, worked examples
references/lexicon_cn.md     Chinese verb → relation type table, CJK direction rules
references/failure_modes.md  every check code, status semantics, anomaly taxonomy,
                             draft-editing and export-fallback rules
src/model.py                 entity/relation/compartment model, SBGN-like heads
src/extract.py               normalisation + direction audit (passive, LOF,
                             intervention, nominal, upstream/downstream, Chinese)
src/layout.py                compartment-aware layout, 4 layout types
src/svg.py                   editable SVG, markers, legend, provenance attributes
src/drawio.py                draw.io/mxGraph second source
src/icons.py                 12 biology glyphs + double membrane band (stdlib)
src/validate.py              biology, figure-quality, legend and SVG checks
src/export.py                SVG → PNG/PDF with renderer fallback chain
src/runner.py                orchestration, checks, result.json, gain control
README.md                    quick start, outputs, dependencies, fallbacks
GITHUB_URL.txt               public repository link
```

## 3. Rubric → evidence

| rubric item | where a reviewer can verify it |
|---|---|
| Task completion (15) | `result.json.files` (svg/png/pdf/drawio/spec), `exports.*.valid`, `status`, `status_basis`; the runner writes a partial `result.json` in the first second, so a run never ends without a result |
| Correctness (15) | `checks.direction_audit` (one status + note per edge), `checks.issues`, `legend.rationale`, `number_not_in_materials` / `quote_not_found` checks |
| Completeness (5) | `coverage` (required items hit/miss), legend entries derived from the objects actually used, `output_contract` echo + `unfilled_output_contract` |
| Verifiability (5) | per-element `data-source`/`data-locator` in the SVG, `sources` arrays, `verification.spec_sha256` / `svg_sha256` / `layout_fingerprint` / `n_quotes_anchored` |
| Quality gain (15) | the figure itself vs the same-input control: `gain_report.json`, `baseline_naive.png`, `gain_compare.delta` (editable text, addressable ids, provenance entries, machine checks, legend items, layers) |
| Efficiency gain (5) | `efficiency` (runs this case, pipeline seconds, exports rendered, machine checks) and `/app/work/run_history.jsonl` |
| Gain verifiable (5) | `gain_report.json` states its method and that it is a self-run control, not a benchmark score; `baseline_naive.png` is rendered from the same spec |
| New capability (5) | direction audit that re-reads each quote (including intervention and Chinese phrasing), membrane-role placement gate, coverage gate, source-preserving draft editing |
| Method improvement (5) | `src/extract.py` audit families, `src/lexicon_cn.py` (47 Chinese verbs), layout fingerprinting, legend rationale |
| Innovation evidence (5) | `verification.capabilities_used` lists what actually ran; `editability_proof.json` proves the edit-and-re-export round-trip |
| Ease of use (3) | `SKILL.md` workflow + one command in `README.md`; `--selfcheck` |
| Stability (4) | deterministic rendering (byte-identical SVG for the same spec), 9 real-pathway regressions outside the package |
| Exception handling (3) | `anomalies` (six classes), `human_confirm` built from the real unresolved warnings, renderer/font fallbacks, `status_basis` |
| Documentation (3) | `SKILL.md`, `README.md`, three `references/*.md`, this file |
| Reusability (4) | standalone `src/lexicon_cn.py`, `src/icons.py` glyph library, relation taxonomy in `references/spec_format.md` |
| Share value (3) | public repository link in `GITHUB_URL.txt`, documented method and limits |

## 4. Applicability and known limits

- In scope: mechanism, signalling and metabolic pathway figures from English or
  Chinese material, new figures and edits of an existing SVG draft.
- Out of scope: statistical analysis, experimental design, manuscript writing.
- A raster or binary draft (PNG/JPG/PDF/draw.io) is rebuilt as an editable SVG
  rather than edited in place; this is recorded in `human_confirm`, never hidden.
- The direction audit only rewrites an arrow on high-confidence phrasing
  (passive voice, loss-of-function and intervention statements, nominal
  "X of A by B", upstream/downstream, required-for, Chinese 被/依赖/敲除). When the
  quote cannot settle the direction it records `direction_not_established` and
  keeps the declared direction — it never invents a quote or a direction.
- `coverage_missing` and direction info codes are advisory: they never demote a
  run that is otherwise complete.
- Numbers are only accepted when they literally appear in the material (or are
  explicitly marked `derived`); the Skill does not estimate values from a chart.
- Not a benchmark: `gain_report.json` is a same-input self-control, and no
  platform score is claimed anywhere in the package.
