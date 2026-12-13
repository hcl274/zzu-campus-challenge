"""Read real data tables (CSV/TSV/JSON/XLSX) for the scientific
graphical-abstract skill and turn them into chart series with cell-level
provenance.

Purpose
-------
Specs should never hand-copy numbers.  Instead a spec names the data file
plus the columns to plot (``source_file`` + ``category_column`` +
``value_column`` + optional ``error_column``); :func:`load_table` reads the
file and :func:`extract_series` builds one dict per data point carrying
``label`` / ``value`` / ``error`` plus provenance (``cell`` in Excel A1
notation, ``line_no`` of the row in the source file, the verbatim ``raw``
cell text, and ``reason`` when the value could not be parsed).  After
rendering, :func:`verify_chart` machine-checks the drawn values against the
source values so transcription errors surface as mismatches instead of
silent chart lies.

Interface (fixed contract)
--------------------------
``TableError``
    Raised whenever a file cannot be read/parsed or a column cannot be
    located.  Messages always name the file and the column involved.

``load_table(path) -> dict``
    Returns ``{"kind": "csv"|"json"|"xlsx", "headers": [str, ...],
    "rows": [[str, ...], ...]}``.  The dict additionally carries private
    provenance keys ``_path`` / ``_header_row`` / ``_row_numbers`` (they
    survive JSON round-trips; consumers other than ``extract_series`` may
    ignore them).

``extract_series(table, category_col, value_col, error_col=None) -> list[dict]``
    Locates columns by header name (case-insensitive, surrounding
    whitespace ignored) or by 0-based column number and returns one dict
    per data row: ``{"label", "value", "error", "cell", "line_no", "raw",
    "reason"}``.  Rows are never skipped and values are never invented: a
    cell that cannot be parsed yields ``value=None`` and
    ``reason="non-numeric"`` for the upper layer to warn about.

``verify_chart(series, drawn_values, tol=1e-9) -> dict``
    Pairs rendered values with source values by index; a pair is
    consistent iff ``abs(drawn - value) <= tol * max(1, abs(value))``.
    Returns ``{"ok": bool, "mismatches": [{"index", "label", "source",
    "drawn", "cell"}, ...]}``.

Behaviour and limitations
-------------------------
* Standard library only (csv / json / zipfile / xml.etree.ElementTree);
  no third-party dependencies.
* CSV/TSV/TAB: the delimiter is sniffed among comma / tab / semicolon by
  picking the candidate that yields the most non-empty data columns
  (ties prefer the extension's canonical delimiter: comma for .csv, tab
  for .tsv/.tab).  Text is decoded as UTF-8 (BOM-tolerant), then GB18030,
  then Latin-1.  ``line_no`` counts csv.reader rows; a quoted field that
  embeds a literal newline shifts subsequent line numbers (rare).
* Header detection: the first row is treated as a header only if the
  table has more than one row and every non-empty cell of the first row
  fails the same conservative number parsing used for values; otherwise
  columns are named C1, C2, ... and the first row is data.  Cells are
  padded with "" when a row is shorter than the widest row.
* JSON: top level must be a non-empty list of dicts; the keys of the
  first dict (in order) become the headers, missing keys become "",
  extra keys of later records are ignored.  ``line_no`` is the 0-based
  record index.
* XLSX: parsed with zipfile + ElementTree from
  ``xl/sharedStrings.xml`` and the first sheet
  (``xl/worksheets/sheetN.xml`` with the smallest N, falling back to any
  other worksheet file).  Supported cell types: shared strings (t="s"),
  inline strings (inlineStr / <is>), numeric cells, and t="str" cached
  formula-string results; booleans become "TRUE"/"FALSE".  Only raw cell
  values are read: formulas are not recalculated, dates/formatting are
  not interpreted.  ``line_no`` is the worksheet row number.
* Conservative number cleaning, applied identically to header detection,
  values and errors: strip surrounding whitespace; drop "%" (the symbol
  only, no divide-by-100); convert full-width digits and the full-width
  forms of . , + - % plus U+2212/U+FE63 minus signs; "±" is normalised to
  "+/-" and split - a cell "2.0±0.4" yields value 2.0 (error column:
  0.4), a lone "±0.3" yields error 0.3 (as a value it stays non-numeric
  because the sign is unknown); standard 3-digit-grouping thousands
  commas are removed ("1,234" -> 1234.0) while "0,5"-style decimal commas
  are left alone so the float() attempt fails conservatively.  After
  float(), NaN/inf are rejected.  Any failure -> ``value=None``,
  ``reason="non-numeric"``; the point is kept, never skipped.
* ``cell`` is Excel-style 1-based "column-letter + row-number".  For
  CSV/TSV/XLSX the row number equals the source row (file line / sheet
  row, header occupying row 1); for JSON it is index + 1.
* ``verify_chart`` compares strictly by index.  A source point whose
  ``value`` is None is consistent only when the renderer also drew
  nothing for it (drawn entry ``None``); a drawn number on a
  non-numeric source cell is always a mismatch.  If the drawn list is
  longer than the series the excess entries are reported, and if it is
  shorter the missing drawn value of a *real* source value is reported
  as ``"drawn": None`` (the only case where that field is not a float).
"""

from __future__ import annotations

import csv
import io
import json
import math
import os
import re
import zipfile
import xml.etree.ElementTree as ET
from typing import Any, List, Optional, Union

__all__ = ["TableError", "load_table", "extract_series", "verify_chart"]

_CANDIDATE_DELIMITERS = (",", "\t", ";")

# Full-width digits / punctuation -> ASCII, plus the common Unicode minus
# signs used in scientific text.
_FW_TRANSLATE = str.maketrans(
    {
        "０": "0", "１": "1", "２": "2", "３": "3", "４": "4",
        "５": "5", "６": "6", "７": "7", "８": "8", "９": "9",
        "．": ".", "－": "-", "＋": "+", "，": ",", "％": "%",
        "−": "-",  # U+2212 MINUS SIGN
        "﹣": "-",  # U+FE63 SMALL HYPHEN-MINUS
    }
)

# Comma directly followed by exactly three digits and then a non-digit:
# standard thousands grouping.  Decimal commas like "0,5" do not match.
_THOUSANDS_RE = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")


class TableError(Exception):
    """A table file cannot be read/parsed, or a column cannot be located.

    Messages always name the source file and, for column-location
    failures, the requested column and the available headers.
    """


# --------------------------------------------------------------------------
# conservative number cleaning
# --------------------------------------------------------------------------

def _clean_number(raw: str) -> str:
    """Full-width/percent/sign normalisation; does not try float()."""
    s = str(raw).translate(_FW_TRANSLATE).strip()
    s = s.replace("±", "+/-")
    s = s.replace("%", "")
    return s.strip()


def _parse_part(part: str) -> Optional[float]:
    """float() one cleaned sub-string; None when it cannot be parsed.

    Rejects NaN/inf so cells like "nan" or "inf" are flagged non-numeric
    instead of silently producing non-finite chart data.
    """
    p = part.strip()
    if not p:
        return None
    p = _THOUSANDS_RE.sub("", p)
    try:
        value = float(p)
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    return value


def _parse_value(raw: str) -> tuple:
    """-> (value: float|None, reason: str|None)."""
    s = _clean_number(raw)
    if "+/-" in s:  # "2.0±0.4" -> central value 2.0; lone "±0.3" -> ""
        s = s.split("+/-", 1)[0]
    value = _parse_part(s)
    return value, (None if value is not None else "non-numeric")


def _parse_error(raw: str) -> Optional[float]:
    """Parse an error/uncertainty cell; None when it cannot be parsed.

    "0.4" -> 0.4; "±0.3" / "2.0±0.4" -> 0.3 / 0.4 (the magnitude after
    the +/- separator); "NA"/"" -> None.
    """
    s = _clean_number(raw)
    if "+/-" in s:
        s = s.split("+/-", 1)[1]
    return _parse_part(s)


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def _col_letter(idx: int) -> str:
    """0-based column index -> Excel letters (0->A, 25->Z, 26->AA)."""
    n = idx + 1
    out = ""
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def _decode_text(path: str, data: bytes) -> str:
    for enc in ("utf-8-sig", "gb18030", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")  # pragma: no cover


def _finalize_table(
    path: str,
    kind: str,
    rows: List[List[str]],
    row_numbers: List[int],
) -> dict:
    """Header detection, padding, and the public dict (plus provenance keys)."""
    if not rows:
        raise TableError(f"{path}: table contains no data rows")
    ncols = max(len(row) for row in rows)

    first_nonempty = [cell for cell in rows[0] if cell.strip()]
    has_header = (
        len(rows) > 1
        and bool(first_nonempty)
        and all(_parse_part(_clean_number(c)) is None for c in first_nonempty)
    )

    if has_header:
        headers = list(rows[0])
        data_rows = rows[1:]
        data_numbers = row_numbers[1:]
    else:
        headers = [f"C{i + 1}" for i in range(ncols)]
        data_rows = list(rows)
        data_numbers = list(row_numbers)

    while len(headers) < ncols:
        headers.append(f"C{len(headers) + 1}")
    for i in range(ncols):
        if not headers[i].strip():
            headers[i] = f"C{i + 1}"

    padded = [
        list(row) + [""] * (ncols - len(row)) for row in data_rows
    ]
    return {
        "kind": kind,
        "headers": headers,
        "rows": padded,
        "_path": path,
        "_header_row": has_header,
        "_row_numbers": data_numbers,
    }


# --------------------------------------------------------------------------
# load_table: CSV/TSV
# --------------------------------------------------------------------------

def _sniff_delimiter(text: str, canonical: str) -> str:
    """Pick the delimiter with the most non-empty data columns.

    ``canonical`` is tried first so ties prefer the extension's delimiter.
    """
    candidates = [canonical] + [d for d in _CANDIDATE_DELIMITERS if d != canonical]
    best, best_score = canonical, -1
    for delim in candidates:
        score = 0
        for row in csv.reader(io.StringIO(text), delimiter=delim):
            score = max(score, sum(1 for cell in row if cell.strip()))
        if score > best_score:
            best, best_score = delim, score
    return best


def _read_delimited_rows(text: str, delim: str):
    rows: List[List[str]] = []
    row_numbers: List[int] = []
    for line_no, row in enumerate(csv.reader(io.StringIO(text), delimiter=delim), start=1):
        if not any(cell.strip() for cell in row):  # fully blank line
            continue
        rows.append(list(row))
        row_numbers.append(line_no)
    return rows, row_numbers


def _load_delimited(path: str, data: bytes, canonical_delim: str) -> dict:
    text = _decode_text(path, data)
    delim = _sniff_delimiter(text, canonical_delim)
    rows, row_numbers = _read_delimited_rows(text, delim)
    return _finalize_table(path, "csv", rows, row_numbers)


# --------------------------------------------------------------------------
# load_table: JSON
# --------------------------------------------------------------------------

def _json_cell(value: Any) -> str:
    if value is None:
        return ""
    return str(value)


def _load_json(path: str, data: bytes) -> dict:
    obj = None
    errors = []
    for attempt in ("decoded", "native"):
        try:
            if attempt == "decoded":
                obj = json.loads(_decode_text(path, data))
            else:
                obj = json.loads(data)  # native UTF-8/16/32 detection
            break
        except (ValueError, UnicodeDecodeError) as exc:
            errors.append(exc)
    if obj is None:
        raise TableError(f"{path}: JSON 解析失败: {errors[-1]}")

    if not isinstance(obj, list):
        raise TableError(
            f"{path}: JSON top level must be a list of dicts, got {type(obj).__name__}"
        )
    if not obj:
        raise TableError(f"{path}: JSON array is empty (no data rows)")
    if not all(isinstance(item, dict) for item in obj):
        raise TableError(f"{path}: JSON array elements must be dicts")

    first_keys = list(obj[0].keys())
    headers = [str(key) for key in first_keys]
    rows = [[_json_cell(item.get(key)) for key in first_keys] for item in obj]
    return {
        "kind": "json",
        "headers": headers,
        "rows": rows,
        "_path": path,
        "_header_row": False,
        "_row_numbers": list(range(len(rows))),
    }


# --------------------------------------------------------------------------
# load_table: XLSX (zipfile + ElementTree, first sheet only)
# --------------------------------------------------------------------------

_XLSX_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _find_first_sheet(names) -> Optional[str]:
    numbered = []
    for name in names:
        m = re.fullmatch(r"xl/worksheets/sheet(\d+)\.xml", name)
        if m:
            numbered.append((int(m.group(1)), name))
    if numbered:
        return min(numbered)[1]
    others = sorted(
        name
        for name in names
        if name.startswith("xl/worksheets/")
        and name.endswith(".xml")
        and not name.endswith(".rels")
    )
    return others[0] if others else None


def _parse_shared_strings(xml_bytes: bytes) -> List[str]:
    """Concatenate <t> runs inside each <si>, skipping phonetic <rPh>."""
    root = ET.fromstring(xml_bytes)
    out: List[str] = []
    for si in root:
        if _local(si.tag) != "si":
            continue
        parts: List[str] = []
        for child in si:
            ctag = _local(child.tag)
            if ctag == "t":
                parts.append(child.text or "")
            elif ctag == "r":
                for t in child:
                    if _local(t.tag) == "t":
                        parts.append(t.text or "")
                        break
        out.append("".join(parts))
    return out


def _ref_col(ref: Optional[str]) -> Optional[int]:
    """'B3' -> 1 (0-based column index); None when no letters."""
    if not ref:
        return None
    m = re.match(r"[A-Za-z]+", ref)
    if not m:
        return None
    n = 0
    for ch in m.group(0).upper():
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def _cell_text(cell: ET.Element, shared: List[str]) -> str:
    t = cell.get("t")
    if t == "inlineStr":
        return "".join(
            node.text or ""
            for node in cell.iter()
            if _local(node.tag) == "t"
        )
    v = None
    for child in cell:
        ctag = _local(child.tag)
        if ctag == "v":
            v = child.text or ""
            break
        if ctag == "is":  # inline string without t="inlineStr"
            return "".join(
                node.text or ""
                for node in child.iter()
                if _local(node.tag) == "t"
            )
    if v is None:
        return ""
    if t == "s":
        try:
            idx = int(v)
        except ValueError:
            return ""
        return shared[idx] if 0 <= idx < len(shared) else ""
    if t == "b":
        return "TRUE" if v.strip() == "1" else "FALSE"
    return v  # numeric (no t / t="n"), t="str" formula result, dates, ...


def _parse_sheet(xml_bytes: bytes, shared: List[str]):
    """-> (rows, row_numbers); skips fully blank rows, pads sparse cells."""
    root = ET.fromstring(xml_bytes)
    rows: List[List[str]] = []
    row_numbers: List[int] = []
    prev_rn = 0
    for row_el in root.iter():
        if _local(row_el.tag) != "row":
            continue
        r = row_el.get("r")
        rn = int(r) if r and r.isdigit() else prev_rn + 1
        prev_rn = rn

        cells = {}
        expected = 0
        for c in row_el:
            if _local(c.tag) != "c":
                continue
            col = _ref_col(c.get("r"))
            if col is None:
                col = expected
            expected = col + 1
            cells[col] = _cell_text(c, shared)

        n = max(cells) + 1 if cells else 0
        text_row = [cells.get(i, "") for i in range(n)]
        if any(cell.strip() for cell in text_row):
            rows.append(text_row)
            row_numbers.append(rn)
    return rows, row_numbers


def _load_xlsx(path: str, data: bytes) -> dict:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise TableError(f"{path}: not a valid XLSX (zip) file: {exc}") from exc
    try:
        with zf:
            names = set(zf.namelist())
            sheet = _find_first_sheet(names)
            if sheet is None:
                raise TableError(f"{path}: no worksheet found in XLSX (xl/worksheets/*.xml)")
            shared: List[str] = []
            if "xl/sharedStrings.xml" in names:
                shared = _parse_shared_strings(zf.read("xl/sharedStrings.xml"))
            rows, row_numbers = _parse_sheet(zf.read(sheet), shared)
    except TableError:
        raise
    except (zipfile.BadZipFile, ET.ParseError, KeyError, OSError) as exc:
        raise TableError(f"{path}: XLSX 解析失败: {exc}") from exc
    return _finalize_table(path, "xlsx", rows, row_numbers)


# --------------------------------------------------------------------------
# load_table entry point
# --------------------------------------------------------------------------

def load_table(path: str) -> dict:
    """Read CSV/TSV/JSON/XLSX -> {"kind", "headers", "rows"} (+ provenance).

    See the module docstring for the exact rules (delimiter sniffing,
    header detection, encoding fallbacks, first-sheet-only XLSX).
    """
    if not isinstance(path, str) or not path:
        raise TableError("path must be a non-empty string")
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".csv", ".tsv", ".tab", ".json", ".xlsx"):
        raise TableError(
            f"{path}: unsupported table type {ext or '(no extension)'} "
            "(supported: .csv/.tsv/.tab/.json/.xlsx)"
        )
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError as exc:
        raise TableError(f"{path}: cannot read file: {exc}") from exc

    if ext in (".csv", ".tsv", ".tab"):
        canonical = "\t" if ext in (".tsv", ".tab") else ","
        return _load_delimited(path, data, canonical)
    if ext == ".json":
        return _load_json(path, data)
    return _load_xlsx(path, data)


# --------------------------------------------------------------------------
# extract_series
# --------------------------------------------------------------------------

def _resolve_column(table: dict, col: Union[str, int], role: str) -> int:
    headers = table["headers"]
    path = table.get("_path", "<table>")

    if isinstance(col, int) and not isinstance(col, bool):
        if not 0 <= col < len(headers):
            raise TableError(
                f"{path}: {role} column number {col} out of range "
                f"0..{len(headers) - 1}"
            )
        return col

    if isinstance(col, str):
        target = col.strip().casefold()
        for i, header in enumerate(headers):
            if str(header).strip().casefold() == target:
                return i
        # Fallback: a numeric string is accepted as a 0-based column number.
        try:
            idx = int(col.strip())
        except ValueError:
            idx = None
        if idx is not None and 0 <= idx < len(headers):
            return idx
        raise TableError(
            f"{path}: cannot find {role} column {col!r} "
            f"(available headers: {list(headers)})"
        )

    raise TableError(
        f"{path}: invalid {role} column spec {col!r} "
        "(expected a header name or a 0-based column number)"
    )


def extract_series(
    table: dict,
    category_col: Union[str, int],
    value_col: Union[str, int],
    error_col: Union[str, int, None] = None,
    lower_col: Union[str, int, None] = None,
    upper_col: Union[str, int, None] = None,
) -> list:
    """Extract chart points from a ``load_table`` dict; see module docstring.

    ``error_col``: symmetric ± error.  ``lower_col``/``upper_col``: absolute
    confidence-interval bounds (asymmetric CI support).

    ``line_no``: file line number of the data row (CSV/TSV), worksheet row
    number (XLSX), 0-based record index (JSON).  ``cell`` uses Excel-style
    1-based row numbers (JSON: index + 1; elsewhere: the source row).
    """
    if not isinstance(table, dict) or "headers" not in table or "rows" not in table:
        raise TableError("table must be a load_table() dict with 'headers' and 'rows'")

    headers = table["headers"]
    rows = table["rows"]
    ncols = len(headers)

    cat_idx = _resolve_column(table, category_col, "category")
    val_idx = _resolve_column(table, value_col, "value")
    err_idx = _resolve_column(table, error_col, "error") if error_col is not None else None
    lo_idx = _resolve_column(table, lower_col, "lower") if lower_col is not None else None
    up_idx = _resolve_column(table, upper_col, "upper") if upper_col is not None else None

    kind = table.get("kind", "")
    header_row = bool(table.get("_header_row", False))
    row_numbers = table.get("_row_numbers")
    if row_numbers is None:  # plain dict without provenance keys
        row_numbers = [i + (2 if header_row else 1) for i in range(len(rows))]

    series = []
    val_letter = _col_letter(val_idx)
    for i, row in enumerate(rows):
        cells = list(row) + [""] * (ncols - len(row))

        label = str(cells[cat_idx]).strip()
        if not label:
            label = f"row{i + 1}"

        raw = str(cells[val_idx])
        value, reason = _parse_value(raw)

        error = None
        if err_idx is not None:
            error = _parse_error(str(cells[err_idx]))
        lower, upper = None, None
        if lo_idx is not None:
            lower, _ = _parse_value(str(cells[lo_idx]))
        if up_idx is not None:
            upper, _ = _parse_value(str(cells[up_idx]))

        line_no = int(row_numbers[i]) if i < len(row_numbers) else (i + (2 if header_row else 1))
        row_no = line_no if kind != "json" else i + 1

        series.append(
            {
                "label": label,
                "value": value,
                "error": error,
                "lower": lower,
                "upper": upper,
                "cell": f"{val_letter}{row_no}",
                "line_no": line_no,
                "raw": raw,
                "reason": reason,
            }
        )
    return series


# --------------------------------------------------------------------------
# verify_chart
# --------------------------------------------------------------------------

def verify_chart(
    series: list,
    drawn_values: list,
    tol: float = 1e-9,
) -> dict:
    """Machine-check rendered values against the source series by index.

    Consistent iff ``abs(drawn - value) <= tol * max(1, abs(value))``.
    A source point with ``value=None`` is consistent only with a missing
    drawn value (``None``); a number drawn for it is a mismatch.  Length
    mismatches are reported: a missing drawn value for a real source
    value appears as ``"drawn": None`` (the only case where that field is
    not a float), and drawn entries beyond the series length are reported
    with ``"source": None``.
    """
    mismatches = []
    n = max(len(series), len(drawn_values))
    for i in range(n):
        point = series[i] if i < len(series) else None
        drawn = drawn_values[i] if i < len(drawn_values) else None

        if point is None:
            # More drawn values than source points: the excess cannot be verified.
            mismatches.append(
                {"index": i, "label": "", "source": None, "drawn": drawn, "cell": ""}
            )
            continue
        source = point.get("value")
        if source is None:
            if drawn is None:
                continue  # unparseable source AND nothing drawn -> consistent
            mismatches.append(
                {
                    "index": i,
                    "label": point.get("label", ""),
                    "source": None,
                    "drawn": drawn,
                    "cell": point.get("cell", ""),
                }
            )
            continue
        if drawn is None:
            # A real source value the renderer did not draw.
            mismatches.append(
                {
                    "index": i,
                    "label": point.get("label", ""),
                    "source": source,
                    "drawn": None,
                    "cell": point.get("cell", ""),
                }
            )
            continue
        if not isinstance(drawn, (int, float)) or math.isnan(float(drawn)):
            mismatches.append(
                {
                    "index": i,
                    "label": point.get("label", ""),
                    "source": source,
                    "drawn": drawn,
                    "cell": point.get("cell", ""),
                }
            )
            continue
        if abs(drawn - source) <= tol * max(1.0, abs(source)):
            continue
        mismatches.append(
            {
                "index": i,
                "label": point.get("label", ""),
                "source": source,
                "drawn": drawn,
                "cell": point.get("cell", ""),
            }
        )
    return {"ok": not mismatches, "mismatches": mismatches}
