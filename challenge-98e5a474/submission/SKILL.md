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

**Containment (compartments)** — when the source says an object is *inside*
another (nucleus/cytoplasm/membrane/organelle, or "A contains B"), do **not**
draw a `contains`/`part_of` edge. Declare a compartment and put the member
entity ids inside it:

```json
{"compartments": [{"id": "nucleus", "label": "Nucleus",
                   "members": ["clock_bmal1", "per_cry"]}],
 "entities": [{"id": "clock_bmal1", "label": "CLOCK/BMAL1", "category": "protein",
               "compartment": "nucleus", "sources": [...]}]}
```

The pipeline draws each compartment as a dashed rounded container with a
top-left label and places its members inside. Feedback/return edges (an arrow
that points visually backward, e.g. a negative-feedback loop) are drawn as
dashed curved loops automatically.

### Mechanism-figure extraction essentials (Step B/C supplement)

When the material is a mechanism/pathway figure, apply these rules on top of
Steps B–C:

- **Relation wording ↔ type.** Map the source wording to a type, never to a
  guessed arrow:

  | wording in source (EN / 中文) | type |
  |---|---|
  | activates / promotes / induces / 激活、促进、诱导 | `activates` |
  | inhibits / blocks / suppresses / 抑制、阻断、下调 | `inhibits` |
  | binds / interacts with / 结合、相互作用 | `interacts` |
  | phosphorylates / ubiquitinates / 磷酸化、泛素化 (修饰) | `activates` or `regulates` per stated sign + `attrs` note |
  | transports / pumps / secretes / 转运、泵出、分泌 | `causes` (+ `uncertainty` if the path is not shown) |
  | contains / is part of / 包含、组成 | compartment, see Step C containment |
  | before / after / then / 先、随后、之后 | `precedes` / `follows` |

- **Unknown effect sign.** When the source shows an effect but not its sign,
  draw a hollow-diamond head (open head, no T-bar) and set
  `type: "regulates"` with `uncertainty: "sign not stated in source"`. If the
  current renderer cannot emit the diamond marker, keep the plain `regulates`
  arrow plus the `uncertainty` note and record the limitation — never guess
  `activates` or `inhibits`.
- **Inhibition is a T-bar.** Every `inhibits` relation must render as a flat
  perpendicular bar (⊣) at the **target** end, never a plain arrowhead.
  Re-check every inhibitory edge after rendering.
- **Feedback loops are legal.** A dashed curved return edge (positive or
  negative feedback) is correct whenever the source shows one; the layout
  draws it dashed below the flow. Never delete a feedback edge to "clean up"
  the layout.
- **Negations.** "X does not activate Y" / "X 并不激活 Y" / "not" produces
  **no** positive arrow; record it in `uncertainty` (emit `inhibits` only when
  the source explicitly states inhibition).
- **Passive voice fixes direction.** "Y is phosphorylated by X" /
  "Y 被 X 磷酸化" ⇒ `source=X, target=Y`. The agent after "by"/"被" is the
  arrow tail; the agent before it is the head.
- **Compartments: residence vs destination.** "X is in the nucleus" makes the
  nucleus X's *residence* (compartment membership). "X translocates into the
  nucleus" / "转位进入细胞核" makes it a *destination* (a directed edge, not
  membership) — `translocates into` is not a residence; do not nest X inside
  the target compartment.
- **Legend ↔ symbols, bi-directional 1:1.** Every legend entry must match
  exactly one drawn symbol (color/shape/line style) and every drawn symbol
  must appear in the legend; a color used in the drawing but missing from the
  legend (or vice versa) is a defect.
- **Multi-panel figures.** Give each panel (A/B/…) a stable, panel-scoped ID
  (never renumber across edits). Relations that live inside one panel stay
  inside that panel's group; only cross-panel relations belong on the top
  layer.
- **Unreadable content.** If a glyph, arrowhead or region cannot be read:
  draw it dashed and put the doubt in `uncertainty`. Try at most **two** fix
  rounds; then deliver the diagram as `partial` — a dashed uncertain edge is
  honest, an invented solid arrow is not.

### Step D — Write the spec and generate

Write `/app/work/spec.json`:

```json
{
  "layout_type": "flow",            // flow | hierarchy | concept | grid | null(auto)
  "entities": [ ...as above... ],
  "relations": [ ...as above... ],
  "compartments": [],               // optional nested containers, see above
  "materials": [],                  // optional; set to case.json materials list for re-anchoring
  "edits": [],                      // optional local edits, see §4
  "style": {}                       // optional overrides, see §6
}
```

`layout_type` auto-selection: use `hierarchy` when the material is mostly
`contains`/`part_of`; `flow` when mostly `precedes/causes/activates/inhibits/
follows`; `concept` for undirected networks; `grid` for parallel panels.
If `compartments` are present they take priority (compartment-aware layout).

Then run the pipeline:

```bash
python3 /skills/weekly-skill/src/runner.py \
  --case /input/case.json --task /input/task.md \
  --spec /app/work/spec.json --work /app/work --out /app/output
```

This writes, under `/app/output`: `figure.svg`, `figure.png` (300 DPI),
`figure.pdf`, `result.json`, plus `provenance.json` (element→source map),
`preflight.json` (check summary), `source_check.json` (verbatim-quote
re-anchoring), `materials.json` (source index + rendered figure pages),
`probe.json` (environment + executed-code hash), and for chart cases
`data_map.json`. It also writes an early **safety draft** `result.json`
(status `partial`) before rendering, so an interrupted run still delivers a
real, honest artifact.

`result.json` uses the baseline envelope: `parse.status` (`ok/partial/failed`)
describes input parsing; `case_status` (`complete/incomplete/blocked/failed`)
describes task completion; `artifact{editable_source,exports,preview}`,
`evidence[]`, `verification[]`, `change_log[]`, `missing_information[]`,
`uncertainty[]`, `data_map[]`, `visual_review[]`, and `contract_compliance`.
Every original `output_contract` key is mirrored at the root with its actual
value. Read `result.json`; if `status` is `partial` or `failed`, fix the
issues in `checks.issues` and re-run (idempotent).

### Step E — Verify the result (always)

Open `figure.svg` (or read it) and check that every entity, arrow direction,
hierarchy, number, and unit matches the source. Then read `result.json` and
confirm: `files.svg/png/pdf` exist, `exports.*.valid == true`,
`checks.summary.errors == 0`, and `checks.figeye.summary.errors == 0`
(render-level geometric QA). `source_check.json.summary` reports how many
source quotes re-anchored verbatim into the material — any quote that does not
appear must be replaced with a verbatim copy or the element must be dropped.
If any check fires, fix it or justify it in the result.

### Step E2 — Data chart cases (`kind: "chart"`)

When the material is source data (a table / CSV / plotted values) rather than a
relationship, write a chart spec instead of entities/relations:

```json
{"kind": "chart",
 "chart": {"type": "bar",                       // bar | line | scatter
           "title": "Signal by Group", "x_label": "Group", "y_label": "Signal (a.u.)",
           "series": [{"name": "Synthetic signal", "rows": [
             {"x": "A", "y": 1.2, "err": 0.1, "n": 3,
              "source": {"locator": "data.csv r2", "quote": "A,1.2,0.1,3"}}]}]}}
```

Rules: copy values verbatim, keep `err`/`n` when the source states them, never
turn a missing value into zero, never interpolate or invent statistics. The same
`series[].rows[]` drives marks, axes, legend and `data_map.json`; every mark gets
`data-x/data-y/data-source` so it traces to its source row.

### Step E3 — Visual review of source figures (required for `complete`)

Text extraction cannot recover arrows, compartments, branches or feedback that
exist only in a source figure. The runner rasterizes PDF pages to
`/app/work/source-page-N.png` and lists them in `materials.json` →
`files[].rendered_pages`. **Open those images (and any supplied image) and
actually look at them**, then record what you saw in `spec.visual_review`.
Every source-figure file (each rendered PDF, each supplied raster image) must
be covered by at least one review record, or the case stays incomplete:

```json
{"visual_review": [{"source": "figure03.pdf", "page": 3,
                    "sha256": "<hash copied from materials.json.rendered_pages>",
                    "regions": "panel B", "findings": ["arrow A->B, T-bar at B"],
                    "source_relationship_review": "passed",
                    "rendered_preview_review": "partial",
                    "preview_files": ["previews/fig3_panelB.png"]}]}
```

Each record must carry, besides the `source`/`page`/`sha256` anchor:

- `findings` — a **non-empty** list of short observations of what you actually
  saw (arrows, T-bars, branch points, compartment membership, legend symbols).
- `source_relationship_review` and `rendered_preview_review` — **both**
  present, each exactly one of `passed | partial | failed | unavailable`.
  `source_relationship_review` judges whether the extracted arrows/directions
  match the figure; `rendered_preview_review` judges the rendered preview
  quality. Use `partial` when only part is confirmable; use
  `failed`/`unavailable` when the image is missing or unusable — then say so
  in `findings` instead of inferring the unseen drawing.
- `preview_files` — list of preview images saved while reviewing (paths
  relative to `/app/output` or absolute). Non-empty whenever either dimension
  is `passed`; every listed file must exist.

The runner validates each record: `source` must name a material figure,
`page` (for PDFs) must be in the rendered range, and `sha256` must match a
rendered page — copy it verbatim from `materials.json.rendered_pages`
(`files[].rendered_pages[]` carries `page`/`path`/`sha256` for every
rasterized page). Additional gates fire per record: missing dual-dim fields
(`visual_review_dual_dim_missing`), values outside the enum
(`visual_review_dual_dim_bad_value`), any dimension `failed`/`unavailable`
(`visual_review_dim_not_passed`), nonexistent preview files
(`visual_review_preview_missing`), and figure-sourced entities/relations with
no matching finding (`visual_evidence_missing`). Missing or invalid records
downgrade the case.

Page selection for long PDFs: documents with ≤ 8 pages are rendered in full
(current behavior). For longer PDFs the runner renders the pages chosen by
`src/review.py:select_pdf_pages` from the case text — pages mentioned as
`Fig. N` / `图 N` (colon-adjacent mentions score highest, then bare numbers,
plus a bonus for any `图 N` form), `panel A–C` references resolved to a
nearby page number, each chosen page ±1 neighbor, capped at 12 pages; with no
mention the first 8 pages are rendered. A caption only locates a figure; it
cannot establish arrow direction or containment by itself.

## 3. Editable SVG rules (enforced by the toolkit)

- Text is real `<text>` (selectable); never rasterize labels into images.
- Objects live in layers: `layer-containers`, `layer-edges`, `layer-nodes`, `layer-legend`.
- Every node is `<g id="node-<id>" data-entity-id=... data-sources=...>`.
- Every edge is `<g id="edge-<id>" data-relation-id=... data-type=...>`.
- Never embed a base64 `<image>` to fake editability — that fails validation.

## 4. Local edits with source preservation

Two edit modes exist:

**(a) Edit your own generated figure.** After the first run, put operations in
`spec.json` under `edits` and re-run; the pipeline patches `figure.svg` in
place and reports a before/after diff so unchanged objects are provably
untouched.

**(b) Edit an existing SVG (edit-only case).** If the case supplies a draft SVG
and no entity extraction is needed, set `"kind": "edit"`, list the file in
`materials` (or `source_svg`), and put the operations under `edits`. The runner
copies the source byte-exactly to `original.svg`, applies a **byte-level
minimal patch** (only the targeted element spans change), exports the edited
SVG to PNG/PDF, and writes `edit_provenance.json` + `result.json` →
`edit_provenance` with `source_sha256`, `changed_ids`, `preserved_ids` (all
untouched elements re-hashed and byte-identical) and `preservation_ok`. An
`expected_sha256` precondition aborts the edit if the source changed since the
plan was made.

```json
{"edits": [
  {"op": "set_label", "id": "gene", "label": "Target gene"},
  {"op": "set_text", "id": "gene", "text": "Gene X"},
  {"op": "move", "id": "kinase", "dx": 0, "dy": 30},
  {"op": "move", "id": "kinase", "x": 120, "y": 200},
  {"op": "recolor", "id": "receptor", "fill": "#ffe0e0", "stroke": "#c0392b"},
  {"op": "set_attribute", "id": "kinase", "attr": "stroke-width", "value": "2"},
  {"op": "set_style", "id": "kinase", "style": "opacity:0.9"},
  {"op": "set_edge", "id": "r3", "type": "activates"},
  {"op": "replace_text", "tag": "text", "index": 3, "find": "eIF2α",
   "replace": "eIF2α-P", "expected_counts": [1, 2]},
  {"op": "replace_text", "id": "node-x", "find": "A", "replace": "B",
   "swap_with": "B"},
  {"op": "group", "ids": ["kinase", "tf"], "group_id": "signaling"},
  {"op": "add_node", "id": "e9", "label": "New node", "x": 120, "y": 200, "category": "concept"},
  {"op": "remove", "id": "e3"}
]}
```

Supported ops: `set_label`, `set_text`, `move` (absolute `x`/`y` or `dx`/`dy`),
`recolor`, `set_attribute` (whitelist: x, y, width, height, rx, ry, fill,
stroke, stroke-width, font-size, font-family, opacity, text-anchor,
transform), `set_style`, `set_edge` (by `id` or by `from`/`to`),
`replace_text` (text-node replacement with `expected_counts` and one-shot
`swap_with`), `group`, `add_node`, `remove`. Targeting extras: single- or
double-quoted ids; id-less elements by `tag` + 1-based `index`; any op may
carry an `expected` field naming the current value — a mismatch stops that op
as `stale_op` (never patching a stale plan). `group`/`add_node` are span-level
cut-and-wrap edits: untouched elements remain byte-identical (the
ElementTree fallback is only used when spans cannot be located and is flagged
honestly).

Each op is recorded in `result.json.changelog` with `before`/`after`,
`before_sha256`/`after_sha256`, `snippet_before`/`snippet_after` and a
set-then-read-back postcondition check; the overall change set in
`result.json.diff` (`changed`/`added`/`removed`); `changes.json` closes the
hash chain (source/output sha256 + operations); the runtime proof
(`result.json.runtime_proofs`) re-applies the plan on a work-dir copy and
proves the patched SVG still renders to PNG.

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
  "preset": "nature_single",
  "font_family": "Arial, 'Noto Sans', 'Noto Sans CJK SC', sans-serif",
  "font_size": 12, "node_fill": "#eef3f8", "node_stroke": "#33475b",
  "edge_width": 1.4, "grid_x": 150, "grid_y": 90, "background": "#ffffff"}}
```

`preset` merges a journal's typographic floors into the style. Built-in
presets (in `src/model.py`, `JOURNAL_PRESETS`): `nature_single` (89 mm column),
`nature_double` (183 mm), `science` (88 mm), `cell` (85 mm), `elsevier`
(90 mm); each sets min font 5 pt / min stroke 0.5 pt, base font 7 pt. The
readback check flags any rendered `<text>` below 5 pt or stroke below 0.5 pt.
Category colors are fixed by the `PALETTE` in `src/svg.py`; change them only
with a documented reason (e.g., a journal's colorblind-safe palette).

## 7. Export & quality checks

The runner performs, and `result.json.exports` / `result.json.checks` records:

- **SVG**: exists, has `<svg>`, `<text>`, layers, provenance attributes, no
  raster smuggling.
- **PNG/PDF**: real rendering (tries cairosvg → rsvg-convert → inkscape →
  LibreOffice(+poppler/ghostscript); falls back to matplotlib) at **300 DPI**.
  Verifies magic bytes, dimensions (PNG), DPI, and page count (PDF).
- **Diagram checks** (`checks.issues`): node overlap, text overflow, self-loops,
  out-of-canvas, missing source, missing unit, dangling relation, and
  contradictions (opposite sign, bidirectional causal edges).
- **Render-level geometric QA** (`checks.figeye`): after rendering, inspects the
  actual PNG (blank output, ink clipped at the canvas edge, ink coverage, DPI)
  and PDF (page count, searchable text layer, boundary overflow, blank raster).
  This gives a text-only harness a visual feedback loop.
- **Source re-anchoring** (`source_check.json`): every source `quote` is
  normalized and looked up verbatim in the material text; a quote that is not
  found is flagged so the agent replaces it with a verbatim copy or drops the
  element. Never ship an un-anchored claim as if it were sourced.
- **Label↔quote and value↔quote evidence** (`checks.issues`): each entity label
  must be evidenced by its own quotes (at least one name token appears in the
  element's own source quotes; `label_not_in_quote` otherwise), and every
  number in attributes must be re-anchored in the material
  (`numeric_not_in_quote` otherwise).
- **Per-format readback matrix** (`checks.readback`): after export, the PDF is
  re-parsed for embedded fonts, text operator (`Tj`) page coverage and page
  size; the PNG is re-read for pHYs DPI, pixel dimensions, blank/edge-ink; the
  SVG is re-scanned for marker geometry, symbol presence, sub-5 pt text and
  sub-0.5 pt strokes.
- **Runtime double-loop proofs** (`runtime_proofs`): for edit cases the runner
  re-applies the edit plan on a work-dir copy and proves the patched SVG still
  renders to PNG (editability); for chart cases it re-renders with a perturbed
  value and proves the new value appears and the old data mark disappears
  (data-driven rendering).
- **Visual-review gate**: every source figure file needs a `visual_review`
  record with findings (see Step E3).

Read `result.json.checks.summary`, `result.json.checks.figeye.summary` and
`result.json.checks.readback.summary` after every run. Fix `error` level items
before finishing; `warning` items should be fixed or explicitly justified.
Result bookkeeping additionally includes `source_versions` (sha256 of every
material file), `layout` (canvas + layout warnings), `edit_provenance`
(edit cases) and `chart_scales` (chart cases).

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
PNG/PDF previews; **source-preserving edits** of an existing SVG (byte-level
minimal patches with preservation proof); journal column presets. Out of scope:
statistical analysis, poster/cover art aesthetics, and article writing. Layout
is automatic and deterministic; for unusual topologies it may need one manual
`move` edit, which the edit ops support.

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
 "files": {"svg": "figure.svg", "png": "figure.png", "pdf": "figure.pdf"},
 "checks": {"summary": {"errors": 0, "warnings": 0, "info": 0}},
 "exports": {"png": {"valid": true}, "pdf": {"valid": true}, "svg": {"valid": true}}}
```

## 11. Provenance of this Skill (origin & third-party attribution)

This Skill was developed independently for the ZZU campus challenge
`challenge-98e5a474`. The pipeline design and all `src/*.py` code are original
work; the following public references were studied for *ideas* only and no
code or prose was copied:

- Public solutions reviewed for interface conventions and design patterns:
  `Xiasts/zzu-p2-01-scientific-diagrams-skill`, `wpz-0/scientific-schematic-builder`,
  `ZhiangzhangTH/bohrium-nine-challenges`, `yeyuetingyan/bohrium-paper2deck`,
  `jgwy/research-skills`, `Richard-He-happy/bohr-p3-week3-portfolio`
  (most have **no license**; they were not copied).
- `Alita-xky/bohrium-efficiency-skills` (MIT) was studied for the
  "evidence-table fact id / early safety draft / per-op edit validation"
  ideas; its code was **not** reused.

Renderers and libraries used by the *runtime* are third-party tools invoked
through their own licenses (cairosvg / rsvg-convert / Inkscape / LibreOffice /
poppler / ghostscript / matplotlib / Pillow); the Skill only calls them and
never redistributes them.

