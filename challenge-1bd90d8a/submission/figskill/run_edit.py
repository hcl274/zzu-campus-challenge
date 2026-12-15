"""Edit-mode orchestration: given an existing SVG figure and a task that asks
for a label/style change, apply the minimal source-preserving edit, render
previews, and deliver the same contract-mirrored result.json as the chart
pipeline.

Kept separate from the chart pipeline: editing someone else's figure must
never invent numbers, so this path only performs text/color/font-size edits
that exactly match existing elements, and proves every non-target element
stayed byte-identical.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import __version__
from .io import read_case
from .edit import parse_edit_spec, run_edit_pipeline

_EDIT_TASK_RE = re.compile(
    r"编辑|修改|替换|改为|改成|改名|改颜色|换颜色|调整样式|重新标注|"
    r"rename|replace|change\b|edit|relabel|recolor",
    re.IGNORECASE,
)


def task_asks_for_edit(task: str) -> bool:
    return bool(_EDIT_TASK_RE.search(task or ""))


def _find_svg_material(case, base_dir: Path) -> Optional[Path]:
    """First .svg material file of the case, or None."""
    mats = case.raw.get("materials") or []
    if isinstance(mats, dict):
        mats = [mats]
    for mat in mats:
        name = mat if isinstance(mat, str) else (mat.get("name") or mat.get("filename")
                                                 or mat.get("path"))
        if not name:
            continue
        p = Path(name)
        if not p.is_absolute():
            p = base_dir / p
        if p.suffix.lower() == ".svg" and p.exists():
            return p
    return None


def should_edit_mode(case, base_dir: Path) -> bool:
    """Enter edit mode only on positive evidence: an explicit edit hint, or
    edit verbs plus an SVG material and no usable tabular material."""
    if str(case.chart_type or "").lower() in ("edit", "svg_edit", "figure_edit"):
        return True
    if not task_asks_for_edit(case.task):
        return False
    if _find_svg_material(case, base_dir) is None:
        return False
    has_numeric = any(
        "numeric" in (getattr(t, "column_kind", {}) or {}).values() for t in case.tables
    )
    return not has_numeric


def run_edit_case(case_path: str, work_dir: str, out_dir: str) -> dict:
    case_path = Path(case_path)
    base_dir = case_path.parent
    work, out = Path(work_dir), Path(out_dir)
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)

    case = read_case(str(case_path))
    try:
        from .skeleton import write_skeleton
        write_skeleton(case, out, stage="running")
    except Exception:
        pass
    svg_path = _find_svg_material(case, base_dir)

    if svg_path is None:
        result = {
            "case_id": case.case_id, "status": "failed",
            "exceptions": "edit mode requested but no SVG material found; "
                          "nothing to edit (figures are never invented)",
        }
        _mirror_and_write(case, result, out)
        return result

    svg_text = svg_path.read_text(encoding="utf-8", errors="replace")
    spec = case.raw.get("edit_spec")
    if isinstance(spec, str):
        try:
            spec = json.loads(spec)
        except Exception:
            spec = None
    if not isinstance(spec, dict):
        spec = parse_edit_spec(case.task, svg_text)

    record = run_edit_pipeline(str(svg_path), spec or {}, out)
    if record.get("error"):
        result = {
            "case_id": case.case_id, "status": "failed",
            "exceptions": record.get("error"),
        }
        _mirror_and_write(case, result, out)
        return result

    edits = record.get("edits_applied") or []
    applied = [e for e in edits if e.get("status") == "applied"]
    touched_ok = bool(record.get("untouched_verified"))
    geom_ok = bool(record.get("geometry_invariant"))
    # required deliverables for an edit: the edited SVG plus real rendered
    # previews; a missing preview is a gap, not an advisory warning
    previews = [f for f in ("edited.pdf", "edited.png") if (out / f).exists()]
    reasons = []
    if not applied:
        reasons.append("no requested edit matched an existing element; figure left untouched")
    if not touched_ok:
        reasons.append("non-target elements changed outside the edit targets")
    if not geom_ok:
        reasons.append("edit targets moved geometrically")
    if len(previews) < 2:
        reasons.append("rendered preview(s) missing: "
                       + ", ".join(f for f in ("edited.pdf", "edited.png")
                                   if f not in previews)
                       + f" (renderer: {record.get('renderer_used') or 'none'})")
    status = "complete" if not reasons else "partial"
    checks = [
        {"check": "edit_targets_applied", "result": "pass" if applied else "fail",
         "note": f"{len(applied)}/{len(edits)} edits applied "
                 + ("" if applied else "— no target matched, figure left untouched"),
         "class": "labels", "severity": "hard", "evidence": applied},
        {"check": "untouched_elements_verified", "result": "pass" if touched_ok else "fail",
         "note": f"{record.get('untouched_count')} non-target elements byte-identical"
                 f" | preserved_fraction={record.get('preserved_fraction')}"
                 if touched_ok else "byte drift outside the edit targets detected",
         "class": "editable", "severity": "hard",
         "evidence": {"untouched_count": record.get("untouched_count"),
                      "preserved_fraction": record.get("preserved_fraction")}},
        {"check": "edit_geometry_invariant", "result": "pass" if geom_ok else "fail",
         "note": "changed elements keep coordinates/paths byte-identical"
                 + ("" if geom_ok else f" — {len(record.get('unauthorized_changes') or [])} drift(s)"),
         "class": "editable", "severity": "hard",
         "evidence": {"unauthorized_changes": record.get("unauthorized_changes")}},
        {"check": "edit_preview_rendered", "result": "pass" if record.get("renderer_used") not in (None, "none") else "warn",
         "note": f"renderer: {record.get('renderer_used') or 'none (no SVG renderer available)'}",
         "class": "export", "severity": "soft", "evidence": None},
    ]
    checks_path = out / "checks.json"
    checks_path.write_text(json.dumps({
        "counts": {"pass": sum(1 for c in checks if c["result"] == "pass"),
                   "fail": sum(1 for c in checks if c["result"] == "fail"),
                   "warn": sum(1 for c in checks if c["result"] == "warn"),
                   "unverified": 0},
        "checks": checks,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    exports = []
    for f in ("edited.pdf", "edited.png"):
        if (out / f).exists():
            exports.append(f)
    editable_source = "edited.svg" if (out / "edited.svg").exists() else ""

    result = {
        "case_id": case.case_id,
        "status": status,
        "status_reason": reasons,
        "deliverables": {
            "editable_source": editable_source or None,
            "previews": previews,
            "edit_record": "edit_record.json" if (out / "edit_record.json").exists() else None,
        },
        "editable_source": editable_source,
        "exports": exports,
        "provenance_and_changes": "edit_record.json (before/after sha256, "
                                  "applied edits, untouched-element proof)",
        "edit_record": {k: v for k, v in record.items() if k != "edits_applied"},
        "edits_applied": applied,
        "summary": {
            "mode": "svg_source_preserving_edit",
            "input": str(svg_path),
            "edits": len(edits),
            "applied": len(applied),
            "untouched_verified": touched_ok,
        },
    }
    _mirror_and_write(case, result, out)
    return result


def _mirror_and_write(case, payload: Dict[str, Any], out: Path) -> None:
    """Mirror the platform output_contract fields and write result.json."""
    contract = case.output_contract
    base: Dict[str, Any] = {}
    if isinstance(contract, dict):
        base = dict(contract)
    elif isinstance(contract, list):
        base = {k: "" for k in contract}
    fill = {
        "case_id": case.case_id,
        "status": payload.get("status"),
        "compliance_checks": "checks.json" if (out / "checks.json").exists() else "",
        "content_map": "edit_record.json" if (out / "edit_record.json").exists() else "",
        "exceptions": payload.get("exceptions", ""),
        "export_artifact": (payload.get("exports") or [""])[0] if payload.get("exports") else "",
    }
    for k, v in fill.items():
        if k in base and (base[k] == "" or base[k] is None):
            base[k] = v
        elif k not in base:
            base[k] = v
    if "editable_source" in base and payload.get("editable_source"):
        base["editable_source"] = payload["editable_source"]
    if "exports" in base and payload.get("exports"):
        base["exports"] = ", ".join(payload["exports"])
    if "provenance_and_changes" in base and payload.get("provenance_and_changes"):
        base["provenance_and_changes"] = payload["provenance_and_changes"]
    base.update({
        "schema": "figskill/edit-result/v1",
        "case_id": case.case_id,
        "status": payload.get("status"),
        "summary": payload.get("summary"),
        "edit_record": payload.get("edit_record"),
        "edits_applied": payload.get("edits_applied"),
        "status_reason": payload.get("status_reason", []),
        "deliverables": payload.get("deliverables"),
        "environment": {"generator": f"figskill {__version__}", "mode": "edit"},
    })
    (out / "result.json").write_text(
        json.dumps(base, ensure_ascii=False, indent=2), encoding="utf-8")


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="figskill source-preserving SVG edit-mode")
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--version", action="store_true")
    args = ap.parse_args(argv)
    if args.version:
        print(f"figskill {__version__}")
        return 0
    p = Path(args.input)
    if p.is_dir():
        p = p / "case.json"
    try:
        result = run_edit_case(str(p), args.work, args.out)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result.get("status") in ("complete", "partial") else 1
    except Exception as exc:
        import traceback
        traceback.print_exc()
        print(f"ERROR: {exc}")
        try:
            from .skeleton import write_failure
            write_failure(str(p), Path(args.out), exc)
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    raise SystemExit(main())