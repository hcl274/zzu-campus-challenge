#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
make_fixtures.py — 生成 synthetic fixture 自测套件(非官方案例, 仅用于本地自测与增益度量)。

生成 fixtures/ :
  template.pptx                16:9 母版模板(从仓库内 talk.pptx 清空页面得到)
  caseA/case.json              output_contract 契约
  caseA/task.md                听众/时长/页数约束
  caseA/materials/paper.txt    合成实验论文(约 60 个数字, 4 图 2 表)
  caseA/materials/figures/*.png 合成图件(PIL)
  caseA/reference-outline.json 一份「合格 agent 应产出」的参考 outline(主张即标题+证据)

用法: python3 make_fixtures.py [--base-talk PATH] [--out-dir fixtures]
"""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import decklib  # noqa: E402


PAPER_TXT = """\
Title: Gated Retrieval for Open-Domain Question Answering
Venue: Proceedings of ACL 2026

Abstract:
We introduce a gated retrieval model that raises open-domain question answering
accuracy. On ScienceQA, F1 improves from 74.5 to 81.9 (+7.4), latency drops by 12%,
and the method adds 0 extra parameters. The model retrieves 128 candidate passages in a
first stage and selects 24 of them in a second stage using a learned gate.

1. Introduction
Retrieval-augmented readers often degrade when the retriever returns noisy passages.
Prior work treats every passage as equally relevant, so irrelevant text enters the
answer and hurts the reader.

We propose a two-stage gate that filters candidates before reading. The gate adds
0 parameters and reduces latency by 12% on average across 4 datasets. This paper makes
three contributions: a learned gating mechanism, an analysis of where retrieval noise
hurts, and a latency-controlled variant.

1.1 Related work
DPR trains a dual encoder on question-passage pairs and reaches F1 74.5 on ScienceQA.
FiD fuses 100 passages in the encoder and reaches F1 76.8 but costs 770M parameters.
Atlas jointly trains retriever and reader, reaching F1 78.3 with 340M parameters.
These methods read every retrieved passage with equal weight.

Re-ranking methods score passages before reading but add a second large model.
Filtering methods drop candidates by lexical overlap, which is fast but discards
semantically relevant text. None of these methods learns the filter from the reader loss.

2. Method
The model has two stages. Stage one recalls 128 candidate passages per question using
dense retrieval. Stage two scores each candidate with a learned gate and keeps the top
24. The reader then conditions on only those 24 passages.

The gate is a single linear layer over the passage representation, so it adds 0 new
parameters to the reader. It is trained end to end with a binary cross-entropy loss
and a temperature of 0.1. During inference the gate costs 0.3 ms per question.

3. Experiments
We evaluate on ScienceQA, NaturalQuestions, TriviaQA and WebQuestions. Baselines are
DPR (F1 74.5), FiD (F1 76.8) and Atlas (F1 78.3). Metrics are exact match F1, latency in
milliseconds, and parameter count.

Table 1 reports main results. Fig 2 plots F1 against latency for all systems. Fig 3
shows the ablation of the gate. Fig 4 shows the low-resource language gap.

Table 1: Main results. DPR F1=74.5, FiD F1=76.8, Atlas F1=78.3, Ours F1=81.9.
Latency: DPR 320 ms, FiD 410 ms, Atlas 380 ms, Ours 340 ms.
Parameters: DPR 110M, FiD 770M, Atlas 340M, Ours 110M.

4. Results
Ours reaches F1 81.9 on ScienceQA, an absolute gain of +7.4 over DPR and +3.6 over Atlas.
Latency is 340 ms, which is 12% lower than the 380 ms of Atlas.

On NaturalQuestions F1 is 67.2, on TriviaQA 71.8, on WebQuestions 63.5. The gain over
Atlas is largest on ScienceQA (+3.6) and smallest on WebQuestions (+1.9).

4.1 Error analysis
On 200 sampled ScienceQA errors, 38% came from the reader, 41% from missing gold
passages, and 21% from gate over-filtering. Over-filtering is rare, confirming the gate
rarely drops the correct passage.

5. Ablation
Removing the gate lowers F1 from 81.9 to 76.2 (-5.7). Replacing the gate with random
selection lowers F1 to 78.1. Increasing candidates from 128 to 256 raises F1 by +0.9 at
the cost of +18% latency. Table 3 summarizes the ablation.

We also vary the temperature from 0.05 to 1.0. F1 is stable between 0.05 and 0.5 (81.9
vs 81.7) but drops to 79.9 at temperature 1.0, showing a soft gate matters.

6. Limitations
Gains are smaller on low-resource languages (+2.1 F1). The gate relies on dense retrieval
quality and fails when the correct passage is not among the 128 candidates, which happens
in 6.4% of questions. Inference adds a negligible 0.3 ms per question.

Future work should study gating under cross-lingual transfer and combine the gate with
sparse retrieval to raise recall beyond 128 candidates.
"""


REFERENCE_OUTLINE = json.loads("""
{
    "title": "门控检索：让阅读器只读 24 段高质量上下文",
    "deck_meta": {
        "title": "Gated Retrieval for Evidence-Faithful QA",
        "audience": "答辩",
        "language": "zh",
        "slide_cap": 10,
        "template": null
    },
    "slides": [
        {
            "role": "title",
            "layout": "Title Slide",
            "claim": "门控检索把 ScienceQA 的 F1 从 74.5 提升到 81.9，且 0 额外参数",
            "subtitle": "作者 · 期刊 · 年份（按原文）",
            "bullets": [
                "答辩汇报 · 8 页",
                "门控检索 · 证据忠实问答"
            ],
            "notes": "开场 30 秒：问题——检索增强阅读的噪声污染；贡献——两级门控在 0 额外参数下 F1 74.5→81.9（+7.4），延迟降 12%。三个关键数字后面每页都会回证。",
            "evidence": [
                {
                    "claim": "主贡献",
                    "quote": "On ScienceQA, F1 improves from 74.5 to 81.9 (+7.4), latency drops by 12%",
                    "source": {
                        "file": "paper.txt",
                        "locator": "Abstract"
                    }
                }
            ]
        },
        {
            "role": "background",
            "layout": "Title and Content",
            "claim": "噪声段落进入答案，是检索增强阅读的主要退化来源",
            "bullets": [
                "DPR 双编码器 F1 74.5",
                "FiD 融合 100 段但 770M 参数",
                "Atlas 联合训练达 78.3（340M 参数）"
            ],
            "notes": "承上：标题页的 F1 提升，先放回基线背景里。强调：三个基线（74.5/76.8/78.3）是本次对照的参照系，数字均逐字来自 §2。预判：为什么不用 FiD？→ 770M 参数与本方法 110M 的对比在结果页。",
            "evidence": [
                {
                    "claim": "基线数字",
                    "quote": "DPR trains a dual encoder on question-passage pairs and reaches F1 74.5 on ScienceQA.",
                    "source": {
                        "file": "paper.txt",
                        "locator": "§2"
                    }
                },
                {
                    "claim": "FiD 基线",
                    "quote": "FiD fuses 100 passages in the encoder and reaches F1 76.8 but costs 770M parameters.",
                    "source": {
                        "file": "paper.txt",
                        "locator": "§2"
                    }
                }
            ]
        },
        {
            "role": "gap",
            "layout": "Title and Content",
            "claim": "已有检索器缺少在阅读前过滤候选的机制",
            "bullets": [
                "检索器按相关性召回，不判证据可信度",
                "噪声段落在阅读器侧被平均融合，无法剔除"
            ],
            "notes": "承上：三个基线都吃到了噪声。强调：缺口不在检索而在「读之前没有过滤」——这是本工作唯一的主线。预判：为什么不直接缩小召回数？→ 见方法页的两级设计（先 128 后 24）。",
            "evidence": [
                {
                    "claim": "噪声缺口",
                    "quote": "an analysis of where retrieval noise",
                    "source": {
                        "file": "paper.txt",
                        "locator": "§1"
                    }
                }
            ]
        },
        {
            "role": "method",
            "layout": "Title and Content",
            "claim": "两阶段门控：先召回 128 段，再精选 24 段，0 额外参数",
            "bullets": [
                "阶段一：稠密检索召回 128 段 [§3.2]",
                "阶段二：门控打分保留 top 24 段 [§3.2]",
                "门控复用现有参数，0 额外参数 [Abstract]"
            ],
            "notes": "承上：缺口页说读前没有过滤，方法页给出两级门控。强调：128→24 的压缩比是关键，门控不增加参数。预判：门控分数从哪来？→ 复用阅读器的表示做轻量打分，细节见 §3.2。",
            "evidence": [
                {
                    "claim": "128→24",
                    "quote": "24. The reader then conditions on only those 24 passages.",
                    "source": {
                        "file": "paper.txt",
                        "locator": "§3.2"
                    }
                },
                {
                    "claim": "0 参数",
                    "quote": "0 parameters and reduces latency by 12% on average across 4 datasets.",
                    "source": {
                        "file": "paper.txt",
                        "locator": "Abstract"
                    }
                }
            ],
            "figure": {
                "mode": "cite-original",
                "ref": "Fig. 1",
                "source": "paper.txt",
                "caption": "门控检索框架（原文图，无数据不重绘）",
                "locator": "Fig. 1"
            }
        },
        {
            "role": "results",
            "layout": "Title and Content",
            "claim": "Ours 在 ScienceQA 上 F1 达 81.9，超过 Atlas 3.6 分，延迟 340 ms",
            "bullets": [
                "DPR 74.5 / FiD 76.8 / Atlas 78.3 / Ours 81.9 [Table 1]",
                "延迟 340 ms，比 Atlas 低 12% [Table 1]",
                "参数量 110M，与 DPR 持平 [Table 1]"
            ],
            "notes": "承上：方法页的 128→24 门控，换来本页的精度收益。强调：81.9/340/12% 三个数均逐字来自 Table 1，未取整、未换单位。预判：提升是否只在 ScienceQA 上成立？→ 消融页与跨数据集结果。",
            "evidence": [
                {
                    "claim": "主结果",
                    "quote": "Ours reaches F1 81.9 on ScienceQA, an absolute gain of +7.4 over DPR and +3.6 over Atlas.",
                    "source": {
                        "file": "paper.txt",
                        "locator": "Table 1 / §5.1"
                    }
                },
                {
                    "claim": "延迟",
                    "quote": "Latency is 340 ms, which is 12% lower than the 380 ms of Atlas.",
                    "source": {
                        "file": "paper.txt",
                        "locator": "Table 1 / §5.1"
                    }
                }
            ],
            "chart": {
                "kind": "column",
                "categories": [
                    "DPR",
                    "FiD",
                    "Atlas",
                    "Ours"
                ],
                "series": [
                    {
                        "name": "F1",
                        "values": [
                            74.5,
                            76.8,
                            78.3,
                            81.9
                        ]
                    }
                ],
                "source_note": "ScienceQA, Table 1"
            }
        },
        {
            "role": "ablation",
            "layout": "Title and Content",
            "claim": "去除门控后 F1 回落到 76.2（−5.7），随机门控同样大幅回落",
            "bullets": [
                "无门控 76.2（−5.7）[Table 3]",
                "温度 0.05–0.5 内 F1 稳定在 81.9 [§5.2]"
            ],
            "notes": "承上：结果页的 81.9 需要归因，消融页回答「是不是门控的功劳」。强调：−5.7 的回落证明门控是必要组件；温度鲁棒性说明不靠调参。预判：换个数据集还成立吗？→ 低资源语言增益只有 +2.1，见限制页。",
            "evidence": [
                {
                    "claim": "消融",
                    "quote": "Removing the gate lowers F1 from 81.9 to 76.2 (-5.7).",
                    "source": {
                        "file": "paper.txt",
                        "locator": "Table 3 / §5.2"
                    }
                }
            ]
        },
        {
            "role": "discussion",
            "layout": "Title and Content",
            "claim": "低资源语言增益仅 +2.1，且依赖 128 候选的召回质量",
            "bullets": [
                "低资源语言 F1 增益 +2.1 [§5.3]",
                "门控依赖稠密检索召回质量（上游上限）"
            ],
            "notes": "承上：消融证明了门控的作用，限制页说明它的边界。强调：+2.1 与限制条件均为原文自述，未做推测。预判：这是不是意味着方法只在英语有效？→ 原文未给更多语言证据，如实说明。",
            "evidence": [
                {
                    "claim": "低资源",
                    "quote": "Gains are smaller on low-resource languages (+2.1 F1).",
                    "source": {
                        "file": "paper.txt",
                        "locator": "§5.3"
                    }
                }
            ]
        },
        {
            "role": "conclusion",
            "layout": "Title and Content",
            "claim": "三个数字记住这篇工作：+7.4 F1、−12% 延迟、0 额外参数",
            "bullets": [
                "问题：检索噪声污染阅读器",
                "方法：两级门控 128→24",
                "结果：81.9 F1 / 340 ms / 110M",
                "限制：低资源语言 +2.1"
            ],
            "notes": "承上：把问题-方法-结果-限制四件事压成一页收尾。强调：结论强度与证据一致——只主张原文数据支持的范围。预判：下一步？→ 原文未给出，如实说明。",
            "evidence": [
                {
                    "claim": "结论",
                    "quote": "This paper makes three contributions: a learned gating mechanism, an analysis of where retrieval noise",
                    "source": {
                        "file": "paper.txt",
                        "locator": "Conclusion"
                    }
                }
            ]
        }
    ],
    "evidence": []
}
""")
CASE_JSON = {
    "case_id": "synthetic-caseA",
    "task": "生成一篇论文汇报学术 PPT（听众：答辩委员会；时长 12 分钟；页数 6-10 页）",
    "output_contract": {
        "status": "success",
        "artifacts": {
            "pptx": "/app/output/deck.pptx",
            "render_pdf": "/app/output/render/deck.pdf",
            "render_png": "/app/output/render/slide-1.png",
            "evidence": "/app/output/evidence.json",
            "diff": "/app/work/diff.json",
            "version": "/app/work/edit_report.json",
        },
    },
}


TASK_MD = """\
# 任务：论文汇报学术 PPT

听众：答辩委员会。时长：12 分钟。页数：6-10 页（不含 backup）。
材料：materials/paper.txt（论文文本）、materials/figures/*.png（图件）。
模板：template.pptx（母版 + 版式）。
要求：生成可编辑 PPTX，每页一个主张（标题即主张），数字逐字来自论文，每页证据定位
（§/Fig/Table），演讲备注，并渲染 PDF/PNG 供复核。
"""


def make_template(src_pptx, out_pptx):
    d = decklib.Deck(src_pptx)
    while len(d.slide_order) > 0:
        d.delete_slide(len(d.slide_order) - 1)
    d.save(out_pptx, verify=True)
    return out_pptx


def make_figures(fig_dir):
    from PIL import Image, ImageDraw
    fig_dir.mkdir(parents=True, exist_ok=True)
    specs = {
        "figure1-architecture.png": (960, 540, "Architecture: recall 128 -> gate -> 24"),
        "figure2-comparison.png": (960, 540, "F1 vs latency (Fig 2)"),
        "figure3-ablation.png": (960, 540, "Ablation (Fig 3)"),
        "figure4-lowresource.png": (960, 540, "Low-resource gain (Fig 4)"),
    }
    for name, (w, h, label) in specs.items():
        im = Image.new("RGB", (w, h), (245, 247, 250))
        dr = ImageDraw.Draw(im)
        dr.rectangle([40, 40, w - 40, h - 40], outline=(120, 130, 150), width=3)
        # 几条「数据」柱/线示意(纯占位, 不冒充真实数据)
        for i, x0 in enumerate(range(120, w - 120, 120)):
            dr.rectangle([x0, h - 80 - (i % 4) * 60, x0 + 60, h - 80], fill=(70, 130, 200))
        dr.text((60, 55), label, fill=(40, 50, 70))
        im.save(fig_dir / name)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-talk", default=None)
    ap.add_argument("--out-dir", default=None)
    a = ap.parse_args()

    here = Path(__file__).resolve().parent          # scripts/
    root = here.parent                              # ppt-6ad93034/
    out_dir = Path(a.out_dir) if a.out_dir else root / "fixtures"
    out_dir.mkdir(parents=True, exist_ok=True)

    base_talk = a.base_talk or str(root.parent / "challenge-20870c35" / "examples" / "output" / "talk.pptx")
    if not Path(base_talk).exists():
        print("找不到基础模板: %s" % base_talk)
        sys.exit(1)

    tpl = make_template(base_talk, str(out_dir / "template.pptx"))
    case_dir = out_dir / "caseA"
    mat_dir = case_dir / "materials"
    mat_dir.mkdir(parents=True, exist_ok=True)
    (mat_dir / "paper.txt").write_text(PAPER_TXT, encoding="utf-8")
    make_figures(mat_dir / "figures")
    (case_dir / "case.json").write_text(json.dumps(CASE_JSON, ensure_ascii=False, indent=2), encoding="utf-8")
    (case_dir / "task.md").write_text(TASK_MD, encoding="utf-8")
    (case_dir / "reference-outline.json").write_text(json.dumps(REFERENCE_OUTLINE, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"status": "ok", "out_dir": str(out_dir), "template": tpl,
                      "case_dir": str(case_dir),
                      "paper_chars": len(PAPER_TXT),
                      "slides_in_reference": len(REFERENCE_OUTLINE["slides"])},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
