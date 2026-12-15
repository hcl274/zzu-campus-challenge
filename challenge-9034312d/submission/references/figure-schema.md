# Figure schema (machine-readable summary)

The spec the agent writes (`/app/work/spec.json`); the engine (`src/`) is the only
consumer. All fields are optional except `nodes` (or `draft`, or `chart`).

```text
spec := {
  kind: "apparatus" | "route" | "flow" | "chart" | null,   // auto-detected when null
  nodes: [node...],
  edges: [edge...],
  draft: {path: "materials/fig.svg" | "materials/fig.pdf"}, // edit mode (PDF → pdftocairo -svg)
  edits: [edit...],                                         // draft-mode operations
  style: {font_size, font_family, background, width, height, visual_grammar},
  chart: {chart...},                                        // tabular-data branch
}
node := {
  id, label, category, qty?, sub?, shape?, icon?, italic?, fill?, tag?,
  ports?: [{id, side: left|right|top|bottom, label?, kind: material|energy|signal|mechanical|unspecified,
            direction: in|out|io|unknown, sources?}],
  attrs?: {name: {value, unit, source}},                    // measured values only
  stage?, compartment?, inputs?, outputs?, step?, role?, note?,
  sources: [{locator, quote}], uncertainty?
}
edge := {
  id, source, target, type, from_port?, to_port?, label?, note?,
  head?: arrow|tee|open|circle|circfill|none, color?, style?,
  sources: [{locator, quote}], uncertainty?
}
draft edit := {
  op: set_text|set_attr|move|remove|add_text, id, old?, new?, attr?, value?,
  dx?, dy?, x?, y?, text?, source: {locator, quote}, reason?
}
chart := {
  type: bar|line|scatter|box, stacked?, title?,
  table?: {path},                                   // engine reads the file, never retype
  aggregate?: {group, value, stat: mean_sd|mean_sem|sum|n},
  x: {label, categories?, source}, y: {label, unit?, min?, max?, source},
  series: [{id, label, color?, column?, error_column?, values?, errors?, source}]
}
```

Locator grammar: `materials/<file> [pN | Ln | §heading | field.path]` — the evidence
checker re-opens the file and requires the quote verbatim at the location (PDF pages
via `pdftotext`; text lines; CSV/XLSX tables; JSON fields). It searches the work
directory, `/input`, and the case directory, so an absolute `/input/...` locator works
too.

### Node categories

Apparatus: `vessel reactor tank pump valve mixer heater cooler exchanger separator
column filter sensor controller source sink instrument unit`. Route: `process stage
decision start end concept`. Biological: `protein gene rna complex small_molecule
receptor ligand enzyme transcription_factor cell ion`.

Categories drive the legend colour. `shape`/`icon`/`fill` are optional refinements;
by default every node is a clean colour-coded rectangle (`decision` → diamond,
`start`/`end` → rounded). `style.visual_grammar: true` opts into category→glyph
auto-shaping; leave it off unless the task asks for equipment pictograms.

### Edge types and their visual grammar

| Apparatus flow | Line / head | Route / pathway relation | Line / head |
|---|---|---|---|
| `material` | solid → | `precedes` | solid → |
| `energy` | dashed → | `parallel` | dashed — |
| `signal` | dotted → | `branch` | → fan-out (≥2 outgoing) |
| `mechanical` | dash-dot → | `merge` | → fan-in (≥2 incoming) |
| `unspecified` | grey short-dash, open head + `?` | `feedback` | dashed → routed backward |
| | | `depends_on` | dotted → |
| | | `activate` / `inhibit` | solid → / solid ⊣ |
| | | `bind` / `modify` | ○ / dashed ● (`P`,`Ub`,`Me`) |
| | | `transport` / `express` / `catalyze` | dashed ▷ / solid → / solid ▷ |
| | | `contain` | dotted, no head |

An `unspecified` edge **must** carry a `note`; the engine draws it visibly uncertain.

`qty > 1` draws one symbol with `×N` and an info-level note. Same-kind units (two pumps,
three tanks) need a distinguishing `sub`/`tag`/`compartment`. Waste and product streams end
at a node with `role: "waste"`/`"product"`.

### Charts

Bind series to a real table (`table.path`) by column name; the engine reads the file and
writes `data_map.json` (row, column, value per mark). For raw replicate rows use
`aggregate: {group, value, stat}` and bind to `__agg_value` / `__agg_error`. In transcription
mode every value must appear verbatim in the series' source quote (`numeric_not_in_quote`
otherwise). Leave `y.min`/`y.max` `null` for auto-range unless the source states a range.
