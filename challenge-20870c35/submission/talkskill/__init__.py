"""talkskill — audience- and time-aware academic talk planning toolkit.

The agent writes a ``plan.json`` (semantic content: source extraction, audience
analysis, slide claims/evidence/notes, Q&A). This package does the deterministic
work: validate the plan, compute the time budget, build an editable PPTX with
speaker notes, write notes/evidence/QA/tradeoff files, render PDF/PNG previews,
and assemble ``result.json``.
"""

__version__ = "1.0.0"
