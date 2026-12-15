"""Normalize agent-produced extractions into the diagram model.

The reasoning agent is responsible for *semantic* extraction (identifying
entities and relations from the actual source material).  This module does the
*machine-checkable* part: assigning stable IDs, resolving references, catching
duplicates, and flagging missing evidence or contradictory directed edges so
that nothing unsupported is silently drawn.
"""

import json
import re

from model import new_entity, new_relation, new_compartment, RELATION_TYPES


def parse_json_block(text):
    """Pull a JSON object/array out of agent prose (handles ```json fences)."""
    if isinstance(text, (dict, list)):
        return text
    s = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", s, re.S)
    if m:
        s = m.group(1)
    else:
        # first balanced {...} or [...]
        m = re.search(r"(\{.*\}|\[.*\])", s, re.S)
        if m:
            s = m.group(1)
    try:
        return json.loads(s)
    except Exception:
        # try up to the last closing brace in case of trailing prose
        try:
            return json.loads(s[: s.rfind("}") + 1])
        except Exception:
            return None


def _safe_id(raw, used, prefix):
    if raw and str(raw).strip():
        raw = re.sub(r"[^0-9A-Za-z_-]+", "_", str(raw).strip())
    if not raw:
        raw = prefix
    if raw not in used:
        return raw
    i = 2
    while f"{raw}_{i}" in used:
        i += 1
    return f"{raw}_{i}"


def normalize_entities(raw_entities):
    """Return (entities, issues). Accepts list of dicts or a single dict."""
    if raw_entities is None:
        return [], [{"level": "error", "code": "no_entities", "msg": "no entities supplied"}]
    if isinstance(raw_entities, str):
        return [], [{"level": "error", "code": "entities_not_list",
                     "msg": f"entities must be a list of objects, got string: {raw_entities[:40]!r}"}]
    if not isinstance(raw_entities, (list, tuple, dict)):
        return [], [{"level": "error", "code": "entities_not_list",
                     "msg": f"entities must be a list of objects, got {type(raw_entities).__name__}"}]
    if isinstance(raw_entities, dict):
        # allow {"A": {...}} keyed form
        items = []
        for k, v in raw_entities.items():
            if isinstance(v, dict) and "label" not in v:
                v = dict(v); v["label"] = k
            items.append(v)
        raw_entities = items
    entities, issues, used, seen_ids = [], [], set(), set()
    for i, e in enumerate(raw_entities):
        if isinstance(e, str):
            e = {"label": e}
        if not isinstance(e, dict):
            issues.append({"level": "error", "code": "entity_not_object",
                           "msg": f"entity #{i} not an object"})
            continue
        label = str(e.get("label") or e.get("name") or "").strip()
        if not label:
            issues.append({"level": "error", "code": "entity_no_label",
                           "msg": f"entity #{i} missing label"})
            continue
        raw_id = str(e.get("id") or "").strip() if e.get("id") is not None else ""
        if raw_id and raw_id in seen_ids:
            issues.append({"level": "warning", "code": "duplicate_id",
                           "msg": f"duplicate entity id '{raw_id}' (auto-renamed)"})
        seen_ids.add(raw_id)
        eid = _safe_id(e.get("id"), used, f"e{i+1}")
        used.add(eid)
        ent = new_entity(
            eid, label, e.get("category"),
            attrs=e.get("attrs") or e.get("attributes") or {},
            sources=e.get("sources") or e.get("evidence") or [],
            style=e.get("style") or {},
            uncertainty=e.get("uncertainty") or e.get("note"),
        )
        if e.get("compartment"):
            ent["compartment"] = str(e["compartment"])
        entities.append(ent)
    if not entities:
        issues.append({"level": "error", "code": "no_valid_entities", "msg": "no valid entities"})
    return entities, issues


def _resolve(target, entities):
    """Resolve a relation endpoint to an entity id (by id or exact label)."""
    if target is None:
        return None
    if isinstance(target, dict):
        target = target.get("id") or target.get("label") or target.get("name")
    target = str(target).strip()
    ids = {e["id"] for e in entities}
    if target in ids:
        return target
    for e in entities:
        if e["label"] == target or target in (e.get("id"),):
            return e["id"]
    # fuzzy label match
    for e in entities:
        if e["label"].strip() == target or target.strip() == e["label"].strip():
            return e["id"]
    return None


def normalize_relations(raw_relations, entities):
    """Return (relations, issues)."""
    if raw_relations is None:
        return [], []
    if isinstance(raw_relations, str) or not isinstance(raw_relations, (list, tuple, dict)):
        return [], [{"level": "error", "code": "relations_not_list",
                     "msg": f"relations must be a list of objects, got {type(raw_relations).__name__}"}]
    if isinstance(raw_relations, dict):
        items = []
        for k, v in raw_relations.items():
            if isinstance(v, dict):
                v = dict(v)
                v.setdefault("type", "interacts")
                v.setdefault("source", k)
            items.append(v)
        raw_relations = items
    relations, issues, used = [], [], set()
    entity_ids = {e["id"] for e in entities}
    for i, r in enumerate(raw_relations):
        if not isinstance(r, dict):
            continue
        src = _resolve(r.get("source") or r.get("from"), entities)
        dst = _resolve(r.get("target") or r.get("to"), entities)
        rtype = r.get("type") or r.get("relation") or "regulates"
        if rtype not in RELATION_TYPES:
            issues.append({"level": "warning", "code": "unknown_relation_type",
                           "msg": f"relation #{i} unknown type '{rtype}', using 'regulates'"})
            rtype = "regulates"
        if src is None or dst is None:
            issues.append({"level": "error", "code": "unresolved_endpoint",
                           "msg": f"relation #{i} unresolved endpoint {r.get('source')!r}->{r.get('target')!r}"})
            continue
        rid = _safe_id(r.get("id"), used, f"r{i+1}")
        used.add(rid)
        srcs = r.get("sources") or r.get("evidence") or []
        if not srcs:
            issues.append({"level": "warning", "code": "relation_no_source",
                           "msg": f"relation {rid} ({src}->{dst}) has no source evidence"})
        relations.append(new_relation(
            rid, src, dst, rtype,
            sources=srcs,
            confidence=r.get("confidence"),
            uncertainty=r.get("uncertainty") or r.get("note"),
            style=r.get("style") or {},
        ))
    # isolated entities
    linked = set()
    for r in relations:
        linked.add(r["source"]); linked.add(r["target"])
    for e in entities:
        if e["id"] not in linked:
            issues.append({"level": "warning", "code": "isolated_entity",
                           "msg": f"entity {e['id']} ({e['label']}) is isolated (no relations)"})
    return relations, issues


def normalize_compartments(raw_compartments, entities):
    """Return (compartments, issues). Accepts list or keyed dict."""
    if raw_compartments is None:
        return [], []
    if isinstance(raw_compartments, dict):
        items = [{"id": k, **v} if isinstance(v, dict) else {"id": k, "label": k, "members": v}
                 for k, v in raw_compartments.items()]
        raw_compartments = items
    comps, issues, used = [], [], set()
    ids = {e["id"] for e in entities}
    for i, c in enumerate(raw_compartments):
        if isinstance(c, str):
            c = {"label": c}
        if not isinstance(c, dict):
            continue
        cid = _safe_id(c.get("id") or c.get("name"), used, f"c{i+1}")
        used.add(cid)
        members = c.get("members") or []
        # also collect entities that declared this compartment
        members += [e["id"] for e in entities if e.get("compartment") == cid]
        requested = set(str(m) for m in members)
        members = [m for m in dict.fromkeys(members) if m in ids]
        unknown = requested - set(members)
        if unknown:
            issues.append({"level": "warning", "code": "compartment_unknown_member",
                           "msg": f"compartment {cid} references unknown member(s): {sorted(unknown)}"})
        label = str(c.get("label") or cid).strip()
        if not members:
            issues.append({"level": "warning", "code": "compartment_no_members",
                           "msg": f"compartment {cid} has no members"})
        if not c.get("sources"):
            issues.append({"level": "warning", "code": "missing_source",
                           "msg": f"compartment {cid} has no source evidence"})
        comps.append(new_compartment(cid, label, members, c.get("style"), c.get("sources")))
    # entities declaring a compartment not in the list -> auto-create
    known = {c["id"] for c in comps}
    by_comp = {}
    for e in entities:
        if e.get("compartment") and e["compartment"] not in known:
            by_comp.setdefault(e["compartment"], []).append(e["id"])
    for cid, members in by_comp.items():
        inherited = [s for e in entities if e["id"] in members for s in e.get("sources") or []]
        comps.append(new_compartment(cid, cid, members, sources=inherited))
    return comps, issues


def detect_contradictions(relations):
    """Find same-direction, opposite-sign contradictions.

    Reverse directed edges can be valid feedback and are handled separately by
    ``detect_feedback_pairs``; they must not be deleted merely to pass.
    """
    contradictions = []
    keyed = {}
    for r in relations:
        if r["source"] == r["target"]:
            continue   # self-loops are not sign contradictions
        key = (r["source"], r["target"])
        keyed.setdefault(key, []).append(r)
    for (a, b), rs in keyed.items():
        signs = {r["type"] for r in rs}
        if "activates" in signs and "inhibits" in signs:
            contradictions.append({"pair": (a, b), "kind": "opposite_sign",
                                   "msg": f"{a}->{b} marked both activates and inhibits"})
    # Reverse directed edges may be valid feedback; see detect_feedback_pairs.
    return contradictions


def detect_feedback_pairs(relations):
    """Return reverse-edge pairs for advisory review (never a hard gate)."""
    directed = {"causes", "precedes", "activates", "inhibits", "follows"}
    pairs, seen = [], set()
    for r in relations:
        if r["type"] not in directed or r["source"] == r["target"]:
            continue
        for other in relations:
            if (other["source"] == r["target"] and other["target"] == r["source"]
                    and other["type"] in directed):
                key = tuple(sorted((r["id"], other["id"])))
                if key not in seen:
                    seen.add(key)
                    pairs.append({"pair": (r["source"], r["target"]),
                                  "relations": list(key),
                                  "kind": "feedback_or_cycle_requires_source_review"})
    return pairs
