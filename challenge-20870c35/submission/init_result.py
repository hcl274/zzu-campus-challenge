#!/usr/bin/env python3
"""First-call contract mirror (殇-style init_result).

Write /app/output/result.json as a skeleton BEFORE any heavy work: case_id and
every output_contract key (value null). Idempotent — never clobbers a real
result. Guarantees the contract echo even if the agent dies mid-run.

Usage:
    python3 /skills/weekly-skill/init_result.py --input /input --out /app/output
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def main(argv=None):
    ap = argparse.ArgumentParser(description="write the result.json contract skeleton")
    ap.add_argument("--input", required=True, help="directory containing case.json")
    ap.add_argument("--out", required=True, help="output directory")
    a = ap.parse_args(argv)

    case = {}
    case_path = os.path.join(a.input, "case.json")
    if os.path.exists(case_path):
        try:
            with open(case_path, encoding="utf-8") as f:
                case = json.load(f)
        except (ValueError, OSError):
            case = {}
    if not isinstance(case, dict):
        case = {}

    os.makedirs(a.out, exist_ok=True)
    target = os.path.join(a.out, "result.json")
    if os.path.exists(target):
        try:
            with open(target, encoding="utf-8") as f:
                old = json.load(f)
            if isinstance(old, dict) and old.get("status") not in ("running", None, ""):
                print(json.dumps({"init": "skipped", "existing_status": old.get("status")}))
                return 0
        except (ValueError, OSError):
            pass

    contract = case.get("output_contract") or {}
    skeleton = {
        "case_id": case.get("case_id", ""),
        "status": "running",
        "output_contract": {str(k): None for k in contract},
        "phase_seconds": {"init_result": 0.0},
    }
    with open(target, "w", encoding="utf-8") as f:
        json.dump(skeleton, f, ensure_ascii=False, indent=2)
    print(json.dumps({
        "init": "ok",
        "case_id": skeleton["case_id"],
        "output_contract_keys": list(skeleton["output_contract"]),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
