# Worked patterns (task → spec shape)

Distilled from the runs on the three structural cases and the defect log.
Not graded answers — reusable shapes.

## 1. Apparatus with recycle and waste

```json
{"kind": "apparatus",
 "nodes": [
   {"id": "feed", "label": "进料泵", "category": "pump", "qty": 1, "sub": "P-1",
    "ports": [{"id": "feed.out", "side": "right", "kind": "material", "direction": "out"}],
    "sources": [{"locator": "materials/m1.txt §Setup", "quote": "…"}]},
   {"id": "rx", "label": "反应器", "category": "reactor", "sub": "R-1",
    "ports": [{"id": "rx.in", "side": "left", "kind": "material", "direction": "in"},
              {"id": "rx.out", "side": "right", "kind": "material", "direction": "out"},
              {"id": "rx.rec", "side": "bottom", "kind": "material", "direction": "out"}],
    "sources": [{"locator": "materials/m1.txt §Setup", "quote": "…"}]},
   {"id": "waste", "label": "废液", "category": "sink", "role": "waste",
    "sources": [{"locator": "materials/m1.txt §Setup", "quote": "…"}]}],
 "edges": [
   {"id": "c1", "source": "feed", "target": "rx", "from_port": "feed.out", "to_port": "rx.in",
    "type": "material", "label": "50 mL·min⁻¹", "sources": [{"locator": "materials/m1.txt §Setup", "quote": "…"}]},
   {"id": "c2", "source": "rx", "target": "waste", "from_port": "rx.rec", "type": "material",
    "label": "排放", "sources": [{"locator": "materials/m1.txt §Setup", "quote": "…"}]}]}
```

Rules applied: same-kind units get `sub` tags (P-1/R-1); waste has a
dedicated outlet port and `role: waste`; every port direction respected;
labels carry the flow media.

## 2. Technical route with branch, merge and loop exit

```json
{"kind": "route",
 "nodes": [
   {"id": "s1", "label": "数据库检索", "category": "process", "stage": "准备",
    "sources": [{"locator": "materials/m2.txt §Methods", "quote": "…"}]},
   {"id": "s2", "label": "标题/摘要初筛", "category": "process", "stage": "筛选",
    "sources": [{"locator": "materials/m2.txt §Methods", "quote": "…"}]},
   {"id": "d1", "label": "符合纳入标准?", "category": "decision",
    "sources": [{"locator": "materials/m2.txt §Methods", "quote": "…"}]}],
 "edges": [
   {"id": "e1", "source": "s1", "target": "s2", "type": "precedes",
    "sources": [{"locator": "materials/m2.txt §Methods", "quote": "…"}]},
   {"id": "e2", "source": "d1", "target": "s1", "type": "feedback", "label": "排除→回溯",
    "sources": [{"locator": "materials/m2.txt §Methods", "quote": "…"}]}]}
```

Step numbers are auto-assigned 1..n in source order and drawn as badges;
the audit checks the order against the text. A loop edge carries its exit
condition as `label`.

## 3. Biological pathway with compartments

```json
{"kind": "flow",
 "nodes": [
   {"id": "r1", "label": "受体", "category": "receptor", "compartment": "membrane",
    "sources": [{"locator": "materials/m3.txt §Pathway", "quote": "…"}]},
   {"id": "k1", "label": "激酶", "category": "enzyme", "compartment": "cytosol",
    "sources": [{"locator": "materials/m3.txt §Pathway", "quote": "…"}]},
   {"id": "g1", "label": "EGFR", "category": "gene", "italic": true,
    "sources": [{"locator": "materials/m3.txt §Pathway", "quote": "…"}]}],
 "edges": [
   {"id": "b1", "source": "r1", "target": "k1", "type": "activates",
    "sources": [{"locator": "materials/m3.txt §Pathway", "quote": "…"}]}]}
```

Compartments draw as horizontal bands; gene symbols italic; relations use the
verbatim word ("activates" ≠ "binds" — one edge per relation).

## 4. Chart from a real table (no retyped numbers)

```json
{"kind": "chart", "chart": {
  "type": "bar", "table": {"path": "materials/exp.csv"},
  "aggregate": {"group": "group", "value": "yield", "stat": "mean_sd"},
  "x": {"label": "组别", "source": {"locator": "materials/exp.csv", "quote": "group"}},
  "y": {"label": "产率 %", "source": {"locator": "materials/exp.csv", "quote": "yield"}},
  "series": [{"id": "s1", "label": "产率", "column": "__agg_value",
              "error_column": "__agg_error",
              "source": {"locator": "materials/exp.csv", "quote": "<verbatim rows>"}}]}}
```

The engine reads the CSV itself, computes mean±sd per group, and writes
`data_map.json` with the real file rows behind every bar.
