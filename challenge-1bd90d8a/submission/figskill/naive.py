"""Naive one-shot baseline: what a base agent typically produces without this
Skill — plain matplotlib defaults, no source binding, no audit, no semantic
ids, labels converted to paths in the SVG.

This module is the single implementation used both by ``tools/baseline_naive.py``
(archival gain evidence) and by ``figskill.gain`` (in-run, same-input
comparison written next to the deliverables).  It is deliberately NOT a second
charting skill: it exists only to be measured against.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import List, Optional, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def _read_numeric_columns(csv_path: Path) -> Tuple[List[str], List[str], List[List[Optional[float]]]]:
    """Return (categories, numeric column names, columns) from a plain CSV."""
    text = Path(csv_path).read_text(encoding="utf-8-sig")
    rows = [r for r in csv.reader(text.splitlines()) if r]
    if len(rows) < 2:
        return [], [], []
    header, data = rows[0], rows[1:]
    width = len(header)
    cats = [r[0] if r else "" for r in data]
    names: List[str] = []
    cols: List[List[Optional[float]]] = []
    for ci in range(1, width):
        col: List[Optional[float]] = []
        ok = True
        for r in data:
            cell = r[ci] if ci < len(r) else ""
            try:
                col.append(float(cell))
            except (TypeError, ValueError):
                col.append(None)
                ok = False
        if ok and col:
            names.append(header[ci])
            cols.append(col)
    return cats, names, cols


def render_naive(csv_path, out_dir, stem: str = "baseline", dpi: int = 100) -> dict:
    """Render the naive baseline figure.  Returns ``{"svg","pdf","png","series"}``
    or ``{"error": "..."}`` — it never raises at the caller."""
    csv_path, out_dir = Path(csv_path), Path(out_dir)
    try:
        cats, names, cols = _read_numeric_columns(csv_path)
        if not names:
            return {"error": "no fully numeric data column in the frozen table"}
        with matplotlib.rc_context():
            # a base agent does not configure matplotlib: default rcParams,
            # default colours, text converted to <path> in the SVG export.
            matplotlib.rcParams["svg.fonttype"] = "path"
            x = list(range(len(cats)))
            w = 0.8 / max(1, len(names))
            fig, ax = plt.subplots()
            for si, (name, col) in enumerate(zip(names, cols)):
                ax.bar([xi + (si - (len(names) - 1) / 2) * w for xi in x],
                       [v if v is not None else 0 for v in col], w * 0.9, label=name)
            ax.set_xticks(x)
            ax.set_xticklabels(cats)
            if len(names) > 1:
                ax.legend()
            out_dir.mkdir(parents=True, exist_ok=True)
            fig.savefig(out_dir / f"{stem}.svg")
            fig.savefig(out_dir / f"{stem}.pdf")
            fig.savefig(out_dir / f"{stem}.png", dpi=dpi)
            plt.close(fig)
        return {"svg": str(out_dir / f"{stem}.svg"),
                "pdf": str(out_dir / f"{stem}.pdf"),
                "png": str(out_dir / f"{stem}.png"),
                "series": names, "categories": len(cats)}
    except Exception as exc:  # baseline must never break the real pipeline
        return {"error": f"{type(exc).__name__}: {exc}"}
