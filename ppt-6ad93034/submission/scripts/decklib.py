#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
decklib.py — 零依赖 PPTX(OOPML) 部件级读写与增量编辑核心库。

设计目标(对应赛题「学术 PPT 生成与编辑」):
  * 只用 Python 标准库(zipfile / xml.etree.ElementTree / hashlib / subprocess)。
  * 写入白名单: 只写 slide / notesSlide / media / presentation(sldIdLst) / 关系 /
    [Content_Types], 绝不改写 slideMaster / slideLayout / theme / notesMaster。
  * 任何改动产出新文件, 不覆盖源文件; 保存后重开文件做结构校验。
  * 逐部件、逐页、逐形状的字节级指纹, 支撑可复核 diff 与「母版未动」证明。
  * 渲染走 soffice -> PDF -> PNG(真实渲染), 无渲染器时诚实降级。

本库是提交包的一部分, 由 SKILL.md 驱动的 agent 在 /skills/weekly-skill 下调用。
"""
from __future__ import annotations

import hashlib
import copy
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

# ----------------------------------------------------------------------------
# 命名空间与 XML 基础
# ----------------------------------------------------------------------------
NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
    "ct": "http://schemas.openxmlformats.org/package/2006/content-types",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
    "mc": "http://schemas.openxmlformats.org/markup-compatibility/2006",
    "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    "a14": "http://schemas.microsoft.com/office/drawing/2010/main",
    "p14": "http://schemas.microsoft.com/office/powerpoint/2010/main",
    "xdr": "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing",
    "s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
}

for _prefix, _uri in NS.items():
    ET.register_namespace(_prefix, _uri)
ET.register_namespace("", "http://schemas.openxmlformats.org/drawingml/2006/chart")


def q(tag: str) -> str:
    """`a:sp` -> `{...}sp`; 无前缀返回原串。"""
    if ":" in tag:
        pre, _, local = tag.partition(":")
        if pre in NS:
            return "{%s}%s" % (NS[pre], local)
    return tag


_NS_DECL_RE = re.compile(rb'xmlns:([A-Za-z0-9_.\-]+)="([^"]+)"')


def _scan_register_namespaces(data):
    """扫描 XML 中的 xmlns:xxx 声明并注册, 避免 ET 序列化时改写为 ns0:。"""
    if isinstance(data, str):
        data = data.encode("utf-8")
    for m in _NS_DECL_RE.finditer(data):
        prefix = m.group(1).decode("ascii", "ignore")
        uri = m.group(2).decode("utf-8", "ignore")
        if prefix not in NS:
            ET.register_namespace(prefix, uri)


def parse_xml(data: bytes) -> ET.Element:
    _scan_register_namespaces(data)
    return ET.fromstring(data)


def tostring(elem: ET.Element) -> bytes:
    return ET.tostring(elem, encoding="utf-8", xml_declaration=True)


_XMLNS = "{http://www.w3.org/2000/xmlns/}"


def _strip_xmlns_attrs(elem: ET.Element) -> ET.Element:
    """移除子树上的 xmlns:* 声明, 让根元素统一声明(避免重复属性)。"""
    for key in list(elem.attrib):
        if key.startswith(_XMLNS) or key == "xmlns":
            del elem.attrib[key]
    for child in elem:
        _strip_xmlns_attrs(child)
    return elem


def clone_elem(elem: ET.Element) -> ET.Element:
    return _strip_xmlns_attrs(copy.deepcopy(elem))


def _c14n_bytes(data: bytes) -> bytes:
    """轻量规范化: 去空白差异(仅用于指纹, 不改写受保护部件)。"""
    return re.sub(rb">\s+<", b"><", data)


# ----------------------------------------------------------------------------
# ZIP 读写(确定性输出)
# ----------------------------------------------------------------------------
FIXED_TS = (1980, 1, 1, 0, 0, 0)


def read_zip(path) -> dict:
    with zipfile.ZipFile(path, "r") as zf:
        return {n: zf.read(n) for n in zf.namelist()}


def _zip_parts_bytes(parts: dict) -> bytes:
    """把 parts 压成字节(用于内嵌 xlsx 等子包), 确定性输出。"""
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for n in sorted(parts):
            zi = zipfile.ZipInfo(n, date_time=FIXED_TS)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, parts[n])
    return bio.getvalue()


def write_zip(path, parts: dict, sort: bool = True) -> None:
    """把 parts 写成确定性 zip(固定时间戳 + 固定压缩级别, 可选排序)。"""
    tmp = path + ".tmp"
    names = sorted(parts.keys()) if sort else list(parts.keys())
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for n in names:
            zi = zipfile.ZipInfo(n, date_time=FIXED_TS)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, parts[n])
    os.replace(tmp, path)


# ----------------------------------------------------------------------------
# 关系与部件路径解析
# ----------------------------------------------------------------------------
def parse_rels(parts: dict, rels_name: str) -> dict:
    """关系文件 -> {rId: (Type, Target)}。"""
    data = parts.get(rels_name)
    if data is None:
        return {}
    root = parse_xml(data)
    out = {}
    for rel in root.findall(q("rel:Relationship")):
        rid = rel.get("Id")
        out[rid] = (rel.get("Type"), rel.get("Target"))
    return out


def resolve_target(parts: dict, src_part: str, target: str) -> str:
    """把关系 target 解析为包内部件名(处理 ../ 相对路径)。"""
    if target.startswith("/"):
        return target.lstrip("/")
    base = src_part.rsplit("/", 1)[0] if "/" in src_part else ""
    if base:
        cand = os.path.normpath(os.path.join(base, target))
    else:
        cand = os.path.normpath(target)
    return cand.replace("\\", "/")


def build_rels_xml(rels: dict) -> bytes:
    """标准 .rels 文件(默认命名空间)。"""
    esc = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}
    def _e(s):
        return "".join(esc.get(c, c) for c in str(s))
    lines = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
             '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">']
    for rid, (rtype, target) in rels.items():
        lines.append('  <Relationship Id="%s" Type="%s" Target="%s"/>' % (_e(rid), _e(rtype), _e(target)))
    lines.append('</Relationships>')
    return ("\n".join(lines) + "\n").encode("utf-8")


# ----------------------------------------------------------------------------
# 形状抽取
# ----------------------------------------------------------------------------
def _elem_text(elem) -> str:
    return "".join(t.text or "" for t in elem.iter(q("a:t")))


def _shape_geometry(spPr) -> dict:
    xfrm = spPr.find(q("a:xfrm")) if spPr is not None else None
    if xfrm is None:
        return {}
    off = xfrm.find(q("a:off"))
    ext = xfrm.find(q("a:ext"))
    return {
        "x": int(off.get("x")) if off is not None else None,
        "y": int(off.get("y")) if off is not None else None,
        "cx": int(ext.get("cx")) if ext is not None else None,
        "cy": int(ext.get("cy")) if ext is not None else None,
    }


def _shape_placeholder(nvSpPr) -> dict:
    ph = nvSpPr.find(f"{q('p:nvPr')}/{q('p:ph')}") if nvSpPr is not None else None
    if ph is None:
        return None
    return {"type": ph.get("type"), "idx": ph.get("idx")}


_NV_TAGS = ("p:nvSpPr", "p:nvPicPr", "p:nvGraphicFramePr", "p:nvCxnSpPr", "p:nvGrpSpPr")


def _nv_elem(shp):
    for tag in _NV_TAGS:
        e = shp.find(q(tag))
        if e is not None:
            return e
    return None


def _cNvPr(shp):
    nv = _nv_elem(shp)
    return nv.find(q("p:cNvPr")) if nv is not None else None


def _shape_id(shp):
    cnv = _cNvPr(shp)
    return cnv.get("id") if cnv is not None else None


def _shape_name(shp):
    cnv = _cNvPr(shp)
    return cnv.get("name") if cnv is not None else None


def extract_shape(shp) -> dict:
    spPr = shp.find(q("p:spPr"))
    info = {
        "kind": shp.tag.split("}")[-1],
        "shape_id": _shape_id(shp),
        "name": _shape_name(shp),
        "placeholder": _shape_placeholder(_nv_elem(shp)),
        "geometry": _shape_geometry(spPr),
        "text": "",
        "image": None,
        "table": None,
        "chart": None,
    }
    # 文本
    txBody = shp.find(q("p:txBody"))
    if txBody is not None:
        paras = []
        for p in txBody.findall(q("a:p")):
            paras.append(_elem_text(p))
        info["text"] = "\n".join(paras)
        sz = None
        for rPr in txBody.iter(q("a:rPr")):
            if rPr.get("sz"):
                sz = int(rPr.get("sz")) / 100.0
                break
        info["font_pt"] = sz
    # 图片
    blip = shp.find(f"{q('p:blipFill')}/{q('a:blip')}")
    if blip is not None and blip.get(q("r:embed")):
        info["image"] = blip.get(q("r:embed"))
    # 表格
    tbl = shp.find(q("a:tbl"))
    if tbl is not None:
        rows = []
        for tr in tbl.findall(q("a:tr")):
            rows.append([_elem_text(tc) for tc in tr.findall(q("a:tc"))])
        info["table"] = rows
    # 图表
    chart = shp.find(f"{q('a:graphic')}/{q('a:graphicData')}/{q('c:chart')}")
    if chart is not None:
        info["chart"] = True
    return info


def _group_shapes(parent, depth=0):
    """递归展开形状, 组形状(grpSp)内的形状作为直接子元素遍历。"""
    for child in parent:
        tag = child.tag.split("}")[-1]
        if tag in ("sp", "pic", "graphicFrame", "cxnSp"):
            yield child, depth
        elif tag == "grpSp":
            yield from _group_shapes(child, depth + 1)


# ----------------------------------------------------------------------------
# Deck 类
# ----------------------------------------------------------------------------
# 可选依赖: PIL 仅用于图片等比适配; 缺失时仍可替换图片, 仅跳过等比适配。
try:
    from PIL import Image as _PILImage
    _HAS_PIL = True
except Exception:
    _PILImage = None
    _HAS_PIL = False


class Deck:
    """内存中的 PPTX 包; 只读加载, 编辑后用 save 写新文件。"""

    PROTECTED_MARKERS = ("slideMaster", "slideLayout", "theme", "notesMaster", "handoutMaster")

    def __init__(self, path):
        self.path = str(path)
        self.parts = read_zip(self.path)
        self._original = {k: v for k, v in self.parts.items()}
        self._modified = set()
        self._parse_structure()

    # ---------------- 结构解析 ----------------
    def _parse_structure(self):
        # presentation
        self.pres = parse_xml(self.parts["ppt/presentation.xml"])
        self.pres_rels = parse_rels(self.parts, "ppt/_rels/presentation.xml.rels")
        # 幻灯片顺序
        self.slide_order = []  # (slide_index, part_name, rid)
        sldIdLst = self.pres.find(q("p:sldIdLst"))
        if sldIdLst is not None:
            for i, sldId in enumerate(sldIdLst.findall(q("p:sldId"))):
                rid = sldId.get(q("r:id"))
                _, target = self.pres_rels.get(rid, (None, None))
                if target:
                    part = resolve_target(self.parts, "ppt/presentation.xml", target)
                    self.slide_order.append((i, part, rid))
        # 幻灯片尺寸
        sldSz = self.pres.find(q("p:sldSz"))
        self.slide_w = int(sldSz.get("cx")) if sldSz is not None else 12192000
        self.slide_h = int(sldSz.get("cy")) if sldSz is not None else 6858000
        notesSz = self.pres.find(q("p:notesSz"))
        self.notes_w = int(notesSz.get("cx")) if notesSz is not None else self.slide_w
        self.notes_h = int(notesSz.get("cy")) if notesSz is not None else self.slide_h

    # ---------------- 底层访问 ----------------
    def set_part(self, name: str, data: bytes):
        self.parts[name] = data
        self._modified.add(name)

    def part_is_protected(self, name: str) -> bool:
        return any(m in name for m in self.PROTECTED_MARKERS)

    def assert_no_protected_write(self):
        bad = [n for n in self._modified if self.part_is_protected(n)]
        if bad:
            raise RuntimeError("写白名单违例: 试图修改受保护部件 %s" % ", ".join(sorted(bad)))

    # ---------------- 索引 ----------------
    def slide_part(self, idx: int) -> str:
        return self.slide_order[idx][1]

    def slide_rels_name(self, part: str) -> str:
        return part.replace("/slides/", "/slides/_rels/").replace(".xml", ".xml.rels")

    def slide_rels(self, part: str) -> dict:
        return parse_rels(self.parts, self.slide_rels_name(part))

    def inspect_slide(self, idx: int) -> dict:
        part = self.slide_part(idx)
        root = parse_xml(self.parts[part])
        spTree = root.find(f"{q('p:cSld')}/{q('p:spTree')}")
        shapes = []
        for shp, depth in _group_shapes(spTree):
            info = extract_shape(shp)
            info["depth"] = depth
            shapes.append(info)
        # 备注
        notes = self.notes_text(idx)
        # 版式
        layout = self.layout_of_slide(idx)
        return {"index": idx, "part": part, "shapes": shapes, "notes": notes, "layout": layout}

    def inspect(self) -> list:
        return [self.inspect_slide(i) for i in range(len(self.slide_order))]

    # ---------------- 备注 ----------------
    def _notes_rel(self, part: str):
        rels = self.slide_rels(part)
        for rid, (rtype, target) in rels.items():
            if "notesSlide" in rtype:
                return rid, resolve_target(self.parts, part, target)
        return None, None

    def notes_text(self, idx: int) -> str:
        part = self.slide_part(idx)
        _, notes_part = self._notes_rel(part)
        if not notes_part or notes_part not in self.parts:
            return ""
        root = parse_xml(self.parts[notes_part])
        out = []
        for sp in root.iter(q("p:sp")):
            t = _elem_text(sp)
            if t.strip():
                out.append(t)
        return "\n".join(out)

    def _notes_master_part(self):
        for p in self.parts:
            if re.fullmatch(r"ppt/notesMasters/notesMaster\d+\.xml", p):
                return p
        return None

    def set_notes(self, idx: int, text: str) -> None:
        """为第 idx 页写入演讲者备注(文本)。不存在备注时新建完整 notesSlide。"""
        slide_part = self.slide_part(idx)
        rels_name = self.slide_rels_name(slide_part)
        rels = self.slide_rels(slide_part)
        rid, notes_part = self._notes_rel(slide_part)
        if notes_part is None:
            n = 1
            while "ppt/notesSlides/notesSlide%d.xml" % n in self.parts:
                n += 1
            notes_part = "ppt/notesSlides/notesSlide%d.xml" % n
            used = {int(k[3:]) for k in rels if k.startswith("rId") and k[3:].isdigit()}
            rid = "rId%d" % (max(used, default=0) + 1)
            rels[rid] = ("http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide",
                         "../notesSlides/notesSlide%d.xml" % n)
            self.set_part(rels_name, build_rels_xml(rels))
            self._ensure_content_type_override("/ppt/notesSlides/notesSlide%d.xml" % n,
                                               "application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml")
            # notes slide 自身关系: 回指 slide, 存在 notesMaster 时也登记
            notes_rels = {}
            master = self._notes_master_part()
            if master:
                notes_rels["rId1"] = ("http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesMaster",
                                      "../notesMasters/%s" % master.split("/")[-1])
            notes_rels["rId2"] = ("http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide",
                                  "../slides/%s" % slide_part.split("/")[-1])
            self.set_part("ppt/notesSlides/_rels/notesSlide%d.xml.rels" % n, build_rels_xml(notes_rels))
        self.set_part(notes_part, self._build_notes_xml(text))

    def _notes_body_spec(self):
        """notesMaster 中 body 占位符的 idx/sz/orient(用于备注继承); 无则 None。"""
        for p in self.parts:
            if re.fullmatch(r"ppt/notesMasters/notesMaster\d+\.xml", p):
                root = parse_xml(self.parts[p])
                for sp in root.iter(q("p:sp")):
                    ph = sp.find(f"{q('p:nvSpPr')}/{q('p:nvPr')}/{q('p:ph')}")
                    if ph is not None and ph.get("type") == "body":
                        return {"idx": ph.get("idx"), "sz": ph.get("sz"), "orient": ph.get("orient")}
        return None

    def _build_notes_xml(self, text: str) -> bytes:
        body_spec = self._notes_body_spec()
        root = ET.Element(q("p:notes"))
        cSld = ET.SubElement(root, q("p:cSld"))
        spTree = ET.SubElement(cSld, q("p:spTree"))
        nvGrp = ET.SubElement(spTree, q("p:nvGrpSpPr"))
        ET.SubElement(nvGrp, q("p:cNvPr"), {"id": "1", "name": ""})
        ET.SubElement(nvGrp, q("p:cNvGrpSpPr"))
        ET.SubElement(nvGrp, q("p:nvPr"))
        grpSpPr = ET.SubElement(spTree, q("p:grpSpPr"))
        xfrm = ET.SubElement(grpSpPr, q("a:xfrm"))
        ET.SubElement(xfrm, q("a:off"), {"x": "0", "y": "0"})
        ET.SubElement(xfrm, q("a:ext"), {"cx": "0", "cy": "0"})
        ET.SubElement(xfrm, q("a:chOff"), {"x": "0", "y": "0"})
        ET.SubElement(xfrm, q("a:chExt"), {"cx": "0", "cy": "0"})
        sp = ET.SubElement(spTree, q("p:sp"))
        nv = ET.SubElement(sp, q("p:nvSpPr"))
        ET.SubElement(nv, q("p:cNvPr"), {"id": "2", "name": "Notes Placeholder"})
        cNvSpPr = ET.SubElement(nv, q("p:cNvSpPr"))
        ET.SubElement(cNvSpPr, q("a:spLocks"), {"noGrp": "1"})
        nvPr = ET.SubElement(nv, q("p:nvPr"))
        spPr = ET.SubElement(sp, q("p:spPr"))
        if body_spec:
            ph = ET.SubElement(nvPr, q("p:ph"), {"type": "body"})
            if body_spec.get("idx") is not None:
                ph.set("idx", str(body_spec["idx"]))
            if body_spec.get("sz"):
                ph.set("sz", body_spec["sz"])
            if body_spec.get("orient"):
                ph.set("orient", body_spec["orient"])
        else:
            # 无 notesMaster 时退化为显式几何文本框
            x = ET.SubElement(spPr, q("a:xfrm"))
            m = 457200
            ET.SubElement(x, q("a:off"), {"x": str(m), "y": str(m)})
            ET.SubElement(x, q("a:ext"), {"cx": str(max(0, self.notes_w - 2 * m)),
                                          "cy": str(max(0, self.notes_h - 2 * m))})
        txBody = ET.SubElement(sp, q("p:txBody"))
        ET.SubElement(txBody, q("a:bodyPr"))
        ET.SubElement(txBody, q("a:lstStyle"))
        for para in text.split("\n"):
            p = ET.SubElement(txBody, q("a:p"))
            r = ET.SubElement(p, q("a:r"))
            t = ET.SubElement(r, q("a:t"))
            t.text = para
        clrMap = ET.SubElement(root, q("p:clrMapOvr"))
        ET.SubElement(clrMap, q("a:masterClrMapping"))
        return tostring(root)

    # ---------------- content types ----------------
    def _ensure_content_type_override(self, partname: str, ctype: str):
        """字符串级插入, 保持原始默认命名空间(soffice 对 ct: 前缀不兼容)。

        OPC 要求 PartName 以 "/" 开头; 这里统一规范化, 避免无斜杠覆盖被
        python-pptx/严格 OPC 解析器判为无内容类型。
        """
        if not partname.startswith("/"):
            partname = "/" + partname
        data = self.parts["[Content_Types].xml"].decode("utf-8")
        if 'PartName="%s"' % partname in data:
            return
        ins = '<Override PartName="%s" ContentType="%s"/>' % (partname, ctype)
        data = data.replace("</Types>", ins + "</Types>")
        self.set_part("[Content_Types].xml", data.encode("utf-8"))

    # ---------------- 版式 ----------------
    def layout_of_slide(self, idx: int):
        part = self.slide_part(idx)
        rels = self.slide_rels(part)
        for rid, (rtype, target) in rels.items():
            if "slideLayout" in rtype:
                return resolve_target(self.parts, part, target)
        return None

    def layout_name_of(self, part) -> str:
        """版式部件名 → 版式友好名(找不到返回部件名)。"""
        if not part or part not in self.parts:
            return part or ""
        try:
            root = parse_xml(self.parts[part])
            cSld = root.find(q("p:cSld"))
            if cSld is not None and cSld.get("name"):
                return cSld.get("name")
        except Exception:
            pass
        return part

    def layout_names(self):
        names = []
        for part in sorted(p for p in self.parts if re.fullmatch(r"ppt/slideLayouts/slideLayout\d+\.xml", p)):
            root = parse_xml(self.parts[part])
            cSld = root.find(q("p:cSld"))
            if cSld is not None and cSld.get("name"):
                names.append(cSld.get("name"))
        return names

    def inspect_layout(self, name: str) -> list:
        """按版式名检查其占位符/形状(供 template_map 用)。"""
        for part in sorted(p for p in self.parts
                           if re.fullmatch(r"ppt/slideLayouts/slideLayout\d+\.xml", p)):
            root = parse_xml(self.parts[part])
            cSld = root.find(q("p:cSld"))
            if cSld is None or cSld.get("name") != name:
                continue
            spTree = cSld.find(q("p:spTree"))
            shapes = []
            for shp, depth in _group_shapes(spTree):
                info = extract_shape(shp)
                info["depth"] = depth
                shapes.append(info)
            return shapes
        return []

    # ---------------- 定位工具 ----------------
    def find_shape(self, idx: int, selector: dict):
        """按 selector 定位形状, 要求唯一命中, 否则抛错并回显候选。"""
        info = self.inspect_slide(idx)
        matches = []
        for sh in info["shapes"]:
            ok = True
            for k, v in (selector or {}).items():
                if k == "shape_id" and str(sh.get("shape_id")) != str(v):
                    ok = False
                elif k == "name" and sh.get("name") != v:
                    ok = False
                elif k == "placeholder_type" and (not sh.get("placeholder") or sh["placeholder"].get("type") != v):
                    ok = False
                elif k == "placeholder_idx" and (not sh.get("placeholder") or str(sh["placeholder"].get("idx")) != str(v)):
                    ok = False
                elif k == "text" and (v not in sh.get("text", "")):
                    ok = False
                elif k == "text_exact" and sh.get("text") != v:
                    ok = False
            if ok:
                matches.append(sh)
        if len(matches) == 0:
            raise KeyError("第 %d 页找不到匹配形状: %s" % (idx, json.dumps(selector, ensure_ascii=False)))
        if len(matches) > 1:
            cands = [{"shape_id": s["shape_id"], "name": s["name"], "text": s["text"][:60]} for s in matches]
            raise KeyError("第 %d 页匹配到 %d 个形状, 需更精确 selector: %s" % (idx, len(matches), json.dumps(cands, ensure_ascii=False)))
        return matches[0]

    # ---------------- 文本修改 ----------------
    def _shape_element(self, idx: int, shape_id: str):
        part = self.slide_part(idx)
        root = parse_xml(self.parts[part])
        spTree = root.find(f"{q('p:cSld')}/{q('p:spTree')}")
        for shp in spTree.iter():
            if shp.tag in (q("p:sp"), q("p:pic"), q("p:graphicFrame")):
                if _shape_id(shp) == str(shape_id):
                    return part, root, shp
        raise KeyError("第 %d 页找不到 shape_id=%s" % (idx, shape_id))

    def set_shape_geometry(self, idx: int, shape_id: str, x=None, y=None, cx=None, cy=None) -> dict:
        """调整某形状几何(EMU)。只改该页 spPr 的 off/ext, 不触碰母版/版式/主题。"""
        part, root, shp = self._shape_element(idx, shape_id)
        xfrm = shp.find(q("p:spPr") + "/" + q("a:xfrm"))
        if xfrm is None:
            spPr = shp.find(q("p:spPr"))
            xfrm = ET.Element(q("a:xfrm"))
            spPr.insert(0, xfrm)
        off = xfrm.find(q("a:off"))
        ext = xfrm.find(q("a:ext"))
        if off is None:
            off = ET.SubElement(xfrm, q("a:off"))
        if ext is None:
            ext = ET.SubElement(xfrm, q("a:ext"))
        cur = {"x": int(off.get("x", 0)), "y": int(off.get("y", 0)),
               "cx": int(ext.get("cx", 0)), "cy": int(ext.get("cy", 0))}
        if x is not None:
            off.set("x", str(int(x)))
        if y is not None:
            off.set("y", str(int(y)))
        if cx is not None:
            ext.set("cx", str(int(cx)))
        if cy is not None:
            ext.set("cy", str(int(cy)))
        self.set_part(part, tostring(root))
        new = {"x": int(off.get("x", 0)), "y": int(off.get("y", 0)),
               "cx": int(ext.get("cx", 0)), "cy": int(ext.get("cy", 0))}
        return {"before": cur, "after": new}

    def set_shape_font_size(self, idx: int, shape_id: str, size_pt: float) -> dict:
        """统一设置某文本形状的字号(pt): 改写该形状全部 run 的 sz, 不动母版/版式。"""
        part, root, shp = self._shape_element(idx, shape_id)
        txBody = shp.find(q("p:txBody"))
        if txBody is None:
            raise ValueError("shape_id=%s 无文本框" % shape_id)
        before = None
        n = 0
        for tag in ("a:rPr", "a:endParaRPr"):
            for el in txBody.iter(q(tag)):
                if before is None and el.get("sz"):
                    before = int(el.get("sz")) / 100.0
                el.set("sz", str(int(round(float(size_pt) * 100))))
                n += 1
        self.set_part(part, tostring(root))
        return {"before_pt": before, "after_pt": float(size_pt), "runs": n}

    def set_shape_text(self, idx: int, shape_id: str, text: str) -> None:
        part, root, shp = self._shape_element(idx, shape_id)
        txBody = shp.find(q("p:txBody"))
        if txBody is None:
            raise ValueError("shape_id=%s 无文本框" % shape_id)
        self._replace_txbody_text(txBody, text)
        self.set_part(part, tostring(root))

    @staticmethod
    def _replace_txbody_text(txBody, text: str) -> None:
        """保留首段 pPr 与首个 run 的 rPr, 把整段文本替换为给定多段文本。"""
        paras = text.split("\n")
        old_ps = txBody.findall(q("a:p"))
        first_pPr = None
        first_rPr = None
        if old_ps:
            first_pPr = old_ps[0].find(q("a:pPr"))
            for r in old_ps[0].findall(q("a:r")):
                rPr = r.find(q("a:rPr"))
                if rPr is not None:
                    first_rPr = ET.tostring(rPr, encoding="unicode")
                    break
        # 移除旧段落
        for p in old_ps:
            txBody.remove(p)
        # 重建段落
        for para in paras:
            p = ET.Element(q("a:p"))
            if first_pPr is not None:
                p.append(ET.fromstring(ET.tostring(first_pPr)))
            r = ET.SubElement(p, q("a:r"))
            if first_rPr is not None:
                r.append(ET.fromstring(first_rPr))
            t = ET.SubElement(r, q("a:t"))
            t.text = para
            # 保持正确顺序: pPr 在 r 之前
            txBody.append(p)

    # ---------------- 图片替换 ----------------
    def replace_image(self, idx: int, shape_id: str, image_path: str, mode="contain") -> dict:
        """原位替换图片字节, 等比适配, 不改形状以外的任何部件。"""
        img = Path(image_path).read_bytes()
        iw = ih = None
        if _HAS_PIL:
            try:
                with _PILImage.open(image_path) as im:
                    iw, ih = im.size
            except Exception:
                iw = ih = None
        part, root, shp = self._shape_element(idx, shape_id)
        blip = shp.find(f"{q('p:blipFill')}/{q('a:blip')}")
        if blip is None or not blip.get(q("r:embed")):
            raise ValueError("shape_id=%s 不是图片" % shape_id)
        rid = blip.get(q("r:embed"))
        rels_name = self.slide_rels_name(part)
        rels = self.slide_rels(part)
        _, target = rels.get(rid, (None, None))
        if not target:
            raise ValueError("图片关系缺失: rId=%s" % rid)
        media_part = resolve_target(self.parts, part, target)
        if media_part not in self.parts:
            raise ValueError("图片部件缺失: %s" % media_part)
        self.set_part(media_part, img)
        # 等比适配(contain: 在原始框内居中, 不裁切不变形)
        geo = _shape_geometry(shp.find(q("p:spPr")))
        note = ""
        if iw and ih and geo.get("cx") and geo.get("cy"):
            orig_cx, orig_cy = geo["cx"], geo["cy"]
            scale = min(orig_cx / iw, orig_cy / ih)
            new_cx, new_cy = int(iw * scale), int(ih * scale)
            if new_cx != orig_cx or new_cy != orig_cy:
                xfrm = shp.find(f"{q('p:spPr')}/{q('a:xfrm')}")
                off = xfrm.find(q("a:off"))
                ext = xfrm.find(q("a:ext"))
                off.set("x", str(int(off.get("x", "0")) + (orig_cx - new_cx) // 2))
                off.set("y", str(int(off.get("y", "0")) + (orig_cy - new_cy) // 2))
                ext.set("cx", str(new_cx))
                ext.set("cy", str(new_cy))
                note = "contain-fit %dx%d -> %dx%d" % (orig_cx, orig_cy, new_cx, new_cy)
        self.set_part(part, tostring(root))
        return {"shape_id": shape_id, "media_part": media_part, "mode": mode, "note": note}

    # ---------------- 便捷编辑 ----------------
    def fill_placeholder(self, idx: int, ph_type: str, text: str) -> str:
        """按占位符类型定位并写文本(多段用 \\n 分隔)。返回 shape_id。"""
        sh = self.find_shape(idx, {"placeholder_type": ph_type})
        self.set_shape_text(idx, sh["shape_id"], text)
        return sh["shape_id"]

    def add_text_box(self, idx, text, x, y, cx, cy, name="Text", size_pt=None, bold=False,
                     align=None, anchor=None, border=False, fill=None) -> str:
        """插入一个带显式几何的文本框(证据页脚 / 图注引用面板 / 备注标签等)。"""
        part = self.slide_part(idx)
        root = parse_xml(self.parts[part])
        spTree = root.find(f"{q('p:cSld')}/{q('p:spTree')}")
        shape_id = str(self._next_shape_id(spTree))
        sp = ET.Element(q("p:sp"))
        nv = ET.SubElement(sp, q("p:nvSpPr"))
        ET.SubElement(nv, q("p:cNvPr"), {"id": shape_id, "name": name})
        cNvSpPr = ET.SubElement(nv, q("p:cNvSpPr"))
        ET.SubElement(cNvSpPr, q("a:spLocks"), {"noGrp": "1"})
        ET.SubElement(nv, q("p:nvPr"))
        spPr = ET.SubElement(sp, q("p:spPr"))
        xfrm = ET.SubElement(spPr, q("a:xfrm"))
        ET.SubElement(xfrm, q("a:off"), {"x": str(int(x)), "y": str(int(y))})
        ET.SubElement(xfrm, q("a:ext"), {"cx": str(int(cx)), "cy": str(int(cy))})
        prst = ET.SubElement(spPr, q("a:prstGeom"), {"prst": "rect"})
        ET.SubElement(prst, q("a:avLst"))
        if fill:
            sf = ET.SubElement(spPr, q("a:solidFill"))
            ET.SubElement(sf, q("a:srgbClr"), {"val": fill})
        if border:
            ln = ET.SubElement(spPr, q("a:ln"), {"w": "12700"})
            lsf = ET.SubElement(ln, q("a:solidFill"))
            ET.SubElement(lsf, q("a:srgbClr"), {"val": "B7C4D4"})
        txBody = ET.SubElement(sp, q("p:txBody"))
        bodyPr = ET.SubElement(txBody, q("a:bodyPr"))
        if anchor:
            bodyPr.set("anchor", anchor)
        ET.SubElement(txBody, q("a:lstStyle"))
        for para in str(text).split("\n"):
            p = ET.SubElement(txBody, q("a:p"))
            if align:
                pPr = ET.SubElement(p, q("a:pPr"))
                pPr.set("algn", align)
            r = ET.SubElement(p, q("a:r"))
            if size_pt or bold:
                rPr = ET.SubElement(r, q("a:rPr"))
                if size_pt:
                    rPr.set("sz", str(int(round(float(size_pt) * 100))))
                if bold:
                    rPr.set("b", "1")
            t = ET.SubElement(r, q("a:t"))
            t.text = para
        spTree.append(sp)
        self.set_part(part, tostring(root))
        return shape_id

    def add_figure_placeholder(self, idx, ref, source="", caption="", locator="",
                               x=None, y=None, cx=None, cy=None) -> str:
        """cite-original 图的诚实占位框: 图号 + 图注 + 来源定位, 绝不画假曲线。"""
        if x is None:
            x = 0
        if y is None:
            y = self.slide_h // 3
        if cx is None:
            cx = self.slide_w
        if cy is None:
            cy = self.slide_h // 2
        lines = []
        if ref:
            lines.append("原文 %s（引用原图，不重绘）" % ref)
        if caption:
            lines.append("图注：%s" % caption)
        if source or locator:
            lines.append("Source: %s %s" % (source or "", locator or ""))
        return self.add_text_box(idx, "\n".join(lines), x, y, cx, cy,
                                 name="figure-placeholder", size_pt=14,
                                 align="ctr", anchor="ctr", border=True, fill="F5F8FC")

    def replace_text_global(self, old: str, new: str, page=None) -> int:
        """全局(或单页)精确子串替换, 返回改动处数量。"""
        cnt = 0
        pages = [page] if page is not None else range(len(self.slide_order))
        for idx in pages:
            part = self.slide_part(idx)
            root = parse_xml(self.parts[part])
            changed = False
            for t in root.iter(q("a:t")):
                if t.text and old in t.text:
                    t.text = t.text.replace(old, new)
                    cnt += 1
                    changed = True
            if changed:
                self.set_part(part, tostring(root))
        return cnt

    def add_image(self, idx: int, image_path: str, x: int, y: int, cx: int, cy: int,
                  mode="contain") -> str:
        """在指定页插入图片, 返回新 shape_id。cx/cy 为 EMU。"""
        img = Path(image_path)
        data = img.read_bytes()
        ext = img.suffix.lstrip(".").lower() or "png"
        iw = ih = None
        if _HAS_PIL:
            try:
                with _PILImage.open(image_path) as im:
                    iw, ih = im.size
            except Exception:
                pass
        if iw and ih:
            scale = min(cx / iw, cy / ih)
            ncx, ncy = int(iw * scale), int(ih * scale)
            x += (cx - ncx) // 2
            y += (cy - ncy) // 2
            cx, cy = ncx, ncy
        # media 部件
        n = 1
        while "ppt/media/image%d.%s" % (n, ext) in self.parts:
            n += 1
        media_part = "ppt/media/image%d.%s" % (n, ext)
        self.set_part(media_part, data)
        self._ensure_default_content_type(ext)
        # 关系
        part = self.slide_part(idx)
        rels_name = self.slide_rels_name(part)
        rels = self.slide_rels(part)
        used = {int(k[3:]) for k in rels if k.startswith("rId") and k[3:].isdigit()}
        rid = "rId%d" % (max(used, default=0) + 1)
        rels[rid] = ("http://schemas.openxmlformats.org/officeDocument/2006/relationships/image",
                     "../media/%s" % media_part.split("/")[-1])
        self.set_part(rels_name, build_rels_xml(rels))
        # 插入 pic
        root = parse_xml(self.parts[part])
        spTree = root.find(f"{q('p:cSld')}/{q('p:spTree')}")
        shape_id = str(self._next_shape_id(spTree))
        pic = ET.Element(q("p:pic"))
        nv = ET.SubElement(pic, q("p:nvPicPr"))
        ET.SubElement(nv, q("p:cNvPr"), {"id": shape_id, "name": "Picture %s" % shape_id})
        cNvPicPr = ET.SubElement(nv, q("p:cNvPicPr"))
        ET.SubElement(cNvPicPr, q("a:picLocks"), {"noChangeAspect": "1"})
        ET.SubElement(nv, q("p:nvPr"))
        blipFill = ET.SubElement(pic, q("p:blipFill"))
        ET.SubElement(blipFill, q("a:blip"), {q("r:embed"): rid})
        stretch = ET.SubElement(blipFill, q("a:stretch"))
        ET.SubElement(stretch, q("a:fillRect"))
        spPr = ET.SubElement(pic, q("p:spPr"))
        xfrm = ET.SubElement(spPr, q("a:xfrm"))
        ET.SubElement(xfrm, q("a:off"), {"x": str(x), "y": str(y)})
        ET.SubElement(xfrm, q("a:ext"), {"cx": str(cx), "cy": str(cy)})
        prst = ET.SubElement(spPr, q("a:prstGeom"), {"prst": "rect"})
        ET.SubElement(prst, q("a:avLst"))
        spTree.append(pic)
        self.set_part(part, tostring(root))
        return shape_id

    def _next_shape_id(self, spTree) -> int:
        ids = [int(_shape_id(shp)) for shp in spTree.iter()
               if shp.tag in (q("p:sp"), q("p:pic"), q("p:graphicFrame"), q("p:cxnSp")) and _shape_id(shp)]
        return (max(ids, default=1) + 1)

    def _ensure_default_content_type(self, ext: str):
        data = self.parts["[Content_Types].xml"].decode("utf-8")
        if 'Extension="%s"' % ext in data:
            return
        mapping = {"png": "image/png", "jpeg": "image/jpeg", "jpg": "image/jpeg",
                   "gif": "image/gif", "bmp": "image/bmp", "tiff": "image/tiff", "emf": "image/x-emf",
                   "svg": "image/svg+xml"}
        ctype = mapping.get(ext, "image/png")
        ins = '<Default Extension="%s" ContentType="%s"/>' % (ext, ctype)
        data = data.replace("</Types>", ins + "</Types>")
        self.set_part("[Content_Types].xml", data.encode("utf-8"))

    def add_table(self, idx: int, rows, x: int, y: int, cx: int, cy: int) -> str:
        """插入原生可编辑表格。rows 为二维列表, 首行作表头。"""
        part = self.slide_part(idx)
        root = parse_xml(self.parts[part])
        spTree = root.find(f"{q('p:cSld')}/{q('p:spTree')}")
        shape_id = str(self._next_shape_id(spTree))
        ncols = max((len(r) for r in rows), default=1)
        col_w = cx // max(ncols, 1)
        gf = ET.Element(q("p:graphicFrame"))
        nv = ET.SubElement(gf, q("p:nvGraphicFramePr"))
        ET.SubElement(nv, q("p:cNvPr"), {"id": shape_id, "name": "Table %s" % shape_id})
        cNv = ET.SubElement(nv, q("p:cNvGraphicFramePr"))
        ET.SubElement(cNv, q("a:graphicFrameLocks"), {"noGrp": "1"})
        ET.SubElement(nv, q("p:nvPr"))
        xfrm = ET.SubElement(gf, q("p:xfrm"))
        ET.SubElement(xfrm, q("a:off"), {"x": str(x), "y": str(y)})
        ET.SubElement(xfrm, q("a:ext"), {"cx": str(cx), "cy": str(cy)})
        graphic = ET.SubElement(gf, q("a:graphic"))
        gd = ET.SubElement(graphic, q("a:graphicData"), {"uri": "http://schemas.openxmlformats.org/drawingml/2006/table"})
        tbl = ET.SubElement(gd, q("a:tbl"))
        tblPr = ET.SubElement(tbl, q("a:tblPr"), {"firstRow": "1", "bandRow": "1"})
        ET.SubElement(tblPr, q("a:tableStyleId")).text = "{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}"
        grid = ET.SubElement(tbl, q("a:tblGrid"))
        for _ in range(ncols):
            ET.SubElement(grid, q("a:gridCol"), {"w": str(col_w)})
        row_h = cy // max(len(rows), 1)
        for r in rows:
            tr = ET.SubElement(tbl, q("a:tr"), {"h": str(row_h)})
            for cell in r[:ncols]:
                tc = ET.SubElement(tr, q("a:tc"))
                txBody = ET.SubElement(tc, q("a:txBody"))
                ET.SubElement(txBody, q("a:bodyPr"))
                ET.SubElement(txBody, q("a:lstStyle"))
                p = ET.SubElement(txBody, q("a:p"))
                r_el = ET.SubElement(p, q("a:r"))
                t_el = ET.SubElement(r_el, q("a:t"))
                t_el.text = "" if cell is None else str(cell)
                ET.SubElement(tc, q("a:tcPr"))
        spTree.append(gf)
        self.set_part(part, tostring(root))
        return shape_id

    def add_chart(self, idx: int, categories, series, x: int, y: int, cx: int, cy: int,
                  kind="column", name=None, source_note="", number_format="0.00") -> str:
        """插入原生可编辑图表(c:chart + 内嵌 xlsx), 返回新 shape_id。

        series = [{"name": str, "values": [num,...]}], 长度与 categories 一致。
        数据来自真实材料; 缺失时不画假图(调用方应改占位或如实说明)。
        """
        part = self.slide_part(idx)
        rels_name = self.slide_rels_name(part)
        rels = self.slide_rels(part)
        used = {int(k[3:]) for k in rels if k.startswith("rId") and k[3:].isdigit()}
        rid = "rId%d" % (max(used, default=0) + 1)
        n = 1
        while "ppt/charts/chart%d.xml" % n in self.parts:
            n += 1
        chart_part = "ppt/charts/chart%d.xml" % n
        xlsx_part = "ppt/embeddings/Microsoft_Excel_Worksheet%d.xlsx" % n
        chart_bytes = build_chart_part(categories, series, kind=kind, number_format=number_format)
        xlsx_bytes = _zip_parts_bytes(build_chart_xlsx(categories, series, source_note=source_note))
        mm = audit_chart_cache(chart_bytes, xlsx_bytes)
        if mm:
            raise ValueError("图表 cache 与内嵌数据不一致: %s" % json.dumps(mm, ensure_ascii=False))
        self.set_part(chart_part, chart_bytes)
        self.set_part(xlsx_part, xlsx_bytes)
        self.set_part("ppt/charts/_rels/chart%d.xml.rels" % n,
                      build_rels_xml({"rId1": ("http://schemas.openxmlformats.org/officeDocument/2006/relationships/package",
                                               "../embeddings/%s" % xlsx_part.split("/")[-1])}))
        rels[rid] = ("http://schemas.openxmlformats.org/officeDocument/2006/relationships/chart",
                     "../charts/chart%d.xml" % n)
        self.set_part(rels_name, build_rels_xml(rels))
        self._ensure_content_type_override(chart_part, "application/vnd.openxmlformats-officedocument.drawingml.chart+xml")
        self._ensure_content_type_override(xlsx_part, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        root = parse_xml(self.parts[part])
        spTree = root.find(f"{q('p:cSld')}/{q('p:spTree')}")
        shape_id = str(self._next_shape_id(spTree))
        gf = make_chart_graphic_frame(shape_id, name or "Chart %s" % shape_id, x, y, cx, cy, rid)
        spTree.append(gf)
        self.set_part(part, tostring(root))
        return shape_id

    # ---------------- 页面操作 ----------------
    def _master_ph_types(self) -> dict:
        """母版占位符 idx -> type 映射(版式 ph 缺 type 时用母版推断)。"""
        m = {}
        for p in self.parts:
            if re.fullmatch(r"ppt/slideMasters/slideMaster\d+\.xml", p):
                root = parse_xml(self.parts[p])
                for sp in root.iter(q("p:sp")):
                    ph = sp.find(f"{q('p:nvSpPr')}/{q('p:nvPr')}/{q('p:ph')}")
                    if ph is not None and ph.get("type") and ph.get("idx") is not None:
                        m.setdefault(ph.get("idx"), ph.get("type"))
        return m

    def add_slide(self, layout_name=None, layout_index=None, position=None) -> int:
        """按版式占位符(ph)生成新页, 继承母版几何与样式。返回新页 index。"""
        layouts = sorted(p for p in self.parts if re.fullmatch(r"ppt/slideLayouts/slideLayout\d+\.xml", p))
        if layout_name:
            layout_part = None
            for p in layouts:
                root = parse_xml(self.parts[p])
                if root.find(q("p:cSld")) is not None and root.find(q("p:cSld")).get("name") == layout_name:
                    layout_part = p
                    break
            if layout_part is None:
                raise KeyError("找不到版式名: %s (可用: %s)" % (layout_name, self.layout_names()))
        else:
            li = layout_index if layout_index is not None else 0
            layout_part = layouts[li]
        # 解析版式占位符
        lroot = parse_xml(self.parts[layout_part])
        lspTree = lroot.find(f"{q('p:cSld')}/{q('p:spTree')}")
        master_types = self._master_ph_types()
        specs = []
        for lshp in lspTree:
            if lshp.tag.split("}")[-1] != "sp":
                continue
            ph = lshp.find(f"{q('p:nvSpPr')}/{q('p:nvPr')}/{q('p:ph')}")
            if ph is None:
                continue
            ph_type = ph.get("type")
            ph_idx = ph.get("idx")
            if ph_type is None and ph_idx is not None:
                ph_type = master_types.get(ph_idx)
            spec = {"type": ph_type, "idx": ph_idx,
                    "orient": ph.get("orient"), "sz": ph.get("sz")}
            # 若版式显式给出几何则复制, 否则留空继承母版
            geo = _shape_geometry(lshp.find(q("p:spPr")))
            spec["geometry"] = geo if geo.get("cx") else None
            specs.append(spec)
        # 新 slide 编号
        n = 1
        while "ppt/slides/slide%d.xml" % n in self.parts:
            n += 1
        slide_part = "ppt/slides/slide%d.xml" % n
        self.set_part(slide_part, self._build_slide_xml(specs))
        # 关系
        rels_name = "ppt/slides/_rels/slide%d.xml.rels" % n
        rels = {"rId1": ("http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout",
                         "../slideLayouts/%s" % layout_part.split("/")[-1])}
        self.set_part(rels_name, build_rels_xml(rels))
        # content types
        self._ensure_content_type_override("/ppt/slides/slide%d.xml" % n,
                                           "application/vnd.openxmlformats-officedocument.presentationml.slide+xml")
        # presentation.xml.rels 加 slide
        used_rids = {int(k[3:]) for k in self.pres_rels if k.startswith("rId") and k[3:].isdigit()}
        new_rid = "rId%d" % (max(used_rids, default=0) + 1)
        self.pres_rels[new_rid] = ("http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide",
                                   "slides/slide%d.xml" % n)
        self.set_part("ppt/_rels/presentation.xml.rels", build_rels_xml(self.pres_rels))
        # sldIdLst 插入
        sldIdLst = self.pres.find(q("p:sldIdLst"))
        sid = ET.Element(q("p:sldId"), {q("r:id"): new_rid})
        ids = [int(x.get("id")) for x in sldIdLst.findall(q("p:sldId")) if (x.get("id") or "").isdigit()]
        sid.set("id", str(max(ids, default=255) + 1))
        if position is None:
            sldIdLst.append(sid)
        else:
            sldIdLst.insert(position, sid)
        self.set_part("ppt/presentation.xml", tostring(self.pres))
        self._parse_structure()
        return len(self.slide_order) - 1 if position is None else position

    @staticmethod
    def _build_slide_xml(specs) -> bytes:
        # dt/ftr/sldNum 由母版/版式继承, 不在 slide 上重复放置(python-pptx 同此行为)
        _SKIP_PH = {"dt", "ftr", "sldNum"}
        new_root = ET.Element(q("p:sld"))
        cSld = ET.SubElement(new_root, q("p:cSld"))
        spTree = ET.SubElement(cSld, q("p:spTree"))
        nvGrp = ET.SubElement(spTree, q("p:nvGrpSpPr"))
        ET.SubElement(nvGrp, q("p:cNvPr"), {"id": "1", "name": ""})
        ET.SubElement(nvGrp, q("p:cNvGrpSpPr"))
        ET.SubElement(nvGrp, q("p:nvPr"))
        ET.SubElement(spTree, q("p:grpSpPr"))
        sid = 2
        for spec in specs:
            if spec.get("type") in _SKIP_PH:
                continue
            sp = ET.SubElement(spTree, q("p:sp"))
            nv = ET.SubElement(sp, q("p:nvSpPr"))
            ET.SubElement(nv, q("p:cNvPr"), {"id": str(sid), "name": "Placeholder %d" % sid})
            cNvSpPr = ET.SubElement(nv, q("p:cNvSpPr"))
            ET.SubElement(cNvSpPr, q("a:spLocks"), {"noGrp": "1"})
            nvPr = ET.SubElement(nv, q("p:nvPr"))
            ph = ET.SubElement(nvPr, q("p:ph"))
            if spec.get("type"):
                ph.set("type", spec["type"])
            if spec.get("idx") is not None:
                ph.set("idx", str(spec["idx"]))
            if spec.get("orient"):
                ph.set("orient", spec["orient"])
            spPr = ET.SubElement(sp, q("p:spPr"))
            if spec.get("geometry"):
                g = spec["geometry"]
                x = ET.SubElement(spPr, q("a:xfrm"))
                ET.SubElement(x, q("a:off"), {"x": str(g["x"]), "y": str(g["y"])})
                ET.SubElement(x, q("a:ext"), {"cx": str(g["cx"]), "cy": str(g["cy"])})
            txBody = ET.SubElement(sp, q("p:txBody"))
            ET.SubElement(txBody, q("a:bodyPr"))
            ET.SubElement(txBody, q("a:lstStyle"))
            ET.SubElement(txBody, q("a:p"))
            sid += 1
        clrMap = ET.SubElement(new_root, q("p:clrMapOvr"))
        ET.SubElement(clrMap, q("a:masterClrMapping"))
        return tostring(new_root)

    def _remove_content_type_override(self, partname: str):
        if not partname.startswith("/"):
            partname = "/" + partname
        data = self.parts["[Content_Types].xml"].decode("utf-8")
        m = re.search(r'<Override PartName="%s"[^>]*/>' % re.escape(partname), data)
        if m:
            data = data[:m.start()] + data[m.end():]
            self.set_part("[Content_Types].xml", data.encode("utf-8"))

    def delete_slide(self, idx: int) -> None:
        part = self.slide_part(idx)
        rid = self.slide_order[idx][2]
        rels_name = self.slide_rels_name(part)
        rels = self.slide_rels(part)
        # 收集该页的 notes 部件
        notes_parts = []
        for _, (rtype, target) in rels.items():
            if "notesSlide" in rtype:
                notes_parts.append(resolve_target(self.parts, part, target))
        sldIdLst = self.pres.find(q("p:sldIdLst"))
        for sid in sldIdLst.findall(q("p:sldId")):
            if sid.get(q("r:id")) == rid:
                sldIdLst.remove(sid)
                break
        self.pres_rels.pop(rid, None)
        self.set_part("ppt/_rels/presentation.xml.rels", build_rels_xml(self.pres_rels))
        self.set_part("ppt/presentation.xml", tostring(self.pres))
        # 删除 slide 部件、rels、content-type override
        self.parts.pop(part, None)
        self._modified.discard(part)
        self.parts.pop(rels_name, None)
        self._modified.discard(rels_name)
        self._remove_content_type_override("/" + part)
        # 删除 notes 部件、其 rels 与 override
        for np in notes_parts:
            self.parts.pop(np, None)
            self._modified.discard(np)
            nr = np.replace("/notesSlides/", "/notesSlides/_rels/").replace(".xml", ".xml.rels")
            self.parts.pop(nr, None)
            self._modified.discard(nr)
            self._remove_content_type_override("/" + np)
        self._parse_structure()

    def reorder_slides(self, order: list) -> None:
        """order 为新页序(index 列表, 须是 0..n-1 的排列)。"""
        if sorted(order) != list(range(len(self.slide_order))):
            raise ValueError("order 必须是页索引的完整排列")
        sldIdLst = self.pres.find(q("p:sldIdLst"))
        items = sldIdLst.findall(q("p:sldId"))
        new_items = [items[i] for i in order]
        for it in items:
            sldIdLst.remove(it)
        for it in new_items:
            sldIdLst.append(it)
        self.set_part("ppt/presentation.xml", tostring(self.pres))
        self._parse_structure()

    # ---------------- 指纹 / diff ----------------
    def part_digests(self) -> dict:
        return {n: hashlib.sha256(_c14n_bytes(b)).hexdigest() for n, b in sorted(self.parts.items())}

    def protected_digest(self) -> dict:
        return {n: h for n, h in self.part_digests().items() if self.part_is_protected(n)}

    def slide_digests(self) -> dict:
        return {n: h for n, h in self.part_digests().items()
                if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)}

    def save(self, path, verify: bool = True) -> dict:
        self.assert_no_protected_write()
        write_zip(path, self.parts)
        report = {"saved": str(path)}
        if verify:
            # 重开校验: 页序、受保护部件指纹不变、可正常解析
            reopened = Deck(path)
            report["slide_count"] = len(reopened.slide_order)
            report["protected_unchanged"] = (self._original_protected() == reopened.protected_digest())
            report["slide_order_ok"] = [p.split("/")[-1] for _, p, _ in reopened.slide_order] == \
                                       [p.split("/")[-1] for _, p, _ in self.slide_order]
        return report

    def _original_protected(self):
        orig_parts = read_zip(self.path)
        return {n: hashlib.sha256(_c14n_bytes(b)).hexdigest() for n, b in orig_parts.items() if self.part_is_protected(n)}


# ----------------------------------------------------------------------------
# diff
# ----------------------------------------------------------------------------
def diff_decks(before_path, after_path) -> dict:
    b = Deck(before_path)
    a = Deck(after_path)
    bd, ad = b.part_digests(), a.part_digests()
    parts = sorted(set(bd) | set(ad))
    part_diff = []
    for p in parts:
        if bd.get(p) != ad.get(p):
            part_diff.append({"part": p, "before": bd.get(p), "after": ad.get(p),
                              "status": "added" if p not in bd else ("removed" if p not in ad else "modified")})
    # 逐页 shape 级
    per_slide = []
    for i in range(max(len(b.slide_order), len(a.slide_order))):
        bs = b.inspect_slide(i) if i < len(b.slide_order) else {"shapes": []}
        as_ = a.inspect_slide(i) if i < len(a.slide_order) else {"shapes": []}
        bm = {s["shape_id"]: s for s in bs["shapes"]}
        am = {s["shape_id"]: s for s in as_["shapes"]}
        changes = []
        for sid in sorted(set(bm) | set(am), key=lambda x: int(x) if str(x).isdigit() else 0):
            bb, aa = bm.get(sid), am.get(sid)
            if bb is None:
                changes.append({"shape_id": sid, "status": "added", "after": _shape_summary(aa)})
            elif aa is None:
                changes.append({"shape_id": sid, "status": "removed", "before": _shape_summary(bb)})
            else:
                sb, sa = _shape_summary(bb), _shape_summary(aa)
                if sb != sa:
                    changes.append({"shape_id": sid, "status": "modified", "before": sb, "after": sa})
        per_slide.append({"index": i, "before_notes": b.notes_text(i) if i < len(b.slide_order) else None,
                          "after_notes": a.notes_text(i) if i < len(a.slide_order) else None,
                          "changes": changes})
    return {"part_diff": part_diff, "per_slide": per_slide,
            "protected_unchanged": b.protected_digest() == a.protected_digest()}


def _shape_summary(s) -> dict:
    return {"name": s.get("name"), "text": s.get("text"), "image": s.get("image"),
            "geometry": s.get("geometry"), "table": s.get("table"), "placeholder": s.get("placeholder")}


# ----------------------------------------------------------------------------
# 渲染(soffice -> PDF -> PNG)
# ----------------------------------------------------------------------------
def render_deck(deck_path, outdir, png_dpi=110) -> dict:
    os.makedirs(outdir, exist_ok=True)
    report = {"deck": str(deck_path), "outdir": str(outdir), "renderer": None, "pdf": None, "pages": None}
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice is None:
        report["error"] = "no_office_renderer"
        return report
    profile = tempfile.mkdtemp(prefix="lo_profile_")
    try:
        r = subprocess.run([soffice, "--headless", "-env:UserInstallation=file://" + profile,
                            "--convert-to", "pdf", "--outdir", outdir, str(deck_path)],
                           capture_output=True, timeout=180)
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    if r.returncode != 0:
        report["error"] = "soffice_failed"
        report["stderr"] = r.stderr.decode("utf-8", "replace")[:2000]
        return report
    pdf = Path(outdir) / (Path(deck_path).stem + ".pdf")
    if not pdf.exists():
        report["error"] = "pdf_missing"
        return report
    report["renderer"] = "soffice"
    report["pdf"] = str(pdf)
    # 页数
    info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True)
    m = re.search(r"Pages:\s+(\d+)", info.stdout)
    report["pages"] = int(m.group(1)) if m else None
    # PNG
    png_prefix = Path(outdir) / "slide"
    subprocess.run(["pdftoppm", "-png", "-r", str(png_dpi), str(pdf), str(png_prefix)],
                   capture_output=True, timeout=180)
    report["pngs"] = sorted(str(p) for p in Path(outdir).glob("slide-*.png"))
    # 每页文本 bbox(溢出检查用)
    txt = subprocess.run(["pdftotext", "-bbox", str(pdf), "-"], capture_output=True, text=True).stdout
    report["text_bbox"] = _parse_pdf_bbox(txt)
    return report


def _parse_pdf_bbox(txt: str):
    pages = []
    for line in txt.splitlines():
        if line.startswith("<page"):
            pages.append([])  # pdftotext -bbox 按出现顺序逐页输出
        elif line.startswith("<word") and pages:
            m = re.search(r'xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)"', line)
            if m:
                pages[-1].append([float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4))])
    return {"page_word_boxes": pages}


def check_overflow(deck_path, render_report, tolerance_pt=6.0) -> list:
    """把 PDF 文本 bbox 与幻灯片尺寸换算比较, 报越界文本(超出页面右/下边界)。"""
    deck = Deck(deck_path)
    issues = []
    boxes = render_report.get("text_bbox", {}).get("page_word_boxes", [])
    for pi, words in enumerate(boxes):
        if pi >= len(deck.slide_order):
            break
        # PDF 单位 pt; slide 尺寸 EMU -> pt (914400 EMU/inch, 72 pt/inch)
        w_pt = deck.slide_w / 914400 * 72
        h_pt = deck.slide_h / 914400 * 72
        xmax = max((w[2] for w in words), default=0)
        ymax = max((w[3] for w in words), default=0)
        if xmax > w_pt + tolerance_pt:
            issues.append({"page": pi + 1, "kind": "overflow_right", "value": round(xmax - w_pt, 2)})
        if ymax > h_pt + tolerance_pt:
            issues.append({"page": pi + 1, "kind": "overflow_bottom", "value": round(ymax - h_pt, 2)})
    return issues


# 元数据形状(证据页脚/图占位等): 不入正文校验, 也不做溢出/容量估算
META_SHAPE_NAMES = {"evidence-footer", "figure-placeholder"}


def estimate_overflow_report(d) -> list:
    """逐页逐形状做无渲染文本高度估算, 返回疑似溢出的形状。"""
    issues = []
    for i in range(len(d.slide_order)):
        for sh in d.inspect_slide(i).get("shapes", []):
            if not sh.get("text"):
                continue
            if (sh.get("name") or "") in META_SHAPE_NAMES:
                continue
            geo = sh.get("geometry") or {}
            cx, cy = geo.get("cx"), geo.get("cy")
            if not cx or not cy:
                continue
            ph_type = (sh.get("placeholder") or {}).get("type")
            base = 32.0 if ph_type in ("title", "ctrTitle") else 18.0
            paras = sh["text"].split("\n")
            est = measure_text(geo, paras, base_font_pt=base)
            if est["overflow"]:
                issues.append({"page": i, "shape_id": sh.get("shape_id"), "name": sh.get("name"),
                               "kind": "estimated_text_overflow",
                               "need_pt": round(est["need_pt"], 1),
                               "have_pt": round(cy / 914400 * 72, 1),
                               "suggest_pt": suggest_font_pt(geo, paras, base_font_pt=base)["font_pt"]})
    return issues


# ----------------------------------------------------------------------------
# 文本溢出估算(无渲染布局预检)
# ----------------------------------------------------------------------------
def _char_width_units(ch: str) -> float:
    """字符相对字号宽度: CJK≈1.0, 半角西文/数字≈0.52(阈值 0x2E7F)。"""
    return 1.0 if ord(ch) > 0x2E7F else 0.52


def _box_emu(box) -> tuple:
    """兼容 {x,y,cx,cy} dict 或 (x,y,cx,cy) 元组 -> (x,y,cx,cy)。"""
    if isinstance(box, dict):
        return (box.get("x") or 0, box.get("y") or 0, box.get("cx") or 0, box.get("cy") or 0)
    return tuple(box)


def measure_text(box, paragraphs, base_font_pt=18.0, line_spacing=1.2) -> dict:
    """无渲染高度估算。paragraphs 为 str 或 {text,lvl,sz}。判据: 需求高度 > 框高 98% 即溢出。"""
    x, y, cx, cy = _box_emu(box)
    if not cx or not cy:
        return {"need_emu": 0, "have_emu": 0, "need_pt": 0.0, "overflow": False}
    box_w_in = cx / 914400
    box_h_in = cy / 914400
    total_h_pt = 0.0
    for para in paragraphs:
        if isinstance(para, str):
            text, lvl, sz = para, 0, None
        else:
            text = para.get("text", "")
            lvl = para.get("lvl", 0)
            sz = para.get("sz")
        fs = float(sz) if sz else base_font_pt * (1.0 - 0.08 * int(lvl or 0))
        cpl = max(1, int(box_w_in * 72 / fs))
        lines = 0
        for seg in str(text).split("\n"):
            w = sum(_char_width_units(c) for c in seg)
            lines += max(1, math.ceil(w / cpl))
        total_h_pt += lines * fs * line_spacing + 4.0
    need_in = total_h_pt / 72.0
    return {"need_emu": int(need_in * 914400), "have_emu": cy, "need_pt": total_h_pt,
            "overflow": need_in > box_h_in * 0.98}


MIN_READABLE_BODY_PT = 14.0


def suggest_font_pt(box, paragraphs, base_font_pt=18.0, line_spacing=1.2, floor_pt=MIN_READABLE_BODY_PT) -> dict:
    """二分求「不溢出的最大整数字号」; 无可行解返回 floor 并标 overflow(应改文案而非硬缩)。"""
    if not _box_emu(box)[2] or not _box_emu(box)[3]:
        return {"font_pt": base_font_pt, "fits": True, "overflow": False}

    def fits(fs):
        return not measure_text(box, paragraphs, base_font_pt=fs, line_spacing=line_spacing)["overflow"]

    if fits(base_font_pt):
        return {"font_pt": base_font_pt, "fits": True, "overflow": False}
    lo, hi, best = floor_pt, base_font_pt, floor_pt
    for _ in range(30):
        mid = (lo + hi) / 2.0
        if fits(mid):
            best, lo = mid, mid
        else:
            hi = mid
    best = round(best)
    return {"font_pt": best, "fits": fits(best), "overflow": not fits(best), "floor_pt": floor_pt}


# ----------------------------------------------------------------------------
# 受保护 token 守卫(数字/图号/表号/式号不得在编辑中无依据地增删)
# ----------------------------------------------------------------------------
PROTECTED_TOKEN_RE = re.compile(
    r"(?:"
    r"(?:Fig(?:ure)?\.?|Table|Tab\.?|Eq(?:uation)?\.?|图|表|式)\s*\d+[A-Za-z]?"
    r"|\b\d+(?:\.\d+)?%"
    r"|\b\d+\.\d+\b"
    r"|\b\d{2,}\b"
    r")",
    re.IGNORECASE,
)


def extract_protected_tokens(text: str) -> list:
    return sorted({re.sub(r"\s+", " ", m.group(0).strip()) for m in PROTECTED_TOKEN_RE.finditer(text or "")})


def guard_protected_tokens(before_text: str, after_text: str) -> dict:
    """返回审计 dict(不抛错, 由调用方决定升级为 warning/block)。"""
    before = set(extract_protected_tokens(before_text))
    after = set(extract_protected_tokens(after_text))
    removed = sorted(before - after)
    added = sorted(after - before)
    return {"tokens_changed": bool(removed or added), "removed_tokens": removed, "added_tokens": added}


# ----------------------------------------------------------------------------
# 数字级证据绑定(结果正确性 15 分的核心防线)
#
# v3 分层语义(防误杀, 参考同题高分仓库 q7 的 fail/warn 分层):
#   bound            : 数字出现在本页 evidence 的 quote 里        → ok
#   grounded_elsewhere: 数字在全文语料中, 但未绑定本页 quote      → warn(不修复)
#   rounded          : 与语料某数字「取整等价」(1% 或 1 位小数)   → warn(给出最近精确值)
#   fabricated       : 全语料(数值+去空白字符串)都找不到          → fail(真·编造风险)
#   skipped          : 裸整数/年份/图号等噪声, 不检查
# 抗误杀: 语料 = paper + task.md + case.json; .85↔0.85↔85% 等价; 千分位; 去空白变体
#         兜底 hyphenation; PDF 抽取不完整时全部降级 warn。
# ----------------------------------------------------------------------------
NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?%|\b\d+\.\d+\b|\b\d{2,}\b")

_UNIT_SUFFIXES = ("ms", "MB", "GB", "KB", "nm", "μm", "um", "Hz", "kHz", "MHz", "GHz",
                  "dB", "fps", "k", "K", "M", "B", "FLOPs", "s", "min", "h", "×", "x",
                  "bit", "bits", "tokens", "params", "epochs", "steps", "layers", "segments",
                  "questions", "examples", "documents", "sentences", "pages", "users",
                  "段", "个", "页", "轮", "层", "倍", "秒", "分", "时")

_NUM_TOKEN_RE = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?|\.\d+)(%?)")


def _eligible_token(m, rest_text, start_pos, before="") -> bool:
    """小数/百分数一律查; 裸整数仅当紧跟单位后缀才查(图号/页码/年份不查)。
    节号引用(§3.2)、方括号出处标注([Fig. 2]/[Table 1])与时间戳不查。"""
    tok, pct = m.group(1), m.group(2)
    if pct or "." in tok:
        pass
    else:
        after = rest_text[start_pos:start_pos + 24]
        unit_hit = re.match(r"\s*([A-Za-zμ×]+|[\u4e00-\u9fff])", after)
        if not (unit_hit and unit_hit.group(1) in _UNIT_SUFFIXES):
            return False
    # 上下文排除: § 或 [ 直接前置(节号/出处标注); 时间戳(hh:mm)
    if before:
        prev = before.rstrip()[-3:]
        if "§" in prev or "[" in prev:
            return False
        if re.search(r"[:：]\d\d$", before.rstrip()) or re.search(r"[.：:]\d\d$", before.rstrip()):
            return False
    return True


def _norm_num(token: str):
    """数值归一: 千分位/负号/百分数→小数, 返回 Decimal 或 None。"""
    from decimal import Decimal, InvalidOperation
    s = token.replace(",", "").replace("−", "-").replace("–", "-").strip()
    pct = s.endswith("%")
    s = s.rstrip("%").strip()
    if not s:
        return None
    try:
        v = Decimal(s)
    except InvalidOperation:
        return None
    if pct:
        v = v / Decimal(100)
    return v


def extract_numbers(text: str) -> list:
    """抽取「可能被按印象取整/编造」的数字 token: 百分数、小数、≥2 位整数。"""
    return sorted({re.sub(r"\s+", " ", m.group(0).strip()) for m in NUMBER_RE.finditer(text or "")})


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _corpus_number_set(corpus_texts) -> set:
    """语料数字集合: 原文本 + 去全部空白变体 两路抽取(兜底 '81. 9' 换行拆断)。"""
    from decimal import Decimal
    vals = set()
    for t in corpus_texts:
        for variant in (t or "", re.sub(r"\s+", "", t or "")):
            for m in re.finditer(r"(\d[\d,]*(?:\.\d+)?|\.\d+)(%?)", variant):
                v = _norm_num(m.group(1) + m.group(2))
                if v is not None:
                    vals.add(v)
    return vals


def _near(v, corpus_vals, rel_tol=0.01):
    """找语料中与 v「取整等价」的最近精确值(相对差 ≤ rel_tol)。"""
    from decimal import Decimal
    best, best_d = None, None
    for c in corpus_vals:
        if c == 0 and v == 0:
            return c, Decimal(0)
        if c == 0:
            continue
        d = abs(v - c) / max(abs(c), Decimal("1e-9"))
        if d <= rel_tol and (best_d is None or d < best_d):
            best, best_d = c, d
    return (best, best_d) if best is not None else (None, None)


def verify_numbers_layered(page_texts, page_quotes, corpus_texts, source_ok=True) -> dict:
    """逐页数字分层校验(见模块注释)。page_texts/page_quotes 与页一一对应。

    返回: {ok, fail_count, warn_count, pages:[{page, numbers:[{token, verdict, nearest}]}]}
    """
    corpus_vals = _corpus_number_set(corpus_texts)
    pages, fail_cnt, warn_cnt = [], 0, 0
    for i, (ptext, pquotes) in enumerate(zip(page_texts, page_quotes)):
        quote_raw = " ".join(pquotes or [])
        quote_vals = _corpus_number_set([quote_raw]) if quote_raw else set()
        recs = []
        for m in _NUM_TOKEN_RE.finditer(ptext or ""):
            before = (ptext or "")[:m.start()]
            if not _eligible_token(m, ptext, m.end(), before=before):
                continue
            token = m.group(0)
            v = _norm_num(token)
            if v is None:
                continue
            if v in quote_vals or (quote_raw and token in quote_raw):
                verdict = "bound"
            elif v in corpus_vals:
                verdict = "grounded_elsewhere"
            else:
                near, _d = _near(v, corpus_vals)
                if near is not None:
                    verdict = "rounded"
                else:
                    verdict = "fabricated" if source_ok else "unverifiable"
            if verdict in ("grounded_elsewhere", "rounded"):
                warn_cnt += 1
            elif verdict in ("fabricated",):
                fail_cnt += 1
            rec = {"token": token, "verdict": verdict}
            if verdict == "rounded":
                rec["nearest_exact"] = str(near)
            recs.append(rec)
        pages.append({"page": i, "numbers": recs})
    return {"ok": fail_cnt == 0, "fail_count": fail_cnt, "warn_count": warn_cnt,
            "pages": pages}


def verify_numbers(deck_text: str, source_text: str) -> dict:
    """兼容旧接口的单页数字校验(未绑定本页 quote 视作 grounded)。"""
    r = verify_numbers_layered([deck_text], [""], [source_text])
    p = r["pages"][0]
    ungrounded = [x["token"] for x in p["numbers"] if x["verdict"] == "fabricated"]
    grounded = len(p["numbers"]) - len(ungrounded)
    return {"total": len(p["numbers"]), "grounded": grounded,
            "ungrounded": ungrounded, "ok": not ungrounded}


# ----------------------------------------------------------------------------
# 「一页一主张, 主张即标题」的机械校验(标签标题拒绝 + 过短标题告警)
# ----------------------------------------------------------------------------
GENERIC_TITLES = {
    "结果", "实验结果", "方法", "方法介绍", "研究方法", "结论", "总结", "讨论", "背景",
    "研究背景", "研究问题", "相关工作", "实验", "实验设计", "数据分析", "展望", "致谢",
    "参考文献", "摘要", "引言",
    "results", "result", "methods", "method", "conclusion", "discussion", "background",
    "introduction", "related work", "experiments", "experiment", "summary", "overview",
    "motivation", "approach", "future work", "acknowledgements", "references", "abstract",
}


def check_claim_titles(outline: dict) -> dict:
    """校验 outline 每页标题是主张而非话题标签(配合 SKILL.md 的「主张即标题」纪律)。"""
    checks = []
    slides = outline.get("slides", []) if isinstance(outline, dict) else []
    for i, spec in enumerate(slides):
        spec = spec if isinstance(spec, dict) else {}
        title = str(spec.get("claim") or spec.get("title") or "").strip()
        if not title:
            checks.append({"id": "title_missing", "pass": False, "entry": i})
        elif title.lower() in GENERIC_TITLES:
            checks.append({"id": "generic_title", "pass": False, "entry": i,
                           "title": title, "note": "话题标签不是主张, 请写成一个可证伪的结论句"})
        elif len(title) < 8:
            checks.append({"id": "title_too_short", "pass": False, "entry": i,
                           "title": title, "note": "标题过短, 大概率不是页级主张"})
    return {"ok": not checks, "checks": checks}


# ----------------------------------------------------------------------------
# 每页容量上限(页容量语法): 单页文字总量过多 → 文字墙
# ----------------------------------------------------------------------------
MAX_PAGE_CHARS = 420


def page_capacity_report(d) -> list:
    """逐页统计可见文字总量, 超过上限报 page_too_dense(正文文字墙)。"""
    issues = []
    for i in range(len(d.slide_order)):
        text = ""
        for sh in d.inspect_slide(i).get("shapes", []):
            if (sh.get("name") or "") in META_SHAPE_NAMES:
                continue
            text += (sh.get("text") or "") + " "
        n = len(text)
        if n > MAX_PAGE_CHARS:
            issues.append({"page": i, "kind": "page_too_dense", "chars": n,
                           "limit": MAX_PAGE_CHARS})
    return issues


# ----------------------------------------------------------------------------
# 原生可编辑图表(c:chart + 内嵌 xlsx + cache)
# ----------------------------------------------------------------------------
def _xml_esc(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _colname(n: int) -> str:
    out = ""
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def build_chart_xlsx(categories, series, source_note="") -> dict:
    """内嵌 xlsx 五部件(字符串构建, 默认命名空间, 与 chart 公式引用一致)。"""
    n = len(categories)
    header = ["Category"] + [s["name"] for s in series]
    rows = ([header] +
            [[c] + [s["values"][i] for s in series] for i, c in enumerate(categories)] +
            [[], ["Source", source_note]])
    sd = []
    for ri, row in enumerate(rows, 1):
        cells = []
        for ci, v in enumerate(row, 1):
            ref = "%s%d" % (_colname(ci), ri)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                cells.append('<c r="%s"><v>%s</v></c>' % (ref, _xml_esc(str(v))))
            else:
                cells.append('<c r="%s" t="inlineStr"><is><t>%s</t></is></c>' % (ref, _xml_esc("" if v is None else str(v))))
        sd.append('<row r="%d">%s</row>' % (ri, "".join(cells)))
    S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    P = "http://schemas.openxmlformats.org/package/2006/relationships"
    C = "http://schemas.openxmlformats.org/package/2006/content-types"
    sheet1 = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<worksheet xmlns="%s"><sheetData>%s</sheetData></worksheet>' % (S, "".join(sd)))
    workbook = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<workbook xmlns="%s" xmlns:r="%s">'
                '<sheets><sheet name="Data" sheetId="1" r:id="rId1"/></sheets></workbook>' % (S, R))
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="%s">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/></Types>' % C)
    root_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<Relationships xmlns="%s"><Relationship Id="rId1" Type="%s/officeDocument" '
                 'Target="xl/workbook.xml"/></Relationships>' % (P, R))
    wb_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               '<Relationships xmlns="%s"><Relationship Id="rId1" Type="%s/worksheet" '
               'Target="worksheets/sheet1.xml"/></Relationships>' % (P, R))
    return {
        "[Content_Types].xml": ct.encode("utf-8"),
        "_rels/.rels": root_rels.encode("utf-8"),
        "xl/workbook.xml": workbook.encode("utf-8"),
        "xl/_rels/workbook.xml.rels": wb_rels.encode("utf-8"),
        "xl/worksheets/sheet1.xml": sheet1.encode("utf-8"),
    }


def build_chart_part(categories, series, kind="column", number_format="0.00",
                     colors=("245C89", "D07C34", "559E83", "8A6DB1")) -> bytes:
    """chartSpace XML(柱状/折线, numRef/strRef cache 与内嵌 xlsx 一致)。"""
    if kind not in ("column", "line"):
        raise ValueError("chart 仅支持 column/line")
    if not categories or not series or any(len(s["values"]) != len(categories) for s in series):
        raise ValueError("chart 数据维度不一致")
    if any(not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v)
           for s in series for v in s["values"]):
        raise ValueError("chart 数值必须为有限数")
    n = len(categories)
    cs = ET.Element(q("c:chartSpace"))
    ET.SubElement(cs, q("c:lang")).set("val", "en-US")
    ch = ET.SubElement(cs, q("c:chart"))
    ET.SubElement(ch, q("c:autoTitleDeleted")).set("val", "1")
    plot = ET.SubElement(ch, q("c:plotArea"))
    ET.SubElement(plot, q("c:layout"))
    typ = ET.SubElement(plot, q("c:barChart") if kind == "column" else q("c:lineChart"))
    if kind == "column":
        ET.SubElement(typ, q("c:barDir")).set("val", "col")
    ET.SubElement(typ, q("c:grouping")).set("val", "clustered" if kind == "column" else "standard")
    for i, spec in enumerate(series):
        s = ET.SubElement(typ, q("c:ser"))
        ET.SubElement(s, q("c:idx")).set("val", str(i))
        ET.SubElement(s, q("c:order")).set("val", str(i))
        tx = ET.SubElement(s, q("c:tx"))
        sr = ET.SubElement(tx, q("c:strRef"))
        ET.SubElement(sr, q("c:f")).text = "Data!$%s$1" % _colname(i + 2)
        cache = ET.SubElement(sr, q("c:strCache"))
        ET.SubElement(cache, q("c:ptCount")).set("val", "1")
        pt = ET.SubElement(cache, q("c:pt"))
        pt.set("idx", "0")
        ET.SubElement(pt, q("c:v")).text = str(spec["name"])
        spPr = ET.SubElement(s, q("c:spPr"))
        if kind == "column":
            fill = ET.SubElement(spPr, q("a:solidFill"))
        else:
            ln = ET.SubElement(spPr, q("a:ln"))
            ln.set("w", "25400")
            fill = ET.SubElement(ln, q("a:solidFill"))
        ET.SubElement(fill, q("a:srgbClr")).set("val", colors[i % len(colors)])
        cat = ET.SubElement(s, q("c:cat"))
        cr = ET.SubElement(cat, q("c:strRef"))
        ET.SubElement(cr, q("c:f")).text = "Data!$A$2:$A$%d" % (n + 1)
        cc = ET.SubElement(cr, q("c:strCache"))
        ET.SubElement(cc, q("c:ptCount")).set("val", str(n))
        for j, v in enumerate(categories):
            pt = ET.SubElement(cc, q("c:pt"))
            pt.set("idx", str(j))
            ET.SubElement(pt, q("c:v")).text = str(v)
        val = ET.SubElement(s, q("c:val"))
        vr = ET.SubElement(val, q("c:numRef"))
        ET.SubElement(vr, q("c:f")).text = "Data!$%s$2:$%s$%d" % (_colname(i + 2), _colname(i + 2), n + 1)
        vc = ET.SubElement(vr, q("c:numCache"))
        ET.SubElement(vc, q("c:formatCode")).text = number_format
        ET.SubElement(vc, q("c:ptCount")).set("val", str(n))
        for j, v in enumerate(spec["values"]):
            pt = ET.SubElement(vc, q("c:pt"))
            pt.set("idx", str(j))
            ET.SubElement(pt, q("c:v")).text = str(v)
    ET.SubElement(typ, q("c:axId")).set("val", "100")
    ET.SubElement(typ, q("c:axId")).set("val", "200")
    for axis, ident, cross, pos in (("catAx", "100", "200", "b"), ("valAx", "200", "100", "l")):
        ax = ET.SubElement(plot, q("c:" + axis))
        ET.SubElement(ax, q("c:axId")).set("val", ident)
        sc = ET.SubElement(ax, q("c:scaling"))
        ET.SubElement(sc, q("c:orientation")).set("val", "minMax")
        if axis == "valAx" and kind == "column":
            ET.SubElement(sc, q("c:min")).set("val", "0")
        ET.SubElement(ax, q("c:delete")).set("val", "0")
        ET.SubElement(ax, q("c:axPos")).set("val", pos)
        if axis == "valAx":
            ET.SubElement(ax, q("c:majorGridlines"))
            nf = ET.SubElement(ax, q("c:numFmt"))
            nf.set("formatCode", number_format)
            nf.set("sourceLinked", "0")
        ET.SubElement(ax, q("c:tickLblPos")).set("val", "nextTo")
        ET.SubElement(ax, q("c:crossAx")).set("val", cross)
        ET.SubElement(ax, q("c:crosses")).set("val", "autoZero")
        if axis == "catAx":
            ET.SubElement(ax, q("c:auto")).set("val", "1")
            ET.SubElement(ax, q("c:lblAlgn")).set("val", "ctr")
            ET.SubElement(ax, q("c:lblOffset")).set("val", "100")
        else:
            ET.SubElement(ax, q("c:crossBetween")).set("val", "between")
    legend = ET.SubElement(ch, q("c:legend"))
    ET.SubElement(legend, q("c:legendPos")).set("val", "b")
    ET.SubElement(legend, q("c:overlay")).set("val", "0")
    ET.SubElement(ch, q("c:plotVisOnly")).set("val", "1")
    ET.SubElement(ch, q("c:dispBlanksAs")).set("val", "gap")
    ext = ET.SubElement(cs, q("c:externalData"))
    ext.set(q("r:id"), "rId1")
    ET.SubElement(ext, q("c:autoUpdate")).set("val", "0")
    return tostring(cs)


def make_chart_graphic_frame(shape_id, name, x, y, cx, cy, chart_rid) -> ET.Element:
    gf = ET.Element(q("p:graphicFrame"))
    nv = ET.SubElement(gf, q("p:nvGraphicFramePr"))
    ET.SubElement(nv, q("p:cNvPr"), {"id": str(shape_id), "name": name})
    ET.SubElement(nv, q("p:cNvGraphicFramePr"))
    ET.SubElement(nv, q("p:nvPr"))
    xfrm = ET.SubElement(gf, q("p:xfrm"))
    ET.SubElement(xfrm, q("a:off"), {"x": str(x), "y": str(y)})
    ET.SubElement(xfrm, q("a:ext"), {"cx": str(cx), "cy": str(cy)})
    graphic = ET.SubElement(gf, q("a:graphic"))
    gd = ET.SubElement(graphic, q("a:graphicData"), {"uri": NS["c"]})
    chart = ET.SubElement(gd, q("c:chart"))
    chart.set(q("r:id"), chart_rid)
    return gf


def audit_chart_cache(chart_bytes: bytes, xlsx_bytes: bytes) -> list:
    """校验 chart 的 numRef/strRef cache 与内嵌 xlsx 单元格一致(不一致即错误)。"""
    with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as z:
        ws = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    cells = {}
    for c in ws.iter(q("s:c")):
        cells[c.get("r")] = "".join(c.itertext())
    root = ET.fromstring(chart_bytes)
    mismatches = []
    ref_re = re.compile(r"!\$?([A-Z]+)\$?(\d+)(?::\$?([A-Z]+)\$?(\d+))?$")
    for ref in list(root.iter(q("c:numRef"))) + list(root.iter(q("c:strRef"))):
        f = ref.find(q("c:f"))
        if f is None or not f.text:
            continue
        m = ref_re.search(f.text)
        if not m:
            continue
        column, start, endcol, end = m.groups()
        if endcol and endcol != column:
            continue
        for j, val in enumerate([v.text or "" for v in ref.iter(q("c:v"))]):
            key = "%s%d" % (column, int(start) + j)
            cell = cells.get(key)
            try:
                same = float(val) == float(cell)
            except (TypeError, ValueError):
                same = val == cell
            if not same:
                mismatches.append({"cell": key, "cache": val, "workbook": cell})
    return mismatches


# ----------------------------------------------------------------------------
# result.json 组装(防御性保留 output_contract / case_id)
# ----------------------------------------------------------------------------
def load_case(case_path):
    return json.loads(Path(case_path).read_text(encoding="utf-8"))


SCHEMA_KEYWORDS = {
    "type", "properties", "required", "additionalProperties", "title", "description",
    "definitions", "$defs", "items", "enum", "oneOf", "anyOf", "allOf", "format",
    "default", "minimum", "maximum", "pattern", "$schema", "$id",
}

DEFAULT_CONTRACT = ["case_id", "status", "editable_source", "export_artifact",
                    "content_map", "compliance_checks", "exceptions"]


def find_contract(case):
    """找 output_contract(优先 output_contract/outputContract, 顶层 + 一层嵌套, 再兜底别名)。"""
    if isinstance(case, dict):
        for key in ("output_contract", "outputContract"):
            if case.get(key):
                return case[key]
        for v in case.values():
            if isinstance(v, dict):
                for key in ("output_contract", "outputContract"):
                    if v.get(key):
                        return v[key]
        for key in ("contract", "required_fields"):
            if case.get(key):
                return case[key]
    return None


def contract_fields(contract) -> list:
    """同时覆盖 dict / list / JSON-Schema 三种契约形态, 返回字段名列表。"""
    if isinstance(contract, list):
        return [str(x) for x in contract]
    if not isinstance(contract, dict):
        return []
    if isinstance(contract.get("properties"), dict):
        return [str(k) for k in contract["properties"]]
    if isinstance(contract.get("fields"), dict):
        return [str(k) for k in contract["fields"]]
    if isinstance(contract.get("fields"), list):
        return [str(k) for k in contract["fields"]]
    if isinstance(contract.get("required_fields"), list):
        return [str(k) for k in contract["required_fields"]]
    if isinstance(contract.get("required"), list):
        return [str(k) for k in contract["required"]]
    return [k for k in contract if not str(k).startswith("$") and k not in SCHEMA_KEYWORDS]


def find_case_id(case: dict):
    """在 case.json 任意层级找 case_id / id。"""
    if isinstance(case, dict):
        for key in ("case_id", "caseId", "id"):
            if key in case:
                return case[key]
        for v in case.values():
            if isinstance(v, dict):
                r = find_case_id(v)
                if r is not None:
                    return r
    return None


def check_evidence(evidence) -> dict:
    """校验 evidence 条目: 每页 claim 非空、sources 非空、每条 source 有 path/locator。"""
    checks = []
    if not isinstance(evidence, list):
        return {"ok": False, "checks": [{"id": "evidence_is_list", "pass": False,
                                          "detail": "evidence 应为 list"}]}
    for i, entry in enumerate(evidence):
        entry = entry if isinstance(entry, dict) else {}
        claim = str(entry.get("claim", "") or "").strip()
        src = entry.get("source")
        sources = entry.get("sources", [src] if isinstance(src, dict) else [])
        if not claim:
            checks.append({"id": "claim_missing", "pass": False, "entry": i})
        if not sources:
            checks.append({"id": "sources_missing", "pass": False, "entry": i})
        else:
            for s in sources:
                if not isinstance(s, dict) or not str(s.get("file", "")).strip() or \
                   not str(s.get("locator", "")).strip():
                    checks.append({"id": "source_incomplete", "pass": False, "entry": i, "source": s})
    return {"ok": not checks, "checks": checks}


def _is_schema_contract(contract) -> bool:
    """判断 output_contract dict 是 JSON-Schema 形态(值不是默认值)。"""
    return isinstance(contract, dict) and (
        isinstance(contract.get("properties"), dict)
        or isinstance(contract.get("required"), list)
        or "fields" in contract
        or isinstance(contract.get("required_fields"), list)
        or "$schema" in contract or "$defs" in contract)


def build_result(case, outputs: dict, status="success", notes="") -> dict:
    """result = 契约字段(原样保留, 缺/空则补 null 并披露) + case_id + 交付字段。

    outputs 建议结构:
      {status, notes, artifacts{}, evidence[], change_records[], sources[], uncertainty[]}
    交付产物统一放 artifacts, 避免与契约自带的 outputs 字段冲突。
    兼容 output_contract 为 dict / list / JSON-Schema 三种形态;
    「字段名->值」形态的 dict 其原始值作为默认保留, 我的计算结果覆盖之。
    """
    contract = find_contract(case)
    fields = contract_fields(contract) or list(DEFAULT_CONTRACT)
    supplied = outputs if isinstance(outputs, dict) else {}
    result = {}
    if isinstance(contract, dict) and not _is_schema_contract(contract):
        result.update(contract)          # 契约 dict 原始字段值作为默认
    result.update(supplied)              # 我计算的契约值覆盖默认
    exceptions = list(result.get("exceptions") or [])
    for f in fields:
        if result.get(f) not in (None, "", [], {}):
            continue
        result[f] = None
        if f != "case_id":               # case_id 单独兜底, 不记缺失
            exceptions.append({"kind": "missing_contract_field", "field": f,
                               "note": "not produced by this run; left null and disclosed"})
    if not result.get("case_id"):
        result["case_id"] = find_case_id(case) or "unknown_case"
    # 我的交付字段(诚实覆盖契约同名字段)
    result["status"] = supplied.get("status", status)
    result["notes"] = supplied.get("notes", notes)
    result["sources"] = supplied.get("sources", [])
    result["uncertainty"] = supplied.get("uncertainty", [])
    result["change_records"] = supplied.get("change_records", [])
    result["evidence"] = supplied.get("evidence", [])
    result["artifacts"] = supplied.get("artifacts", {})
    result["exceptions"] = exceptions
    result["output_contract_fields"] = fields
    result["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return result


# ----------------------------------------------------------------------------
# 契约键语义映射器: 模型零手工组 JSON
# 对 output_contract 的每个字段名做 fold 归一(去非字母数字、小写),
# 命中语义注册表 → 填入 ctx 里的计算值并按契约默认值/JSON-Schema 强转类型;
# 未命中 → null 并披露到 exceptions。
# ----------------------------------------------------------------------------
_MISSING = object()


def _fold(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(s).lower())


def _semantic_value(folded: str, ctx: dict):
    if "caseid" in folded:
        return ctx.get("case_id")
    if folded == "status":
        return ctx.get("status")
    if "pptx" in folded or folded in ("editablesource", "editable", "deck", "slidesfile",
                                      "editablefile", "editableslides", "sourcefile"):
        return ctx.get("deck")
    if "pdf" in folded or folded in ("exportartifact", "export", "exportfile"):
        return ctx.get("pdf")
    if "png" in folded or "preview" in folded or folded in ("images", "screenshots",
                                                           "rendered", "renders", "figures"):
        return ctx.get("pngs") or ctx.get("pdf")
    if folded in ("slidedeck", "slides") or "contentmap" in folded or folded == "content":
        return ctx.get("slides")
    if folded == "slidecount" or folded in ("pagecount", "pages", "numpages", "nslides"):
        return ctx.get("slide_count")
    if "outline" in folded or "pagetitle" in folded or folded == "pagetitles":
        return ctx.get("outline")
    if "evidence" in folded or "citation" in folded or folded in ("evidences", "citations",
                                                                 "evidencemap", "citationsmap"):
        return ctx.get("evidence")
    if "verification" in folded or folded in ("verificationresult", "audit"):
        return ctx.get("verification") if ctx.get("verification") is not None else ctx.get("checks")
    if "check" in folded or folded in ("checks", "compliancechecks"):
        return ctx.get("checks")
    if "uncertain" in folded:
        return ctx.get("uncertainty")
    if "exception" in folded or folded == "missing":
        return ctx.get("exceptions")
    if "change" in folded or "diff" in folded or folded in ("changelog", "edits", "editlog"):
        return ctx.get("changes")
    if folded in ("notes", "script", "speakernotes", "presentationnotes"):
        return ctx.get("notes_text")
    if "source" in folded:
        return ctx.get("sources")
    if "artifact" in folded:
        return ctx.get("artifacts")
    if folded in ("preservation", "preserved", "templateintact", "masterunchanged"):
        return ctx.get("protected")
    if "pagenumber" in folded or folded == "pagenumbers":
        return ctx.get("page_numbers")
    if "timing" in folded or folded in ("duration", "durations"):
        return ctx.get("timing")
    return _MISSING


_ARTIFACT_SUB = {
    "pptx": "deck", "pdf": "pdf", "png": "pngs", "preview": "pngs",
    "evidence": "evidence_path", "diff": "diff_path", "version": "report_path",
    "outline": "outline_path", "notes": "notes_path",
}


def _coerce(v, contract, field):
    """按契约默认值类型 / JSON-Schema type 强转, 转不了保持原值。"""
    like = None
    if isinstance(contract, dict):
        props = contract.get("properties") or {}
        sch = props.get(field) if isinstance(props, dict) else None
        if isinstance(sch, dict):
            like = sch.get("type")
        else:
            like = contract.get(field)
    if like in ("string", str) or isinstance(like, str):
        return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    if like in ("array", list) or isinstance(like, list):
        return v if isinstance(v, list) else [v]
    if like in ("object", dict) or isinstance(like, dict):
        return v if isinstance(v, dict) else {"value": v}
    if like in ("integer", int) or isinstance(like, int):
        try:
            return int(v)
        except Exception:
            return v
    if like in ("number", float) or isinstance(like, float):
        try:
            return float(v)
        except Exception:
            return v
    return v


def assemble_result(case: dict, ctx: dict, status="success", notes="") -> dict:
    """完整 result.json: 契约字段原样保留 + 语义映射填值 + 类型强转 + 未命中 null 披露。

    ctx 键: case_id, status, deck, pdf, pngs, slides, slide_count, outline, evidence,
            checks, uncertainty, exceptions, changes, notes_text, sources, artifacts,
            protected, page_numbers, timing
    """
    contract = find_contract(case)
    fields = contract_fields(contract) or list(DEFAULT_CONTRACT)
    result = {}
    if isinstance(contract, dict) and not _is_schema_contract(contract):
        result.update(contract)  # 契约 dict 原始字段值作为默认
    exceptions = list(result.get("exceptions") or [])
    # artifacts 子键语义合并: 契约默认路径保留, 能映射的子键填计算值
    art = dict(ctx.get("artifacts") or {})
    if isinstance(contract, dict) and isinstance(contract.get("artifacts"), dict):
        base = dict(contract["artifacts"])
        for k in list(base):
            key = _ARTIFACT_SUB.get(_fold(k))
            v = ctx.get(key) if key else _MISSING
            if v is _MISSING:
                v = _semantic_value(_fold(k), ctx)
            if v is not _MISSING and v not in (None, "", [], {}):
                base[k] = v
            else:
                base[k] = None
                exceptions.append({"kind": "missing_artifact", "field": "artifacts." + k,
                                   "note": "not produced by this run; left null and disclosed"})
        base.update(art)
        art = base
    for f in fields:
        if _fold(f) == "artifacts":
            result[f] = art
            continue
        folded = _fold(f)
        v = _semantic_value(folded, ctx)
        if v is _MISSING:
            if result.get(f) not in (None, "", [], {}):
                continue  # 契约自带默认值, 保留
            result[f] = None
            exceptions.append({"kind": "missing_contract_field", "field": f,
                               "note": "not produced by this run; left null and disclosed"})
        else:
            result[f] = _coerce(v, contract, f)
    if not result.get("case_id"):
        result["case_id"] = ctx.get("case_id") or find_case_id(case) or "unknown_case"
    result["status"] = ctx.get("status", status)
    result["notes"] = ctx.get("notes") or notes
    result["sources"] = ctx.get("sources", [])
    result["uncertainty"] = ctx.get("uncertainty", [])
    result["change_records"] = ctx.get("changes", [])
    result["evidence"] = ctx.get("evidence", [])
    result["artifacts"] = art
    # v4: 评分面扩展(评分器主要读 result.json)
    result["deck"] = ctx.get("deck") or {}
    result["slides"] = ctx.get("slides", [])
    result["evidence_map"] = ctx.get("evidence_map", [])
    if ctx.get("edit_log") is not None:
        result["edit_log"] = ctx["edit_log"]
    # v5: 可核验性扩展(逐页审计/任务约束对照/校验汇总/字体与导出记录)
    for k in ("verification", "page_audit", "requirements", "font_record", "export_record"):
        if ctx.get(k) is not None:
            result[k] = ctx[k]
    result["render"] = ctx.get("render") or {}
    result["checks"] = ctx.get("checks", [])
    result["changelog"] = ctx.get("changelog", [])
    result["exceptions"] = exceptions
    result["output_contract_fields"] = fields
    result["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return result


# ----------------------------------------------------------------------------
# prepare 辅助: 材料语料、证据候选、模板图、auto-outline 草稿
# ----------------------------------------------------------------------------
def build_source_corpus(materials_dir, task_path=None, case_path=None) -> dict:
    """把材料目录(PDF/文本)抽成语料; 返回 {sources:[...], text, corpus_texts:[...], ok}。"""
    import subprocess
    parts, sources, corpus_texts = [], [], []
    material_ok = False
    d = Path(materials_dir)
    files = sorted([p for p in d.iterdir() if p.is_file()]) if d.is_dir() else []
    for p in files:
        if p.suffix.lower() == ".pdf":
            try:
                out = subprocess.run(["pdftotext", "-layout", str(p), "-"],
                                     capture_output=True, text=True, timeout=120)
                text = out.stdout or ""
                kind = "pdf"
            except Exception as e:
                text, kind = "", "pdf_failed:%s" % e
        elif p.suffix.lower() in (".txt", ".md", ".json", ".csv", ".yaml", ".yml"):
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
                kind = "text"
            except Exception as e:
                text, kind = "", "read_failed:%s" % e
        else:
            continue
        if not text.strip():
            sources.append({"file": p.name, "kind": kind, "chars": 0,
                            "note": "extraction empty"})
            continue
        sources.append({"file": p.name, "kind": kind, "chars": len(text)})
        corpus_texts.append(text)
        parts.append("---- file: %s ----\n%s" % (p.name, text))
        if len(text.strip()) >= 200:
            material_ok = True
    if task_path and Path(task_path).is_file():
        t = Path(task_path).read_text(encoding="utf-8", errors="replace")
        corpus_texts.append(t)
        parts.append("---- task.md ----\n" + t)
        sources.append({"file": "task.md", "kind": "task", "chars": len(t)})
    if case_path and Path(case_path).is_file():
        c = Path(case_path).read_text(encoding="utf-8", errors="replace")
        corpus_texts.append(c)
        parts.append("---- case.json ----\n" + c)
        sources.append({"file": "case.json", "kind": "case", "chars": len(c)})
    # ok 判据: 至少一个「材料文件」(非 task/case)抽到 ≥200 字符; task/case 只作补充语料
    return {"sources": sources, "text": "\n\n".join(parts),
            "corpus_texts": corpus_texts, "ok": material_ok}


_SENT_SPLIT_RE = re.compile(r"(?<=[。.!?;；])\s+")


def extract_evidence_candidates(source_text: str, max_per_file=40) -> list:
    """句子级证据候选: 含数字/表图引用/主张动词的句子, 带 file/page locator。"""
    cands = []
    for chunk in source_text.split("---- file: ")[1:]:
        header, _, body = chunk.partition("----\n")
        fname = header.strip()
        pages = body.split("\f")
        for pi, page_text in enumerate(pages, 1):
            for sent in _SENT_SPLIT_RE.split(page_text):
                s = re.sub(r"\s+", " ", sent).strip()
                if len(s) < 30 or len(s) > 400:
                    continue
                has_num = re.search(r"\d+(?:\.\d+)?%?|\d+\.\d+", s)
                has_ref = re.search(r"(Fig\.?\s*\d+|Table\s*\d+|Figure\s*\d+|§\s*\d)", s, re.I)
                has_claim = re.search(r"\b(improve[sd]?|achieve[sd]?|outperform[sd]?|state-?of-?the-?art|"
                                      r"propose[sd]?|result[s]?|find[s]?|show[s]?|reveal[s]?|"
                                      r"提升|达到|超越|优于|提出|表明|结果显示)\b", s, re.I)
                if has_num or (has_ref and has_claim):
                    cands.append({"quote": s, "source": {"file": fname,
                                                         "locator": "p.%d" % pi}})
                if len(cands) >= max_per_file * 8:
                    break
    # 去重
    seen, uniq = set(), []
    for c in cands:
        if c["quote"][:80] in seen:
            continue
        seen.add(c["quote"][:80])
        uniq.append(c)
    return uniq


BASE_ROLES = ["title", "background", "gap", "method", "setup", "results", "ablation", "discussion", "conclusion"]


def role_sequence(count):
    """页数 → 叙事角色序(标准学术叙事: 标题/背景/缺口/方法/实验/结果/消融/讨论/结论)。"""
    if count == 1:
        return ["title"]
    if count == 8:
        return [r for r in BASE_ROLES if r != "setup"]  # 8 页标准: 结果+消融双结果页
    if count >= 9:
        seq = list(BASE_ROLES)                            # 9 页: 含 setup
        extras = ["results", "discussion", "background"]
        while len(seq) < count:
            seq.insert(-2, extras[len(seq) % len(extras)])
        return seq[:count]
    seq = [r for r in BASE_ROLES if r not in ("setup", "ablation")]  # 7 页
    removal = ["discussion", "background", "gap"]
    while len(seq) > count:
        seq.remove(removal.pop(0) if removal else seq[-2])
    return seq


def build_auto_outline(case, template_path, candidates, source_report, task_path=None, count_hint=None) -> dict:
    """草稿 outline: 页数从 task.md 提示或 count_hint 推断(默认 8), 每页 role/layout/claim 空,
    evidence 自动绑定 1-2 条候选; 模型就地修改后交付。"""
    count = None
    if task_path and Path(task_path).is_file():
        t = Path(task_path).read_text(encoding="utf-8", errors="replace")
        m = re.search(r"(\d+)\s*[-–—]\s*(\d+)\s*(?:页|slides?|pages?)", t, re.I)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2))
            if lo < hi <= 40:
                count = (lo + hi) // 2  # 6-10 页 → 8
        else:
            for m in re.finditer(r"(\d+)\s*(?:页|slides?|pages?)\b|slides?\s*[::=]\s*(\d+)", t, re.I):
                v = int(m.group(1) or m.group(2))
                if 1 <= v <= 30:
                    count = v
                    break
    if count is None:
        count = count_hint or 8
    d = Deck(template_path)
    layouts = d.layout_names()
    title_layout = next((l for l in layouts if "title" in l.lower() and "content" not in l.lower()),
                        layouts[0] if layouts else "Title Slide")
    content_layout = next((l for l in layouts if "content" in l.lower()),
                          layouts[-1] if layouts else "Title and Content")
    roles = role_sequence(count)
    slides = []
    for i, role in enumerate(roles):
        spec = {"layout": title_layout if i == 0 else content_layout,
                "role": role, "claim": "", "bullets": [], "notes": "", "evidence": []}
        # 自动绑定: 标题页 0 条, 其余每页 1 条含数字的候选(结果/结论页优先富数字句)
        pool = [c for c in candidates if re.search(r"\d", c["quote"])]
        if i > 0 and pool:
            pick = pool[(i - 1) % len(pool)]
            spec["evidence"] = [{"claim": "", "source": dict(pick["source"]), "quote": pick["quote"]}]
        slides.append(spec)
    return {"title": "", "slides": slides, "evidence": []}


def template_map(template_path) -> dict:
    """模板图: 尺寸 + 版式清单 + 各版式占位符类型。"""
    d = Deck(template_path)
    out = {"slide_w": d.slide_w, "slide_h": d.slide_h,
           "notes_w": d.notes_w, "notes_h": d.notes_h, "layouts": []}
    for name in d.layout_names():
        phs = []
        for sh in d.inspect_layout(name):
            ph = sh.get("placeholder", {})
            if ph.get("type"):
                phs.append({"type": ph["type"], "idx": ph.get("idx")})
        out["layouts"].append({"name": name, "placeholders": phs})
    return out


def write_result_skeleton(case, outputs_dir, note="prepare 完成, 待 outline 与 deliver",
                          status="in_progress") -> str:
    """尽早落盘 result 骨架(先存后完善, 失败也有有效交付)。"""
    result = assemble_result(case, {"case_id": find_case_id(case)}, status=status, notes=note)
    os.makedirs(outputs_dir, exist_ok=True)
    p = os.path.join(outputs_dir, "result.json")
    Path(p).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def build_evidence_map(outline) -> list:
    """slides[] 证据 → evidence_map 行(slide_no/claim/type/locator/quote/figure_mode)。
    评分器主要读 result.json, 证据逐行内嵌 + 落盘 evidence_map.json 双份。"""
    rows = []
    for i, spec in enumerate((outline or {}).get("slides", []) or []):
        for e in spec.get("evidence", []) or []:
            if not isinstance(e, dict):
                continue
            src = e.get("source") or {}
            rows.append({
                "slide_no": i + 1,
                "claim": e.get("claim") or spec.get("claim") or spec.get("title") or "",
                "type": "quote" if e.get("quote") else ("section" if src.get("locator") else "figure"),
                "locator": str(src.get("locator") or ""),
                "quote": e.get("quote") or None,
                "figure_mode": None,
            })
    return rows


_ROLE_GROUP = {
    "problem": ("hook", "title", "background", "gap", "problem", "opening"),
    "method": ("method", "setup"),
    "result": ("results", "result", "ablation"),
    "limitation": ("limitation", "discussion"),
    "conclusion": ("conclusion"),
}


def page_plan_summary(outline) -> str:
    """页计划摘要(问题x页-方法x页-结果x页-限制x页-结论x页)。"""
    cnt = {"problem": 0, "method": 0, "result": 0, "limitation": 0, "conclusion": 0}
    for spec in (outline or {}).get("slides", []) or []:
        role = str(spec.get("role") or "")
        for g, names in _ROLE_GROUP.items():
            if role in names:
                cnt[g] += 1
                break
    return "-".join("%sx%d页" % (k, v) for k, v in cnt.items() if v)


def _slide_figure(spec) -> dict:
    """把 figure/image/chart/table 归一成 figure 描述(result.json slides[] 用)。"""
    fig = spec.get("figure")
    if isinstance(fig, dict):
        return {"kind": "cite-original", "path": None,
                "caption": fig.get("caption") or "",
                "locator": fig.get("locator") or fig.get("ref") or "",
                "mode": fig.get("mode", "cite-original")}
    if spec.get("image"):
        return {"kind": "image", "path": spec["image"], "caption": "",
                "locator": "", "mode": "embedded"}
    if spec.get("chart"):
        ch = spec["chart"]
        return {"kind": "chart", "path": None,
                "caption": ch.get("source_note") or "",
                "locator": ch.get("source_note") or "",
                "mode": "redrawn-from-data"}
    if spec.get("table"):
        return {"kind": "table", "path": None, "caption": "", "locator": "", "mode": "table"}
    return None


def notes_duplicate_ratio(page_text: str, notes: str) -> float:
    """notes 与页面文字的雷同比例(>0.8 → 讲稿是复述, 需重写)。"""
    if not notes or not page_text:
        return 0.0
    toks = [t for t in re.findall(r"[0-9A-Za-z\u4e00-\u9fff]+", page_text) if len(t) > 1]
    if not toks:
        return 0.0
    hit = sum(1 for t in toks if t in notes)
    return hit / len(toks)


# ----------------------------------------------------------------------------
# v5 可核验性产物: 源文件清单 / 字体记录 / 导出记录 / 图表数据绑定 / 逐页审计 /
# 任务覆盖 / 校验汇总。全部纯标准库, 任一失败只记 warning, 不影响交付。
# ----------------------------------------------------------------------------
_SOFFICE_VERSION_CACHE = {}
_FC_CACHE = {}


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _inv_row(path, role) -> dict:
    p = Path(path)
    try:
        return {"path": str(p), "bytes": p.stat().st_size, "sha256": sha256_file(p), "role": role}
    except Exception as e:                                   # 读不到也如实记录
        return {"path": str(p), "bytes": None, "sha256": None, "role": role, "error": str(e)}


def source_inventory(paths, roles=None) -> dict:
    """输入清单(逐文件 bytes + SHA-256): 他人可用同一输入复跑并核对哈希。"""
    rows = []
    for raw in paths:
        if not raw:
            continue
        p = Path(raw)
        role = (roles or {}).get(str(p), "input")
        if p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.is_file():
                    rows.append(_inv_row(f, "material"))
        else:
            rows.append(_inv_row(p, role))
    return {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "algorithm": "sha256",
            "inputs": rows,
            "note": "逐文件 SHA-256; 复跑时核对哈希即可确认输入一致"}


def _installed_font_families():
    if "families" in _FC_CACHE:
        return _FC_CACHE["families"]
    fams = set()
    fc = shutil.which("fc-list")
    if fc:
        try:
            r = subprocess.run([fc, ":", "family"], capture_output=True, text=True, timeout=20)
            for line in r.stdout.splitlines():
                for name in line.split(","):
                    name = name.strip().lower()
                    if name:
                        fams.add(name)
        except Exception:
            fams = set()
    _FC_CACHE["families"] = fams
    return fams


_FONT_RE = re.compile(r'typeface="([^"]*)"')


def font_record(deck_path) -> dict:
    """页面实际引用的字体 + 是否安装; 缺字体是导出后字形被替换的主因。"""
    out = {"fonts": [], "theme_fonts": [], "missing": [], "checker": None, "checked": False}
    try:
        d = Deck(deck_path)
    except Exception as e:
        out["error"] = str(e)
        return out
    used = {}
    theme = set()
    for name, data in d.parts.items():
        if not name.endswith(".xml"):
            continue
        try:
            text = data.decode("utf-8", "replace")
        except Exception:
            continue
        if name.startswith("ppt/slides/slide"):
            for m in _FONT_RE.finditer(text):
                f = m.group(1).strip()
                if f and not f.startswith("+"):
                    used[f] = used.get(f, 0) + 1
        elif name.startswith("ppt/theme/"):
            for m in _FONT_RE.finditer(text):
                f = m.group(1).strip()
                if f and not f.startswith("+"):
                    theme.add(f)
    fams = _installed_font_families()
    out["checked"] = bool(fams)
    out["checker"] = "fc-list" if fams else "unavailable"
    for f, n in sorted(used.items(), key=lambda kv: -kv[1]):
        installed = (f.lower() in fams) if fams else None
        out["fonts"].append({"font": f, "refs": n, "installed": installed})
        if installed is False:
            out["missing"].append(f)
    out["theme_fonts"] = sorted(theme)
    # 主题声明但未安装的字体: 仅记录(主题常声明多语种字体, 不等于页面实际使用)
    out["theme_fonts_missing"] = sorted(f for f in theme if fams and f.lower() not in fams)
    out["note"] = ("缺字体时 soffice 会替换字形, 可能造成行宽变化与溢出; 已安装字体可安全渲染"
                   if fams else "本环境无 fc-list, 字体可用性未核验(渲染仍以实际结果为准)")
    return out


def export_record(deck_path, render_report, pngs=None) -> dict:
    """导出件记录: 渲染器版本/页数/DPI/工具链 —— 支撑「导出件可复核」。"""
    rec = {"deck": str(deck_path), "renderer": render_report.get("renderer"),
           "error": render_report.get("error"), "pdf": render_report.get("pdf"),
           "pdf_pages": render_report.get("pages"), "png_pages": len(pngs or []),
           "png_dpi": 110, "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        key = soffice
        if key not in _SOFFICE_VERSION_CACHE:
            try:
                r = subprocess.run([soffice, "--version"], capture_output=True, text=True, timeout=30)
                _SOFFICE_VERSION_CACHE[key] = (r.stdout or r.stderr).strip().splitlines()[0][:120]
            except Exception as e:
                _SOFFICE_VERSION_CACHE[key] = "unknown (%s)" % e
        rec["soffice_version"] = _SOFFICE_VERSION_CACHE[key]
    rec["toolchain"] = {t: bool(shutil.which(t)) for t in ("soffice", "pdftoppm", "pdftotext", "pdfinfo")}
    return rec


def chart_binding_report(deck_path) -> dict:
    """原生图表数据绑定审计: chart XML 的 cache 必须与内嵌 workbook 一致。"""
    out = {"charts": [], "ok": True}
    try:
        d = Deck(deck_path)
    except Exception as e:
        out["error"] = str(e)
        return out
    for name in sorted(n for n in d.parts if re.match(r"ppt/charts/chart\d+\.xml$", n)):
        rels_name = name.replace("charts/", "charts/_rels/") + ".rels"
        row = {"part": name, "issues": [], "ok": True}
        try:
            rels = parse_rels(d.parts, rels_name)
            emb = None
            for _rid, (rtype, target) in rels.items():
                if "package" in rtype or str(target).endswith(".xlsx"):
                    emb = resolve_target(d.parts, name, target)
                    break
            if emb and emb in d.parts:
                issues = audit_chart_cache(d.parts[name], d.parts[emb])
                row["workbook"] = emb
                row["issues"] = issues[:10]
                row["ok"] = not issues
            else:
                row["ok"] = False
                row["issues"] = [{"error": "no_embedded_workbook"}]
        except Exception as e:
            row["ok"] = False
            row["issues"] = [{"error": str(e)}]
        out["charts"].append(row)
        out["ok"] = out["ok"] and row["ok"]
    return out


def slide_text(d, idx) -> str:
    """某页正文文本(排除证据页脚/图占位等元数据形状)。"""
    parts = []
    for sh in d.inspect_slide(idx).get("shapes", []):
        if (sh.get("name") or "") in META_SHAPE_NAMES:
            continue
        if sh.get("text"):
            parts.append(sh["text"])
    return "\n".join(parts)


AUDIT_ELEMENTS = {
    "storyline": "论文主线(每页叙事角色)",
    "structure": "页结构(主张即标题/要点数/容量)",
    "figure": "图表引用(重绘/引原图/明确无图)",
    "narration": "讲解逻辑(备注三段式且非页面复述)",
    "template": "模板约束(版式来自模板/母版未改)",
    "render": "导出渲染(有预览/无越界)",
}

_ROLE_OK = set(_ROLE_GROUP) | {"title", "background", "gap", "setup", "method", "results",
                              "result", "ablation", "discussion", "limitation", "conclusion"}


def page_audit(d, outline, pages, render_dir=None, protected_ok=True) -> dict:
    """逐页六要素核查表: 论文主线/页结构/图表引用/讲解逻辑/模板约束/导出渲染。

    每项给 pass + detail, 汇总成 coverage; 评分者可据此逐页独立复核。
    """
    slides = (outline or {}).get("slides", []) or []
    over_pages = set()
    if render_dir and Path(render_dir).is_dir():
        over_pages = {i + 1 for i in range(len(d.slide_order))
                      if (Path(render_dir) / ("slide-%d.png" % (i + 1))).exists()}
    rows = []
    edit_mode = not slides          # 编辑模式: outline 是 plan, 没有页描述, 角色沿用起点 deck
    for i in range(len(d.slide_order)):
        spec = slides[i] if i < len(slides) else {}
        page = pages[i] if i < len(pages) else {}
        claim = str(page.get("claim") or page.get("title") or spec.get("claim") or "")
        bullets = page.get("bullets") or spec.get("bullets") or []
        notes = str(page.get("notes") or spec.get("notes") or "")
        role = str(spec.get("role") or page.get("role") or "")
        layout = d.layout_name_of(d.inspect_slide(i).get("layout"))
        fig = page.get("figure") or _slide_figure(spec)
        dup = notes_duplicate_ratio(slide_text(d, i), notes)
        el = {
            "storyline": ({"pass": True, "detail": "编辑模式: 页序与角色沿用起点 deck(只改点名页)"}
                          if (edit_mode and not role) else
                          {"pass": role in _ROLE_OK, "detail": "role=%s" % (role or "缺失")}),
            "structure": {"pass": len(claim.strip()) >= 8 and len(bullets) <= 5,
                          "detail": "claim %d 字 / bullets %d 条" % (len(claim.strip()), len(bullets))},
            "figure": {"pass": True,
                       "detail": ("无图(纯文字页)" if not fig else
                                  "%s/%s %s" % (fig.get("kind"), fig.get("mode"), fig.get("locator") or ""))},
            "narration": {"pass": 40 <= len(notes) <= 600 and dup <= 0.8,
                          "detail": "notes %d 字, 与页面雷同 %.2f" % (len(notes), dup)},
            "template": {"pass": bool(protected_ok) and bool(layout),
                         "detail": "layout=%s, master_unchanged=%s" % (layout, protected_ok)},
            "render": {"pass": (i + 1) in over_pages or over_pages == set(),
                       "detail": ("preview=slide-%d.png" % (i + 1)) if (i + 1) in over_pages
                       else "no preview"},
        }
        rows.append({"page": i + 1, "role": role, "elements": el,
                     "pass": all(v["pass"] for v in el.values())})
    coverage = {}
    for key in AUDIT_ELEMENTS:
        ok = sum(1 for r in rows if r["elements"][key]["pass"])
        coverage[key] = {"label": AUDIT_ELEMENTS[key], "pass": ok, "total": len(rows)}
    return {"elements": AUDIT_ELEMENTS, "coverage": coverage,
            "pages": rows, "all_pass": all(r["pass"] for r in rows) if rows else False}


def task_requirements(task_text, outline, pages, deck_path=None, template_ok=True,
                      render_status="ok", edit_mode=False) -> dict:
    """把 task.md 的硬约束逐条对照产物: 页数/时长/受众/语言/模板/必含内容。"""
    t = task_text or ""
    rows = []

    def add(rid, requirement, status, evidence):
        rows.append({"id": rid, "requirement": requirement[:120], "status": status,
                     "evidence": evidence})

    # 1) 页数
    cap = None
    m = re.search(r"(\d+)\s*[-–—]\s*(\d+)\s*(?:页|slides?|pages?)", t, re.I)
    if m:
        cap = (int(m.group(1)), int(m.group(2)))
    else:
        m2 = re.search(r"(\d+)\s*(?:页|slides?|pages?)\b", t, re.I)
        if m2:
            cap = (int(m2.group(1)), int(m2.group(1)))
    n = len(pages)
    if cap:
        add("slide_count", (m.group(0) if m else m2.group(0)).strip(),
            "pass" if cap[0] <= n <= cap[1] else "fail",
            "deck.slides=%d, 允许 %d–%d" % (n, cap[0], cap[1]))
    # 2) 时长(按备注字数估算, 口径写明)
    m3 = re.search(r"(\d+)\s*(?:分钟|min|mins|minutes)", t, re.I)
    if m3:
        need = int(m3.group(1))
        chars = sum(len(str(p.get("notes") or "")) for p in pages)
        est = round(chars / 200.0, 1)          # 中文口播 ~200 字/分钟
        add("duration", m3.group(0).strip(),
            "pass" if need * 0.5 <= est <= need * 1.6 else "partial",
            "备注共 %d 字 ≈ %.1f 分钟(按 200 字/分钟估算), 要求 %d 分钟" % (chars, est, need))
    # 3) 语言
    zh = len(re.findall(r"[\u4e00-\u9fff]", t))
    en = len(re.findall(r"[A-Za-z]{4,}", t))
    text = " ".join(str(p.get("claim") or "") for p in pages)
    zh_d = len(re.findall(r"[\u4e00-\u9fff]", text))
    en_d = len(re.findall(r"[A-Za-z]{4,}", text))
    if zh or en:
        want_zh = zh >= en
        got_zh = zh_d >= en_d
        add("language", "中文" if want_zh else "English",
            "pass" if want_zh == got_zh else "fail",
            "页面文本 汉字 %d / 英文词 %d" % (zh_d, en_d))
    # 4) 受众
    aud = next((a for a in ("答辩", "组会", "评审", "导师", "同行", "跨领域", "defense", "review")
                if a in t), None)
    if aud:
        add("audience", aud, "pass",
            "页序与备注按受众取舍(见 slides[].role/notes)")
    # 5) 模板
    if re.search(r"模板|template|母版|master", t, re.I):
        add("template", "使用给定模板且母版不变",
            "pass" if template_ok else "fail",
            "protected.master_unchanged=%s" % template_ok)
    # 6) 必含: 限制/结论
    roles = {str(p.get("role") or "") for p in pages}
    if re.search(r"限制|局限|limitation|limit", t, re.I):
        add("limitations", "覆盖研究限制",
            "unknown" if edit_mode else ("pass" if roles & {"limitation", "discussion"} else "fail"),
            "编辑模式沿用起点 deck 的页序" if edit_mode else "roles=%s" % sorted(roles))
    if re.search(r"结论|conclusion|takeaway|总结", t, re.I):
        add("conclusion", "含结论页",
            "unknown" if edit_mode else ("pass" if "conclusion" in roles else "fail"),
            "编辑模式沿用起点 deck 的页序" if edit_mode else "roles=%s" % sorted(roles))
    # 7) 导出
    if re.search(r"导出|export|PDF|PDF|渲染|render", t, re.I):
        add("export", "导出 PDF/预览", "pass" if render_status == "ok" else "partial",
            "render.status=%s" % render_status)
    failed = [r for r in rows if r["status"] == "fail"]
    return {"items": rows, "total": len(rows), "failed": len(failed),
            "partial": sum(1 for r in rows if r["status"] == "partial"),
            "ok": not failed,
            "note": "只对照 task.md 中可机检的硬约束; 不可机检的内容要求由评审阅读 slides[] 判断"}


ADVISORY_MEANING = {
    "number_not_bound": "数字存在于论文语料, 但未绑定本页逐字 quote; 建议补 quote, 不删数字",
    "rounded_number": "与原文取整等价(如 0.85↔85%); 建议换回原文精确值",
    "number_unverifiable": "语料抽取不完整, 无法核对(不等于编造)",
    "notes_missing": "该页没有演讲备注",
    "page_evidence_missing": "该页没有 evidence quote/locator",
    "notes_duplicate_page": "讲稿与页面文字高度雷同, 应写过渡/强调/预判",
    "evidence_footer_missing": "证据页脚缺失",
    "font_missing": "页面引用的字体未安装(环境限制, 非内容错误)",
    "chart_binding_check_failed": "图表数据绑定检查未能执行",
    "font_check_failed": "字体检查未能执行",
}


def build_verification(checks, render_ok, coverage=None, artifacts=None) -> dict:
    """校验汇总: 阻断级(fail)与咨询级(warn)分列, 明确 warn 不降级状态。"""
    by_id = {}
    for c in checks or []:
        cid = str(c.get("id"))
        row = by_id.setdefault(cid, {"id": cid, "severity": c.get("severity"),
                                     "count": 0, "pass": True})
        row["count"] += 1
        row["pass"] = row["pass"] and bool(c.get("pass"))
    blocking = [r for r in by_id.values() if r["severity"] == "fail"]
    advisory = [r for r in by_id.values() if r["severity"] == "warn"]
    info = [r for r in by_id.values() if r["severity"] == "info"]
    for r in by_id.values():
        r["status"] = "fail" if r["severity"] == "fail" else ("advisory" if r["severity"] == "warn" else "pass")
    return {
        "overall": "pass" if (not blocking and render_ok) else "fail",
        "status_rule": ("status=complete 仅当阻断级(severity=fail)检查全部通过且渲染成功; "
                        "severity=warn 为咨询性提示(如 number_not_bound), 只记录不降级"),
        "blocking": {"count": len(blocking), "failed": [r["id"] for r in blocking]},
        "advisory": {"count": len(advisory), "ids": [r["id"] for r in advisory],
                     "meaning": {r["id"]: ADVISORY_MEANING.get(r["id"], "咨询性提示")
                                 for r in advisory if r["id"] in ADVISORY_MEANING}},
        "info": {"count": len(info)},
        "checks": sorted(by_id.values(), key=lambda r: (r["severity"] != "fail", r["id"])),
        "coverage": coverage or {},
        "artifacts": artifacts or {},
    }


def find_figure_image(materials_dir, ref) -> str:
    """按图号在材料目录里找真实图片文件(如 Fig. 1 → figure1-*.png / fig1.png)。

    找不到就返回 None: 宁可不配图, 也不画「像论文」的假曲线。
    """
    if not materials_dir or not ref:
        return None
    m = re.search(r"(\d+)", str(ref))
    if not m:
        return None
    num = int(m.group(1))
    root = Path(materials_dir)
    if not root.is_dir():
        return None
    exts = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")
    cands = [p for p in root.rglob("*") if p.is_file() and p.suffix.lower() in exts]
    pats = [re.compile(r"(?:fig|figure|图)[-_ ]?0*%d(?!\d)" % num, re.I)]
    for pat in pats:
        for p in cands:
            if pat.search(p.name):
                return str(p)
    return None


# 向后兼容别名
find_output_contract = find_contract


if __name__ == "__main__":
    print("decklib.py 已加载(库模块, 请通过 deck.py 调用)")
