#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""纯 Python 标准库的最小 PPTX 生成器（生成可编辑的 Office 交付件）。

仅依赖标准库（zipfile + 手写 XML 转义），不依赖 python-pptx。

用法
----
    import pptx
    pptx.build_pptx(slides, "/path/out.pptx")

slides 结构（坐标/尺寸单位：英寸；字号 fs 单位：磅；颜色：6 位十六进制 RRGGBB）::

    [
      {
        "title": "Graphical Abstract",   # 可选；渲染为顶部标题文本框（28pt 加粗，可编辑）
        "notes": "可选备注",             # 可选；写入 notesSlides 备注页
        "boxes": [
          {"x": 0.5, "y": 0.5, "w": 3.0, "h": 1.0,
           "text": "研究问题：...",      # 必需；"\\n" 拆成多个 <a:p> 段落
           "fs": 16,                     # 可选，默认 14
           "bold": False, "italic": False,  # 可选，默认 False
           "color": "RRGGBB",            # 文本颜色，默认 000000
           "align": "l|r|c",             # 可选，默认 "l"；写入 algn="l|r|ctr"
           "shape": "rect|text",         # 可选，默认 "text"（纯文本框，无 prstGeom）
           "line": "RRGGBB" | None,      # shape=rect 的边框颜色，默认 None
           "fill": "RRGGBB" | None,      # shape=rect 的填充颜色，默认 None
           "id": "box-panel-question"}   # 可选；写入形状内部名称 cNvPr/@name
        ],
      },
      ...
    ]

约定与实现要点
--------------
- OOXML 单位 EMU：1 inch = 914400 EMU；box 的 x/y/w/h 按英寸换算。
- 文本 run 结构：<a:p><a:r><a:rPr lang="zh-CN" sz="1600" b="0" i="0" dirty="0"/>…
  其中 sz 单位是 1/100 磅（fs=16 -> sz=1600）；对齐用 a:pPr/@algn（l/r/ctr）。
- 文本做完整 XML 转义（& < > " '），保留中文 UTF-8。
- shape="rect" 用 p:sp + a:prstGeom prst="rect"（PowerPoint/LibreOffice 中可编辑）；
  shape="text" 用纯文本框 p:sp+txBody（spPr 中无 prstGeom，默认矩形）。
- 幻灯片尺寸默认 16:9（13.333 x 7.5 in），可用模块常量 SLIDE_W_IN / SLIDE_H_IN 调整。
- 生成的 zip 包含：[Content_Types].xml、_rels/.rels、ppt/presentation.xml、
  ppt/_rels/presentation.xml.rels、ppt/slides/slideN.xml、ppt/slides/_rels/slideN.xml.rels、
  ppt/slideMasters/slideMaster1.xml、ppt/slideMasters/_rels/slideMaster1.xml.rels、
  ppt/slideLayouts/slideLayout1.xml、ppt/slideLayouts/_rels/slideLayout1.xml.rels、
  ppt/theme/theme1.xml、docProps/core.xml、docProps/app.xml；
  有备注时另含 ppt/notesSlides/notesSlideN.xml。
- 返回 {"ok": True, "slides": n, "bytes": size}；结构错误 raise ValueError。
"""

from __future__ import annotations

import math
import os
import re
import zipfile
from datetime import datetime, timezone

__all__ = ["build_pptx", "EMU_PER_INCH", "SLIDE_W_IN", "SLIDE_H_IN"]

# ---------------------------------------------------------------------------
# 可调参数
# ---------------------------------------------------------------------------
EMU_PER_INCH = 914400
SLIDE_W_IN = 13.333333333333334   # 16:9 -> 12192000 EMU
SLIDE_H_IN = 7.5                  #        ->  6858000 EMU

# 每页 title 自动渲染为顶部标题文本框时的默认样式/位置（可编辑的普通文本框）
TITLE_X_IN = 0.5
TITLE_Y_IN = 0.25
TITLE_H_IN = 0.6
TITLE_FS = 28
TITLE_BOLD = True

_DEFAULT_FS = 14
_DEFAULT_COLOR = "000000"
_DEFAULT_ALIGN = "l"
_DEFAULT_SHAPE = "text"
_LINE_W_EMU = 12700             # rect 边框线宽 1 pt

# ---------------------------------------------------------------------------
# 命名空间 / 内容类型
# ---------------------------------------------------------------------------
_NS_P = "http://schemas.openxmlformats.org/presentationml/2006/main"
_NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
_NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_NS_RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
_NS_CT = "http://schemas.openxmlformats.org/package/2006/content-types"

_REL_OFFICE_DOC = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
_REL_CORE = "http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties"
_REL_EXT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties"
_REL_SLIDE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide"
_REL_NOTES = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide"
_REL_MASTER = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster"
_REL_LAYOUT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout"
_REL_THEME = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme"

_CT_PRESENTATION = "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"
_CT_SLIDE = "application/vnd.openxmlformats-officedocument.presentationml.slide+xml"
_CT_MASTER = "application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"
_CT_LAYOUT = "application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"
_CT_THEME = "application/vnd.openxmlformats-officedocument.theme+xml"
_CT_NOTES = "application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"
_CT_CORE = "application/vnd.openxmlformats-package.core-properties+xml"
_CT_APP = "application/vnd.openxmlformats-officedocument.extended-properties+xml"

_XML_DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'

_COLOR_RE = re.compile(r"^[0-9A-Fa-f]{6}$")
_ALIGN_MAP = {"l": "l", "r": "r", "c": "ctr"}

_ESC = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;"}


def _esc(text: str) -> str:
    """完整 XML 转义（& < > \" '），保留中文等其余字符。"""
    return "".join(_ESC.get(ch, ch) for ch in text)


def _emu(inches) -> int:
    """英寸 -> EMU。"""
    return int(round(float(inches) * EMU_PER_INCH))


def _sz100(fs) -> int:
    """磅 -> 1/100 磅（a:rPr/@sz）。"""
    return int(round(float(fs) * 100))


# ---------------------------------------------------------------------------
# 输入校验与归一化
# ---------------------------------------------------------------------------
def _num(value, key, ctx):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("%s: %s 必须是数字: %r" % (ctx, key, value))
    f = float(value)
    if not math.isfinite(f):
        raise ValueError("%s: %s 必须是有限数字: %r" % (ctx, key, value))
    return f


def _color(value, key, ctx, allow_none=False):
    if value is None:
        if allow_none:
            return None
        raise ValueError("%s: %s 不能为 None" % (ctx, key))
    if not isinstance(value, str) or not _COLOR_RE.match(value):
        raise ValueError("%s: %s 必须是 6 位十六进制 RRGGBB: %r" % (ctx, key, value))
    return value.upper()


def _normalize_slides(slides):
    if not isinstance(slides, (list, tuple)):
        raise ValueError("slides 必须是 list（每项是一个页面的 dict）")
    if len(slides) == 0:
        raise ValueError("slides 不能为空")
    norm = []
    for si, s in enumerate(slides, 1):
        ctx = "第 %d 页" % si
        if not isinstance(s, dict):
            raise ValueError("%s: slide 必须是 dict" % ctx)
        title = s.get("title")
        if title is None:
            title = ""
        if not isinstance(title, str):
            raise ValueError("%s: title 必须是字符串" % ctx)
        notes = s.get("notes")
        if notes is not None and not isinstance(notes, str):
            raise ValueError("%s: notes 必须是字符串或 None" % ctx)
        boxes_in = s.get("boxes")
        if boxes_in is None:
            boxes_in = []
        if not isinstance(boxes_in, (list, tuple)):
            raise ValueError("%s: boxes 必须是 list" % ctx)
        boxes = []
        for bi, b in enumerate(boxes_in, 1):
            bctx = "%s box %d" % (ctx, bi)
            if not isinstance(b, dict):
                raise ValueError("%s: box 必须是 dict" % bctx)
            text = b.get("text")
            if not isinstance(text, str):
                raise ValueError("%s: text 必须是字符串" % bctx)
            x = _num(b.get("x"), "x", bctx)
            y = _num(b.get("y"), "y", bctx)
            w = _num(b.get("w"), "w", bctx)
            h = _num(b.get("h"), "h", bctx)
            if w <= 0 or h <= 0:
                raise ValueError("%s: w/h 必须 > 0（英寸）" % bctx)
            fs = _num(b.get("fs", _DEFAULT_FS), "fs", bctx)
            if fs <= 0:
                raise ValueError("%s: fs 必须 > 0（磅）" % bctx)
            bold = bool(b.get("bold", False))
            italic = bool(b.get("italic", False))
            align = b.get("align", _DEFAULT_ALIGN)
            if align not in _ALIGN_MAP:
                raise ValueError("%s: align 必须是 l/r/c 之一: %r" % (bctx, align))
            color = b.get("color")
            color = _DEFAULT_COLOR if color is None else _color(color, "color", bctx)
            shape = b.get("shape", _DEFAULT_SHAPE)
            if shape not in ("rect", "text"):
                raise ValueError("%s: shape 必须是 rect/text 之一: %r" % (bctx, shape))
            line = _color(b.get("line"), "line", bctx, allow_none=True)
            fill = _color(b.get("fill"), "fill", bctx, allow_none=True)
            box_id = b.get("id")
            if box_id is not None and not isinstance(box_id, str):
                raise ValueError("%s: id 必须是字符串" % bctx)
            boxes.append({
                "x": x, "y": y, "w": w, "h": h,
                "text": text, "fs": fs, "bold": bold, "italic": italic,
                "color": color, "align": align, "shape": shape,
                "line": line, "fill": fill, "id": box_id,
            })
        norm.append({"title": title, "notes": notes, "boxes": boxes})
    return norm


# ---------------------------------------------------------------------------
# DrawingML 片段构建
# ---------------------------------------------------------------------------
def _run_xml(fs, bold, italic, color, text):
    rpr = ('<a:rPr lang="zh-CN" sz="{sz}" b="{b}" i="{i}" dirty="0">'
           '<a:solidFill><a:srgbClr val="{c}"/></a:solidFill></a:rPr>').format(
        sz=_sz100(fs), b="1" if bold else "0", i="1" if italic else "0", c=color)
    if text:
        return ('<a:r>{rpr}<a:t xml:space="preserve">{t}</a:t></a:r>'
                ).format(rpr=rpr, t=_esc(text))
    return '<a:r>{rpr}</a:r>'.format(rpr=rpr)


def _paragraphs_xml(text, fs, bold, italic, color, align):
    """text 按换行拆成多个 <a:p>；每段带 <a:pPr algn="..."/>。"""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    algn = _ALIGN_MAP[align]
    parts = []
    for line in lines:
        parts.append('<a:p><a:pPr algn="{a}"/>{r}</a:p>'.format(
            a=algn, r=_run_xml(fs, bold, italic, color, line)))
    return "".join(parts)


def _notes_paragraphs_xml(text):
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    parts = []
    for line in lines:
        r = '<a:r><a:rPr lang="zh-CN" dirty="0"/>'
        if line:
            r += '<a:t xml:space="preserve">{t}</a:t>'.format(t=_esc(line))
        r += '</a:r>'
        parts.append('<a:p>{r}</a:p>'.format(r=r))
    return "".join(parts)


def _box_sp_xml(box, idx, name):
    """单个 box -> <p:sp>（rect：prstGeom+fill/line；text：纯文本框）。"""
    sp_pr = '<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'.format(
        x=_emu(box["x"]), y=_emu(box["y"]), cx=_emu(box["w"]), cy=_emu(box["h"]))
    if box["shape"] == "rect":
        sp_pr += '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        if box["fill"]:
            sp_pr += '<a:solidFill><a:srgbClr val="{f}"/></a:solidFill>'.format(f=box["fill"])
        if box["line"]:
            sp_pr += ('<a:ln w="{w}" cap="flat"><a:solidFill><a:srgbClr val="{c}"/>'
                      '</a:solidFill></a:ln>').format(w=_LINE_W_EMU, c=box["line"])
    sp_pr += '</p:spPr>'
    paras = _paragraphs_xml(box["text"], box["fs"], box["bold"], box["italic"],
                            box["color"], box["align"])
    return (
        '<p:sp><p:nvSpPr><p:cNvPr id="{id}" name="{name}"/>'
        '<p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
        '{sp_pr}<p:txBody><a:bodyPr/><a:lstStyle/>{paras}</p:txBody></p:sp>'
    ).format(id=idx, name=_esc(name), sp_pr=sp_pr, paras=paras)


_GRP_SP_PR = (
    '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
    '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
)


def _slide_xml(slide):
    """一页 slide -> ppt/slides/slideN.xml 内容。"""
    shapes = []
    idx = 2  # 1 保留给 spTree 组
    title = slide["title"]
    if title:
        tbox = {"x": TITLE_X_IN, "y": TITLE_Y_IN,
                "w": max(SLIDE_W_IN - 2.0 * TITLE_X_IN, 0.5), "h": TITLE_H_IN,
                "text": title, "fs": TITLE_FS, "bold": TITLE_BOLD,
                "italic": False, "color": _DEFAULT_COLOR, "align": "l",
                "shape": "text", "line": None, "fill": None, "id": "Title"}
        shapes.append(_box_sp_xml(tbox, idx, "Title"))
        idx += 1
    for bi, box in enumerate(slide["boxes"], 1):
        name = box["id"] if box["id"] else "Box %d" % bi
        shapes.append(_box_sp_xml(box, idx, name))
        idx += 1
    return (
        _XML_DECL
        + '<p:sld xmlns:a="{nsa}" xmlns:r="{nsr}" xmlns:p="{nsp}">'
          '<p:cSld><p:spTree>'
          '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
          '{grp}'
          '{shapes}'
          '</p:spTree></p:cSld>'
          '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
          '</p:sld>'
    ).format(nsa=_NS_A, nsr=_NS_R, nsp=_NS_P, grp=_GRP_SP_PR, shapes="".join(shapes))


def _notes_slide_xml(notes):
    """备注页 -> ppt/notesSlides/notesSlideN.xml 内容。"""
    paras = _notes_paragraphs_xml(notes)
    return (
        _XML_DECL
        + '<p:notes xmlns:a="{nsa}" xmlns:r="{nsr}" xmlns:p="{nsp}">'
          '<p:cSld><p:spTree>'
          '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
          '{grp}'
          '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Notes Placeholder 2"/>'
          '<p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
          '<p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr>'
          '<p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/>{paras}</p:txBody></p:sp>'
          '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Slide Image Placeholder 3"/>'
          '<p:cNvSpPr/><p:nvPr><p:ph type="sldImg"/></p:nvPr></p:nvSpPr>'
          '<p:spPr/></p:sp>'
          '</p:spTree></p:cSld>'
          '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
          '</p:notes>'
    ).format(nsa=_NS_A, nsr=_NS_R, nsp=_NS_P, grp=_GRP_SP_PR, paras=paras)


# ---------------------------------------------------------------------------
# 固定部件模板
# ---------------------------------------------------------------------------
_ROOT_RELS = (
    _XML_DECL
    + '<Relationships xmlns="{nr}">'
      '<Relationship Id="rId1" Type="{office}" Target="ppt/presentation.xml"/>'
      '<Relationship Id="rId2" Type="{core}" Target="docProps/core.xml"/>'
      '<Relationship Id="rId3" Type="{ext}" Target="docProps/app.xml"/>'
      '</Relationships>'
).format(nr=_NS_RELS, office=_REL_OFFICE_DOC, core=_REL_CORE, ext=_REL_EXT)

_MASTER_XML = (
    _XML_DECL
    + '<p:sldMaster xmlns:a="{nsa}" xmlns:r="{nsr}" xmlns:p="{nsp}">'
      '<p:cSld>'
      '<p:bg><p:bgPr><a:solidFill><a:schemeClr val="bg1"/></a:solidFill>'
      '<a:effectLst/></p:bgPr></p:bg>'
      '<p:spTree>'
      '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
      '{grp}'
      '</p:spTree>'
      '</p:cSld>'
      '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" '
      'accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" '
      'accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
      '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
      '<p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles>'
      '</p:sldMaster>'
).format(nsa=_NS_A, nsr=_NS_R, nsp=_NS_P, grp=_GRP_SP_PR)

_MASTER_RELS = (
    _XML_DECL
    + '<Relationships xmlns="{nr}">'
      '<Relationship Id="rId1" Type="{layout}" Target="../slideLayouts/slideLayout1.xml"/>'
      '<Relationship Id="rId2" Type="{theme}" Target="../theme/theme1.xml"/>'
      '</Relationships>'
).format(nr=_NS_RELS, layout=_REL_LAYOUT, theme=_REL_THEME)

_LAYOUT_XML = (
    _XML_DECL
    + '<p:sldLayout xmlns:a="{nsa}" xmlns:r="{nsr}" xmlns:p="{nsp}" type="blank">'
      '<p:cSld name="Blank"><p:spTree>'
      '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
      '{grp}'
      '</p:spTree></p:cSld>'
      '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
      '</p:sldLayout>'
).format(nsa=_NS_A, nsr=_NS_R, nsp=_NS_P, grp=_GRP_SP_PR)

_LAYOUT_RELS = (
    _XML_DECL
    + '<Relationships xmlns="{nr}">'
      '<Relationship Id="rId1" Type="{master}" Target="../slideMasters/slideMaster1.xml"/>'
      '</Relationships>'
).format(nr=_NS_RELS, master=_REL_MASTER)

# 最小 Office 主题（clrScheme + fontScheme + fmtScheme 常见占位值）
_THEME_XML = (
    _XML_DECL
    + '<a:theme xmlns:a="{nsa}" name="Office">'
      '<a:themeElements>'
      '<a:clrScheme name="Office">'
      '<a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1>'
      '<a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1>'
      '<a:dk2><a:srgbClr val="44546A"/></a:dk2>'
      '<a:lt2><a:srgbClr val="E7E6E6"/></a:lt2>'
      '<a:accent1><a:srgbClr val="4472C4"/></a:accent1>'
      '<a:accent2><a:srgbClr val="ED7D31"/></a:accent2>'
      '<a:accent3><a:srgbClr val="A5A5A5"/></a:accent3>'
      '<a:accent4><a:srgbClr val="FFC000"/></a:accent4>'
      '<a:accent5><a:srgbClr val="5B9BD5"/></a:accent5>'
      '<a:accent6><a:srgbClr val="70AD47"/></a:accent6>'
      '<a:hlink><a:srgbClr val="0563C1"/></a:hlink>'
      '<a:folHlink><a:srgbClr val="954F72"/></a:folHlink>'
      '</a:clrScheme>'
      '<a:fontScheme name="Office">'
      '<a:majorFont>'
      '<a:latin typeface="Calibri Light" panose="020F0302020204030204"/>'
      '<a:ea typeface=""/><a:cs typeface=""/>'
      '</a:majorFont>'
      '<a:minorFont>'
      '<a:latin typeface="Calibri" panose="020F0502020204030204"/>'
      '<a:ea typeface=""/><a:cs typeface=""/>'
      '</a:minorFont>'
      '</a:fontScheme>'
      '<a:fmtScheme name="Office">'
      '<a:fillStyleLst>'
      '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
      '<a:gradFill rotWithShape="1"><a:gsLst>'
      '<a:gs pos="0"><a:schemeClr val="phClr"><a:lumMod val="110000"/>'
      '<a:satMod val="105000"/><a:tint val="67000"/></a:schemeClr></a:gs>'
      '<a:gs pos="50000"><a:schemeClr val="phClr"><a:lumMod val="105000"/>'
      '<a:satMod val="103000"/><a:tint val="73000"/></a:schemeClr></a:gs>'
      '<a:gs pos="100000"><a:schemeClr val="phClr"><a:lumMod val="105000"/>'
      '<a:satMod val="109000"/><a:tint val="81000"/></a:schemeClr></a:gs>'
      '</a:gsLst><a:lin ang="5400000" scaled="0"/></a:gradFill>'
      '<a:gradFill rotWithShape="1"><a:gsLst>'
      '<a:gs pos="0"><a:schemeClr val="phClr"><a:satMod val="103000"/>'
      '<a:lumMod val="102000"/><a:tint val="94000"/></a:schemeClr></a:gs>'
      '<a:gs pos="50000"><a:schemeClr val="phClr"><a:satMod val="110000"/>'
      '<a:lumMod val="100000"/><a:shade val="100000"/></a:schemeClr></a:gs>'
      '<a:gs pos="100000"><a:schemeClr val="phClr"><a:lumMod val="99000"/>'
      '<a:satMod val="120000"/><a:shade val="78000"/></a:schemeClr></a:gs>'
      '</a:gsLst><a:lin ang="5400000" scaled="0"/></a:gradFill>'
      '</a:fillStyleLst>'
      '<a:lnStyleLst>'
      '<a:ln w="6350" cap="flat" cmpd="sng" algn="ctr">'
      '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
      '<a:prstDash val="solid"/><a:miter lim="800000"/></a:ln>'
      '<a:ln w="12700" cap="flat" cmpd="sng" algn="ctr">'
      '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
      '<a:prstDash val="solid"/><a:miter lim="800000"/></a:ln>'
      '<a:ln w="19050" cap="flat" cmpd="sng" algn="ctr">'
      '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
      '<a:prstDash val="solid"/><a:miter lim="800000"/></a:ln>'
      '</a:lnStyleLst>'
      '<a:effectStyleLst>'
      '<a:effectStyle><a:effectLst/></a:effectStyle>'
      '<a:effectStyle><a:effectLst/></a:effectStyle>'
      '<a:effectStyle><a:effectLst/></a:effectStyle>'
      '</a:effectStyleLst>'
      '<a:bgFillStyleLst>'
      '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
      '<a:solidFill><a:schemeClr val="phClr"><a:tint val="95000"/>'
      '<a:satMod val="170000"/></a:schemeClr></a:solidFill>'
      '<a:gradFill rotWithShape="1"><a:gsLst>'
      '<a:gs pos="0"><a:schemeClr val="phClr"><a:tint val="93000"/>'
      '<a:satMod val="150000"/><a:shade val="98000"/>'
      '<a:lumMod val="102000"/></a:schemeClr></a:gs>'
      '<a:gs pos="50000"><a:schemeClr val="phClr"><a:tint val="98000"/>'
      '<a:satMod val="130000"/><a:shade val="90000"/>'
      '<a:lumMod val="103000"/></a:schemeClr></a:gs>'
      '<a:gs pos="100000"><a:schemeClr val="phClr"><a:shade val="63000"/>'
      '<a:satMod val="120000"/></a:schemeClr></a:gs>'
      '</a:gsLst><a:lin ang="5400000" scaled="0"/></a:gradFill>'
      '</a:bgFillStyleLst>'
      '</a:fmtScheme>'
      '</a:themeElements>'
      '<a:objectDefaults/>'
      '<a:extraClrSchemeLst/>'
      '</a:theme>'
).format(nsa=_NS_A)


# ---------------------------------------------------------------------------
# 动态部件
# ---------------------------------------------------------------------------
def _content_types_xml(n, with_notes):
    overrides = [
        ("/ppt/presentation.xml", _CT_PRESENTATION),
        ("/ppt/slideMasters/slideMaster1.xml", _CT_MASTER),
        ("/ppt/slideLayouts/slideLayout1.xml", _CT_LAYOUT),
        ("/ppt/theme/theme1.xml", _CT_THEME),
        ("/docProps/core.xml", _CT_CORE),
        ("/docProps/app.xml", _CT_APP),
    ]
    for i in range(1, n + 1):
        overrides.append(("/ppt/slides/slide%d.xml" % i, _CT_SLIDE))
        if with_notes[i - 1]:
            overrides.append(("/ppt/notesSlides/notesSlide%d.xml" % i, _CT_NOTES))
    body = ['<Types xmlns="{ct}">'.format(ct=_NS_CT),
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
            '<Default Extension="xml" ContentType="application/xml"/>']
    body.extend('<Override PartName="{pn}" ContentType="{ct}"/>'.format(pn=pn, ct=ct)
                for pn, ct in overrides)
    body.append('</Types>')
    return _XML_DECL + "".join(body)


def _presentation_xml(n):
    sld_ids = "".join(
        '<p:sldId id="{sid}" r:id="{rid}"/>'.format(sid=255 + i, rid="rId%d" % (i + 1))
        for i in range(1, n + 1))
    return (
        _XML_DECL
        + '<p:presentation xmlns:a="{nsa}" xmlns:r="{nsr}" xmlns:p="{nsp}" saveSubsetFonts="1">'
          '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
          '<p:sldIdLst>{sldids}</p:sldIdLst>'
          '<p:sldSz cx="{cx}" cy="{cy}"/>'
          '<p:notesSz cx="{ncx}" cy="{ncy}"/>'
          '<p:defaultTextStyle><a:defPPr><a:defRPr lang="zh-CN"/></a:defPPr></p:defaultTextStyle>'
          '</p:presentation>'
    ).format(nsa=_NS_A, nsr=_NS_R, nsp=_NS_P, sldids=sld_ids,
             cx=_emu(SLIDE_W_IN), cy=_emu(SLIDE_H_IN),
             ncx=_emu(SLIDE_H_IN), ncy=_emu(SLIDE_W_IN))


def _presentation_rels_xml(n, with_notes):
    rows = ['<Relationship Id="rId1" Type="{master}" Target="slideMasters/slideMaster1.xml"/>'.format(
        master=_REL_MASTER)]
    for i in range(1, n + 1):
        rows.append('<Relationship Id="{rid}" Type="{slide}" Target="slides/slide{i}.xml"/>'.format(
            rid="rId%d" % (i + 1), slide=_REL_SLIDE, i=i))
    rid = n + 2
    for i, has in enumerate(with_notes, 1):
        if has:
            rows.append('<Relationship Id="{rid}" Type="{notes}" Target="notesSlides/notesSlide{i}.xml"/>'.format(
                rid="rId%d" % rid, notes=_REL_NOTES, i=i))
            rid += 1
    return (_XML_DECL + '<Relationships xmlns="{nr}">'.format(nr=_NS_RELS)
            + "".join(rows) + '</Relationships>')


def _slide_rels_xml(has_notes, idx):
    rows = ['<Relationship Id="rId1" Type="{layout}" Target="../slideLayouts/slideLayout1.xml"/>'.format(
        layout=_REL_LAYOUT)]
    if has_notes:
        rows.append('<Relationship Id="rId2" Type="{notes}" Target="../notesSlides/notesSlide{idx}.xml"/>'.format(
            notes=_REL_NOTES, idx=idx))
    return (_XML_DECL + '<Relationships xmlns="{nr}">'.format(nr=_NS_RELS)
            + "".join(rows) + '</Relationships>')


def _core_xml(norm, now):
    title = norm[0]["title"] or "Presentation"
    return (
        _XML_DECL
        + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
          'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
          'xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
          '<dc:title>{title}</dc:title>'
          '<dc:creator>Bohrium Graphical Abstract</dc:creator>'
          '<cp:lastModifiedBy>Bohrium Graphical Abstract</cp:lastModifiedBy>'
          '<cp:revision>1</cp:revision>'
          '<dcterms:created xsi:type="dcterms:W3CDTF">{now}</dcterms:created>'
          '<dcterms:modified xsi:type="dcterms:W3CDTF">{now}</dcterms:modified>'
          '</cp:coreProperties>'
    ).format(title=_esc(title), now=now)


def _app_xml(n, with_notes):
    return (
        _XML_DECL
        + '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
          'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes">'
          '<Application>Bohrium PPTX minimal writer</Application>'
          '<PresentationFormat>Widescreen</PresentationFormat>'
          '<Slides>{n}</Slides>'
          '<Notes>{m}</Notes>'
          '<HiddenSlides>0</HiddenSlides>'
          '<TotalTime>0</TotalTime>'
          '<Words>0</Words>'
          '<AppVersion>16.0000</AppVersion>'
          '</Properties>'
    ).format(n=n, m=sum(1 for h in with_notes if h))


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------
def build_pptx(slides, out_path):
    """生成最小合法 PPTX。

    :param slides: 页面列表（结构见模块 docstring）。
    :param out_path: 输出 .pptx 路径（父目录不存在时自动创建）。
    :return: {"ok": True, "slides": n, "bytes": size}
    :raises ValueError: slides 结构错误或 out_path 非法。
    """
    if not isinstance(out_path, str) or not out_path.strip():
        raise ValueError("out_path 必须是非空字符串路径")
    norm = _normalize_slides(slides)
    n = len(norm)
    with_notes = [bool(s["notes"]) for s in norm]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    parts = [
        ("[Content_Types].xml", _content_types_xml(n, with_notes)),
        ("_rels/.rels", _ROOT_RELS),
        ("ppt/presentation.xml", _presentation_xml(n)),
        ("ppt/_rels/presentation.xml.rels", _presentation_rels_xml(n, with_notes)),
        ("ppt/slideMasters/slideMaster1.xml", _MASTER_XML),
        ("ppt/slideMasters/_rels/slideMaster1.xml.rels", _MASTER_RELS),
        ("ppt/slideLayouts/slideLayout1.xml", _LAYOUT_XML),
        ("ppt/slideLayouts/_rels/slideLayout1.xml.rels", _LAYOUT_RELS),
        ("ppt/theme/theme1.xml", _THEME_XML),
    ]
    for i, s in enumerate(norm, 1):
        parts.append(("ppt/slides/slide%d.xml" % i, _slide_xml(s)))
        parts.append(("ppt/slides/_rels/slide%d.xml.rels" % i,
                      _slide_rels_xml(with_notes[i - 1], i)))
        if with_notes[i - 1]:
            parts.append(("ppt/notesSlides/notesSlide%d.xml" % i,
                          _notes_slide_xml(s["notes"])))
    parts.append(("docProps/core.xml", _core_xml(norm, now)))
    parts.append(("docProps/app.xml", _app_xml(n, with_notes)))

    parent = os.path.dirname(os.path.abspath(out_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in parts:
            zf.writestr(name, data)
    size = os.path.getsize(out_path)
    return {"ok": True, "slides": n, "bytes": size}


if __name__ == "__main__":
    import sys

    out = sys.argv[1] if len(sys.argv) > 1 else "demo.pptx"
    demo_slides = [
        {
            "title": "图形摘要示例 Graphical Abstract",
            "notes": "备注示例：本页由纯标准库生成。",
            "boxes": [
                {"x": 0.5, "y": 1.2, "w": 4.0, "h": 1.6, "shape": "rect",
                 "fill": "EAF3FC", "line": "1F4E79", "fs": 16, "bold": True,
                 "color": "1F4E79", "align": "c",
                 "text": "研究问题：如何生成可编辑 PPTX？"},
                {"x": 5.0, "y": 1.2, "w": 7.83, "h": 1.6, "shape": "text",
                 "fs": 14, "text": "纯标准库：zip + XML。\nNo third-party dependency (no python-pptx)."},
                {"x": 0.5, "y": 3.1, "w": 12.33, "h": 2.2, "shape": "rect",
                 "fill": "1F4E79", "line": None, "fs": 15, "bold": True,
                 "color": "FFFFFF", "align": "c",
                 "text": "结论：生成的文件可被 PowerPoint / LibreOffice 打开编辑"},
            ],
        }
    ]
    print(build_pptx(demo_slides, out))
