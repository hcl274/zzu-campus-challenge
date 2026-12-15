"""figskill — source-bound scientific data figure generation and editing.

A self-contained Python toolkit that turns tabular source data into a
publication-grade figure whose every visual mark is traceable to a source
row/column, exports editable SVG + real PNG/PDF, and runs a deterministic
consistency audit between the rendered geometry and the source values.

The package is written to be portable: Python 3.10+ standard library plus
numpy / pandas / matplotlib, no network access, and relative imports only.
"""

__version__ = "1.4.0"
__all__ = [
    "io",
    "fonts",
    "spec",
    "render",
    "svg",
    "verify",
    "result",
    "restyle",
    "run",
    "run_edit",
    "naive",
    "gain",
    "skeleton",
]
