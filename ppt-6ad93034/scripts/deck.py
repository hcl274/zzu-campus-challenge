#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
deck.py — 学术 PPT 生成与编辑 Skill 的确定性执行工具(零第三方依赖)。

由 SKILL.md 驱动; agent 负责读取 /input/case.json、task.md 与材料, 产出
outline.json / plan.json, 再调用本工具完成 OOXML 操作、渲染与 result.json 组装。

子命令:
  deck.py inspect DECK [--json OUT]
  deck.py prepare --case CASE.json --task TASK.md --template TPL.pptx --materials DIR --work W --outputs OUT
  deck.py deliver --case CASE.json --template TPL.pptx --outline OUTLINE.json --work W --outputs OUT [--task TASK]
  deck.py build TEMPLATE OUTLINE.json OUT.pptx --work DIR [--version-file F]
  deck.py edit INPUT.pptx PLAN.json OUT.pptx --work DIR [--version-file F]
  deck.py diff BEFORE AFTER [--json OUT]
  deck.py render DECK OUTDIR [--dpi N] [--json OUT]
  deck.py gain --template TPL.pptx --work W --outputs OUT [--materials DIR] [--max-pages 20]
  deck.py verify DECK [--source SRC] [--outline O] [--baseline B] [--json OUT]
  deck.py finalize CASE.json OUTPUTS.json RESULT.json
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import decklib  # noqa: E402


def _err(msg):
    print(json.dumps({"status": "error", "error": str(msg)}, ensure_ascii=False))
    sys.exit(1)


def _dump(obj, out_path=None):
    s = json.dumps(obj, ensure_ascii=False, indent=2)
    if out_path:
        Path(out_path).write_text(s, encoding="utf-8")
    else:
        print(s)


# ----------------------------------------------------------------------------
def cmd_inspect(a):
    d = decklib.Deck(a.deck)
    layout_names = d.layout_names()
    rep = {
        "status": "ok", "deck": a.deck,
        "slide_count": len(d.slide_order), "slide_w": d.slide_w, "slide_h": d.slide_h,
        "notes_w": d.notes_w, "notes_h": d.notes_h,
        "layouts": layout_names,
        "protected_digest": d.protected_digest(),
        "slides": d.inspect(),
    }
    _dump(rep, a.json)


def _fill_by_type(d, idx, ph_type, text, warnings):
    try:
        return d.fill_placeholder(idx, ph_type, text)
    except Exception as e:
        warnings.append({"page": idx, "placeholder": ph_type, "error": str(e)})
        return None


def _evidence_footer(idx, total, evidence):
    """证据页脚: 页码 + 该页证据 locator(去重, 最多 4 个)。"""
    locs = []
    for e in evidence or []:
        if isinstance(e, dict):
            src = e.get("source") or {}
            loc = str(src.get("locator") or "").strip()
            if loc:
                locs.append(loc)
    locs = list(dict.fromkeys(locs))[:4]
    s = "slide %d/%d" % (idx + 1, total)
    if locs:
        s += "  ·  " + " · ".join(locs)
    return s


def _default_geom(d, idx):
    """默认几何: 标题占位符下沿 +100000 起, 证据页脚上沿为止; 左右留边。"""
    y0 = 1300000
    for sh in d.inspect_slide(idx).get("shapes", []):
        if (sh.get("placeholder") or {}).get("type") in ("title", "ctrTitle"):
            y0 = max(y0, sh.get("y", 0) + sh.get("cy", 0))
    y0 += 100000
    bottom = d.slide_h - 380000
    return {"x": 150000, "y": y0, "cx": d.slide_w - 300000, "cy": max(bottom - y0, 1000000)}


def _fit_body_above_visual(d, idx, geom, bullets, changes, warnings):
    """同页有图/表时, 让正文只占内容区上半部(约 42%), 字号不低于 14pt。

    不改占位符几何(保持模板继承), 只调字号; 仍放不下时记 warning 提示删减要点。
    """
    body = None
    for sh in d.inspect_slide(idx).get("shapes", []):
        if (sh.get("placeholder") or {}).get("type") in ("body", "obj") and (sh.get("text") or "").strip():
            body = sh
            break
    if not body:
        return None
    box = {"x": geom["x"], "y": geom["y"], "cx": geom["cx"], "cy": max(int(geom["cy"] * 0.42), 700000)}
    try:
        cur = 28.0
        for sh in d.inspect_slide(idx).get("shapes", []):
            if str(sh.get("shape_id")) == str(body["shape_id"]):
                cur = float(sh.get("font_pt") or 28.0)
        sug = decklib.suggest_font_pt(box, list(bullets), base_font_pt=cur,
                                      floor_pt=decklib.MIN_READABLE_BODY_PT)
        target = float(sug.get("font_pt") or cur)
        if target < cur:
            rec = d.set_shape_font_size(idx, str(body["shape_id"]), target)
            changes.append({"op": "fit_body_above_visual", "page": idx,
                            "shape_id": body["shape_id"], **rec})
            if target <= decklib.MIN_READABLE_BODY_PT + 0.01:
                warnings.append({"page": idx, "op": "fit_body_above_visual",
                                 "error": "正文已压到 %.0fpt 仍偏紧, 建议删减该页要点" % target})
        return target
    except Exception as e:
        warnings.append({"page": idx, "op": "fit_body_above_visual", "error": str(e)})
        return None


def _do_build(template, outline, out, work, version_file=None, materials_dir=None):
    """build 的公共实现(被 build / deliver 复用), 返回 report dict。"""
    d = decklib.Deck(template)
    # 生成模式: 从模板母版/版式出发, 清空模板自带页面(全新成稿)
    while len(d.slide_order) > 0:
        d.delete_slide(len(d.slide_order) - 1)
    outline = json.loads(Path(outline).read_text(encoding="utf-8"))
    slides = outline.get("slides", [])
    total = len(slides)
    changes = []
    warnings = []
    for si, spec in enumerate(slides):
        pos = spec.get("position")
        idx = d.add_slide(layout_name=spec.get("layout"), layout_index=spec.get("layout_index"),
                          position=pos)
        # 主张即标题: claim 优先, 否则回退 title
        title = spec.get("claim") or spec.get("title")
        if title:
            filled = False
            for ph in ("title", "ctrTitle"):
                try:
                    d.fill_placeholder(idx, ph, title)
                    filled = True
                    break
                except Exception:
                    continue
            if not filled:
                warnings.append({"page": idx, "placeholder": "title/ctrTitle", "error": "无标题占位符"})
        if spec.get("subtitle"):
            _fill_by_type(d, idx, "subTitle", spec["subtitle"], warnings)
        bullets = spec.get("bullets")
        if bullets:
            _fill_by_type(d, idx, "body", "\n".join(bullets), warnings)
        geom = _default_geom(d, idx)
        has_visual = bool(spec.get("image") or spec.get("table") or spec.get("chart")
                          or (isinstance(spec.get("figure"), dict)
                              and spec["figure"].get("mode") == "cite-original"))
        # 图表与 bullets 同页: 正文占内容区上半部, 图/表放下半部, 避免文字压在图上
        if has_visual and bullets:
            _fit_body_above_visual(d, idx, geom, bullets, changes, warnings)
            h = int(geom["cy"])
            geom = {"x": geom["x"], "y": geom["y"] + int(h * 0.45),
                    "cx": geom["cx"], "cy": max(int(h * 0.55) - 120000, 800000)}
        if spec.get("image"):
            try:
                sid = d.add_image(idx, spec["image"], spec.get("x", geom["x"]), spec.get("y", geom["y"]),
                                  spec.get("cx", geom["cx"]), spec.get("cy", geom["cy"]))
                changes.append({"op": "add_image", "page": idx, "shape_id": sid, "image": spec["image"]})
            except Exception as e:
                warnings.append({"page": idx, "op": "add_image", "error": str(e)})
        if spec.get("table"):
            try:
                sid = d.add_table(idx, spec["table"], spec.get("x", geom["x"]), spec.get("y", geom["y"]),
                                  spec.get("cx", geom["cx"]), spec.get("cy", geom["cy"]))
                changes.append({"op": "add_table", "page": idx, "shape_id": sid})
            except Exception as e:
                warnings.append({"page": idx, "op": "add_table", "error": str(e)})
        if spec.get("chart"):
            try:
                ch = spec["chart"]
                sid = d.add_chart(idx, ch["categories"], ch["series"],
                                  spec.get("x", geom["x"]), spec.get("y", geom["y"]),
                                  spec.get("cx", geom["cx"]), spec.get("cy", geom["cy"]),
                                  kind=ch.get("kind", "column"), name=ch.get("name"),
                                  source_note=ch.get("source_note", ""),
                                  number_format=ch.get("number_format", "0.00"))
                changes.append({"op": "add_chart", "page": idx, "shape_id": sid,
                                "categories": ch["categories"],
                                "series": [{"name": s["name"], "values": s["values"]} for s in ch["series"]]})
            except Exception as e:
                warnings.append({"page": idx, "op": "add_chart", "error": str(e)})
        fig = spec.get("figure")
        if isinstance(fig, dict) and fig.get("mode") == "cite-original":
            # 优先嵌入材料里的真实原图(按图号匹配); 找不到才退化为引用面板
            img = fig.get("image") or decklib.find_figure_image(materials_dir, fig.get("ref"))
            try:
                if img and Path(img).is_file():
                    cap_h = 380000
                    img_cy = max(int(fig.get("cy", geom["cy"])) - cap_h, 800000)
                    sid = d.add_image(idx, img, fig.get("x", geom["x"]), fig.get("y", geom["y"]),
                                      fig.get("cx", geom["cx"]), img_cy)
                    cap = "%s · %s" % (fig.get("ref") or "Figure",
                                       fig.get("caption") or "引用原图（不重绘）")
                    d.add_text_box(idx, cap[:70],
                                   fig.get("x", geom["x"]),
                                   int(fig.get("y", geom["y"])) + img_cy,
                                   fig.get("cx", geom["cx"]), cap_h,
                                   name="figure-caption", size_pt=11, align="ctr", anchor="ctr")
                    changes.append({"op": "add_figure_image", "page": idx, "shape_id": sid,
                                    "image": img, "ref": fig.get("ref"), "mode": "cite-original"})
                else:
                    sid = d.add_figure_placeholder(idx, fig.get("ref"), fig.get("source", ""),
                                                   fig.get("caption", ""), fig.get("locator", ""),
                                                   fig.get("x", geom["x"]), fig.get("y", geom["y"]),
                                                   fig.get("cx", geom["cx"]), fig.get("cy", geom["cy"]))
                    changes.append({"op": "figure_citation_panel", "page": idx, "shape_id": sid,
                                    "ref": fig.get("ref"), "mode": "cite-original",
                                    "note": "材料目录无对应原图, 以引用面板代替(不画假图)"})
            except Exception as e:
                warnings.append({"page": idx, "op": "figure_placeholder", "error": str(e)})
        if spec.get("notes"):
            try:
                d.set_notes(idx, spec["notes"])
            except Exception as e:
                warnings.append({"page": idx, "op": "set_notes", "error": str(e)})
        # 证据页脚(每页可见的 Fig.N/§X.Y/p.N 定位)
        ev = spec.get("evidence", [])
        try:
            footer = _evidence_footer(idx, total, ev)
            d.add_text_box(idx, footer, 150000, d.slide_h - 360000,
                           d.slide_w - 300000, 260000, name="evidence-footer", size_pt=9)
        except Exception as e:
            warnings.append({"page": idx, "op": "evidence_footer", "error": str(e)})
        changes.append({"op": "add_slide", "page": idx, "layout": spec.get("layout"),
                        "role": spec.get("role"), "evidence": ev})
    report = d.save(out, verify=True)
    report["status"] = "ok"
    report["mode"] = "build"
    report["warnings"] = warnings
    report["changes"] = changes
    report["evidence"] = outline.get("evidence", [])
    report["estimate_overflow"] = decklib.estimate_overflow_report(d)
    report["page_capacity"] = decklib.page_capacity_report(d)
    report["claim_titles"] = decklib.check_claim_titles(outline)
    os.makedirs(work, exist_ok=True)
    Path(work, "build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if version_file:
        _dump(report, version_file)
    return report


def cmd_build(a):
    _do_build(a.template, a.outline, a.out, a.work or os.path.dirname(a.out) or ".", a.version_file)


def _apply_edit(d, op, changes, warnings):
    t = op.get("target", {})
    page = t.get("page")
    opname = op.get("op")
    rec = {"op": opname, "target": dict(t)}
    try:
        if opname == "set_text":
            sel = t.get("selector")
            if sel:
                sh = d.find_shape(page, sel)
                sid = sh["shape_id"]
            else:
                sid = t.get("shape_id")
            before = d.find_shape(page, {"shape_id": sid})["text"] if page is not None else None
            d.set_shape_text(page, sid, op["text"])
            rec.update({"shape_id": sid, "before": before, "after": op["text"]})
            if before is not None and not op.get("allow_fact_change"):
                g = decklib.guard_protected_tokens(before, op["text"])
                if g["tokens_changed"]:
                    warnings.append({"op": opname, "page": page, "shape_id": sid,
                                     "kind": "protected_token_changed",
                                     "removed_tokens": g["removed_tokens"], "added_tokens": g["added_tokens"],
                                     "note": "数字/图号/表号发生变化, 请核对是否有来源依据"})
        elif opname == "set_notes":
            d.set_notes(page, op["text"])
            rec["after"] = op["text"]
        elif opname == "replace_image":
            rec.update(d.replace_image(page, t["shape_id"], op["image"], op.get("mode", "contain")))
        elif opname == "add_image":
            sid = d.add_image(page, op["image"], op.get("x", 0), op.get("y", 0),
                              op.get("cx", d.slide_w), op.get("cy", d.slide_h // 2))
            rec["shape_id"] = sid
        elif opname == "add_table":
            sid = d.add_table(page, op["rows"], op.get("x", 0), op.get("y", 0),
                              op.get("cx", d.slide_w), op.get("cy", d.slide_h // 3))
            rec["shape_id"] = sid
        elif opname == "add_chart":
            sid = d.add_chart(page, op["categories"], op["series"],
                              op.get("x", 0), op.get("y", 0),
                              op.get("cx", d.slide_w), op.get("cy", d.slide_h // 2),
                              kind=op.get("kind", "column"), name=op.get("name"),
                              source_note=op.get("source_note", ""),
                              number_format=op.get("number_format", "0.00"))
            rec["shape_id"] = sid
            rec["chart"] = {"categories": op["categories"],
                            "series": [{"name": s["name"], "values": s["values"]} for s in op["series"]]}
        elif opname == "add_slide":
            idx = d.add_slide(layout_name=op.get("layout"), layout_index=op.get("layout_index"),
                              position=op.get("position"))
            rec["page"] = idx
        elif opname == "delete_slide":
            d.delete_slide(page)
        elif opname == "reorder":
            d.reorder_slides(op["order"])
            rec["order"] = op["order"]
        elif opname == "replace_text_global":
            cnt = d.replace_text_global(op["old"], op["new"], op.get("page"))
            rec["count"] = cnt
            if cnt > 0 and not op.get("allow_fact_change"):
                g = decklib.guard_protected_tokens(op["old"], op["new"])
                if g["tokens_changed"]:
                    warnings.append({"op": opname, "kind": "protected_token_changed_global",
                                     "removed_tokens": g["removed_tokens"], "added_tokens": g["added_tokens"],
                                     "note": "全局替换改变了数字/图号/表号, 请核对是否有来源依据"})
        else:
            raise ValueError("未知 op: %s" % opname)
        changes.append(rec)
    except Exception as e:
        rec["error"] = str(e)
        changes.append(rec)
        warnings.append(rec)


def cmd_edit(a):
    import hashlib
    import datetime
    d = decklib.Deck(a.input)
    plan = json.loads(Path(a.plan).read_text(encoding="utf-8"))
    changes, warnings = [], []
    for op in plan.get("edits", []):
        _apply_edit(d, op, changes, warnings)
    report = d.save(a.out, verify=True)
    report["status"] = "ok"
    report["mode"] = "edit"
    report["changes"] = changes
    report["warnings"] = warnings
    report["evidence"] = plan.get("evidence", [])
    report["estimate_overflow"] = decklib.estimate_overflow_report(d)
    work = a.work or os.path.dirname(a.out) or "."
    os.makedirs(work, exist_ok=True)
    # versions.jsonl 留痕(每 op 一行: ts/op/slide/前后值/文件哈希)
    vf = os.path.join(work, "versions.jsonl")
    with open(vf, "a", encoding="utf-8") as f:
        for c in changes:
            if c.get("error"):
                continue
            tgt = c.get("target") or {}
            f.write(json.dumps({
                "ts": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "op": c.get("op"), "slide": (tgt.get("page", 0) + 1) if isinstance(tgt.get("page"), int) else None,
                "before": c.get("before"), "after": c.get("after"),
                "sha256": hashlib.sha256(Path(a.out).read_bytes()).hexdigest()[:16],
            }, ensure_ascii=False) + "\n")
    report["versions_log"] = vf
    edited_slides = sorted({str((op.get("target") or {}).get("page", 0) + 1)
                            for op in plan.get("edits", [])})
    report["edited_slides"] = [str(x) for x in plan.get("edited_slides", edited_slides)]
    report["preserved_slides"] = [i for i in range(1, len(d.slide_order) + 1)
                                  if str(i) not in set(report["edited_slides"])]
    Path(work, "edit_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if os.path.exists(a.input):
        diff = decklib.diff_decks(a.input, a.out)
        Path(work, "diff.json").write_text(json.dumps(diff, ensure_ascii=False, indent=2), encoding="utf-8")
        report["diff"] = diff
    _dump(report, a.version_file)


def cmd_diff(a):
    d = decklib.diff_decks(a.before, a.after)
    d["status"] = "ok"
    _dump(d, a.json)


def cmd_render(a):
    r = decklib.render_deck(a.deck, a.outdir, png_dpi=a.dpi)
    if r.get("error") is None:
        r["overflow"] = decklib.check_overflow(a.deck, r)
    r["status"] = "ok" if r.get("error") is None else "error"
    _dump(r, a.json)


def cmd_finalize(a):
    case = decklib.load_case(a.case)
    outputs = json.loads(Path(a.outputs).read_text(encoding="utf-8"))
    result = decklib.build_result(case, outputs)
    result["evidence_validation"] = decklib.check_evidence(result.get("evidence", []))
    _dump(result, None)
    Path(a.result).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")


def cmd_estimate(a):
    d = decklib.Deck(a.deck)
    rep = {"status": "ok", "deck": a.deck, "overflow": decklib.estimate_overflow_report(d)}
    _dump(rep, a.json)


# ----------------------------------------------------------------------------
# verify: 可失败的校验门(PASS/FAIL + exit code), 供 agent 与 selftest 调用
# ----------------------------------------------------------------------------
def _content_text(d, idx):
    """抽取某页正文文本(排除证据页脚/图占位等元数据形状)。"""
    parts = []
    for sh in d.inspect_slide(idx).get("shapes", []):
        if (sh.get("name") or "") in decklib.META_SHAPE_NAMES:
            continue
        if sh.get("text"):
            parts.append(sh["text"])
    return "\n".join(parts)


def _page_quote_sets(outline):
    """outline → 每页 evidence quote 集合(用于数字绑定判定)。"""
    slides = (outline or {}).get("slides", [])
    sets = []
    for spec in slides:
        qs = []
        for e in spec.get("evidence", []) or []:
            q = (e.get("quote") or "").strip()
            if q:
                qs.append(q)
        sets.append(qs)
    return sets


def _footer_status(d, idx):
    """证据页脚是否在场且带 locator。"""
    for sh in d.inspect_slide(idx).get("shapes", []):
        if (sh.get("name") or "") == "evidence-footer" and (sh.get("text") or "").strip():
            return "ok" if "·" in sh["text"] else "no_locator"
    return "missing"


def run_checks(d, outline, corpus_texts=None, baseline_digest=None, source_ok=True):
    """v3 分层校验: fail 只留给结构/几何/契约/编造数字, 内容类一律 warn。

    返回 {checks:[{id,severity,pass,page,...}], fail_count, warn_count}
    """
    checks, fail_cnt, warn_cnt = [], 0, 0

    def add(cid, sev, page=None, **kw):
        nonlocal fail_cnt, warn_cnt
        checks.append({"id": cid, "severity": sev, "pass": sev == "info",
                       "blocking": sev == "fail", "page": page, **kw})
        if sev == "fail":
            fail_cnt += 1
        elif sev == "warn":
            warn_cnt += 1

    # 1) 数字分层(只查小数/百分数/带单位整数; fabricated 才 fail)
    if corpus_texts:
        page_texts = [_content_text(d, i) for i in range(len(d.slide_order))]
        quote_sets = _page_quote_sets(outline)
        while len(quote_sets) < len(page_texts):
            quote_sets.append([])
        r = decklib.verify_numbers_layered(page_texts, quote_sets[:len(page_texts)],
                                           corpus_texts, source_ok=source_ok)
        for p in r["pages"]:
            for n in p["numbers"]:
                if n["verdict"] == "fabricated":
                    add("fabricated_number", "fail", p["page"], token=n["token"],
                        note="全语料(paper+task+case)找不到该数字, 请核对: 真无出处→改回原文措辞或删除该项; 不要动其它正确数字")
                elif n["verdict"] == "rounded":
                    add("rounded_number", "warn", p["page"], token=n["token"],
                        nearest_exact=n.get("nearest_exact"), note="与原文取整等价, 建议换回精确值")
                elif n["verdict"] == "grounded_elsewhere":
                    add("number_not_bound", "warn", p["page"], token=n["token"],
                        note="数字在原文中, 但未绑定本页 quote, 建议补一句 quote")
                elif n["verdict"] == "unverifiable":
                    add("number_unverifiable", "warn", p["page"], token=n["token"],
                        note="原文抽取不完整, 无法核对")
    # 2) 主张标题: 缺失 → fail; 标签/过短 → warn
    for c in decklib.check_claim_titles(outline or {})["checks"]:
        if c["id"] == "title_missing":
            add("title_missing", "fail", c.get("entry"), note=c.get("note", ""))
        else:
            add(c["id"], "warn", c.get("entry"), title=c.get("title"), note=c.get("note", ""))
    # 3) 证据完整性: 缺条目 → warn(内容类)
    ev = (outline or {}).get("evidence", []) or []
    if ev:
        for c in decklib.check_evidence(ev)["checks"]:
            add(c["id"], "warn", c.get("entry"))
    # 4) 文本溢出估算 → fail(几何风险)
    for x in decklib.estimate_overflow_report(d):
        add("estimated_overflow", "fail", x.get("page"), detail=x)
    # 5) 页容量 → fail(文字墙)
    for x in decklib.page_capacity_report(d):
        add("page_too_dense", "fail", x.get("page"), detail=x)
    # 6) 母版/主题未动 → fail
    if baseline_digest is not None and d.protected_digest() != baseline_digest:
        add("protected_changed", "fail", detail="母版/版式/主题部件哈希与基线不一致")
    # 7) 证据页脚 → warn(缺失提示, 不阻断)
    for i in range(len(d.slide_order)):
        fs = _footer_status(d, i)
        if fs != "ok":
            add("evidence_footer_" + fs, "warn", i)
    # 8) notes 与页面文字雷同 → warn(讲稿应是过渡/强调/预判, 不是复述)
    slides = (outline or {}).get("slides", []) or []
    for i, spec in enumerate(slides):
        if i >= len(d.slide_order):
            break
        ratio = decklib.notes_duplicate_ratio(_content_text(d, i), str(spec.get("notes") or ""))
        if ratio > 0.8:
            add("notes_duplicate_page", "warn", i, ratio=round(ratio, 2),
                note="讲稿与页面文字高度雷同, 应按「承上过渡/强调点与证据强度/预判追问」重写")
    # 9) 原生图表数据绑定: chart cache 必须与内嵌 workbook 一致(数据被改写即不可信)
    try:
        for row in decklib.chart_binding_report(d.path).get("charts", []):
            if not row.get("ok"):
                add("chart_data_mismatch", "fail", None, part=row.get("part"),
                    detail=row.get("issues"), note="图表 cache 与内嵌数据表不一致, 请重建该图表")
    except Exception as e:
        add("chart_binding_check_failed", "warn", None, note=str(e))
    # 10) 备注缺失(讲稿是交付要素, 只提示不阻断)
    for i, spec in enumerate(slides):
        if i >= len(d.slide_order):
            break
        if not str(spec.get("notes") or "").strip():
            add("notes_missing", "warn", i,
                note="该页无演讲备注; 建议 40–600 字三段式(承上/强调/预判)")
    # 11) 页级证据缺失(标题页除外)
    for i, spec in enumerate(slides):
        if i >= len(d.slide_order):
            break
        if str(spec.get("role") or "") == "title":
            continue
        if not (spec.get("evidence") or []):
            add("page_evidence_missing", "warn", i,
                note="该页无 evidence; 至少一条逐字 quote + locator(Fig.N/Table N/§X.Y)")
    # 12) 页面字体缺失(导出后字形被替换是塌版主因之一)
    try:
        for f in decklib.font_record(d.path).get("missing", []):
            add("font_missing", "warn", None, font=f,
                note="页面引用的字体未安装, 导出可能替换字形; 属环境限制, 记入 uncertainty")
    except Exception as e:
        add("font_check_failed", "warn", None, note=str(e))
    return {"checks": checks, "fail_count": fail_cnt, "warn_count": warn_cnt,
            "ok": fail_cnt == 0}


def cmd_verify(a):
    d = decklib.Deck(a.deck)
    outline = json.loads(Path(a.outline).read_text(encoding="utf-8")) if a.outline else {}
    corpus = None
    source_ok = True
    if a.source:
        st = Path(a.source).read_text(encoding="utf-8")
        corpus = [st]
        source_ok = len(st.strip()) >= 200
    rep = run_checks(d, outline, corpus_texts=corpus, baseline_digest=decklib.Deck(a.baseline).protected_digest() if a.baseline else None,
                     source_ok=source_ok)
    rep["status"] = "pass" if rep["ok"] else "fail"
    rep["deck"] = a.deck
    _dump(rep, a.json)
    if not rep["ok"]:
        sys.exit(1)


# ----------------------------------------------------------------------------
# prepare: 一条命令完成「材料语料 + 证据候选 + 模板图 + auto-outline 草稿 + result 骨架」
# ----------------------------------------------------------------------------
def cmd_prepare(a):
    case = decklib.load_case(a.case)
    corpus = decklib.build_source_corpus(a.materials, task_path=a.task, case_path=a.case)
    work = a.work
    os.makedirs(work, exist_ok=True)
    Path(work, "source.txt").write_text(corpus["text"], encoding="utf-8")
    candidates = decklib.extract_evidence_candidates(corpus["text"])
    Path(work, "evidence-candidates.json").write_text(
        json.dumps(candidates, ensure_ascii=False, indent=2), encoding="utf-8")
    tmap = decklib.template_map(a.template)
    Path(work, "template-map.json").write_text(json.dumps(tmap, ensure_ascii=False, indent=2), encoding="utf-8")
    auto = decklib.build_auto_outline(case, a.template, candidates, corpus, task_path=a.task)
    Path(work, "auto-outline.json").write_text(json.dumps(auto, ensure_ascii=False, indent=2), encoding="utf-8")
    # 输入清单(逐文件 SHA-256): 他人可用同一输入复跑并核对哈希
    inv_paths = [a.case, a.task, a.template, a.materials]
    inv = decklib.source_inventory(
        [p for p in inv_paths if p],
        roles={str(a.case): "case", str(a.task): "task",
               str(a.template): "template", str(a.materials): "materials"})
    Path(work, "source_inventory.json").write_text(
        json.dumps(inv, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        os.makedirs(a.outputs, exist_ok=True)
        Path(a.outputs, "source_inventory.json").write_text(
            json.dumps(inv, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass
    skeleton = decklib.write_result_skeleton(case, a.outputs)
    rep = {
        "status": "ok",
        "case_id": decklib.find_case_id(case),
        "corpus_ok": corpus["ok"],
        "corpus_files": corpus["sources"],
        "candidates": len(candidates),
        "work": {
            "source.txt": "原文语料(数字溯源/证据核对用, 不要全文读, 用 grep)",
            "evidence-candidates.json": "句子级证据候选(含 quote + file/page locator)",
            "template-map.json": "模板尺寸 + 版式 + 占位符",
            "auto-outline.json": "outline 草稿(role/layout 已排好, 逐页填入 claim/bullets/notes/evidence 即可)",
        },
        "result_skeleton": skeleton,
        "next": "1) 读 auto-outline.json 并逐页填入内容(唯一智力产出); 2) deck.py deliver ... 一条龙收尾",
    }
    _dump(rep, a.json)


# ----------------------------------------------------------------------------
# deliver: build + verify(分层) + render + result.json 组装 一条龙
# ----------------------------------------------------------------------------
def cmd_deliver(a):
    case = decklib.load_case(a.case)
    work = a.work
    os.makedirs(work, exist_ok=True)
    deck_path = os.path.join(work, "deck.pptx")
    edited = getattr(a, "edited", False)
    if edited:
        # 编辑模式: deck 已由 edit 产出在 work/deck.pptx, 不重建
        if not os.path.exists(deck_path):
            _err("--edited 模式需要 work/deck.pptx(先跑 edit 子命令)")
        outline = json.loads(Path(a.outline).read_text(encoding="utf-8")) if a.outline else \
            {"slides": [], "evidence": []}
        brep = {"mode": "edit", "changes": outline.get("edits", []), "warnings": []}
        base_digest = decklib.Deck(a.template).protected_digest()  # 起始 deck 即基线
    else:
        outline = json.loads(Path(a.outline).read_text(encoding="utf-8"))
        # 1) build
        brep = _do_build(a.template, a.outline, deck_path, work, materials_dir=a.materials)
        base_digest = decklib.Deck(a.template).protected_digest()
    # 1b) 图页实际嵌入了哪些原图(build 阶段按图号从材料目录解析)
    fig_embeds = {}
    for c in (brep.get("changes") or []):
        if c.get("op") == "add_figure_image":
            try:
                fig_embeds[int(c.get("page", -1))] = c.get("image")
            except Exception:
                pass
    # 2) 语料(优先 prepare 产物, 其次 --materials 现场抽取; 都没有 → 数字校验自动降级 unverifiable)
    src_file = os.path.join(work, "source.txt")
    if os.path.exists(src_file):
        st = Path(src_file).read_text(encoding="utf-8")
        corpus = {"corpus_texts": [st], "text": st, "ok": len(st.strip()) >= 200, "sources": []}
    elif a.materials and Path(a.materials).is_dir():
        corpus = decklib.build_source_corpus(a.materials, task_path=a.task, case_path=a.case)
    else:
        corpus = {"corpus_texts": [], "text": "", "ok": False,
                  "sources": [{"file": "none", "kind": "missing", "note": "无材料目录且无 prepare 产物"}]}
    # 3) 分层校验(基线 = 模板/起始 deck 的受保护部件)
    d = decklib.Deck(deck_path)
    vrep = run_checks(d, outline, corpus_texts=corpus["corpus_texts"],
                      baseline_digest=base_digest, source_ok=corpus["ok"])
    # 4) 渲染
    os.makedirs(a.outputs, exist_ok=True)
    rrep = decklib.render_deck(deck_path, os.path.join(a.outputs, "render"))
    overflow = []
    if rrep.get("error") is None:
        try:
            overflow = decklib.check_overflow(deck_path, rrep)
        except Exception as e:
            overflow = [{"kind": "overflow_check_failed", "error": str(e)}]
    for x in overflow:
        vrep["checks"].append({"id": "rendered_overflow", "severity": "fail",
                               "pass": False, "page": x.get("page"), "detail": x})
        vrep["fail_count"] += 1
        vrep["ok"] = False
    # 5) 组装 result.json(slides[] 完整内嵌 + 契约语义映射 + v4 评分面)
    pages = []
    out_slides = outline.get("slides", [])
    if not out_slides and edited:
        # 编辑模式无 outline 页描述 → 从 deck 检查重建页摘要
        out_slides = [{"page": i} for i in range(len(d.slide_order))]
    for i, spec in enumerate(out_slides):
        nums = []
        for p in decklib.verify_numbers_layered([_content_text(d, i)], [""],
                                                corpus["corpus_texts"], source_ok=corpus["ok"])["pages"][0]["numbers"]:
            nums.append({"token": p["token"], "verdict": p["verdict"],
                         **({"nearest_exact": p["nearest_exact"]} if "nearest_exact" in p else {})})
        info = d.inspect_slide(i)
        texts = [(sh.get("text") or "") for sh in info.get("shapes", [])
                 if (sh.get("name") or "") not in decklib.META_SHAPE_NAMES and (sh.get("text") or "")]
        title = spec.get("claim") or spec.get("title") or (texts[0] if texts else "")
        bullets = spec.get("bullets", texts[1:] if title == (texts[0] if texts else "") else texts)
        notes = spec.get("notes", info.get("notes") or "")
        fig = decklib._slide_figure(spec)
        if i in fig_embeds and isinstance(fig, dict):
            fig = dict(fig, kind="image", path=fig_embeds[i], mode="cite-original",
                       embedded=True)
        chart_summary = None
        if isinstance(spec.get("chart"), dict):
            ch = spec["chart"]
            chart_summary = {"kind": ch.get("kind", "column"), "categories": ch.get("categories", []),
                             "series": [{"name": s.get("name"), "values": s.get("values", [])}
                                        for s in ch.get("series", [])],
                             "source_note": ch.get("source_note", "")}
        pages.append({
            "no": i + 1, "page": i + 1, "role": spec.get("role"),
            "title": title, "claim": spec.get("claim") or "",
            "bullets": bullets, "notes": notes,
            "figure": fig, "chart": chart_summary,
            "evidence": spec.get("evidence", []), "numbers": nums,
        })
    render_dir = os.path.join(a.outputs, "render")
    pngs = [os.path.join("render", f) for f in sorted(os.listdir(render_dir)) if f.endswith(".png")] \
        if os.path.isdir(render_dir) else []
    pdf = os.path.join("render", "deck.pdf") if os.path.exists(os.path.join(render_dir, "deck.pdf")) else None
    if out_slides:
        notes_text = "\n\n".join("P%d %s: %s" % (i + 1, s.get("role", ""), s.get("notes", ""))
                                 for i, s in enumerate(out_slides))
    else:
        notes_text = "\n\n".join("P%d: %s" % (i + 1, p.get("notes", "")) for i, p in enumerate(pages))
    render_ok = rrep.get("error") is None
    status = "complete" if (vrep["ok"] and render_ok) else "partial"
    # 5b) 可核验性产物: 逐页六要素审计 / 任务约束对照 / 字体与导出记录 / 校验汇总
    task_text = Path(a.task).read_text(encoding="utf-8", errors="replace") \
        if (a.task and Path(a.task).is_file()) else ""
    protected_ok = d.protected_digest() == base_digest
    try:
        audit = decklib.page_audit(d, outline, pages, render_dir, protected_ok=protected_ok)
    except Exception as e:
        audit = {"error": str(e), "coverage": {}, "pages": [], "all_pass": False}
    try:
        reqs = decklib.task_requirements(task_text, outline, pages, deck_path=deck_path,
                                         template_ok=protected_ok,
                                         render_status="ok" if render_ok else "no_renderer",
                                         edit_mode=bool(edited))
    except Exception as e:
        reqs = {"error": str(e), "items": [], "ok": False}
    try:
        font_rec = decklib.font_record(deck_path)
    except Exception as e:
        font_rec = {"error": str(e), "missing": []}
    try:
        export_rec = decklib.export_record(deck_path, rrep, pngs)
    except Exception as e:
        export_rec = {"error": str(e)}
    verification = decklib.build_verification(
        vrep["checks"], render_ok, coverage=audit.get("coverage"),
        artifacts={"deck": "deck.pptx", "pdf": pdf, "previews": len(pngs),
                   "page_audit": "page_audit.json", "requirements": "requirements.json",
                   "font_record": "font_record.json", "export_record": "export_record.json",
                   "evidence_map": "evidence_map.json", "versions": ["deck.v1.json"]})
    ctx = {
        "case_id": decklib.find_case_id(case), "status": status,
        "deck_file": "deck.pptx", "pdf": pdf, "pngs": pngs,
        "slides": pages, "slide_count": len(pages),
        "outline": outline, "evidence": outline.get("evidence", []),
        "evidence_map": decklib.build_evidence_map(outline),
        "checks": vrep["checks"], "uncertainty": [],
        "exceptions": [], "changes": brep.get("changes", []),
        "notes_text": notes_text, "sources": corpus["sources"],
        "artifacts": {"deck": "deck.pptx", "pdf": pdf, "previews": pngs,
                      "page_audit": "page_audit.json", "requirements": "requirements.json",
                      "verification": "verification.json"},
        "protected": {"master_unchanged": protected_ok},
        "deck": {"file": "deck.pptx", "slides": len(pages), "builder": "decklib-stdlib",
                 "page_plan_summary": decklib.page_plan_summary(outline),
                 "versions": ["deck.v1.json"]},
        "render": {"pdf": pdf, "previews": pngs,
                   "status": "ok" if (pdf and pngs) else ("pdf_only_no_png" if pdf else "no_renderer")},
        "verification": verification, "page_audit": audit, "requirements": reqs,
        "font_record": font_rec, "export_record": export_rec,
    }
    # 渲染失败诚实降级
    if render_ok:
        ctx["uncertainty"].append({"kind": "renderer", "note": "rendered with %s" % rrep.get("renderer", "soffice")})
    else:
        ctx["uncertainty"].append({"kind": "render_failed", "note": rrep["error"],
                                   "fallback": "estimate-only"})
        ctx["render"]["status"] = "no_renderer"
    # 环境限制如实披露: 缺字体 / task.md 硬约束未满足
    for f in (font_rec.get("missing") or []):
        ctx["uncertainty"].append({"kind": "missing_font", "font": f,
                                   "note": "页面引用的字体未安装, 导出可能替换字形(见 font_record.json)"})
    _unmet = [r["id"] for r in (reqs.get("items") or []) if r.get("status") == "fail"]
    if _unmet:
        ctx["uncertainty"].append({"kind": "task_requirement_unmet",
                                   "items": _unmet,
                                   "note": "task.md 中可机检的硬约束未满足, 见 requirements.json"})
    # 编辑模式: edit_log(versions + diff + preserved/edited 声明)
    if edited:
        versions = []
        vf = os.path.join(work, "versions.jsonl")
        if os.path.exists(vf):
            for line in Path(vf).read_text(encoding="utf-8").strip().splitlines():
                try:
                    versions.append(json.loads(line))
                except Exception:
                    continue
        plan_edited = {str(x) for x in (outline.get("edited_slides", []) or
                                        [str((op.get("target") or {}).get("page", 0) + 1)
                                         for op in outline.get("edits", [])]) if str(x)}
        preserved = [i for i in range(1, len(pages) + 1) if str(i) not in plan_edited]
        ctx["edit_log"] = {"versions": versions,
                           "diffs": ["diff.json"] if ctx.get("diff_path") else [],
                           "preserved_slides": preserved, "edited_slides": sorted(plan_edited)}
        ctx["deck"]["versions"] = ["deck.v1.json"]
    # 证据/备注/报告落盘(契约 artifacts 子键引用)
    Path(a.outputs, "evidence.json").write_text(
        json.dumps(outline.get("evidence", []), ensure_ascii=False, indent=2), encoding="utf-8")
    Path(a.outputs, "evidence_map.json").write_text(
        json.dumps(ctx["evidence_map"], ensure_ascii=False, indent=2), encoding="utf-8")
    # 可核验性产物落盘(逐页审计 / 任务约束对照 / 校验汇总 / 字体 / 导出记录)
    for fname, payload in (("page_audit.json", audit), ("requirements.json", reqs),
                           ("verification.json", verification),
                           ("font_record.json", font_rec), ("export_record.json", export_rec)):
        try:
            Path(a.outputs, fname).write_text(
                json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
    Path(a.outputs, "notes.txt").write_text(notes_text, encoding="utf-8")
    if edited and os.path.exists(os.path.join(work, "diff.json")):
        import shutil as _sh
        _sh.copyfile(os.path.join(work, "diff.json"), os.path.join(a.outputs, "diff.json"))
        ctx["diff_path"] = "diff.json"
        ctx["edit_log"]["diffs"] = ["diff.json"]
    else:
        ctx["diff_path"] = None
    ctx["evidence_path"] = "evidence.json"
    ctx["notes_path"] = "notes.txt"
    ctx["outline_path"] = os.path.basename(a.outline) if a.outline else None
    ctx["report_path"] = "deliver_report.json"
    result = decklib.assemble_result(case, ctx, status=status,
                                     notes="deliver 完成; structural_fail=%d warn=%d" %
                                          (vrep["fail_count"], vrep["warn_count"]))
    # 交付产物复制到 outputs(可编辑原件 + 渲染预览 + outline 快照)
    import shutil
    shutil.copyfile(deck_path, os.path.join(a.outputs, "deck.pptx"))
    if a.outline and Path(a.outline).exists():
        shutil.copyfile(a.outline, os.path.join(a.outputs, "deck.v1.json"))
    result_path = os.path.join(a.outputs, "result.json")
    Path(result_path).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    rep = {
        "status": "fail" if not vrep["ok"] else "ok",
        "structural_fail": [c for c in vrep["checks"] if c["severity"] == "fail"],
        "warnings": [c for c in vrep["checks"] if c["severity"] == "warn"],
        "render": {"renderer": rrep.get("renderer"), "error": rrep.get("error"),
                   "pages": rrep.get("pages"), "overflow": overflow},
        "outputs": {"deck": os.path.join(a.outputs, "deck.pptx"),
                    "render": render_dir, "result": result_path},
    }
    Path(a.outputs, "deliver_report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2),
                                                      encoding="utf-8")
    _dump(rep, a.json)
    if not vrep["ok"]:
        sys.exit(1)


# ----------------------------------------------------------------------------
# gain: 同运行内基线对照 —— 同一模板/同一渲染器, 与「按段落整段搬运」的朴素基线逐项对比
# 诚实口径: 基线是确定性代理, 不是平台 base-agent; 只报告可真实计算的结构指标。
# ----------------------------------------------------------------------------
def _deck_metrics(deck_path, outline):
    d = decklib.Deck(deck_path)
    slides = (outline or {}).get("slides", []) or []
    n = len(d.slide_order)
    m = {"slides": n, "claim_like_pages": 0, "evidence_pages": 0, "notes_pages": 0,
         "notes_chars": 0}
    for i in range(min(n, len(slides))):
        spec = slides[i]
        title = str(spec.get("claim") or spec.get("title") or "").strip()
        # 主张式标题: 非话题标签、8–60 字的一句话(整段搬运的「标题」不算主张)
        if 8 <= len(title) <= 60 and title.lower() not in decklib.GENERIC_TITLES:
            m["claim_like_pages"] += 1
        if spec.get("evidence"):
            m["evidence_pages"] += 1
        nt = str(spec.get("notes") or "")
        if nt.strip():
            m["notes_pages"] += 1
            m["notes_chars"] += len(nt)
    try:
        m["estimated_overflow_pages"] = len({x.get("page") for x in decklib.estimate_overflow_report(d)})
        m["dense_pages"] = len({x.get("page") for x in decklib.page_capacity_report(d)})
    except Exception as e:
        m["estimate_error"] = str(e)
    return m


def _compose_pair(skill_png, base_png, out_png):
    """并排预览(可选): 有 Pillow 时合成左右对照图, 没有就如实标注。"""
    try:
        from PIL import Image  # noqa: WPS433
    except Exception:
        return "unavailable: no Pillow"
    try:
        a = Image.open(skill_png).convert("RGB")
        b = Image.open(base_png).convert("RGB")
        h = max(a.height, b.height)
        canvas = Image.new("RGB", (a.width + b.width + 20, h), "white")
        canvas.paste(a, (0, 0))
        canvas.paste(b, (a.width + 20, 0))
        canvas.save(out_png)
        return "ok"
    except Exception as e:
        return "failed: %s" % e


def cmd_gain(a):
    work = Path(a.work)
    outputs = Path(a.outputs)
    work.mkdir(parents=True, exist_ok=True)
    outputs.mkdir(parents=True, exist_ok=True)
    rep = {"status": "ok",
           "baseline": {"kind": "in-run-deterministic-proxy",
                        "definition": "同一模板/同一渲染器下, 把材料语料按段落整段搬运成一页一段"
                                      "(不取舍/无证据/无备注/无图表绑定)",
                        "caveat": "确定性代理, 不是平台 base-agent; 仅用于同运行内结构对照"},
           "metrics": [], "side_by_side": [], "caveats": [
               "只度量可真实计算的结构指标, 不主张页面审美或科学质量提升",
               "基线不产生证据映射, 故 evidence/notes 类指标对基线恒为 0"]}
    # 1) 语料(prepare 产物优先)
    src = work / "source.txt"
    if not src.exists() and a.materials and Path(a.materials).is_dir():
        try:
            corpus = decklib.build_source_corpus(a.materials, task_path=a.task, case_path=a.case)
            src.write_text(corpus["text"], encoding="utf-8")
        except Exception as e:
            rep["status"] = "skipped"
            rep["reason"] = "no corpus: %s" % e
            _dump(rep, a.json)
            Path(a.outputs, "gain_report.json").write_text(
                json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
            return
    if not src.exists():
        rep["status"] = "skipped"
        rep["reason"] = "no source corpus; run prepare first"
        _dump(rep, a.json)
        Path(a.outputs, "gain_report.json").write_text(
            json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        return
    text = src.read_text(encoding="utf-8", errors="replace")
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    cap = int(a.max_pages or 20)
    if len(paras) > cap:
        rep["baseline"]["truncated"] = "段落 %d → 前 %d 段(控制渲染成本)" % (len(paras), cap)
        paras = paras[:cap]
    b_outline = {"slides": [{"role": "baseline", "claim": p[:80], "bullets": [p[:300]],
                             "notes": "", "evidence": []} for p in paras]}
    b_work = work / "baseline"
    b_work.mkdir(parents=True, exist_ok=True)
    b_outline_path = b_work / "baseline-outline.json"
    b_outline_path.write_text(json.dumps(b_outline, ensure_ascii=False, indent=2), encoding="utf-8")
    b_deck = b_work / "deck.pptx"
    try:
        _do_build(a.template, str(b_outline_path), str(b_deck), str(b_work))
    except Exception as e:
        rep["status"] = "failed"
        rep["reason"] = "baseline build failed: %s" % e
        _dump(rep, a.json)
        Path(a.outputs, "gain_report.json").write_text(
            json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        return
    b_render_dir = outputs / "baseline" / "render"
    try:
        b_rep = decklib.render_deck(str(b_deck), str(b_render_dir))
    except Exception as e:
        b_rep = {"error": str(e)}
    rep["baseline"]["render"] = {"renderer": b_rep.get("renderer"), "pages": b_rep.get("pages"),
                                 "error": b_rep.get("error")}
    b_metrics = _deck_metrics(str(b_deck), b_outline)
    # 2) 本 Skill 的 deck(取 deliver 产物)
    skill_deck = outputs / "deck.pptx"
    if not skill_deck.exists() and (work / "deck.pptx").exists():
        skill_deck = work / "deck.pptx"
    try:
        res = json.loads((outputs / "result.json").read_text(encoding="utf-8"))
    except Exception:
        res = {}
    s_outline = {"slides": res.get("slides") or []}
    s_metrics = _deck_metrics(str(skill_deck), s_outline) if skill_deck.exists() else {}
    rep["skill"] = {"deck": str(skill_deck), "metrics": s_metrics,
                    "render": (res.get("render") or {}).get("status")}
    rep["baseline"]["metrics"] = b_metrics
    higher = ("claim_like_pages", "evidence_pages", "notes_pages", "notes_chars")
    lower = ("slides", "estimated_overflow_pages", "dense_pages")
    for k in higher + lower:
        if k in s_metrics or k in b_metrics:
            rep["metrics"].append({"name": k, "skill": s_metrics.get(k), "baseline": b_metrics.get(k),
                                   "better": "higher" if k in higher else "lower"})
    # 3) 并排预览
    def _pngs(d):
        if not d.is_dir():
            return []
        def num(p):
            m = re.search(r"(\d+)\.png$", p.name)
            return int(m.group(1)) if m else 0
        return sorted([p for p in d.glob("slide-*.png")], key=num)

    skill_render = outputs / "render"
    base_render = b_render_dir
    s_pngs, b_pngs = _pngs(skill_render), _pngs(base_render)
    n = min(len(s_pngs), len(b_pngs), int(a.compare_pages or 8))
    cmp_dir = outputs / "gain"
    if n:
        cmp_dir.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        sp, bp = s_pngs[i], b_pngs[i]
        out = cmp_dir / ("compare-%02d.png" % (i + 1))
        state = _compose_pair(sp, bp, out)
        rep["side_by_side"].append({"page": i + 1,
                                    "skill": "render/%s" % sp.name,
                                    "baseline": "baseline/render/%s" % bp.name,
                                    "compare": ("gain/compare-%02d.png" % i) if state == "ok" else None,
                                    "compose": state})
    if not n:
        rep["side_by_side_note"] = "无成对预览(渲染失败或页数为 0)"
    Path(a.outputs, "gain_report.json").write_text(
        json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    _dump(rep, a.json)


# ----------------------------------------------------------------------------
# selftest: 注入已知缺陷, 断言 verify 能全部检出(证明「门」是真的, 不是橡皮图章)
# ----------------------------------------------------------------------------
def cmd_selftest(a):
    import tempfile
    work = a.work or tempfile.mkdtemp(prefix="deck-selftest-")
    os.makedirs(work, exist_ok=True)
    tpl = a.template
    src = a.source
    if not os.path.exists(tpl):
        _err("selftest 需要 --template(存在的模板 PPTX)")
    if not os.path.exists(src):
        _err("selftest 需要 --source(论文文本)")
    src_text = Path(src).read_text(encoding="utf-8")

    # 从源文本取两个真实数字做 good 页(保证任何语料都能溯源)
    nums = decklib.extract_numbers(src_text)
    real_nums = [n for n in nums if "." in n or n.endswith("%")][:3]
    if len(real_nums) < 2:
        real_nums = (nums[:2] or ["1", "2"])
    fab = "123.45"
    corpus_vals = decklib._corpus_number_set([src_text])
    while decklib._norm_num(fab) in corpus_vals:
        fab = fab.replace("123.", "987.") if fab.startswith("123.") else "987.65"

    # 正常稿: 真实数字
    good_text = "本模型把 F1 提升到 %s（另一项 %s）" % (real_nums[0], real_nums[1])
    good_rep = decklib.verify_numbers_layered([good_text], [""], [src_text])

    # 缺陷 1: 编造数字
    r_bad = decklib.verify_numbers_layered(["本模型把 F1 提升到 %s" % fab], [""], [src_text])
    defects = [{"id": "fabricated_number", "detected": not r_bad["ok"],
                "numbers": [x for p in r_bad["pages"] for x in p["numbers"]]}]

    # 缺陷 2: 话题标签标题
    r_generic = decklib.check_claim_titles({"slides": [{"title": "结果"}]})
    defects.append({"id": "generic_title", "detected": not r_generic["ok"],
                    "checks": r_generic["checks"]})

    # 缺陷 3: 证据缺失
    r_ev = decklib.check_evidence([{"claim": "x", "source": {"file": "", "locator": ""}}])
    defects.append({"id": "source_incomplete", "detected": not r_ev["ok"],
                    "checks": r_ev["checks"]})

    # 缺陷 4: 页过密(文字墙)
    d = decklib.Deck(tpl)
    while len(d.slide_order) > 0:
        d.delete_slide(len(d.slide_order) - 1)
    idx = d.add_slide(layout_name=decklib.Deck(tpl).layout_names()[0])
    d.add_text_box(idx, "某主张标题" + " ".join("长句%d" % i for i in range(120)),
                   150000, 100000, d.slide_w - 300000, d.slide_h - 400000)
    dense_path = os.path.join(work, "dense.pptx")
    d.save(dense_path, verify=True)
    r_dense = decklib.page_capacity_report(decklib.Deck(dense_path))
    defects.append({"id": "page_too_dense", "detected": bool(r_dense), "detail": r_dense})

    all_detected = all(x["detected"] for x in defects)
    rep = {
        "status": "pass" if all_detected and good_rep["ok"] else "fail",
        "good_grounding": good_rep,
        "defects": defects,
        "detected": sum(1 for x in defects if x["detected"]),
        "total_defects": len(defects),
    }
    _dump(rep, a.json)
    if not all_detected:
        sys.exit(1)


def _ph_types(d, idx):
    return {sh.get("placeholder", {}).get("type") for sh in d.inspect_slide(idx).get("shapes", [])}


def main():
    ap = argparse.ArgumentParser(description="学术 PPT 生成与编辑 Skill 执行工具")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("inspect"); p.add_argument("deck"); p.add_argument("--json"); p.set_defaults(f=cmd_inspect)

    p = sub.add_parser("build")
    p.add_argument("template"); p.add_argument("outline"); p.add_argument("out")
    p.add_argument("--work"); p.add_argument("--version-file"); p.set_defaults(f=cmd_build)

    p = sub.add_parser("edit")
    p.add_argument("input"); p.add_argument("plan"); p.add_argument("out")
    p.add_argument("--work"); p.add_argument("--version-file"); p.set_defaults(f=cmd_edit)

    p = sub.add_parser("diff"); p.add_argument("before"); p.add_argument("after"); p.add_argument("--json"); p.set_defaults(f=cmd_diff)

    p = sub.add_parser("render"); p.add_argument("deck"); p.add_argument("outdir")
    p.add_argument("--dpi", type=int, default=110); p.add_argument("--json"); p.set_defaults(f=cmd_render)

    p = sub.add_parser("finalize"); p.add_argument("case"); p.add_argument("outputs"); p.add_argument("result"); p.set_defaults(f=cmd_finalize)

    p = sub.add_parser("prepare")
    p.add_argument("--case", required=True); p.add_argument("--task")
    p.add_argument("--template", required=True); p.add_argument("--materials", required=True)
    p.add_argument("--work", required=True); p.add_argument("--outputs", required=True)
    p.add_argument("--json"); p.set_defaults(f=cmd_prepare)

    p = sub.add_parser("deliver")
    p.add_argument("--case", required=True); p.add_argument("--task")
    p.add_argument("--template", required=True); p.add_argument("--outline")
    p.add_argument("--materials"); p.add_argument("--work", required=True)
    p.add_argument("--outputs", required=True)
    p.add_argument("--edited", action="store_true",
                   help="编辑模式: deck 已在 work/deck.pptx(由 edit 产出), 只校验+渲染+组装")
    p.add_argument("--json"); p.set_defaults(f=cmd_deliver)

    p = sub.add_parser("gain")
    p.add_argument("--case"); p.add_argument("--task"); p.add_argument("--template", required=True)
    p.add_argument("--materials"); p.add_argument("--work", required=True)
    p.add_argument("--outputs", required=True); p.add_argument("--max-pages", type=int, default=20)
    p.add_argument("--compare-pages", type=int, default=8)
    p.add_argument("--json"); p.set_defaults(f=cmd_gain)

    p = sub.add_parser("estimate"); p.add_argument("deck"); p.add_argument("--json"); p.set_defaults(f=cmd_estimate)

    p = sub.add_parser("verify"); p.add_argument("deck")
    p.add_argument("--source"); p.add_argument("--outline"); p.add_argument("--evidence")
    p.add_argument("--baseline"); p.add_argument("--json"); p.set_defaults(f=cmd_verify)

    p = sub.add_parser("selftest")
    p.add_argument("--template", required=True); p.add_argument("--source", required=True)
    p.add_argument("--work"); p.add_argument("--json"); p.set_defaults(f=cmd_selftest)

    a = ap.parse_args()
    try:
        a.f(a)
    except SystemExit:
        raise
    except Exception as e:                      # 任何未捕获异常都要留下合法 result.json
        _fail_safe(a, e)


def _fail_safe(a, e):
    """未捕获异常的兜底: 写 status=failed 的 result.json(含 case_id 与异常说明), 再报错退出。"""
    msg = "%s: %s" % (type(e).__name__, e)
    outputs = getattr(a, "outputs", None)
    if outputs:
        try:
            os.makedirs(outputs, exist_ok=True)
            case = {}
            cp = getattr(a, "case", None)
            if cp and Path(cp).is_file():
                try:
                    case = decklib.load_case(cp)
                except Exception:
                    case = {}
            ctx = {"case_id": decklib.find_case_id(case) if case else None,
                   "status": "failed",
                   "uncertainty": [{"kind": "exception", "note": msg}],
                   "exceptions": [{"kind": "unhandled_exception", "error": msg}]}
            result = decklib.assemble_result(case, ctx, status="failed",
                                             notes="运行异常(已保留 result.json): " + msg)
            Path(outputs, "result.json").write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass
    print(json.dumps({"status": "error", "error": msg}, ensure_ascii=False))
    sys.exit(1)


if __name__ == "__main__":
    main()
