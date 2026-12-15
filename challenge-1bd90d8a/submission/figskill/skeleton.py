"""Honest early and failure results.

Two guarantees the platform contract asks for:

1. **Save something openable early.**  ``write_skeleton`` mirrors every
   ``output_contract`` field into ``result.json`` before any rendering
   happens, with ``status=incomplete`` and an explicit note that the
   pipeline has not produced artifacts yet.  The real run overwrites it.
2. **Never crash without a result.**  ``write_failure`` turns an exception
   into a contract-mirrored ``result.json`` with ``status=failed``, the
   exception text and the exact limit of what was produced.

Neither function invents data, artifacts or approval: empty fields stay
empty and are named in ``uncertainty``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

ADVISORY_FIELDS = {"exceptions", "warnings", "uncertainty", "missing_information"}


def contract_base(case) -> Dict[str, Any]:
    """Every original output_contract key, values preserved, unknown keys kept."""
    contract = getattr(case, "output_contract", None)
    if isinstance(contract, dict):
        return dict(contract)
    if isinstance(contract, list):
        return {str(k): "" for k in contract}
    return {}


def _fill(base: Dict[str, Any], case, values: Dict[str, Any]) -> Dict[str, Any]:
    for k, v in values.items():
        if k not in base:
            base[k] = v
        elif base[k] in ("", None) and v not in ("", None):
            base[k] = v
    return base


def write_skeleton(case, out_dir, stage: str = "skeleton",
                   extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Write an honest placeholder result.json before the real artifacts exist."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    base = contract_base(case)
    _fill(base, case, {
        "case_id": case.case_id,
        "status": "incomplete",
        "exceptions": "",
        "compliance_checks": "",
        "content_map": "",
        "export_artifact": "",
        "editable_source": "",
        "exports": "",
        "provenance_and_changes": "",
    })
    base.update({
        "schema": "figskill/result/v1",
        "case_id": case.case_id,
        "status": "incomplete",
        "stage": stage,
        "summary": {"chart_type": getattr(case, "chart_type", None),
                    "tables": len(getattr(case, "tables", []) or []),
                    "notes": len(getattr(case, "notes", []) or [])},
        "sources": [{"name": t.name, "path": t.path, "sha256": t.sha256,
                     "role": "data"} for t in (getattr(case, "tables", []) or [])],
        "uncertainty": [
            "result.json written before rendering: no artifact has been produced yet",
        ],
        "environment": {"generator": "figskill", "mode": "skeleton"},
    })
    if extra:
        base.update(extra)
    (out_dir / "result.json").write_text(
        json.dumps(base, ensure_ascii=False, indent=2), encoding="utf-8")
    return base


def write_failure(case_path, out_dir, exc: BaseException) -> Dict[str, Any]:
    """Contract-mirrored result.json for a run that raised.  Never raises."""
    out_dir = Path(out_dir)
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except Exception:
        return {}
    case = None
    try:
        from .io import read_case
        case = read_case(str(case_path))
    except Exception as read_exc:
        payload = {
            "schema": "figskill/result/v1",
            "case_id": "unknown",
            "status": "failed",
            "exceptions": f"case could not be read: {type(read_exc).__name__}: {read_exc}",
            "uncertainty": ["no output_contract could be mirrored because case.json "
                            "is unreadable; nothing was drawn"],
            "environment": {"generator": "figskill", "mode": "failure"},
        }
        try:
            (out_dir / "result.json").write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
        return payload

    base = contract_base(case)
    _fill(base, case, {
        "case_id": case.case_id,
        "status": "failed",
        "exceptions": f"{type(exc).__name__}: {exc}",
        "compliance_checks": "checks.json" if (out_dir / "checks.json").exists() else "",
        "export_artifact": "",
        "editable_source": "",
        "exports": "",
        "provenance_and_changes": "",
        "content_map": "",
    })
    base.update({
        "schema": "figskill/result/v1",
        "case_id": case.case_id,
        "status": "failed",
        "stage": "failed",
        "exceptions": f"{type(exc).__name__}: {exc}",
        "uncertainty": [
            "the pipeline raised before the deliverables were written; "
            "no figure, mapping or audit result is claimed",
            "partial files may exist in the work directory and are not "
            "presented as results",
        ],
        "sources": [{"name": t.name, "path": t.path, "sha256": t.sha256,
                     "role": "data"} for t in (getattr(case, "tables", []) or [])],
        "environment": {"generator": "figskill", "mode": "failure"},
    })
    try:
        (out_dir / "result.json").write_text(
            json.dumps(base, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    return base
