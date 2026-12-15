#!/usr/bin/env python3
"""Build a realistic synthetic case for end-to-end runs (dev tool, not shipped).

Creates <target>/input with a themed 16:9 template (footer/date/slide-number on
the master), a 6-page CJK starting deck (images + table + notes), a paper, and a
case.json whose output_contract includes a status enum and an unmappable scalar.

Usage: python3 tests/e2e_fixture.py /tmp/e2e-ppt-710fbc72
"""
import json
import os
import sys

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import PP_PLACEHOLDER_TYPE
from pptx.util import Inches, Pt
from PIL import Image, ImageDraw

ROLES = [
    ("封面", "石墨烯中的量子霍尔效应\n李华 · 物理学院", "开场：一句话说明报告范围。"),
    ("研究背景与动机", "量子霍尔效应是二维电子气在强磁场下的宏观量子现象。\n"
                       ".previous 工作在 4.2 K 以上难以观测到平台。", "强调为什么低温是关键。"),
    ("方法", "样品在 9 T 磁场中测量，温度控制在 1.5 K。\n"
             "测量采用四端法，图 1 给出测量装置。", "说明四端法与噪声水平。"),
    ("结果", "电导量子化为 12.9 kΩ，平台起伏小于 0.1%。\n"
             "图 2 给出不同栅压下的电导曲线。", "指出平台对应填充因子 ν=2。"),
    ("讨论", "平台稳定性优于 previous 报道，可能与界面洁净度有关。\n"
             "局限：仅测量了两个器件。", "说明局限，不要过度外推。"),
    ("结论与展望", "我们在 1.5 K 下观测到稳定的整数量子霍尔平台。\n"
                   "下一步将测量分数量子霍尔态。", "收尾并致谢。"),
]


def make_template(path):
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    master = prs.slide_masters[0]
    # real chrome on the master so _restore_footer_placeholders has work to do
    for ph in master.placeholders:
        try:
            t = ph.placeholder_format.type
        except Exception:
            continue
        if t == PP_PLACEHOLDER_TYPE.FOOTER:
            ph.text_frame.text = "郑州大学 · 物理学院"
        elif t == PP_PLACEHOLDER_TYPE.DATE:
            ph.text_frame.text = "2026 年 12 月"
    prs.save(path)


def make_deck(path, media_dir):
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(10), Inches(7.5)
    imgs = []
    for i, (w, h, color) in enumerate([(800, 500, "#1F4E79"), (640, 480, "#C00000")], 1):
        p = os.path.join(media_dir, f"fig{i}.png")
        im = Image.new("RGB", (w, h), color)
        d = ImageDraw.Draw(im)
        d.line([(20, h - 40), (w - 20, 40)], fill="white", width=8)
        d.text((30, 30), f"Fig {i}", fill="white")
        im.save(p)
        imgs.append(p)
    for i, (title, body, notes) in enumerate(ROLES, 1):
        layout = prs.slide_layouts[0] if i == 1 else prs.slide_layouts[1]
        s = prs.slides.add_slide(layout)
        s.shapes.title.text = title
        if i == 1:
            s.placeholders[1].text = body
        else:
            s.placeholders[1].text = body
        if i == 3:
            s.shapes.add_picture(imgs[0], Inches(6), Inches(3), width=Inches(3.4))
        if i == 4:
            s.shapes.add_picture(imgs[0], Inches(5.6), Inches(2.6), width=Inches(2.2))
            s.shapes.add_picture(imgs[1], Inches(8.0), Inches(2.6), width=Inches(2.2))
            gfx = s.shapes.add_table(3, 2, Inches(0.6), Inches(5.2), Inches(8.6), Inches(1.2))
            for r, row in enumerate([["样品", "平台(kΩ)"], ["A", "12.9"], ["B", "12.9"]]):
                for c, val in enumerate(row):
                    gfx.table.cell(r, c).text = val
        s.notes_slide.notes_text_frame.text = notes
    prs.save(path)


PAPER = """# 石墨烯中的整数量子霍尔效应

## 摘要
我们在 1.5 K 与 9 T 磁场下观测到石墨烯中的整数量子霍尔平台，电导量子化为 12.9 kΩ。

## 1 引言
量子霍尔效应是二维电子气在强磁场下的宏观量子现象。已有工作在 4.2 K 以上难以观测到清晰平台。

## 2 方法
样品在 9 T 磁场中测量，温度控制在 1.5 K。测量采用四端法。Fig. 1 给出测量装置。

## 3 结果
电导量子化为 12.9 kΩ，平台起伏小于 0.1%。图 2 给出不同栅压下的电导曲线。Fig. 3 给出器件照片。

## 4 讨论
平台稳定性优于已有报道，可能与界面洁净度有关。本研究仅测量了两个器件。

## 5 结论
我们在 1.5 K 下观测到稳定的整数量子霍尔平台。下一步将测量分数量子霍尔态。

## 参考文献
[1] Novoselov K S, et al. Science, 2004.
"""


def main(target):
    inp = os.path.join(target, "input")
    os.makedirs(os.path.join(inp, "media"), exist_ok=True)
    make_template(os.path.join(inp, "template.pptx"))
    make_deck(os.path.join(inp, "start.pptx"), os.path.join(inp, "media"))
    with open(os.path.join(inp, "paper.md"), "w", encoding="utf-8") as f:
        f.write(PAPER)
    with open(os.path.join(inp, "task.md"), "w", encoding="utf-8") as f:
        f.write("# 任务\n把起始演示稿迁移到指定 16:9 模板，保留图号、数值与备注，"
                "输出可编辑 pptx、PDF 预览、逐页偏差与页级证据映射。\n")
    case = {
        "case_id": "e2e-ppt-710fbc72",
        "task_instruction": "migrate the starting deck onto the target template",
        "output_contract": {
            "pptx": {"type": "file", "description": "editable pptx with inherited master/layout"},
            "pdf": {"type": "file", "description": "rendered pdf preview"},
            "deviations": {"type": "file", "description": "per-page deviation record"},
            "page_evidence_mapping": {"type": "file", "description": "claim-level evidence map"},
            "render_record": {"type": "object", "description": "source/export/font/change record"},
            "speaker_notes": {"type": "file", "description": "speaker notes"},
            "status": {"type": "string", "enum": ["complete", "partial", "failed"]},
            "audience": {"type": "string", "description": "declared audience"},
        },
    }
    with open(os.path.join(inp, "case.json"), "w", encoding="utf-8") as f:
        json.dump(case, f, ensure_ascii=False, indent=2)
    print("fixture written to", target)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "/tmp/e2e-ppt-710fbc72")
