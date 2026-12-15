"""figskill.stats — 从原始数值自算统计量并生成自包含图注句子（仅 stdlib math）。

为科研图表 Skill 提供 n / Welch t / Cohen's d / Mann–Whitney U / Pearson r 统计，
写入图注并与源代码注记的显著性声明对账；可复现、无随机、不依赖外部 API。
公共 API：summarize->{"n","mean","sd","sem"}；welch_t->{"t","df","p","n1","n2","mean1","mean2"}；
cohens_d->pooled-sd d（a-b 方向）；mann_whitney_u->{"u","p"}（正态近似+同分校正，注明“近似”）；
pearson_r->{"r","p","n","ci_low","ci_high"}（Fisher z 95%CI）；format_pval/format_comparison->p 与 t/U 句子；
pairwise_vs_control->每组 stat+formatted+test 名；caption_stats_sentence->{"caption","comparisons"}。
数值方法：Welch–Satterthwaite df；双侧 p 精确 p=I_{df/(df+t²)}(df/2,1/2)（t 分布两侧尾面积
标准恒等式），I_x(a,b) 规范化不完全 beta 用连分数迭代（Numerical Recipes betacf/betai，Lentz 修正）；
df>400 用自实现 erf 级数的正态尾部近似。Cohen's d 用合并 sd sqrt(((n1-1)s1²+(n2-1)s2²)/(n1+n2-2))；
Fisher z：z=atanh(r), CI=tanh(z±1.96·sqrt(1/(n-3)))；Pearson p 用 t=r·sqrt((n-2)/(1-r²))（df=n-2）。
nan/inf 一律过滤并计数到 note；样本不足/方差退化时 p=None+note，绝不抛异常。
"""
from __future__ import annotations
import math

def _clean(vals: list[float]) -> tuple[list[float], int]:
    out = [float(v) for v in vals if math.isfinite(v)]
    return out, len(vals) - len(out)

def _mean(xs: list[float]) -> float: return math.fsum(xs) / len(xs)

def _var(xs: list[float], m: float) -> float:
    return math.fsum((x - m) * (x - m) for x in xs) / (len(xs) - 1.0)

def summarize(vals: list[float]) -> dict:
    """{"n","mean","sd","sem"}；nan/inf 忽略记入 note；n<1 返回 {"n":0}。"""
    xs, dropped = _clean(vals)
    if len(xs) == 0:
        return {"n": 0, **({"note": f"excluded {dropped} non-finite value(s)"} if dropped else {})}
    m = _mean(xs); n = len(xs)
    sd = math.sqrt(math.fsum((x - m) ** 2 for x in xs) / (n - 1.0)) if n > 1 else None
    out = {"n": n, "mean": m, "sd": sd, "sem": sd / math.sqrt(n) if sd is not None else None,
           **({"note": f"excluded {dropped} non-finite value(s)"} if dropped else {})}
    return out

def _erf(x: float) -> float:  # 自实现：|x|<=3.9 Taylor 级数；x>3.9 erfc 渐近展开
    if x < 0.0: return -_erf(-x)
    if x > 3.9:
        x2 = x * x; s = term = prev = 1.0
        for k in range(1, 80):
            term = -term * (2.0 * k - 1.0) / (2.0 * x2)
            if abs(term) >= abs(prev): break
            s += term; prev = term
        return 1.0 - math.exp(-x2) / (x * math.sqrt(math.pi)) * s
    s = term = x
    for k in range(1, 200):
        term *= -(x * x * (2.0 * k - 1.0)) / (k * (2.0 * k + 1.0))
        s += term
        if abs(term) <= 1e-15 * abs(s): break
    return 2.0 / math.sqrt(math.pi) * s

def _normal_twosided_p(z: float) -> float: return 1.0 - _erf(abs(z) / math.sqrt(2.0))

def _betacf(a: float, b: float, x: float, itmax: int = 300, eps: float = 3e-12) -> float:
    # 规范化不完全 beta 的连分数（Numerical Recipes betacf；Lentz 修正）
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c = 1.0; d = 1e-30 if abs(1.0 - qab * x / qap) < 1e-30 else 1.0 - qab * x / qap
    h = d = 1.0 / d
    for m in range(1, itmax + 1):
        m2 = 2.0 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2)); d = 1.0 + aa * d; c = 1.0 + aa / c
        d = 1e-30 if abs(d) < 1e-30 else d; c = 1e-30 if abs(c) < 1e-30 else c
        h *= (d := 1.0 / d) * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2)); d = 1.0 + aa * d; c = 1.0 + aa / c
        d = 1e-30 if abs(d) < 1e-30 else d; c = 1e-30 if abs(c) < 1e-30 else c
        delta = (d := 1.0 / d) * c; h *= delta
        if abs(delta - 1.0) < eps: break
    return h

def _ibeta(a: float, b: float, x: float) -> float:
    x = min(1.0, max(0.0, x))
    if not 0.0 < x < 1.0: return x
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x))
    if x < (a + 1.0) / (a + b + 2.0): return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b

def _t_twosided_p(t: float, df: float) -> float:
    tt = abs(t)
    if df is None or not math.isfinite(df) or df > 400.0 or not math.isfinite(tt):
        return _normal_twosided_p(tt) if math.isfinite(tt) else 0.0
    return _ibeta(df / 2.0, 0.5, df / (df + tt * tt))

def welch_t(a: list[float], b: list[float]) -> dict:
    """Welch t {"t","df","p","n1","n2","mean1","mean2"}；p 双侧精确 p=I_{df/(df+t²)}(df/2,1/2)（不完全 beta 连分数）；df>400 正态尾部近似；n<2/方差退化 p=None+note。"""
    x, dx = _clean(a); y, dy = _clean(b)
    n1, n2 = len(x), len(y); m1, m2 = (_mean(x) if n1 else None), (_mean(y) if n2 else None)
    note = [f"excluded {dx + dy} non-finite value(s)"] if dx or dy else []
    bad = {"t": None, "df": None, "p": None, "n1": n1, "n2": n2, "mean1": m1, "mean2": m2}
    if n1 < 2 or n2 < 2:
        bad["note"] = "; ".join(note + [f"need n>=2 (n1={n1}, n2={n2})"]); return bad
    v1, v2 = _var(x, m1), _var(y, m2)
    if v1 == 0.0 and v2 == 0.0:
        bad["note"] = "; ".join(note + ["degenerate: zero within-group variance"]); return bad
    se2 = v1 / n1 + v2 / n2; t = (m1 - m2) / math.sqrt(se2)
    df = se2 * se2 / ((v1 / n1) ** 2 / (n1 - 1.0) + (v2 / n2) ** 2 / (n2 - 1.0))
    return {"t": t, "df": df, "p": _t_twosided_p(t, df), "n1": n1, "n2": n2, "mean1": m1, "mean2": m2,
            **({"note": "; ".join(note)} if note else {})}

def cohens_d(a: list[float], b: list[float]) -> float | None:
    """Cohen's d=(m1-m2)/合并 sd；n<2 或合并方差 0 时 None（nan/inf 静默过滤）。"""
    x, _ = _clean(a); y, _ = _clean(b); n1, n2 = len(x), len(y)
    if n1 < 2 or n2 < 2: return None
    m1, m2 = _mean(x), _mean(y)
    sp = math.sqrt(((n1 - 1.0) * _var(x, m1) + (n2 - 1.0) * _var(y, m2)) / (n1 + n2 - 2.0))
    if sp == 0.0: return None
    return (m1 - m2) / sp

def mann_whitney_u(a: list[float], b: list[float]) -> dict:
    """Mann–Whitney U {"u","p"}：正态近似+连续性校正+同分校正（note 注明"近似"）；u=min(U1,U2) 对称形式；n<4/完全同分 p=None+note。"""
    x, dx = _clean(a); y, dy = _clean(b); n1, n2 = len(x), len(y)
    sup = [f"excluded {dx + dy} non-finite value(s)"] if dx or dy else []
    if n1 < 4 or n2 < 4:
        sup.append(f"need n>=4 in both groups (n1={n1}, n2={n2})"); return {"u": None, "p": None, "note": "; ".join(sup)}
    N = len(seq := sorted(x + y))
    rank, ties = {}, {}
    for v in dict.fromkeys(seq):                              # 同分取平均秩
        j = seq.index(v); k = N - 1 - seq[::-1].index(v)
        if k > j: ties[v] = k - j + 1
        rank[v] = (j + k) / 2.0 + 1.0
    r1 = math.fsum(rank[v] for v in x); r2 = math.fsum(rank[v] for v in y)
    u = min(r1 - n1 * (n1 + 1.0) / 2.0, r2 - n2 * (n2 + 1.0) / 2.0)
    tsum = math.fsum(t * t * t - t for t in ties.values())
    sigma2 = (n1 * n2 / 12.0) * (N + 1.0 - tsum / (N * (N - 1.0)))
    if sigma2 <= 0.0:
        sup.append("degenerate: all observations tied"); return {"u": u, "p": None, "note": "; ".join(sup)}
    mu = n1 * n2 / 2.0
    z = 0.0 if u == mu else (u - mu + (0.5 if u < mu else -0.5)) / math.sqrt(sigma2)
    sup.append("normal approximation (continuity + tie correction)")
    return {"u": u, "p": _normal_twosided_p(z), "note": "; ".join(sup)}

def pearson_r(x: list[float], y: list[float]) -> dict:
    """Pearson r + Fisher z 95%CI {"r","p","n","ci_low","ci_high"}；p 用 t 近似(df=n-2)；z=atanh(r), CI=tanh(z±1.96·sqrt(1/(n-3)))；n<3/常数变量 r,p,CI=None+note。"""
    sup = [f"length mismatch (x={len(x)}, y={len(y)})"] if len(x) != len(y) else []
    pairs = [(float(xi), float(yi)) for xi, yi in zip(x, y) if math.isfinite(xi) and math.isfinite(yi)]
    if (dropped := min(len(x), len(y)) - len(pairs)): sup.append(f"excluded {dropped} non-finite pair(s)")
    n = len(pairs)
    null = {"r": None, "p": None, "n": n, "ci_low": None, "ci_high": None}
    if n < 3: return null | {"note": "; ".join(sup + [f"need n>=3 (n={n})"])}
    mx = math.fsum(xi for xi, _ in pairs) / n; my = math.fsum(yi for _, yi in pairs) / n
    sxx = math.fsum((xi - mx) ** 2 for xi, _ in pairs); syy = math.fsum((yi - my) ** 2 for _, yi in pairs)
    if sxx == 0.0 or syy == 0.0: return null | {"note": "; ".join(sup + ["degenerate: constant variable"])}
    r = min(1.0, max(-1.0, math.fsum((xi - mx) * (yi - my) for xi, yi in pairs) / math.sqrt(sxx * syy)))
    if abs(r) >= 1.0:
        p = 0.0; lo = hi = math.copysign(1.0, r)
    else:
        p = _t_twosided_p(math.copysign(math.sqrt(r * r * (n - 2.0) / (1.0 - r * r)), r), n - 2.0)
        z, se = math.atanh(r), math.sqrt(1.0 / (n - 3.0))
        lo, hi = math.tanh(z - 1.96 * se), math.tanh(z + 1.96 * se)
    return {"r": r, "p": p, "n": n, "ci_low": lo, "ci_high": hi,
            **({"note": "; ".join(sup)} if sup else {})}

def format_pval(p: float | None) -> str:
    """p<0.001 -> "p < 0.001"；None 或 p>=0.05 -> "p = n.s."；否则 "p = 0.0062"。"""
    if p is None or p >= 0.05: return "p = n.s."
    if p < 0.001: return "p < 0.001"
    return f"p = {p:.4f}"

def format_comparison(stat: dict, test: str) -> str:
    """图注句：welch "t(9.8) = 3.45, p = ..."；mwu "Mann–Whitney U = 12, p = ..."。"""
    p = format_pval(stat.get("p")); d = stat.get("d")
    if test == "welch":
        t, df = stat.get("t"), stat.get("df")
        s = f"t({df:.1f}) = {t:.2f}, {p}" if (t is not None and df is not None) else f"Welch t: {p}"
    elif test == "mwu":
        u = stat.get("u")
        s = f"Mann–Whitney U = {u:g}, {p}" if u is not None else f"Mann–Whitney U = n.a., {p}"
    else: raise ValueError(f"unknown test {test!r}; expected 'welch' or 'mwu'")
    return s + (f", Cohen's d = {d:.1f}" if d is not None else "")

def _has_outlier(xs: list[float]) -> bool:
    if len(xs) < 2: return False
    m = _mean(xs); sd = math.sqrt(math.fsum((v - m) ** 2 for v in xs) / (len(xs) - 1.0)); return sd != 0.0 and any(abs((v - m) / sd) > 3.5 for v in xs)

def pairwise_vs_control(series: dict[str, list[float]], control: str,
                        test: str = "auto") -> list[dict]:
    """每组完整结果 {..stat,"group","test","formatted"}；control 键必须存在；test="auto"：任一组清洗后 n<6 或含离群（|z|>3.5）选 mwu，否则 welch。"""
    if control not in series: raise ValueError(f"control key {control!r} not found in series")
    if test not in ("auto", "welch", "mwu"):
        raise ValueError(f"unknown test {test!r}; expected 'auto', 'welch' or 'mwu'")
    ctrl, _ = _clean(series[control])
    out = []
    for name, vals in series.items():
        if name == control: continue
        g, _ = _clean(vals)
        chosen = "mwu" if (test == "auto" and (len(ctrl) < 6 or len(g) < 6
                          or _has_outlier(ctrl) or _has_outlier(g))) else test
        if chosen == "auto": chosen = "welch"
        stat = welch_t(g, ctrl) if chosen == "welch" else mann_whitney_u(g, ctrl)
        stat.update(d=cohens_d(g, ctrl), group=name, test=chosen)
        stat["formatted"] = format_comparison(stat, chosen)
        out.append(stat)
    return out

def caption_stats_sentence(series: dict[str, list[float]], control: str | None = None) -> dict:
    """{"caption","comparisons"}：n 描述 + 对照组逐对结果；无对照只写 n/mean±sem。"""
    if not series: return {"caption": "(no data)", "comparisons": []}
    if control is not None and control not in series: raise ValueError(f"control key {control!r} not found in series")
    desc = []
    for name, vals in series.items():
        s = summarize(vals)
        if s["n"] > 1: desc.append(f"{name}: n = {s['n']}, mean ± sem = {s['mean']:.2f} ± {s['sem']:.3f}")
        elif s["n"] == 1: desc.append(f"{name}: n = 1, mean = {s['mean']:.2f}")
        else: desc.append(f"{name}: n = 0")
    if control is None: return {"caption": "; ".join(desc) + ".", "comparisons": []}
    comps = pairwise_vs_control(series, control)
    cmp = "; ".join(f"{c['group']} vs {control}: {c['formatted']}" for c in comps) if comps else "no other group"
    return {"caption": "; ".join(desc) + f". vs control {control}: {cmp}.", "comparisons": comps}

if __name__ == "__main__":  # 自检：正态偏移两组/含同分组/n=1 退化组 + 无对照调用；边界不抛异常。
    ctrl = [10.0 + i for i in range(8)]                     # mean=13.5
    shift = [v + 2.0 for v in ctrl]                         # 等方差 +2 偏移
    series = {"ctrl": ctrl, "shift": shift,
              "tied": [1.0, 1.0, 1.0, 2.0, 2.0, 3.0, 3.0, 3.0, 3.0], "tiny": [7.0]}

    assert (s := summarize(ctrl))["n"] == 8 and abs(s["mean"] - 13.5) < 1e-12 and s["sd"] > 0 and s["sem"] > 0
    assert summarize([])["n"] == 0 and summarize([1.0, float("nan"), 2.0, float("inf")])["n"] == 2
    # 精确 p 锚定：t 表 df=10 双侧 0.05；t=0 -> p=1（恒等式未翻倍）；自实现 erf/正态锚定。
    assert abs(_t_twosided_p(2.228138852, 10.0) - 0.05) < 5e-4 and abs(_t_twosided_p(0.0, 10.0) - 1.0) < 1e-12
    assert _erf(0.0) == 0.0 and abs(_erf(1.0) - 0.8427007929) < 1e-9 and _erf(-2.0) == -_erf(2.0)
    assert 1e-13 > 1.0 - _erf(5.5) > 0.0 and abs(_normal_twosided_p(1.959964) - 0.05) < 1e-4

    w = welch_t(shift, ctrl); assert abs(w["t"] - 2.0 / math.sqrt(1.5)) < 1e-12 and abs(w["df"] - 14.0) < 1e-9
    assert 0.0 < w["p"] < 1.0 and w["mean1"] - w["mean2"] == 2.0
    d = cohens_d(shift, ctrl); assert d is not None and d > 0 and abs(d - 2.0 / math.sqrt(6.0)) < 1e-12  # d 符号正确
    assert cohens_d([1.0], ctrl) is None and welch_t(ctrl, ctrl)["p"] == 1.0
    assert welch_t([5.0] * 4, [5.0] * 4)["p"] is None and welch_t(series["tiny"], ctrl)["p"] is None

    m = mann_whitney_u([1.0, 2.0, 3.0, 4.0, 5.0], [2.0, 3.0, 4.0, 5.0, 6.0])
    assert m["u"] == 8.0 and 0.30 < m["p"] < 0.50 and "approximation" in m["note"]
    assert mann_whitney_u([1.0, 2.0, 3.0], [4.0, 5.0, 6.0])["p"] is None and mann_whitney_u([2.0] * 5, [2.0] * 5)["p"] is None

    pr = pearson_r(ctrl, [2.0 * v for v in ctrl]); assert pr["r"] == 1.0 and pr["p"] == 0.0 and pr["ci_low"] == pr["ci_high"] == 1.0
    pr2 = pearson_r(ctrl, [2.1, 3.9, 6.1, 7.9, 10.1, 12.1, 14.1, 15.9])
    assert 0.999 < pr2["r"] <= 1.0 and pr2["p"] is not None and pr2["p"] < 0.001 and -1.0 <= pr2["ci_low"] < pr2["ci_high"] <= 1.0
    assert pearson_r([1.0, 2.0], [1.0, 2.0])["p"] is None and pearson_r([1.0] * 5, [1.0, 2.0, 3.0, 4.0, 5.0])["r"] is None

    assert format_pval(None) == "p = n.s." and format_pval(0.05) == "p = n.s." and format_pval(0.0005) == "p < 0.001" and format_pval(0.0062) == "p = 0.0062"
    fw = format_comparison({**w, "d": d}, "welch"); assert "t(14.0) = 1.63" in fw and "p = " in fw and "Cohen's d = 0.8" in fw
    assert format_comparison({"u": 12.0, "p": 0.042, "d": 1.8}, "mwu") == "Mann–Whitney U = 12, p = 0.0420, Cohen's d = 1.8"

    series["odd"] = [0.0] * 14 + [100.0]                      # |z|>3.5 -> auto 选 mwu
    by = {c["group"]: c for c in pairwise_vs_control(series, "ctrl")}
    assert len(by) == 4 and by["shift"]["test"] == "welch" and by["tied"]["test"] == "welch"
    assert by["shift"]["formatted"].startswith("t(") and "Cohen's d" in by["shift"]["formatted"]
    assert by["tiny"]["test"] == "mwu" and by["tiny"]["p"] is None and by["odd"]["test"] == "mwu" and by["odd"]["formatted"].startswith("Mann–Whitney U")
    try:
        pairwise_vs_control(series, "nope")
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError for missing control key")
    cap = caption_stats_sentence(series, "ctrl")
    assert "n = 8" in cap["caption"] and "vs control ctrl" in cap["caption"] and len(cap["comparisons"]) == 4
    cap2 = caption_stats_sentence(series, None); assert cap2["comparisons"] == [] and "mean ± sem" in cap2["caption"] and caption_stats_sentence({})["comparisons"] == []
    print("stats smoke: OK")