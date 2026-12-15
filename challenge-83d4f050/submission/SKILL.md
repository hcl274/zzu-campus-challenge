---
name: bio-mechanism-pathway
description: >
  Draw or edit a biological mechanism / signalling / metabolic pathway figure
  from the case materials only. Extracts entities and relations, each backed by
  a verbatim quote and locator; lays them out in canonically ordered
  compartments with membrane receptors straddling the bilayer; audits every
  arrow direction against its own quote; delivers a layered editable SVG with
  real PNG/PDF previews, a draw.io second source, a proven edit-and-re-export
  round-trip, a multilingual legend, a machine-check report and a
  contract-complete result.json. Use when the task asks to draw, revise or
  export a mechanism, pathway, cascade or metabolic route from a paper, figure,
  caption or case description (English or Chinese).
version: 5.0.0
---

# Biological Mechanism & Pathway Diagrams

Pipeline: material → entity/relation list with quotes → machine checks → layout
→ editable SVG → PNG/PDF/draw.io → result.json. `src/` does everything
deterministic; **you** do the reading and never invent a name, value, unit,
direction or compartment.

Runtime: `/input/case.json` + `/input/task.md` (materials are the fact base);
work `/app/work`; output `/app/output`; scripts `/skills/weekly-skill/src/`;
budget 64 requests / 900 s / 16384 tokens per response.

## Workflow (in this order)

1. Read `/input/case.json` and `/input/task.md`. Decide the task form: **new
   figure** or **edit a given draft** — an SVG/draw.io/figure file means edit in
   place, never redraw.
2. Read every material file. For a PDF, extract the text and save it as
   `/app/work/materials_extracted.txt`; every fact you use needs a `locator`
   and a verbatim `quote`.
3. Write `/app/work/spec.json` (schema below). One entity per gene / protein /
   complex / cell / compartment; one relation per stated interaction. A relation
   whose direction the source does not state gets type `regulates` plus
   `uncertainty` — never a guessed arrowhead.
4. Optional but cheap: copy the task's "must cover" items into `spec.required`
   (entity label, relation id/type, compartment label, format name, `branch`,
   `feedback`, `legend`). Only exact matches — omit anything you cannot match.
5. Put numbers that literally appear in the material into `attrs:{name:{value,
   unit, source}}` (`derived:true` for values computed from a chart). No numbers
   in the source → no `attrs`. Add `spec.data_encoding` only if the figure really
   encodes data by colour/line width/size, and use exactly the same values as
   the entity styles.
6. Run:
   `python3 /skills/weekly-skill/src/runner.py --spec /app/work/spec.json`
   add `--extra-material /app/work/materials_extracted.txt` for PDF text and
   `--edit-input <draft.svg>` when editing an SVG draft.
7. Read `/app/output/result.json`. Fix **error-level** issues only
   (`checks.issues` with `level=="error"`), then re-run. Two re-runs is normal;
   stop after three and deliver honestly.
8. Warnings and info are advisory: `quality` says `with_warnings`, `human_confirm`
   lists them. Explain them there instead of chasing a clean run — do **not**
   invent or stretch quotes to turn an `unverified` direction green.
9. Confirm the deliverables: `files.svg/png/pdf/drawio` exist,
   `exports.*.valid` true, `editability_proof.status=="proven"`.
10. `status` is computed, not chosen: `success` when every contract field is
    filled, no error remains and an export is valid; `partial` only when
    something is really missing — then say exactly what in `human_confirm`.

## spec.json minimum

```json
{"layout_type":"compartments|flow|hierarchy|concept",
 "title":"optional","conclusion":"optional one-line mechanism",
 "entities":[{"id":"egfr","label":"EGFR","category":"receptor",
   "compartment":"membrane","sources":[{"locator":"p2","quote":"EGFR"}]}],
 "relations":[{"id":"r1","source":"egf","target":"egfr","type":"binds",
   "sources":[{"locator":"p2","quote":"EGF binds EGFR"}]}],
 "compartments":[{"id":"membrane","label":"Membrane","style":{"shape":"membrane"}}],
 "required":[{"item":"feedback loop","kind":"feedback"}],
 "attrs":{},"data_encoding":[]}
```

Categories: `gene`/`rna`, `protein`, `protein_complex`, `molecule`, `receptor`,
`ion_channel`, `transporter`, `cell`, `process`, `phenotype`, `compartment`,
`other`. Relation types: `activates`, `inhibits`, `regulates`, `binds`,
`associates`, `phosphorylates`, `ubiquitinates`, `acetylates`, `methylates`,
`sumoylates`, `dephosphorylates`, `modifies`, `translocates`, `transports`,
`secretes`, `converts`, `catalyzes`, `cleaves`, `degrades`, `recruits`,
`produces`, `transcriptionally_regulates`, `translates`, `part_of`,
`precedes`, `stimulates`, `represses`, `interacts`, `polyubiquitinates`,
`hydroxylates`, `contains`. Compartment order: extracellular → membrane →
cytosol → endosome → er → golgi → mitochondria → nucleus → other. Full grammar,
badges, evidence tiers, data-encoding schema and worked examples:
`references/spec_format.md`; Chinese verb table: `references/lexicon_cn.md`.

## Validation the runner performs

| check | code | act |
|---|---|---|
| every entity/relation has a quote | `unsourced`, `quote_not_found` | add a verbatim quote; never paraphrase |
| every number exists in the material | `number_not_in_materials` | fix or drop the number; `derived:true` if computed |
| arrow direction vs its own quote | `direction_corrected`, `direction_not_established`, `direction_unverified` | corrected = already fixed, keep; not established = declared direction stands; no quote = grey dashed "?" |
| membrane receptor placement | `receptor_off_membrane` | put it in the `membrane` compartment |
| legend / colour / data coding | `legend_mismatch` | explain the colour in `data_encoding` |
| task coverage | `coverage_missing` (info) | add the missing entity/relation/format |
| text fits, canvas not overloaded | `text_overflow`, `over_dense` | shorten labels or enlarge the canvas |

## Failure modes

| symptom | action |
|---|---|
| material missing or unreadable | deliver `partial`, name the missing file in `uncertainty` |
| no entities at all | `failed` result.json, no fabricated figure |
| PDF text not indexed | extract to `/app/work/materials_extracted.txt`, pass `--extra-material` |
| draft is PNG/JPG/PDF/draw.io | do **not** pass `--edit-input`; rebuild an editable SVG and say so in `human_confirm` |
| draft is SVG | `--edit-input` + `spec.edits` (`set_label`, `move`, `recolor`, `set_edge`, `remove`); unmatched ops are recorded as `not_found` |
| renderer missing | fallback chain cairosvg→rsvg→inkscape→LibreOffice→matplotlib; SVG is always delivered |
| font missing for CJK | sans-serif fallback, note it in `human_confirm` |
| direction cannot be derived | keep the declared direction, add `uncertainty` |

## Budget and delivery

Read materials ≤15 requests, write spec ≤20, run + inspect ≤8, repairs ≤2
rounds, keep 3–5 for a final visual check. The runner writes a partial
`result.json` in the first second and overwrites it, so an output always exists.

`/app/output`: `diagram.svg` (layered, real `<text>`, `data-*` provenance),
`diagram.png`, `diagram.pdf`, `diagram.drawio`, `editability_proof.json`,
`gain_report.json` + `baseline_naive.png` (same-input control, self-run, not a
benchmark score), `result.json` with `status`, `quality`, `checks`,
`direction_audit`, `legend.rationale`, `coverage`, `anomalies`, `efficiency`,
`gain_compare`, `uncertainty`, `human_confirm`.
