# Extraction playbook

How to turn a paper, protocol, device list or an existing figure into a spec the engine can
draw *and* a reviewer can check. Every rule here maps to a machine check (code in brackets).

## 1. Apparatus: parts, ports, flows

1. **List the parts the source names**, in the order the source introduces them. One node per
   physical unit; `qty` only when the source states a count. A part mentioned only in a
   caption is still a part — record the caption as its source.
2. **Give every part that connects at least one port.** `side` faces the partner; `kind`
   says what flows (`material`/`energy`/`signal`/`mechanical`); `direction` is `in`, `out`,
   `io`, or `unknown`. A connection may not leave an `in` port or enter an `out` port
   [`port_direction`].
3. **Connections are anchored to ports**: `from_port`/`to_port` must exist on the two
   endpoints [`port_mismatch`]. If the source does not state a port, leave the edge unported
   and note it — never invent one.
4. **Flow type is a claim.** "加热/冷却" → `energy`; "数据线/信号" → `signal`; "物料/气体/
   液体流" → `material`. Do not upgrade an unqualified line to `material`.
5. **Material balance**: every material stream either continues, or ends at a node with
   `role: "waste"`/`"product"`/`"sink"` [`material_endpoint`].
6. **Same-kind units**: two pumps need `sub`/`tag` (`P-1`, `P-2`, 循环侧) or different
   `compartment`s [`same_kind_unit_unindexed`].

## 2. Technical route: stages and steps

1. **Stages are bands, steps are boxes.** Give each step its `stage` verbatim from the source;
   steps in one stage share a vertical band and a numbered badge.
2. **Numbering follows source order.** The engine numbers `process`/`stage`/`unit`/`step`
   nodes 1..n in the order you list them [`step_number_gap`]. If the source numbers them
   differently, set `step` explicitly and list them in that order.
3. **Branch / merge**: `branch` needs ≥2 outgoing, `merge` ≥2 incoming [`unmerged_branch`].
   State the merge logic (`"note": "AND"` / `"OR"`) when it matters [`merge_logic_unstated`].
4. **Feedback**: a `feedback`/`loop`/`recycle` edge carries a `label` with the exit condition
   (e.g. `未达标准`), or a `note` when the source gives none [`loop_exit_unstated`].
5. **Never reverse a sequence** to make the layout tidier: a `precedes` edge from a later step
   to an earlier one is flagged [`reversed_step_flow`].

## 3. Biological mechanism / pathway

One edge per relation, using the exact verb: "activates and binds" is **two** edges
(`activate` + `bind`), never one combined edge. Use `compartment`
(`extracellular`/`membrane`/`cytosol`/`nucleus`) to place entities in horizontal bands.
Genes are italic (`italic: true`), proteins are not.

## 4. Direction rules (the most common failure)

- "A 进入 B" / "A flows into B" / "A activates B" ⇒ `source=A, target=B`.
- "B receives from A" / "B is activated by A" ⇒ still `source=A, target=B`.
- The source does not state a direction ⇒ `type: "unspecified"` + `note` (the engine draws a
  grey dashed open-headed arrow with a `?` badge). **Never silently draw a directed arrow**
  for a direction the material does not state.
- Both A→B and B→A are stated ⇒ extract both and mark the pair in `uncertainty`;
  `checks.contradictions` records it.

## 5. Values, units, sources

- `attrs` carry `value` + `unit` + `source`. Never fill a value you did not read
  [`missing_unit` is info; a fabricated number fails the evidence check].
- Every node, port and edge carries `sources: [{locator, quote}]` where the quote is a
  **verbatim substring** of the file at that locator. The engine re-opens the file and
  rejects anything else [`source_not_verified`, `source_file_missing`, `missing_source`].
- Prefer a short quote that pins the claim ("泵以 50 mL/min 输送") over a whole paragraph.
- Copy each cited file into `/app/work/materials/` (the checker also searches `/input`).

## 6. Numbers inside a diagram vs a chart

If the task asks for a **chart of tabular data**, use the `chart` branch and bind to the real
table file; never retype numbers. If the figure is an apparatus/route/pathway that merely
contains numbers (yields, counts, temperatures), keep it a diagram and put the numbers in
`sub`/`attrs` — the chart branch would lose the entities and connections.

## 7. When the source is silent or contradictory

| Situation | What to do |
|---|---|
| part parameter missing | omit the `attrs` entry; note it in `uncertainty` |
| port not described | leave the connection unported + `note` |
| two readings of a direction | draw the better-evidenced one, keep the other in `uncertainty` |
| component identity unclear | draw a generic `unit` with the source's own label |
| table row/column ambiguous | bind by column name and let the engine report the mapping |

## 8. Edit mode (supplied figure)

When the task supplies a starting SVG/PDF and asks for a revision, **do not redraw it**:
address the existing elements by `id` with `set_text` / `set_attr` / `move` / `remove` /
`add_text`, each with its own `source` quote. The runner reports every change before/after and
the number of untouched elements, and re-verifies each edit's source quote. Only fall back to
a redraw when the draft cannot be parsed (record why in `uncertainty`).
