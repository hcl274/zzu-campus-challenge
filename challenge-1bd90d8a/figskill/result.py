"""Structured result assembly.

Writes ``result.json`` that mirrors every ``output_contract`` key (the platform
requires this) plus a canonical structured block, and the human/machine-readable
sidecars: ``mapping.csv``, ``mapping.json``, ``checks.json``, ``caption.txt``
and ``report.md``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from . import __version__


def _mirror_contract(case, artifacts: dict, checks: List[dict],
                     mapping_path: str, status: str, warnings: List[str]) -> dict:
    """Build the contract-mirrored part of result.json."""
    contract = case.output_contract
    base: Dict[str, Any] = {}
    if isinstance(contract, dict):
        base = dict(contract)
    elif isinstance(contract, list):
        base = {k: "" for k in contract}

    # actual values to fill in (empty strings only)
    fill = {
        "case_id": case.case_id,
        "status": status,
        "compliance_checks": "checks.json",
        "content_map": mapping_path,
        "exceptions": warnings if warnings else "",
        "export_artifact": artifacts.get("primary", ""),
    }
    for k, v in fill.items():
        if k in base and (base[k] == "" or base[k] is None):
            base[k] = v
        elif k not in base:
            base[k] = v

    # descriptive fields -> actual artifact descriptions
    if "editable_source" in base:
        base["editable_source"] = artifacts.get("editable_source", base["editable_source"])
    if "exports" in base:
        base["exports"] = artifacts.get("exports", base["exports"])
    if "provenance_and_changes" in base:
        base["provenance_and_changes"] = artifacts.get("provenance_and_changes", base["provenance_and_changes"])
    return base


def _mapping_rows(registry: List[dict], case=None) -> List[dict]:
    def _col_letter(idx: int) -> str:
        s = ""
        idx = int(idx) + 1
        while idx:
            idx, r = divmod(idx - 1, 26)
            s = chr(65 + r) + s
        return s

    table_by_name = {}
    if case is not None:
        for t in case.tables:
            table_by_name[t.name] = t

    rows = []
    for m in registry:
        src = m.get("source") or {}
        if isinstance(src, str):
            src = {"file": src}
        fname = src.get("file")
        tbl = table_by_name.get(fname)
        col_idx = None
        if tbl is not None and src.get("column") in tbl.header:
            col_idx = tbl.header.index(src.get("column"))
        rows.append({
            "mark_id": m.get("id"),
            "role": m.get("role"),
            "series": m.get("series"),
            "category": m.get("category"),
            "value": m.get("value"),
            "error": m.get("error"),
            "error_lo": m.get("error_lo"),
            "error_type": m.get("error_type"),
            "source_file": fname,
            "source_sha256": (tbl.sha256 if tbl is not None else None),
            "source_sheet": (tbl.sheet if tbl is not None else None),
            "source_row": src.get("row"),
            "source_column": src.get("column"),
            "source_column_letter": _col_letter(col_idx) if col_idx is not None else None,
            "source_quote": src.get("quote") or (m.get("p_text") or ""),
        })
    return rows


def _caption(spec: dict, render_out: dict, checks: List[dict]) -> str:
    n_pass = sum(1 for c in checks if c["result"] == "pass")
    n_fail = sum(1 for c in checks if c["result"] == "fail")
    n_warn = sum(1 for c in checks if c["result"] == "warn")
    parts = []
    for i, s in enumerate(spec.get("series") or []):
        err = s.get("error_type")
        err_txt = f"; error bars show {err}" if err else ""
        n = len([v for v in (s.get("values") or []) if v is not None])
        parts.append(f"{s.get('name')} (n={n}{err_txt})")
    unit = (spec.get("y") or {}).get("unit")
    ylabel = (spec.get("y") or {}).get("label") or "value"
    unit_txt = f" in {unit}" if unit else ""
    caption = (
        f"{spec.get('chart_type','chart')} of {ylabel}{unit_txt}. "
        + "; ".join(parts)
        + f". Verification: {n_pass} pass, {n_warn} warn, {n_fail} fail."
    )
    return caption


def build_result(case, spec: dict, render_out: dict, checks: List[dict],
                 out_dir: Path, style: dict, warnings: List[str],
                 change_log: Optional[List[str]] = None) -> dict:
    out_dir = Path(out_dir)
    registry = render_out.get("marks") or []
    outputs = render_out.get("outputs") or {}

    n_pass = sum(1 for c in checks if c["result"] == "pass")
    n_fail = sum(1 for c in checks if c["result"] == "fail")
    n_warn = sum(1 for c in checks if c["result"] == "warn")
    n_unv = sum(1 for c in checks if c["result"] == "unverified")
    # hard gate: only failures of "hard" severity degrade the overall status;
    # a soft failure (layout/order heuristics) leaves the figure usable.
    hard_fail = sum(1 for c in checks
                    if c["result"] == "fail" and c.get("severity") == "hard")
    status = "complete" if hard_fail == 0 else "incomplete"

    # six checkpoint classes from the rubric, aggregated for compliance_checks
    class_summary = []
    from collections import OrderedDict
    from .verify import CLASS_ORDER, CLASS_LABELS
    by_class: Dict[str, Dict[str, Any]] = OrderedDict()
    for cls in CLASS_ORDER:
        by_class[cls] = {"class": cls, "label": CLASS_LABELS[cls],
                         "pass": 0, "fail": 0, "warn": 0, "unverified": 0, "items": []}
    for c in checks:
        d = by_class.get(c.get("class"), by_class["encoding"])
        d[c["result"]] += 1
        d["items"].append(c["check"])
    class_summary = [
        {"class": k, "label": v["label"], "pass": v["pass"], "fail": v["fail"],
         "warn": v["warn"], "unverified": v["unverified"], "items": v["items"]}
        for k, v in by_class.items()
    ]

    mapping_rows = _mapping_rows(registry, case)

    # write mapping.csv
    mapping_csv = out_dir / "mapping.csv"
    import csv
    with open(mapping_csv, "w", newline="", encoding="utf-8") as f:
        if mapping_rows:
            w = csv.DictWriter(f, fieldnames=list(mapping_rows[0].keys()))
            w.writeheader()
            w.writerows(mapping_rows)

    # write mapping.json
    mapping_json = out_dir / "mapping.json"
    mapping_json.write_text(json.dumps(mapping_rows, ensure_ascii=False, indent=2), encoding="utf-8")

    # write checks.json
    checks_path = out_dir / "checks.json"
    checks_path.write_text(json.dumps({
        "all_pass": n_fail == 0,
        "counts": {"pass": n_pass, "fail": n_fail, "warn": n_warn, "unverified": n_unv},
        "checks": checks,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    # caption (with honest statistics: computed from raw replicates only)
    caption = _caption(spec, render_out, checks)
    statistics = None
    try:
        from .io import raw_replicate_groups
        from .stats import caption_stats_sentence
        groups, _gcol, _vcol = raw_replicate_groups(case)
        if groups:
            control = next((g for g in groups
                            if g.lower() in ("control", "ctrl", "对照", "对照组", "wt", "wildtype")),
                           sorted(groups)[0])
            statistics = dict(caption_stats_sentence(groups, control=control))
            statistics["control"] = control
            statistics["group_ns"] = {g: len(v) for g, v in groups.items()}
            caption += "\nStatistics: " + statistics["caption"]
        else:
            caption += ("\nStatistics: source is summary format (mean ± error); "
                        "significance statements are quoted from the source text, "
                        "no statistical test is invented from aggregates.")
    except Exception:
        pass
    (out_dir / "caption.txt").write_text(caption + "\n", encoding="utf-8")
    if statistics:
        (out_dir / "statistics.json").write_text(
            json.dumps(statistics, ensure_ascii=False, indent=2), encoding="utf-8")

    # sources block
    sources = []
    for t in case.tables:
        sources.append({
            "path": t.path, "name": t.name, "format": t.format, "sheet": t.sheet,
            "sha256": t.sha256, "role": "data", "rows": t.n_rows(),
            "columns": t.header,
        })
    for n in case.notes:
        sources.append({"path": n.path, "name": n.name, "sha256": n.sha256,
                        "role": "note", "text_length": len(n.text)})

    # uncertainty / missing
    uncertainty = [w for w in warnings]
    missing = []
    for m in mapping_rows:
        if m["value"] is None and m["role"] in ("bar", "point", "scatter", "heatcell"):
            missing.append({"field": f"{m['mark_id']}.value",
                            "reason": "source cell missing or non-numeric; mark skipped"})
    isolated = [
        {"mark_id": m["id"], "category": m.get("category"), "reason": m.get("reason")}
        for m in registry if m.get("role") == "skipped"
    ]
    if isolated:
        uncertainty.append(
            f"{len(isolated)} source cell(s) isolated (not drawn) with explicit reason "
            f"recorded in mapping.csv role=skipped: "
            + ", ".join(f"{i['mark_id']}({i['reason']})" for i in isolated[:8])
        )
    for s in (spec.get("series") or []):
        if not s.get("error_type") and any(v is not None and v != 0 for v in (s.get("errors") or [])):
            pass  # error values present but semantics unknown — reported below
    unknown_err = [s.get("name") for s in (spec.get("series") or [])
                   if s.get("errors") and any(e is not None for e in s["errors"]) and not s.get("error_type")]
    if unknown_err:
        uncertainty.append(
            "error columns present but SD/SE/CI semantics not identifiable for series: "
            + ", ".join(str(x) for x in unknown_err) + "; treated as reported spread"
        )

    change_log = change_log or []
    change_log = list(change_log) + [f"style preset '{spec.get('style')}' applied"]

    result = _mirror_contract(case, {
        "editable_source": "figure.svg — editable <text>, layered <g>, data-* source binding",
        "exports": "figure.png (300 dpi) + figure.pdf (vector, font-embedded) + figure.pptx (editable slide: native table + SVG part)",
        "provenance_and_changes": f"{mapping_csv.name} (element -> row/column) + checks.json",
        "primary": "figure.svg",
    }, checks, mapping_csv.name, status, warnings)

    # canonical structured block (superset of the platform result schema)
    result.update({
        "schema": "figskill/result/v1",
        "case_id": case.case_id,
        "status": status,
        "parse": {"status": "ok" if case.tables else "failed",
                  "notes": [f"parsed {len(case.tables)} table(s), {len(case.notes)} note(s)"] + case.warnings},
        "case_status": "complete" if n_fail == 0 else ("incomplete" if case.tables else "failed"),
        "artifact": {
            "editable_source": "figure.svg",
            "exports": ["figure.png", "figure.pdf", "figure.pptx"],
            "preview": "figure.png",
        },
        "outputs": {k: Path(v).name for k, v in outputs.items()},
        "summary": {
            "chart_type": spec.get("chart_type"),
            "series": len(spec.get("series") or []),
            "elements": len(mapping_rows),
            "checks": len(checks),
            "checks_pass": n_pass,
            "checks_fail": n_fail,
            "checks_warn": n_warn,
            "checks_unverified": n_unv,
            "hard_fail": hard_fail,
            "all_pass": n_fail == 0,
        },
        "checkpoint_audit": {"file": "checks.json",
                             "hard_fail": hard_fail,
                             "checkpoint_classes": class_summary},
        "sources": sources,
        "mapping": {"file": mapping_csv.name, "records": len(mapping_rows)},
        "verification": checks,
        "evidence": mapping_rows,
        "change_log": change_log,
        "missing_information": missing,
        "uncertainty": uncertainty,
        "statistics": statistics,
        "caption": caption,
        "axes": render_out.get("axes"),
        "environment": {
            "generator": f"figskill {__version__}",
            "fontset": render_out.get("fontset"),
        },
    })

    # write result.json
    (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    # reproducibility manifest: exact environment + sha256 of every deliverable
    _write_reproduce(out_dir, outputs, case, spec)

    # write report.md
    _write_report(out_dir, spec, render_out, checks, case, caption)

    return result


def _lib_versions() -> dict:
    out = {}
    try:
        import importlib.metadata as md
        for pkg in ("numpy", "pandas", "matplotlib", "scipy", "fonttools",
                    "pypdf", "Pillow", "lxml", "openpyxl"):
            try:
                out[pkg] = md.version(pkg)
            except Exception:
                out[pkg] = None
    except Exception:
        pass
    import sys
    out["python"] = sys.version.split()[0]
    return out


def _write_reproduce(out_dir: Path, outputs: dict, case, spec: dict) -> None:
    import hashlib
    artifacts = {}
    for k, v in outputs.items():
        p = Path(v)
        if p.exists():
            artifacts[k] = {
                "path": p.name,
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                "bytes": p.stat().st_size,
            }
    manifest = {
        "generator": f"figskill {__version__}",
        "case_id": case.case_id,
        "chart_type": spec.get("chart_type"),
        "style": spec.get("style"),
        "environment": _lib_versions(),
        "svg_hashsalt": "figskill-v1",
        "artifacts": artifacts,
    }
    (out_dir / "reproduce.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def _write_report(out_dir: Path, spec, render_out, checks, case, caption) -> None:
    lines = [
        "# Figure report",
        "",
        f"- case_id: {case.case_id}",
        f"- chart type: {spec.get('chart_type')}",
        f"- series: {', '.join(str(s.get('name')) for s in (spec.get('series') or []))}",
        f"- source files: {', '.join(t.name for t in case.tables)}",
        "",
        "## Caption",
        "",
        caption,
        "",
        "## Verification summary",
        "",
    ]
    for c in checks:
        lines.append(f"- [{c['result'].upper()}] {c['check']}: {c['note']}")
    lines += [
        "",
        "## Files",
        "",
        "- figure.svg — editable vector source (labels are real <text>, marks carry data-* attributes)",
        "- figure.png — 300 dpi raster preview",
        "- figure.pdf — print-ready vector with embedded fonts",
        "- mapping.csv / mapping.json — element -> source row/column",
        "- checks.json — machine-readable audit",
        "- caption.txt — auto-generated figure caption",
        "",
    ]
    (out_dir / "report.md").write_text("\n".join(lines), encoding="utf-8")
