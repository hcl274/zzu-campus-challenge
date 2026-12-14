---
name: apparatus-route-diagram
description: >
  Turn real experimental material into an editable, source-grounded apparatus
  diagram (parts with ports and material/energy/signal connections) or a
  technical-route diagram (stages, steps, branches, merges and feedback) as
  native SVG with selectable text, stable object IDs, explicit provenance,
  orthogonal pipe routing, automated consistency checks, and verified PNG/PDF
  export. Trigger when the task asks to draw, revise or export an experimental
  setup, equipment/装置图, process flow, 工艺路线 or 技术路线图 from actual
  research material; data charts (bar/line/scatter) only when the task
  explicitly asks to plot tabular numbers. Not for poster art or writing
  the paper text itself.
---

# Apparatus & Technical-Route Diagram Skill

This Skill turns real experimental material into an **editable, checkable,
export-ready apparatus or route diagram** — not a decorative illustration.
The pipeline is:

```
material → part/step & connection extraction → layout →
  editable SVG (ports + orthogonal routing) → checks → PNG/PDF → result.json
```

A small deterministic Python toolkit (`src/`) does layout, SVG generation /
editing, validation and export. The agent's job is the *semantic* part: read
the actual source files and extract the parts, steps, ports and connections
that the material **actually supports**. Never invent a part name, a quantity,
a port, an arrow direction, a numeric value or a unit.

## 1. Runtime contract (do not change)

- Input: `/input/case.json` and `/input/task.md`, plus material files listed in
  `case.json` (PDFs are the real sources; parse them, do not trust filenames).
- Work dir: `/app/work` (intermediate files, `spec.json`).
- Output dir: `/app/output` (final editable SVG + PNG/PDF + `result.json`,
  plus `element_map.json` and `provenance.json` for independent review).
- Budget: 64 model requests, 900 s wall time, 16384 tokens/response.
  Save the spec and SVG **early**, then improve incrementally.
- The pipeline writes `result.json` automatically — a skeleton as soon as it
  starts (so even a crash leaves a parseable partial) and the full result at
  the end. **Never hand-write `result.json`**; always finish each case by
  invoking the runner.
- The Skill scripts are installed under `/skills/weekly-skill/src/`. If that
  path differs, locate them with:
  `find /skills -name runner.py -path '*weekly-skill*' 2>/dev/null`.

## 2. Two diagram kinds

Decide once, from `task.md` and the material, which kind is needed:

| kind | what it draws | key objects |
|---|---|---|
| `apparatus` | 实验装置图 — equipment + pipes/tubes | parts, ports, connections with flow type |
| `route` | 技术路线图 / 工艺流程图 — stages & steps | stages, steps, precedence / branch / merge / feedback |
| `flow` | plain process flow (no ports, no stages) | steps, precedence / parallel links |
| `chart` | 数据图表 — bar / line / scatter from tabular source data | series, categories, values with per-series sources |

`kind` can be written in `spec.json`; otherwise it is auto-detected from the
presence of ports / quantities (→ apparatus) or stages / branch-merge links
(→ route). A `chart` object in `spec.json` selects the chart pipeline.

**Choose `chart` only when the task explicitly asks for a data chart of
tabular numbers** (e.g. "绘制统计图/数据图/柱状图"). An apparatus, workflow,
technical route or pathway figure stays a diagram even when it contains
numbers — put those numbers on the entities/steps as annotations instead.

The chart object:

```json
{"kind": "chart", "chart": {
  "type": "bar",                 // bar | line | scatter
  "title": "…",
  "x": {"label": "组别", "categories": ["A", "B"], "source": {"locator": "…", "quote": "…"}},
  "y": {"label": "%", "min": null, "max": null, "unit": "%", "source": {…}},
  "series": [{"id": "s1", "label": "某组", "color": "#1f6f8b",
              "values": [12.5, 20.0], "errors": [1.2, 2.0],
              "source": {"locator": "…", "quote": "must contain every value verbatim"}}],
  "source": {…}}}
```

Rules: every series needs a source whose quote contains all its values
verbatim (numbers absent from the quote are flagged `numeric_not_in_quote`);
leave `y.min`/`y.max` as `null` for auto-range unless the source states the
axis range; never invent numbers.

When the material gives an actual table, bind the series to it by column name
instead of retyping numbers — the engine then writes `data_map.json` mapping
every bar/point to its table row and column:

```json
{"chart": {..., "data": {"categories": ["A", "B", "C"],
  "columns": {"yield": [61.2, 74.8, 83.5], "yield_err": [1.1, 2.0, 1.5]}},
  "series": [{"id": "s1", "label": "产率", "column": "yield",
              "error_column": "yield_err", "source": {…}}]}}
```

## 3. Pipeline, step by step

### Step A — Read the source material

1. Read `/input/case.json` (find `case_id`, `output_contract`, the list of
   material files) and `/input/task.md`.
2. Read every material file. For PDFs use the platform PDF text/render/OCR
   tools; read the actual pages, not the filename. Record each finding's
   **locator** (file + page/section/line) and a short verbatim quote.
3. Identify what the diagram must show: which parts/steps, which connections,
   and whether this is a *new diagram* or an *edit* of an existing draft SVG
   (if a draft is provided, edit it — do not redraw).

### Step B — Extract parts / steps (nodes)

Every node carries `sources` (locator + quote) and an optional `uncertainty`.
Apparatus parts additionally carry `ports` and `qty`; route steps carry
`stage`, `inputs`, `outputs`.

```json
{"id": "reactor", "label": "反应器", "category": "reactor", "qty": 1,
 "shape": "cylinder", "icon": "reactor", "sub": "1.0 g, 5% Ni/Al2O3",
 "ports": [
   {"id": "reactor.in", "side": "left", "label": "进料口", "kind": "material",
    "direction": "in"},
   {"id": "reactor.out", "side": "right", "label": "出料口", "kind": "material",
    "direction": "out"}],
 "attrs": {"T": {"value": 300, "unit": "K",
                 "source": {"locator": "fig3.pdf p2", "quote": "300 K"}}},
 "sources": [{"locator": "fig3.pdf p1", "quote": "反应器 ..."}],
 "uncertainty": null}
```

Rules:
- `id` — unique, stable, ASCII (`feed`, `pump1`, `reactor`). Do not renumber.
- `label` — the exact term from the source; keep units where the source does.
- `category` — apparatus: `vessel/reactor/tank/pump/valve/mixer/heater/cooler/
  exchanger/separator/column/filter/sensor/controller/source/sink/instrument/
  unit`; route: `process/stage/decision/start/end/concept`; biological:
  `protein/gene/rna/complex/small_molecule/receptor/ligand/enzyme/
  transcription_factor/cell/ion`. Drives colour + legend.
- `shape` — optional override; auto-picked from `category` otherwise. Values:
  `rect/round/stadium/ellipse/circle/diamond/hexagon/document/note/chevron/
  vial/cylinder/transmembrane/membrane`. Cylinders for vessels/reactors,
  `stadium` for process steps, `chevron` for stages, `diamond` for decisions.
- `icon` — **optional** apparatus pictogram: `pump/valve/flask/furnace/
  reactor/sensor/balance/computer/cell/molecule`. Add it only when the label
  is short and the node is large; a small node drops the icon automatically,
  and a label should never collide with it. When in doubt, omit `icon` — the
  category already picks the shape/colour.
- `sub` — **optional** secondary line for parameters (temperature/flow/mass),
  e.g. `50 mL·min⁻¹`, `1.0 g, 5% Ni/Al2O3`. Put parameters here, not in the
  title; omit when the box would become crowded.
- `italic` — `true` for gene symbols (e.g. *EGFR*), `false` for proteins.
- `qty` — the number of identical units the source states (default 1). A
  `qty > 1` is drawn as one symbol with a `×N` suffix and flagged in checks —
  never draw extra units the source does not place explicitly.
- `ports` — only ports the material states. `side` ∈ `left/right/top/bottom`;
  `kind` ∈ `material/energy/signal/mechanical/unspecified`; `direction` ∈
  `in/out/io/unknown` (an edge must not leave an `in` port or enter an `out`
  port — the check flags it).
- `attrs` — measured values with `value` + `unit` + `source`. **Never fill a
  value you did not read.**
- `stage` (route) — the phase name; steps in the same stage share a vertical
  band in the drawing.
- `compartment` (biological) — `extracellular/membrane/cytosol/nucleus/…`;
  entities are placed inside the matching horizontal band.
- `inputs` / `outputs` (route) — material/data in and out of the step, verbatim.

### Step C — Extract connections / links (edges)

Apparatus connections are anchored to ports and carry a **flow type**:

```json
{"id": "c1", "source": "reactor", "target": "separator",
 "from_port": "reactor.out", "to_port": "separator.in",
 "type": "material",
 "sources": [{"locator": "fig3.pdf p2", "quote": "产物进入分离器"}]}
```

| flow type | meaning | line / arrow |
|---|---|---|
| `material` | 物料流 | solid, → |
| `energy` | 能量流 (heat/cooling) | dashed, → |
| `signal` | 信号/信息流 | dotted, → |
| `mechanical` | 机械连接 | dash-dot, → |
| `unspecified` | connection, flow type not stated | solid, no arrow |

Route links use `precedes` (→), `parallel` (dashed —), `branch` (→, fan-out),
`merge` (→, fan-in), `feedback` (dashed →, routed backward), `depends_on`
(dotted →). A biological **mechanism / pathway** (e.g. the challenge hint
"figure03 biological sources") uses one edge per relation with these types:

| type | meaning | line / head |
|---|---|---|
| `activate` | promotes activity | solid, → arrow |
| `inhibit` | suppresses / blocks | solid, ⊣ bar |
| `bind` | physical binding | solid, ○ open circle |
| `modify` | covalent modification | dashed, ● filled circle (label `P`/`Ub`/`Me`) |
| `transport` | movement between compartments | dashed, open triangle |
| `express` | transcription/translation | solid, → |
| `catalyze` | enzymatic conversion | solid, open triangle |
| `contain` | enclosure | dotted, no head |

Use the exact word: "activates and binds" is **two edges**, not one. Add a
short `label` for the modifier on a `modify` edge (`P`, `Ub`, `Me`) and for
stream media on apparatus edges (`heat`, `50 mL·min⁻¹`). You may override the
head per edge with `head` ∈ `arrow/tee/open/circle/circfill/none`.

Direction rules (the most common failure — check every arrow):
- "A 进入 B" / "A flows into B" / "A activates B" ⇒ `source=A, target=B`.
- "B receives from A" / "B is activated by A" ⇒ still `source=A, target=B`.
- If the source does not state a direction, use `unspecified` and record
  `uncertainty` — do not guess the arrow.
- A branch must have ≥2 outgoing; a merge must have ≥2 incoming. Missing
  partners are flagged by the checks, never silently invented.

### Step D — Write the spec and generate

Write `/app/work/spec.json`:

```json
{
  "kind": "apparatus",           // apparatus | route | flow | null (auto)
  "nodes": [ ...as above... ],
  "edges": [ ...as above... ],
  "edits": [],                   // optional local edits, see §4
  "style": {}                    // optional overrides, see §6
}
```

Then run:

```bash
python3 /skills/weekly-skill/src/runner.py \
  --case /input/case.json --task /input/task.md \
  --spec /app/work/spec.json --work /app/work --out /app/output
```

This writes `/app/output/diagram.svg`, `diagram.png`, `diagram.pdf` and
`result.json`. Read `result.json`; if `status` is `partial` or `failed`, fix
the issues in `checks.issues` and re-run (idempotent).

### Step E — Verify (always)

Open `diagram.svg` (or read it) and check every part name, quantity, port,
connection direction, flow type, stage, number and unit against the source.
Then confirm `result.json`: `files.svg/png/pdf` exist, `exports.*.valid==true`,
and `checks.summary.errors == 0`. Fix or justify anything flagged.

## 4. Editable SVG rules (enforced by the toolkit)

- Text is real `<text>` (selectable); labels are never rasterized.
- Layers: `layer-lanes`, `layer-edges`, `layer-nodes`, `layer-ports`,
  `layer-legend`.
- Nodes: `<g id="node-<id>" data-entity-id data-category data-label
  data-qty data-sources>`.
- Ports: `<g id="port-<node>-<port>" data-port-id data-node data-side>`.
- Edges: `<g id="edge-<id>" data-edge-id data-type data-flow-type
  data-sources>`; apparatus edges are orthogonal polylines between the exact
  ports; route edges run from source border to target border.
- Never embed a base64 `<image>` to fake editability — that fails validation.

## 5. Local edits with source preservation

For an *edit* task, put operations in `spec.json.edits` and re-run; the
pipeline edits the SVG in place and reports a before/after diff.

```json
{"edits": [
  {"op": "set_label", "id": "reactor", "label": "固定床反应器"},
  {"op": "move", "id": "pump1", "dx": 0, "dy": 40},
  {"op": "recolor", "id": "reactor", "fill": "#ffe0e0", "stroke": "#c0392b"},
  {"op": "set_edge", "id": "c2", "type": "energy"},
  {"op": "add_node", "id": "e9", "label": "新节点", "x": 120, "y": 200, "category": "unit"},
  {"op": "remove", "id": "e3"}
]}
```

Each op is recorded in `result.json.changelog`; the change set is in
`result.json.diff` (`changed`/`added`/`removed`). Notes:

- `set_label` rebuilds the per-script `<tspan>`s (CJK/Latin keep their fonts),
  never leaving a stale old label.
- `set_edge` updates both the semantic type and the visual (colour, dash,
  arrowhead/teehead; missing marker defs are added automatically).
- `remove` cascades to edges attached to the removed node (recorded as
  `remove_dependents`), so no dangling edge survives.
- Unchanged objects stay byte-identical; the edited SVG is re-validated after
  the edits (`stage: post_edit` in `result.json.checks`).

## 6. Style overrides (optional)

```json
{"style": {
  "font_family": "Arial, 'Noto Sans', 'Noto Sans CJK SC', sans-serif",
  "font_size": 12, "node_fill": "#eef3f8", "node_stroke": "#33475b",
  "edge_width": 1.4, "grid_x": 190, "grid_y": 110, "background": "#ffffff"}}
```

Category and flow-type colours are fixed in `src/svg.py`; change them only
with a documented reason.

## 7. Export & quality checks

The runner performs, and `result.json.exports` records:

- **SVG**: exists, has `<svg>`, `<text>`, layers, provenance attributes, no
  raster smuggling; embeds the full model in `<metadata id="model-embed">` so
  the drawing can be read back and re-derived.
- **PNG/PDF**: real rendering (cairosvg → rsvg-convert → inkscape →
  LibreOffice(+poppler/ghostscript) → matplotlib fallback). Verifies magic
  bytes, dimensions (PNG) and page count (PDF).
- **Diagram checks** (`checks.issues`): node overlap, text overflow, self-loop,
  out-of-canvas, missing source, missing unit, dangling edge, port mismatch,
  port direction, unported connection, unmerged branch, isolated node,
  quantity-noted; chart checks: value-vs-quote (`numeric_not_in_quote`), y-range,
  series/category length, missing sources.
- **Evidence embedded in `result.json`** (not just printed):
  - `exports.render_evidence`: `{png_width, png_height, nonbg_ratio, png_dpi,
    pdf_bytes, checker}`;
  - `verify_report`: 5 machine checks (layers ≥4, semantic ids unique,
    text-only, legend non-empty, content_map ↔ SVG bidirection) with
    per-item `passed`;
  - `edit_diff`: per-element `{element_id, changed, before, after}` —
    `changed=false` entries are the source-preservation evidence.

Read `result.json.checks.summary` after every run; fix `error` items first.

## 8. Error handling

| Situation | Action |
|---|---|
| material missing / unreadable | record in `uncertainty`, continue with what is available, `status: "partial"` |
| contradictory description (opposite direction, both A→B and B→A) | extract both, keep `uncertainty`, `checks.contradictions` flags it |
| port on a part not stated | do not invent the port; leave the connection unported and note it |
| renderer unavailable | PNG/PDF noted as missing with the reason; SVG still delivered |
| font missing (CJK) | fall back to generic `sans-serif`; note it in `human_confirm` |
| no parts/steps extracted | do not fabricate; `status: "failed"` and explain |

## 9. Scope & limitations

In scope: **experimental apparatus / setup diagrams** (parts, ports, material
/ energy / signal / mechanical connections), **process flows** and **technical
routes** (stages, steps, precedence, parallel, branch, merge, feedback) as
editable SVG with PNG/PDF previews and full provenance, plus **data charts**
(bar/line/scatter with value-vs-quote checks). Out of scope: numerical fitting
and statistical modeling beyond plotting the given numbers, judging whether the
experimental design is scientifically sound, poster/cover art aesthetics, and
article writing. Layout is automatic and deterministic; unusual topologies may
need one manual `move` edit, which the edit ops support.

## 10. Minimal example (illustrative — not a graded answer)

`/app/work/spec.json`:

```json
{"kind": "apparatus",
 "nodes": [
   {"id":"feed","label":"原料罐","category":"tank",
    "ports":[{"id":"feed.out","side":"right","kind":"material"}],
    "sources":[{"locator":"material p1","quote":"原料罐"}]},
   {"id":"pump1","label":"进料泵","category":"pump",
    "ports":[{"id":"pump1.in","side":"left","kind":"material"},
             {"id":"pump1.out","side":"right","kind":"material"}],
    "sources":[{"locator":"material p1","quote":"进料泵"}]},
   {"id":"reactor","label":"反应器","category":"reactor",
    "ports":[{"id":"reactor.in","side":"left","kind":"material"}],
    "sources":[{"locator":"material p1","quote":"反应器"}]}],
 "edges": [
   {"id":"c1","source":"feed","target":"pump1","type":"material",
    "from_port":"feed.out","to_port":"pump1.in",
    "sources":[{"locator":"material p1","quote":"原料经进料泵"}]},
   {"id":"c2","source":"pump1","target":"reactor","type":"material",
    "from_port":"pump1.out","to_port":"reactor.in",
    "sources":[{"locator":"material p1","quote":"进入反应器"}]}]}
```

```bash
python3 /skills/weekly-skill/src/runner.py --case /input/case.json \
  --task /input/task.md --spec /app/work/spec.json --work /app/work --out /app/output
```

Illustrative `result.json` excerpt (not real scores):

```json
{"case_id": "case-1", "status": "success", "diagram_kind": "apparatus",
 "files": {"svg": "diagram.svg", "png": "diagram.png", "pdf": "diagram.pdf"},
 "checks": {"summary": {"errors": 0, "warnings": 0, "info": 0}},
 "exports": {"png": {"valid": true}, "pdf": {"valid": true}, "svg": {"valid": true}}}
```
