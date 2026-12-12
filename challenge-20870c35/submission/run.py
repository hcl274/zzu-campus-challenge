#!/usr/bin/env python3
"""Entry point: add the Skill root to sys.path, then run the talkskill package.

This lets the evaluator call the pipeline as a plain script:
    python3 /skills/weekly-skill/run.py --input /input --task /input/task.md \
        --plan /app/work/plan.json --work /app/work --out /app/output
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from talkskill.run import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
