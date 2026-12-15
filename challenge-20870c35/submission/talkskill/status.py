"""Status model: the state is derived from the contract, not from warning count.

Rules (rubric: "只有契约字段齐全 + 关键校验通过 + 必需交付物存在且可打开才写完成态"):

- ``failed``  : any error-level check (fixed page budget, still over budget,
  template missing, deck build/write failure) or no openable PPTX.
- ``partial`` : at least one *gap* — a real delivery gap (missing required
  section, no Q&A, incomplete notes/placeholders, failed render verification,
  a partially invalid plan, an autopilot seed that was never rewritten, or an
  output_contract field that stayed null).
- ``success`` : no error and no gap. Advisory warnings never downgrade the
  status; they are listed separately in ``result.advisories``.

This fixes the earlier ``partial if warnings`` rule, which turned every
successful run into ``partial`` because of advisory quality hints.
"""
from __future__ import annotations

# Warnings that represent a genuine delivery gap (not a polish suggestion).
GAP_WARNING_CODES = {
    "missing_section",
    "qa_missing",
    "deck_notes_incomplete",
    "deck_placeholder_residue",
    "pdf_claims_missing",
    "pdf_cjk_glyphs_missing",
    "quote_not_verbatim_pdf",
    "plan_invalid_autopilot_fallback",
    "plan_partially_invalid",
    "render_unavailable",
    "material_missing",
}

_STATUS_SYNONYMS = {
    "success": ("success", "succeeded", "completed", "complete", "done", "ok"),
    "partial": ("partial", "partially_completed", "incomplete", "partial_success"),
    "failed": ("failed", "failure", "error", "errored", "incomplete_failure"),
}


def classify(issues, autopilot_used=False, unfilled_contract=()):
    """Split issues into errors / gaps / advisories / infos.

    ``unfilled_contract`` are output_contract keys that stayed null; each one is
    a contract gap. An autopilot seed is a gap too: the seed passes the gates
    but is a draft, not a finished talk.
    """
    errors, gaps, advisories, infos = [], [], [], []
    for i in issues or []:
        level = i.get("level")
        code = i.get("code", "")
        if level == "error":
            errors.append(i)
        elif level == "warning":
            (gaps if code in GAP_WARNING_CODES else advisories).append(i)
        else:
            infos.append(i)
    if autopilot_used:
        gaps.append({
            "level": "gap",
            "code": "autopilot_seed_not_rewritten",
            "message": "the deterministic autopilot seed was used; it is a draft, "
                       "not a finished talk — rewrite titles/claims/notes/audience/QA and re-run",
        })
    for key in unfilled_contract or ():
        gaps.append({
            "level": "gap",
            "code": "contract_field_missing",
            "field": str(key),
            "message": f"output_contract field '{key}' stayed null — the contract is not complete",
        })
    return {"errors": errors, "gaps": gaps, "advisories": advisories, "infos": infos}


def derive_status(errors, gaps, deck_ok=True):
    if errors or not deck_ok:
        return "failed"
    if gaps:
        return "partial"
    return "success"


def status_reason(status, cls, deck_ok=True, contract_filled=(0, 0)):
    filled, total = contract_filled
    bits = [
        f"errors={len(cls['errors'])}",
        f"gaps={len(cls['gaps'])}",
        f"advisories={len(cls['advisories'])}",
        f"contract={filled}/{total} filled",
        "deck=ok" if deck_ok else "deck=missing",
    ]
    if status == "failed":
        head = "failed: a blocking error or no openable deck"
    elif status == "partial":
        head = "partial: a delivery gap remains (see gaps)"
    else:
        head = "success: contract complete, key checks passed, deliverables open"
    return head + " (" + ", ".join(bits) + ")"


def _allowed_statuses(contract):
    """Extract a status enum from output_contract, if the case declares one."""
    if not isinstance(contract, dict):
        return []
    spec = contract.get("status")
    if isinstance(spec, dict):
        spec = spec.get("enum") or spec.get("values") or spec.get("options")
    if isinstance(spec, str):
        spec = [p for p in spec.replace("|", ",").split(",")]
    if isinstance(spec, (list, tuple)):
        return [str(x).strip() for x in spec if str(x).strip()]
    return []


def map_status(status, contract):
    """Map the internal status onto the case's declared enum when present."""
    allowed = _allowed_statuses(contract)
    if not allowed:
        return status
    low = [a.lower() for a in allowed]
    for cand in _STATUS_SYNONYMS.get(status, (status,)):
        if cand in low:
            return allowed[low.index(cand)]
    return allowed[0]
