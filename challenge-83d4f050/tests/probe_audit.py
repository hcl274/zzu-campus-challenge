#!/usr/bin/env python3
"""Probe: independent paper-prose sentences through the current direction auditor.

Prints (case, declared, audit status, applied src->dst type, applied?) so a
mis-correction or an unnecessary grey edge is visible at a glance.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "submission", "src"))
import extract  # noqa: E402

# (name, src_label, dst_label, declared_type, quote, truth_src, truth_dst, truth_type)
CASES = [
    # ---- iteration-3 autopsy patterns (must be safe now) ----
    ("p01 this-binding", "EGF", "EGFR", "activates",
     "This binding activates the receptor tyrosine kinase", "EGF", "EGFR", "activates"),
    ("p02 recruit-passive", "GRB2", "SOS", "recruits",
     "SOS is recruited to the receptor by GRB2", "GRB2", "SOS", "recruits"),
    ("p03 nominal-by", "JAK1", "STAT1", "phosphorylates",
     "Phosphorylation of STAT1 by JAK1 induces dimerization", "JAK1", "STAT1", "phosphorylates"),
    ("p04 cells-lacking", "RAS", "ERK1/2", "activates",
     "ERK activation is impaired in cells lacking RAS", "RAS", "ERK1/2", "activates"),
    ("p05 inhib-of", "IKK complex", "NF-κB", "activates",
     "Inhibition of IKK blocks NF-κB nuclear translocation", "IKK complex", "NF-κB", "activates"),
    ("p06 knockdown", "IKK complex", "NF-κB", "activates",
     "Knockdown of IKK1 markedly reduces NF-κB activation", "IKK complex", "NF-κB", "activates"),
    ("p07 compound-adj", "AKT", "mTOR", "activates",
     "Akt-mediated phosphorylation of TSC2 relieves its inhibition of mTOR", "AKT", "mTOR", "activates"),
    ("p08 neg-adv", "Smad7", "TGF-β receptor", "inhibits",
     "Smad7 negatively regulates the TGF-β receptor", "Smad7", "TGF-β receptor", "inhibits"),
    ("p09 releases", "IκBα", "NF-κB", "activates",
     "Degradation of IκBα releases NF-κB", "IκBα", "NF-κB", "activates"),
    ("p10 activation-of", "TNF-α", "NF-κB", "activates",
     "The activation of NF-κB by TNF-α induces IKK", "TNF-α", "NF-κB", "activates"),
    ("p11 cn-depends", "A", "B", "activates", "B 的激活依赖于 A", "A", "B", "activates"),
    ("p12 cn-lof-up", "A", "B", "activates", "敲除 A 后 B 表达明显升高", "A", "B", "inhibits"),
    ("p13 targeted-degradation", "proteasome", "IκBα", "degrades",
     "It is then targeted for proteasomal degradation", "proteasome", "IκBα", "degrades"),
    ("p14 cn-knockout-up", "A", "B", "activates", "敲除 A 后 B 表达明显升高。", "A", "B", "inhibits"),
    # ---- new paper-prose probes ----
    ("n01 direct", "TNF-α", "NF-κB", "activates",
     "TNF-α activates NF-κB through the IKK complex", "TNF-α", "NF-κB", "activates"),
    ("n02 mek-inhibitor", "MEK1/2", "ERK1/2", "activates",
     "MEK inhibition blocks ERK activation", "MEK1/2", "ERK1/2", "activates"),
    ("n03 pik3ca-inhibitor", "PI3K", "AKT", "activates",
     "PI3K inhibitor suppresses AKT phosphorylation", "PI3K", "AKT", "activates"),
    ("n04 ras-inhibitor", "RAS", "ERK1/2", "activates",
     "RAS inhibition attenuates ERK phosphorylation", "RAS", "ERK1/2", "activates"),
    ("n05 pten-loss", "PTEN", "AKT", "inhibits",
     "Loss of PTEN enhances AKT activation", "PTEN", "AKT", "inhibits"),
    ("n06 ikk-knockout", "IKK complex", "NF-κB", "activates",
     "IKKβ knockout abolishes NF-κB activation", "IKK complex", "NF-κB", "activates"),
    ("n07 silencing", "IKK complex", "NF-κB", "activates",
     "Silencing of IKK1 reduces NF-κB activation", "IKK complex", "NF-κB", "activates"),
    ("n08 ikk-phos", "IKK complex", "IκBα", "phosphorylates",
     "IKK phosphorylates IκBα, targeting it for degradation", "IKK complex", "IκBα", "phosphorylates"),
    ("n09 passive-phos", "IKK complex", "IκBα", "phosphorylates",
     "IκBα is phosphorylated by IKK", "IKK complex", "IκBα", "phosphorylates"),
    ("n10 passive-phos-wrongdecl", "IκBα", "IKK complex", "phosphorylates",
     "IκBα is phosphorylated by IKK", "IKK complex", "IκBα", "phosphorylates"),
    ("n11 receptor-ligand", "EGF", "EGFR", "binds",
     "EGF binds to the extracellular domain of EGFR", "EGF", "EGFR", "binds"),
    ("n12 binds-passive", "EGFR", "EGF", "binds",
     "EGF is bound by EGFR with high affinity", "EGFR", "EGF", "binds"),
    ("n13 translocation", "NF-κB", "nucleus", "translocates",
     "NF-κB translocates to the nucleus", "NF-κB", "nucleus", "translocates"),
    ("n14 recruits-active", "GRB2", "SOS", "recruits",
     "GRB2 recruits SOS to the plasma membrane", "GRB2", "SOS", "recruits"),
    ("n15 ubiquitin", "SCF complex", "IκBα", "ubiquitinates",
     "The SCF complex ubiquitinates IκBα", "SCF complex", "IκBα", "ubiquitinates"),
    ("n16 double-neg-wrong", "IKK complex", "NF-κB", "inhibits",
     "Inhibition of IKK blocks NF-κB nuclear translocation", "IKK complex", "NF-κB", "activates"),
    ("n17 feedback", "Smad7", "TGF-β receptor", "inhibits",
     "Smad7 negatively regulates the TGF-β receptor", "Smad7", "TGF-β receptor", "inhibits"),
    ("n18 ambiguous", "GSK3", "β-catenin", "regulates",
     "GSK3 regulates β-catenin stability", "GSK3", "β-catenin", "regulates"),
    ("n19 cn-direct", "A", "B", "activates", "A 促进 B 的活化", "A", "B", "activates"),
    ("n20 cn-inhibit", "A", "B", "inhibits", "A 抑制 B 的表达", "A", "B", "inhibits"),
    ("n21 cn-passive", "A", "B", "phosphorylates", "B 被 A 磷酸化", "A", "B", "phosphorylates"),
    ("n22 cn-passive-wrong", "B", "A", "phosphorylates", "B 被 A 磷酸化", "A", "B", "phosphorylates"),
    ("n23 ligand-induced", "EGF", "EGFR", "activates",
     "EGF stimulation induces EGFR autophosphorylation", "EGF", "EGFR", "phosphorylates"),
    ("n24 paracrine", "IL-1β", "IL-1R", "binds",
     "IL-1β binds to IL-1R on the cell surface", "IL-1β", "IL-1R", "binds"),
    ("n25 nuclear-import", "importin", "NF-κB", "translocates",
     "Importin carries NF-κB into the nucleus", "importin", "NF-κB", "translocates"),
    ("n26 degrades-active", "proteasome", "IκBα", "degrades",
     "The proteasome degrades IκBα", "proteasome", "IκBα", "degrades"),
    ("n27 cleavage", "caspase-8", " Bid", "cleaves",
     "Caspase-8 cleaves Bid at Asp59", "caspase-8", "Bid", "cleaves"),
    ("n28 sec", "macrophage", "TNF-α", "secretes",
     "Macrophages secrete TNF-α", "macrophage", "TNF-α", "secretes"),
    ("n29 converts", "MMP9", "pro-MMP9", "converts",
     "MMP9 converts pro-MMP9 to MMP9", "MMP9", "pro-MMP9", "converts"),
    ("n30 negative-reg", "A20", "NF-κB", "inhibits",
     "A20 negatively regulates NF-κB signalling", "A20", "NF-κB", "inhibits"),
    ("n31 one-endpoint-pronoun", "EGF", "EGFR", "activates",
     "It activates the receptor", "EGF", "EGFR", "activates"),
    ("n32 target-first", "IKK complex", "NF-κB", "activates",
     "NF-κB activation requires IKK", "IKK complex", "NF-κB", "activates"),
    ("n33 requires-passive", "IKK complex", "NF-κB", "activates",
     "IKK is required for NF-κB activation", "IKK complex", "NF-κB", "activates"),
    ("n34 enhances-lof", "PTEN", "AKT", "inhibits",
     "PTEN deficiency increases AKT phosphorylation", "PTEN", "AKT", "inhibits"),
    ("n35 expression-wrongtype", "TNF-α", "NF-κB", "phosphorylates",
     "TNF-α activates NF-κB", "TNF-α", "NF-κB", "activates"),
    ("n36 cn-binding", "A", "B", "binds", "A 与 B 结合", "A", "B", "binds"),
    ("n37 cn-transport", "A", "B", "translocates", "A 将 B 转运入核", "A", "B", "translocates"),
    ("n38 cn-inhibit-rev", "B", "A", "inhibits", "A 抑制 B", "A", "B", "inhibits"),
    ("n39 adverb-after", "A20", "NF-κB", "inhibits",
     "A20 inhibits NF-κB signalling", "A20", "NF-κB", "inhibits"),
    ("n40 akt-mtor", "AKT", "mTOR", "activates",
     "Akt activates mTORC1 through TSC2", "AKT", "mTOR", "activates"),
]

ENTS = {}


def main():
    rows, bad, grey = [], [], []
    for name, src, dst, rtype, quote, t_src, t_dst, t_type in CASES:
        ents = [{"id": "s", "label": src, "category": "protein"},
                {"id": "t", "label": dst, "category": "protein"}]
        rels = [{"id": "r", "source": "s", "target": "t", "type": rtype,
                 "sources": [{"locator": "p1", "quote": quote}]}]
        issues = extract.audit_relations(rels, ents)
        r = rels[0]
        applied = (r["source"], r["target"], r["type"])
        st = r["audit"]["status"]
        # declared == truth means any applied change is a mis-correction
        declared_ok = (src == t_src and dst == t_dst and rtype == t_type)
        changed = applied != ("s", "t", rtype)
        if st == "no_quote":
            grey.append(name)
        if declared_ok and changed:
            bad.append((name, rtype, st, applied, r["audit"]["note"]))
        rows.append({"case": name, "declared": f"{src}->{dst} {rtype}",
                     "status": st, "applied": f"{applied[0]}->{applied[1]} {applied[2]}",
                     "declared_ok": declared_ok, "changed": changed,
                     "note": r["audit"]["note"][:70]})
    print(json.dumps(rows, ensure_ascii=False, indent=1))
    print("\nGREY(no_quote):", grey)
    print("MIS-CORRECTED:", len(bad))
    for b in bad:
        print("  ", b)
    print("TOTAL", len(CASES), "MIS", len(bad), f"{100*len(bad)/len(CASES):.1f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
