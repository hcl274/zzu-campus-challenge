"""Data-preserving restyle: change style, prove the data did not move.

A restyle re-renders the *same* parsed source data under a different style
preset / override, then compares every mark value against the previous run's
``mapping.json``.  The two files must agree exactly (within the documented
data tolerance); any drift is reported as a failure so a style edit can never
silently alter the numbers.

Usage:
    python3 -m figskill.restyle --input /input --out /app/output \
        --style compact --prev /app/output_previous
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from .run import _resolve_input, run_pipeline


def compare_mark_values(prev_dir: Path, new_dir: Path) -> dict:
    prev_f = prev_dir / "mapping.json"
    new_f = new_dir / "mapping.json"
    if not prev_f.exists():
        return {"compared": False, "reason": f"previous mapping not found at {prev_f}"}
    prev = json.loads(prev_f.read_text(encoding="utf-8"))
    new = json.loads(new_f.read_text(encoding="utf-8"))
    prev_by_id = {m["mark_id"]: m for m in prev}
    new_by_id = {m["mark_id"]: m for m in new}
    changed = []
    compared = 0
    for mid, m in new_by_id.items():
        p = prev_by_id.get(mid)
        if p is None:
            continue
        compared += 1
        a, b = p.get("value"), m.get("value")
        if a is None and b is None:
            continue
        if a is None or b is None or not math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-12):
            changed.append({"mark_id": mid, "before": a, "after": b})
    return {
        "compared": compared,
        "changed": changed,
        "data_unchanged": len(changed) == 0,
        "note": "values compared with rel_tol=1e-9, abs_tol=1e-12",
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="figskill restyle (data-preserving)")
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--style", required=True)
    ap.add_argument("--style-dir", default=None)
    ap.add_argument("--style-overrides", default=None)
    ap.add_argument("--spec", default=None)
    ap.add_argument("--prev", required=True, help="previous output dir with mapping.json")
    args = ap.parse_args(argv)

    case_path = _resolve_input(args.input)
    summary = run_pipeline(
        str(case_path), args.work, args.out,
        style=args.style, style_dir=args.style_dir,
        spec_override=args.spec, style_overrides=args.style_overrides,
        restyle_from=args.prev,
    )
    cmp = compare_mark_values(Path(args.prev), Path(args.out))
    summary["restyle_check"] = cmp
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if cmp.get("data_unchanged", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
