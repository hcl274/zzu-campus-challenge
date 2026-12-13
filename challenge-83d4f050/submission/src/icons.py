# -*- coding: utf-8 -*-
"""生物图标库 + WCAG 对比度工具（生物机制与通路图绘制 Skill 的独立模块）。

只依赖 Python 标准库（math / re），不 import 任何第三方包；全部函数对相同
输入给出相同输出（确定性）。

图标采用生物学通用示意画法，坐标全部定义在单位方 [0,1]x[0,1] 内（y 轴向
下的 SVG 约定）：
  cell           外圈 + 内圈（核）
  nucleus        外圈 + 内虚线圆 + 核仁
  mitochondrion  胶囊 + 内膜嵴
  receptor       胞外域 + 跨膜螺旋 + 胞内尾
  channel        两竖条 + 孔道圆点
  dna            双螺旋 + 碱基对横线
  rna            单链波浪线 + 短突
  antibody       Y 形
  virus          棘突圆 + 核心
  molecule       六元环 + 交替双键
  protein        平滑圆泡
  peptide        折线 + 圆珠

所有几何为本模块自行设计的示意坐标（远看可辨认即可，不追求写实）。

图元 dict 除 'k' 与坐标键外允许携带私有键 'hole'：渲染时该图元不被填充
（fill 模式下留作"镂空"细节，例如病毒核心、细胞核仁），不识别该键的消费
方忽略它即可，仅损失一点填充细节。

渲染说明：
  render_icon 把图元坐标乘 size 后平移 (x, y) 烘焙进 SVG 属性（不使用
  transform），因此输出中所有数值都可以格式化为最多 1 位小数。
"""

import math
import re

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

ICON_NAMES = [
    "cell", "nucleus", "mitochondrion", "receptor", "channel", "dna",
    "rna", "antibody", "virus", "molecule", "protein", "peptide",
]

PALETTE = {
    "cell": "#56B4E9",
    "nucleus": "#0072B2",
    "dna": "#0072B2",
    "rna": "#CC79A7",
    "receptor": "#009E73",
    "channel": "#009E73",
    "mitochondrion": "#E69F00",
    "antibody": "#0072B2",
    "virus": "#D55E00",
    "molecule": "#D55E00",
    "protein": "#CC79A7",
    "peptide": "#D55E00",
}

_TWO_PI = 2.0 * math.pi
_DASH_SEGMENTS = 12       # 核内虚线圆：短划段数
_VIRUS_SPIKES = 10        # 病毒棘突数
_LW_MIN = 0.5             # 默认线宽下限
_LW_MAX = 2.0             # 默认线宽上限

# path 'd' 分词：单字母命令或浮点数（本模块只产生 M/L/C/Z 绝对命令）
_PATH_TOKEN = re.compile(r"[MmLlCcZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


# ---------------------------------------------------------------------------
# 内部工具
# ---------------------------------------------------------------------------

def _fmt(v):
    """数值格式化为最多 1 位小数（整数不带小数点）。"""
    r = round(float(v), 1)
    if r == int(r):
        return str(int(r))
    return "%.1f" % r


def _circle_dash(cx, cy, r, n=_DASH_SEGMENTS, duty=0.6):
    """用 n 段短线段近似一个虚线圆（避免依赖 stroke-dasharray）。"""
    step = _TWO_PI / n
    prims = []
    for k in range(n):
        a0 = step * k
        a1 = a0 + step * duty
        prims.append({
            "k": "line",
            "x1": cx + r * math.cos(a0), "y1": cy + r * math.sin(a0),
            "x2": cx + r * math.cos(a1), "y2": cy + r * math.sin(a1),
        })
    return prims


def _hexagon_points(cx, cy, r):
    """六元环 6 个顶点（从 0° 起、逆时针）。"""
    return [(cx + r * math.cos(math.radians(60 * k)),
             cy + r * math.sin(math.radians(60 * k))) for k in range(6)]


# ---------------------------------------------------------------------------
# 图标图元定义（单位方坐标）
# ---------------------------------------------------------------------------

def icon_prims(name):
    """返回图标在单位方 [0,1]x[0,1]（y 向下，SVG 约定）内的图元列表。

    每个图元是 dict，含 'k'（'path'|'circle'|'rect'|'ellipse'|'line'|
    'polyline'）及该图元所需坐标键：
      path:     {'k':'path','d':'M x y L ... Z'}
      circle:   {'k':'circle','cx','cy','r'}
      rect:     {'k':'rect','x','y','w','h','rx'}   （rx 可省）
      ellipse:  {'k':'ellipse','cx','cy','rx','ry'}
      line:     {'k':'line','x1','y1','x2','y2'}
      polyline: {'k':'polyline','pts':[(x,y),...]}
    坐标一律 0..1；未知图标名抛 ValueError。
    """
    if name == "cell":
        return [
            {"k": "circle", "cx": 0.5, "cy": 0.5, "r": 0.44},
            {"k": "circle", "cx": 0.5, "cy": 0.5, "r": 0.24, "hole": True},
        ]
    if name == "nucleus":
        prims = [{"k": "circle", "cx": 0.5, "cy": 0.5, "r": 0.42}]
        prims.extend(_circle_dash(0.5, 0.5, 0.26))
        prims.append({"k": "circle", "cx": 0.63, "cy": 0.42, "r": 0.11,
                      "hole": True})
        return prims
    if name == "mitochondrion":
        return [
            {"k": "ellipse", "cx": 0.5, "cy": 0.5, "rx": 0.42, "ry": 0.24},
            {"k": "polyline",
             "pts": [(0.24, 0.44), (0.36, 0.33), (0.45, 0.44), (0.53, 0.34)]},
            {"k": "polyline",
             "pts": [(0.20, 0.50), (0.35, 0.46), (0.43, 0.52), (0.55, 0.47)]},
            {"k": "polyline",
             "pts": [(0.24, 0.56), (0.36, 0.67), (0.45, 0.56), (0.53, 0.66)]},
        ]
    if name == "receptor":
        return [
            {"k": "circle", "cx": 0.5, "cy": 0.2, "r": 0.12},
            {"k": "polyline",
             "pts": [(0.5, 0.34), (0.4, 0.40), (0.6, 0.46),
                     (0.4, 0.52), (0.6, 0.58), (0.5, 0.64)]},
            {"k": "line", "x1": 0.5, "y1": 0.66, "x2": 0.5, "y2": 0.88},
            {"k": "line", "x1": 0.5, "y1": 0.88, "x2": 0.43, "y2": 0.95},
            {"k": "line", "x1": 0.5, "y1": 0.88, "x2": 0.57, "y2": 0.95},
        ]
    if name == "channel":
        return [
            {"k": "rect", "x": 0.28, "y": 0.18, "w": 0.13, "h": 0.64,
             "rx": 0.065},
            {"k": "rect", "x": 0.59, "y": 0.18, "w": 0.13, "h": 0.64,
             "rx": 0.065},
            {"k": "circle", "cx": 0.5, "cy": 0.5, "r": 0.08},
            {"k": "circle", "cx": 0.5, "cy": 0.32, "r": 0.032},
            {"k": "circle", "cx": 0.5, "cy": 0.68, "r": 0.032},
        ]
    if name == "dna":
        pts1, pts2 = [], []
        n = 13
        for k in range(n):
            t = k / (n - 1)
            y = 0.1 + 0.8 * t
            dx = 0.22 * math.cos(3.0 * math.pi * t)
            pts1.append((0.5 + dx, y))
            pts2.append((0.5 - dx, y))
        return [
            {"k": "polyline", "pts": pts1},
            {"k": "polyline", "pts": pts2},
            {"k": "line", "x1": 0.28, "y1": 0.2333, "x2": 0.72, "y2": 0.2333},
            {"k": "line", "x1": 0.28, "y1": 0.5, "x2": 0.72, "y2": 0.5},
            {"k": "line", "x1": 0.28, "y1": 0.7667, "x2": 0.72, "y2": 0.7667},
        ]
    if name == "rna":
        pts = []
        n = 15
        for k in range(n):
            t = k / (n - 1)
            pts.append((0.5 + 0.2 * math.sin(_TWO_PI * t), 0.1 + 0.8 * t))
        return [
            {"k": "polyline", "pts": pts},
            {"k": "line", "x1": 0.42, "y1": 0.20, "x2": 0.50, "y2": 0.24},
            {"k": "line", "x1": 0.58, "y1": 0.40, "x2": 0.50, "y2": 0.44},
            {"k": "line", "x1": 0.42, "y1": 0.60, "x2": 0.50, "y2": 0.64},
            {"k": "line", "x1": 0.58, "y1": 0.80, "x2": 0.50, "y2": 0.84},
        ]
    if name == "antibody":
        return [
            {"k": "line", "x1": 0.34, "y1": 0.16, "x2": 0.48, "y2": 0.36},
            {"k": "line", "x1": 0.66, "y1": 0.16, "x2": 0.52, "y2": 0.36},
            {"k": "line", "x1": 0.5, "y1": 0.36, "x2": 0.5, "y2": 0.88},
            {"k": "circle", "cx": 0.34, "cy": 0.16, "r": 0.05},
            {"k": "circle", "cx": 0.66, "cy": 0.16, "r": 0.05},
        ]
    if name == "virus":
        prims = [
            {"k": "circle", "cx": 0.5, "cy": 0.5, "r": 0.28},
            {"k": "circle", "cx": 0.5, "cy": 0.5, "r": 0.11, "hole": True},
        ]
        for k in range(_VIRUS_SPIKES):
            a = _TWO_PI * k / _VIRUS_SPIKES
            ca, sa = math.cos(a), math.sin(a)
            prims.append({
                "k": "line",
                "x1": 0.5 + 0.28 * ca, "y1": 0.5 + 0.28 * sa,
                "x2": 0.5 + 0.44 * ca, "y2": 0.5 + 0.44 * sa,
            })
        return prims
    if name == "molecule":
        r = 0.34
        pts = _hexagon_points(0.5, 0.5, r)
        d = "M %.4f %.4f" % pts[0]
        d += "".join(" L %.4f %.4f" % p for p in pts[1:])
        d += " Z"
        prims = [{"k": "path", "d": d}]
        off = 0.06  # 双键线向环内侧平移量
        for k in (0, 2, 4):  # 交替三边画双键（芳香环示意）
            p, q = pts[k], pts[(k + 1) % 6]
            mx, my = (p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0
            nx, ny = 0.5 - mx, 0.5 - my
            nl = math.hypot(nx, ny) or 1.0
            nx, ny = nx / nl, ny / nl
            prims.append({"k": "line",
                          "x1": p[0] + nx * off, "y1": p[1] + ny * off,
                          "x2": q[0] + nx * off, "y2": q[1] + ny * off})
        return prims
    if name == "protein":
        return [{"k": "path",
                 "d": "M 0.82 0.5 "
                      "C 0.85 0.68 0.68 0.86 0.5 0.84 "
                      "C 0.32 0.9 0.16 0.72 0.2 0.5 "
                      "C 0.12 0.3 0.3 0.12 0.5 0.16 "
                      "C 0.68 0.1 0.86 0.3 0.82 0.5 Z"}]
    if name == "peptide":
        pts = [(0.12, 0.42), (0.30, 0.58), (0.48, 0.42),
               (0.66, 0.58), (0.84, 0.42)]
        prims = [{"k": "polyline", "pts": pts}]
        for px, py in pts:
            prims.append({"k": "circle", "cx": px, "cy": py, "r": 0.055})
        return prims
    raise ValueError("unknown icon name: %r" % (name,))


# ---------------------------------------------------------------------------
# 渲染
# ---------------------------------------------------------------------------

def _darken(color):
    """hex 色按 0.55 系数加深，返回 '#RRGGBB'。"""
    c = color.lstrip("#")
    if len(c) != 6:
        raise ValueError("invalid hex color: %r" % (color,))
    r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % (round(r * 0.55), round(g * 0.55), round(b * 0.55))


def _transform_d(d, ox, oy, s):
    """把 'd' 字符串中的坐标从单位方烘焙到 (ox, oy) 起点、缩放 s 的实际画布。

    本模块只产生 M/L/C/Z 绝对命令，因此只解析这四种。
    """
    out = []
    toks = _PATH_TOKEN.findall(d)
    n = len(toks)
    i = 0
    while i < n:
        t = toks[i]
        if t in "MmLlCcZz":
            out.append(t)
            i += 1
            if t in "Zz":
                continue
            cnt = 2 if t in "MmLl" else 6
            j = 0
            while i < n and j < cnt and toks[i] not in "MmLlCcZz":
                v = float(toks[i])
                if j % 2 == 0:
                    out.append(_fmt(ox + v * s))
                else:
                    out.append(_fmt(oy + v * s))
                i += 1
                j += 1
        else:
            i += 1
    return " ".join(out)


def _render_prim(p, ox, oy, s):
    """把单个图元烘焙到实际画布并序列化为 SVG 标签。"""
    k = p["k"]
    nofill = p.get("hole") or k in ("line", "polyline")
    fill_attr = ' fill="none"' if nofill else ""
    if k == "path":
        return '<path%s d="%s"/>' % (fill_attr, _transform_d(p["d"], ox, oy, s))
    if k == "circle":
        return '<circle%s cx="%s" cy="%s" r="%s"/>' % (
            fill_attr, _fmt(ox + p["cx"] * s), _fmt(oy + p["cy"] * s),
            _fmt(p["r"] * s))
    if k == "rect":
        rx = ' rx="%s"' % _fmt(p["rx"] * s) if "rx" in p else ""
        return '<rect%s x="%s" y="%s" width="%s" height="%s"%s/>' % (
            fill_attr, _fmt(ox + p["x"] * s), _fmt(oy + p["y"] * s),
            _fmt(p["w"] * s), _fmt(p["h"] * s), rx)
    if k == "ellipse":
        return '<ellipse%s cx="%s" cy="%s" rx="%s" ry="%s"/>' % (
            fill_attr, _fmt(ox + p["cx"] * s), _fmt(oy + p["cy"] * s),
            _fmt(p["rx"] * s), _fmt(p["ry"] * s))
    if k == "line":
        return '<line%s x1="%s" y1="%s" x2="%s" y2="%s"/>' % (
            fill_attr, _fmt(ox + p["x1"] * s), _fmt(oy + p["y1"] * s),
            _fmt(ox + p["x2"] * s), _fmt(oy + p["y2"] * s))
    if k == "polyline":
        pts = " ".join("%s,%s" % (_fmt(ox + px * s), _fmt(oy + py * s))
                       for px, py in p["pts"])
        return '<polyline%s points="%s"/>' % (fill_attr, pts)
    raise ValueError("unknown primitive kind: %r" % (k,))


def render_icon(name, x, y, size, fill=None, stroke=None, lw=None):
    """把图标按 (x,y) 为左上角、边长为 size 渲染为 SVG 片段字符串（一个 <g>）。

    fill=None 时仅描边（outline 风格）；fill 为 hex 色时图元填充该色、
    stroke 用深色描边。lw 缺省按 size 比例（≈ size*0.045，clamp 到
    [0.5, 2.0]）。返回 (svg_group_str, size, size)。所有数值格式化为最多
    1 位小数。
    """
    if name not in ICON_NAMES:
        raise ValueError("unknown icon name: %r" % (name,))
    prims = icon_prims(name)
    if lw is None:
        lw = min(_LW_MAX, max(_LW_MIN, size * 0.045))
    if fill is None:
        fill_attr = "none"
        stroke_color = stroke if stroke is not None else PALETTE[name]
    else:
        fill_attr = fill
        stroke_color = stroke if stroke is not None else _darken(fill)
    parts = ['<g fill="%s" stroke="%s" stroke-width="%s" '
             'stroke-linecap="round" stroke-linejoin="round">'
             % (fill_attr, stroke_color, _fmt(lw))]
    for p in prims:
        parts.append(_render_prim(p, x, y, size))
    parts.append("</g>")
    return "".join(parts), size, size


def membrane_band(x, y, w, th, skip=()):
    """磷脂双分子层带：占据 x..x+w、y..y+th 的水平带。

    浅底 rect + 上下两排「头圆」（r=th*0.16，圆心 y+th*0.32 与 y+th*0.68，
    节距 th*0.5）。skip 是 [(frac_a,frac_b),...] 的水平区间（0..1 比例），
    跳过这些区间的头圆（给跨膜螺旋让位）。返回 SVG 片段字符串。头圆
    fill '#e9b34c' stroke '#b5832a'，底 '#fdf3d9'。
    """
    parts = ['<rect x="%s" y="%s" width="%s" height="%s" fill="#fdf3d9"/>'
             % (_fmt(x), _fmt(y), _fmt(w), _fmt(th))]
    r = th * 0.16
    pitch = th * 0.5
    sw = max(0.5, th * 0.08)
    for row, phase in ((y + th * 0.32, 0.25), (y + th * 0.68, 0.5)):
        k = 0
        while True:
            cx = x + th * (phase + 0.5 * k)
            if cx > x + w:
                break
            frac = (cx - x) / w
            if not any(a <= frac <= b for a, b in skip):
                parts.append('<circle cx="%s" cy="%s" r="%s" fill="#e9b34c" '
                             'stroke="#b5832a" stroke-width="%s"/>'
                             % (_fmt(cx), _fmt(row), _fmt(r), _fmt(sw)))
            k += 1
    return "".join(parts)


# ---------------------------------------------------------------------------
# WCAG 对比度
# ---------------------------------------------------------------------------

def relative_luminance(hex_color):
    """sRGB hex（'#RRGGBB'）→ WCAG 相对亮度。按 0.03928 分段公式。"""
    c = hex_color.lstrip("#")
    if len(c) != 6:
        raise ValueError("invalid hex color: %r" % (hex_color,))
    r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))

    def lin(v):
        f = v / 255.0
        return f / 12.92 if f <= 0.03928 else ((f + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast_ratio(h1, h2):
    """WCAG 对比度 = (L亮+0.05)/(L暗+0.05)，输入可任意顺序。"""
    l1, l2 = relative_luminance(h1), relative_luminance(h2)
    hi, lo = (l1, l2) if l1 >= l2 else (l2, l1)
    return (hi + 0.05) / (lo + 0.05)


def best_text_color(bg_hex, dark="#111111", light="#ffffff"):
    """返回与 bg_hex 对比度 ≥4.5:1 的那个（若都达标取对比度更大的；都不
    达标也返回对比度更大的那个）。"""
    cd = contrast_ratio(bg_hex, dark)
    cl = contrast_ratio(bg_hex, light)
    return dark if cd >= cl else light


# ---------------------------------------------------------------------------
# 图标检查页
# ---------------------------------------------------------------------------

def write_icon_sheet(path):
    """把 12 个图标渲染到一张 SVG 检查页（3 列 x 4 行，每个 120px + 名字
    标签），写文件并返回路径。"""
    cols, rows = 3, 4
    icon_size = 120.0
    cell_w, cell_h = 150.0, 150.0
    margin = 30.0
    width = margin * 2 + cols * cell_w
    height = margin * 2 + rows * cell_h
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" width="%s" height="%s" '
        'viewBox="0 0 %s %s">'
        % (_fmt(width), _fmt(height), _fmt(width), _fmt(height)),
        '<rect width="100%" height="100%" fill="#ffffff"/>',
    ]
    for i, name in enumerate(ICON_NAMES):
        row, col = divmod(i, cols)
        ix = margin + col * cell_w + (cell_w - icon_size) / 2.0
        iy = margin + row * cell_h + 6.0
        frag, _, _ = render_icon(name, ix, iy, icon_size,
                                 fill=PALETTE[name])
        lines.append(frag)
        lines.append('<text x="%s" y="%s" font-family="Arial, sans-serif" '
                     'font-size="14" text-anchor="middle" fill="#222222">%s'
                     '</text>'
                     % (_fmt(ix + icon_size / 2.0),
                        _fmt(iy + icon_size + 18.0), name))
    lines.append("</svg>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return path


# ---------------------------------------------------------------------------
# 自检入口（import 本模块无任何副作用，仅在直接运行时输出）
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    sheet = write_icon_sheet("/tmp/icons_sheet.svg")
    print("icon sheet ->", sheet)
    print()
    print("primitive counts:")
    for name in ICON_NAMES:
        print("  %-14s %2d" % (name, len(icon_prims(name))))
    print()
    print("contrast table (WCAG):")
    print("  %-9s %-9s %12s %12s %12s %8s"
          % ("palette", "color", "vs #111111", "vs #ffffff",
             "best_text", "ratio"))
    for name, color in PALETTE.items():
        c_dark = contrast_ratio(color, "#111111")
        c_light = contrast_ratio(color, "#ffffff")
        best = best_text_color(color)
        best_ratio = c_dark if best == "#111111" else c_light
        print("  %-9s %-9s %12.2f %12.2f %12s %8.2f"
              % (name, color, c_dark, c_light, best, best_ratio))
