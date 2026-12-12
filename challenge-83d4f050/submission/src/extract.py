"""Normalize agent-produced biological extractions into the diagram model.

The reasoning agent does the *semantic* part (reading the real source material
and deciding what each entity and each arrow is).  This module does the
*machine-checkable* part:

  * assigns stable IDs and canonicalizes entity categories / relation types,
  * resolves arrow endpoints by id or exact label (never fuzzy-guessing a
    direction),
  * normalizes compartments and compartment membership,
  * catches duplicates, missing evidence, and contradictory directed edges.
"""

import json
import os
import re

from model import (new_entity, new_relation, new_compartment, RELATION_TYPES,
                   ENTITY_CATEGORIES, canonical_category)


def parse_json_block(text):
    """Pull a JSON object/array out of agent prose (handles ```json fences)."""
    if isinstance(text, (dict, list)):
        return text
    s = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", s, re.S)
    if m:
        s = m.group(1)
    else:
        m = re.search(r"(\{.*\}|\[.*\])", s, re.S)
        if m:
            s = m.group(1)
    try:
        return json.loads(s)
    except Exception:
        try:
            return json.loads(s[: s.rfind("}") + 1])
        except Exception:
            return None


def _safe_id(raw, used, prefix):
    if raw and str(raw).strip():
        raw = re.sub(r"[^0-9A-Za-z_-]+", "_", str(raw).strip())
    if not raw:
        raw = prefix
    if raw not in used:
        return raw
    i = 2
    while f"{raw}_{i}" in used:
        i += 1
    return f"{raw}_{i}"


def normalize_entities(raw_entities):
    """Return (entities, issues). Accepts list of dicts or a single dict."""
    if raw_entities is None:
        return [], [{"level": "error", "code": "no_entities", "msg": "no entities supplied"}]
    if isinstance(raw_entities, dict):
        items = []
        for k, v in raw_entities.items():
            if isinstance(v, dict) and "label" not in v:
                v = dict(v); v["label"] = k
            items.append(v)
        raw_entities = items
    entities, issues, used = [], [], set()
    for i, e in enumerate(raw_entities):
        if isinstance(e, str):
            e = {"label": e}
        if not isinstance(e, dict):
            issues.append({"level": "error", "code": "bad_entity", "msg": f"entity #{i} not an object"})
            continue
        label = (e.get("label") or e.get("name") or "").strip()
        if not label:
            issues.append({"level": "error", "code": "missing_label", "msg": f"entity #{i} missing label"})
            continue
        eid = _safe_id(e.get("id"), used, f"e{i+1}")
        used.add(eid)
        cat = canonical_category(e.get("category") or e.get("type") or "other")
        if (e.get("category") or e.get("type")) and cat == "other" and \
                (e.get("category") or e.get("type")) not in ("other", "concept", "component"):
            issues.append({"level": "warning", "code": "unknown_category",
                           "msg": f"entity {eid} has unrecognized category '{e.get('category')}', treated as 'other'"})
        entities.append(new_entity(
            eid, label, cat,
            attrs=e.get("attrs") or e.get("attributes") or {},
            sources=e.get("sources") or e.get("evidence") or [],
            style=e.get("style") or {},
            uncertainty=e.get("uncertainty") or e.get("note"),
            compartment=e.get("compartment"),
            aliases=e.get("aliases") or [],
            identifiers=e.get("identifiers") or e.get("ids") or {},
        ))
    if not entities:
        issues.append({"level": "error", "code": "no_entities", "msg": "no valid entities"})
    # same label, different category: legitimate (gene vs protein of one symbol)
    # but must be called out so the reviewer knows it is intentional.
    by_label = {}
    for e in entities:
        by_label.setdefault(e["label"], []).append(e)
    for lbl, es in by_label.items():
        if len(es) > 1 and len({e["category"] for e in es}) > 1:
            issues.append({"level": "info", "code": "same_label_diff_category",
                           "msg": f"label '{lbl}' used by {len(es)} distinct entities of different categories "
                                  f"({[ (e['id'], e['category']) for e in es ]}); kept distinct, verify intent"})
    return entities, issues


def normalize_compartments(raw_compartments):
    """Return (compartments, issues)."""
    if not raw_compartments:
        return [], []
    comps, issues, used = [], [], set()
    if isinstance(raw_compartments, dict):
        items = []
        for k, v in raw_compartments.items():
            if isinstance(v, dict):
                v = dict(v)
                v.setdefault("label", k)
            elif isinstance(v, str):
                v = {"label": v}
            items.append(v)
        raw_compartments = items
    for i, c in enumerate(raw_compartments):
        if isinstance(c, str):
            c = {"label": c}
        if not isinstance(c, dict):
            continue
        label = (c.get("label") or "").strip()
        if not label:
            continue
        cid = _safe_id(c.get("id"), used, f"comp{i+1}")
        used.add(cid)
        comps.append(new_compartment(cid, label, c.get("order"), c.get("style") or {}))
    return comps, issues


def _resolve(target, entities):
    """Resolve a relation endpoint to an entity id (by id or exact label)."""
    if target is None:
        return None
    if isinstance(target, dict):
        target = target.get("id") or target.get("label") or target.get("name")
    target = str(target).strip()
    ids = {e["id"] for e in entities}
    if target in ids:
        return target
    for e in entities:
        if e["label"] == target:
            return e["id"]
    return None


# Normalize free-text relation verbs into the closed grammar.
RELATION_SYNONYMS = {
    "activation": "activates", "activate": "activates", "activates": "activates",
    "stimulates": "stimulates", "promotes": "activates", "induces": "activates",
    "upregulates": "activates", "enhances": "activates",
    "inhibits": "inhibits", "inhibition": "inhibits", "represses": "represses",
    "suppresses": "inhibits", "blocks": "inhibits", "downregulates": "inhibits",
    "negative regulation": "inhibits", "antagonizes": "inhibits",
    "binds": "binds", "binding": "binds", "interacts": "interacts",
    "interacts with": "interacts", "associates": "associates",
    "association": "associates",
    "modifies": "modifies", "modification": "modifies",
    "phosphorylates": "phosphorylates", "phosphorylation": "phosphorylates",
    "dephosphorylates": "dephosphorylates",
    "ubiquitinates": "ubiquitinates", "ubiquitination": "ubiquitinates",
    "translocates": "translocates", "translocation": "translocates",
    "transports": "transports", "transport": "transports",
    "catalyzes": "catalyzes", "converts": "converts", "conversion": "converts",
    "produces": "produces", "generates": "produces",
    "precedes": "precedes", "follows": "precedes",
    "part of": "part_of", "part_of": "part_of", "contains": "contains",
    "regulates": "regulates", "regulates (unknown sign)": "regulates",
}


def normalize_relation_type(rtype):
    key = str(rtype or "regulates").strip().lower()
    if key in RELATION_TYPES:
        return key
    return RELATION_SYNONYMS.get(key, None)


def normalize_relations(raw_relations, entities):
    """Return (relations, issues)."""
    if raw_relations is None:
        return [], []
    if isinstance(raw_relations, dict):
        items = []
        for k, v in raw_relations.items():
            if isinstance(v, dict):
                v = dict(v)
                v.setdefault("type", "interacts")
                v.setdefault("source", k)
            items.append(v)
        raw_relations = items
    relations, issues, used = [], [], set()
    entity_ids = {e["id"] for e in entities}
    for i, r in enumerate(raw_relations):
        if not isinstance(r, dict):
            continue
        src = _resolve(r.get("source") or r.get("from"), entities)
        dst = _resolve(r.get("target") or r.get("to"), entities)
        rtype = normalize_relation_type(r.get("type") or r.get("relation"))
        if rtype is None:
            issues.append({"level": "warning", "code": "unknown_relation_type",
                           "msg": f"relation #{i} unknown type '{r.get('type')}', using 'regulates'"})
            rtype = "regulates"
        if src is None or dst is None:
            issues.append({"level": "error", "code": "dangling_relation",
                           "msg": f"relation #{i} unresolved endpoint {r.get('source')!r}->{r.get('target')!r}"})
            continue
        rid = _safe_id(r.get("id"), used, f"r{i+1}")
        used.add(rid)
        srcs = r.get("sources") or r.get("evidence") or []
        if not srcs:
            issues.append({"level": "warning", "code": "missing_source",
                           "msg": f"relation {rid} ({src}->{dst}) has no source evidence"})
        relations.append(new_relation(
            rid, src, dst, rtype,
            sources=srcs,
            confidence=r.get("confidence"),
            uncertainty=r.get("uncertainty") or r.get("note"),
            style=r.get("style") or {},
            mechanism=r.get("mechanism"),
        ))
    linked = set()
    for r in relations:
        linked.add(r["source"]); linked.add(r["target"])
    for e in entities:
        if e["id"] not in linked:
            issues.append({"level": "warning", "code": "isolated_entity",
                           "msg": f"entity {e['id']} ({e['label']}) is isolated (no relations)"})
    return relations, issues


def detect_contradictions(relations):
    """Flag same-pair edges with opposite signs and causal two-way edges."""
    contradictions = []
    keyed = {}
    for r in relations:
        keyed.setdefault((r["source"], r["target"]), []).append(r)
    for (a, b), rs in keyed.items():
        signs = {r["type"] for r in rs}
        if signs & {"activates", "stimulates"} and signs & {"inhibits", "represses"}:
            contradictions.append({"pair": (a, b), "kind": "opposite_sign",
                                   "msg": f"{a}->{b} marked both activating and inhibiting"})
    for r in relations:
        if r["source"] == r["target"]:
            continue  # self-loop (autoregulation) is legitimate; flagged separately as self_loop
        if r["type"] in ("activates", "stimulates", "inhibits", "represses", "precedes"):
            rev = [o for o in relations
                   if o["source"] == r["target"] and o["target"] == r["source"]
                   and o["type"] in ("activates", "stimulates", "inhibits", "represses", "precedes")]
            if rev and r["id"] <= rev[0]["id"]:
                # A->B and B->A of regulatory sign is a feedback loop, not a bug:
                # report as info so it is explicitly acknowledged.
                contradictions.append({"pair": (r["source"], r["target"]),
                                       "kind": "bidirectional_regulation",
                                       "msg": f"regulatory edges both directions between {r['source']} and {r['target']} (feedback loop?)"})
    return contradictions


def find_feedback_loops(relations):
    """Detect simple directed cycles (feedback loops) for acknowledgment."""
    import collections
    adj = collections.defaultdict(list)
    for r in relations:
        if r.get("directed") and r["source"] != r["target"]:
            adj[r["source"]].append(r["target"])
    loops = []
    seen = set()
    def dfs(start, node, path, pathset):
        for nxt in adj.get(node, []):
            if nxt == start:
                loop = path + [nxt]
                key = tuple(sorted(loop[:-1]))
                if key not in seen:
                    seen.add(key)
                    loops.append({"cycle": loop,
                                  "msg": "feedback loop: " + " -> ".join(loop)})
            elif nxt not in pathset:
                dfs(start, nxt, path + [nxt], pathset | {nxt})
    for n in list(adj.keys()):
        dfs(n, n, [n], {n})
    return loops


# ---------------------------------------------------------------------------
# Source-material indexing: verbatim-quote anchoring and number traceability.
# ---------------------------------------------------------------------------
_SUPER = str.maketrans({c: str(i) for i, c in enumerate("⁰¹²³⁴⁵⁶⁷⁸⁹")})
_SUB = str.maketrans({c: str(i) for i, c in enumerate("₀₁₂₃₄₅₆₇₈₉")})


def norm_text(s):
    """Normalize typographic variants so quotes/numbers can be compared."""
    s = str(s)
    s = s.replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", "-")
    s = s.translate(_SUPER).translate(_SUB)
    s = s.replace("\u00a0", " ").replace("\u2009", " ").replace("\u202f", " ")
    s = s.replace("\ufb01", "fi").replace("\ufb02", "fl")
    s = re.sub(r"\s+", " ", s)
    return s


def squash(s):
    """Lowercase and keep only letters/digits/CJK/Greek for quote matching."""
    out = []
    for ch in norm_text(s).lower():
        if ch.isalnum() or "\u4e00" <= ch <= "\u9fff" or "\u0370" <= ch <= "\u03ff":
            out.append(ch)
    return "".join(out)


def float_key(v):
    """Canonical decimal string so 2.3e19 == 2.3 × 10^19 == 23000000000000000000."""
    try:
        s = repr(float(v)).lower()
    except (TypeError, ValueError):
        return None
    if "e" in s:
        mant, exp = s.split("e")
        mant = mant.rstrip("0").rstrip(".") or "0"
        e = str(int(exp))
        return mant if e == "0" else f"{mant}e{e}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s or "0"


def canonical_number(tok):
    """Map a number token to its canonical key (None if not a number).

    Handles plain decimals, e-notation, 1,000 thousands, 3,3 euro-decimal,
    ``2.3 × 10^19``, ``2.3·10^19``, ``10^19``, ``10^-3`` and superscript forms.
    """
    t = norm_text(str(tok)).strip()
    m = re.fullmatch(r"([-+]?(?:\d+(?:\.\d+)?|\.\d+))\s*[\u00d7xX*]\s*10\s*\^?\s*([-+]?\d+)", t)
    if m:
        try:
            return float_key(float(m.group(1)) * (10 ** int(m.group(2))))
        except (ValueError, OverflowError):
            return None
    m = re.fullmatch(r"10\s*\^?\s*([-+]?\d+)", t)
    if m:
        try:
            return float_key(10 ** int(m.group(1)))
        except (ValueError, OverflowError):
            return None
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+", t):  # thousands separator
        t = t.replace(",", "")
    elif re.fullmatch(r"\d+,\d+", t):           # euro decimal comma
        t = t.replace(",", ".")
    t = t.replace(",", "")
    return float_key(t)


# Tokens that look like numbers but are part of a name are excluded by the
# negative lookbehind (e.g. IL-10, NF-kB2, G1, 5-HT).
_NUM_TOKEN = re.compile(
    r"(?<![A-Za-z0-9_.\-])[-+]?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][-+]?\d+)?"
    r"|(?<![A-Za-z0-9_.\-])[-+]?(?:\d+(?:\.\d+)?|\.\d+)\s*[\u00d7xX*]\s*10\s*\^?\s*[-+]?\d+"
    r"|(?<![A-Za-z0-9_.\-])10\s*\^?\s*[-+]?\d+"
)


def extract_numbers(text):
    """Return the set of canonical numeric keys present in ``text``."""
    keys = set()
    for tok in _NUM_TOKEN.findall(norm_text(text)):
        k = canonical_number(tok)
        if k is not None:
            keys.add(k)
    return keys


def build_material_index(text):
    """Index one material text for anchoring and number traceability."""
    if not text:
        return {"squashed": "", "numbers": set(), "n_chars": 0}
    return {"squashed": squash(text), "numbers": extract_numbers(text),
            "n_chars": len(text)}


def merge_material_index(indexes):
    """Merge per-file indexes into one searchable index."""
    merged = {"squashed": "", "numbers": set(), "n_chars": 0}
    for ix in indexes:
        merged["squashed"] += " " + ix.get("squashed", "")
        merged["numbers"] |= ix.get("numbers", set())
        merged["n_chars"] += ix.get("n_chars", 0)
    return merged


def read_material_files(paths, max_bytes=2000000):
    """Read text from material file paths (txt/md/csv/json; binary skipped)."""
    texts = []
    for p in paths or []:
        if not p or not os.path.exists(p):
            continue
        try:
            if os.path.getsize(p) > max_bytes:
                continue
            with open(p, "rb") as f:
                raw = f.read()
            text = raw.decode("utf-8", errors="replace")
        except (OSError, ValueError):
            continue
        # JSON inputs are quoted as text so numbers/quotes remain matchable.
        if p.lower().endswith(".json"):
            try:
                obj = json.loads(text)
                text = json.dumps(obj, ensure_ascii=False)
            except Exception:
                pass
        texts.append(text)
    return texts
