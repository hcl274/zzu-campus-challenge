"""Single, conservative completion policy for all three case kinds.

A warning is not automatically a failed deliverable.  Scientific/evidence
errors and warnings still gate completion.  A small, explicit set of advisory
warnings is retained for review without turning an otherwise valid artifact
set into ``partial``.  Required artifacts and every original output-contract
field are always gating.
"""

from __future__ import annotations

import os

# These are real observations, but do not invalidate an openable SVG/PNG/PDF:
# font/text-layer inspection depends on the renderer; runtime proofs are extra
# evidence; a glyph trace is redundant when data_map/readback already passed;
# an isolated node may be a legitimate standalone entity.
CONSULTATIVE_WARNINGS = frozenset({
    "pdf_font_not_embedded",
    "pdf_no_text_layer",
    "runtime_proof_failed",
    "chart_glyph_trace_missing",
    "isolated_entity",
})


def is_blocking_issue(issue):
    level = issue.get("level")
    if level == "error":
        return True
    if level == "warning":
        return issue.get("code") not in CONSULTATIVE_WARNINGS
    return False


def blocking_issues(issues):
    return [i for i in (issues or []) if is_blocking_issue(i)]


def _artifact_problem(result, out_dir):
    files = result.get("files") or {}
    problems = []
    for kind in ("svg", "png", "pdf"):
        name = files.get(kind)
        path = os.path.join(out_dir, name) if name else None
        if not name or not os.path.isfile(path) or os.path.getsize(path) == 0:
            problems.append(f"{kind} artifact missing or empty")
            continue
        try:
            with open(path, "rb") as fh:
                magic = fh.read(8)
        except OSError as exc:
            problems.append(f"{kind} artifact unreadable: {exc}")
            continue
        if kind == "png" and magic != b"\x89PNG\r\n\x1a\n":
            problems.append("png artifact has invalid magic bytes")
        elif kind == "pdf" and not magic.startswith(b"%PDF-"):
            problems.append("pdf artifact has invalid magic bytes")
        elif kind == "svg":
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    text = fh.read(4096)
                if "<svg" not in text:
                    problems.append("svg artifact has no <svg> root")
            except (OSError, UnicodeError) as exc:
                problems.append(f"svg artifact unreadable: {exc}")
    return problems


def _status_for_contract(original, result, field):
    """Honor a declared status enum without changing the internal state."""
    if not isinstance(original, dict) or not isinstance(original.get("enum"), list):
        return result.get(field)
    enum = [str(x) for x in original["enum"]]
    internal = result.get("internal_status", result.get(field)) if field == "status" else result.get(field)
    if field == "parse":
        internal = (internal or {}).get("status") if isinstance(internal, dict) else internal
        return internal if internal in enum else enum[0] if enum else internal
    preferred = {
        "success": ("success", "complete", "completed", "ok"),
        "complete": ("complete", "completed", "success"),
        "incomplete": ("incomplete", "partial"),
        "partial": ("partial", "incomplete"),
        "blocked": ("blocked", "incomplete", "partial"),
        "failed": ("failed", "error", "incomplete"),
    }.get(internal, ())
    return next((x for x in preferred if x in enum), enum[0] if enum else internal)


def finalize_result(result, output_contract, out_dir):
    """Fill the contract, then derive status from critical checks + artifacts.

    Mutates and returns ``result``.  It is intentionally idempotent: callers may
    add evidence files and invoke it again before the final JSON write.
    """
    # Remove prior gate rows so repeated finalization cannot accumulate them.
    gate_codes = {"output_contract_unfilled", "required_artifact_missing",
                  "contract_parameter_mismatch"}
    issues = [i for i in (result.get("checks", {}).get("issues") or [])
              if i.get("code") not in gate_codes]
    checks = result.setdefault("checks", {})
    checks["issues"] = issues

    filled, unfilled = [], []
    for key, original in (output_contract or {}).items():
        value = None
        if str(key).lower() in ("status", "state") and isinstance(original, dict):
            value = _status_for_contract(original, result, "status")
        elif str(key).lower() in ("case_status", "completion_status", "final_status") and isinstance(original, dict):
            value = _status_for_contract(original, result, "case_status")
        elif str(key).lower() in ("parse", "parse_status") and isinstance(original, dict):
            value = _status_for_contract(original, result, "parse")
        else:
            from runner import _contract_value
            value = _contract_value(key, original, result)
        filled.append((key, value))
        if value is None:
            unfilled.append(key)
    result["output_contract"] = {k: v for k, v in filled}
    result["unfilled_output_contract"] = unfilled
    result["contract_compliance"] = [
        {"key": k, "filled": k not in unfilled, "value": v} for k, v in filled]

    for key in unfilled:
        issues.append({"level": "warning", "code": "output_contract_unfilled",
                       "msg": f"output_contract field {key!r} has no value"})
    artifact_problems = [] if result.get("status") in ("blocked", "failed") else \
        _artifact_problem(result, out_dir)
    for msg in artifact_problems:
        issues.append({"level": "error", "code": "required_artifact_missing", "msg": msg})
    for row in (result.get("contract_check") or {}).get("parameter_checks") or []:
        if row.get("status") in ("mismatch", "attention"):
            issues.append({"level": "warning", "code": "contract_parameter_mismatch",
                           "msg": f"requested export {row.get('parameter')}="
                                  f"{row.get('requested')!r}; actual={row.get('actual')!r}"})

    blocking = blocking_issues(issues)
    internal = result.get("internal_status", result.get("status"))
    if internal not in ("blocked", "failed"):
        result["status"] = "partial" if blocking else "success"
    result["case_status"] = _map_case_status(result)
    result["all_pass"] = result["status"] == "success"
    result["critical_pass"] = not blocking
    result["warnings"] = [
        dict(i, blocking=is_blocking_issue(i))
        for i in issues if i.get("level") in ("warning", "advisory")]

    # Consultative warnings remain visible without becoming missing content.
    existing_notes = {str(x.get("code") or x.get("note") or "") for x in result.get("uncertainty") or []
                      if isinstance(x, dict)}
    uncertainty = list(result.get("uncertainty") or [])
    for issue in issues:
        code = issue.get("code")
        if issue.get("level") == "warning" and code in CONSULTATIVE_WARNINGS and code not in existing_notes:
            uncertainty.append({"code": code, "note": issue.get("msg", "")})
    result["uncertainty"] = uncertainty
    if result["status"] == "success":
        result["limits"] = None
        result["limits_list"] = []
    else:
        visible = [i for i in issues if is_blocking_issue(i)]
        result["limits_list"] = [
            {"level": i.get("level"), "code": i.get("code"),
             "msg": str(i.get("msg"))[:140]} for i in visible[:5]]
        result["limits"] = ("status is %s: " % result["status"]) + "; ".join(
            f"{i.get('code')}: {str(i.get('msg'))[:90]}" for i in visible[:5])
    result["missing_information"] = [
        {"field": i.get("code", ""), "reason": i.get("msg", "")}
        for i in issues if i.get("level") == "error"]
    result["failure_mode_matrix"] = result.get("failure_mode_matrix") or []
    checks["summary"] = {
        "total": len(issues),
        "errors": sum(1 for i in issues if i.get("level") == "error"),
        "warnings": sum(1 for i in issues if i.get("level") == "warning"),
        "advisory": sum(1 for i in issues if i.get("level") == "advisory"),
        "info": sum(1 for i in issues if i.get("level") == "info"),
        "blocking": len(blocking),
    }
    status_contract = next((v for k, v in (output_contract or {}).items()
                            if str(k).lower() in ("status", "state")
                            and isinstance(v, dict) and isinstance(v.get("enum"), list)), None)
    if status_contract is not None:
        result["internal_status"] = result["status"]
        result["status"] = _status_for_contract(status_contract, result, "status")
    return result


def _map_case_status(result):
    status = result.get("status")
    if status == "success":
        return "complete"
    if status == "blocked":
        return "blocked"
    if status == "failed":
        if result.get("kind") in ("chart", "edit"):
            return "failed"
        counts = result.get("counts") or {}
        has_content = bool(counts.get("n_entities") or result.get("entities"))
        return "failed" if has_content else "blocked"
    return "incomplete"
