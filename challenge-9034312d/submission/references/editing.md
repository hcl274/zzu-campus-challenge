# Editing: source-preserving changes

There are two edit paths. Pick by what the task supplies.

## A. The task supplies a starting figure → draft mode

Use this when a draft SVG/PDF must be **revised** rather than redrawn. Put the draft path and
the edit list in `spec.json`; the runner edits the original tree in place.

```json
{"draft": {"path": "materials/fig.svg"},
 "edits": [
   {"op": "set_text", "id": "caption", "old": "Panel A", "new": "Panel B",
    "source": {"locator": "materials/paper.pdf p3", "quote": "Panel B shows ..."}},
   {"op": "set_attr", "id": "arrow-1", "attr": "marker-end", "value": "url(#arrowhead)",
    "source": {"locator": "materials/paper.pdf p3", "quote": "flow from A to B"}},
   {"op": "move", "id": "node-7", "dx": 0, "dy": 24},
   {"op": "remove", "id": "legend-extra", "reason": "legend item no longer drawn"},
   {"op": "add_text", "id": "note-1", "x": 40, "y": 300, "text": "n = 3"}]}
```

| op | fields | effect |
|---|---|---|
| `set_text` | `id`, `old` (optional guard), `new` | replaces the text of a `<text>`/`<tspan>`; `old` must match or the op is reported `old_value_mismatch` |
| `set_attr` | `id`, `attr`, `value` | sets one attribute (e.g. `marker-end`, `stroke`, `fill`) |
| `move` | `id`, `dx`, `dy` | adds to the element's `translate(x y)` |
| `remove` | `id` | removes the element (and nothing else) |
| `add_text` | `id`, `x`, `y`, `text` | appends a new `<text>` element |

`id` may be an element id, `tag#id`, or `text=<current content>` for a text element whose id
you do not know.

What the runner guarantees and reports:

- `diagram_original.svg` — the untouched input, `diagram.svg` — the edited result.
- `edit_diff` / `changelog` — per element `{element_id, op, before, after, source}`.
- `untouched` — `{elements_before, elements_after, unchanged, changed_or_removed, added}`;
  `changed_or_removed` should never exceed the number of edits.
- every edit's `source` quote is re-verified against the real file (`evidence_report.json`).
- PNG/PDF are rendered from the **edited** SVG, never from the old preview.

A PDF draft is converted with `pdftocairo -svg -f 1 -l 1`; if that tool is unavailable the
runner records `draft_unavailable` and the case is `failed` with the reason — do not silently
redraw and pretend the original was preserved.

## B. Edit a diagram this Skill generated

When you already have `nodes`/`edges` in the spec, add an `edits` array. The pipeline draws
the figure first, then applies the ops to its own SVG and re-validates the edited model
(`stage: post_edit`). Supported ops: `set_label`, `move`, `recolor`, `set_edge`, `add_node`,
`remove`.

```json
{"kind": "apparatus", "nodes": [...], "edges": [...],
 "edits": [
   {"op": "set_label", "id": "reactor", "label": "固定床反应器"},
   {"op": "move", "id": "pump1", "dx": 0, "dy": 40},
   {"op": "recolor", "id": "reactor", "fill": "#ffe0e0", "stroke": "#c0392b"},
   {"op": "set_edge", "id": "c2", "type": "energy"},
   {"op": "add_node", "id": "e9", "label": "新节点", "x": 120, "y": 200, "category": "unit"},
   {"op": "remove", "id": "e3"}]}
```

- `set_label` rebuilds the per-script `<tspan>`s (CJK/Latin keep their own fonts).
- `set_edge` updates both the semantic type and the visual (colour, dash, arrowhead).
- `remove` cascades to edges attached to the removed node (`remove_dependents`).
- Unchanged objects stay byte-identical; `edit_diff` records `changed=false` for them.

## C. Visual check after any edit

Open `diagram.png` and compare with `diagram_original.svg` (draft mode) or with the previous
run. Confirm the edited labels/arrowheads are visible, untouched elements did not move, and
the legend still matches what is drawn. `untouched_unverified` means the XML could not be
compared — inspect manually and say so in `uncertainty`.
