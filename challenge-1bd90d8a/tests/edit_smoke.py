"""Standalone smoke tests for figskill.edit (stdlib only, no network).

Run:  python3 tests/edit_smoke.py   (from the repository root)
Covers: exact replace_all_text with byte-verification of untouched elements,
set_fill via data-series, not_applied on missing text (edited.svg equivalent
to input), natural-language spec parsing, the file pipeline, and run-to-run
determinism.
"""

from __future__ import annotations

import re
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "submission"))

from figskill.edit import (  # noqa: E402
    apply_edits,
    canonical_element_bytes,
    parse_edit_spec,
    run_edit_pipeline,
)

SVG = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" '
    '"http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd">\n'
    '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="120">\n'
    '  <text x="10" y="20" font-family="sans-serif" font-size="12">WT</text>\n'
    '  <text x="10" y="40">KO</text>\n'
    '  <text x="10" y="60" data-role="label" font-size="10">Ctrl</text>\n'
    '  <g data-series="KO">\n'
    '    <rect x="10" y="80" width="20" height="10" fill="#1f77b4"/>\n'
    '    <path d="M10 90 L20 90"/>\n'
    '  </g>\n'
    '</svg>\n'
)

RECORD_KEYS = {
    "before_sha256", "after_sha256", "edits_applied", "untouched_verified",
    "untouched_count", "changed_paths", "renderer_used", "input_notes",
    "preserved_fraction", "geometry_invariant", "unauthorized_changes",
}


def _strip_prolog(text):
    return re.split(r"(?=<svg)", text, 2)[-1].strip()


def _canon_elements(text):
    root = ET.fromstring(_strip_prolog(text))
    return [canonical_element_bytes(e) for e in root.iter()]


def _texts(text):
    root = ET.fromstring(_strip_prolog(text))
    return [e.text.strip() for e in root.iter()
            if isinstance(e.tag, str) and (e.text or "").strip()]


def _check_record(record):
    assert set(record) == RECORD_KEYS, sorted(record)
    assert isinstance(record["untouched_verified"], bool)
    return record


def test_replace_all(tmp):
    spec = {"edits": [{"op": "replace_all_text", "match": "WT", "replacement": "野生型"}]}
    record = _check_record(apply_edits(SVG, spec, tmp))
    entry = record["edits_applied"][0]
    assert entry["status"] == "applied" and entry["reason"] == ""
    assert entry["target_paths"] == ["/svg[0]/text[0]"]
    assert record["untouched_verified"] is True
    assert record["untouched_count"] == 6
    assert record["changed_paths"] == ["/svg[0]/text[0]"]
    out = (tmp / "edited.svg").read_text(encoding="utf-8")
    assert out.startswith('<?xml version="1.0" encoding="UTF-8"?>')
    assert "<!DOCTYPE svg PUBLIC" in out and 'xmlns="http://www.w3.org/2000/svg"' in out
    assert "野生型" in out and _texts(out) == ["野生型", "KO", "Ctrl"]
    before, after = _canon_elements(SVG), _canon_elements(out)
    assert len(before) == len(after) == 7
    diff = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
    assert diff == [1]
    assert before[2] == after[2] and before[3] == after[3]  # KO/Ctrl untouched


def test_set_fill(tmp):
    spec = {"edits": [{"op": "set_fill", "series": "KO", "color": "#d62728"}]}
    record = _check_record(apply_edits(SVG, spec, tmp))
    entry = record["edits_applied"][0]
    assert entry["status"] == "applied"
    assert entry["target_paths"] == ["/svg[0]/g[0]"]
    assert record["untouched_verified"] is True
    root = ET.fromstring(_strip_prolog((tmp / "edited.svg").read_text(encoding="utf-8")))
    found = [e for e in root.iter()
             if isinstance(e.tag, str) and e.attrib.get("data-series") == "KO"]
    assert len(found) == 1 and found[0].attrib.get("fill") == "#d62728"


def test_no_match(tmp):
    spec = {"edits": [{"op": "replace_all_text", "match": "NOPE", "replacement": "X"}]}
    record = _check_record(apply_edits(SVG, spec, tmp))
    entry = record["edits_applied"][0]
    assert entry["status"] == "not_applied" and entry["reason"] == "no_exact_match"
    assert entry["target_paths"] == [] and record["changed_paths"] == []
    assert record["untouched_verified"] is True and record["untouched_count"] == 7
    assert record["before_sha256"] == record["after_sha256"]
    out = (tmp / "edited.svg").read_text(encoding="utf-8")
    assert _canon_elements(out) == _canon_elements(SVG)


def test_parse_spec():
    spec = parse_edit_spec("把 WT 改为 野生型，KO 的颜色改为 红色", SVG)
    assert len(spec["edits"]) >= 2
    ops = [(e["op"], e.get("match"), e.get("series")) for e in spec["edits"]]
    assert ("replace_all_text", "WT", None) in ops
    assert ("set_fill", None, "KO") in ops
    fill = [e for e in spec["edits"] if e["op"] == "set_fill"][0]
    assert fill["color"] == "#d62728"
    ren = parse_edit_spec('rename KO to 敲除', SVG)
    assert ren["edits"] == [{"op": "replace_all_text", "match": "KO", "replacement": "敲除"}]
    clr = parse_edit_spec("把 KO 改为 红色", SVG)  # bare color word -> set_fill
    assert clr["edits"] == [{"op": "set_fill", "series": "KO", "color": "#d62728"}]
    assert parse_edit_spec("画个圈圈", SVG)["edits"] == []
    missing = parse_edit_spec("把 XYZ 改为 ABC", SVG)
    assert missing["edits"] == [] and any("dropped" in n for n in missing["notes"])


def test_pipeline_determinism(tmp):
    tmp.mkdir(parents=True, exist_ok=True)
    svg_file = tmp / "input.svg"
    svg_file.write_text(SVG, encoding="utf-8")
    rec1 = _check_record(run_edit_pipeline(str(svg_file), "把 WT 改为 野生型", tmp / "run1"))
    assert [e["status"] for e in rec1["edits_applied"]] == ["applied"]
    assert (tmp / "run1" / "edited.svg").exists()
    assert (tmp / "run1" / "edit_record.json").exists()
    rec2 = _check_record(run_edit_pipeline(str(svg_file), "把 WT 改为 野生型", tmp / "run2"))
    assert rec1["before_sha256"] == rec2["before_sha256"]
    assert rec1["after_sha256"] == rec2["after_sha256"]
    assert rec1 == rec2  # byte-identical across runs
    assert (tmp / "run1" / "edited.svg").read_bytes() == (tmp / "run2" / "edited.svg").read_bytes()
    assert ((tmp / "run1" / "edit_record.json").read_bytes()
            == (tmp / "run2" / "edit_record.json").read_bytes())


def main():
    with tempfile.TemporaryDirectory(prefix="figskill-edit-smoke-") as tmp:
        base = Path(tmp)
        test_replace_all(base / "a")
        test_set_fill(base / "b")
        test_no_match(base / "c")
        test_parse_spec()
        test_pipeline_determinism(base / "d")
    print("edit smoke: OK")


if __name__ == "__main__":
    main()