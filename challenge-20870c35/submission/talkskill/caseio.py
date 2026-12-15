"""Robust reading of /input/case.json.

The hidden cases are not schema-stable across the three fixed examples, so the
Skill must accept the field aliases competitors actually observed, resolve them,
and record which alias won (transparency) instead of assuming one spelling.
"""
from __future__ import annotations

import copy
import os

# Alias sets, ordered by priority. Values are resolved by first hit.
ALIASES = {
    "total_minutes": [
        "total_minutes", "duration_min", "duration_minutes", "minutes",
        "talk_length", "time_limit", "duration", "talk_duration",
    ],
    "qa_included": ["qa_included", "include_qa", "has_qa", "with_qa"],
    "qa_minutes": ["qa_minutes", "qa_time", "qa_reserve_minutes", "qa_reserve"],
    "qa_seconds": ["qa_reserve_seconds", "reserve_seconds", "qa_seconds"],
    "max_slides": ["max_slides", "slide_limit", "slide_count", "slide_max",
                   "n_slides", "page_limit", "max_pages"],
    "template": ["template", "starting_deck", "template_path", "deck_template",
                 "template_file"],
    "audience": ["audience", "audience_id", "audience_type", "audience_profile"],
    "goal": ["goal", "objective", "purpose", "talk_goal", "task_goal"],
    "language": ["language", "lang"],
    "case_id": ["case_id", "caseId", "id", "case"],
}

# output_contract key -> the produced artifact key in the `files` dict.
CONTRACT_FILE_HINTS = {
    "deck": "pptx",
    "pptx": "pptx",
    "slides": "pptx",
    "editable_source": "pptx",
    "notes": "notes",
    "speaker_notes": "notes",
    "script": "notes",
    "evidence": "evidence",
    "evidence_map": "evidence",
    "page_evidence": "evidence",
    "qa": "qa",
    "qa_prep": "qa",
    "timing": "timing_json",
    "pacing": "timing_json",
    "pacing_table": "timing_json",
    "time_budget": "timing_json",
    "preview": "pdf",
    "previews": "pdf",
    "render": "pdf",
    "tradeoffs": "tradeoffs",
}


def _pick(obj, keys, aliases_used):
    if not isinstance(obj, dict):
        return None
    for k in keys:
        if k in obj and obj[k] is not None:
            aliases_used.append(k)
            return obj[k]
    return None


def _resolve_audience(v):
    """Accept a string or an object; return a profile id string."""
    if isinstance(v, str):
        return v.strip().lower() or None
    if isinstance(v, dict):
        for k in ("id", "profile", "type", "name", "audience_id"):
            if k in v and v[k]:
                return str(v[k]).strip().lower()
    return None


def _to_number(v):
    if v is None:
        return None
    try:
        f = float(v)
        return f
    except (TypeError, ValueError):
        return None


def read_case(case_path):
    """Return a normalized case dict, or {} when case.json is missing/unreadable."""
    import json

    if not case_path or not os.path.exists(case_path):
        return {}
    try:
        with open(case_path, encoding="utf-8") as f:
            raw = json.load(f)
    except Exception:
        return {}
    if not isinstance(raw, dict):
        return {}

    used = []
    out = copy.deepcopy(raw)
    out["_aliases_used"] = used

    cid = _pick(raw, ALIASES["case_id"], used)
    out["case_id"] = str(cid) if cid is not None else ""

    constraints = raw.get("constraints", {}) if isinstance(raw.get("constraints"), dict) else raw
    resolved = {}

    total = _pick(constraints, ALIASES["total_minutes"], used)
    if total is not None:
        # duration_seconds and duration are ambiguous; treat large numbers as seconds.
        key = used[-1] if used else ""
        if key in ("duration_seconds",) or _to_number(total) > 120:
            resolved["total_minutes"] = round(_to_number(total) / 60.0, 2)
        else:
            resolved["total_minutes"] = _to_number(total)

    qa_sec = _pick(constraints, ALIASES["qa_seconds"], used)
    qa_min = _pick(constraints, ALIASES["qa_minutes"], used)
    qa_incl = _pick(constraints, ALIASES["qa_included"], used)
    # Only set QA constraints when the case actually declared them; otherwise the
    # plan (written after reading task.md) remains authoritative.
    if qa_incl is not None or qa_min is not None or qa_sec is not None:
        resolved["qa_included"] = bool(qa_incl) if qa_incl is not None else (
            bool(qa_min) or bool(qa_sec)
        )
        if qa_sec is not None:
            resolved["qa_minutes"] = round(_to_number(qa_sec) / 60.0, 2)
        elif qa_min is not None:
            resolved["qa_minutes"] = _to_number(qa_min)
        else:
            resolved["qa_minutes"] = 0.0

    ms = _pick(constraints, ALIASES["max_slides"], used)
    if ms is not None:
        resolved["max_slides"] = int(_to_number(ms))

    tpl = _pick(constraints, ALIASES["template"], used)
    if tpl:
        resolved["template"] = str(tpl)

    aud = _pick(constraints, ALIASES["audience"], used)
    resolved["audience"] = _resolve_audience(aud)

    goal = _pick(constraints, ALIASES["goal"], used)
    resolved["goal"] = str(goal) if goal else None

    lang = _pick(constraints, ALIASES["language"], used)
    resolved["language"] = str(lang).lower() if lang else None

    out["constraints"] = {k: v for k, v in resolved.items() if v is not None}
    out["output_contract"] = raw.get("output_contract", {}) if isinstance(
        raw.get("output_contract"), dict
    ) else {}
    out["materials"] = raw.get("materials", raw.get("material_files", [])) or []
    return out


def _guess_artifact(key: str):
    """Substring heuristic for contract keys the exact table does not know."""
    k = str(key).lower()
    rules = [
        (("gain", "baseline"), "gain_report"),
        (("note", "script", "speaker", "narration"), "notes"),
        (("qa", "question", "answer"), "qa"),
        (("evidence", "source", "citation", "locator"), "evidence"),
        (("time", "pace", "budget", "timing"), "timing_json"),
        (("tradeoff", "selection", "omission"), "tradeoffs"),
        (("plan", "outline"), "plan"),
        (("deliverable", "report"), "deliverable"),
        (("pdf", "preview", "render", "png", "image"), "pdf"),
        (("deck", "pptx", "slide", "presentation", "editable"), "pptx"),
    ]
    for words, artifact in rules:
        if any(w in k for w in words):
            return artifact
    return None


# Contract keys that are result fields rather than files; they are filled
# from the result itself after the status is known.
SPECIAL_RESULT_KEYS = {
    "case_id", "status", "sources", "uncertainty", "changelog", "change_log",
    "changes", "modification_record", "edit_history",
}


def mirror_contract(result: dict, contract: dict, files: dict) -> dict:
    """Copy every original output_contract key onto result.json, mapping known
    artifact keys to the produced file and leaving unknown keys as None."""
    mirror = {}
    for k, v in (contract or {}).items():
        key = str(k)
        if key.lower() in SPECIAL_RESULT_KEYS:
            mirror[key] = None  # filled from the result below
            continue
        artifact_key = CONTRACT_FILE_HINTS.get(key.lower()) or _guess_artifact(key)
        mirror[key] = files.get(artifact_key) if artifact_key else None
    return mirror
