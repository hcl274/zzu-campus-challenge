#!/usr/bin/env python3
"""Direction-audit regression corpus (iteration-4 fixes).

Locks in the sentence patterns that iteration 3 mis-flipped or wrongly greyed
on real-paper prose. Each case: declared src->dst + type, a verbatim quote,
and the expected post-audit (src, dst, type, status). A failure here means the
audit either rewrote a correct relation or kept a wrong direction.

Abstract A/B-style labels only; no formal answers, toolchain behaviour only.
"""
import json
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "submission", "src")
sys.path.insert(0, SRC)

import extract  # noqa: E402
from model import new_relation  # noqa: E402

LABELS = {
    "grb2": "GRB2", "sos": "SOS", "jak1": "JAK1", "stat1": "STAT1", "ras": "RAS",
    "erk": "ERK1/2", "ikk": "IKK complex", "nfkb": "NF-κB", "akt": "AKT",
    "mtor": "mTOR", "smad7": "Smad7", "tgfb": "TGF-β receptor", "ikba": "IκBα",
    "tnf": "TNF-α", "egf": "EGF", "egfr": "EGFR", "a": "A", "b": "B", "elk1": "ELK1",
}

CASES = [
    # name, declared(src,dst,type), quote, expected(src,dst,type,status)
    ("recruit-passive", ("grb2", "sos", "recruits"),
     "SOS is recruited to the receptor by GRB2", ("grb2", "sos", "recruits", "verified")),
    ("nominal-phos", ("jak1", "stat1", "phosphorylates"),
     "Phosphorylation of STAT1 by JAK1 induces dimerization", ("jak1", "stat1", "phosphorylates", "verified")),
    ("nominal-phos-flip", ("stat1", "jak1", "phosphorylates"),
     "Phosphorylation of STAT1 by JAK1 induces dimerization", ("jak1", "stat1", "phosphorylates", "corrected")),
    ("cells-lacking", ("ras", "erk", "activates"),
     "ERK activation is impaired in cells lacking RAS", ("ras", "erk", "activates", "verified")),
    ("inhof-blocks", ("ikk", "nfkb", "activates"),
     "Inhibition of IKK blocks NF-κB nuclear translocation", ("ikk", "nfkb", "activates", "verified")),
    ("lof-ikk1", ("ikk", "nfkb", "activates"),
     "Knockdown of IKK1 markedly reduces NF-κB activation", ("ikk", "nfkb", "activates", "verified")),
    ("compound-adj", ("akt", "mtor", "activates"),
     "Akt-mediated phosphorylation of TSC2 relieves its inhibition of mTOR",
     ("akt", "mtor", "activates", "verified")),
    ("neg-adv", ("smad7", "tgfb", "inhibits"),
     "Smad7 negatively regulates the TGF-β receptor", ("smad7", "tgfb", "inhibits", "verified")),
    ("releases", ("ikba", "nfkb", "activates"),
     "Degradation of IκBα releases NF-κB", ("ikba", "nfkb", "activates", "unverified")),
    ("activation-of", ("tnf", "nfkb", "activates"),
     "The activation of NF-κB by TNF-α induces IKK", ("tnf", "nfkb", "activates", "verified")),
    ("this-binding", ("egf", "egfr", "activates"),
     "This binding activates the receptor tyrosine kinase", ("egf", "egfr", "activates", "not_in_quote")),
    ("cn-depends", ("a", "b", "activates"),
     "B 的激活依赖于 A", ("a", "b", "activates", "verified")),
    ("cn-depends-rev", ("b", "a", "activates"),
     "B 的激活依赖于 A", ("a", "b", "activates", "corrected")),
    ("cn-lof-up", ("a", "b", "activates"),
     "敲除 A 后 B 表达明显升高", ("a", "b", "inhibits", "corrected")),
    ("cn-lof-down", ("a", "b", "inhibits"),
     "敲除 A 后 B 表达明显下调", ("a", "b", "activates", "corrected")),
    ("cn-lof-down2", ("a", "b", "inhibits"),
     "A 缺失后 B 表达明显降低", ("a", "b", "activates", "corrected")),
    ("cn-lof-up2", ("a", "b", "activates"),
     "A 缺失后 B 表达明显增加", ("a", "b", "inhibits", "corrected")),
    ("cn-passive", ("a", "b", "inhibits"),
     "A 被 B 磷酸化", ("b", "a", "phosphorylates", "corrected")),
    ("passive", ("a", "b", "activates"), "A is activated by B",
     ("b", "a", "activates", "corrected")),
    ("active-mismatch", ("a", "b", "inhibits"), "A activates B",
     ("a", "b", "activates", "corrected")),
    ("lof-neg", ("a", "b", "inhibits"), "Loss of A reduces B",
     ("a", "b", "activates", "corrected")),
    ("downstream", ("a", "b", "activates"), "B acts downstream of A",
     ("a", "b", "activates", "verified")),
    ("move-transloc", ("erk", "elk1", "translocates"),
     "ERK1/2 translocates to the nucleus and phosphorylates ELK1",
     ("erk", "elk1", "translocates", "verified")),
    ("move-secret", ("a", "b", "secretes"), "A secretes B",
     ("a", "b", "secretes", "verified")),
    ("move-convert", ("a", "b", "converts"), "A converts B into C",
     ("a", "b", "converts", "verified")),
    ("cn-move", ("a", "b", "recruits"), "A 将 B 募集至细胞膜",
     ("a", "b", "recruits", "verified")),
    ("cn-bind", ("a", "b", "binds"), "A 与 B 结合", ("a", "b", "binds", "verified")),
    ("cn-transloc", ("a", "b", "translocates"), "A 将 B 转运入核",
     ("a", "b", "translocates", "verified")),
    # ---- iteration-6 additions: intervention statements must be read as a
    # double negative (iteration 5 rewrote these arrows to the opposite sign) ----
    ("interv-inhibitor", ("ras", "erk", "activates"), "RAS inhibition attenuates ERK phosphorylation",
     ("ras", "erk", "activates", "verified")),
    ("interv-inhibitor-2", ("grb2", "sos", "activates"), "GRB2 inhibitor blocks SOS recruitment",
     ("grb2", "sos", "activates", "verified")),
    ("interv-knockout", ("ikk", "nfkb", "activates"), "IKKβ knockout abolishes NF-κB activation",
     ("ikk", "nfkb", "activates", "verified")),
    ("interv-loss-positive", ("akt", "mtor", "inhibits"), "Loss of AKT enhances mTORC1 activation",
     ("akt", "mtor", "inhibits", "verified")),
    ("interv-wrong-decl", ("ras", "erk", "inhibits"), "RAS inhibition attenuates ERK phosphorylation",
     ("ras", "erk", "activates", "corrected")),
    ("requires-event", ("ikk", "nfkb", "activates"), "NF-κB activation requires IKK",
     ("ikk", "nfkb", "activates", "verified")),
]


def main():
    fails = 0
    rows = []
    for name, (s, t, ty), quote, (es, et, ety, est) in CASES:
        entities = [{"id": s, "label": LABELS[s]}, {"id": t, "label": LABELS[t]}]
        r = new_relation("r", s, t, ty, sources=[{"locator": "m", "quote": quote}])
        extract.audit_relations([r], entities)
        a = r["audit"]
        got = (r["source"], r["target"], r["type"], a["status"])
        ok = got == (es, et, ety, est)
        rows.append({"case": name, "ok": ok, "got": list(got),
                     "expected": list((es, et, ety, est)), "note": a.get("note")})
        if not ok:
            fails += 1
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    if fails:
        print(f"CORPUS FAILURES: {fails}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
