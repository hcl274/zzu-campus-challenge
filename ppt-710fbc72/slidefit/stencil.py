# -*- coding: utf-8 -*-
"""slidefit.stencil — B2: 手工排版型模板 stencil 分流(示例页克隆换文).

背景/杠杆 B2: 部分真实学术模板的 slideLayout 几乎不声明占位符, 封面/章节页/封底
的设计落在模板 .pptx 内部"示例幻灯片"上的自由文本框/自选图形/图片装饰里。对这类
"手工排版型"模板, 走占位符管线会退化成裸文本框、丢失设计。本模块提供三条路:

- analyze_stencil_layouts: 探测手工排版证据(版式自身无 title/body 占位符声明,
  且示例页自带 >=2 个带文本的非占位符形状), 产出 hand_layouts 与 stencil_for;
- build_stencil_page: 把模板自身某示例页的形状以 XML 级别克隆进同一模板包内
  ``slides.add_slide(layout)`` 新开的目标页(spTree 挂载、r:embed/r:id 关系
  re-parent 由 slidefit.migrate 完成), 删除新页被 add_slide 实例化的
  TITLE/BODY/CENTER_TITLE/SUBTITLE 占位符(保留 dt/ftr/sldNum 页面 chrome),
  再把标题/要点写进克隆文本骨架: 字号最大的框架收标题、次大的框架收要点,
  其余装饰原样保留; 失败或文本骨架不足时只记录警告与回退计划(管线追加普通文本框),
  绝不凭空造字、绝不抛异常;
- stencil_wants_page: 给编排器一个保守的"该页是否走 stencil"启发式。

要点: 确定性(文档序遍历、无随机/时间戳); 只 import 姊妹模块 migrate 的两个公开
函数; 同一包内克隆会复制媒体 part(图片字节一致), 渲染与关系审计不受影响。
仅依赖 stdlib + lxml + python-pptx。
"""
from __future__ import annotations

from lxml import etree

from pptx import Presentation
from pptx.oxml.ns import qn

from slidefit.migrate import clone_objects_into_target, replace_text_shapes

__all__ = ["analyze_stencil_layouts", "build_stencil_page", "stencil_wants_page"]

# 标题族: 页面"标题位"由 title/ctrTitle 承载, subTitle 也视为标题族(封面副标题位)。
# 正文族: body + obj(编排器 body 填充兼容 OBJECT 类型, 见 slidefit.apply)。
TITLE_PH_TYPES = frozenset({"title", "ctrTitle", "subTitle"})
BODY_PH_TYPES = frozenset({"body", "obj"})
# stencil 建页时要从新页上摘除的占位符(原始 type 名); dt/ftr/sldNum 属于页面
# chrome, 必须保留。
STRIP_PH_TYPES = frozenset({"title", "body", "ctrTitle", "subTitle"})
# 无 catalog 时的角色偏好: 封面/章节/封底/致谢/目录优先尝试示例页克隆。
STENCIL_FRIENDLY_ROLES = frozenset(
    {"cover", "section", "closing", "acknowledgment", "acknowledgement", "toc"}
)

C_NS = "http://schemas.openxmlformats.org/drawingml/2006/chart"
TREE_PROPS_TAGS = frozenset({"nvGrpSpPr", "grpSpPr", "extLst"})

_FALLBACK_NOTE = (
    "回退计划: 管线将追加普通文本框承载标题/要点, "
    "本页克隆的版式装饰(背景/图形/图片/小字标签)保留不变"
)


# ---------------------------------------------------------------- tiny helpers
def _localname(el):
    return etree.QName(el).localname


def _direct_child(el, tag):
    for child in el:
        if child.tag == tag:
            return child
    return None


def _shape_name(el):
    cnvpr = _direct_child(el, qn("p:cNvPr"))
    if cnvpr is None:
        for node in el.iter(qn("p:cNvPr")):
            cnvpr = node
            break
    if cnvpr is None:
        return None
    return cnvpr.get("name")


def _is_ph_shape(el):
    """Any p:ph in the nv chain => placeholder (mirrors migrate semantics)."""
    for child in el:
        local = _localname(child)
        if local.startswith("nv") and "Pr" in local:
            if any(True for _ in child.iter(qn("p:ph"))):
                return True
    return False


def _raw_ph_type(el):
    """Raw p:ph/@type of a shape element; None when absent / no ph element."""
    for child in el:
        local = _localname(child)
        if local.startswith("nv") and "Pr" in local:
            for ph in child.iter(qn("p:ph")):
                return ph.get("type")
    return None


def _has_nonempty_text(sp_el):
    """p:sp carries at least one non-empty a:t in its own txBody."""
    tx_body = _direct_child(sp_el, qn("p:txBody"))
    if tx_body is None:
        return False
    return any(bool((t.text or "").strip()) for t in tx_body.iter(qn("a:t")))


def _shape_counts(sp_tree):
    """(text_frames, pictures, charts) over non-placeholder shapes, doc order.

    text_frames counts p:sp with non-empty text (top level and inside groups);
    pictures counts p:pic subtrees; charts counts graphicFrame chart frames.
    Deterministic: pure counting, no mutation.
    """
    text_frames = pictures = charts = 0
    for child in sp_tree:
        local = _localname(child)
        if local in TREE_PROPS_TAGS or _is_ph_shape(child):
            continue
        if local == "sp":
            if _has_nonempty_text(child):
                text_frames += 1
        elif local == "grpSp":
            text_frames += sum(1 for sp in child.iter(qn("p:sp"))
                               if _has_nonempty_text(sp))
        pictures += sum(1 for _ in child.iter(qn("p:pic")))
        if local == "graphicFrame":
            if _direct_child(child, "{%s}chart" % C_NS) is not None:
                charts += 1
        else:
            charts += sum(
                1 for gf in child.iter(qn("p:graphicFrame"))
                if _direct_child(gf, "{%s}chart" % C_NS) is not None)
    return text_frames, pictures, charts


def _layout_sp_tree(layout):
    """The layout part's own spTree element (its own ph declarations), else None."""
    try:
        el = layout._element
    except Exception:
        return None
    try:
        if el.tag == qn("p:cSld"):
            c_sld = el
        else:
            c_sld = _direct_child(el, qn("p:cSld"))
        if c_sld is None:
            return None
        return _direct_child(c_sld, qn("p:spTree"))
    except Exception:
        return None


def _layout_ph_types(layout):
    """Set of raw p:ph/@type declared in the layout's OWN spTree (doc order free)."""
    types = set()
    sp_tree = _layout_sp_tree(layout)
    if sp_tree is None:
        return types
    for child in sp_tree:
        if _localname(child) in TREE_PROPS_TAGS:
            continue
        for ph in child.iter(qn("p:ph")):
            t = ph.get("type")
            if t:
                types.add(t)
    return types


# ------------------------------------------------- analyze (detection pass)
def analyze_stencil_layouts(template_path):
    """Inspect a template .pptx for hand-layout evidence.

    Returns dict:
      {"slides": [{"slide": 0-based index, "layout": layout_name,
                   "hand": bool, "text_shapes": n, "title_ph": bool, "body_ph": bool,
                   "pictures": n, "charts": n}],
       "hand_layouts": [layout_name...],   # unique layouts with >=1 hand sample slide
       "stencil_for": {layout_name: [0-based sample slide indices, best(=most text shapes) first]},
       "note": str}
    A slide is "hand" when: its slide layout has NO title placeholder AND NO body placeholder,
    AND the slide itself carries >=2 text-bearing non-placeholder shapes.
    Layout detection uses the slide's own layout element placeholder declarations.
    """
    prs = Presentation(str(template_path))
    slides = []
    hand_layouts = []
    hand_count = 0
    idx_text = {}
    for idx, slide in enumerate(prs.slides):
        layout = None
        layout_name = ""
        try:
            layout = slide.slide_layout
            layout_name = layout.name if layout is not None else ""
        except Exception:
            layout_name = ""
        title_ph = False
        body_ph = False
        if layout is not None:
            types = _layout_ph_types(layout)
            title_ph = bool(TITLE_PH_TYPES & types)
            body_ph = bool(BODY_PH_TYPES & types)
        try:
            text_shapes, pictures, charts = _shape_counts(slide.shapes._spTree)
        except Exception:
            text_shapes = pictures = charts = 0
        hand = bool(not title_ph and not body_ph and text_shapes >= 2)
        slides.append({
            "slide": idx,
            "layout": layout_name,
            "hand": hand,
            "text_shapes": text_shapes,
            "title_ph": title_ph,
            "body_ph": body_ph,
            "pictures": pictures,
            "charts": charts,
        })
        idx_text[idx] = text_shapes
        if hand:
            hand_count += 1
            if layout_name not in hand_layouts:
                hand_layouts.append(layout_name)

    # stencil_for: hand sample indices per layout, most text shapes first (tie -> doc order)
    stencil_for = {}
    for rec in slides:
        if not rec["hand"]:
            continue
        stencil_for.setdefault(rec["layout"], []).append(rec["slide"])
    for name in list(stencil_for):
        stencil_for[name] = sorted(
            stencil_for[name], key=lambda i: (-idx_text.get(i, 0), i))

    if hand_layouts:
        note = ("发现 %d 页手工排版示例(版式无 title/body 占位符声明且自带 >=2 个自由文本框), "
                "涉及 %d 个版式: %s; 可用 build_stencil_page 克隆示例页并换文。"
                % (hand_count, len(hand_layouts), ", ".join(hand_layouts)))
    else:
        note = "未发现手工排版示例页: 模板为常规占位符风格, stencil 不启用, 建议走占位符管线。"
    return {
        "slides": slides,
        "hand_layouts": hand_layouts,
        "stencil_for": stencil_for,
        "note": note,
    }


# -------------------------------------------------------- build (stencil page)
def _remove_title_body_ph(dst_slide):
    """Delete TITLE/BODY/CENTER_TITLE/SUBTITLE placeholders off the new slide.

    Uses python-pptx resolved placeholder type first (handles add_slide's cloned
    ph whose @type may be absent and is inherited by idx), then a raw @type pass
    over remaining direct spTree children. dt/ftr/sldNum and any ph not in the
    strip set are left untouched. Returns removed shape names.
    """
    sp_tree = dst_slide.shapes._spTree
    removed = []
    try:
        from pptx.enum.shapes import PP_PLACEHOLDER_TYPE as PPT
        strip = {PPT.TITLE, PPT.BODY, PPT.CENTER_TITLE, PPT.SUBTITLE}
        for ph in dst_slide.placeholders:
            try:
                if ph._element.getparent() is not sp_tree:
                    continue
                ptype = ph.placeholder_format.type
            except Exception:
                ptype = None
            raw = _raw_ph_type(ph._element)
            if ptype in strip or raw in STRIP_PH_TYPES:
                removed.append(_shape_name(ph._element) or raw or str(ptype))
                ph._element.getparent().remove(ph._element)
    except Exception:
        pass  # pptx 级枚举失败: 走原始 type 扫描兜底
    for child in list(sp_tree):
        if _localname(child) in TREE_PROPS_TAGS:
            continue
        if _raw_ph_type(child) in STRIP_PH_TYPES:
            removed.append(_shape_name(child) or _raw_ph_type(child))
            sp_tree.remove(child)
    return removed


def _set_notes_text(dst_slide, notes_text):
    """Optional native speaker notes; failures are non-fatal (warn only)."""
    if notes_text is None:
        return None
    try:
        dst_slide.notes_slide.notes_text_frame.text = str(notes_text)
        return None
    except Exception as err:
        return "备注写入失败(非致命): %s" % err


def build_stencil_page(template_path, layout, sample_slide_idx, dst_slide,
                       title, bullets, notes_text=None):
    """Fill a dst_slide (already created via slides.add_slide(layout) inside the SAME
    template package) from the template's sample slide idx:

    1. Clone the sample slide's shapes into dst_slide with
       clone_objects_into_target(template_path, sample_slide_idx, dst_slide,
                                 skip_placeholder=True, scale_to_target=False).
       (Source==dest size here; target deck == template deck, so no wrap group; pictures
        cloned exactly where the sample had them. Part duplication within the package is accepted.)
    2. After cloning, DELETE any placeholder shapes on dst_slide of type TITLE/BODY/CENTER_TITLE/
       SUBTITLE (the sample slide gets cloned without ph shapes since they are "placeholder"-skipped
       anyway, but add_slide instantiates its own ph shapes; removing them keeps the page clean and
       matches the template's own hand style). KEEP dt/ftr/sldNum ph for page chrome.
    3. Optional: set dst_slide notes slide text to notes_text via python-pptx if provided.
    4. Text swap: title/bullets into the cloned frames with replace_text_shapes(...). The LARGEST
       text frame receives `title`; the NEXT largest receives the body bullets. Survivors pass.

    Returns dict {"cloned": cloned list from the migrate report, "migrate_report": {...raw...},
                  "text": replace_text_shapes result, "removed_ph": [names], "warnings": [...]}.
    If clone+text swap leaves the body missing (text result shortfall True) OR the clone report has
    zero cloned text-bearing shapes, record a warning stating the fallback plan (pipeline will add a
    plain textbox instead); DO NOT fabricate text out of nowhere and DO NOT raise.
    """
    warnings = []
    try:
        migrate_report = clone_objects_into_target(
            str(template_path), sample_slide_idx, dst_slide,
            skip_placeholder=True, scale_to_target=False)
        warnings.extend(str(w) for w in (migrate_report.get("warnings") or []))
    except Exception as err:
        return {"error": "stencil 克隆失败: %s" % err}
    try:
        removed_ph = _remove_title_body_ph(dst_slide)
        notes_warn = _set_notes_text(dst_slide, notes_text)
        if notes_warn:
            warnings.append(notes_warn)
        text_report = replace_text_shapes(
            dst_slide, title=title, bullets=bullets, keep_others=True)
        text_frames, _, _ = _shape_counts(dst_slide.shapes._spTree)
    except Exception as err:
        return {"error": "stencil 换文失败: %s" % err}

    # layout-name sanity (informational only; never fatal)
    try:
        actual = dst_slide.slide_layout.name
    except Exception:
        actual = None
    if layout and actual and layout != actual:
        warnings.append("dst_slide 实际版式 '%s' 与参数 layout '%s' 不一致, 仍按参数页面执行"
                        % (actual, layout))

    cloned = list(migrate_report.get("cloned") or [])
    # 文本骨架空位判据: 页面此刻的非占位符带文本框架数(克隆装饰若被换文, 框架仍在)。
    needed = sum(1 for value in (title, bullets) if value is not None)
    shortfall = bool(text_report.get("shortfall"))
    if shortfall:
        warnings.append(
            "克隆文本骨架不足: 需重塑 %d 个文本框架(标题/要点)但可用框架不够; %s"
            % (needed, _FALLBACK_NOTE))
    elif text_frames == 0:
        warnings.append(
            "示例页克隆结果不含任何带文本的框架(migrate 报告克隆 %d 项装饰对象); %s"
            % (len(cloned), _FALLBACK_NOTE))

    return {
        "cloned": cloned,
        "migrate_report": migrate_report,
        "text": text_report,
        "removed_ph": removed_ph,
        "warnings": warnings,
    }


# ---------------------------------------------------------------- orchestration
def _per_layout_evidence(catalog, layout_name):
    """Hand-added per-layout flags tolerated: layouts[i].hand / .stencil / sample lists."""
    layouts = catalog.get("layouts") if isinstance(catalog, dict) else None
    if not isinstance(layouts, list):
        return False
    for entry in layouts:
        if not isinstance(entry, dict) or entry.get("name") != layout_name:
            continue
        if entry.get("hand") is True or entry.get("stencil") is True:
            return True
        for key in ("stencil_slides", "sample_slides", "stencil_for"):
            value = entry.get(key)
            if isinstance(value, (list, tuple)) and value:
                return True
    return False


def stencil_wants_page(catalog, layout_name, role):
    """Given the pipeline's template catalog dict (may be None) and roles like
    cover/section/closing, return (use_stencil: bool, reason: str). Order of
    preference when catalog missing: roles cover/section/closing/acknowledgment/toc
    are stencil-friendly; content roles only when layout evidence says hand. This
    is a heuristic; be conservative: return False unless evidence exists.
    (catalog may contain {"layouts":[{...}], "hand_layouts":[...],
    "stencil_for":{...}} as produced above or hand-added by the orchestrator;
    tolerate missing keys.)
    """
    role = (role or "").strip().lower()
    layout_name = layout_name or ""
    friendly = role in STENCIL_FRIENDLY_ROLES

    if catalog is None:
        if friendly:
            return True, ("catalog 缺失: 角色 '%s' 属 stencil 友好类型"
                          "(cover/section/closing/acknowledgment/toc), 优先尝试示例页克隆"
                          % role)
        return False, ("catalog 缺失且角色 '%s' 为内容页: 无手工排版证据, 保守不启用 stencil"
                       % role)

    hand_layouts = catalog.get("hand_layouts")
    stencil_for = catalog.get("stencil_for")
    has_evidence_keys = isinstance(hand_layouts, (list, tuple)) or isinstance(stencil_for, dict)
    if not has_evidence_keys:
        if _per_layout_evidence(catalog, layout_name):
            return True, ("catalog.layouts 中版式 '%s' 带手工排版标记(hand/stencil), 启用 stencil"
                          % layout_name)
        if friendly:
            return True, ("catalog 无手工排版证据键, 角色 '%s' 属 stencil 友好类型, "
                          "按序优先尝试示例页克隆(失败可回退文本框)" % role)
        return False, ("catalog 无手工排版证据键且角色 '%s' 为内容页: 保守不启用 stencil"
                       % role)

    hand_set = {str(n) for n in (hand_layouts or [])} if isinstance(hand_layouts, (list, tuple)) else set()
    samples = stencil_for.get(layout_name) if isinstance(stencil_for, dict) else None
    samples = [s for s in samples] if isinstance(samples, (list, tuple)) else []
    if layout_name in hand_set or (isinstance(stencil_for, dict) and layout_name in stencil_for):
        if samples:
            if not friendly:
                return False, ("版式 '%s' 为手工排版但角色 '%s' 是内容页: 保守策略不启用 "
                               "stencil, 走占位符/文本框回退(内容完整优先于版式克隆, 76.33→69 教训)"
                               % (layout_name, role))
            return True, ("版式 '%s' 为手工排版且角色 '%s' 属 stencil 友好类型(cover/section/"
                          "closing/acknowledgment/toc), stencil_for 提供 %d 个示例页(最佳优先): %s"
                          % (layout_name, role, len(samples), str(samples[:5])))
        return False, ("版式 '%s' 标记为手工排版但无可用示例页索引, 改走占位符/文本框回退"
                       % layout_name)
    return False, ("catalog 证据显示版式 '%s' 非手工排版(hand_layouts=%s): 不启用 stencil"
                   % (layout_name, len(hand_set)))