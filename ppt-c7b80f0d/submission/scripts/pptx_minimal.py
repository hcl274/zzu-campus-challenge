#!/usr/bin/env python3
"""Stdlib-only minimal PPTX builder (fallback when python-pptx is unavailable).

Produces a valid, editable .pptx from a deck_spec.json using only the standard
library (zipfile + hand-written OOXML). Slides use absolutely-positioned native
text boxes (no placeholders), so the master/layout can stay minimal. Speaker
notes go into real notesSlide parts. Images are embedded as native pictures;
tables are rendered as text lines (native table XML is out of scope here).

This is a *fallback*: build_pptx.py prefers python-pptx and only calls this when
`import pptx` fails and no pip install is possible. It is deliberately minimal
and honest about what it can do.
"""
from __future__ import annotations

import argparse
import shutil
import zipfile
from pathlib import Path

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R_PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"

NS = {
    "a": A,
    "r": R,
    "p": P,
}

EMU_PER_IN = 914400


def _emu(v):
    return str(int(round(v * EMU_PER_IN)))


def _esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _run(text, size_pt=18, bold=False, color="262626"):
    sz = str(int(size_pt * 100))
    b = ' b="1"' if bold else ""
    return (f'<a:r><a:rPr lang="en-US" sz="{sz}"{b} dirty="0">'
            f'<a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'
            f'<a:latin typeface="Arial"/><a:ea typeface="Noto Sans CJK SC"/>'
            f'</a:rPr><a:t>{_esc(text)}</a:t></a:r>')


def _paragraph(text, size_pt=18, bold=False, color="262626", level=0,
               align=None, bullet=False):
    algn = f' algn="{align}"' if align else ""
    bpr = '<a:buNone/>'
    if bullet:
        bpr = '<a:buChar char="•"/>'
    lvl = f' lvl="{level}"' if level else ""
    return (f'<a:p{lvl}><a:pPr{algn} marL="{level * 342900}" indent="-342900">'
            f'{bpr}</a:pPr>{_run(text, size_pt, bold, color)}</a:p>')


def _textbox(x, y, w, h, paragraphs, shape_id):
    body = "".join(paragraphs)
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{shape_id}" name="TextBox {shape_id}"/>'
            f'<p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{_emu(x)}" y="{_emu(y)}"/>'
            f'<a:ext cx="{_emu(w)}" cy="{_emu(h)}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/>'
            f'<a:ln><a:noFill/></a:ln></p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square" rtlCol="0"/><a:lstStyle/>'
            f'<a:p><a:endParaRPr lang="en-US"/></a:p>{body}</p:txBody></p:sp>')


def _pic(x, y, w, h, rid, shape_id):
    return (f'<p:pic><p:nvPicPr><p:cNvPr id="{shape_id}" name="Picture {shape_id}"/>'
            f'<p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr><p:nvPr/></p:nvPicPr>'
            f'<p:blipFill><a:blip r:embed="{rid}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
            f'<p:spPr><a:xfrm><a:off x="{_emu(x)}" y="{_emu(y)}"/>'
            f'<a:ext cx="{_emu(w)}" cy="{_emu(h)}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>')


def _slide_xml(spec, media):
    """spec: dict with title, bullets, assets, table, source_line; media: (rid, ext)."""
    shapes = []
    sid = 2
    shapes.append(_textbox(0.5, 0.3, 12.33, 0.9,
                           [_paragraph(spec.get("title", ""), 28, True, "1A1A1A")], sid))
    sid += 1
    y = 1.6
    bullets = spec.get("bullets") or []
    if bullets:
        paras = [_paragraph(b.get("text", b) if isinstance(b, dict) else str(b),
                            18, False, "262626", level=0, bullet=True) for b in bullets]
        shapes.append(_textbox(0.5, y, 12.33, 4.4, paras, sid))
        sid += 1
    assets = spec.get("assets") or []
    n = len(assets)
    if n:
        cols = min(n, 2 if n > 1 else 1)
        rows = (n + cols - 1) // cols
        fw, fh = 12.33 / cols, 2.8 / rows
        for i, a in enumerate(assets):
            if a.get("rid") is None:
                continue
            r, c = divmod(i, cols)
            shapes.append(_pic(0.5 + c * fw, 5.2 + r * fh, fw - 0.1, fh - 0.15,
                               a["rid"], sid))
            sid += 1
            if a.get("caption"):
                shapes.append(_textbox(0.5 + c * fw, 5.2 + r * fh + fh - 0.32,
                                       fw, 0.28, [_paragraph(a["caption"], 10, False, "595959")], sid))
                sid += 1
    if spec.get("table"):
        t = spec["table"]
        lines = []
        if t.get("headers"):
            lines.append(" | ".join(t["headers"]))
        for row in t.get("rows", []):
            lines.append(" | ".join(str(c) for c in row))
        shapes.append(_textbox(0.5, y, 12.33, 4.4,
                               [_paragraph(l, 14, False, "262626") for l in lines], sid))
        sid += 1
    if spec.get("source_line"):
        shapes.append(_textbox(0.5, 7.0, 12.33, 0.25,
                               [_paragraph(spec["source_line"], 9, False, "808080")], sid))
        sid += 1
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<p:sld xmlns:a="{A}" xmlns:r="{R}" xmlns:p="{P}">'
            f'<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/>'
            f'<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr>'
            f'<a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            f'<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            f'{"".join(shapes)}</p:spTree></p:cSld>'
            f'<p:clrMapOvr><a:overrideClrMapping bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2"'
            f' accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4"'
            f' accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
            f'</p:clrMapOvr></p:sld>')


def _notes_xml(text):
    body = "".join(_paragraph(p, 14, False, "262626") for p in str(text).split("\n"))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<p:notes xmlns:a="{A}" xmlns:r="{R}" xmlns:p="{P}">'
            f'<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/>'
            f'<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr>'
            f'<a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            f'<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            f'<p:sp><p:nvSpPr><p:cNvPr id="2" name="Notes Placeholder 2"/>'
            f'<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
            f'<p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{_emu(0.5)}" y="{_emu(0.5)}"/>'
            f'<a:ext cx="{_emu(6.5)}" cy="{_emu(8.5)}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            f'<p:txBody><a:bodyPr/><a:lstStyle/>{body}</p:txBody></p:sp>'
            f'</p:spTree></p:cSld><p:clrMapOvr><a:overrideClrMapping bg1="lt1" tx1="dk1"'
            f' bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3"'
            f' accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink"'
            f' folHlink="folHlink"/></p:clrMapOvr></p:notes>')


def _master_xml():
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<p:sldMaster xmlns:a="{A}" xmlns:r="{R}" xmlns:p="{P}">'
            f'<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/>'
            f'<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr>'
            f'<a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            f'<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            f'</p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2"'
            f' accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4"'
            f' accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
            f'<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
            f'</p:sldMaster>')


def _layout_xml():
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<p:sldLayout xmlns:a="{A}" xmlns:r="{R}" xmlns:p="{P}">'
            f'<p:cSld name="Title and Content"><p:spTree><p:nvGrpSpPr>'
            f'<p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            f'<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            f'<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            f'</p:spTree></p:cSld><p:clrMapOvr><a:overrideClrMapping bg1="lt1" tx1="dk1"'
            f' bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3"'
            f' accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink"'
            f' folHlink="folHlink"/></p:clrMapOvr></p:sldLayout>')


def _theme_xml():
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<a:theme xmlns:a="{A}" name="Office"><a:themeElements>'
            f'<a:clrScheme name="Office"><a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1>'
            f'<a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1>'
            f'<a:dk2><a:srgbClr val="1F497D"/></a:dk2><a:lt2><a:srgbClr val="EEECE1"/></a:lt2>'
            f'<a:accent1><a:srgbClr val="2F5597"/></a:accent1>'
            f'<a:accent2><a:srgbClr val="C00000"/></a:accent2>'
            f'<a:accent3><a:srgbClr val="3B3B3B"/></a:accent3>'
            f'<a:accent4><a:srgbClr val="6E6E6E"/></a:accent4>'
            f'<a:accent5><a:srgbClr val="7F7F7F"/></a:accent5>'
            f'<a:accent6><a:srgbClr val="B4B4B4"/></a:accent6>'
            f'<a:hlink><a:srgbClr val="0000FF"/></a:hlink>'
            f'<a:folHlink><a:srgbClr val="800080"/></a:folHlink></a:clrScheme>'
            f'<a:fontScheme name="Office"><a:majorFont>'
            f'<a:latin typeface="Arial"/><a:ea typeface="Noto Sans CJK SC"/><a:cs typeface=""/>'
            f'</a:majorFont><a:minorFont>'
            f'<a:latin typeface="Arial"/><a:ea typeface="Noto Sans CJK SC"/><a:cs typeface=""/>'
            f'</a:minorFont></a:fontScheme>'
            f'<a:fmtScheme name="Office"><a:fillStyleLst><a:solidFill>'
            f'<a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
            f'<a:lnStyleLst><a:ln w="9525" cap="flat" cmpd="sng" algn="ctr"><a:solidFill>'
            f'<a:schemeClr val="phClr"/></a:solidFill><a:prstDash val="solid"/></a:ln></a:lnStyleLst>'
            f'<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
            f'<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
            f'</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>')


def _notes_master_xml():
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<p:notesMaster xmlns:a="{A}" xmlns:r="{R}" xmlns:p="{P}">'
            f'<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/>'
            f'<p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr>'
            f'<a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            f'<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            f'</p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2"'
            f' accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4"'
            f' accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/></p:notesMaster>')


def _static_part(name):
    if name == "presProps":
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<p:presentationPr xmlns:a="{A}" xmlns:r="{R}" xmlns:p="{P}"/>')
    if name == "viewProps":
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<p:viewPr xmlns:a="{A}" xmlns:r="{R}" xmlns:p="{P}">'
                f'<p:normalViewPr><p:restoredLeft sz="15620"/><p:restoredTop sz="94660"/>'
                f'</p:normalViewPr><p:slideViewPr><p:cSldViewPr>'
                f'<p:cViewPr varScale="1"><p:scale><a:sx n="100" d="100"/><a:sy n="100" d="100"/>'
                f'</p:scale><p:origin x="0" y="0"/></p:cViewPr><p:guideLst/></p:cSldViewPr>'
                f'</p:slideViewPr><p:notesTextViewPr><p:cViewPr><p:scale><a:sx n="100" d="100"/>'
                f'<a:sy n="100" d="100"/></p:scale><p:origin x="0" y="0"/></p:cViewPr>'
                f'</p:notesTextViewPr></p:viewPr>')
    if name == "tableStyles":
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<a:tblStyleLst xmlns:a="{A}"/>')
    if name == "core":
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"'
                ' xmlns:dc="http://purl.org/dc/elements/1.1/"'
                ' xmlns:dcterms="http://purl.org/dc/terms/"'
                ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
                '<dc:title>Academic Presentation</dc:title>'
                '<dcterms:created xsi:type="dcterms:W3CDTF">2026-01-01T00:00:00Z</dcterms:created>'
                '</cp:coreProperties>')
    if name == "app":
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
                '<Application>paper-to-academic-ppt</Application></Properties>')
    return ""


def _content_types(nslides):
    overrides = [
        ('/ppt/presentation.xml', 'application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml'),
        ('/ppt/slideMasters/slideMaster1.xml', 'application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml'),
        ('/ppt/slideLayouts/slideLayout1.xml', 'application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml'),
        ('/ppt/notesMasters/notesMaster1.xml', 'application/vnd.openxmlformats-officedocument.presentationml.notesMaster+xml'),
        ('/ppt/theme/theme1.xml', 'application/vnd.openxmlformats-officedocument.theme+xml'),
        ('/ppt/presProps.xml', 'application/vnd.openxmlformats-officedocument.presentationml.presProps+xml'),
        ('/ppt/viewProps.xml', 'application/vnd.openxmlformats-officedocument.presentationml.viewProps+xml'),
        ('/ppt/tableStyles.xml', 'application/vnd.openxmlformats-officedocument.presentationml.tableStyles+xml'),
        ('/docProps/core.xml', 'application/vnd.openxmlformats-package.core-properties+xml'),
        ('/docProps/app.xml', 'application/vnd.openxmlformats-officedocument.extended-properties+xml'),
    ]
    for i in range(1, nslides + 1):
        overrides.append((f'/ppt/slides/slide{i}.xml',
                          'application/vnd.openxmlformats-officedocument.presentationml.slide+xml'))
        overrides.append((f'/ppt/notesSlides/notesSlide{i}.xml',
                          'application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml'))
    parts = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
             f'<Types xmlns="{CT}">',
             '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
             '<Default Extension="xml" ContentType="application/xml"/>',
             '<Default Extension="png" ContentType="image/png"/>',
             '<Default Extension="jpeg" ContentType="image/jpeg"/>',
             '<Default Extension="jpg" ContentType="image/jpeg"/>']
    for pn, ct_ in overrides:
        parts.append(f'<Override PartName="{pn}" ContentType="{ct_}"/>')
    parts.append('</Types>')
    return "\n".join(parts)


def build_minimal(spec, assets_dir, out, theme=None):
    slides = spec.get("slides", [])
    n = len(slides)
    zf = zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED)

    # media mapping
    media_rid = {}
    for i, s in enumerate(slides):
        for a in s.get("assets") or []:
            path = a.get("file") or a.get("asset")
            if not path:
                continue
            if assets_dir and not Path(path).is_absolute():
                path = str(Path(assets_dir) / path)
            if not Path(path).exists():
                continue
            media_rid.setdefault(str(path), [])

    # ---- content types ----
    zf.writestr("[Content_Types].xml", _content_types(n))

    # ---- root rels ----
    zf.writestr("_rels/.rels", (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{R_PKG}">'
        f'<Relationship Id="rId1" Type="{R}/officeDocument" Target="ppt/presentation.xml"/>'
        f'<Relationship Id="rId2" Type="{R_PKG}/metadata/core-properties" Target="docProps/core.xml"/>'
        f'<Relationship Id="rId3" Type="{R}/extended-properties" Target="docProps/app.xml"/>'
        '</Relationships>'))

    # ---- presentation rels ----
    pres_rels = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
                 f'<Relationships xmlns="{R_PKG}">',
                 f'<Relationship Id="rId1" Type="{R}/slideMaster" Target="slideMasters/slideMaster1.xml"/>',
                 f'<Relationship Id="rId2" Type="{R}/notesMaster" Target="notesMasters/notesMaster1.xml"/>']
    rid = 3
    for i in range(1, n + 1):
        pres_rels.append(f'<Relationship Id="rId{rid}" Type="{R}/slide" Target="slides/slide{i}.xml"/>')
        rid += 1
    theme_rid = rid
    pres_rels.append(f'<Relationship Id="rId{rid}" Type="{R}/theme" Target="theme/theme1.xml"/>')
    rid += 1
    pres_rels.append(f'<Relationship Id="rId{rid}" Type="{R}/presProps" Target="presProps.xml"/>')
    rid += 1
    pres_rels.append(f'<Relationship Id="rId{rid}" Type="{R}/viewProps" Target="viewProps.xml"/>')
    rid += 1
    pres_rels.append(f'<Relationship Id="rId{rid}" Type="{R}/tableStyles" Target="tableStyles.xml"/>')
    pres_rels.append('</Relationships>')
    zf.writestr("ppt/_rels/presentation.xml.rels", "\n".join(pres_rels))

    # ---- presentation.xml ----
    sldids = "".join(f'<p:sldId id="{255 + i}" r:id="rId{3 + i}"/>' for i in range(n))
    zf.writestr("ppt/presentation.xml", (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<p:presentation xmlns:a="{A}" xmlns:r="{R}" xmlns:p="{P}">'
        f'<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
        f'<p:notesMasterIdLst><p:notesMasterId r:id="rId2"/></p:notesMasterIdLst>'
        f'<p:sldIdLst>{sldids}</p:sldIdLst>'
        f'<p:sldSz cx="{_emu(13.333)}" cy="{_emu(7.5)}"/>'
        f'<p:notesSz cx="{_emu(7.5)}" cy="{_emu(10)}"/>'
        '</p:presentation>'))

    # ---- master / layout / theme / notes master ----
    zf.writestr("ppt/slideMasters/slideMaster1.xml", _master_xml())
    zf.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{R_PKG}">'
        f'<Relationship Id="rId1" Type="{R}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
        f'<Relationship Id="rId2" Type="{R}/theme" Target="../theme/theme1.xml"/>'
        '</Relationships>'))
    zf.writestr("ppt/slideLayouts/slideLayout1.xml", _layout_xml())
    zf.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{R_PKG}">'
        f'<Relationship Id="rId1" Type="{R}/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
        '</Relationships>'))
    zf.writestr("ppt/theme/theme1.xml", _theme_xml())
    zf.writestr("ppt/notesMasters/notesMaster1.xml", _notes_master_xml())
    zf.writestr("ppt/notesMasters/_rels/notesMaster1.xml.rels", (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<Relationships xmlns="{R_PKG}">'
        f'<Relationship Id="rId1" Type="{R}/theme" Target="../theme/theme1.xml"/>'
        '</Relationships>'))

    # ---- slides + notes ----
    for i, s in enumerate(slides):
        idx = i + 1
        src_line = ""
        evs = s.get("evidence") or []
        srcs = []
        for e in evs:
            so = e.get("source", {}) or {}
            if so.get("figure"):
                srcs.append(str(so["figure"]))
            if so.get("page"):
                srcs.append(f"p.{so['page']}")
        if srcs:
            src_line = "Sources: " + "; ".join(srcs)
        slide_rel = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
                     f'<Relationships xmlns="{R_PKG}">',
                     f'<Relationship Id="rId1" Type="{R}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>']
        rid = 2
        assets = s.get("assets") or []
        for a in assets:
            path = a.get("file") or a.get("asset")
            if assets_dir and path and not Path(path).is_absolute():
                path = str(Path(assets_dir) / path)
            if not path or not Path(path).exists():
                a["rid"] = None
                continue
            ext = Path(path).suffix.lower().lstrip(".") or "png"
            media_name = f"../media/image{idx}_{rid}.{ext}"
            slide_rel.append(f'<Relationship Id="rId{rid}" Type="{R}/image" Target="{media_name}"/>')
            a["rid"] = f"rId{rid}"
            zf.write(path, f"ppt/media/image{idx}_{rid}.{ext}")
            rid += 1
        # A slide must link its notesSlide, otherwise the notes part is orphaned
        # and PowerPoint/python-pptx reconstruct an empty notes slide.
        slide_rel.append(f'<Relationship Id="rId{rid}" Type="{R}/notesSlide" '
                         f'Target="../notesSlides/notesSlide{idx}.xml"/>')
        rid += 1
        slide_rel.append('</Relationships>')
        zf.writestr(f"ppt/slides/_rels/slide{idx}.xml.rels", "\n".join(slide_rel))
        zf.writestr(f"ppt/slides/slide{idx}.xml",
                    _slide_xml({"title": s.get("title", ""), "bullets": s.get("bullets", []),
                                "assets": assets, "table": s.get("table"),
                                "source_line": src_line}, None))

        notes_text = ""
        nd = s.get("notes")
        if isinstance(nd, str):
            notes_text = nd
        elif isinstance(nd, dict):
            notes_text = "\n".join(filter(None, [
                nd.get("spoken", ""), nd.get("transition", ""),
                *[f"- {q}" for q in (nd.get("qna") or [])],
                *[f"- {b}" for b in (nd.get("backup_evidence") or [])],
            ]))
        zf.writestr(f"ppt/notesSlides/notesSlide{idx}.xml", _notes_xml(notes_text))
        zf.writestr(f"ppt/notesSlides/_rels/notesSlide{idx}.xml.rels", (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Relationships xmlns="{R_PKG}">'
            f'<Relationship Id="rId1" Type="{R}/notesMaster" Target="../notesMasters/notesMaster1.xml"/>'
            f'<Relationship Id="rId2" Type="{R}/slide" Target="../slides/slide{idx}.xml"/>'
            '</Relationships>'))

    # ---- static parts ----
    zf.writestr("ppt/presProps.xml", _static_part("presProps"))
    zf.writestr("ppt/viewProps.xml", _static_part("viewProps"))
    zf.writestr("ppt/tableStyles.xml", _static_part("tableStyles"))
    zf.writestr("docProps/core.xml", _static_part("core"))
    zf.writestr("docProps/app.xml", _static_part("app"))
    zf.close()
    return {"status": "ok", "out": str(out), "slide_count": n, "mode": "stdlib-fallback"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--assets-dir", default="")
    ap.add_argument("--out", default="output/deck.pptx")
    args = ap.parse_args()
    import json
    spec = json.load(open(args.spec, encoding="utf-8"))
    result = build_minimal(spec, args.assets_dir, args.out)
    print(result)


if __name__ == "__main__":
    main()
