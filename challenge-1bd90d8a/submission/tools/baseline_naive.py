#! /usr/bin/env python3
"""Naive baseline generator: the typical one-shot output of a base agent
WITHOUT this skill — plain matplotlib defaults, no source binding, no checks,
no layers, no semantic ids, text converted to paths in the SVG.

Usage:
    python3 tools/baseline_naive.py --csv data.csv --out-dir baseline-dir

The renderer itself lives in ``figskill.naive`` so that the archived evidence
(``tools/compare_gain.py``) and the in-run ``gain_report.json`` measure exactly
the same baseline.  Used only for gain evidence; it is NOT a competing skill.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from figskill.naive import render_naive  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="naive matplotlib one-shot baseline")
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out-dir", default=".")
    args = ap.parse_args()

    out = render_naive(args.csv, args.out_dir, stem="baseline", dpi=100)
    if out.get("error"):
        print(f"baseline failed: {out['error']}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
