"""Page planning, layout matching, and slide building with genuine inheritance."""
import os
from pptx import Presentation
from pptx.enum.shapes import PP_PLACEHOLDER_TYPE
from pptx.util import Emu, Pt
from pptx.dml.color import RGBColor
from pptx.oxml.ns import qn

from . import template as T
from . import utils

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
            if idx == 1:
                role = "cover"
            elif idx == n:
                text = (s.get("title") or "") + " " + " ".join(s.get("body") or [])
                if any(k in text.lower() for k in ("acknowledg", "致谢", "谢谢", "thank", "结束")):
                    role = "acknowledgement"
                elif role not in ("conclusion", "discussion", "acknowledgement"):
                    role = "conclusion"
            layout, reason = choose_layout(role, catalog)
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
    }


def set_run_font(run, latin, ea, size=None, bold=None, color=None):
    f = run.font
    f.name = latin
    rPr = run._r.get_or_add_rPr()
    ea_el = rPr.find(qn("a:ea"))
    if ea_el is None:
        ea_el = rPr.makeelement(qn("a:ea"), {})
        latin_el = rPr.find(qn("a:latin"))
        if latin_el is not None:
            latin_el.addnext(ea_el)
        else:
            rPr.append(ea_el)
    ea_el.set("typeface", ea)
    if size is not None:
        f.size = Pt(size)
    if bold is not None:
        f.bold = bold
    if color is not None:
        f.color.rgb = RGBColor.from_string(color.lstrip("#"))


def _fill_text_frame(tf, text, latin, ea, base_size, min_size, max_lines_note, bold=False):
    """Fill a text frame, shrinking font when estimated to overflow. Returns note."""
    tf.clear()
    tf.text = text
    size = base_size
    note = ""
    lines = utils.estimate_lines(text, 48)
    if lines > max_lines_note:
        size = max(min_size, base_size - 2 * (lines - max_lines_note))
        note = f"文本约 {lines} 行，字号 {base_size}pt → {size}pt"
    for p in tf.paragraphs:
        for run in p.runs:
            set_run_font(run, latin, ea, size=size, bold=bold)
    return note


def _content_rect(layout_ph, slide_w, slide_h):
    """Return (x, y, w, h) EMU for a content area: placeholder rect or safe fallback."""
    if layout_ph is not None:
        return layout_ph["x"], layout_ph["y"], layout_ph["w"], layout_ph["h"]
    margin = utils.in_to_emu(0.6)
    return margin, utils.in_to_emu(1.4), slide_w - 2 * margin, slide_h - utils.in_to_emu(1.4) - margin


def build_deck(template_path, catalog, pages, out_pptx, work_dir=""):
    """Build a deck on the template's real layouts; return (pptx, deviations)."""
    prs = Presentation(template_path)
    page_size = catalog["page_size"]
    slide_w, slide_h = page_size["width_emu"], page_size["height_emu"]
    theme = catalog.get("theme", {}).get("fonts", {})
    latin = (theme.get("majorFont", {}) or {}).get("latin") or utils.FONT_LATIN
    ea = (theme.get("majorFont", {}) or {}).get("ea") or utils.FONT_EA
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

        # title
        if page.get("title"):
            try:
                t = slide.shapes.title
                if t is not None:
                    note = _fill_text_frame(t.text_frame, page["title"], latin, ea, 32, 20, 3, bold=True)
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
                _fill_text_frame(ph.text_frame, body_items[0], latin, ea, 20, 16, 3)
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

        if has_body:
            if body_ph is not None:
                try:
                    ph = slide.placeholders[body_ph.placeholder_format.idx]
                    if has_media:
                        ph.left, ph.top, ph.width, ph.height = body_rect
                        dev["position_adjustments"].append("正文占位符收窄为左 58%，右侧留给图表")
                    joined = "\n".join(body_items)
                    note = _fill_text_frame(ph.text_frame, joined, latin, ea, 18, 12, 8)
                    dev["placeholder_map"].append(f"body → idx {body_ph.placeholder_format.idx}")
                    if note:
                        dev["font_changes"].append(f"正文: {note}")
                except Exception as e:
                    dev["degradations"].append(f"正文写入失败: {e}")
            else:
                x, y, w, h = body_rect
                tb = slide.shapes.add_textbox(x, y, w, h)
                joined = "\n".join(body_items)
                _fill_text_frame(tb.text_frame, joined, latin, ea, 18, 12, 8)
                dev["degradations"].append("版式无正文占位符，改为文本框（模板继承仅限母版/版式背景）")
                dev["placeholder_map"].append("body → 新增文本框")

        # images -> media region (single fit; multiple side-by-side grid)
        if images:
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

        # notes
        if page.get("notes"):
            try:
                slide.notes_slide.notes_text_frame.text = page["notes"]
            except Exception:
                dev["degradations"].append("备注写入失败（可能是版式或包限制）")

        if not page.get("title") and not page.get("body"):
            dev["review"].append("本页内容为空，建议人工核对是否遗漏来源内容")
        deviations.append(dev)

    os.makedirs(os.path.dirname(os.path.abspath(out_pptx)), exist_ok=True)
    prs.save(out_pptx)
    return out_pptx, deviations
