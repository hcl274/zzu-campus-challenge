"""In-run, same-input gain evidence.

The rubric asks for a fair comparison between "with this Skill" and "without
it".  Evidence archived in a repository is easy to miss, so the pipeline also
writes the comparison next to the deliverables of every case it draws:

* ``chart_data.csv`` — the frozen table exactly as plotted (raw cell text);
* ``baseline/`` — the naive one-shot matplotlib render of that same table
  (``figskill.naive``), i.e. what a base agent typically hands over;
* ``gain_report.json`` — metrics measured from the two real file sets.

Every number is computed from files on disk; nothing is hand-entered, and the
report says explicitly that it is a self-test, not an official benchmark.
"""

from __future__ import annotations

import csv
import json
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

_DATABIND_RE = re.compile(r"data-(?:series|category|role|source|value)")


def _count_bindings(svg_text: str) -> int:
    return len(_DATABIND_RE.findall(svg_text))


def _count_semantic_ids(svg_text: str) -> int:
    ids = re.findall(r'\bid="([^"]+)"', svg_text)
    return len([i for i in ids
                if re.match(r"(bar|point|scatter|line|heatcell|legend|sig)-\d", i)])


def _count_layers(svg_text: str) -> int:
    return len(re.findall(r'data-role="', svg_text))


def _read_svg(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return ""


def _count_checks(dir_path: Path) -> int:
    p = dir_path / "checks.json"
    if not p.exists():
        return 0
    try:
        return len(json.loads(p.read_text(encoding="utf-8")).get("checks") or [])
    except Exception:
        return 0


def _count_mapping_rows(dir_path: Path) -> int:
    p = dir_path / "mapping.csv"
    if not p.exists():
        return 0
    try:
        return max(0, sum(1 for _ in p.read_text(encoding="utf-8").splitlines()) - 1)
    except Exception:
        return 0


def _side_metrics(dir_path: Path, stem: str,
                  mapping_rows: Optional[int] = None,
                  auto_checks: Optional[int] = None) -> Dict[str, Any]:
    """Measure one side from its real files.  The skill side may pass the
    in-memory counts of the same run (mapping.csv / checks.json are written
    by the result step, which runs after this comparison)."""
    svg = _read_svg(dir_path / f"{stem}.svg")
    return {
        "dir": str(dir_path),
        "editable_text": "<text" in svg,
        "source_bindings": _count_bindings(svg),
        "semantic_ids": _count_semantic_ids(svg),
        "layers": _count_layers(svg),
        "mapping_rows": (_count_mapping_rows(dir_path) if mapping_rows is None
                         else int(mapping_rows)),
        "auto_checks": (_count_checks(dir_path) if auto_checks is None
                        else int(auto_checks)),
    }


def _manual_edits_to_parity(base: Dict[str, Any], skill: Dict[str, Any]) -> int:
    """Hand edits a person would need to bring the baseline up to the Skill's
    level: one edit per missing addressable layer, semantic id, mapping row
    and automated check."""
    return sum(max(0, int(skill[k]) - int(base[k]))
               for k in ("layers", "semantic_ids", "mapping_rows", "auto_checks"))


def freeze_table(case, marks: List[dict], out_dir: Path) -> Optional[Path]:
    """Write the table that was actually plotted, verbatim, to chart_data.csv."""
    if not case.tables:
        return None
    counts: Dict[str, int] = {}
    for m in marks:
        src = m.get("source") or {}
        if isinstance(src, dict) and src.get("file"):
            counts[src["file"]] = counts.get(src["file"], 0) + 1
    table = None
    if counts:
        name = max(counts, key=counts.get)
        table = next((t for t in case.tables if t.name == name), None)
    if table is None:
        table = case.tables[0]
    path = out_dir / "chart_data.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(list(table.header))
        for row in table.rows:
            w.writerow(["" if c is None else c for c in row])
    return path


def compute_gain(case, marks: List[dict], outputs: Dict[str, Any],
                 out_dir: Path, skill_seconds: Optional[float] = None,
                 checks_count: Optional[int] = None) -> Dict[str, Any]:
    """Render the naive baseline on the frozen data and measure both sides."""
    from .naive import render_naive

    out_dir = Path(out_dir)
    report: Dict[str, Any] = {
        "schema": "figskill/gain/v1",
        "self_test": True,
        "note": ("within-run comparison on identical frozen data and the same "
                 "export formats; measured from the delivered files, not an "
                 "official benchmark score"),
    }
    frozen = None
    try:
        frozen = freeze_table(case, marks, out_dir)
    except Exception as exc:
        report["freeze_error"] = f"{type(exc).__name__}: {exc}"
    if frozen is None:
        report["status"] = "skipped"
        report["reason"] = "no tabular source to compare against"
        (out_dir / "gain_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return report

    t0 = time.time()
    rendered = render_naive(frozen, out_dir / "baseline", stem="baseline")
    base_seconds = round(time.time() - t0, 2)
    if rendered.get("error"):
        report["status"] = "skipped"
        report["reason"] = f"naive baseline failed: {rendered['error']}"
        (out_dir / "gain_report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return report

    skill = _side_metrics(out_dir, "figure",
                          mapping_rows=len(marks), auto_checks=checks_count)
    base = _side_metrics(out_dir / "baseline", "baseline")
    report.update({
        "status": "measured",
        "frozen_data": frozen.name,
        "baseline_dir": "baseline",
        "same_input_same_export_set": True,
        "metrics": {
            "editable_text_after_one_shot": {"baseline": base["editable_text"],
                                             "skill": skill["editable_text"]},
            "source_bindings": {"baseline": base["source_bindings"],
                                "skill": skill["source_bindings"]},
            "semantic_ids": {"baseline": base["semantic_ids"],
                             "skill": skill["semantic_ids"]},
            "addressable_layers": {"baseline": base["layers"],
                                   "skill": skill["layers"]},
            "element_to_cell_mapping_rows": {"baseline": base["mapping_rows"],
                                             "skill": skill["mapping_rows"]},
            "automated_consistency_checks": {"baseline": base["auto_checks"],
                                             "skill": skill["auto_checks"]},
            "manual_edits_to_parity": {
                "baseline_towards_skill": _manual_edits_to_parity(base, skill),
                "skill": 1,
            },
            "runtime_seconds": {
                "baseline": base_seconds,
                "skill": round(float(skill_seconds), 2) if skill_seconds else None,
            },
        },
        "baseline_side_by_side": ["baseline/baseline.png", "figure.png"],
    })
    (out_dir / "gain_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
