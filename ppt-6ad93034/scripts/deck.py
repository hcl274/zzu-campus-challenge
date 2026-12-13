#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
deck.py — 学术 PPT 生成与编辑 Skill 的确定性执行工具(零第三方依赖)。

由 SKILL.md 驱动; agent 负责读取 /input/case.json、task.md 与材料, 产出
outline.json / plan.json, 再调用本工具完成 OOXML 操作、渲染与 result.json 组装。

子命令:
  deck.py inspect DECK [--json OUT]
  deck.py build TEMPLATE OUTLINE.json OUT.pptx --work DIR [--version-file F]
  deck.py edit INPUT.pptx PLAN.json OUT.pptx --work DIR [--version-file F]
  deck.py diff BEFORE AFTER [--json OUT]
  deck.py render DECK OUTDIR [--dpi N] [--json OUT]
  deck.py finalize CASE.json OUTPUTS.json RESULT.json
"""
import argparse
import json
import os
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


def cmd_build(a):
    d = decklib.Deck(a.template)
    # 生成模式: 从模板母版/版式出发, 清空模板自带页面(全新成稿)
    while len(d.slide_order) > 0:
        d.delete_slide(len(d.slide_order) - 1)
    outline = json.loads(Path(a.outline).read_text(encoding="utf-8"))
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
        if spec.get("image"):
            try:
                sid = d.add_image(idx, spec["image"], spec.get("x", 0), spec.get("y", 0),
                                  spec.get("cx", d.slide_w), spec.get("cy", d.slide_h // 2))
                changes.append({"op": "add_image", "page": idx, "shape_id": sid, "image": spec["image"]})
            except Exception as e:
                warnings.append({"page": idx, "op": "add_image", "error": str(e)})
        if spec.get("table"):
            try:
                sid = d.add_table(idx, spec["table"], spec.get("x", 0), spec.get("y", 0),
                                  spec.get("cx", d.slide_w), spec.get("cy", d.slide_h // 3))
                changes.append({"op": "add_table", "page": idx, "shape_id": sid})
            except Exception as e:
                warnings.append({"page": idx, "op": "add_table", "error": str(e)})
        if spec.get("chart"):
            try:
                ch = spec["chart"]
                sid = d.add_chart(idx, ch["categories"], ch["series"],
                                  spec.get("x", 0), spec.get("y", 0),
                                  spec.get("cx", d.slide_w), spec.get("cy", d.slide_h // 2),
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
            try:
                sid = d.add_figure_placeholder(idx, fig.get("ref"), fig.get("source", ""),
                                               fig.get("caption", ""), fig.get("locator", ""),
                                               fig.get("x"), fig.get("y"), fig.get("cx"), fig.get("cy"))
                changes.append({"op": "figure_placeholder", "page": idx, "shape_id": sid,
                                "ref": fig.get("ref"), "mode": "cite-original"})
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
    report = d.save(a.out, verify=True)
    report["status"] = "ok"
    report["mode"] = "build"
    report["warnings"] = warnings
    report["changes"] = changes
    report["evidence"] = outline.get("evidence", [])
    report["estimate_overflow"] = decklib.estimate_overflow_report(d)
    report["page_capacity"] = decklib.page_capacity_report(d)
    report["claim_titles"] = decklib.check_claim_titles(outline)
    work = a.work or os.path.dirname(a.out) or "."
    os.makedirs(work, exist_ok=True)
    Path(work, "build_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    _dump(report, a.version_file)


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


def cmd_verify(a):
    d = decklib.Deck(a.deck)
    checks = []

    # 1) 数字级证据绑定(逐字溯源)
    if a.source:
        src_text = Path(a.source).read_text(encoding="utf-8")
        for i in range(len(d.slide_order)):
            r = decklib.verify_numbers(_content_text(d, i), src_text)
            if not r["ok"]:
                checks.append({"id": "ungrounded_number", "pass": False, "page": i,
                               "numbers": r["ungrounded"]})
    # 2) 主张标题
    if a.outline:
        outline = json.loads(Path(a.outline).read_text(encoding="utf-8"))
        checks.extend(decklib.check_claim_titles(outline)["checks"])
    # 3) 证据完整性
    if a.evidence:
        ev = json.loads(Path(a.evidence).read_text(encoding="utf-8"))
        checks.extend(decklib.check_evidence(ev)["checks"])
    # 4) 文本溢出估算
    ov = decklib.estimate_overflow_report(d)
    if ov:
        checks.append({"id": "estimated_overflow", "pass": False, "detail": ov})
    # 5) 页容量
    pc = decklib.page_capacity_report(d)
    if pc:
        checks.append({"id": "page_too_dense", "pass": False, "detail": pc})
    # 6) 母版/主题未动(需 baseline 才可断言)
    if a.baseline:
        base_dig = decklib.Deck(a.baseline).protected_digest()
        cur_dig = d.protected_digest()
        if base_dig != cur_dig:
            checks.append({"id": "protected_changed", "pass": False,
                           "detail": "母版/版式/主题部件哈希与基线不一致"})
    ok = not checks
    rep = {"status": "pass" if ok else "fail", "deck": a.deck, "checks": checks}
    _dump(rep, a.json)
    if not ok:
        sys.exit(1)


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

    # 正常稿: 主张标题 + 真实数字 + 证据
    good = {
        "slides": [
            {"layout": "Title Slide", "claim": "本模型把 F1 从 74.5 提升到 81.9",
             "evidence": [{"claim": "F1 提升", "source": {"file": "paper.txt", "locator": "§3.2 / Table 1"}}],
             "notes": "开场：问题与贡献。"},
            {"layout": "Title and Content", "claim": "两阶段门控先召回 128 段再精选 24 段",
             "bullets": ["F1=81.9（+7.4）", "延迟降低 12%"],
             "evidence": [{"claim": "F1", "source": {"file": "paper.txt", "locator": "Table 1"}}],
             "notes": "读表：F1 与延迟。"},
        ]
    }
    d = decklib.Deck(tpl)
    while len(d.slide_order) > 0:
        d.delete_slide(len(d.slide_order) - 1)
    for si, spec in enumerate(good["slides"]):
        idx = d.add_slide(layout_name=spec.get("layout"))
        d.fill_placeholder(idx, "title" if "ctrTitle" not in _ph_types(d, idx) else "ctrTitle",
                           spec["claim"])
        if spec.get("bullets"):
            try:
                d.fill_placeholder(idx, "body", "\n".join(spec["bullets"]))
            except Exception:
                pass
        ev = spec.get("evidence", [])
        d.add_text_box(idx, _evidence_footer(idx, 2, ev), 150000, d.slide_h - 360000,
                       d.slide_w - 300000, 260000, name="evidence-footer", size_pt=9)
        if spec.get("notes"):
            d.set_notes(idx, spec["notes"])
    good_path = os.path.join(work, "good.pptx")
    d.save(good_path, verify=True)
    good_rep = decklib.verify_numbers(_content_text(d, 1), src_text)

    defects = []
    # 缺陷 1: 无出处的数字(编造)
    d2 = decklib.Deck(tpl)
    while len(d2.slide_order) > 0:
        d2.delete_slide(len(d2.slide_order) - 1)
    idx = d2.add_slide(layout_name=good["slides"][0]["layout"])
    d2.fill_placeholder(idx, "title" if "ctrTitle" not in _ph_types(d2, idx) else "ctrTitle",
                        "本模型把 F1 提升到 99.9")
    bad_path = os.path.join(work, "bad_number.pptx")
    d2.save(bad_path, verify=True)
    r_bad = decklib.verify_numbers(_content_text(d2, 0), src_text)
    defects.append({"id": "ungrounded_number", "detected": not r_bad["ok"],
                    "numbers": r_bad["ungrounded"]})

    # 缺陷 2: 话题标签标题
    r_generic = decklib.check_claim_titles({"slides": [{"title": "结果"}]})
    defects.append({"id": "generic_title", "detected": not r_generic["ok"],
                    "checks": r_generic["checks"]})

    # 缺陷 3: 证据缺失
    r_ev = decklib.check_evidence([{"claim": "x", "source": {"file": "", "locator": ""}}])
    defects.append({"id": "source_incomplete", "detected": not r_ev["ok"],
                    "checks": r_ev["checks"]})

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

    p = sub.add_parser("estimate"); p.add_argument("deck"); p.add_argument("--json"); p.set_defaults(f=cmd_estimate)

    p = sub.add_parser("verify"); p.add_argument("deck")
    p.add_argument("--source"); p.add_argument("--outline"); p.add_argument("--evidence")
    p.add_argument("--baseline"); p.add_argument("--json"); p.set_defaults(f=cmd_verify)

    p = sub.add_parser("selftest")
    p.add_argument("--template", required=True); p.add_argument("--source", required=True)
    p.add_argument("--work"); p.add_argument("--json"); p.set_defaults(f=cmd_selftest)

    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
