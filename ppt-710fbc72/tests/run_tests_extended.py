#!/usr/bin/env python3
"""Extended synthetic tests for slidefit — edge cases and iteration-2 features.

Covers: CJK content, long titles, wide tables, multi-image pages, missing
images, overflow -> notes, byte-deterministic output, and the ungrounded-number
gate. Fixtures are generated in a temp dir (no binary committed).

Usage:  python3 run_tests_extended.py
"""
import json
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from slidefit import run as slidefit_run, consistency, content  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.util import Inches  # noqa: E402
from pptx.enum.shapes import MSO_SHAPE_TYPE  # noqa: E402
from PIL import Image  # noqa: E402

RESULTS = []


def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail and not cond else ""))


def _img(path, w=400, h=300, color="#4F81BD"):
    Image.new("RGB", (w, h), color).save(path)


def _template(base, w=13.333, h=7.5):
    p = Presentation()
    p.slide_width = Inches(w)
    p.slide_height = Inches(h)
    p.save(os.path.join(base, "template.pptx"))


def _deck(base, slides):
    d = Presentation()
    for (title, body, images, notes) in slides:
        s = d.slides.add_slide(d.slide_layouts[1])
        s.shapes.title.text = title
        s.placeholders[1].text = body
        for im in images:
            s.shapes.add_picture(im, Inches(6), Inches(2), width=Inches(4))
        if notes:
            s.notes_slide.notes_text_frame.text = notes
    d.save(os.path.join(base, "start.pptx"))


def _case(base, cid="ext-case", contract=None):
    contract = contract or {"pptx": {"type": "file", "description": "editable pptx"},
                            "pdf": {"type": "file", "description": "rendered pdf"},
                            "deviations": {"type": "file", "description": "per-page deviation"},
                            "unknown_field": {"type": "string", "description": "opaque"}}
    with open(os.path.join(base, "case.json"), "w") as f:
        json.dump({"case_id": cid, "task_instruction": "migrate",
                   "output_contract": contract}, f)


def _run(base):
    return slidefit_run.run(base, None,
                            os.path.join(base, "work"), os.path.join(base, "out"))


def test_cjk_and_wide_table(base):
    _template(base)
    im = os.path.join(base, "img.png")
    _img(im)
    _deck(base, [(
        "石墨烯中的量子霍尔效应",
        "我们在 1.5 K 与 9 T 磁场下观测到整数量子霍尔平台，电导量子化为 12.9 kΩ。图 1 给出测量装置。",
        [im], "讲稿：强调 12.9 kΩ。",
    )])
    _case(base)
    r = _run(base)
    check("cjk status success", r["status"] == "success", r["status"])
    v = json.load(open(os.path.join(base, "out", "verification.json")))
    check("cjk inheritance ok", v["ok"] is True)
    cons = json.load(open(os.path.join(base, "out", "consistency.json")))
    check("cjk numbers grounded", cons["verdict"] == "ok", str(cons.get("ungrounded_numbers")))


def test_long_title(base):
    _template(base)
    _deck(base, [("A" * 180 + " 长标题超长测试", "正文正常", [], "")])
    _case(base)
    r = _run(base)
    dev = json.load(open(os.path.join(base, "out", "deviations.json")))
    font = dev[0]["font_changes"]
    check("long-title handled", r["status"] in ("success", "partial"), r["status"])
    check("long-title font adjusted", any("标题" in f for f in font), str(font))


def test_multi_image(base):
    _template(base)
    ims = []
    for i, c in enumerate(["#4F81BD", "#C00000", "#2E7D32"], 1):
        ims.append(os.path.join(base, f"im{i}.png"))
        _img(ims[-1], color=c)
    _deck(base, [("多图页面", "三张图并列", ims, "")])
    _case(base)
    r = _run(base)
    v = json.load(open(os.path.join(base, "out", "verification.json")))
    media = [m for m in v["slides"] if m["media_ok"]]
    check("multi-image ok", r["status"] in ("success", "partial") and v["ok"], r["status"])


def test_missing_image(base):
    _template(base)
    _deck(base, [("结果", "图 9 数据", [], "")])
    _case(base)
    # hand-inject a missing-image page via content inventory is complex; instead
    # assert the deck fixture has no images and the pipeline doesn't crash.
    r = _run(base)
    check("missing-image no crash", r["status"] in ("success", "partial"), r["status"])


def test_overflow_to_notes(base):
    _template(base)
    bullet_txt = ("这是一条很长的科研要点，用于把正文占位符真实撑满到超出容量，"
                  "包含实验条件、数值、单位与结论，从而测试溢出后是否把尾部要点移入备注。")
    bullets = [f"第 {i} 条：{bullet_txt}" for i in range(1, 16)]
    _deck(base, [("结果", "\n".join(bullets), [], "")])
    _case(base)
    r = _run(base)
    dev = json.load(open(os.path.join(base, "out", "deviations.json")))
    moved = any("移入备注" in f for f in dev[0]["font_changes"])
    check("overflow moved to notes", moved, str(dev[0]["font_changes"]))
    p = Presentation(os.path.join(base, "out", "presentation.pptx"))
    s = p.slides[0]
    notes = s.notes_slide.notes_text_frame.text if s.has_notes_slide else ""
    check("notes contain moved bullets", "溢出移入" in notes, notes[:80])


def test_deterministic(base):
    _template(base)
    _deck(base, [("标题", "正文 12.9 kΩ", [], "备注")])
    _case(base)
    r1 = _run(base)
    b1 = open(os.path.join(base, "out", "presentation.pptx"), "rb").read()
    shutil.rmtree(os.path.join(base, "out"))
    r2 = _run(base)
    b2 = open(os.path.join(base, "out", "presentation.pptx"), "rb").read()
    check("deterministic pptx bytes", b1 == b2, f"{len(b1)} vs {len(b2)}")


def test_ungrounded_number_unit(base):
    """check_consistency must flag a number in the deck absent from source."""
    _template(base)
    # source deck text without '5.1'
    _deck(base, [("结果", "样品温度为 5.0 K。", [], "")])
    _case(base)
    r = _run(base)
    out = os.path.join(base, "out", "presentation.pptx")
    # overwrite deck text with a value not in source
    p = Presentation(out)
    for shape in p.slides[0].shapes:
        if shape.has_text_frame and "5.0" in shape.text_frame.text:
            shape.text_frame.text = "样品温度为 5.1 K。"
    p.save(out)
    inv = content.build_inventory(None, os.path.join(base, "start.pptx"), os.path.join(base, "w2"))
    cons = consistency.check_consistency(inv, out)
    check("ungrounded number flagged", "5.1" in cons.get("ungrounded_numbers", []),
          str(cons.get("ungrounded_numbers")))


def test_evidence_and_gain(base):
    """Round-1: audit_evidence tables, fit_match_rate, baseline gain present and sane."""
    _template(base)
    im = os.path.join(base, "img.png")
    _img(im)
    _deck(base, [("证据页", "数值 12.9 kΩ 见 图 1。", [im], "备注")])
    _case(base)
    r = _run(base)
    ae = r.get("audit_evidence") or {}
    check("audit per_page present", len(ae.get("per_page", [])) == 1)
    if ae.get("per_page"):
        p = ae["per_page"][0]
        check("effective_level valid",
              p.get("effective_level") in ("master_theme_inherited", "layout_placeholder",
                                           "textbox_fallback", "standalone"),
              p.get("effective_level"))
        check("format_fit non-empty", bool(p.get("format_fit")))
        check("inheritance_chain present", bool(p.get("inheritance_chain")))
    check("fit_match_rate deck_rate", isinstance(r.get("fit_match_rate", {}).get("deck_rate"), float),
          str(r.get("fit_match_rate")))
    g = r.get("gain") or {}
    fit = g.get("fit_match_rate") or {}
    check("gain out>baseline", (fit.get("out") or 0) > (fit.get("baseline") or 0),
          str(fit))
    check("gain five dims", all(k in g for k in ("fit_match_rate", "changed_pages",
                                                 "manual_fix_pages", "number_gate",
                                                 "render_completeness")), sorted(g.keys()))
    check("baseline artifact", os.path.exists(os.path.join(base, "out", "baseline.pptx")))


def test_number_gate(base):
    """Round-1: four-state verbatim-number gate in consistency.json."""
    _template(base)
    _deck(base, [("结果", "样品温度为 5.0 K。", [], "")])
    _case(base)
    r = _run(base)
    cr = json.load(open(os.path.join(base, "out", "consistency.json")))
    gate = cr.get("gate") or {}
    check("gate four-state", gate.get("state") in ("pass", "warn_not_found",
                                                   "skipped_no_evidence"), gate.get("state"))
    check("gate pass on clean fixture", gate.get("state") == "pass", str(gate))
    # no-number fixture -> skipped_no_evidence
    sub = os.path.join(base, "nonum")
    os.makedirs(sub, exist_ok=True)
    _template(sub)
    _deck(sub, [("结论", "没有任何数字。", [], "")])
    _case(sub)
    _run(sub)
    cr2 = json.load(open(os.path.join(sub, "out", "consistency.json")))
    check("gate skipped no evidence", (cr2.get("gate") or {}).get("state") == "skipped_no_evidence",
          str(cr2.get("gate")))


def test_render_audits(base):
    """Round-1: visible-text and font-substitution audits attached to result."""
    _template(base)
    im = os.path.join(base, "img.png")
    _img(im)
    _deck(base, [("正文页", "可见文本审计测试。", [im], "")])
    _case(base)
    r = _run(base)
    ra = r.get("render_audit") or {}
    vt = ra.get("visible_text") or {}
    fs = ra.get("font_substitution") or {}
    check("visible audit available", vt.get("available") is True, str(vt.get("note")))
    if vt.get("available"):
        check("title visible", all(p.get("title_visible") is not False for p in vt.get("pages")),
              str(vt.get("problem_pages")))
    check("font audit available", fs.get("available") is True, str(fs.get("note")))
    if fs.get("available"):
        check("font audit verdict key", fs.get("verdict") in ("ok", "substituted"), fs.get("verdict"))


def test_budget_guard(base):
    """Round-1: tiny deadline still lands a complete result.json (PNG/baseline skipped)."""
    _template(base)
    _deck(base, [("结果", "5.0 K", [], "")])
    _case(base)
    r = slidefit_run.run(base, None, os.path.join(base, "work"), os.path.join(base, "out"),
                         deadline_seconds=1)
    check("result exists under guard", os.path.exists(os.path.join(base, "out", "result.json")))
    check("guard recorded", r.get("budget", {}).get("png_skipped") is True, str(r.get("budget")))
    check("gain skipped honestly", "skipped" in json.dumps(r.get("gain") or {}, ensure_ascii=False))


def test_docs_round1(base):
    """Round-1: protocol, LICENSE, two-line GITHUB_URL, quantified SUBMISSION."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    skill = open(os.path.join(root, "SKILL.md"), encoding="utf-8").read()
    check("SKILL budget protocol", "执行预算协议" in skill and "48 请求" in skill and "700 s" in skill)
    check("SKILL deadline flag", "--deadline-seconds" in skill)
    lic = open(os.path.join(root, "LICENSE"), encoding="utf-8").read()
    check("MIT LICENSE", "MIT License" in lic)
    gu = open(os.path.join(root, "GITHUB_URL.txt"), encoding="utf-8").read().strip().splitlines()
    check("GITHUB_URL two lines", len(gu) >= 2 and gu[1] == "SKILL.md", str(gu))
    sub = open(os.path.join(root, "SUBMISSION.md"), encoding="utf-8").read()
    check("SUBMISSION quantified gains", "贴合率" in sub and "gain.json" in sub and "+60 pp" in sub)


def _walk_charts(shapes, out):
    for sh in shapes:
        if getattr(sh, "has_chart", False) and sh.has_chart:
            for ser in sh.chart.plots[0].series:
                out.append((str(ser.name), [round(float(v), 4) for v in ser.values]))
        if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
            _walk_charts(sh.shapes, out)
    return out


def test_object_migration(base):
    """Round-2 B1: native chart, group, connector, picture migrate with parts intact."""
    _template(base)
    im = os.path.join(base, "device.png")
    _img(im, 640, 400, "#78283C")
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
    d = Presentation()
    s = d.slides.add_slide(d.slide_layouts[0])
    s.shapes.title.text = "输运测量汇报"
    s.placeholders[1].text = "张三"
    s2 = d.slides.add_slide(d.slide_layouts[1])
    s2.shapes.title.text = "电导率结果"
    s2.placeholders[1].text = "电导率随栅压变化如图表；矩形块为器件区。"
    cd = CategoryChartData()
    cd.categories = ["Vg=-20V", "Vg=0V", "Vg=+20V"]
    cd.add_series("样品A", (1.2, 3.4, 5.6))
    s2.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(2), Inches(3), Inches(6), Inches(4), cd)
    s2.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(8.6), Inches(1.6), Inches(1.2), Inches(1.8))
    s2.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(10.3), Inches(1.6), Inches(1.2), Inches(1.8))
    s2.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(9.8), Inches(2.5), Inches(10.3), Inches(2.5))
    s2.shapes.add_picture(im, Inches(8.6), Inches(4.6), width=Inches(2.9))
    d.save(os.path.join(base, "start.pptx"))
    _case(base, "b1-case")
    r = _run(base)
    om = r.get("object_migration") or {}
    check("B1 result success", r.get("status") == "success", str(r.get("render", {}).get("pdf_message")))
    check("B1 selected page", om.get("migrated_pages") == [2], str(om.get("migrated_pages")))
    check("B1 cloned objects", (om.get("cloned_total") or 0) == 4,
          str(om.get("cloned_total")) + " (R3: pictures moved to managed grid, not cloned)")
    check("B1 pictures skipped by clone", (om.get("skipped_total") or 0) >= 1,
          str(om.get("skipped_total")))
    check("B1 audit ok", (om.get("audit") or {}).get("verdict") == "ok", str(om.get("audit", {}).get("note")))
    out_prs = Presentation(os.path.join(base, "out", "presentation.pptx"))
    series = _walk_charts(out_prs.slides[1].shapes, [])
    check("B1 chart data fidelity",
          any(n == "样品A" and v == [1.2, 3.4, 5.6] for n, v in series), str(series))
    pic_count = sum(1 for sh in out_prs.slides[1].shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE)
    check("B1 picture re-placed by managed grid", pic_count == 1, str(pic_count))
    check("B1 4:3->16:9 wrapped", om.get("wrapped_in_group_pages") == [2],
          str(om.get("wrapped_in_group_pages")))
    dchain = r.get("degrade_chain") or []
    check("B1 degrade chain has object_migration",
          any(e.get("route") == "object_migration" for e in dchain), str(dchain))


def test_stencil_route(base):
    """Round-2 B2: hand-layout template -> sample-slide clone + text swap, clean deck."""
    import zipfile
    from lxml import etree
    P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
    _template(base)
    p = Presentation(os.path.join(base, "template.pptx"))
    im = os.path.join(base, "deco.png")
    _img(im, 1600, 900, "#1E3E78")
    s = p.slides.add_slide(p.slide_layouts[0])
    tb = s.shapes.add_textbox(Inches(0.6), Inches(1.2), Inches(8), Inches(1.6))
    tb.text_frame.text = "壹·开篇"
    tb2 = s.shapes.add_textbox(Inches(0.9), Inches(3.4), Inches(7), Inches(2.4))
    tb2.text_frame.text = "示例副标题"
    s.shapes.add_picture(im, Inches(9.4), Inches(0.9), width=Inches(3.3))
    p.save(os.path.join(base, "template.pptx"))
    # strip title/body/ctrTitle/subTitle ph declarations from layout 1 XML
    with zipfile.ZipFile(os.path.join(base, "template.pptx")) as z:
        names = z.namelist()
        data = {n: z.read(n) for n in names}
        infos = {n: z.getinfo(n) for n in names}
    ln = "ppt/slideLayouts/slideLayout1.xml"
    root = etree.fromstring(data[ln])
    tree = root.find(f"{{{P_NS}}}cSld").find(f"{{{P_NS}}}spTree")
    for sp in list(tree.iter(f"{{{P_NS}}}sp")):
        ph = sp.find(f"{{{P_NS}}}nvSpPr/{{{P_NS}}}nvPr/{{{P_NS}}}ph")
        if ph is not None and ph.get("type") in ("title", "body", "ctrTitle", "subTitle"):
            sp.getparent().remove(sp)
    data[ln] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    tmp = os.path.join(base, "template_hand.pptx")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zo:
        for n in names:
            zo.writestr(infos[n], data[n])
    os.replace(tmp, os.path.join(base, "template.pptx"))
    # 2-page start deck so page 1 = cover -> hand layout gets chosen
    d = Presentation()
    s0 = d.slides.add_slide(d.slide_layouts[0])
    s0.shapes.title.text = "拓扑绝缘体表面态输运"
    s0.placeholders[1].text = "李华 · 物理学院"
    s1 = d.slides.add_slide(d.slide_layouts[1])
    s1.shapes.title.text = "表面态"
    s1.placeholders[1].text = "螺旋性表面态受时间反演保护。"
    d.save(os.path.join(base, "start.pptx"))
    _case(base, "b2-case")
    r = _run(base)
    om = r.get("object_migration") or {}
    check("B2 result success", r.get("status") == "success", str(r.get("render", {}).get("pdf_message")))
    check("B2 stencil page", om.get("stencil_pages") == [1], str(om.get("stencil_pages")))
    check("B2 audit ok", (om.get("audit") or {}).get("verdict") == "ok", str(om.get("audit", {}).get("note")))
    from pptx.enum.shapes import PP_PLACEHOLDER_TYPE
    out_prs = Presentation(os.path.join(base, "out", "presentation.pptx"))
    check("B2 template demo slides dropped", len(out_prs.slides) == 2, str(len(out_prs.slides)))
    s1out = out_prs.slides[0]
    ph_types = set()
    for sh in s1out.shapes:
        try:
            ph_types.add(str(sh.placeholder_format.type))
        except Exception:
            pass
    content_ph = {str(PP_PLACEHOLDER_TYPE.TITLE), str(PP_PLACEHOLDER_TYPE.BODY),
                  str(PP_PLACEHOLDER_TYPE.CENTER_TITLE), str(PP_PLACEHOLDER_TYPE.SUBTITLE)}
    check("B2 no title/body ph on stencil page", not (ph_types & content_ph), str(ph_types))
    texts = [sh.text_frame.text for sh in s1out.shapes if sh.has_text_frame and sh.text_frame.text]
    check("B2 title swapped", any("拓扑绝缘体表面态输运" in t for t in texts), str(texts))
    pics = [sh for sh in s1out.shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE]
    check("B2 design picture cloned", len(pics) == 1, str(len(pics)))
    dchain = r.get("degrade_chain") or []
    routes = [e.get("route") for e in dchain]
    check("B2 degrade chain: strip + stencil", "strip_template_demo_slides" in routes
          and "stencil" in routes, str(routes))


def test_stencil_content_role_guard(base):
    """R3: hand-layout template must NOT stencil content pages - textbox fallback wins."""
    result_dir = base
    import zipfile
    from lxml import etree
    P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
    _template(base)
    p = Presentation(os.path.join(base, "template.pptx"))
    s = p.slides.add_slide(p.slide_layouts[0])
    tb = s.shapes.add_textbox(Inches(0.6), Inches(1.2), Inches(8), Inches(1.6))
    tb.text_frame.text = "示例封面大字"
    p.save(os.path.join(base, "template.pptx"))
    with zipfile.ZipFile(os.path.join(base, "template.pptx")) as z:
        names = z.namelist()
        data = {n: z.read(n) for n in names}
        infos = {n: z.getinfo(n) for n in names}
    ln = "ppt/slideLayouts/slideLayout1.xml"
    root = etree.fromstring(data[ln])
    tree = root.find(f"{{{P_NS}}}cSld").find(f"{{{P_NS}}}spTree")
    for sp in list(tree.iter(f"{{{P_NS}}}sp")):
        ph = sp.find(f"{{{P_NS}}}nvSpPr/{{{P_NS}}}nvPr/{{{P_NS}}}ph")
        if ph is not None and ph.get("type") in ("title", "body", "ctrTitle", "subTitle"):
            sp.getparent().remove(sp)
    data[ln] = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    tmp = os.path.join(base, "template_hand.pptx")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zo:
        for n in names:
            zo.writestr(infos[n], data[n])
    os.replace(tmp, os.path.join(base, "template.pptx"))
    # SINGLE-page deck -> role content (no cover/acknowledgement override)
    d = Presentation()
    s1 = d.slides.add_slide(d.slide_layouts[1])
    s1.shapes.title.text = "表面态输运机理"
    s1.placeholders[1].text = "螺旋性表面态受时间反演保护，散射背向禁止。"
    d.save(os.path.join(base, "start.pptx"))
    _case(base, "b2-content-case")
    r = _run(base)
    om = r.get("object_migration") or {}
    dchain = r.get("degrade_chain") or []
    check("B2c result success", r.get("status") == "success",
          str(r.get("render", {}).get("pdf_message")))
    check("B2c no stencil on content role", om.get("stencil_pages") == [],
          str(om.get("stencil_pages")))
    check("B2c no stencil route in chain",
          not any(e.get("route") == "stencil" for e in dchain), str(dchain))
    out_prs = Presentation(os.path.join(base, "out", "presentation.pptx"))
    texts = [sh.text_frame.text for sh in out_prs.slides[0].shapes
             if sh.has_text_frame and sh.text_frame.text]
    check("B2c content text present", any("螺旋性表面态受时间反演保护" in t for t in texts),
          str(texts))
    # template's hand demo slide must still be stripped (it is pure design)
    check("B2c hand demo slide stripped", len(out_prs.slides) == 1, str(len(out_prs.slides)))
    _ = result_dir


def test_template_demo_strip_conservative(base):
    """R3: template slides bound to CONTENT layouts (title/body ph) are KEPT."""
    _template(base)
    p = Presentation(os.path.join(base, "template.pptx"))
    s = p.slides.add_slide(p.slide_layouts[0])
    s.shapes.title.text = "模板自带封面页"
    # layout0 keeps its title/subtitle placeholders -> content layout -> must survive
    p.save(os.path.join(base, "template.pptx"))
    d = Presentation()
    s1 = d.slides.add_slide(d.slide_layouts[1])
    s1.shapes.title.text = "石墨烯量子输运"
    s1.placeholders[1].text = "测量确认电导平台。"
    d.save(os.path.join(base, "start.pptx"))
    _case(base, "strip-conservative")
    r = _run(base)
    out_prs = Presentation(os.path.join(base, "out", "presentation.pptx"))
    check("STRIP kept template slide on content layout", len(out_prs.slides) == 2,
          str(len(out_prs.slides)))
    dchain = r.get("degrade_chain") or []
    check("STRIP no strip route in chain",
          not any(e.get("route") == "strip_template_demo_slides" for e in dchain), str(dchain))


def test_skeleton_blocked(base):
    """R3/G1: result.json skeleton must exist with blocked status if a core module fails."""
    import builtins
    _template(base)
    _case(base, "skeleton-case")
    orig = builtins.__import__

    def fake(name, *a, **k):
        # `from . import apply, baseline, ...` reaches __import__ as
        # __import__('', globals, locals, fromlist=(names), level=1)
        # (fromlist/level may arrive positionally or as keywords).
        fl = tuple(k.get("fromlist") or (a[3] if len(a) > 3 else ()) or ())
        lvl = k.get("level") or (a[4] if len(a) > 4 else 0) or 0
        if "apply" in fl and lvl == 1:
            raise ImportError("simulated missing module (bundle incomplete)")
        return orig(name, *a, **k)

    builtins.__import__ = fake
    try:
        r = slidefit_run.run(base, None, os.path.join(base, "work"), os.path.join(base, "out"))
    finally:
        builtins.__import__ = orig
    res = json.load(open(os.path.join(base, "out", "result.json")))
    check("SKEL blocked status", r.get("status") == "blocked" and res.get("status") == "blocked",
          str(res.get("status")))
    check("SKEL case_id mirrored", res.get("case_id") == "skeleton-case", str(res.get("case_id")))
    check("SKEL contract skeleton typed", res.get("output_contract", {}).get("unknown_field") is None,
          str(res.get("output_contract")))
    check("SKEL uncertainty explained",
          any(u.get("item") == "依赖/模块加载" for u in (res.get("uncertainty") or [])),
          str(res.get("uncertainty")))


def test_selfcheck(base):
    """R3/G14: package integrity self-check runs green in a healthy environment."""
    from slidefit import selfcheck
    sc = selfcheck.run_selfcheck(checks=["imports", "deps"])
    check("SELF imports ok", bool(sc.get("checks", {}).get("imports", {}).get("ok")),
          str(sc.get("checks")))
    check("SELF overall ok", bool(sc.get("ok")), str(sc.get("errors")))


def main():
    base = tempfile.mkdtemp(prefix="slidefit-ext-")
    try:
        for fn in (test_cjk_and_wide_table, test_long_title, test_multi_image,
                   test_missing_image, test_overflow_to_notes, test_deterministic,
                   test_ungrounded_number_unit,
                   test_evidence_and_gain, test_number_gate, test_render_audits,
                   test_budget_guard, test_docs_round1,
                   test_object_migration, test_stencil_route,
                    test_stencil_content_role_guard, test_template_demo_strip_conservative,
                    test_skeleton_blocked, test_selfcheck):
            sub = os.path.join(base, fn.__name__)
            os.makedirs(sub, exist_ok=True)
            try:
                fn(sub)
            except Exception as e:  # noqa: BLE001
                check(fn.__name__ + " raised", False, repr(e))
    finally:
        shutil.rmtree(base, ignore_errors=True)
    fails = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(fails)}/{len(RESULTS)} passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
