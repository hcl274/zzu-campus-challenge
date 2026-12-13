"""Page planning, layout matching, and slide building with genuine inheritance."""
import copy
import os
from pptx import Presentation
from pptx.enum.shapes import PP_PLACEHOLDER_TYPE
from pptx.util import Emu, Pt
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn

from . import template as T
from . import utils
from . import migrate as MIGRATE
from . import stencil as STENCIL

ROLE_KEYWORDS = [
    ("cover", ["封面", "cover", "title page", "标题页", "首页"]),
    ("toc", ["目录", "outline", "contents", "agenda", "overview", "总览", "框架"]),
    ("section", ["section", "部分", "章节", "第", "part"]),
    ("background", ["背景", "background", "introduction", "引言", "研究现状", "motivation", "动机"]),
    ("question", ["问题", "question", "research question", "研究问题", "目标", "objective", "gap"]),
    ("methods", ["方法", "method", "实验", "experiment", "approach", "设计", "方案", "模型", "model"]),
    ("results", ["结果", "result", "findings", "数据", "data", "实验", "表现", "performance"]),
    ("comparison", ["对比", "comparison", "比较", "baseline", "对照", "ablation", "消融"]),
    ("discussion", ["讨论", "discussion", "分析", "analysis", "解释", "interpretation", "局限", "limitation"]),
    ("conclusion", ["结论", "conclusion", "总结", "summary", "小结", "takeaway", "贡献", "contribution"]),
    ("acknowledgement", ["致谢", "acknowledg", "thanks", "感谢", "谢", "结束", "ending", "closing"]),
]

# role -> ordered layout-name keyword groups (first match wins)
LAYOUT_KEYWORDS = [
    ("cover", ["title slide", "title", "标题", "封面", "cover", "首", "标题幻灯片"]),
    ("toc", ["table of contents", "contents", "目录", "agenda", "outline", "总览", "框架"]),
    ("section", ["section header", "section", "节标题", "章节", "标题", "divider", "过渡"]),
    ("comparison", ["two content", "comparison", "two", "对比", "比较", "双栏", "双内容"]),
    ("acknowledgement", ["closing", "end", "结束", "致谢", "thanks", "thank", "谢谢", "封底"]),
    ("content", ["title and content", "content", "内容", "标题和内容", "title", "正文", "单栏"]),
]


def detect_role(title, body):
    text = utils.norm((title or "") + " " + " ".join(body or []))
    low = text.lower()
    scores = {}
    for role, kws in ROLE_KEYWORDS:
        scores[role] = sum(1 for k in kws if k in low)
    best = max(scores, key=scores.get)
    if scores[best] == 0:
        return "content"
    return best


def _match_layout_for_role(role, catalog):
    layouts = catalog["layouts"]
    # try role-specific keywords, then generic content keywords
    groups = [g for r, g in LAYOUT_KEYWORDS if r == role] + [
        g for r, g in LAYOUT_KEYWORDS if r == "content"
    ]
    for group in groups:
        for kw in group:
            for l in layouts:
                if kw in l["name"].lower():
                    return l
    # fallback by placeholder composition
    for l in layouts:
        if T.has_placeholder(l, {"title", "ctrTitle"}):
            return l
    return layouts[0] if layouts else None


def choose_layout(role, catalog):
    l = _match_layout_for_role(role, catalog)
    if l is None:
        return None, "no layouts in template"
    reason = f"role '{role}' → layout[{l['index']}] '{l['name']}'"
    if role == "cover" and not T.has_placeholder(l, {"ctrTitle", "title"}):
        reason += " (警告：封面版式缺少标题占位符)"
    return l, reason


def plan_pages(inventory, catalog, task_instruction=""):
    """Build page specs from content inventory; role + target layout per page."""
    pages = []
    # Prefer the starting deck (concrete slide structure) when present.
    deck = inventory.get("deck")
    paper = inventory.get("paper") or {}
    if deck and deck.get("slides"):
        slides = deck["slides"]
        n = len(slides)
        for idx, s in enumerate(slides, 1):
            role = detect_role(s.get("title"), s.get("body"))
            if idx == 1 and n > 1:
                role = "cover"
            elif idx == n and n > 1:
                text = (s.get("title") or "") + " " + " ".join(s.get("body") or [])
                if any(k in text.lower() for k in ("acknowledg", "致谢", "谢谢", "thank", "结束")):
                    role = "acknowledgement"
                elif role not in ("conclusion", "discussion", "acknowledgement"):
                    role = "conclusion"
            layout, reason = choose_layout(role, catalog)
            co = s.get("complex_objects") or {}
            use_migrate = bool(
                co.get("charts") or co.get("groups") or co.get("connectors")
                or co.get("ole") or (co.get("pictures") or 0) >= 3
            )
            stencil_spec = None
            stencil_for = catalog.get("stencil_for") or {}
            if layout is not None and layout.get("name") in stencil_for:
                samples = stencil_for[layout["name"]]
                # R3 保守路由: 仅封面/章节/封底/致谢/目录等非内容角色走示例页克隆；
                # 内容页一律保留文本框兜底(76.33→69 教训)，由 stencil_wants_page 判定。
                use_stencil, _why = STENCIL.stencil_wants_page(catalog, layout["name"], role)
                if samples and use_stencil:
                    stencil_spec = {"sample": samples[0]}
            pages.append({
                "role": role,
                "source": s.get("source"),
                "source_index": s.get("index"),
                "title": s.get("title"),
                "body": s.get("body", []),
                "images": s.get("images", []),
                "tables": s.get("tables", []),
                "notes": s.get("notes", ""),
                "layout_index": layout["index"] if layout else None,
                "layout_name": layout["name"] if layout else None,
                "master_index": layout["master_index"] if layout else None,
                "match_reason": reason,
                "complex_objects": co,
                "migrate_from_deck": use_migrate,
                "deck_path": deck.get("path"),
                "stencil": stencil_spec,
            })
        return pages
    # No deck: derive a canonical structure from the paper.
    title = paper.get("title") or "科研汇报"
    pages.append(_mk("cover", "论文标题", title, "", [], [], None, catalog))
    if paper.get("abstract"):
        pages.append(_mk("background", "研究背景与问题", "", paper["abstract"], [], [], "论文摘要", catalog))
    for sec in paper.get("sections", [])[:8]:
        role = detect_role(sec.get("heading", ""), [sec.get("text", "")])
        pages.append(_mk(role, sec.get("heading", "内容"), "", sec.get("text", ""), [], [], f"论文章节: {sec.get('heading','')}", catalog))
    if paper.get("references"):
        pages.append(_mk("acknowledgement", "参考文献", "", "", [], [], "", catalog))
    return pages


def _mk(role, title, body, text, images, tables, notes, catalog):
    layout, reason = choose_layout(role, catalog)
    body_list = [text] if text else ([body] if body else [])
    return {
        "role": role,
        "source": notes or "论文",
        "source_index": None,
        "title": title,
        "body": body_list,
        "images": images,
        "tables": tables,
        "notes": notes,
        "layout_index": layout["index"] if layout else None,
        "layout_name": layout["name"] if layout else None,
        "master_index": layout["master_index"] if layout else None,
        "match_reason": reason,
        "complex_objects": {},
        "migrate_from_deck": False,
        "deck_path": None,
        "stencil": None,
    }


def set_run_font(run, latin, ea, size=None, bold=None, color=None, cs=None):
    f = run.font
    f.name = latin
    rPr = run._r.get_or_add_rPr()
    for tag, face in (("a:ea", ea), ("a:cs", cs)):
        if not face:
            continue
        el = rPr.find(qn(tag))
        if el is None:
            el = rPr.makeelement(qn(tag), {})
            latin_el = rPr.find(qn("a:latin"))
            if latin_el is not None:
                latin_el.addnext(el)
            else:
                rPr.append(el)
        el.set("typeface", face)
    if size is not None:
        f.size = Pt(size)
    if bold is not None:
        f.bold = bold
    if color is not None:
        f.color.rgb = RGBColor.from_string(color.lstrip("#"))


def _fill_text_frame(tf, text, latin, ea, base_size, min_size, max_lines_note, bold=False, cs=None):
    """Fill a text frame, shrinking font when estimated to overflow. Returns note."""
    tf.clear()
    tf.text = text
    size = base_size
    note = ""
    # conservative chars-per-line for a ~9in frame at the current size (CJK units)
    cpl = max(6, int(648 / base_size))
    lines = utils.estimate_lines(text, cpl)
    if lines > max_lines_note:
        size = max(min_size, base_size - 2 * (lines - max_lines_note))
        note = f"文本约 {lines} 行，字号 {base_size}pt → {size}pt"
    for p in tf.paragraphs:
        for run in p.runs:
            set_run_font(run, latin, ea, size=size, bold=bold, cs=cs)
    return note


def _capacity_lines(height_emu, size_pt):
    """Conservative max lines fitting in a text frame of given height at size_pt."""
    line_h = size_pt * 1.35 * utils.EMU_PER_PT
    return max(2, int(height_emu / line_h))


def _split_overflow(body_items, width_emu, height_emu, min_size):
    """Move trailing bullets to notes until the rest fits at floor size."""
    cpl = max(6, int(width_emu / (min_size * utils.EMU_PER_PT)))
    fits, moved = list(body_items), []
    joined = "\n".join(fits)
    while len(fits) > 1 and utils.estimate_lines(joined, cpl) > _capacity_lines(height_emu, min_size):
        moved.insert(0, fits.pop())
        joined = "\n".join(fits)
    return fits, moved


def _restore_footer_placeholders(slide, layout, master):
    """Clone date/footer/slide-number placeholders back onto a slide.

    python-pptx's ``slides.add_slide(layout)`` drops dt/ftr/sldNum placeholders,
    so template footers and native page numbers would otherwise be lost. We
    re-clone them from the layout (correct position + idx) and, for date/footer,
    take the text from the master so the template's real footer wins over any
    stale cached text in the layout. The slide-number field is kept intact.
    """
    wanted = (PP_PLACEHOLDER_TYPE.DATE, PP_PLACEHOLDER_TYPE.FOOTER,
              PP_PLACEHOLDER_TYPE.SLIDE_NUMBER)
    master_tx = {}
    for ph in master.placeholders:
        t = ph.placeholder_format.type
        if t in wanted:
            try:
                master_tx[t] = ph._element.find(qn("p:txBody"))
            except Exception:
                master_tx[t] = None
    spTree = slide._element.spTree
    # 取 max 时必须计入 spTree 根 nvGrpSpPr/cNvPr (id=1) 与**全部**后代 cNvPr：
    # 手工排版版式的 dt/ftr/sldNum id 可能是 1/2/3，直接深拷贝会与根 cNvPr(id=1)
    # 冲突 → LibreOffice 拒载；因此统一从 max(所有现有 id)+1 开始分配。
    used = set()
    for cNvPr in spTree.iter(qn("p:cNvPr")):
        try:
            used.add(int(cNvPr.get("id")))
        except (TypeError, ValueError):
            pass
    next_id = (max(used) + 1) if used else 2
    for ph in layout.placeholders:
        t = ph.placeholder_format.type
        if t not in wanted:
            continue
        new_sp = copy.deepcopy(ph._element)
        cNvPr = new_sp.find(qn("p:nvSpPr") + "/" + qn("p:cNvPr"))
        if cNvPr is not None:
            cNvPr.set("id", str(next_id))
            cNvPr.set("name", f"{cNvPr.get('name') or 'Placeholder'} {next_id}")
            next_id += 1
        # date/footer: use the master's text (the layout copy may carry a stale
        # cached value); slide number keeps its native a:fld field from the layout.
        if t in (PP_PLACEHOLDER_TYPE.DATE, PP_PLACEHOLDER_TYPE.FOOTER):
            src = master_tx.get(t)
            dst = new_sp.find(qn("p:txBody"))
            if src is not None and dst is not None:
                dst.getparent().replace(dst, copy.deepcopy(src))
        spTree.append(new_sp)


def _content_rect(layout_ph, slide_w, slide_h):
    """Return (x, y, w, h) EMU for a content area: placeholder rect or safe fallback."""
    if layout_ph is not None:
        return layout_ph["x"], layout_ph["y"], layout_ph["w"], layout_ph["h"]
    margin = utils.in_to_emu(0.6)
    return margin, utils.in_to_emu(1.4), slide_w - 2 * margin, slide_h - utils.in_to_emu(1.4) - margin


def _drop_template_slides(prs, strip_only_hand=True):
    """Remove the template's own demo/sample slides AND unregister their slide/notes
    parts from the package. Merely deleting sldIdLst entries leaves orphan parts whose
    partnames (slide1.xml, notesSlide2.xml ...) collide with the parts python-pptx
    allocates for our new slides (it numbers from len(sldIdLst)+1), producing zip
    members with duplicate names that LibreOffice refuses to load.

    保守化（76.33→69 教训）：strip_only_hand=True 时只剥离"纯设计示例页"——即其所属
    版式没有任何内容占位符(TITLE/CTRTITLE/BODY/OBJECT/SUBTITLE/TABLE/CHART/PICTURE/
    MEDIA_CLIP)的幻灯片；绑定内容版式的模板自带页一律保留(可能是交付内容)。
    Returns (removed, kept)."""
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    CONTENT_PH = frozenset({
        PP_PLACEHOLDER_TYPE.TITLE, PP_PLACEHOLDER_TYPE.CENTER_TITLE,
        PP_PLACEHOLDER_TYPE.BODY, PP_PLACEHOLDER_TYPE.OBJECT,
        PP_PLACEHOLDER_TYPE.SUBTITLE, PP_PLACEHOLDER_TYPE.TABLE,
        PP_PLACEHOLDER_TYPE.CHART, PP_PLACEHOLDER_TYPE.PICTURE,
        PP_PLACEHOLDER_TYPE.MEDIA_CLIP,
    })
    removed = kept = 0
    try:
        sldlst = prs.slides._sldIdLst
        pkg = prs.part.package
        parts_registry = getattr(pkg, "_parts", None) or {}
    except Exception:
        return removed, kept
    slides = list(prs.slides)
    sld_ids = list(sldlst)
    for slide, sld_id in zip(reversed(slides), reversed(sld_ids)):
        is_hand = False
        try:
            layout = slide.slide_layout
            ph_types = {ph.placeholder_format.type for ph in layout.placeholders}
            is_hand = not bool(ph_types & CONTENT_PH)
        except Exception:
            is_hand = False  # 无法判定 → 保守：不剥离
        if strip_only_hand and not is_hand:
            kept += 1
            continue
        try:
            r_id = sld_id.get(qn("r:id"))
            slide_part = prs.part.rels[r_id].target_part if r_id else None
            if slide_part is not None:
                # unregister notes part first (its name derives from the slide's)
                for rel in list(slide_part.rels.values()):
                    if rel.reltype == RT.NOTES_SLIDE and rel.target_part is not None:
                        try:
                            parts_registry.pop(rel.target_part.partname, None)
                        except Exception:
                            pass
                try:
                    parts_registry.pop(slide_part.partname, None)
                except Exception:
                    pass
            if r_id:
                try:
                    prs.part.drop_rel(r_id)
                except Exception:
                    pass
        except Exception:
            kept += 1
            continue
        try:
            sldlst.remove(sld_id)
        except Exception:
            kept += 1
            continue
        removed += 1
    return removed, kept


def build_deck(template_path, catalog, pages, out_pptx, work_dir=""):
    """Build a deck on the template's real layouts; return (pptx, deviations, degrade_chain)."""
    prs = Presentation(template_path)
    degrade_chain = []
    # 模板自带示例页: 仅剥离"纯设计页"(其版式无内容占位符)；绑定内容版式的模板页保留
    # (可能是交付内容)。R3 保守化, 76.33→69 教训。
    dropped, kept_tpl = _drop_template_slides(prs)
    if dropped:
        degrade_chain.append({
            "stage": "build", "route": "strip_template_demo_slides",
            "detail": ("剥离模板自带设计示例页 %d 页(其版式无内容占位符); "
                       "保留 %d 页绑定内容版式的模板自带页" % (dropped, kept_tpl)),
        })
    page_size = catalog["page_size"]
    slide_w, slide_h = page_size["width_emu"], page_size["height_emu"]
    theme = catalog.get("theme", {}).get("fonts", {})
    major = theme.get("majorFont", {}) or {}
    minor = theme.get("minorFont", {}) or {}
    latin = major.get("latin") or utils.FONT_LATIN
    ea = major.get("ea") or utils.FONT_EA
    cs = major.get("cs") or latin
    body_latin = minor.get("latin") or latin
    body_ea = minor.get("ea") or ea
    body_cs = minor.get("cs") or body_latin
    masters = prs.slide_masters
    deviations = []

    for i, page in enumerate(pages, 1):
        dev = {
            "page": i,
            "role": page["role"],
            "source": page.get("source"),
            "target_layout": page.get("layout_name"),
            "target_layout_index": page.get("layout_index"),
            "placeholder_map": [],
            "font_changes": [],
            "position_adjustments": [],
            "content_changes": [],
            "degradations": [],
            "unresolved": [],
            "review": [],
        }
        layout_obj = None
        if page.get("master_index") is not None and page.get("layout_index") is not None \
           and page["master_index"] < len(masters) \
           and page["layout_index"] < len(masters[page["master_index"]].slide_layouts):
            layout_obj = masters[page["master_index"]].slide_layouts[page["layout_index"]]
        if layout_obj is None:
            layout_obj = masters[0].slide_layouts[0]
            dev["degradations"].append("未找到匹配版式，回退到第一个版式")
        slide = prs.slides.add_slide(layout_obj)
        master_obj = masters[page.get("master_index", 0)] if page.get("master_index") is not None else masters[0]
        _restore_footer_placeholders(slide, layout_obj, master_obj)

        # B2: stencil 分流（手工排版型模板：示例页形状树克隆 + 换文）
        stencil_ok = False
        stencil_spec = page.get("stencil")
        if stencil_spec:
            try:
                rep = STENCIL.build_stencil_page(
                    template_path, page.get("layout_name") or "",
                    int(stencil_spec.get("sample", 0)), slide,
                    page.get("title") or "",
                    [b for b in page.get("body", []) if b],
                    notes_text=page.get("notes") or None)
                if rep.get("error"):
                    dev["degradations"].append(
                        f"stencil 构建失败，回退常规路线: {rep.get('error')}")
                else:
                    stencil_ok = True
                    dev["stencil"] = rep
                    degrade_chain.append({
                        "stage": "build", "route": "stencil", "page": i,
                        "detail": (f"手工排版版式 '{page.get('layout_name')}' + 非内容角色 "
                                   f"'{page['role']}': 克隆模板示例页(第 "
                                   f"{int(stencil_spec.get('sample', 0)) + 1} 页)形状树并置换标题/正文"),
                    })
                    dev["content_changes"].append(
                        f"stencil 路由: 克隆模板示例页(第 {int(stencil_spec.get('sample', 0)) + 1} 页)"
                        f"形状树，按字号排序置换标题/正文")
                    txt = rep.get("text") or {}
                    dev["placeholder_map"].append(
                        f"text → 标题={txt.get('title_shape')} / 正文={txt.get('body_shape')}")
                    if txt.get("shortfall"):
                        dev["degradations"].append("stencil 文本骨架不足一项，正文可能未完整呈现")
                    for w in (rep.get("warnings") or []):
                        dev["review"].append(w)
            except Exception as e:  # noqa: BLE001
                dev["degradations"].append(f"stencil 构建异常，回退常规路线: {e}")
        if stencil_ok:
            if not (page.get("title") or page.get("body")):
                dev["review"].append("本页内容为空，建议人工核对是否遗漏来源内容")
            deviations.append(dev)
            continue

        # title
        if page.get("title"):
            try:
                t = slide.shapes.title
                if t is not None:
                    note = _fill_text_frame(t.text_frame, page["title"], latin, ea, 32, 20, 3, bold=True, cs=cs)
                    dev["placeholder_map"].append(f"title → {t.name}")
                    if note:
                        dev["font_changes"].append(f"标题: {note}")
                else:
                    dev["degradations"].append("版式无标题占位符，标题跳过")
            except Exception as e:
                dev["degradations"].append(f"标题写入失败: {e}")

        # body -> body placeholder (real layout placeholder, not a fresh textbox)
        body_ph = next(
            (p for p in layout_obj.placeholders
             if p.placeholder_format.type in (PP_PLACEHOLDER_TYPE.BODY, PP_PLACEHOLDER_TYPE.OBJECT)),
            None,
        )
        images = [im for im in page.get("images", [])
                  if im.get("path") and os.path.exists(im["path"])]
        tables = [t for t in page.get("tables", []) if t.get("data")]
        body_items = [b for b in page.get("body", []) if b]

        # subtitle placeholder (cover/subtitle), used before the generic body
        subtitle_ph = next(
            (p for p in layout_obj.placeholders
             if p.placeholder_format.type == PP_PLACEHOLDER_TYPE.SUBTITLE),
            None,
        )
        if subtitle_ph is not None and body_items and page["role"] in ("cover", "section"):
            try:
                ph = slide.placeholders[subtitle_ph.placeholder_format.idx]
                _fill_text_frame(ph.text_frame, body_items[0], latin, ea, 20, 16, 3, cs=cs)
                dev["placeholder_map"].append(f"subtitle → idx {subtitle_ph.placeholder_format.idx}")
                body_items = body_items[1:]
            except Exception as e:
                dev["degradations"].append(f"副标题写入失败: {e}")

        has_body = bool(body_items)
        has_media = bool(images or tables)

        # content rect from the real body placeholder geometry when available
        if body_ph is not None:
            cx, cy, cw, ch = body_ph.left, body_ph.top, body_ph.width, body_ph.height
        else:
            cx, cy, cw, ch = _content_rect(None, slide_w, slide_h)
        body_rect = (cx, cy, cw, ch)
        media_rect = (cx, cy, cw, ch)
        if has_body and has_media:
            split = 0.58
            gap = utils.in_to_emu(0.3)
            body_rect = (cx, cy, int(cw * split), ch)
            media_rect = (cx + int(cw * split) + gap, cy, cw - int(cw * split) - gap, ch)

        moved_to_notes = []
        if has_body:
            if body_ph is not None:
                try:
                    ph = slide.placeholders[body_ph.placeholder_format.idx]
                    if has_media:
                        ph.left, ph.top, ph.width, ph.height = body_rect
                        dev["position_adjustments"].append("正文占位符收窄为左 58%，右侧留给图表")
                    body_items, moved_to_notes = _split_overflow(body_items, ph.width, ph.height, 12)
                    joined = "\n".join(body_items)
                    note = _fill_text_frame(ph.text_frame, joined, body_latin, body_ea, 18, 12, 8, cs=body_cs)
                    dev["placeholder_map"].append(f"body → idx {body_ph.placeholder_format.idx}")
                    if note:
                        dev["font_changes"].append(f"正文: {note}")
                    if moved_to_notes:
                        dev["font_changes"].append(f"正文溢出，{len(moved_to_notes)} 条要点移入备注")
                except Exception as e:
                    dev["degradations"].append(f"正文写入失败: {e}")
            else:
                x, y, w, h = body_rect
                tb = slide.shapes.add_textbox(x, y, w, h)
                body_items, moved_to_notes = _split_overflow(body_items, w, h, 12)
                joined = "\n".join(body_items)
                _fill_text_frame(tb.text_frame, joined, body_latin, body_ea, 18, 12, 8, cs=body_cs)
                dev["degradations"].append("版式无正文占位符，改为文本框（模板继承仅限母版/版式背景）")
                dev["placeholder_map"].append("body → 新增文本框")
                if moved_to_notes:
                    dev["font_changes"].append(f"正文溢出，{len(moved_to_notes)} 条要点移入备注")

        # B1: object 级迁移（原生图表/组合/连接线/OLE/≥3 图页：克隆形状树+部件，不搬散了）
        # R3: skip_pictures=True —— 图片改由下方受控网格摆图，克隆只接管原生图表/
        # 组合/连接线/OLE 等不可重建对象，避免源坐标系整体搬入造成重叠错位。
        migrate_ok = False
        rep = {}
        if page.get("migrate_from_deck") and page.get("deck_path") and page.get("source_index"):
            try:
                rep = MIGRATE.clone_objects_into_target(
                    str(page["deck_path"]), int(page["source_index"]) - 1, slide,
                    skip_placeholder=True, scale_to_target=True, skip_pictures=True)
                migrate_ok = bool(rep.get("cloned"))
                dev["object_migration"] = rep
                kinds = {}
                for c in rep.get("cloned", []):
                    kinds[str(c.get("kind"))] = kinds.get(str(c.get("kind")), 0) + 1
                if migrate_ok:
                    degrade_chain.append({
                        "stage": "build", "route": "object_migration", "page": i,
                        "detail": (f"页含原生对象({sorted(kinds)}): 对象级克隆 "
                                   f"{len(rep.get('cloned', []))} 个; 图片由受控网格重排"
                                   f"{' (%d 张)' % rep.get('pic_skipped', 0) if rep.get('pic_skipped') else ''}"),
                    })
                dev["content_changes"].append(
                    f"object 级迁移: 克隆 {len(rep.get('cloned', []))} 个对象({kinds})，"
                    f"跳过 {len(rep.get('skipped', []))} 个")
                scale = rep.get("scale") or {}
                if scale.get("wrapped_in_group"):
                    dev["position_adjustments"].append(
                        f"整页等比缩放 {scale.get('scale_factor')}×（源 "
                        f"{scale.get('src_size')} → 目标 {scale.get('dst_size')}）")
                for w in (rep.get("warnings") or []):
                    dev["review"].append(w)
                for sk in rep.get("skipped", []):
                    reason = str(sk.get("reason") or "")
                    if "smartart" in reason:
                        dev["unresolved"].append(f"SmartArt 未迁移(如实披露): {sk.get('name')}")
                    elif reason != "placeholder":
                        dev["degradations"].append(f"对象未迁移 ({reason}): {sk.get('name')}")
            except Exception as e:  # noqa: BLE001
                dev["degradations"].append(f"object 级迁移失败，回退常规搬图: {e}")

        # images -> media region (single fit; multiple side-by-side grid)
        # R3: 即使迁移成功，被 skip 的图片仍按受控网格摆放，保证所有图可见。
        if images and (not migrate_ok or not (rep.get("pic_cloned") or 0)):
            mx, my, mw, mh = media_rect
            n = len(images)
            cell_w = mw // n
            for k, img in enumerate(images):
                try:
                    from PIL import Image
                    with Image.open(img["path"]) as im:
                        pw, ph = im.size
                    nw, nh = utils.fit_in_container(pw, ph, cell_w, mh)
                    x = mx + k * cell_w + (cell_w - int(nw)) // 2
                    y = my + (mh - int(nh)) // 2
                    slide.shapes.add_picture(img["path"], x, y, int(nw), int(nh))
                    dev["placeholder_map"].append(
                        f"image {os.path.basename(img['path'])} → 等比缩放（区域 {k+1}/{n}）"
                    )
                except Exception as e:
                    dev["degradations"].append(f"图片插入失败 {img.get('path')}: {e}")

        # tables -> media region (or content region when no body)
        for t in tables:
            if migrate_ok:
                continue  # 表格已被 object 级迁移克隆，不必重建
            data = t["data"]
            x, y, w, h = media_rect
            try:
                rows, cols = len(data), len(data[0])
                gfx = slide.shapes.add_table(rows, cols, x, y, w, h)
                for r, row in enumerate(data):
                    for c, val in enumerate(row):
                        gfx.table.cell(r, c).text = str(val)
                dev["placeholder_map"].append(f"table {rows}x{cols} → 原生表格")
            except Exception as e:
                dev["degradations"].append(f"表格插入失败: {e}")

        # notes (original speaker notes + any overflowed bullets moved here)
        notes_text = page.get("notes", "")
        if moved_to_notes:
            extra = "\n".join(f"- {m}" for m in moved_to_notes)
            notes_text = f"{notes_text}\n\n[溢出移入]\n{extra}".strip() if notes_text else f"[溢出移入]\n{extra}"
        if notes_text:
            try:
                slide.notes_slide.notes_text_frame.text = notes_text
                if moved_to_notes:
                    dev["placeholder_map"].append("notes → 原生备注（含溢出移入要点）")
            except Exception:
                dev["degradations"].append("备注写入失败（可能是版式或包限制）")

        if not page.get("title") and not page.get("body"):
            dev["review"].append("本页内容为空，建议人工核对是否遗漏来源内容")
        deviations.append(dev)

    os.makedirs(os.path.dirname(os.path.abspath(out_pptx)), exist_ok=True)
    prs.save(out_pptx)
    try:
        utils.canonicalize_pptx(out_pptx)
    except Exception as e:
        # canonicalization is best-effort; the saved deck is still valid
        pass
    return out_pptx, deviations, degrade_chain
