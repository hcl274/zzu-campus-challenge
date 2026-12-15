---
name: apparatus-route-diagram
description: >-
  Draw or revise an experimental apparatus diagram (parts, ports, material/energy/signal
  connections) or a technical-route / process-flow diagram (stages, numbered steps, branches,
  merges, feedback) as layered editable SVG with real PNG/PDF export, per-element provenance
  and machine checks. Use when a task supplies research material and asks for a 装置图,
  工艺流程图, 技术路线图, mechanism/pathway figure, or a chart of tabular source data.
  Not for poster art, data fitting or paper writing.
---

# Apparatus & technical-route diagrams

The engine (`src/`) is deterministic: it turns the `spec.json` you write into a layered,
editable SVG, re-verifies every source quote against the real files, renders PNG/PDF and
writes `result.json`. **You** do the semantics: read the actual material and record only the
parts, steps, ports and arrows it supports. Never invent a part, quantity, port, direction,
number or unit.

## 0. Read the workorder first

1. `/input/case.json` → `case_id`, `output_contract`, material paths. `/input/task.md` →
   which figure is asked for, and whether it is **new** or an **edit of a supplied figure**.
2. Read every material file (PDFs page by page; never trust a filename). Copy each file you
   cite into `/app/work/materials/` — the evidence checker re-opens them there (and in
   `/input`).
3. Write down the 1–3 facts that would most visibly break the figure if wrong (e.g. "both
   vessels return to A, not B"; "step 4 starts only after 2 and 3 finish"). Check the final
   spec against them.

## 1. Choose the mode and kind

| Mode / kind | Use when | Spec |
|---|---|---|
| `draft` + `edits` | a starting SVG/PDF figure must be revised, not redrawn | `{"draft":{"path":"materials/fig.svg"},"edits":[…]}` |
| `apparatus` | equipment + pipes: parts, ports, flows | nodes with `ports`; edges with `from_port`/`to_port` |
| `route` | 技术路线 / 工艺流程: stages and numbered steps | nodes with `stage`; `precedes`/`branch`/`merge`/`feedback` |
| `flow` | plain process flow | steps + `precedes`/`parallel` |
| `chart` | the task explicitly asks for a bar/line/scatter chart of tabular numbers | `chart` object; the engine reads the table itself |

A diagram that merely *contains* numbers stays a diagram — put them in `sub`/`attrs`, never
retype a table by hand. `kind` may be omitted: ports → apparatus, stages → route.

## 2. Write `/app/work/spec.json`

Minimal apparatus (every node and edge carries `sources`):

```json
{"kind":"apparatus",
 "nodes":[
  {"id":"feed","label":"原料罐","category":"tank",
   "ports":[{"id":"feed.out","side":"right","kind":"material","direction":"out"}],
   "sources":[{"locator":"materials/paper.pdf p2","quote":"原料罐"}]},
  {"id":"pump1","label":"进料泵","category":"pump","sub":"P-1",
   "ports":[{"id":"pump1.in","side":"left","kind":"material","direction":"in"},
            {"id":"pump1.out","side":"right","kind":"material","direction":"out"}],
   "sources":[{"locator":"materials/paper.pdf p2","quote":"进料泵"}]},
  {"id":"reactor","label":"反应器","category":"reactor",
   "ports":[{"id":"reactor.in","side":"left","kind":"material","direction":"in"}],
   "sources":[{"locator":"materials/paper.pdf p2","quote":"反应器"}]}],
 "edges":[
  {"id":"c1","source":"feed","target":"pump1","type":"material",
   "from_port":"feed.out","to_port":"pump1.in",
   "sources":[{"locator":"materials/paper.pdf p2","quote":"原料经进料泵"}]},
  {"id":"c2","source":"pump1","target":"reactor","type":"material",
   "from_port":"pump1.out","to_port":"reactor.in",
   "sources":[{"locator":"materials/paper.pdf p2","quote":"进入反应器"}]}]}
```

Route: `{"id":"s1","label":"…","category":"process","stage":"准备","sources":[…]}` plus
`{"id":"e1","source":"s1","target":"s2","type":"precedes"}`. Use `branch` (≥2 outgoing),
`merge` (≥2 incoming; add `"note":"AND"` or `"OR"`), `feedback` (add a `label` stating the
exit condition). Steps are numbered 1..n in source order and drawn as badges.

Draft edit: `{"draft":{"path":"materials/fig.svg"},"edits":[{"op":"set_text","id":"caption",
"old":"Panel A","new":"Panel B","source":{…}}]}` — ops `set_text`, `set_attr`, `move`,
`remove`, `add_text`. Only addressed elements change; everything else stays byte-identical
and the runner reports the untouched count. A PDF draft is converted with `pdftocairo -svg`.

Full field reference: [references/figure-schema.md](references/figure-schema.md).
Extraction rules (direction, same-kind units, waste/recycle, AND/OR, uncertainty):
[references/extraction-playbook.md](references/extraction-playbook.md).

## 3. Run

```bash
python3 /skills/weekly-skill/src/runner.py --case /input/case.json --task /input/task.md \
  --spec /app/work/spec.json --work /app/work --out /app/output
```

The runner writes `result.json` first (a skeleton, then the final result) plus `diagram.svg`,
`diagram.png`, `diagram.pdf`, `evidence_report.json`, `audit_report.json`, `probe.json`,
`element_map.json`, `provenance.json`, `gain_report.json`, `comparison.png` (and
`data_map.json` for charts). Re-running is idempotent; never hand-write `result.json`.

## 4. Verify (always)

1. `result.json.status` must be `success`. If `partial`, `status_blockers` names the exact
   checks to fix. Advisory layout warnings live in `warnings` and never block success.
2. Every node/edge has a `sources` locator + verbatim quote, and `evidence_report.json`
   shows it `verified`. A failed quote means the claim is wrong or mis-located — fix it,
   never edit the material.
3. `exports.svg/png/pdf.valid == true`. Open `diagram.svg` and `comparison.png`; check every
   label, quantity, port, arrow direction, flow type, step number and unit against the source
   and your Step-0 facts.
4. `checks.summary.errors == 0`, no `status_blockers`, and `contract_coverage.all_present ==
   true` — every `output_contract` field is mirrored at the root of `result.json`.
5. If the task supplied a draft, confirm `untouched.changed_or_removed` is no larger than the
   number of edits.

## 5. Failure modes

| Symptom | Action |
|---|---|
| material missing / unreadable | record in `uncertainty`, draw what is supported; expect `partial` (`source_file_missing`) |
| quote not verified | correct the locator/quote to the exact source text; never invent or "improve" the source |
| direction not stated | edge `type:"unspecified"` + `note:"方向未说明"` → grey dashed `?` arrow |
| two units of one kind | give each a `sub`/tag (`P-1`, `P-2`) so they are distinguishable |
| waste / recycle stream | terminal node with `role:"waste"`/`"product"` and a dedicated outlet port |
| font missing (CJK) | engine falls back to `sans-serif`; note it in `human_confirm` |
| renderer unavailable | SVG is still delivered; `exports.png/pdf` record the reason |
| no parts/steps extracted | do not fabricate — `status:"failed"` with the reason |

## Budget

64 model requests / 900 s / 16384 tokens per response. Write the spec and run once **early**
(the skeleton `result.json` exists after the first second), then spend the remaining budget
fixing blockers — not polishing prose.
