---
name: scientific-diagram
description: >
  Generate and edit publication-grade, fully editable scientific diagrams
  (flowcharts, mechanism/pathway maps, hierarchy diagrams, concept maps, and
  data-driven charts) as native SVG with selectable text, stable object IDs,
  explicit source provenance, source-preserving local edits with before/after
  diff, automated scientific-consistency checks, and verified PNG/PDF export.
  Trigger whenever the task asks to draw, revise, or export a scientific
  schematic, mechanism, pathway, structure, or figure from real research
  material (paper, figure, table, or case description).
---

# Scientific Diagram Generation & Editing Skill

This Skill turns real scientific material into an **editable, checkable,
export-ready diagram** — not a pretty illustration. The pipeline is:

```
material → entity/relation extraction → layout → editable SVG →
  quality checks → PNG/PDF export → result.json (provenance + status)
```

A small deterministic Python toolkit (`src/`) does layout, SVG
generation/editing, validation, and export. The agent's job is the
*semantic* part: read the actual source files and extract the entities,
relations, and constraints that are **actually supported by the material**.
Never invent entities, values, units, or arrow directions.

## 1. Runtime contract (do not change)

- Input: `/input/case.json` and `/input/task.md`, plus material files listed in
  `case.json` (PDFs are the real sources; parse them, do not trust filenames).
- Work dir: `/app/work` (intermediate files, spec.json).
- Output dir: `/app/output` (final editable SVG + PNG/PDF + `result.json`).
- Budget: 64 model requests, 900 s wall time, 16384 tokens/response.
  Save the spec and SVG **early**, then improve incrementally.
- The Skill scripts are installed under `/skills/weekly-skill/src/`. If that
  path differs, locate them with:
  `find /skills -name runner.py -path '*weekly-skill*' 2>/dev/null`.

## 2. Pipeline, step by step

### Step A — Read the source material

1. Read `/input/case.json` (find `case_id`, `output_contract`, and the list of
   material files) and `/input/task.md`.
2. Read every material file. For PDFs use the platform PDF text/render/OCR
   tools; read the actual pages. Record each finding's **locator** (file +
   page/section/line) and a short verbatim quote.
3. Identify what the diagram must show (from `task.md`): which objects, which
   relationships, and whether this is a *new diagram* or an *edit* of an
   existing draft (if an input SVG/draft is provided, edit it — do not redraw).

### Step B — Extract entities

For each entity (object/name/category/quantity) that must appear, record:

```json
{"id": "receptor", "label": "Receptor", "category": "protein",
 "attrs": {"kD": {"value": 1.2, "unit": "nM", "source": {"locator": "fig3.pdf p2", "quote": "Kd = 1.2 nM"}}},
 "sources": [{"locator": "fig3.pdf p2", "quote": "receptor binds ..."}],
 "uncertainty": null}
```

Rules:
- `id` — unique, stable, ASCII (`gene_x`, `kinase`, `step1`). Do not renumber.
- `label` — the exact term from the source; keep units where the source does.
- `category` — use one of: `protein`, `gene`, `rna`, `metabolite`, `process`,
  `condition`, `treatment`, `structure`, `organelle`, `cell`, `tissue`,
  `concept`, `group`. This drives color + legend; keep it faithful to the source.
- `attrs` — numeric/measured properties with `value` + `unit` + `source`.
  **Never fill a value you did not read.**
- `sources` — at least one locator+quote. A missing source is a real defect.
- `uncertainty` — free-text note when the identity/name is uncertain.

### Step C — Extract relations

Record every relationship with a **type** and (for directed types) the correct
**direction**:

```json
{"id": "r1", "source": "ligand", "target": "receptor", "type": "activates",
 "sources": [{"locator": "fig3.pdf p1", "quote": "ligand activates receptor"}],
 "confidence": "high", "uncertainty": null}
```

Relation types understood by the pipeline:

| type | meaning | arrow |
|---|---|---|
| `precedes` / `follows` | temporal order A→B | → |
| `causes` | causal A→B | → |
| `activates` | positive regulation A→B | → |
| `inhibits` | negative regulation A→B | ⊣ (bar) |
| `regulates` | regulation, sign unknown | → |
| `interacts` | undirected interaction | — |
| `part_of` | A is part of B (A→B) | → |
| `contains` | A contains B (A→B) | → |
| `parallel` | sibling / same level | — (dashed) |
| `spatial` | physical adjacency | — (dotted) |
| `corresponds_to` | mapping / legend link | — (dotted) |

Direction rules (most common failure mode — check every arrow twice):
- "A activates B" ⇒ `source=A, target=B, type=activates` (arrow A→B).
- "B is activated by A" ⇒ still `source=A, target=B`.
- "A inhibits B" ⇒ `type=inhibits`, the bar sits at **B**'s end.
- For a table of `A→B→C` transcription: emit `A→B` and `B→C`, not one triple.
- If the source does not state a direction, use `interacts` and set
  `uncertainty: "direction not stated in source"` — do not guess.
- Contradictory or missing evidence is recorded, never silently resolved.

### Step D — Write the spec and generate

Write `/app/work/spec.json`:

```json
{
  "layout_type": "flow",            // flow | hierarchy | concept | grid | null(auto)
  "entities": [ ...as above... ],
  "relations": [ ...as above... ],
  "edits": [],                      // optional local edits, see §4
  "style": {}                       // optional overrides, see §6
}
```

`layout_type` auto-selection: use `hierarchy` when the material is mostly
`contains`/`part_of`; `flow` when mostly `precedes/causes/activates/inhibits/
follows`; `concept` for undirected networks; `grid` for parallel panels.

Then run the pipeline:

```bash
python3 /skills/weekly-skill/src/runner.py \
  --case /input/case.json --task /input/task.md \
  --spec /app/work/spec.json --work /app/work --out /app/output
```

This writes `/app/output/diagram.svg`, `diagram.png`, `diagram.pdf` and
`result.json`. Read `result.json`; if `status` is `partial` or `failed`, fix
the issues listed in `checks.issues` and re-run (the pipeline is idempotent).

### Step E — Verify the result (always)

Open `diagram.svg` (or read it) and check that every entity, arrow direction,
hierarchy, number, and unit matches the source. Then open `result.json` and
confirm: `files.svg/png/pdf` exist, `exports.*.valid == true`, and
`checks.summary.errors == 0`. If any check fires, fix it or justify it in the
result.

## 3. Editable SVG rules (enforced by the toolkit)

- Text is real `<text>` (selectable); never rasterize labels into images.
- Objects live in layers: `layer-edges`, `layer-nodes`, `layer-legend`.
- Every node is `<g id="node-<id>" data-entity-id=... data-sources=...>`.
- Every edge is `<g id="edge-<id>" data-relation-id=... data-type=...>`.
- Never embed a base64 `<image>` to fake editability — that fails validation.

## 4. Local edits with source preservation

For an *edit* task (modify an existing draft SVG), put operations in
`spec.json` under `edits` and re-run; the pipeline edits the SVG in place and
reports a before/after diff so unchanged objects are provably untouched.

```json
{"edits": [
  {"op": "set_label", "id": "gene", "label": "Target gene"},
  {"op": "move", "id": "kinase", "dx": 0, "dy": 30},
  {"op": "recolor", "id": "receptor", "fill": "#ffe0e0", "stroke": "#c0392b"},
  {"op": "set_edge", "id": "r3", "type": "activates"},
  {"op": "group", "ids": ["kinase", "tf"], "group_id": "signaling"},
  {"op": "add_node", "id": "e9", "label": "New node", "x": 120, "y": 200, "category": "concept"},
  {"op": "remove", "id": "e3"}
]}
```

Supported ops: `set_label`, `move`, `recolor`, `set_edge`, `group`,
`add_node`, `remove`. Each op is recorded in `result.json.changelog` and the
overall change set in `result.json.diff` (`changed`/`added`/`removed`).

## 5. Provenance & uncertainty

- Every entity and relation must carry `sources` (locator + quote). The runner
  aggregates them into `result.json.sources`.
- Anything you cannot read or cannot be sure about goes into `uncertainty` on
  the entity/relation, and into `result.json.human_confirm`.
- A **partial** result is acceptable and honest: keep `status: "partial"`,
  list the limits, and keep the deliverable. Never fabricate missing software
  state or scientific data.

## 6. Style overrides (optional)

```json
{"style": {
  "font_family": "Arial, 'Noto Sans', 'Noto Sans CJK SC', sans-serif",
  "font_size": 12, "node_fill": "#eef3f8", "node_stroke": "#33475b",
  "edge_width": 1.4, "grid_x": 150, "grid_y": 90, "background": "#ffffff"}}
```

Category colors are fixed by the `PALETTE` in `src/svg.py`; change them only
with a documented reason (e.g., a journal's colorblind-safe palette).

## 7. Export & quality checks

The runner performs, and `result.json.exports` records:

- **SVG**: exists, has `<svg>`, `<text>`, layers, provenance attributes, no
  raster smuggling.
- **PNG/PDF**: real rendering (tries cairosvg → rsvg-convert → inkscape →
  LibreOffice(+poppler/ghostscript); falls back to matplotlib). Verifies magic
  bytes, dimensions (PNG) and page count (PDF).
- **Diagram checks** (`checks.issues`): node overlap, text overflow, self-loops,
  out-of-canvas, missing source, missing unit, dangling relation, and
  contradictions (opposite sign, bidirectional causal edges).

Read `result.json.checks.summary` after every run. Fix `error` level items
before finishing.

## 8. Error handling

| Situation | Action |
|---|---|
| material file missing / unreadable | record in `uncertainty`, continue with what is available, set `status: "partial"` |
| contradictory description | extract both, keep `uncertainty`, let `checks.contradictions` flag it |
| renderer unavailable | PNG/PDF noted as missing with the reason; SVG is still delivered |
| font missing | fall back to a generic `sans-serif`; note it in `human_confirm` |
| no entities extracted | do not fabricate; set `status: "failed"` and explain |

## 9. Scope & limitations

In scope: scientific **flow/process, structure/hierarchy, concept/relationship**
diagrams and **data-driven charts** (legend↔data mapping) as editable SVG with
PNG/PDF previews. Out of scope: statistical analysis, poster/cover art
aesthetics, and article writing. Layout is automatic and deterministic; for
unusual topologies it may need one manual `move` edit, which the edit ops
support.

## 10. Minimal example (illustrative — not a graded answer)

`/app/work/spec.json`:

```json
{"layout_type": "flow",
 "entities": [
   {"id":"a","label":"Ligand","category":"metabolite","sources":[{"locator":"material p1","quote":"ligand"}]},
   {"id":"b","label":"Receptor","category":"protein","sources":[{"locator":"material p1","quote":"receptor"}]},
   {"id":"c","label":"Effector","category":"protein","sources":[{"locator":"material p1","quote":"effector"}]}],
 "relations": [
   {"id":"r1","source":"a","target":"b","type":"activates","sources":[{"locator":"material p1","quote":"ligand activates receptor"}]},
   {"id":"r2","source":"b","target":"c","type":"inhibits","sources":[{"locator":"material p1","quote":"receptor inhibits effector"}]}]}
```

```bash
python3 /skills/weekly-skill/src/runner.py --case /input/case.json \
  --task /input/task.md --spec /app/work/spec.json --work /app/work --out /app/output
```

Illustrative `result.json` excerpt (not real scores):

```json
{"case_id": "case-1", "status": "success", "layout_type": "flow",
 "files": {"svg": "diagram.svg", "png": "diagram.png", "pdf": "diagram.pdf"},
 "checks": {"summary": {"errors": 0, "warnings": 0, "info": 0}},
 "exports": {"png": {"valid": true}, "pdf": {"valid": true}, "svg": {"valid": true}}}
```
