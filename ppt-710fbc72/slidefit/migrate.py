# -*- coding: utf-8 -*-
"""slidefit.migrate — B1: 起始稿 object 级迁移 + B2 文本骨架辅助 + 成品审计.

Round/lever: B1「起始稿 object 级迁移」——把起始稿某页的非占位符内容对象以 XML
子树 + 完整 part 关系树的形式确定性克隆进目标模板页(真实 layout 上创建)的
p:spTree；B2 辅助 replace_text_shapes 重建标题/要点骨架；audit_cloned_objects 逐页
审计 r: 关系、cNvPr id 唯一性与 chart part 内部引用。

要点: 只读源 deck、不碰 notes slide；无随机/时间戳/字典序依赖(文档序或 rId 数值序)；
SmartArt(dgm/diagram* 关系)与占位符(ph)整体跳过；连接线两遍法(先重编 cNvPr id,
再改写/剔除 stCxn·endCxn)；part 按 partname 去重、visited 防环, XML part 克隆后按
old→new rId 映射回写 blob。仅依赖 stdlib+lxml+python-pptx, 不 import 姊妹模块。
"""
from __future__ import annotations

import copy
import os
import re

from lxml import etree

from pptx import Presentation
from pptx.opc.constants import CONTENT_TYPE as CT
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.opc.package import PackURI, Part

# ---- namespaces ----
P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
C_NS = "http://schemas.openxmlformats.org/drawingml/2006/chart"
MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"
C14_NS = "http://schemas.microsoft.com/office/drawing/2010/chart"
A14_NS = "http://schemas.microsoft.com/office/drawing/2010/main"
P14_NS = "http://schemas.microsoft.com/office/powerpoint/2010/main"
C15_NS = "http://schemas.microsoft.com/office/drawing/2012/chart"
DGM_NS = "http://schemas.openxmlformats.org/drawingml/2006/diagram"

NAMESPACES = {"p": P_NS, "a": A_NS, "r": R_NS, "c": C_NS, "mc": MC_NS,
              "c14": C14_NS, "a14": A14_NS, "p14": P14_NS, "c15": C15_NS, "dgm": DGM_NS}

CLONEABLE_TAGS = frozenset({"sp", "pic", "grpSp", "cxnSp", "graphicFrame", "contentPart"})
TREE_PROPS_TAGS = frozenset({"nvGrpSpPr", "grpSpPr", "extLst"})

_GROUPSHAPE = (
    '<p:grpSp xmlns:p="{P}" xmlns:a="{A}">'
    '<p:nvGrpSpPr><p:cNvPr id="1" name="migrated-objects"/><p:cNvGrpSpPr/></p:nvGrpSpPr>'
    '<p:grpSpPr><a:xfrm><a:off x="{ox}" y="{oy}"/><a:ext cx="{dx}" cy="{dy}"/>'
    '<a:chOff x="0" y="0"/><a:chExt cx="{sx}" cy="{sy}"/></a:xfrm></p:grpSpPr></p:grpSp>'
)

__all__ = ["clone_objects_into_target", "audit_cloned_objects", "replace_text_shapes"]


# ---- tiny helpers ----
def _tag_of(el):
    """Element local name, e.g. 'sp'."""
    return etree.QName(el).localname


def _first_desc(el, tag):
    """First descendant (or self) with exact QName `tag`, else None.

    el.find('.//{ns}t') and el.find('{ns}t') can both raise "prefix not found"
    in some lxml builds, so all lookups go through el.iter(full-QName).
    """
    for node in el.iter(tag):
        return node
    return None


def _direct_child(el, tag):
    for node in el:
        if node.tag == tag:
            return node
    return None


def _attr_ns(name):
    return etree.QName(name).namespace if isinstance(name, str) and name.startswith("{") else None


def _rid_sort_key(rid):
    m = re.match(r"rId(\d+)$", rid or "")
    return (int(m.group(1)) if m else 0, rid or "")


def _shape_name(el):
    cnvpr = _direct_child(el, "{%s}cNvPr" % P_NS) or _first_desc(el, "{%s}cNvPr" % P_NS)
    return None if cnvpr is None else cnvpr.get("name")


def _classify_shape(el):
    """object kind used in the migration report / audit."""
    local = _tag_of(el)
    if local == "pic":
        return "picture"
    if local == "grpSp":
        return "group"
    if local == "cxnSp":
        return "connector"
    if local == "contentPart":
        return "shape"
    if _first_desc(el, "{%s}oleObj" % P_NS) is not None:
        return "ole"
    if local == "graphicFrame":
        if _first_desc(el, "{%s}tbl" % A_NS) is not None:
            return "table"
        if _first_desc(el, "{%s}chart" % C_NS) is not None:
            return "chart"
        return "shape"
    return "shape"


def _is_placeholder_shape(el):
    """True when a p:ph sits anywhere in the nv*Pr chain of the shape."""
    for child in el:
        if _tag_of(child).startswith("nv") and "Pr" in _tag_of(child):
            if _first_desc(child, "{%s}ph" % P_NS) is not None:
                return True
    return False


# ---- SmartArt detection ----
def _is_diagram_rel(reltype, part=None):
    if reltype and "/diagram" in reltype:
        return True
    if part is not None:
        try:
            ct = str(getattr(part, "content_type", "") or "")
        except Exception:
            ct = ""
        if "diagram" in ct.lower():
            return True
    return False


def _is_smartart(el, slide_part):
    """含 dgm 命名空间元素，或任一 r: 属性指向 diagram* 关系."""
    try:
        if el.xpath(u'.//*[namespace-uri()="%s"]' % DGM_NS):
            return True
    except Exception:
        pass
    try:
        for node in el.iter():
            for aname in list(node.attrib):
                if _attr_ns(aname) != R_NS:
                    continue
                rid = node.get(aname)
                try:
                    rel = slide_part.rels[rid]
                except Exception:
                    continue
                if _is_diagram_rel(rel.reltype, rel.target_part if not rel.is_external else None):
                    return True
    except Exception:
        pass
    return False


class _SkipShape(Exception):
    """A whole top-level shape cannot be cloned; carries the skip reason."""

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


# ---- part naming / part-tree cloning ----
def _dest_partname_template(src_part):
    """Single-%d template for the cloned part, staying in the source family."""
    try:
        ct = str(getattr(src_part, "content_type", "") or "")
    except Exception:
        ct = ""
    try:
        pn = str(src_part.partname)
    except Exception:
        pn = ""
    stem, ext = os.path.splitext(os.path.basename(pn))
    ext = (ext or ".bin").lower()
    stem = re.sub(r"\d+$", "", stem)
    stem = re.sub(r"[^0-9A-Za-z]+", "_", stem).strip("_") or "part"

    if ct.startswith("image/"):
        return "/ppt/media/image%d" + ext
    if ct.startswith("video/"):
        return "/ppt/media/video%d" + ext
    if ct.startswith("audio/"):
        return "/ppt/media/audio%d" + ext
    if ct == CT.DML_CHART:
        return "/ppt/charts/chart%d.xml"
    if ct == CT.OFC_CHART_STYLE:
        return "/ppt/charts/style%d.xml"
    if ct == CT.OFC_CHART_COLORS:
        return "/ppt/charts/colors%d.xml"
    if ct == CT.OFC_THEME_OVERRIDE:
        return "/ppt/charts/theme%d.xml"
    if ct == CT.OFC_THEME:
        return "/ppt/theme/theme%d.xml"
    if ct == CT.SML_SHEET_MAIN or "spreadsheetml" in ct:
        return "/ppt/embeddings/" + stem + "%d" + ext
    if ct == CT.OFC_OLE_OBJECT:
        return "/ppt/embeddings/" + (stem if stem else "oleObject") + "%d" + ext
    if ct == CT.OFC_PACKAGE:
        return "/ppt/embeddings/" + stem + "%d" + ext
    if ct == CT.OFC_VML_DRAWING:
        return "/ppt/drawings/vmlDrawing%d" + ext
    if "chart" in ct:
        return "/ppt/charts/" + stem + "%d.xml"
    return "/ppt/" + stem + "%d" + ext  # generic family


class _PartCloner:
    """Clone source slide's parts into dst package (rid_map + partname visited dedupe)."""

    def __init__(self, src_slide_part, dst_slide_part):
        self.src_slide = src_slide_part
        self.dst_slide = dst_slide_part
        self.pkg = dst_slide_part.package
        self.rid_map = {}
        self.visited = {}

    def map_relid(self, rid):
        """Resolve one r-attr value on the source slide -> (new_rId, [copied partnames])."""
        cached = self.rid_map.get(rid)
        if cached is not None:
            return cached, []
        try:
            rel = self.src_slide.rels[rid]
        except Exception:
            raise _SkipShape("unsupported:关系 %s 无法解析(悬空引用)" % rid)
        if rel.is_external:
            new_rid = self.dst_slide.relate_to(rel.target_ref, RT.HYPERLINK, is_external=True)
            self.rid_map[rid] = new_rid
            return new_rid, []
        target = rel.target_part
        if target is None or _is_diagram_rel(rel.reltype, target):
            raise _SkipShape("smartart")
        new_part = self.clone_part(target)
        new_rid = self.dst_slide.relate_to(new_part, rel.reltype)
        self.rid_map[rid] = new_rid
        return new_rid, [str(target.partname)]

    def clone_part(self, src_part):
        """Deep-clone a package part (and its whole rel tree) deterministically."""
        try:
            src_pn = src_part.partname
        except Exception:
            raise _SkipShape("unsupported:part 缺少 partname")
        cached = self.visited.get(src_pn)
        if cached is not None:
            return cached
        try:
            ct = str(src_part.content_type or "")
        except Exception:
            ct = ""
        try:
            blob = bytes(src_part.blob)
        except Exception:
            raise _SkipShape("unsupported:part %s 内容不可读" % src_pn)
        new_part = Part(
            PackURI(str(self.pkg.next_partname(_dest_partname_template(src_part)))),
            ct or CT.XML, self.pkg, blob,
        )
        self.visited[src_pn] = new_part
        rid_map = {}
        for rid in sorted(list(src_part.rels), key=_rid_sort_key):
            rel = src_part.rels[rid]
            if rel.is_external:
                new_rid = new_part.relate_to(rel.target_ref, rel.reltype, is_external=True)
            else:
                tgt = rel.target_part
                if tgt is None:
                    raise _SkipShape("unsupported:关系 %s 目标为空" % rid)
                if _is_diagram_rel(rel.reltype, tgt):
                    raise _SkipShape("smartart")
                new_rid = new_part.relate_to(self.clone_part(tgt), rel.reltype)
            rid_map[rid] = new_rid
        if rid_map:
            _remap_blob_xml(new_part, rid_map)
        return new_part


def _remap_blob_xml(new_part, rid_map):
    """Rewrite r:* attrs in cloned XML part (chart→workbook/style/colors); binaries unchanged."""
    try:
        root = etree.fromstring(bytes(new_part.blob))
    except Exception:
        return
    changed = False
    for node in root.iter():
        for aname in list(node.attrib):
            if _attr_ns(aname) != R_NS:
                continue
            new_rid = rid_map.get(node.get(aname))
            if new_rid is not None and new_rid != node.get(aname):
                node.set(aname, new_rid)
                changed = True
    if changed:
        new_part.blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _copy_and_remap_element(src_el, cloner):
    """Deepcopy one shape element with every r:* attr remapped -> (copy, part_copies)."""
    el = copy.deepcopy(src_el)
    part_copies = []
    seen = set()
    for node in el.iter():
        for aname in list(node.attrib):
            if _attr_ns(aname) != R_NS:
                continue
            new_rid, copies = cloner.map_relid(node.get(aname))
            node.set(aname, new_rid)
            for partname in copies:
                if partname not in seen:
                    seen.add(partname)
                    part_copies.append(partname)
    return el, part_copies


# ---- two-pass: cNvPr + connectors ----
def _renumber_cnvpr(dst_sp_tree, new_roots):
    """Pass A: fresh unique ids for every cNvPr in the copied subtrees.

    Returns (old_id->new_id map of first occurrence, number renumbered).
    """
    existing = set()
    for cnvpr in dst_sp_tree.iter("{%s}cNvPr" % P_NS):
        try:
            existing.add(int(str(cnvpr.get("id"))))
        except (TypeError, ValueError):
            pass
    next_id = (max(existing) + 1) if existing else 1
    old_to_new = {}
    count = 0
    for root in new_roots:
        for cnvpr in root.iter("{%s}cNvPr" % P_NS):
            old = cnvpr.get("id")
            cnvpr.set("id", str(next_id))
            if old is not None and old not in old_to_new:
                try:
                    old_to_new[int(str(old))] = next_id
                except ValueError:
                    pass
            next_id += 1
            count += 1
    return old_to_new, count


def _is_conn_endpoint(el):
    ns = etree.QName(el).namespace
    local = etree.QName(el).localname
    if ns == A_NS and local in ("stCxn", "endCxn"):
        return True
    if ns in (A14_NS, P14_NS) and "cxn" in local.lower():  # extension connection markers
        return True
    return False


def _fix_connectors(new_roots, old_to_new):
    """Pass B: rewrite stCxn/endCxn ids; drop connectors pointing at non-copied shapes.

    Returns (fixed_count, warnings, surviving_roots): a root that is itself a
    dropped connector is removed from the list (detached copies have no parent).
    """
    fixed = 0
    warnings = []
    kept = []
    for root in new_roots:
        conns = [n for n in root.iter("{%s}cxnSp" % P_NS) if n is not root]
        if _tag_of(root) == "cxnSp":
            conns.insert(0, root)
        drop_root = False
        for cxn in conns:
            endpoints = [e for e in cxn.iter() if _is_conn_endpoint(e)]
            ok, dangling = True, []
            for ep in endpoints:
                old = ep.get("id")
                if old is None:
                    continue
                try:
                    key = int(str(old))
                except ValueError:
                    key = str(old)
                if key in old_to_new:
                    ep.set("id", str(old_to_new[key]))
                else:
                    ok = False
                    dangling.append(str(old))
            if ok and endpoints:
                fixed += 1
                continue
            if not ok:
                if cxn is root:
                    drop_root = True  # detached top-level copy: filter below
                else:
                    parent = cxn.getparent()
                    if parent is not None:
                        parent.remove(cxn)
                warnings.append(
                    "连接线 %s 已剔除: stCxn/endCxn 指向未被复制或不在模板内的图形 (id %s)"
                    % (_shape_name(cxn) or "?", ",".join(dangling)))
        if not drop_root:
            kept.append(root)
    return fixed, warnings, kept


def _make_scale_group(src_w, src_h, dst_w, dst_h, children):
    """Uniform scale wrapper: 等比缩放 + 居中 letterbox，绝不做非等比拉伸，
    避免形状越过页边或图片被横向压扁。"""
    s = min(float(dst_w) / src_w, float(dst_h) / src_h) if src_w and src_h else 1.0
    ext_w, ext_h = int(src_w * s), int(src_h * s)
    off_x, off_y = (int(dst_w) - ext_w) // 2, (int(dst_h) - ext_h) // 2
    group = etree.fromstring(
        _GROUPSHAPE.format(P=P_NS, A=A_NS, ox=off_x, oy=off_y,
                           dx=ext_w, dy=ext_h, sx=int(src_w), sy=int(src_h)).encode("utf-8"))
    for child in children:
        group.append(child)
    return group


def _dst_slide_size(dst_slide):
    """(cx, cy) EMU of the deck the dst slide belongs to; (0, 0) when unknown."""
    try:
        pres_part = dst_slide.part.package.main_document_part
        sldsz = _direct_child(pres_part._element, "{%s}sldSz" % P_NS)
        if sldsz is None:
            return 0, 0
        return int(sldsz.get("cx") or 0), int(sldsz.get("cy") or 0)
    except Exception:
        return 0, 0


# ---- B1 public API ----
def clone_objects_into_target(src_path, src_slide_idx, dst_slide,
                              skip_placeholder=True, scale_to_target=True,
                              skip_pictures=False):
    """Clone non-text content objects from src slide into dst_slide's spTree.

    skip_pictures=True 时跳过 p:pic 顶层元素(编排器改用受控等比网格摆图，避免整页
    克隆把源坐标系的凌乱布局原样搬进模板，76.33→69 教训)。跳过的图片记入 skipped
    (reason 以 "picture:" 开头)，并在报告里累计 pic_skipped / pic_cloned。

    Returns {"cloned": [{"kind","name","part_copies"}],
             "pic_cloned": int, "pic_skipped": int,
             "skipped": [{"name","reason": smartart|placeholder|picture:<why>|unsupported:<why>}],
             "scale": {"src_size","dst_size"(cx/cy EMU),"scale_factor",
                       "wrapped_in_group","scale_x","scale_y"},
             "connectors_fixed": int, "ids_renumbered": int, "warnings": [str]}.
    """
    src_prs = Presentation(str(src_path))
    src_slides = list(src_prs.slides)
    try:
        src_slide = src_slides[int(src_slide_idx)]
    except IndexError:
        raise ValueError("src_slide_idx=%r 越界 (共 %d 页)" % (src_slide_idx, len(src_slides)))

    src_sp_tree = src_slide.shapes._spTree
    dst_sp_tree = dst_slide.shapes._spTree

    src_w = int(src_prs.slide_width or 0)
    src_h = int(src_prs.slide_height or 0)
    dst_w, dst_h = _dst_slide_size(dst_slide)
    needs_wrap = bool(scale_to_target and src_w > 0 and dst_w > 0 and (src_w, src_h) != (dst_w, dst_h))

    cloner = _PartCloner(src_slide.part, dst_slide.part)
    report = {"cloned": [], "skipped": [], "scale": {}, "connectors_fixed": 0,
              "ids_renumbered": 0, "pic_cloned": 0, "pic_skipped": 0,
              "warnings": []}
    children = []

    for child in src_sp_tree:
        local = _tag_of(child)
        if local in TREE_PROPS_TAGS:
            continue  # spTree 自身的 nvGrpSpPr/grpSpPr/extLst
        name = _shape_name(child)
        try:
            if local not in CLONEABLE_TAGS:
                raise _SkipShape("unsupported:无法迁移顶层元素 <%s>" % local)
            if skip_placeholder and _is_placeholder_shape(child):
                raise _SkipShape("placeholder")
            if skip_pictures and local == "pic":
                report["pic_skipped"] += 1
                raise _SkipShape("picture:由编排器按受控网格重排(方案设计)")
            if _is_smartart(child, src_slide.part):
                raise _SkipShape("smartart")
            copied, part_copies = _copy_and_remap_element(child, cloner)
            if local == "pic":
                report["pic_cloned"] += 1
            children.append(copied)
            report["cloned"].append(
                {"kind": _classify_shape(child), "name": name, "part_copies": part_copies})
        except _SkipShape as err:
            report["skipped"].append({"name": name, "reason": err.reason})
        except Exception as err:  # 防御: 单个图形失败不影响整体
            reason = "unsupported:%s:%s" % (type(err).__name__, str(err))
            report["skipped"].append({"name": name, "reason": reason[:200]})
            report["warnings"].append("图形 %s 克隆失败已跳过: %s" % (name, reason[:160]))

    # 两遍法统一处理新子树(含外包缩放组自身的 cNvPr)后再挂载
    wrapped = bool(children) and needs_wrap
    if children:
        roots = children
        if wrapped:
            roots = [_make_scale_group(src_w, src_h, dst_w, dst_h, children)]
        old_to_new, n_ids = _renumber_cnvpr(dst_sp_tree, roots)
        report["ids_renumbered"] = n_ids
        n_fixed, warnings, roots = _fix_connectors(roots, old_to_new)
        report["connectors_fixed"] += n_fixed
        report["warnings"].extend(warnings)
        if wrapped:
            dst_sp_tree.append(roots[0])
        else:
            for copied in roots:
                dst_sp_tree.append(copied)

    sx = (float(dst_w) / src_w) if src_w else 1.0
    sy = (float(dst_h) / src_h) if src_h else 1.0
    report["scale"] = {
        "src_size": {"cx": src_w, "cy": src_h},
        "dst_size": {"cx": dst_w, "cy": dst_h},
        "scale_factor": round(min(sx, sy), 6) if wrapped else 1.0,
        "scale_x": round(sx, 6),
        "scale_y": round(sy, 6),
        "wrapped_in_group": wrapped,
    }
    return report


# ---- audit ----
def _audit_chart_part(part, rec):
    """Every r:* attribute inside a chart part must resolve in that chart's rels."""
    try:
        root = etree.fromstring(bytes(part.blob))
    except Exception:
        rec["dangling_relids"].append("chart:%s xml 不可解析" % part.partname)
        return
    for node in root.iter():
        for aname in list(node.attrib):
            if _attr_ns(aname) != R_NS:
                continue
            rid = node.get(aname)
            try:
                part.rels[rid]
            except Exception:
                rec["dangling_relids"].append(
                    "chart(%s) %s %s=%s"
                    % (part.partname, _tag_of(node), re.sub(r"^\{.*?\}", "", aname), rid))


def audit_cloned_objects(pptx_path):
    """Per-slide audit of complex objects; "ok" iff no dangling r: refs (slide +
    chart level) and no duplicate cNvPr ids on any slide."""
    prs = Presentation(str(pptx_path))
    slides = []
    ok = True
    for idx, slide in enumerate(prs.slides, 1):
        rec = {"page": idx, "charts": 0, "pictures": 0, "tables": 0, "groups": 0,
               "connectors": 0, "ole": 0, "dangling_relids": [], "dup_cnvpr_ids": []}
        try:
            sp_tree = slide.shapes._spTree
        except Exception:
            slides.append(rec)
            ok = False
            continue
        for child in sp_tree:
            local = _tag_of(child)
            if local in TREE_PROPS_TAGS:
                continue
            kind = _classify_shape(child)
            if kind == "picture":
                rec["pictures"] += 1
            elif kind == "table":
                rec["tables"] += 1
            elif kind == "chart":
                rec["charts"] += 1
            elif kind == "ole":
                rec["ole"] += 1
            if local == "grpSp":
                rec["groups"] += 1
            if local == "cxnSp":
                rec["connectors"] += 1
        rels = slide.part.rels
        for node in sp_tree.iter():
            for aname in list(node.attrib):
                if _attr_ns(aname) != R_NS:
                    continue
                rid = node.get(aname)
                try:
                    rel = rels[rid]
                except Exception:
                    rec["dangling_relids"].append(
                        "%s %s=%s" % (_tag_of(node), re.sub(r"^\{.*?\}", "", aname), rid))
                    continue
                if rel.is_external:
                    continue
                target = rel.target_part
                if target is None:
                    rec["dangling_relids"].append(
                        "%s %s=%s (空目标)"
                        % (_tag_of(node), re.sub(r"^\{.*?\}", "", aname), rid))
                    continue
                try:
                    ct = str(getattr(target, "content_type", "") or "")
                except Exception:
                    ct = ""
                if "chart" in ct:
                    _audit_chart_part(target, rec)
        seen = {}
        for cnvpr in sp_tree.iter("{%s}cNvPr" % P_NS):
            if cnvpr.get("id") is None:
                continue
            seen[cnvpr.get("id")] = seen.get(cnvpr.get("id"), 0) + 1
        rec["dup_cnvpr_ids"] = [k for k, v in seen.items() if v > 1]
        if rec["dangling_relids"] or rec["dup_cnvpr_ids"]:
            ok = False
        slides.append(rec)
    verdict = "ok" if ok else "review"
    if ok:
        note = "全部页面 r: 引用与 chart part 内部引用均可解析, cNvPr id 无重复。"
    else:
        note = "发现 %d 页存在悬空关系或重复 cNvPr id, 需人工复核。" % sum(
            1 for rec in slides if rec["dangling_relids"] or rec["dup_cnvpr_ids"])
    return {"slides": slides, "verdict": verdict, "note": note}


# ---- B2: text frame skeleton ----
def _first_run_rpr(shape):
    """Deepcopy of the first existing a:rPr in the frame, or None."""
    try:
        tf = shape.text_frame
    except Exception:
        return None
    for paragraph in tf.paragraphs:
        for run in paragraph.runs:
            rpr = _direct_child(run._r, "{%s}rPr" % A_NS)
            return copy.deepcopy(rpr) if rpr is not None else None
    return None


def _rank_text_frames(dst_slide):
    """Non-placeholder text-bearing shapes ranked (font size desc, text len desc)."""
    ranked = []
    for shape in dst_slide.shapes:
        el = shape._element
        if _is_placeholder_shape(el) or _direct_child(el, "{%s}txBody" % P_NS) is None:
            continue
        try:
            size = 0.0
            text_len = 0
            for paragraph in shape.text_frame.paragraphs:
                text_len += len(paragraph.text)
                for run in paragraph.runs:
                    try:
                        sz = run.font.size
                        if sz is not None:
                            size = max(size, float(sz.pt))
                    except Exception:
                        pass
        except Exception:
            continue
        ranked.append((shape, -size, -text_len))
    ranked.sort(key=lambda item: (item[1], item[2]))  # stable → document order for ties
    return [item[0] for item in ranked]


def _set_frame_text(shape, lines):
    """Replace frame content; each line = one paragraph; '\\n' → soft line break.

    First-run rPr of the frame is captured before clearing and re-applied to the
    first run of every new paragraph.
    """
    tf = shape.text_frame
    rpr = _first_run_rpr(shape)
    tf.clear()
    paragraphs = [tf.paragraphs[0]]
    paragraphs.extend(tf.add_paragraph() for _ in lines[1:])
    for paragraph, line in zip(paragraphs, lines):
        paragraph.text = str(line)
        if rpr is not None and paragraph.runs:
            paragraph.runs[0]._r.insert(0, rpr)


def replace_text_shapes(dst_slide, title=None, bullets=None, keep_others=True):
    """B2 helper: rank text frames, morph the first into `title`, the next into `bullets`.

    - ranking: (max run font size desc, total text length desc), stable ties;
    - only non-placeholder text-bearing shapes qualify (target pipeline fills
      real placeholders itself);
    - title → 单段落 (inner '\\n' becomes a:br), 保持该 frame 首 run rPr；
      bullets(list of str) → 每项一段，同样保持首 run rPr；
    - keep_others=True (default): 未使用的 frame 不动; False → 清空。

    Returns {"title_shape", "body_shape", "claimed", "shortfall"}.
    """
    pool = _rank_text_frames(dst_slide)
    needed = sum(1 for value in (title, bullets) if value is not None)
    shortfall = len(pool) < needed
    claimed, title_shape, body_shape = [], None, None

    if title is not None and pool:
        _set_frame_text(pool[0], [title])
        title_shape = pool[0].name
        claimed.append(title_shape)

    if bullets is not None:
        lines = [bullets] if isinstance(bullets, str) else list(bullets)
        idx = 1 if title is not None else 0
        if len(pool) > idx:
            _set_frame_text(pool[idx], lines)
            body_shape = pool[idx].name
            claimed.append(body_shape)

    if not keep_others:
        used = set(claimed)
        for frame in pool:
            if frame.name in used:
                continue
            try:
                frame.text_frame.clear()
            except Exception:
                pass

    return {"title_shape": title_shape, "body_shape": body_shape,
            "claimed": claimed, "shortfall": shortfall}