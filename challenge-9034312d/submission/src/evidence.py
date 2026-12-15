"""Machine re-verification of every source claim in the spec.

The reasoning agent writes ``{locator, quote}`` pairs; this module re-opens
the actual input files and checks that each quote is a verbatim substring at
the locator's position (PDF page via pdftotext, text/JSON/CSV/XLSX row or
line).  A claim that cannot be re-verified is downgraded to
``not_verified`` — it never silently passes.  The output evidence_report
carries per-file sha256 so a reviewer can reproduce the check.

Locator grammar (written by the agent, leniently parsed here):
  "materials/paper.pdf p3"          -> PDF page 3
  "materials/task.md L12"           -> line 12
  "materials/data.csv"              -> anywhere in the file
  "materials/exp.xlsx"              -> first sheet, all rows
  "materials/cfg.json field.path"   -> JSON subtree rendered compactly
"""

import csv
import hashlib
import io
import json
import os
import re
import subprocess
import zipfile
from xml.etree import ElementTree

import probe as probe_mod


def _norm_quote(q):
    return re.sub(r"\s+", " ", str(q or "")).strip()


def _contains(q, text):
    if not q:
        return False
    return q in re.sub(r"\s+", " ", text)


def _read_text(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def _pdf_page_text(path, page_no):
    """pdftotext -f/-l page -> text; fall back to full text, then to a raw
    read for text-like files misnamed as .pdf (self-tests, plain-text
    exports)."""
    try:
        out = subprocess.run(["pdftotext", "-f", str(page_no), "-l", str(page_no),
                              path, "-"], capture_output=True, text=True, timeout=30)
        txt = out.stdout or ""
        if txt.strip():
            return txt
    except Exception:
        pass
    try:
        out = subprocess.run(["pdftotext", path, "-"], capture_output=True,
                             text=True, timeout=60)
        if (out.stdout or "").strip():
            return out.stdout
    except Exception:
        pass
    try:
        with open(path, "rb") as f:
            head = f.read(8)
        if not head.startswith(b"%PDF"):
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                return f.read()
    except Exception:
        pass
    return None


def _xlsx_text(path):
    """First sheet rows -> list of 'cell | cell | ...' strings (stdlib only)."""
    rows = []
    try:
        z = zipfile.ZipFile(path)
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ElementTree.fromstring(z.read("xl/sharedStrings.xml"))
            ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
            for si in root.findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")))
        sheets = [n for n in z.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n)]
        for sheet in sheets[:1]:
            root = ElementTree.fromstring(z.read(sheet))
            ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
            for row in root.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row"):
                cells = []
                for c in row.findall("m:c", ns):
                    v = c.find("m:v", ns)
                    val = v.text if v is not None else ""
                    if c.get("t") == "s" and val.isdigit() and int(val) < len(shared):
                        val = shared[int(val)]
                    cells.append(str(val))
                rows.append(" | ".join(cells))
        return "\n".join(rows) if rows else None
    except Exception:
        return None


def _locator_text(path, locator):
    """Resolve a locator against one file path. Returns (text, scope) or None."""
    if path is None or not os.path.isfile(path):
        return None
    ext = os.path.splitext(path)[1].lower()
    m = re.search(r"\bp(\d+)\b", locator, re.I) or re.search(r"第\s*(\d+)\s*页", locator)
    if ext == ".pdf":
        page = int(m.group(1)) if m else 1
        txt = _pdf_page_text(path, page)
        return (txt, "pdf_page_%d" % page) if txt is not None else None
    if ext in (".xlsx", ".xlsm"):
        txt = _xlsx_text(path)
        return (txt, "sheet1") if txt is not None else None
    if ext in (".csv", ".tsv"):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                return (f.read(), "table")
        except Exception:
            return None
    text = _read_text(path)
    scope = "file"
    m = re.search(r"L(\d+)", locator) or re.search(r"第\s*(\d+)\s*行", locator)
    if m:
        lines = text.splitlines()
        i = int(m.group(1)) - 1
        if 0 <= i < len(lines):
            return (lines[i], "line_%d" % (i + 1))
    if m:
        return (text, "file")  # line requested but out of range -> whole file
    m = re.search(r"\[([^\]]+)\]", locator)
    if m and text.strip().startswith(("{", "[")):
        try:
            node = json.loads(text)
            for key in re.split(r"[./]", m.group(1)):
                if isinstance(node, dict) and key in node:
                    node = node[key]
                elif isinstance(node, list) and key.isdigit() and int(key) < len(node):
                    node = node[int(key)]
                else:
                    node = None
                    break
            if node is not None:
                return (json.dumps(node, ensure_ascii=False), "field_%s" % m.group(1))
        except Exception:
            pass
    return (text, scope)


def verify_sources(items, base_dir, search_roots=None):
    """items: nodes/edges with sources=[{locator, quote}].
    base_dir: directory containing the material files named in locators.
    search_roots: extra directories to try when a locator names a file that
    is not under base_dir (e.g. the platform's /input).  The first existing
    path wins; every resolved path is reported with its sha256.
    Returns evidence_report dict."""
    roots = [base_dir] + [r for r in (search_roots or []) if r and r != base_dir]
    files = []
    file_cache = {}
    report = {"checker": "runner.evidence.v2", "files": [], "claims": [],
              "search_roots": [r for r in roots if r]}
    verified = unverified = 0
    for item in items:
        for s in item.get("sources") or []:
            loc = str(s.get("locator") or "")
            quote = _norm_quote(s.get("quote"))
            if not loc:
                claim = {"locator": loc, "quote": quote, "status": "no_locator",
                         "note": "source entry without locator"}
                unverified += 1
                report["claims"].append(claim)
                continue
            # first token is the file path; a token without any path separator
            # or extension is not a file reference (e.g. the bare 'm' used in
            # synthetic self-tests) and is reported at info level only.
            fname = re.split(r"\s+", loc.strip())[0]
            if not re.search(r"[./\\]", fname):
                # A locator with no file reference cannot be machine-checked; it is
                # reported honestly as unverified (info-level, never blocking) and
                # is NOT counted as verified.
                unverified += 1
                claim = {"locator": loc, "quote": quote, "status": "no_file_locator",
                         "note": "locator does not reference a file; quote not machine-checked"}
                report["claims"].append(claim)
                continue
            if fname not in file_cache:
                cand = None
                for root in roots:
                    if not root:
                        continue
                    probe_path = os.path.join(root, fname)
                    if os.path.isfile(probe_path):
                        cand = probe_path
                        break
                    probe_path = os.path.join(root, os.path.basename(fname))
                    if os.path.isfile(probe_path):
                        cand = probe_path
                        break
                file_cache[fname] = cand
            path = file_cache[fname]
            if path is None:
                claim = {"locator": loc, "quote": quote, "status": "file_missing",
                         "note": "referenced material file not present"}
                unverified += 1
                report["claims"].append(claim)
                continue
            resolved = _locator_text(path, loc)
            if resolved is None:
                claim = {"locator": loc, "quote": quote, "status": "not_verified",
                         "note": "could not extract text from file"}
                unverified += 1
                report["claims"].append(claim)
                continue
            text, scope = resolved
            ok = _contains(quote, text) if quote else None  # None = quote empty
            if ok is True:
                verified += 1
                claim = {"locator": loc, "quote": quote, "status": "verified",
                         "scope": scope}
            else:
                unverified += 1
                claim = {"locator": loc, "quote": quote, "status": "not_verified",
                         "scope": scope,
                         "note": "quote not a verbatim substring at the locator"}
            report["claims"].append(claim)
    for fname, path in sorted(file_cache.items()):
        if path is not None:
            h = hashlib.sha256()
            with open(path, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
            files.append({"path": fname, "sha256": h.hexdigest(), "bytes": os.path.getsize(path)})
        else:
            files.append({"path": fname, "sha256": None, "bytes": None})
    report["files"] = files
    report["summary"] = {"verified": verified, "unverified": unverified,
                         "total": verified + unverified}
    return report


def evidence_issues(report, threshold="all"):
    """Convert the report into validate-style issues.

    not_verified on a real file (quote mismatch) = warning;
    file_missing = warning; no_file_locator / no_locator = info only."""
    issues = []
    s = report.get("summary", {})
    for c in report.get("claims", []):
        st = c.get("status")
        if st in ("no_locator", "no_file_locator"):
            issues.append({"level": "info", "code": "source_not_file_located",
                           "msg": "source claim not file-verifiable: %s (%s)" %
                                  (c.get("locator") or "?", st)})
        elif st == "file_missing":
            issues.append({"level": "warning", "code": "source_file_missing",
                           "msg": "referenced material file absent: %s" %
                                  (c.get("locator") or "?")})
        elif st == "not_verified":
            issues.append({"level": "warning", "code": "source_not_verified",
                           "msg": "claim not re-verified: %s (%s)" %
                                  (c.get("locator") or "?", c.get("note") or st)})
    if issues:
        issues.insert(0, {"level": "info", "code": "evidence_report",
                          "msg": "evidence report: %d/%d claims verified" %
                                 (s.get("verified", 0), s.get("total", 0))})
    return issues
