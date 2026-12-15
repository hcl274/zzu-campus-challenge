# Figure schema (machine-readable summary)

The spec the agent writes (`/app/work/spec.json`); the engine (src/) is the
only consumer. All fields optional except `nodes`.

```text
spec := {
  kind: "apparatus" | "route" | "flow" | null,     // auto-detected when null
  nodes: [node...],
  edges: [edge...],
  edits: [edit...],                                 // see SKILL.md §4-5
  style: {font_size, font_family, background, width, height, visual_grammar},
  chart: {chart...},                                // tabular-data branch
}
node := {
  id, label, category, qty?, sub?, shape?, icon?, italic?, fill?,
  ports?: [{id, side, label, kind, direction}],
  attrs?: {name: {value, unit, source}},
  stage?, compartment?, inputs?, outputs?, step?, role?, note?,
  sources: [{locator, quote}], uncertainty?
}
edge := {
  id, source, target, type, from_port?, to_port?, label?, note?,
  head?: arrow|tee|open|circle|circfill|none, color?, style?,
  sources: [{locator, quote}], uncertainty?
}
chart := {
  type: bar|line|scatter|box, stacked?, title?,
  table?: {path},                                   // engine reads the file
  aggregate?: {group, value, stat: mean_sd|mean_sem|sum|n},
  x: {label, categories?, source}, y: {label, unit?, min?, max?, source},
  series: [{id, label, color?, column?, error_column?, values?, errors?, source}]
}
```

Locator grammar: `materials/<file> [pN | Ln | §heading | field.path]` — the
evidence checker re-opens the file and requires the quote verbatim at the
location (PDF pages via pdftotext; text lines; CSV/XLSX tables; JSON fields).

Categories → legend colour; edge types → colour/dash/arrowhead (see the
semantics table in SKILL.md §3 Step C). `unspecified` edges render grey,
short-dashed, open-headed with a `?` badge; they require a `note`.
