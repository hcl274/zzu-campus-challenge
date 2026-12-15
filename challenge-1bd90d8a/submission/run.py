#!/usr/bin/env python3
"""Entry-point shim: run the pipeline from any working directory.

The Skill is installed as a package directory (``/skills/weekly-skill`` in the
official runtime).  ``python3 -m figskill.run`` requires that directory to be
the current working directory; this script removes that requirement:

    python3 /skills/weekly-skill/run.py --input /input --work /app/work --out /app/output

It forwards every argument to ``figskill.run.main`` and exits with the same
return code (0 = a result was written, 1 = the run failed but still left an
honest ``result.json``).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from figskill.run import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
