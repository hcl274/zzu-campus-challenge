# spec.json — full format reference

Read this only when you need a field or a glyph you cannot find in SKILL.md.
Everything here is enforced or consumed by `src/runner.py`; nothing is optional
decoration.

## 1. Entities

```json
{"id": "egfr", "label": "EGFR", "category": "receptor",
 "compartment": "membrane", "aliases": ["ERBB1"], "identifiers": {"uniprot": "P00533"},
 "sources": [{"locator": "p2", "quote": "EGFR is expressed on the cell surface"}],
 "attrs": {"log2FC": {"value": "+2.3", "unit": "", "source": "Fig 2c"}}}
```

`id` is unique, stable ASCII (never the display label). `label` uses the
material's own wording. A gene and its protein are **two entities**; a family or
a complex is one `protein_complex`. `compartment` is `null` when the source
states no location — never guess one.

| category | shape / colour | notes |
|---|---|---|
| `gene`, `rna` | green rounded rect, italic | DNA/RNA, not the protein |
| `protein` | blue rounded rect | default for a named protein |
| `protein_complex` (= `complex`) | blue double-bordered rect | family, complex, dimer |
| `molecule` (= `metabolite`, `small_molecule`) | orange ellipse | ligand, drug, metabolite |
| `receptor` | green receptor glyph, straddles the membrane | `membrane: true` |
| `ion_channel`, `transporter` | green channel glyph | `membrane: true` |
| `cell` (= `cell_type`) | purple rounded rect | cell type, not a protein |
| `process` (= `biological_process`) | grey dashed rect | event/process node |
| `phenotype` | grey hexagon | phenotype outcome |
| `compartment` | dashed container panel | declared in `compartments` |
| `other` (= `concept`, `component`) | neutral grey rect | anything not above |

Membrane-role entities must sit in a compartment whose `style.shape` is
`"membrane"` when the figure has one; if the source states no spatial
organisation, the runner records `membrane_not_stated` (info) and draws the
glyph without a membrane band.

Compartment canonical order: `extracellular → membrane → cytosol → endosome →
er → golgi → mitochondria → nucleus → other`. `style.shape`: `"membrane"`
(double band), `"nucleus"` (double envelope), default box.

## 2. Relations

```json
{"id": "r1", "source": "egf", "target": "egfr", "type": "binds",
 "mechanism": "ligand binding to the extracellular domain",
 "confidence": "high", "sources": [{"locator": "p2", "quote": "EGF binds EGFR"}],
 "uncertainty": null}
```

| type | head | line | badge |
|---|---|---|---|
| `activates`, `stimulates` | arrow | solid | — |
| `inhibits`, `represses` | tee | solid | — |
| `regulates` | open arrow | solid | sign not stated |
| `binds`, `interacts` | none (undirected) | solid | — |
| `associates` | none | dotted | — |
| `modifies` | circle | solid | `M` |
| `phosphorylates` / `dephosphorylates` | circle | solid | `+P` / `-P` |
| `ubiquitinates` / `polyubiquitinates` | circle | solid | `Ub` / `Ub(n)` |
| `acetylates` / `methylates` / `sumoylates` / `hydroxylates` | circle | solid | `Ac` / `Me` / `SUMO` / `OH` |
| `translocates`, `transports` | open arrow | solid | — |
| `secretes` | open arrow | dashed | — |
| `catalyzes`, `converts` | arrow | dashed | — |
| `transcriptionally_regulates` | arrow | dashed | `Tx` |
| `translates` | arrow | dashed | `Tl` |
| `recruits` | open arrow | dashed | — |
| `cleaves` / `degrades` | arrow / tee | solid / dashed | `Cut` / `Deg` |
| `produces`, `part_of`, `contains` | arrow | solid | — |
| `precedes` | arrow | dashed | — |

Badges are drawn at the target node and every used badge gets a legend entry.
`confidence` selects the line style: `high` solid, `medium` dash 6-3, `low` dot
3-3, `putative`/`unknown` grey dot 1.5-2.5.

## 3. Optional fields

- `spec.title` — figure title (bold, top centre). `spec.conclusion` — one-line
  mechanism statement, rendered in the legend block as `Mechanism · 机制:`.
- `spec.data_encoding` — only when the figure really encodes data:
  `[{"channel":"fill"|"stroke"|"width","items":[{"value":"#e31a1c","meaning":"log2FC ≥ +1"}]}]`.
  Values must equal the entity style values (the runner compares them).
- `spec.required` — `[{item, kind, match}]`; `kind` ∈ entity / relation /
  compartment / branch / feedback / legend / format (Chinese aliases accepted:
  节点 / 边 / 关系 / 图例项 / 反馈环 / 分支 / 格式). Unmatched items are reported as
  `coverage_missing` (info) with the miss list in `result.json.coverage`.
- `spec.edits` — for `--edit-input` drafts: `set_label`, `move`, `recolor`,
  `set_edge`, `remove`. Unmatched targets are recorded as `not_found`, never
  silently dropped.
- `spec.negations` — negated statements from the material (「不/无/未」 next to a
  trigger verb); echoed as `negations_ledger` and never drawn as edges.
- `spec.style` — `font_family`, `font_size`, `max_node_w`, `grid_x`, `grid_y`,
  `edge_width`, `background`. Example:
  `{"font_family":"Arial, sans-serif","font_size":12,"max_node_w":210,"grid_x":170,"grid_y":110,"edge_width":1.5,"background":"#ffffff"}`.

## 4. Layout types

`compartments` (spatial: membrane/cytosol/nucleus), `flow` (regulatory cascade),
`hierarchy` (nested containment), `concept` (undirected). Omit and the runner
infers from the spec.

## 5. Direction audit statuses (machine re-read of each quote)

| status | meaning | what you do |
|---|---|---|
| `verified` | direction and sign agree with the quote | nothing |
| `corrected` | quote contradicted the declaration; already rewritten | read it, keep if true |
| `unverified`, `not_in_quote` | quote cannot settle the direction (pronoun, single endpoint, event nominal) | declared direction stands; add a better quote if one exists |
| `no_quote` | no verbatim quote at all | grey dashed edge with `?`; supply a quote |

Intervention statements ("X inhibitor blocks Y", "knockout of X reduces Y",
"loss of X enhances Y") are read as double negatives and therefore **verify**
rather than flip the arrow. Never stretch or invent a quote to change a status.

## 6. Minimal example

```json
{"layout_type":"flow",
 "entities":[{"id":"a","label":"Ligand A","category":"molecule",
              "sources":[{"locator":"p1","quote":"Ligand A"}]},
             {"id":"b","label":"Receptor B","category":"protein",
              "sources":[{"locator":"p1","quote":"Receptor B"}]}],
 "relations":[{"id":"r1","source":"a","target":"b","type":"binds",
               "sources":[{"locator":"p1","quote":"A binds B"}]}]}
```

## 7. Scope

Mechanism, signalling and metabolic pathway figures only — not statistics,
experimental design or manuscript writing. Missing material → `uncertainty` +
`partial`; no entities → `failed` without a fabricated figure.
