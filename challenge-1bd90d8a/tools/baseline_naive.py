#! /usr/bin/env python3
"""Naive baseline generator: the typical one-shot output of a base agent
WITHOUT this skill — plain matplotlib defaults, no source binding, no checks,
no layers, no semantic ids, text converted to paths in the SVG.

Usage:
    python3 tools/baseline_naive.py --csv data.csv --out baseline-dir

Used only by tools/compare_gain.py to produce the machine-computed gain
evidence (see evidence/).  It is intentionally NOT a competing skill.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="naive matplotlib one-shot baseline")
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out-dir", default=".")
    args = ap.parse_args()

    text = Path(args.csv).read_text(encoding="utf-8-sig")
    rows = list(csv.reader(text.splitlines()))
    for r in rows:
        if len(r) != len(rows[0]):
            return 1  # cannot even parse ragged input: baseline fails loudly
    header, data = rows[0], rows[1:]
    cats = [r[0] for r in data]
    series = []
    for ci in range(1, len(header)):
        col = []
        for r in data:
            try:
                col.append(float(r[ci]))
            except ValueError:
                col.append(None)
        if all(v is not None for v in col) and col:
            series.append((header[ci], col))
    if not series:
        return 1

    x = list(range(len(cats)))
    w = 0.8 / max(1, len(series))
    fig, ax = plt.subplots()
    for si, (name, col) in enumerate(series):
        ax.bar([xi + (si - (len(series) - 1) / 2) * w for xi in x],
               [v or 0 for v in col], w * 0.9, label=name)
    ax.set_xticks(x)
    ax.set_xticklabels(cats)
    if len(series) > 1:
        ax.legend()

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / "baseline.svg")
    fig.savefig(out / "baseline.pdf")
    fig.savefig(out / "baseline.png", dpi=100)
    plt.close(fig)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())