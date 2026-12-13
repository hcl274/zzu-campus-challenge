---
name: bio-mechanism-pathway
description: >
  Build or edit a biological mechanism / signalling / metabolic pathway figure
  from the case materials only. Extracts entities (gene, protein, complex,
  molecule, cell, receptor, compartment, process) and mechanism relations
  (activation, inhibition, binding, modification, translocation, conversion)
  each backed by a verbatim source quote and locator, machine-audits every
  arrow direction against its own quote (passive voice, loss-of-function and
  upstream/downstream phrasing included, Chinese and English), lays entities
  out in canonically ordered compartments with membrane-role receptors
  straddling the bilayer, and delivers a layered editable SVG with real
  PNG/PDF previews plus a draw.io/mxGraph second source, a provable
  edit-and-re-export round-trip, PTM badges, evidence-tier dashes, a
  four-language legend that is provably consistent with the figure, an
  element-to-source map, semantic checks, and a contract-complete result.json.
  Trigger whenever the task asks to draw, revise, or export a biological
  mechanism, pathway, signalling cascade, or metabolic route from real paper,
  figure, caption, or case description.
---

# Biological Mechanism & Pathway Diagram Skill

This Skill turns real biological material into an **editable, checkable,
source-bound figure** — not a decorative illustration. A mechanism figure is a
mechanistic claim: every entity, every arrow, and every compartment carries
meaning, so an arrow pointing the wrong way or a protein drawn in the wrong
compartment is a wrong scientific statement. The pipeline is:

```
material → entity list → relation list → source check → compartment-aware
layout → editable SVG → semantic audit → PNG/PDF export → result.json
```

A small deterministic Python toolkit (`src/`) does layout, SVG
generation/editing, validation, and export. The agent's job is the *semantic*
part: read the actual source files and decide what each entity and each arrow
**is** and **where it sits**. Never invent a name, value, unit, direction, or
compartment that the material does not state.

## 1. Runtime contract (do not change)

- Input: `/input/case.json` and `/input/task.md`, plus material files listed in
  `case.json` (PDFs are the real sources; parse them, never trust filenames or
  domain labels).
- Work dir: `/app/work` (intermediate files, `spec.json`).
- Output dir: `/app/output` (final editable SVG + PNG/PDF + `result.json`).
- Budget: 64 model requests, 900 s wall time, 16384 tokens/response.
  Save the spec and SVG **early**, then improve incrementally.
- Skill scripts are installed under `/skills/weekly-skill/src/`. If the path
  differs, locate them with:
  `find /skills /app -name runner.py -path '*weekly-skill*' 2>/dev/null`.
- Workorder: `biological_mechanism_pathway`.

## 2. Pipeline, step by step

### Step A — Read the source material

1. Read `/input/case.json` (find `case_id`, `output_contract`, and the material
   file list) and `/input/task.md`.
2. Read **every** material file. For PDFs use the platform PDF text/render/OCR
   tools and read the actual pages. Record each finding's **locator**
   (`file + page/section/line`) and a short **verbatim quote**.
3. Determine what the figure must show (from `task.md`): the entities, the
   relationships, the compartments, and whether this is a *new figure* or an
   *edit* of an existing draft (if an input SVG/draft is given, edit it — do
   not redraw it).

### Step B — Extract entities

For each entity that must appear, record:

```json
{"id": "receptor", "label": "TNFR1", "category": "protein",
 "compartment": "membrane",
 "identifiers": {"uniprot": "P19438"},
 "sources": [{"locator": "fig3.pdf p2", "quote": "TNFR1 ..."}],
 "uncertainty": null}
```

Entity taxonomy (category drives glyph + color + legend):

| category | glyph | notes |
|---|---|---|
| `gene` | green rounded rect, **italic label** | DNA-level entity |
| `protein` | blue rounded rect, upright label | protein-level entity |
| `protein_complex` / `complex` | blue rounded rect, **double border** | multi-subunit assembly |
| `molecule` / `metabolite` / `small_molecule` | orange **ellipse** | ligand, metabolite, second messenger |
| `rna` | green rounded rect, italic | transcript |
| `receptor` | green node with a receptor glyph, **sits on the membrane band** | cell-surface receptor |
| `ion_channel` | green node with a channel glyph, on the membrane band | channel / pore |
| `transporter` | green node with a channel glyph, on the membrane band | transporter / carrier |
| `cell` / `cell_type` | purple rounded rect | whole cell or cell type |
| `process` / `biological_process` | gray **dashed** rounded rect | a named biological process |
| `phenotype` | gray **hexagon** | observable outcome / phenotype |
| `compartment` | dashed labeled panel | subcellular/tissue location (drawn as container) |
| `other` | neutral gray rounded rect | anything the source does not classify |

Rules:
- `id` — unique, stable, ASCII (`tnfr1`, `kinase`, `nfb`). Never renumber.
- `label` — the exact term/casing from the source (`TNFα`, `IL-10`, `Ca²⁺`).
- **Gene vs protein**: keep them as *separate entities* when the source uses the
  same symbol at both levels (e.g. `TP53` gene vs p53 protein); record both and
  note the distinction in `uncertainty` or `identifiers`.
- **Complex vs member**: a family (e.g. "TNFR1/2") or a complex is one
  `protein_complex` entity, not one box per member, unless the source draws the
  members separately.
- `compartment` — the compartment id from the material's spatial statement.
  Canonical order (used when no explicit `order` is given): extracellular →
  membrane → cytosol → endosome → er → golgi → mitochondria → nucleus → other.
  Leave `null` if the source does not state a location; do **not** guess.
- **Membrane-role entities** (`receptor`, `ion_channel`, `transporter`) must be
  assigned to a compartment whose `style.shape` is `"membrane"` (the bilayer
  band); otherwise the gate `receptor_off_membrane` fires. They are drawn
  straddling the band with a gap in the bilayer at their position.
- `identifiers` — UniProt/HGNC/GeneID/CHEBI when the source gives them.
- `sources` — at least one locator + quote. A missing source is a real defect.

### Step C — Extract relations

Record every relationship with a **type** and, for directed types, the correct
**direction**:

```json
{"id": "r1", "source": "ligand", "target": "receptor", "type": "binds",
 "sources": [{"locator": "fig3.pdf p1", "quote": "ligand binds receptor"}],
 "confidence": "high", "uncertainty": null}
```

Relation grammar (type → meaning → arrow):

| type | meaning | arrow / line |
|---|---|---|
| `activates` / `stimulates` | positive regulation A→B | filled arrow →, solid |
| `inhibits` / `represses` | negative regulation A→B | tee bar ⊣, solid |
| `regulates` | sign **not stated** | open arrow →, solid |
| `transcriptionally_regulates` | transcriptional control A→B | filled arrow →, dashed |
| `translates` | mRNA→protein synthesis | filled arrow →, dashed |
| `binds` / `interacts` | physical binding (undirected) | no head —, solid |
| `associates` | proposed / correlation only | no head —, dotted |
| `modifies` | unspecified covalent modification A→B | circle ○→, solid |
| `phosphorylates` / `dephosphorylates` / `ubiquitinates` / `polyubiquitinates` / `acetylates` / `methylates` / `sumoylates` / `hydroxylates` | the named covalent modification A→B | circle ○→, solid |
| `cleaves` | proteolytic cleavage A→B | filled arrow →, solid |
| `degrades` | promotes degradation of B | tee bar ⊣, dashed |
| `translocates` / `transports` | movement / transport A→B | open arrow →, solid |
| `secretes` | secretion of B | open arrow →, dashed |
| `recruits` | A recruits B to a site/complex | open arrow →, dashed |
| `catalyzes` / `converts` | enzymatic conversion A→B | filled arrow →, **dashed** |
| `produces` | generates / synthesizes A→B | filled arrow →, solid |
| `precedes` | temporal order A→B | filled arrow →, dashed |
| `part_of` / `contains` | containment (usually nested) | arrow →, solid |

Modification relations draw a **PTM badge** on the target node: `+P`
(phosphorylates), `-P` (dephosphorylates), `Ub` / `Ub(n)` (ubiquitinates /
polyubiquitinates), `Ac`, `Me`, `SUMO`, `OH`, `Cut` (cleaves), `Deg`
(degrades), `Tx` (transcriptionally_regulates), `Tl` (translates).

Confidence tiers (set `confidence` on each relation; `high` is the default):

| confidence | rendering |
|---|---|
| `high` | solid line |
| `medium` | short-dash line (6 3) |
| `low` | dotted line (3 3) |
| `putative` / `unknown` | dotted **grey** line; documented in the legend's evidence tier |

Direction rules (the highest-frequency failure mode — check every arrow twice):
- "A activates B" ⇒ `source=A, target=B, type=activates` (arrow A→B).
- "B is activated by A" ⇒ still `source=A, target=B`.
- "A inhibits B" ⇒ `type=inhibits`, the tee bar sits at **B**'s end.
- "A is phosphorylated by B" ⇒ `source=B, target=A, type=phosphorylates`.
- "B acts downstream of A" ⇒ `source=A, target=B`.
- "A is required/necessary/essential for B" ⇒ `source=A, target=B`.
- "Loss/knockdown/deletion of A reduces B" ⇒ A **promotes** B (double
  negative) ⇒ `source=A, target=B, type=activates`.
- If the source does not state a direction or sign, use `associates` /
  `regulates` and set `uncertainty: "direction/sign not stated in source"` —
  **never** guess activation vs inhibition.
- Contradictory or missing evidence is recorded, never silently resolved.

### Quote quality (drives the direction audit)

Every directed relation must carry a quote that **names both endpoints** (or
their unambiguous short forms) **and** the regulating verb, e.g.
`"IFN-γ activates the IFNGR1/2 receptor"` rather than `"this activates the
receptor"`. The runner re-reads each quote and re-derives the direction
(machine audit, English + Chinese); when the quote contradicts the declared
arrow the relation is **corrected** and a `direction_corrected` warning
documents the original claim, and when the quote cannot establish the
direction the edge renders **grey dashed with "?"** and
`direction_unverified` fires. Prefer short quotes copied verbatim from the
material; the canonical example material sentence should ideally contain both
endpoint names, and you may join two verbatim spans with `...` if the source
writes them apart.

### Step D — Write the spec and generate

Write `/app/work/spec.json`:

```json
{
  "layout_type": "compartments",
  "compartments": [
    {"id": "extracellular", "label": "Extracellular"},
    {"id": "membrane", "label": "Plasma membrane"},
    {"id": "cytosol", "label": "Cytosol"},
    {"id": "nucleus", "label": "Nucleus"}
  ],
  "entities": [ ...as above... ],
  "relations": [ ...as above... ],
  "edits": [],
  "style": {}
}
```

- `compartments` appear in the order the biology implies (extracellular →
  membrane → cytoplasm → nucleus, or tissue → cell → organelle). Omit the key
  entirely when the source gives no spatial structure. A compartment may carry
  `style.shape`: `"membrane"` (bilayer band), `"nucleus"` (double envelope), or
  the default box.
- `layout_type`: `compartments` when compartments exist; otherwise `flow`
  (mostly directed regulation), `hierarchy` (mostly contains/part_of), or
  `concept` (undirected network). Leave unset to auto-select.

Then run:

```bash
python3 /skills/weekly-skill/src/runner.py \
  --case /input/case.json --task /input/task.md \
  --spec /app/work/spec.json --work /app/work --out /app/output
```

This writes `diagram.svg`, `diagram.png`, `diagram.pdf`, `diagram.drawio`
(draw.io / mxGraph second source with true source→target connections),
`editability_proof.json` (a copy is relabeled, re-exported and pixel-checked
to prove the SVG stays editable), and `result.json`. Read `result.json`; if
`status` is `partial` or `failed`, fix the issues in `checks.issues` and
re-run (the pipeline is idempotent and deterministic — the same spec
re-renders byte-identically).

### Step E — Verify the result (always)

Open `diagram.svg` (or read it) and check that every entity, arrow direction,
sign, compartment, number, and unit matches the source. Then open `result.json`
and confirm `files.svg/png/pdf/drawio` exist, `exports.*.valid == true`,
`checks.summary.errors == 0`, and every entry in `checks.direction_audit` is
`verified` (any `corrected` entry means the declared arrow disagreed with its
own quote — fix the spec and re-run; any `unverified`/`no_quote` edge is drawn
grey with "?" — supply an endpoint-naming quote or an explicit uncertainty).
Fix anything that fires or justify it in the result.

## 3. Editable SVG rules (enforced by the toolkit)

- Text is real `<text>`/`<tspan>` (selectable); never rasterize labels.
- Layers: `layer-compartments`, `layer-edges`, `layer-nodes`, `layer-legend`.
- Every node: `<g id="node-<id>" data-entity-id=... data-category=... data-sources=...>`.
- Every edge: `<g id="edge-<id>" data-relation-id=... data-type=... data-direction=... data-audit=... data-sources=...>`.
- Edges are routed straight when clear, or as a quadratic curve **around**
  any non-endpoint node they would otherwise cross (feedback/back edges);
  parallel relations between the same pair fan out so none overlaps.
- Gene/rna labels are italic; protein labels upright; complexes double-bordered;
  membrane compartments draw a bilayer band with a **gap** where each
  receptor/channel/transporter node straddles it.
- Node label text colour is chosen to keep ≥ 4.5:1 (WCAG AA) contrast on the
  node fill.
- Never embed a base64 `<image>` to fake editability — that fails validation.

## 4. Local edits with source preservation

For an *edit* task, put operations in `spec.json.edits` and re-run; the
pipeline edits the SVG in place and reports a before/after diff so unchanged
objects are provably untouched.

```json
{"edits": [
  {"op": "set_label", "id": "gene", "label": "Target gene"},
  {"op": "move", "id": "kinase", "dx": 0, "dy": 30},
  {"op": "recolor", "id": "receptor", "fill": "#ffe0e0", "stroke": "#c0392b"},
  {"op": "set_edge", "id": "r3", "type": "inhibits"},
  {"op": "remove", "id": "e3"}
]}
```

Supported ops: `set_label`, `move`, `recolor`, `set_edge`, `remove`. Each op is
recorded in `result.json.changelog` and the change set in `result.json.diff`.

## 5. Provenance, uncertainty & feedback loops

- Every entity and relation must carry `sources` (locator + quote). The runner
  aggregates them into `result.json.sources`.
- **Source anchoring gate**: a missing, empty, or `UNSPECIFIED` source is an
  `error`. When material text is available, each verbatim `quote` is normalized
  (lowercase, letters/digits/CJK/Greek only) and checked as a substring of the
  material; a paraphrase that does not occur verbatim fires `quote_not_found`.
  Quotes may join two verbatim spans with `...`/`…` (ellipsis fragments are
  matched in order), and Greek letters are additionally matched via their Latin
  transliteration (NF-κB == NF-kB).
- **Direction audit**: every directed relation's arrow is re-derived from its
  own quote (passive voice, upstream/downstream, required-for, loss-of-function
  polarity, Chinese 被/位于下游/缺失 double negatives); mismatches are
  corrected with a `direction_corrected` warning, unresolvable ones render
  grey dashed + "?" and fire `direction_unverified`. See Step C for the quote
  quality rules that keep this green.
- **Number traceability**: every numeric `attrs` value is canonicalized
  (handles e-notation, `×10^n`, superscripts, thousands separators, and skips
  names like `IL-10`) and must occur in the material; otherwise
  `number_not_in_materials` fires (error, or warning when the value is marked
  `derived`).
- Unreadable or uncertain facts go into `uncertainty` on the entity/relation
  and into `result.json.human_confirm`; a **partial** result is honest and
  acceptable — keep the deliverable, list the limits, never fabricate.
- Feedback loops (A→…→A) are legitimate, detected in
  `result.json.checks.feedback_loops`, and drawn as **routed arcs** around
  non-endpoint nodes rather than straight lines through them.

## 6. Style overrides (optional)

```json
{"style": {
  "font_family": "Arial, 'Noto Sans', 'Noto Sans CJK SC', sans-serif",
  "font_size": 12, "max_node_w": 210, "grid_x": 170, "grid_y": 110,
  "edge_width": 1.5, "background": "#ffffff"}}
```

Category colors are fixed by `ENTITY_CATEGORIES` in `src/model.py`; change them
only with a documented reason. A continuous numeric mapping (expression,
log2FC, confidence) should be added via per-entity `style.fill` overrides and
must be documented in the legend — the validator flags any custom color the
legend does not explain.

## 7. Export & quality checks

The runner performs, and `result.json.exports` records:

- **SVG**: has `<svg>`, `<text>`, layers, provenance attributes, no raster
  smuggling, no dangling marker references.
- **PNG/PDF**: real rendering (cairosvg → rsvg-convert → inkscape →
  LibreOffice + poppler/ghostscript, falling back to matplotlib). Verifies
  magic bytes, dimensions (PNG) and page count (PDF).
- **Diagram checks** (`checks.issues`): node overlap, text overflow, self-loops,
  out-of-canvas, missing source, missing unit, dangling relation, unknown
  category, unknown relation type, compartment reference errors, legend/color
  mismatch, contradictory (opposite-sign) edges, **edge routed through a
  non-endpoint entity**, crossing edges, **over-dense canvas**
  (`over_dense`: node area > 35% of the canvas), **membrane-role entity outside
  a membrane compartment** (`receptor_off_membrane`), **label contrast below
  WCAG AA 4.5:1** (`wcag_low_contrast`), direction-audit warnings, and the
  source/number gates above.
- **Legend**: built from the figure itself (no hand-written legend can
  diverge), covers every used entity category, relation type, PTM badge,
  evidence tier and the unknown-direction mark, and is captioned in four
  languages (图例 / Legend / Leyenda / Légende).
- **Reproducibility**: `result.json.verification` records `spec_sha256`,
  `svg_sha256` and a `layout_fingerprint`; the same spec re-renders
  byte-identically (no timestamps).
- **Contract echo**: `result.json.output_contract` echoes every field of
  `case.json.output_contract` (parsing dict / list / `required` / `properties`
  shapes) and lists any field left unfilled in `unfilled_output_contract`.

Read `result.json.checks.summary` after every run; fix `error` items first.

## 8. Error handling

| Situation | Action |
|---|---|
| material file missing / unreadable | record in `uncertainty`, continue with what is available, `status: "partial"` |
| contradictory description | extract both, keep `uncertainty`, let `checks.contradictions` flag it |
| direction/sign not stated | use `associates`/`regulates` with explicit uncertainty — do not guess |
| renderer unavailable | PNG/PDF noted as missing with the reason; SVG is still delivered |
| font missing | fall back to a generic `sans-serif`; note in `human_confirm` |
| no entities extracted | do not fabricate; `status: "failed"` and explain |

## 9. Scope & limitations

In scope: biological **mechanism / signalling / metabolic pathway** figures
with correct entity classes, interaction semantics, compartments, legend
consistency, editability, provenance and verified export. Out of scope:
statistical analysis, experimental design, and article writing. Layout is
deterministic; complex topologies may need one `move` edit, which the edit ops
support.

## 10. Minimal example (illustrative — not a graded answer)

`/app/work/spec.json`:

```json
{"layout_type": "compartments",
 "compartments": [{"id": "out", "label": "Outside"}, {"id": "in", "label": "Inside"}],
 "entities": [
   {"id": "a", "label": "Ligand A", "category": "molecule", "compartment": "out",
    "sources": [{"locator": "material p1", "quote": "Ligand A"}]},
   {"id": "b", "label": "Receptor B", "category": "protein", "compartment": "in",
    "sources": [{"locator": "material p1", "quote": "Receptor B"}]},
   {"id": "c", "label": "Effector C", "category": "protein", "compartment": "in",
    "sources": [{"locator": "material p1", "quote": "Effector C"}]}],
 "relations": [
   {"id": "r1", "source": "a", "target": "b", "type": "binds",
    "sources": [{"locator": "material p1", "quote": "A binds B"}]},
   {"id": "r2", "source": "b", "target": "c", "type": "inhibits",
    "sources": [{"locator": "material p1", "quote": "B inhibits C"}]}]}
```

```bash
python3 /skills/weekly-skill/src/runner.py --case /input/case.json \
  --task /input/task.md --spec /app/work/spec.json --work /app/work --out /app/output
```

Illustrative `result.json` excerpt (not real scores):

```json
{"case_id": "case-1", "status": "success", "workorder": "biological_mechanism_pathway",
 "files": {"svg": "diagram.svg", "png": "diagram.png", "pdf": "diagram.pdf", "drawio": "diagram.drawio"},
 "checks": {"summary": {"errors": 0, "warnings": 0, "info": 0}},
 "exports": {"svg": {"valid": true}, "png": {"valid": true}, "pdf": {"valid": true}}}
```
