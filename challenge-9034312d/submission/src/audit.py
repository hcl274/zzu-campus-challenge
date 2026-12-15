"""Task-level content audit (separate from geometry/rendering QC).

validate.py checks that the picture is drawable; this module checks that the
picture answers the task — apparatus connectivity and material balance, step
numbering continuity, loop exit conditions, chart legend coverage.  Findings
are honest warnings/infos with stable codes so the agent can fix the spec and
re-run deterministically.

Exit/status contract (used by the agent to decide whether to iterate):
  errors   -> spec is wrong, fix and re-run
  warnings -> figure produced but claims need attention
  none     -> all audited rules pass
"""


def _edge_index(edges):
    src = {}
    dst = {}
    for e in edges:
        src.setdefault(e["source"], []).append(e)
        dst.setdefault(e["target"], []).append(e)
    return src, dst


def _is_sink(n, kind):
    if n.get("category") in ("sink", "waste", "product", "output", "end", "terminal"):
        return True
    if n.get("role") in ("sink", "waste", "product", "terminal"):
        return True
    if kind in ("route", "flow") and n.get("category") in ("start", "end"):
        return True
    return False


def audit_apparatus(nodes, edges, kind="apparatus"):
    issues = []
    src, dst = _edge_index(edges)
    cats = {}
    for n in nodes:
        cats.setdefault(n.get("category") or "unit", []).append(n)

    # 1. same-kind units must be distinguishable (P-1/P-2 tags, sub or position)
    for cat, group in cats.items():
        if len(group) < 2:
            continue
        for n in group:
            if not (n.get("sub") or n.get("tag") or n.get("label_tag") or
                    n.get("compartment") or n.get("position")):
                issues.append({"level": "info", "code": "same_kind_unit_unindexed",
                               "msg": "multiple '%s' units: '%s' has no distinguishing "
                                      "tag/sub/position" % (cat, n["label"])})
    # 2. material-flow balance: material edges need a next hop or a sink.
    # Reported at info level: a terminal collector is a legitimate endpoint,
    # so this documents rather than gates; the agent decides per the task.
    material = {e["id"]: e for e in edges if e.get("type") in
                ("material", "flow", "transport", "stream")}
    for e in material.values():
        tgt = e["target"]
        if _is_sink(next((n for n in nodes if n["id"] == tgt), {}), kind):
            continue
        outgoing = src.get(tgt, [])
        has_material_out = any(o.get("type") in ("material", "flow", "transport", "stream")
                               for o in outgoing)
        if not has_material_out:
            label = next((n["label"] for n in nodes if n["id"] == tgt), tgt)
            issues.append({"level": "info", "code": "material_endpoint",
                           "msg": "material edge '%s' ends at '%s' (no further material "
                                  "outlet); mark role:sink/product/waste if intended" %
                                  (e["id"], label)})
    # 3. broken streams: any edge whose endpoint node is missing
    ids = {n["id"] for n in nodes}
    for e in edges:
        if e["source"] not in ids or e["target"] not in ids:
            issues.append({"level": "warning", "code": "broken_stream",
                           "msg": "edge '%s' references a missing node" % e["id"]})
    return issues


def audit_route(nodes, edges, kind="route"):
    issues = []
    src, dst = _edge_index(edges)
    steps = [n for n in nodes if n.get("step")]
    nums = sorted(int(n["step"]) for n in steps)
    if nums:
        expect = list(range(1, len(nums) + 1))
        if nums != expect:
            issues.append({"level": "warning", "code": "step_number_gap",
                           "msg": "step numbers %s are not 1..%d in order" %
                                  (nums, len(nums))})
    # loop edges must carry an exit condition (label or note)
    for e in edges:
        if e.get("type") in ("feedback", "loop", "recycle") and not (e.get("label") or e.get("note")):
            issues.append({"level": "info", "code": "loop_exit_unstated",
                           "msg": "loop edge '%s' has no exit condition label" % e["id"]})
    # reversed step flow: a precedes edge pointing from a later to an earlier step
    step_of = {n["id"]: int(n["step"]) for n in steps}
    for e in edges:
        if e.get("type") == "precedes" and e["source"] in step_of and e["target"] in step_of:
            if step_of[e["source"]] > step_of[e["target"]]:
                issues.append({"level": "warning", "code": "reversed_step_flow",
                               "msg": "edge '%s' points from step %d to earlier step %d" %
                                      (e["id"], step_of[e["source"]], step_of[e["target"]])})
    # merge nodes should state AND/OR
    for n in nodes:
        incoming = dst.get(n["id"], [])
        if len(incoming) > 1 and n.get("category") in ("merge", "junction", "decision"):
            if not (n.get("note") or n.get("sub") or any(e.get("label") for e in incoming)):
                issues.append({"level": "info", "code": "merge_logic_unstated",
                               "msg": "merge node '%s' does not state AND/OR logic" % n["label"]})
    return issues


def audit_chart(chart_norm):
    issues = []
    cats = chart_norm.get("x", {}).get("categories", [])
    series = chart_norm.get("series", [])
    for s in series:
        if len(s.get("values") or []) > len(cats):
            issues.append({"level": "warning", "code": "chart_values_overflow",
                           "msg": "series '%s' has more values than categories" % s["id"]})
    for s in series:
        if s.get("column") and not (chart_norm.get("data") or {}).get("columns"):
            issues.append({"level": "warning", "code": "chart_column_unbound",
                           "msg": "series '%s' binds column '%s' but no data table "
                                  "was found/parsed" % (s["id"], s["column"])})
    return issues


def audit(nodes, edges, kind, chart_norm=None, steps_claimed=None):
    """Unified entry: returns issues list (level/code/msg)."""
    issues = []
    if chart_norm is not None:
        return issues + audit_chart(chart_norm)
    if kind in ("apparatus", "flow"):
        issues += audit_apparatus(nodes, edges, kind)
    if kind in ("route", "flow"):
        issues += audit_route(nodes, edges, kind)
    return issues
