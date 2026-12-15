"""Pipeline entry point: read -> audit -> spec -> render -> enrich -> verify -> result.

Usage:
    python3 -m figskill.run --input /input --task /input/task.md \
        --work /app/work --out /app/output [--style nature] \
        [--spec spec.json] [--style-overrides overrides.json]

The command is deterministic: the same inputs produce the same figure and the
same audit.  A ``spec.json`` (or ``--style-overrides``) lets the agent correct
the automatic inference without touching the source data.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

from . import __version__
from .io import read_case
from .spec import build_spec
from .fonts import setup_fonts
from .render import render, load_style
from .svg import enrich_svg
from .verify import verify
from .result import build_result


def _resolve_input(arg: str) -> Path:
    p = Path(arg)
    if p.is_dir():
        for name in ("case.json", "input.json"):
            if (p / name).exists():
                return p / name
        raise FileNotFoundError(f"no case.json under {p}")
    return p


def _merge_spec(base: dict, override: dict) -> dict:
    """Shallow-merge override onto base; nested dicts are merged one level."""
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            merged = dict(out[k])
            merged.update(v)
            out[k] = merged
        else:
            out[k] = v
    return out


def run_pipeline(case_path: str, work_dir: str, out_dir: str,
                 style: Optional[str] = None,
                 style_dir: Optional[str] = None,
                 spec_override: Optional[str] = None,
                 style_overrides: Optional[str] = None,
                 restyle_from: Optional[str] = None,
                 task_path: Optional[str] = None,
                 with_gain: bool = True) -> dict:
    case_path = Path(case_path)
    work = Path(work_dir)
    out = Path(out_dir)
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    case = read_case(str(case_path))

    # honest early result: a contract-mirrored result.json exists from the
    # first second, before any figure is rendered (overwritten below)
    from .skeleton import write_skeleton
    try:
        write_skeleton(case, out, stage="running")
    except Exception:
        pass

    run_command = " ".join([
        "python3 -m figskill.run",
        f"--input {case_path}",
        f"--work {work}",
        f"--out {out}",
        (f"--style {style}" if style else ""),
        (f"--spec {spec_override}" if spec_override else ""),
        (f"--style-overrides {style_overrides}" if style_overrides else ""),
        (f"--restyle-from {restyle_from}" if restyle_from else ""),
    ])

    # edit mode: an existing figure must be changed, not a chart drawn
    from .run_edit import should_edit_mode, run_edit_case
    if should_edit_mode(case, case_path.parent):
        return run_edit_case(str(case_path), str(work), str(out))

    spec = build_spec(case)

    if spec_override:
        ov = json.loads(Path(spec_override).read_text(encoding="utf-8"))
        spec = _merge_spec(spec, ov)

    if style:
        spec["style"] = style

    style_dir_path = Path(style_dir) if style_dir else Path(__file__).resolve().parent.parent / "styles"
    if style_overrides:
        so = json.loads(Path(style_overrides).read_text(encoding="utf-8"))
        base_style = load_style(spec.get("style", "nature"), style_dir_path)
        base_style.update(so)
        # write the merged style as a temp preset the renderer will pick up
        tmp_style = work / "style.merged.json"
        tmp_style.write_text(json.dumps(base_style, ensure_ascii=False, indent=2), encoding="utf-8")
        style_dir_path = work
        spec["style"] = "style.merged"

    fontset = setup_fonts()
    render_out = render(spec, out, style_dir=style_dir_path, fontset=fontset)

    # enrich the editable SVG with source binding
    enrich_summary = enrich_svg(
        Path(render_out["outputs"]["svg"]), render_out["marks"], spec, render_out["axes"]
    )

    # editable slide deck (hand-written OOXML: title + figure + native table +
    # embeddable SVG part), byte-deterministic for the same inputs
    pptx_path = None
    try:
        from .pptx_min import build_pptx
        rows = []
        cats = (spec.get("x") or {}).get("categories") or []
        series = spec.get("series") or []
        header = [(spec.get("x") or {}).get("label") or "category"] + [
            str(s.get("name") or "") for s in series]
        for ci, cat in enumerate(cats):
            row = [str(cat)]
            for s in series:
                vals = s.get("values") or []
                v = vals[ci] if ci < len(vals) else None
                errs = s.get("errors") or []
                e = errs[ci] if ci < len(errs) else None
                if v is None:
                    row.append("—")
                else:
                    row.append((f"{float(v):g} ± {abs(float(e)):g}"
                                if e is not None else f"{float(v):g}"))
            rows.append(row)
        title = str(spec.get("title") or (case.task or case.case_id)[:60])
        caption = f"生成于 {case.case_id}；数值来自源表，图元与源行列的映射见 mapping.csv。"
        pptx_path = build_pptx(
            out / "figure.pptx", title, caption,
            png_path=Path(render_out["outputs"]["png"]),
            svg_path=Path(render_out["outputs"]["svg"]),
            table={"header": header, "rows": rows} if rows else None,
        )
        render_out["outputs"]["pptx"] = str(pptx_path)
    except Exception as exc:  # deck is a bonus deliverable; figure pipeline must not die
        case.warnings.append(f"pptx export failed: {exc}")

    checks = verify(spec, render_out["marks"], render_out["axes"],
                    render_out["outputs"], case, case.warnings,
                    fontset=render_out.get("fontset"))

    change_log = []
    if restyle_from:
        prev = Path(restyle_from) / "result.json"
        if prev.exists():
            change_log.append(f"restyled from {restyle_from} with style '{spec.get('style')}'")

    # same-input gain evidence (naive baseline rendered from the frozen data
    # this run actually plotted); optional and never allowed to break the run
    gain = None
    if with_gain:
        try:
            from .gain import compute_gain
            gain = compute_gain(case, render_out["marks"], render_out["outputs"],
                                out, skill_seconds=time.time() - t0,
                                checks_count=len(checks))
        except Exception as exc:
            case.warnings.append(f"gain comparison skipped: {exc}")

    result = build_result(case, spec, render_out, checks, out,
                          render_out.get("style", {}), case.warnings, change_log,
                          gain=gain, run_command=run_command)

    return {
        "case_id": case.case_id,
        "chart_type": spec.get("chart_type"),
        "marks": len(render_out["marks"]),
        "checks": {c["check"]: c["result"] for c in checks},
        "checks_pass": sum(1 for c in checks if c["result"] == "pass"),
        "checks_fail": sum(1 for c in checks if c["result"] == "fail"),
        "svg_enriched": enrich_summary,
        "out_dir": str(out),
        "result_json": str(out / "result.json"),
        "warnings": case.warnings,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="figskill pipeline")
    ap.add_argument("--input", default="/input", help="case.json or directory containing it")
    ap.add_argument("--task", default=None, help="path to task.md (informational)")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--out", default="/app/output")
    ap.add_argument("--style", default=None, help="style preset name (nature, compact, ...)")
    ap.add_argument("--style-dir", default=None)
    ap.add_argument("--spec", default=None, help="JSON overrides for the auto-built spec")
    ap.add_argument("--style-overrides", default=None, help="JSON overrides for the style preset")
    ap.add_argument("--restyle-from", default=None, help="previous result dir (data-preserving edit)")
    ap.add_argument("--init", action="store_true",
                    help="only write the honest early result.json skeleton and exit")
    ap.add_argument("--no-gain", action="store_true",
                    help="skip the in-run naive-baseline comparison")
    ap.add_argument("--version", action="store_true")
    args = ap.parse_args(argv)

    if args.version:
        print(f"figskill {__version__}")
        return 0

    try:
        case_path = _resolve_input(args.input)
        if args.init:
            from .io import read_case
            from .skeleton import write_skeleton
            case = read_case(str(case_path))
            write_skeleton(case, Path(args.out), stage="skeleton")
            print(json.dumps({"case_id": case.case_id, "stage": "skeleton",
                              "result_json": str(Path(args.out) / "result.json")},
                             ensure_ascii=False, indent=2))
            return 0
        summary = run_pipeline(
            str(case_path), args.work, args.out,
            style=args.style, style_dir=args.style_dir,
            spec_override=args.spec, style_overrides=args.style_overrides,
            restyle_from=args.restyle_from, task_path=args.task,
            with_gain=not args.no_gain,
        )
    except Exception as exc:
        import traceback
        traceback.print_exc()
        print(f"ERROR: {exc}", file=sys.stderr)
        # a failed run still leaves a contract-mirrored result.json behind
        try:
            from .skeleton import write_failure
            write_failure(str(args.input), Path(args.out), exc)
        except Exception:
            pass
        return 1

    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
