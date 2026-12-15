"""Minimal, deterministic PPTX (Office Open XML) slide-deck writer.

No third-party library is allowed at submission runtime (published package
constraints forbid shipping python-pptx), so this module hand-writes the OOXML
package a PowerPoint slide deck consists of: a slide with title, editable text
boxes and the rendered figure, plus a native data table (editable cells) and
the SVG source embedded as a media part for vector re-import (PowerPoint 2016+
imports SVG pictures).  Entries are zipped in sorted order with a fixed
timestamp so identical inputs produce byte-identical decks (reproducibility).
"""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import List, Optional

_XML_ESCAPES = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}


def _esc(text) -> str:
    return "".join(_XML_ESCAPES.get(c, c) for c in str(text))


def _slide_xml(title: str, caption: str, table: Optional[dict],
                pic_aspect: float = 1.6) -> str:
    rows_xml = []
    if table:
        rows = table.get("rows") or []
        header = [str(h) for h in (table.get("header") or [])]
        if header:
            cells = "".join(
                "<a:tc><a:txBody><a:bodyPr/><a:lstStyle/><a:p>"
                f"<a:r><a:t>{_esc(h)}</a:t></a:r></a:p></a:txBody></a:tc>"
                for h in header)
            rows_xml.append(f"<a:tr h='342900'>{cells}</a:tr>")
        for row in rows:
            cells = "".join(
                "<a:tc><a:txBody><a:bodyPr/><a:lstStyle/><a:p>"
                f"<a:r><a:t>{_esc(c)}</a:t></a:r></a:p></a:txBody></a:tc>"
                for c in row)
            rows_xml.append(f"<a:tr h='285750'>{cells}</a:tr>")
    tbl_xml = ""
    if rows_xml:
        ncol = len(table.get("header") or []) or max((len(r) for r in rows_xml), default=1)
        ncol = max(ncol, 1)
        grid = "".join(f'<a:gridCol w="{int(914400 * 6.5 / ncol)}"/>' for _ in range(ncol))
        tbl_xml = (
            "<p:graphicFrame><a:graphic><a:graphicData uri='http://schemas.openxmlformats.org/"
            "drawingml/2006/table'><a:tbl>"
            f"<a:tblPr firstRow='1' bandRow='0'><a:tableStyleId>{{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}}</a:tableStyleId></a:tblPr>"
            f"<a:tblGrid>{grid}</a:tblGrid>"
            + "".join(rows_xml) +
            "</a:tbl></a:graphicData></a:graphic>"
            "<a:xfrm><a:off x='457200' y='3429000'/><a:ext cx='5943600' cy='1500000'/></a:xfrm>"
            "</p:graphicFrame>"
        )
    caption_txt = _esc(caption)
    pic_cx = 11000000
    pic_cy = int(pic_cx / max(pic_aspect, 0.3)) if pic_aspect else 4000000
    pic_cy = min(pic_cy, 6200000)
    return f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
       xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
       xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:cSld><p:spTree>
    <p:nvGrpSpPr><p:cNvPr id="1" name="deck"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
    <p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>
    <p:sp>
      <p:nvSpPr><p:cNvPr id="2" name="Title"/><p:cNvSpPr/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
      <p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p>
        <a:r><a:rPr lang="zh-CN" dirty="0"/><a:t>{_esc(title)}</a:t></a:r>
      </a:p></p:txBody>
    </p:sp>
    <p:pic>
      <p:nvPicPr><p:cNvPr id="3" name="Figure"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr>
      <p:blipFill><a:blip r:embed="rId2"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>
      <p:spPr><a:xfrm><a:off x="457200" y="822960"/><a:ext cx="{pic_cx}" cy="{pic_cy}"/></a:xfrm></p:spPr>
    </p:pic>
    <p:sp>
      <p:nvSpPr><p:cNvPr id="4" name="Caption"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>
      <p:spPr/>
      <p:txBody><a:bodyPr wrap="square"/><a:lstStyle/><a:p>
        <a:r><a:rPr lang="zh-CN" sz="1000" dirty="0"/><a:t>{caption_txt}</a:t></a:r>
      </a:p></p:txBody>
    </p:sp>
    {tbl_xml}
  </p:spTree></p:cSld>
  <p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
</p:sld>"""


_PRES_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
 xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
 <p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>
 <p:sldIdLst><p:sldId id="256" r:id="rId2"/></p:sldIdLst>
 <p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/>
 <p:defaultTextStyle/>
</p:presentation>"""

_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
 <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
 <Default Extension="xml" ContentType="application/xml"/>
 <Default Extension="png" ContentType="image/png"/>
 <Default Extension="svg" ContentType="image/svg+xml"/>
 <Override PartName="/ppt/presentation.xml"
   ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>
 <Override PartName="/ppt/slideMasters/slideMaster1.xml"
   ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>
 <Override PartName="/ppt/slides/slide1.xml"
   ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>
</Types>"""

_ROOT_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
 <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>
</Relationships>"""

_PRES_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
 <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>
 <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/>
</Relationships>"""

_SLIDE_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
 <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>
 <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/image1.png"/>
</Relationships>"""

_MASTER_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
 xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
 <p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name="m"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
 <p:grpSpPr/><p:sp><p:nvSpPr><p:cNvPr id="2" name="Title Placeholder 1"/><p:cNvSpPr/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
 <p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="zh-CN"/></a:p></p:txBody></p:sp></p:spTree></p:cSld>
 <p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3"
  accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>
 <p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>
</p:sldMaster>"""

_MASTER_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
 <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>
</Relationships>"""

_LAYOUT_XML = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
 xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="titleOnly"
 preserve="1">
 <p:cSld name="Title Only"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name="l"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
 <p:grpSpPr/><p:sp><p:nvSpPr><p:cNvPr id="2" name="Title 1"/><p:cNvSpPr/><p:nvPr><p:ph type="title"/></p:nvPr></p:nvSpPr>
 <p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:endParaRPr lang="zh-CN"/></a:p></p:txBody></p:sp></p:spTree></p:cSld>
 <p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
</p:sldLayout>"""


def build_pptx(out_path, title: str, caption: str, png_path: Path,
               svg_path: Optional[Path] = None, table: Optional[dict] = None) -> Path:
    """Write a minimal editable PPTX. Returns the written path.

    Zips all parts in sorted order with a fixed 1980 timestamp so the same
    inputs yield byte-identical decks.
    """
    out_path = Path(out_path)
    pic_aspect = 1.6
    if png_path and png_path.exists():
        try:
            from PIL import Image
            with Image.open(png_path) as im:
                w, h = im.size
                if h:
                    pic_aspect = w / h
        except Exception:
            pass
    parts: dict = {
        "[Content_Types].xml": _CONTENT_TYPES,
        "_rels/.rels": _ROOT_RELS,
        "ppt/presentation.xml": _PRES_XML,
        "ppt/_rels/presentation.xml.rels": _PRES_RELS,
        "ppt/slideMasters/slideMaster1.xml": _MASTER_XML,
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": _MASTER_RELS,
        "ppt/slideLayouts/slideLayout1.xml": _LAYOUT_XML,
        "ppt/slides/slide1.xml": _slide_xml(title, caption, table, pic_aspect),
        "ppt/slides/_rels/slide1.xml.rels": _SLIDE_RELS,
    }
    binaries: dict = {}
    if png_path and png_path.exists():
        binaries["ppt/media/image1.png"] = png_path.read_bytes()
    if svg_path and Path(svg_path).exists():
        binaries["ppt/media/image2.svg"] = Path(svg_path).read_bytes()
        parts["ppt/slides/_rels/slide1.xml.rels"] = _SLIDE_RELS.replace(
            "</Relationships>",
            '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/'
            '2006/relationships/image" Target="../media/image2.svg"/></Relationships>')

    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(parts):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, parts[name].encode("utf-8"))
        for name in sorted(binaries):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, binaries[name])
    return out_path


def audit_pptx(path: Path) -> dict:
    """Validate a deck produced above: zip integrity + required parts."""
    ok = True
    names: List[str] = []
    has_text = False
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            for required in ("[Content_Types].xml", "ppt/presentation.xml",
                             "ppt/slides/slide1.xml", "ppt/media/image1.png"):
                if required not in names:
                    ok = False
                    break
            slide = z.read("ppt/slides/slide1.xml").decode("utf-8", "replace")
            has_text = "<a:t>" in slide
    except Exception:
        ok = False
    return {"valid": bool(ok), "has_slide_text": bool(has_text),
            "parts": sorted(names)}