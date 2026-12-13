#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
check_consistency.py — 校验 tests/real/ 下的真实测试材料：
  1) spec_mechanism.json 引用的每个 fact id 都存在于 facts_mechanism.json；
  2) facts_mechanism.json 每条 text 都逐字出现在 material_mechanism.txt（空白折叠）；
  3) facts_mechanism.json 每条 text ≤ 30 词；
  4) spec_table.json 引用的 fact id 都存在于 facts_table.json；
  5) table_response.csv 的数值与 facts_table.json F1 中解析出的 mean±SD 完全一致；
  6) spec 的 role / relation kind 在受控词表内；compartment id 存在；
  7) （可选）逐句核对引文与论文 JATS XML 的逐字一致性：
     python3 check_consistency.py --mech-xml /path/to/PMC1483830.xml --table-xml /path/to/PMC6171875.xml
用法: python3 check_consistency.py [--mech-xml FILE] [--table-xml FILE]
"""
import json
import re
import sys
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent

ROLES = {"gene", "protein", "complex", "ligand", "receptor", "transporter", "tf",
         "small_molecule", "cell", "tissue", "organism", "process", "mrna", "mirna", "ion"}
KINDS = {"activates", "inhibits", "binds", "phosphorylates", "translocation",
         "transcription_up", "transcription_down", "converts", "association", "recruits"}

fails = []


def check(cond, msg):
    if cond:
        print("  PASS:", msg)
    else:
        print("  FAIL:", msg)
        fails.append(msg)


def norm(s: str) -> str:
    return " ".join(s.split())


def xml_norm_text(path: str) -> str:
    import xml.etree.ElementTree as ET
    root = ET.parse(path).getroot()
    parts = []
    for el in root.iter():
        if el.tag in ("p", "title", "label", "caption"):
            t = " ".join("".join(el.itertext()).split())
            if t:
                parts.append(t)
    return " ".join(parts)


def main():
    mech_xml = None
    table_xml = None
    args = sys.argv[1:]
    if "--mech-xml" in args:
        mech_xml = args[args.index("--mech-xml") + 1]
    if "--table-xml" in args:
        table_xml = args[args.index("--table-xml") + 1]

    material = (HERE / "material_mechanism.txt").read_text(encoding="utf-8")
    # 去掉 # 注释头
    material_lines = [l for l in material.splitlines() if l.strip() and not l.startswith("#")]
    material_joined = norm("\n".join(material_lines))
    # 逐句（去掉行尾 [locator]）供与论文 XML 核对
    locator_re = re.compile(r"\s+\[(?:Abstract|Background, p\d+|Conclusion, p\d+|Results §[^\]]+)\]$")
    sentences = []
    for l in material_lines:
        s = locator_re.sub("", l).rstrip()
        sentences.append(norm(s))

    print("== 1) 机制 spec ↔ 事实台账 ↔ 材料 一致性 ==")
    spec = json.loads((HERE / "spec_mechanism.json").read_text(encoding="utf-8"))
    facts_doc = json.loads((HERE / "facts_mechanism.json").read_text(encoding="utf-8"))
    facts = {f["id"]: f for f in facts_doc["facts"]}
    check(len(facts) == 30, f"facts_mechanism.json 含 30 条事实（实际 {len(facts)}）")

    used_ids = set()
    for panel in spec.get("panels", []):
        for item in panel.get("items", []):
            for sid in item.get("sources", []):
                used_ids.add(sid)
    for n in spec.get("numbers", []):
        for sid in n.get("sources", []):
            used_ids.add(sid)
    missing = sorted(i for i in used_ids if i not in facts)
    check(not missing, f"spec_mechanism 引用的 fact id 全部存在（缺失: {missing or '无'}）")
    print(f"    spec 引用的 fact id 集合: {sorted(used_ids)}")

    bad_word = []
    bad_verbatim = []
    for fid, f in facts.items():
        t = f["text"]
        if len(t.split()) > 30:
            bad_word.append((fid, len(t.split())))
        if norm(t) not in material_joined:
            bad_verbatim.append(fid)
    check(not bad_word, f"所有 fact text ≤ 30 词（超限: {bad_word or '无'}）")
    check(not bad_verbatim, f"所有 fact text 逐字出现在 material_mechanism.txt（缺失: {bad_verbatim or '无'}）")

    # role/kind/compartment 校验
    comp_ids = {c["id"] for c in spec.get("compartments", [])}
    bad_role, bad_kind, bad_comp, bad_ref = [], [], [], []
    eids = set()
    for panel in spec.get("panels", []):
        for item in panel.get("items", []):
            k = item.get("kind")
            if k == "entity":
                eids.add(item["id"])
                if item.get("role") not in ROLES:
                    bad_role.append(item["id"])
                if item.get("compartment") not in comp_ids:
                    bad_comp.append(item["id"])
            elif k == "relation":
                if item.get("kind") not in KINDS:
                    bad_kind.append(item["id"])
                if item["source"] not in eids:
                    bad_ref.append((item["id"], "source", item["source"]))
                if item["target"] not in eids:
                    bad_ref.append((item["id"], "target", item["target"]))
    check(not bad_role, f"entity role 均在受控词表（违规: {bad_role or '无'}）")
    check(not bad_kind, f"relation kind 均在受控词表（违规: {bad_kind or '无'}）")
    check(not bad_comp, f"entity compartment id 均定义于 compartments（违规: {bad_comp or '无'}）")
    check(not bad_ref, f"relation 的 source/target 均为已定义实体（违规: {bad_ref or '无'}）")

    # 数值与事实文本核对（抽查：52/72/51/83/35/44 出现在 F2 文本）
    f2 = facts["F2"]["text"]
    f3 = facts["F3"]["text"]
    check(all(s in f2 for s in ["52%", "72%", "51%", "83%", "35%", "44%"]), "G1 数值 52/72/51/83/35/44 % 均在 F2 文本")
    check(all(s in f3 for s in ["36%", "18%", "36%", "8%", "51%", "43%"]), "S 期数值均在 F3 文本")
    check("13 months" in facts["F5"]["text"], "13 months 在 F5 文本")
    check("0, 25 or 50 μM" in facts["F4"]["text"], "0/25/50 μM 在 F4 文本")

    print()
    print("== 2) 表格 spec ↔ 事实台账 ↔ CSV 一致性 ==")
    spec_t = json.loads((HERE / "spec_table.json").read_text(encoding="utf-8"))
    facts_t_doc = json.loads((HERE / "facts_table.json").read_text(encoding="utf-8"))
    facts_t = {f["id"]: f for f in facts_t_doc["facts"]}
    used_t = set()
    for panel in spec_t.get("panels", []):
        for item in panel.get("items", []):
            for sid in item.get("sources", []):
                used_t.add(sid)
    for c in spec_t.get("charts", []):
        for sid in c.get("sources", []):
            used_t.add(sid)
    for n in spec_t.get("numbers", []):
        for sid in n.get("sources", []):
            used_t.add(sid)
    missing_t = sorted(i for i in used_t if i not in facts_t)
    check(not missing_t, f"spec_table 引用的 fact id 全部存在于 facts_table.json（缺失: {missing_t or '无'}）")

    csv_lines = [l.strip() for l in (HERE / "table_response.csv").read_text(encoding="utf-8").splitlines() if l.strip()]
    check(csv_lines[0] == "Group,Mean,SD", "CSV 表头为 Group,Mean,SD")
    groups = csv_lines[1:]
    check(len(groups) >= 4, f"CSV 至少 4 组数据（实际 {len(groups)} 组）")

    # 从 F1 解析 mean±SD 序列
    f1 = facts_t["F1"]["text"]
    pairs = re.findall(r"(\d+\.\d+)% ± (\d+\.\d+)", f1)
    check(len(pairs) == len(groups), f"F1 解析出 {len(pairs)} 组数值，与 CSV 行数 {len(groups)} 一致")
    for i, (line, (m, sd)) in enumerate(zip(groups, pairs)):
        try:
            g, cm, csd = [x.strip() for x in line.split(",")]
        except ValueError:
            check(False, f"CSV 第 {i+2} 行格式错误: {line!r}")
            continue
        check((cm, csd) == (m, sd), f"CSV 行 {g!r}: Mean={cm} SD={csd} 与 F1 解析值 {m}±{sd} 一致")
    # 组名与 F2 对应
    f2t = facts_t["F2"]["text"]
    check("MVIIA 2.5 μM rats" in f2t and "MVIIA 5 μM rats" in f2t and "MVIIA 10 μM rats" in f2t and "MVIIA 20 μM rats" in f2t,
          "F2 含全部 4 个剂量组名（顺序与 F1 数值对应）")
    # chart 表驱动字段
    chart = spec_t["charts"][0]
    check(chart.get("source_file") == "table_response.csv", "chart.source_file 指向 table_response.csv")
    check(chart.get("category_column") == "Group" and chart.get("value_column") == "Mean" and chart.get("error_column") == "SD",
          "chart 使用 Group/Mean/SD 列（表驱动，不内联数值）")
    check(not any(k in chart for k in ("values", "data", "categories")), "chart 未内联数值数组")

    print()
    print("== 3) 与论文 JATS XML 的逐字核对（可选） ==")
    if mech_xml and os.path.exists(mech_xml):
        xt = norm(xml_norm_text(mech_xml))
        bad = [s[:60] for s in sentences if s and s not in xt]
        check(not bad, f"material_mechanism.txt 全部 {len(sentences)} 句逐字出现在论文 XML（失败: {bad or '无'}）")
        badf = [fid for fid, f in facts.items() if norm(f["text"]) not in xt]
        check(not badf, f"facts_mechanism 全部 fact text 逐字出现在论文 XML（失败: {badf or '无'}）")
    else:
        print("  SKIP: 未提供 --mech-xml，跳过论文 XML 核对")
    if table_xml and os.path.exists(table_xml):
        xt2 = norm(xml_norm_text(table_xml))
        bad2 = [fid for fid, f in facts_t.items() if norm(f["text"]) not in xt2]
        check(not bad2, f"facts_table 全部 fact text 逐字出现在论文 XML（失败: {bad2 or '无'}）")
        # F1+F2 拼接 == 论文 Fig 4D 数值句
        full = f1 + " " + f2t
        check(full in xt2, "F1+F2 拼接后为论文 Fig 4D 数值句（逐字）")
    else:
        print("  SKIP: 未提供 --table-xml，跳过论文 XML 核对")

    print()
    if fails:
        print(f"结果: {len(fails)} 项失败")
        sys.exit(1)
    print("结果: 全部通过")


if __name__ == "__main__":
    main()
