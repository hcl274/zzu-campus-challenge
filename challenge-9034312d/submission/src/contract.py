"""Output-contract handling and status gating.

The platform's ``case.json`` carries an ``output_contract`` that may be a dict,
a list of field names, a list of ``{name, description}`` objects, a JSON-schema
object, or ``{"fields": [...]}``.  ``result.json`` must mirror **every original
field name**.  This module normalises all of those shapes, maps internal status
values onto a declared status vocabulary, mirrors contract keys at the top
level of the result, and reports coverage.

Status model (deliberately conservative but not warning-driven):
  failed   - nothing drawable was extracted, or the editable source is unusable
  partial  - a required contract field is missing, a required export is
             missing/invalid, or a *content-critical* check failed
  success  - every contract field filled, editable SVG valid, at least one
             real export valid, no error and no content-critical warning
Advisory layout warnings (overlap, text overflow, isolated node, ...) never
downgrade the status; they are reported in ``warnings`` for the agent to fix.
"""

import re

# Checks that mean the figure's *content* cannot be trusted as drawn.
CRITICAL_WARNING_CODES = {
    "missing_source",          # entity/connection not traceable to the input
    "port_direction",          # arrow leaves an inlet / enters an outlet
    "broken_stream",           # edge references a non-existent node
    "step_number_gap",         # step numbers not 1..n
    "reversed_step_flow",      # precedes edge points backwards
    "source_not_verified",     # quote is not verbatim at the locator
    "source_file_missing",     # referenced material is absent
    "numeric_not_in_quote",    # chart value not present in its source quote
    "chart_length_mismatch", "chart_error_length_mismatch",
    "chart_values_overflow", "chart_column_unbound", "chart_y_out_of_range",
    "chart_missing_layers", "missing_layer", "no_provenance_attrs",
}

# Status words used by the platform / other harnesses, grouped by meaning.
_STATUS_FAMILIES = {
    "success": ("success", "complete", "completed", "done", "ok", "pass", "succeeded"),
    "partial": ("partial", "incomplete", "in_progress", "partial_success"),
    "failed": ("failed", "fail", "error", "blocked", "failure"),
}


def normalize_contract(raw):
    """Return ``{field_name: description}`` for every supported contract shape.

    A list of strings (the shape used by this challenge's official cases:
    ``["case_id","status","editable_source","export_artifact","content_map",
    "compliance_checks","exceptions"]``) is the case that used to be lost.
    """
    if raw is None:
        return {}
    if isinstance(raw, dict):
        if isinstance(raw.get("fields"), (list, tuple)):
            return normalize_contract(list(raw["fields"]))
        if isinstance(raw.get("properties"), dict):
            out = {}
            for k, v in raw["properties"].items():
                if isinstance(v, dict):
                    out[str(k)] = v.get("description") or v.get("type") or ""
                else:
                    out[str(k)] = ""
            return out
        if "required" in raw and isinstance(raw["required"], list) and not raw.get("type"):
            return normalize_contract(list(raw["required"]))
        return {str(k): ("" if not isinstance(v, str) else v)
                for k, v in raw.items() if not str(k).startswith("$")}
    if isinstance(raw, (list, tuple)):
        out = {}
        for i, item in enumerate(raw):
            if isinstance(item, dict):
                name = item.get("name") or item.get("field") or item.get("key") or f"field_{i}"
                out[str(name)] = item.get("description") or item.get("type") or ""
            elif isinstance(item, str) and item.strip():
                out[item.strip()] = ""
        return out
    return {}


def declared_status_values(raw):
    """Return the status enum when the contract declares one, else ``None``."""
    if not raw:
        return None
    candidates = []

    def walk(node):
        if isinstance(node, dict):
            if node.get("enum") and isinstance(node["enum"], list):
                candidates.append([str(x) for x in node["enum"]])
            for v in node.values():
                walk(v)
        elif isinstance(node, (list, tuple)):
            for v in node:
                walk(v)

    walk(raw)
    for values in candidates:
        low = [v.lower() for v in values]
        if any(v in low for v in _STATUS_FAMILIES["success"] + _STATUS_FAMILIES["partial"]
               + _STATUS_FAMILIES["failed"]):
            return values
    return None


def map_status(internal, allowed=None):
    """Map an internal status onto the contract's declared vocabulary."""
    if not allowed:
        return internal
    low = {str(v).lower(): v for v in allowed}
    if str(internal).lower() in low:
        return low[str(internal).lower()]
    for family, words in _STATUS_FAMILIES.items():
        if family == internal:
            for w in words:
                if w in low:
                    return low[w]
    return internal


def mirror_contract(result, filled):
    """Write every contract field at the top level of ``result`` (alias).

    The platform's contract lists root field names; a reviewer or validator
    reads ``result["editable_source"]`` directly, not a nested echo.  Existing
    top-level keys are never overwritten.
    """
    added = []
    for key, value in (filled or {}).items():
        if value is None:
            continue
        if key in result and result[key] not in (None, "", {}, []):
            continue
        result[key] = value
        added.append(key)
    return added


def contract_coverage(result, contract, filled):
    fields = list(contract.keys())
    missing = [k for k in fields if filled.get(k) is None]
    return {"fields": fields,
            "filled": [k for k in fields if filled.get(k) is not None],
            "missing": missing,
            "all_present": not missing,
            "mirrored_at_root": [k for k in fields if k in result]}


def status_for(issues, *, has_content, exports, coverage, allowed=None):
    """Compute the honest status from evidence, not from warning count.

    Returns ``(status, reason, blockers, warnings)``.
    """
    errors = [i for i in issues if i.get("level") == "error"]
    critical = [i for i in issues if i.get("level") == "warning"
                and i.get("code") in CRITICAL_WARNING_CODES]
    advisory = [i for i in issues if i.get("level") == "warning"
                and i.get("code") not in CRITICAL_WARNING_CODES]
    blockers = []
    if not has_content:
        blockers.append("nodrawable_content")
    for i in errors:
        blockers.append(i.get("code") or "error")
    for i in critical:
        blockers.append(i.get("code") or "warning")
    if exports:
        if not (exports.get("svg") or {}).get("valid"):
            blockers.append("editable_source_invalid")
        if not any((exports.get(k) or {}).get("valid") for k in ("png", "pdf")):
            blockers.append("no_valid_export")
    if coverage and coverage.get("missing"):
        blockers.append("contract_field_missing:" + ",".join(coverage["missing"]))
    # de-duplicate, keep order
    seen, uniq = set(), []
    for b in blockers:
        if b not in seen:
            seen.add(b); uniq.append(b)
    blockers = uniq
    if not has_content:
        status, reason = "failed", "no drawable content could be extracted"
    elif blockers:
        status = "partial"
        reason = ("blocked by: " + "; ".join(blockers[:6]) +
                  ("" if len(blockers) <= 6 else f"; +{len(blockers) - 6} more"))
    else:
        status, reason = "success", ("all contract fields filled; editable source and "
                                     "export verified; no error or content-critical check")
    return map_status(status, allowed), reason, blockers, advisory
