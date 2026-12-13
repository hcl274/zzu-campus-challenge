"""Input reading and data audit.

Reads the platform's ``/input/case.json`` (and any material files next to it),
normalises every material into either a tabular ``Table`` or a ``TextNote``,
and returns an audit record that keeps original values untouched.

Reading is deliberately conservative: the source file is never overwritten,
and any value that cannot be parsed is preserved as a string and reported
rather than coerced or dropped.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


_CENSOR_RE = re.compile(r"^\s*[<>≤≥]\s*(-?\d*\.?\d+)")
_MISSING_TOKENS = {
    "n.d.", "n.d", "nd", "nd.", "n/a", "na", "—", "–", "-", "not detected",
    "not_detected", "bdl", "b.d.l.", "below detection", "not measurable",
}


def _is_number(text: str) -> bool:
    """True for a plain float, a censored bound (``<0.01``), or a missing token.

    Censored/missing cells are still *measurement* cells, so they must not drag
    a numeric column down to ``mixed`` (which would then be misread as a
    categorical group column).
    """
    t = text.strip()
    if not t:
        return False
    try:
        float(t)
        return True
    except ValueError:
        pass
    if _CENSOR_RE.match(t):
        return True
    return t.lower() in _MISSING_TOKENS


def _to_number(text: str):
    t = text.strip()
    if not t:
        return None
    try:
        f = float(t)
    except ValueError:
        m = _CENSOR_RE.match(t)
        if m:
            f = float(m.group(1))  # censored: keep the bound as the plotted value
        else:
            return None
    if math.isinf(f) or math.isnan(f):
        return None
    return f


_UNIT_RE = re.compile(r"\(([^()]*)\)\s*$")


def parse_unit_from_label(label: str) -> tuple[str, Optional[str]]:
    """Split "Expression (a.u.)" -> ("Expression", "a.u.")."""
    m = _UNIT_RE.search(label.strip())
    if m and m.group(1):
        return label[: m.start()].strip(), m.group(1).strip()
    return label.strip(), None


# ---------------------------------------------------------------------------
# data structures
# ---------------------------------------------------------------------------


@dataclass
class Table:
    name: str
    path: Optional[str] = None
    format: str = "csv"
    sheet: Optional[str] = None
    inline: bool = False
    header: List[str] = field(default_factory=list)
    rows: List[List[Any]] = field(default_factory=list)
    column_kind: Dict[str, str] = field(default_factory=dict)  # numeric|text|mixed
    missing: Dict[str, int] = field(default_factory=dict)
    outlier_rows: Dict[str, List[int]] = field(default_factory=dict)
    sha256: Optional[str] = None
    source_bytes: Optional[int] = None
    parse_warnings: List[str] = field(default_factory=list)

    def n_rows(self) -> int:
        return len(self.rows)

    def n_cols(self) -> int:
        return len(self.header)

    def column(self, name: str) -> List[Any]:
        idx = self.header.index(name)
        return [r[idx] for r in self.rows]

    def numeric_column(self, name: str) -> List[Optional[float]]:
        idx = self.header.index(name)
        out: List[Optional[float]] = []
        for r in self.rows:
            v = r[idx]
            if isinstance(v, (int, float)):
                out.append(float(v))
            elif isinstance(v, str) and _is_number(v):
                out.append(_to_number(v))
            else:
                out.append(None)
        return out

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "path": self.path,
            "format": self.format,
            "sheet": self.sheet,
            "inline": self.inline,
            "header": self.header,
            "rows": self.rows,
            "column_kind": self.column_kind,
            "missing": self.missing,
            "outlier_rows": self.outlier_rows,
            "sha256": self.sha256,
            "source_bytes": self.source_bytes,
            "parse_warnings": self.parse_warnings,
        }


@dataclass
class TextNote:
    name: str
    text: str
    path: Optional[str] = None
    sha256: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "text": self.text,
            "path": self.path,
            "sha256": self.sha256,
        }


@dataclass
class Case:
    case_id: str
    task: str
    workorder: Optional[str] = None
    chart_type: Optional[str] = None
    tables: List[Table] = field(default_factory=list)
    notes: List[TextNote] = field(default_factory=list)
    output_contract: Any = None
    constraints: dict = field(default_factory=dict)
    export: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# reading
# ---------------------------------------------------------------------------

_CSV_LIKE = {".csv", ".tsv", ".txt", ".dat", ".tab"}


def _detect_delimiter(first_lines: str) -> str:
    for delim in (",", "\t", ";", "|"):
        if delim in first_lines:
            return delim
    return ","


def _read_table_file(path: Path) -> Table:
    suffix = path.suffix.lower()
    data = path.read_bytes()
    table = Table(
        name=path.name, path=str(path), format=suffix.lstrip(".") or "csv",
        sha256=_sha256(data), source_bytes=len(data),
    )
    try:
        if suffix == ".xlsx" or suffix == ".xlsm":
            _read_xlsx(table, path)
        elif suffix == ".json":
            _read_json_table(table, data)
        elif suffix in _CSV_LIKE:
            _read_delimited(table, data, _detect_delimiter(data.decode("utf-8", "replace")[:2000]))
        else:
            text = data.decode("utf-8", "replace")
            _read_delimited(table, data, _detect_delimiter(text[:2000]))
    except Exception as exc:  # keep going; report rather than crash
        table.parse_warnings.append(f"failed to parse {path.name}: {exc}")
    _audit(table)
    return table


def _read_delimited(table: Table, data: bytes, delim: str) -> None:
    text = data.decode("utf-8", "replace")
    reader = csv.reader(text.splitlines(), delimiter=delim)
    grid = [row for row in reader if row]
    if not grid:
        return
    table.header = [c.strip() for c in grid[0]]
    table.rows = [list(r) for r in grid[1:]]


def _read_json_table(table: Table, data: bytes) -> None:
    obj = json.loads(data.decode("utf-8", "replace"))
    if isinstance(obj, dict):
        # {"columns": [...], "data": [[...], ...]} or record-oriented {"data": [{...}]}
        if "columns" in obj and "data" in obj and isinstance(obj["data"], list):
            table.header = [str(c) for c in obj["columns"]]
            table.rows = [list(r) for r in obj["data"]]
        elif "data" in obj and isinstance(obj["data"], list) and obj["data"] and isinstance(obj["data"][0], dict):
            table.header = list(obj["data"][0].keys())
            table.rows = [[r.get(h) for h in table.header] for r in obj["data"]]
        else:
            table.parse_warnings.append("unsupported JSON table shape")
    elif isinstance(obj, list) and obj and isinstance(obj[0], dict):
        table.header = list(obj[0].keys())
        table.rows = [[r.get(h) for h in table.header] for r in obj]
    else:
        table.parse_warnings.append("unsupported JSON table shape")


def _read_xlsx(table: Table, path: Path) -> None:
    try:
        import openpyxl  # type: ignore
    except ImportError:
        table.parse_warnings.append("openpyxl not available for .xlsx")
        return
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    table.sheet = ws.title
    grid = [[c for c in row] for row in ws.iter_rows(values_only=True)]
    grid = [r for r in grid if any(v is not None for v in r)]
    if not grid:
        return
    table.header = [str(c) if c is not None else f"col{i}" for i, c in enumerate(grid[0])]
    table.rows = [list(r) for r in grid[1:]]


def _infer_kind(values: List[Any]) -> str:
    n_num = 0
    n_text = 0
    for v in values:
        if v is None or (isinstance(v, str) and not v.strip()):
            continue
        if isinstance(v, (int, float)) or (isinstance(v, str) and _is_number(v)):
            n_num += 1
        else:
            n_text += 1
    if n_num and n_text:
        return "mixed"
    if n_text and not n_num:
        return "text"
    return "numeric"


def _audit(table: Table) -> None:
    if not table.header:
        return
    col_values: Dict[str, List[Any]] = {h: table.column(h) for h in table.header}
    for h in table.header:
        vals = col_values[h]
        table.column_kind[h] = _infer_kind(vals)
        table.missing[h] = sum(
            1 for v in vals if v is None or (isinstance(v, str) and not v.strip())
        )
        nums = [_to_number(v) for v in vals if isinstance(v, str) and _is_number(v)]
        nums = [x for x in nums if x is not None]
        if len(nums) >= 3 and table.column_kind[h] in ("numeric", "mixed"):
            mean = sum(nums) / len(nums)
            var = sum((x - mean) ** 2 for x in nums) / len(nums)
            sd = math.sqrt(var) if var > 0 else 0.0
            if sd > 0:
                # report rows beyond 5 SD as suspected outliers (advisory only)
                idxs = [
                    i
                    for i, v in enumerate(vals)
                    if isinstance(v, str)
                    and _is_number(v)
                    and _to_number(v) is not None
                    and abs(_to_number(v) - mean) > 5 * sd
                ]
                if idxs:
                    table.outlier_rows[h] = idxs


# ---------------------------------------------------------------------------
# case.json
# ---------------------------------------------------------------------------


def _material_to_tables_and_notes(mat: Any, base_dir: Path) -> tuple[List[Table], List[TextNote], List[str]]:
    tables: List[Table] = []
    notes: List[TextNote] = []
    warnings: List[str] = []

    if isinstance(mat, str):
        name = mat
        inline_text = None
    elif isinstance(mat, dict):
        name = mat.get("name") or mat.get("filename") or mat.get("path") or "material"
        inline_text = mat.get("text")
        if isinstance(mat.get("tables"), list):
            for i, t in enumerate(mat["tables"]):
                if isinstance(t, dict):
                    _ingest_inline_table(t, name, i, tables, notes, warnings)
    else:
        warnings.append(f"unsupported material entry: {type(mat).__name__}")
        return tables, notes, warnings

    if inline_text is not None and isinstance(mat, dict):
        _classify_text(name, inline_text, None, tables, notes, warnings)
        return tables, notes, warnings

    # file reference
    path = (base_dir / name) if not str(name).startswith("/") else Path(name)
    if path.exists() and path.is_file():
        suffix = path.suffix.lower()
        if suffix in _CSV_LIKE or suffix in {".xlsx", ".xlsm", ".json", ".csv", ".tsv"}:
            tables.append(_read_table_file(path))
        elif suffix in {".md", ".txt", ".rst"}:
            data = path.read_bytes()
            notes.append(TextNote(name=name, text=data.decode("utf-8", "replace"),
                                  path=str(path), sha256=_sha256(data)))
        elif suffix == ".pdf":
            data = path.read_bytes()
            sha = _sha256(data)
            notes.append(TextNote(name=name, text=_pdf_text(path, data),
                                  path=str(path), sha256=sha))
            n_before = len(tables)
            for t in _pdf_tables(path, data):
                tables.append(t)
            if len(tables) == n_before:
                warnings.append(
                    f"{name}: no table block recovered from PDF; text-only note kept"
                )
        elif suffix in {".png", ".jpg", ".jpeg", ".svg"}:
            warnings.append(
                f"{name} is an image/vector ({suffix}); no numeric table was extracted — "
                "image content is treated as a non-numeric source"
            )
        else:
            data = path.read_bytes()
            _classify_text(name, data.decode("utf-8", "replace"), str(path), tables, notes, warnings)
    else:
        warnings.append(f"material not found at {path}; skipped")

    return tables, notes, warnings


def _ingest_inline_table(obj: dict, name: str, idx: int, tables, notes, warnings) -> None:
    header = obj.get("header") or obj.get("columns") or []
    data = obj.get("data") or obj.get("rows") or []
    t = Table(name=f"{name}.table{idx}", inline=True)
    t.header = [str(h) for h in header] if header else None
    if t.header is None and data and isinstance(data[0], dict):
        t.header = list(data[0].keys())
    t.rows = [list(r.values()) if isinstance(r, dict) else list(r) for r in data] if not t.header else [
        list(r.values()) if isinstance(r, dict) else list(r) for r in data
    ]
    if t.header is None:
        warnings.append(f"inline table {name} has no header; skipped")
        return
    _audit(t)
    tables.append(t)


def _classify_text(name, text, path, tables, notes, warnings) -> None:
    """A text blob is either a small delimiter table or a note."""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return
    if len(lines) >= 2 and (_detect_delimiter("\n".join(lines[:5])) in ",\t;|"):
        # heuristic: first line looks like a header and following lines are rows
        first, second = lines[0], lines[1]
        d = _detect_delimiter("\n".join(lines[:5]))
        if first.count(d) >= 1 and first.count(d) == second.count(d):
            t = Table(name=name, path=path, inline=(path is None))
            t.header = [c.strip() for c in first.split(d)]
            t.rows = [r.split(d) for r in lines[1:]]
            _audit(t)
            tables.append(t)
            return
    notes.append(TextNote(name=name, text=text, path=path))


def _pdf_text(path: Path, data: bytes) -> str:
    """Best-effort PDF text extraction; empty string when no parser is usable."""
    try:
        from pypdf import PdfReader  # type: ignore
        from io import BytesIO

        reader = PdfReader(BytesIO(data))
        parts = []
        for page in reader.pages:
            parts.append(page.extract_text() or "")
        return "\n".join(parts)
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# PDF table reconstruction
# ---------------------------------------------------------------------------
#
# The Harbor runtime contract says PDF materials are handed over as-is ("PDF
# parsing receives the actual PDF").  A PDF that carries the source numbers as
# a table must therefore be turned into a real Table (with row/column
# anchors), not just a text note.  Two independent strategies, in order:
#   1. pdfplumber (grid/line-aware) when the library is importable;
#   2. pypdf layout-mode text + whitespace-gap column clustering (pure-pypdf).
# Every recovered table still goes through _audit(), so bad blocks degrade to
# parse warnings instead of silently wrong numbers.

_MAX_PDF_TABLES = 12


def _grid_to_table(path: Path, data: bytes, page_no: int, grid: list) -> Optional[Table]:
    if not grid or len(grid) < 2:
        return None
    header = [str(c).strip() if c is not None else "" for c in grid[0]]
    if not any(header):
        return None
    rows = []
    for r in grid[1:]:
        if r is None or not any(str(c).strip() for c in r if c is not None):
            continue
        rows.append(["" if c is None else str(c).strip() for c in r])
    if not rows:
        return None
    t = _pdf_table_obj(path, data, page_no)
    t.header = header
    t.rows = rows
    _audit(t)
    return t


def _pdf_table_obj(path: Path, data: bytes, page_no: int, idx: int = 0) -> Table:
    return Table(
        name=f"{path.name}#p{page_no}t{idx + 1}",
        path=str(path), format="pdf", sheet=f"page {page_no}",
        sha256=_sha256(data), source_bytes=len(data),
        parse_warnings=[f"reconstructed from PDF page {page_no}"],
    )


def _split_layout_line(line: str) -> list:
    """Split one layout-mode line on >=2-space runs; cells are stripped."""
    return [c.strip() for c in re.split(r"\s{2,}", line.strip())]


def _pdf_tables_pypdf(path: Path, data: bytes) -> list:
    out = []
    try:
        from pypdf import PdfReader  # type: ignore
        from io import BytesIO

        reader = PdfReader(BytesIO(data))
        for pi, page in enumerate(reader.pages, start=1):
            try:
                text = page.extract_text(extraction_mode="layout") or ""
            except Exception:
                text = page.extract_text() or ""
            lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
            # find consecutive runs whose layout-mode cell counts agree
            cells = [_split_layout_line(ln) for ln in lines]
            blocks = []  # list of (lines)
            cur = []
            cur_cnt = None
            for ln, cl in zip(lines, cells):
                if len(cl) >= 2 and (cur_cnt is None or len(cl) == cur_cnt):
                    if cur_cnt is None:
                        cur_cnt = len(cl)
                    if any(cl):  # skip blank rows but keep column alignment
                        cur.append((cl, ln))
                else:
                    if cur_cnt == len(cur[0][0]) and len(cur) >= 2 and cur_cnt >= 2:
                        blocks.append(cur)
                    cur, cur_cnt = [], None
                    if len(cl) >= 2:
                        cur_cnt = len(cl)
                        cur.append((cl, ln))
            if cur_cnt and len(cur) >= 2:
                blocks.append(cur)
            full = []
            for bl in blocks:
                lines_blk = [[c for c in cl] for cl, ln in bl]
                if all(len(r) == len(lines_blk[0]) for r in lines_blk):
                    full.append(lines_blk)
            for idx, blk in enumerate(full):
                if len(out) >= _MAX_PDF_TABLES:
                    return out
                header = [c for c in blk[0]]
                # header needs a non-numeric label OR body fully numeric (matrix of numbers)
                body_numeric = all(_is_number(c) for r in blk[1:] for c in r)
                header_labelled = any(not _is_number(c) for c in header)
                if not (header_labelled or body_numeric):
                    continue
                t = _pdf_table_obj(path, data, pi, len(out))
                t.header = header
                t.rows = [[c for c in r] for r in blk[1:]]
                _audit(t)
                out.append(t)
    except Exception:
        pass
    return out


def _pdf_tables(path: Path, data: bytes) -> list:
    """Recover embedded tables from a PDF (pdfplumber first, pypdf fallback)."""
    tables = []
    try:
        import pdfplumber  # type: ignore

        with pdfplumber.open(path) as pdf:
            for pi, page in enumerate(pdf.pages, start=1):
                for grid in page.extract_tables() or []:
                    t = _grid_to_table(path, data, pi, grid)
                    if t is not None and len(tables) < _MAX_PDF_TABLES:
                        tables.append(t)
        if tables:
            return tables
    except Exception:
        tables = []
    return _pdf_tables_pypdf(path, data)


def raw_replicate_groups(case) -> tuple:
    """Locate a long-format raw-replicate table, if any.

    Returns ``(groups, group_column, value_column)`` where *groups* maps each
    group label to its list of raw measurement values, or ``(None, None,
    None)``.  A table qualifies when it has a text column, a numeric column,
    and at least 2 groups with >=2 rows each (>=3 somewhere) — i.e. actual
    replicates that statistics can be computed from.  Summary-only sources
    (mean±SD rows) deliberately do NOT qualify: fabricating a test from
    aggregates would be dishonest.
    """
    for t in (case.tables or []):
        kinds = getattr(t, "column_kind", {}) or {}
        cats = [h for h in t.header if kinds.get(h) == "text"]
        nums = [h for h in t.header if kinds.get(h) == "numeric"]
        if not cats or not nums or t.n_rows() < 5:
            continue
        gcol, vcol = cats[0], nums[-1]
        vals = t.numeric_column(vcol)
        groups: Dict[str, List[float]] = {}
        gidx = t.header.index(gcol)
        for i, row in enumerate(t.rows):
            v = vals[i]
            if v is None:
                continue
            g = str(row[gidx]).strip()
            groups.setdefault(g, []).append(v)
        counts = [len(v) for v in groups.values()]
        if len(groups) >= 2 and all(c >= 2 for c in counts) and max(counts) >= 3:
            return groups, gcol, vcol
    return None, None, None


def read_case(case_path: str) -> Case:
    """Read a case.json and its materials."""
    path = Path(case_path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    base_dir = path.parent

    case_id = str(raw.get("case_id") or raw.get("id") or "unknown")
    task = raw.get("task") or raw.get("task_instruction") or raw.get("instruction") or ""
    if isinstance(task, dict):
        task = json.dumps(task, ensure_ascii=False)
    task = str(task)

    case = Case(
        case_id=case_id,
        task=task,
        workorder=raw.get("workorder"),
        chart_type=raw.get("chart_type"),
        output_contract=raw.get("output_contract"),
        constraints=raw.get("constraints") or {},
        export=raw.get("export") or {},
        raw=raw,
    )

    materials = raw.get("materials") or raw.get("attachments") or []
    if isinstance(materials, dict):
        materials = [materials]
    for mat in materials:
        t, n, w = _material_to_tables_and_notes(mat, base_dir)
        case.tables.extend(t)
        case.notes.extend(n)
        case.warnings.extend(w)

    # inline top-level tables (some packages put them under `tables`)
    for obj in (raw.get("tables") or []):
        _ingest_inline_table(obj, "inline", len(case.tables), case.tables, case.notes, case.warnings)

    return case
