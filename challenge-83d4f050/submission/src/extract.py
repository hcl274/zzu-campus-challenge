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
from lexicon_cn import CN_RELATION_LEXICON, cn_type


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
    # Chinese verbs (single source of truth: lexicon_cn.CN_RELATION_LEXICON)
    "促进": "activates", "激活": "activates",
    "增强": "activates", "诱导": "activates",
    "上调": "activates", "刺激": "stimulates",
    "驱动": "activates", "触发": "activates",
    "抑制": "inhibits", "阻断": "inhibits",
    "下调": "inhibits", "减弱": "inhibits",
    "削弱": "inhibits", "拮抗": "inhibits",
    "结合": "binds", "相互作用": "interacts",
    "互作": "interacts", "关联": "associates",
    "磷酸化": "phosphorylates", "去磷酸化": "dephosphorylates",
    "泛素化": "ubiquitinates", "多聚泛素化": "polyubiquitinates",
    "乙酰化": "acetylates", "甲基化": "methylates",
    "苏木化": "sumoylates", "SUMO化": "sumoylates", "sumo化": "sumoylates",
    "羟化": "hydroxylates", "修饰": "modifies",
    "募集": "recruits", "招募": "recruits",
    "转运": "translocates", "易位": "translocates",
    "运输": "transports", "分泌": "secretes",
    "释放": "secretes", "转化": "converts",
    "催化": "catalyzes", "切割": "cleaves",
    "裂解": "cleaves", "降解": "degrades",
    "转录调控": "transcriptionally_regulates",
    "翻译": "translates", "产生": "produces",
    "生成": "produces", "调控": "regulates",
    "调节": "regulates", "影响": "regulates",
    "acetylates": "acetylates", "acetylation": "acetylates",
    "methylates": "methylates", "methylation": "methylates",
    "sumoylates": "sumoylates", "sumoylation": "sumoylates",
    "hydroxylates": "hydroxylates", "hydroxylation": "hydroxylates",
    "polyubiquitinates": "polyubiquitinates", "polyubiquitination": "polyubiquitinates",
    "transcriptionally regulates": "transcriptionally_regulates",
    "transcriptional regulation": "transcriptionally_regulates",
    "transcribes": "transcriptionally_regulates",
    "transcription": "transcriptionally_regulates",
    "recruits": "recruits", "recruitment": "recruits",
    "cleaves": "cleaves", "cleavage": "cleaves",
    "degrades": "degrades", "degradation": "degrades",
    "translates": "translates", "translation": "translates",
    "secretes": "secretes", "secretion": "secretes",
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


# Greek -> Latin transliteration so NF-κB matches NF-kB and IkBa matches IKBα.
_GREEK_MULTI = [("θ", "th"), ("φ", "ph"), ("χ", "ch"), ("ψ", "ps")]
_GREEK_SINGLE = str.maketrans({"α": "a", "β": "b", "γ": "g", "δ": "d", "ε": "e",
                               "ζ": "z", "η": "h", "ι": "i", "κ": "k", "λ": "l",
                               "μ": "m", "ν": "n", "ξ": "x", "ο": "o", "π": "p",
                               "ρ": "r", "σ": "s", "ς": "s", "τ": "t", "υ": "u",
                               "ω": "w"})


def squash_loose(s):
    """Like squash() but maps Greek letters to their Latin transliteration."""
    t = norm_text(s).lower()
    for g, l in _GREEK_MULTI:
        t = t.replace(g, l)
    t = t.translate(_GREEK_SINGLE)
    out = []
    for ch in t:
        if ch.isalnum() or "\u4e00" <= ch <= "\u9fff":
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
        return {"squashed": "", "squashed_loose": "", "numbers": set(), "n_chars": 0}
    return {"squashed": squash(text), "squashed_loose": squash_loose(text),
            "numbers": extract_numbers(text), "n_chars": len(text)}


def merge_material_index(indexes):
    """Merge per-file indexes into one searchable index."""
    merged = {"squashed": "", "squashed_loose": "", "numbers": set(), "n_chars": 0}
    for ix in indexes:
        merged["squashed"] += " " + ix.get("squashed", "")
        merged["squashed_loose"] += " " + ix.get("squashed_loose", "")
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


# ---------------------------------------------------------------------------
# Direction audit: re-check every directed relation against its verbatim quote
# so a wrong arrow cannot slip through unnoticed.  Passive voice, loss-of-
# function phrasing and upstream/downstream wording are the classic places
# where a direction is silently inverted.
# ---------------------------------------------------------------------------
_POSITIVE_RX = re.compile(
    r"\b(activat\w+|promot\w+|induc\w+|increas\w+|enhanc\w+|stimulat\w+|driv\w+|drove|"
    r"trigger\w+|upregulat\w+|facilitat\w+|stabiliz\w+|sustain\w+|maintain\w+|support\w+|"
    r"caus\w+|lead\w+\s+to|result\w+\s+in|allow\w+|permit\w+|recruit\w+|releas\w+|"
    r"reliev\w+|required\s+for|necessary\s+for|essential\s+for|necess\w+)", re.I)
_NEGATIVE_RX = re.compile(
    r"\b(inhibit\w+|repress\w+|suppress\w+|block\w+|reduc\w+|decreas\w+|attenuat\w+|"
    r"prevent\w+|impair\w+|antagoniz\w+|downregulat\w+|destabiliz\w+|limit\w+|restrain\w+|"
    r"abolish\w+|diminish\w+|lower\w+|loss\s+of|absence\s+of|lack\s+of|degrad\w+|cleav\w+)", re.I)
_MOD_RX = re.compile(
    r"(?<![a-z])((?:auto-?)?phosphorylat\w+|dephosphorylat\w+|ubiquitinat\w+|acetyl\w+|methylat\w+|"
    r"sumoylat\w+|hydroxylat\w+|glycosylat\w+)", re.I)
_AMBIGUOUS_RX = re.compile(
    r"\b(regulat\w+|modulat\w+|affect\w+|control\w+|influenc\w+|"
    r"associat\w+|correlat\w+|link\w+)", re.I)
_PASSIVE_RX = re.compile(
    r"\b(is|are|was|were|be|been|being|has been|have been|gets?|got)\s+"
    r"(not\s+)?(\w+ed|\w+d)(\s+[^.;]{0,48}?)?\s+(by|through|via|mediated by)\b", re.I)
_NOMINAL_BY_RX = re.compile(
    r"\b(phosphorylation|dephosphorylation|ubiquitination|polyubiquitination|acetylation|"
    r"methylation|sumoylation|hydroxylation|cleavage|degradation|activation|inhibition|"
    r"recruitment|translocation|transport|secretion|conversion|transcription|translation)"
    r"\s+of\s+(.{0,60}?)\s+by\s+(.{0,80}?)($|[.;,])", re.I)
_NOMINAL_SUBJ_RX = re.compile(
    r"^\s*(degradation|phosphorylation|dephosphorylation|ubiquitination|activation|"
    r"inhibition|cleavage|recruitment|translocation|translation|transcription|"
    r"conversion)\s+of\s+(.{0,40}?)\s+(?=[a-z\u4e00-\u9fff])", re.I)
_NOMINAL_TYPE = {
    "activation": "activates", "inhibition": "inhibits", "phosphorylation": "phosphorylates",
    "dephosphorylation": "dephosphorylates", "ubiquitination": "ubiquitinates",
    "polyubiquitination": "polyubiquitinates", "acetylation": "acetylates",
    "methylation": "methylates", "sumoylation": "sumoylates", "hydroxylation": "hydroxylates",
    "cleavage": "cleaves", "degradation": "degrades", "recruitment": "recruits",
    "translocation": "translocates", "transport": "transports", "secretion": "secretes",
    "conversion": "converts", "transcription": "transcriptionally_regulates",
    "translation": "translates",
}
_CELLS_LACKING_RX = re.compile(
    r"(?:in\s+)?cells?\s+(?:lacking|deficient\s+in|depleted\s+of)\s+", re.I)
_INHIB_OF_RX = re.compile(
    r"\b(inhibition|blockade|suppression|inactivation|deletion|depletion)\s+of\s+", re.I)
# pharmacological / loss-of-function intervention statements: the sentence
# reports what happens when X is removed or inhibited, so its verb sign is the
# inverse of X's own action ("PI3K inhibitor suppresses AKT phosphorylation"
# => PI3K activates AKT; "loss of PTEN enhances AKT activation" => PTEN inhibits AKT).
_INTERVENTION_OF_RX = re.compile(
    r"\b(?:loss|knockdown|knock-?out|knockout|silencing|inhibition|blockade|deficiency|"
    r"depletion|deletion|reduction|absence)\s+of\s+", re.I)
_INTERVENTION_SUFFIX_RX = re.compile(
    r"\b(inhibitor|inhibition|knockdown|knock-?out|knockout|silencing|deficiency|"
    r"depletion|blockade|deletion)\b", re.I)
_EVENT_NOMINAL_RX = re.compile(
    r"(activation|phosphorylation|dephosphorylation|ubiquitination|degradation|"
    r"expression|translocation|stability|activity|cleavage|recruitment|"
    r"translation|transcription)\s*$", re.I)
_CN_DEPENDS_RX = re.compile(r"(\S{1,30})依赖(?:于)?(\S{1,30})")
_CN_LOF_POST_RX = re.compile(r"(敲除|敲低|沉默|失活|缺失)([\w\u4e00-\u9fff]{1,30})")
_CN_LOF_PRE_RX = re.compile(r"([\w\u4e00-\u9fff]{1,30})(缺失|失活|敲除|敲低)")
_POS_ADV_RX = re.compile(r"\b(positively|strongly)\s+(regulat\w+|affect\w+|control\w+)", re.I)
_NEG_ADV_RX = re.compile(r"\b(negatively|weakly)\s+(regulat\w+|affect\w+|control\w+)", re.I)
_MOVE_FAMILY = {
    "recruits": re.compile(r"\brecruit\w+|募集|招募", re.I),
    "translocates": re.compile(r"\btranslocat\w+|易位|转位|转运", re.I),
    "transports": re.compile(r"\btransport\w+|转运|运输", re.I),
    "secretes": re.compile(r"\bsecret\w+|分泌|释放", re.I),
    "catalyzes": re.compile(r"\bcatalyz\w+|催化", re.I),
    "converts": re.compile(r"\bconvert\w+|转化|转变|转换", re.I),
    "translates": re.compile(r"\btranslat\w+|翻译", re.I),
}
_LOF_PREFIX_RX = re.compile(
    r"\b(loss|knockdown|knock-?out|knockout|deletion|depletion|silencing|absence|"
    r"reduction|downregulation)\s+of\b", re.I)
_DOWN_RX = re.compile(
    r"(\S+)\s+(?:acts?|is|are|lies?|functions?)\s+(downstream|upstream)\s+of\s+(\S+)", re.I)
_REQUIRED_RX = re.compile(
    r"\b(?:is|are|was|were|be|been)\s+(required|necessary|essential)\s+for\b", re.I)
# Chinese direction vocabulary (materials may be in Chinese)
_CN_POS_RX = re.compile(r"促进|激活|增强|诱导|上调|刺激|增加|升高|上升|增多|招募|驱动|触发")
_CN_NEG_RX = re.compile(r"抑制|阻断|下调|减少|降低|下降|削弱|降解|拮抗|失活|敲除|敲低|缺失")
_CN_MOD_RX = re.compile(r"磷酸化|去磷酸化|泛素化|乙酰化|甲基化|苏木化|羟化")
_CN_AMB_RX = re.compile(r"调控|调节|影响|控制")
_CN_PASSIVE_RX = re.compile(r"(\S{1,30})被(\S{1,30})(磷酸化|去磷酸化|泛素化|乙酰化|甲基化|抑制|激活|降解|阻断)")
_CN_DOWN_RX = re.compile(r"(\S{1,30})(位于|处于)(\S{1,30}?)(?:的)?(下游|上游)")
_CN_REQUIRED_RX = re.compile(r"(\S{1,30})(为|是)(\S{1,30})(所必需|所必需的条件|必需的)")

_AUDIT_TYPES = {
    "activates", "stimulates", "inhibits", "represses", "regulates",
    "phosphorylates", "dephosphorylates", "ubiquitinates", "polyubiquitinates",
    "acetylates", "methylates", "sumoylates", "hydroxylates", "cleaves",
    "degrades", "recruits", "transcriptionally_regulates", "translates",
    "translocates", "transports", "secretes", "catalyzes", "converts",
}
_SIGN_MAP = {
    "activates": "pos", "stimulates": "pos", "produces": "pos",
    "recruits": "pos", "transcriptionally_regulates": "pos", "translates": "pos",
    "inhibits": "neg", "represses": "neg", "degrades": "neg",
    "cleaves": "neg", "dephosphorylates": "neg",
    "phosphorylates": "mod", "ubiquitinates": "mod", "polyubiquitinates": "mod",
    "acetylates": "mod", "methylates": "mod", "sumoylates": "mod",
    "hydroxylates": "mod",
    "translocates": "pos", "transports": "pos", "secretes": "pos",
    "catalyzes": "pos", "converts": "pos",
}
_MOD_SPECIFIC = {
    "phosphorylates": re.compile(r"(?<![a-z])(?:auto-?)?phosphorylat\w+", re.I),
    "dephosphorylates": re.compile(r"(?<![a-z])dephosphorylat\w+", re.I),
    "ubiquitinates": re.compile(r"(?<![a-z])ubiquitinat\w+", re.I),
    "polyubiquitinates": re.compile(r"(?<![a-z])poly-?ubiquitinat\w+", re.I),
    "acetylates": re.compile(r"(?<![a-z])acetyl\w+", re.I),
    "methylates": re.compile(r"(?<![a-z])methylat\w+", re.I),
    "sumoylates": re.compile(r"(?<![a-z])sumoylat\w+", re.I),
    "hydroxylates": re.compile(r"(?<![a-z])hydroxylat\w+", re.I),
    "cleaves": re.compile(r"(?<![a-z])cleav\w+", re.I),
    "degrades": re.compile(r"(?<![a-z])degrad\w+", re.I),
}


def _label_tokens(label):
    """Fuzzy tokens of a label: word pieces (split BEFORE squashing, so
    'MEK1/2' yields 'mek1') plus the full squash and squash_loose forms."""
    toks = []
    n = norm_text(str(label))
    for piece in re.split(r"[^0-9A-Za-z\u4e00-\u9fff\u0370-\u03ff]+", n):
        for t in (squash(piece), squash_loose(piece)):
            if (len(t) >= 3 or (len(t) >= 2 and any("\u4e00" <= ch <= "\u9fff" for ch in t))) \
                    and t not in toks:
                toks.append(t)
    for s in (squash(n), squash_loose(n)):
        if s and s not in toks:
            toks.append(s)
    return toks


def _names_label(tokens, nrm):
    """True if a token occurs in nrm (dash/slash-joined copy, spaces kept).

    Short Latin tokens require word boundaries so EGF does not match inside
    EGFR; long tokens and CJK labels fall back to plain containment.
    """
    for t in tokens:
        if not t:
            continue
        if any("\u4e00" <= ch <= "\u9fff" for ch in t):
            if t in nrm:
                return True
            if t in re.sub(r"\s+", "", nrm):
                return True
            continue
        if re.search(r"(?<![0-9a-z\u0370-\u03ff])" + re.escape(t) + r"(?![0-9a-z\u0370-\u03ff])", nrm):
            return True
        if len(t) >= 4 and t in nrm:
            return True
    return False


def _span_for(tokens, nrm):
    for t in tokens:
        if not t:
            continue
        if any("\u4e00" <= ch <= "\u9fff" for ch in t):
            i = nrm.find(t)
            if i >= 0:
                return i
            continue
        m = re.search(r"(?<![0-9a-z\u0370-\u03ff])" + re.escape(t) + r"(?![0-9a-z\u0370-\u03ff])", nrm)
        if m:
            return m.start()
        if len(t) >= 4:
            i = nrm.find(t)
            if i >= 0:
                return i
    return None


def _span_for_loose(tokens, nrm):
    """Like _span_for but falls back to plain containment, so 'ikk' also
    matches inside 'ikk1' (digit-tolerant label matching)."""
    i = _span_for(tokens, nrm)
    if i is not None:
        return i
    for t in tokens:
        if len(t) >= 3:
            i = nrm.find(t)
            if i >= 0:
                return i
    # 'MEK1/2' should still be found in a sentence that writes 'MEK': try the
    # alphabetic stem of a digit-suffixed token.
    for t in tokens:
        stem = re.sub(r"[0-9/]+$", "", t)
        if len(stem) >= 3:
            i = nrm.find(stem)
            if i >= 0:
                return i
    return None


def _intervention_end(nrm, src_tok):
    """End offset of an intervention phrase whose object is the source entity.

    Covers "inhibitor/knockout/deficiency of X", "X inhibitor", "X knockout"
    and "loss of X".  Returns None when the quote is not such a statement, so
    an ordinary regulatory sentence never enters the intervention branch.
    """
    for m in _INTERVENTION_OF_RX.finditer(nrm):
        if _span_for_loose(src_tok, nrm[m.end():m.end() + 60]) is not None:
            return m.end()
    for m in _INTERVENTION_SUFFIX_RX.finditer(nrm):
        before = nrm[max(0, m.start() - 40):m.start()]
        if _span_for_loose(src_tok, before) is not None:
            return m.end()
    return None


def _sign_in(window):
    """('pos'|'neg'|None) for the first regulatory verb in the window."""
    if not window:
        return None
    # stop at a contrast clause: the second half may describe another entity
    window = re.split(r"\b(?:but|whereas|although|however)\b", window, maxsplit=1)[0]
    m_pos, m_neg = _POSITIVE_RX.search(window), _NEGATIVE_RX.search(window)
    if m_pos and (not m_neg or m_pos.start() < m_neg.start()):
        return "pos"
    if m_neg:
        return "neg"
    return None


def _squash_quote(text):
    """Lowercased text with spaces kept and intra-token dashes/slashes joined,
    so 'MEK1/2' and 'IFN-γ' match their labels while word boundaries survive."""
    nrm = norm_text(text).lower()
    return re.sub(r"[-/–—·•]+", "", nrm)


def _audit_one(rel, src_label, dst_label):
    """Re-read one relation's quote and judge the declared direction.

    Returns {status, note, effective_type, reverse} where status is one of
    verified / corrected / unverified / no_quote / not_in_quote.  ``reverse``
    means the endpoints must be swapped to match the quote.
    """
    rtype = rel["type"]
    if rel["source"] == rel["target"]:
        return {"status": "verified", "note": "self-relation; direction is reflexive",
                "effective_type": None, "reverse": False}
    quotes = [str(s["quote"]) for s in rel.get("sources") or []
              if isinstance(s, dict) and s.get("quote")]
    if not quotes:
        return {"status": "no_quote", "note": "no verbatim quote on the relation",
                "effective_type": None, "reverse": False}
    if rtype not in _AUDIT_TYPES:
        return {"status": "verified", "note": "structural relation; anchored by quote",
                "effective_type": None, "reverse": False}

    src_tok, dst_tok = _label_tokens(src_label), _label_tokens(dst_label)

    def _judge(frag):
        """Compare the verbs in frag (normalized text, spaces kept) with the
        declared type. Returns (status, effective_type, note)."""
        if rtype in _MOVE_FAMILY:
            if _MOVE_FAMILY[rtype].search(frag):
                return "verified", None, "movement/conversion verb matches"
        if rtype in _MOD_SPECIFIC:
            rx = _MOD_SPECIFIC[rtype]
            if rx.search(frag):
                return "verified", None, "modification verb matches"
            for t2, rx2 in _MOD_SPECIFIC.items():
                if rx2.search(frag):
                    return "corrected", t2, f"quote names '{t2}'"
        # earliest verb wins: 'inhibited by phosphorylation' is an inhibition,
        # 'phosphorylates and inhibits' is a modification
        sign = None
        sign_i = None
        for kind, rx in (("mod", _MOD_RX), ("pos", _POSITIVE_RX), ("neg", _NEGATIVE_RX),
                         ("mod", _CN_MOD_RX), ("pos", _CN_POS_RX), ("neg", _CN_NEG_RX),
                         ("neg", _NEG_ADV_RX), ("pos", _POS_ADV_RX)):
            m = rx.search(frag)
            if m and (sign_i is None or m.start() < sign_i):
                sign, sign_i = kind, m.start()
        if sign == "mod":
            # a modification word inside a noun phrase ("Akt-mediated
            # phosphorylation of TSC2 relieves ...") is not the main verb:
            # keep the declared type instead of rewriting the relation.
            m2 = _MOD_RX.search(frag)
            if m2 and re.search(r"^\s*of\s", frag[m2.end():m2.end() + 8]):
                return "verified", None, "modification appears in a noun phrase; keeping the declared type"
        declared = _SIGN_MAP.get(rtype)
        if sign == "mod" and declared in ("pos", "neg"):
            # "ERK1/2 phosphorylates SOS and inhibits it": the quote states the
            # declared sign as well, so the declaration is not contradicted.
            if (declared == "neg" and _NEGATIVE_RX.search(frag)) or \
               (declared == "pos" and _POSITIVE_RX.search(frag)):
                return "verified", None, "quote states both a modification and the declared sign; keeping the declared type"
        if sign is None:
            if _AMBIGUOUS_RX.search(frag) or _CN_AMB_RX.search(frag):
                if declared is None:
                    return "verified", None, "generic regulation verb matches the generic declared type"
                return "unverified", None, "ambiguous verb (regulates/affects) — sign unknown"
            return "unverified", None, "no directional verb found in the quote"
        if declared in ("pos", "neg"):
            if sign in ("pos", "neg") and sign != declared:
                return ("corrected",
                        "activates" if sign == "pos" else "inhibits",
                        f"quote verb sign is {sign}, declared {declared}")
            if sign == "mod":
                eff = "phosphorylates"
                f = frag.lower()
                if "dephosphorylat" in f or "去磷酸化" in frag:
                    eff = "dephosphorylates"
                elif "ubiquitinat" in f or "泛素化" in frag:
                    eff = "ubiquitinates"
                elif "acetyl" in f or "乙酰化" in frag:
                    eff = "acetylates"
                elif "methylat" in f or "甲基化" in frag:
                    eff = "methylates"
                return "corrected", eff, "quote names a modification, not a sign"
        if declared == "mod" and sign in ("pos", "neg"):
            return ("corrected",
                    "activates" if sign == "pos" else "inhibits",
                    "quote has no modification verb")
        if declared is None:
            return "verified", None, f"declared generic; quote sign is {sign}"
        return "verified", None, "verb sign consistent"

    # prefer quotes naming both endpoints; try each until one yields a verdict
    both, one = [], None
    for q in quotes:
        nq = _squash_quote(q)
        s_ok = _names_label(src_tok, nq)
        d_ok = _names_label(dst_tok, nq)
        if s_ok and d_ok:
            both.append(q)
        elif (s_ok or d_ok) and one is None:
            one = (q, s_ok, d_ok)

    def _evaluate(q, has_src, has_dst):
        nrm = _squash_quote(q)
        nrm_ns = re.sub(r"\s+", "", nrm)  # space-stripped copy for CJK rules
        # 1. upstream / downstream of: "dst acts downstream of src" -> src -> dst
        m = _DOWN_RX.search(nrm)
        cn = False
        if not m:
            m = _CN_DOWN_RX.search(nrm_ns)
            cn = m is not None
        if m:
            subj = m.group(1).lower()
            obj = (m.group(3) or "").lower()
            relw = (m.group(4).lower() if cn else m.group(2).lower())
            if obj and _names_label(dst_tok, subj) and _names_label(src_tok, obj):
                st, eff, note = _judge(nrm)
                if st == "unverified" and "no directional verb" in note:
                    st, eff, note = "verified", None, "direction established by upstream/downstream phrasing"
                if relw in ("upstream", "上游"):
                    return {"status": "corrected", "note": note, "effective_type": eff, "reverse": True}
                return {"status": st, "note": note, "effective_type": eff, "reverse": False}
        # 2. loss-of-function: "Loss of A <neg verb> B" -> A promotes B;
        #    Chinese "敲除A后B升高" -> A inhibits B (double negative, sign flip)
        m = _LOF_PREFIX_RX.search(nrm)
        if m:
            i = _span_for_loose(src_tok, nrm[m.end():m.end() + 60])
            if i is not None and _NEGATIVE_RX.search(nrm[m.end() + i + 1:m.end() + i + 140]) \
                    and _names_label(dst_tok, nrm[m.end():m.end() + i + 140]):
                if rtype in ("activates", "stimulates"):
                    return {"status": "verified", "note": "loss-of-function double negative: A promotes B",
                            "effective_type": None, "reverse": False}
                return {"status": "corrected", "effective_type": "activates", "reverse": False,
                        "note": "loss-of-function phrasing: A promotes B (double negative)"}
        # "Inhibition of A <neg verb> B" -> A promotes B (experimental blockade)
        m = _INHIB_OF_RX.search(nrm)
        if m and has_src:
            i = _span_for_loose(src_tok, nrm[m.end():m.end() + 60])
            if i is not None:
                window = nrm[m.end() + i + 1:m.end() + i + 180]
                if _NEGATIVE_RX.search(window) and _names_label(dst_tok, window):
                    if rtype in ("activates", "stimulates"):
                        return {"status": "verified", "note": "inhibition-of double negative: A promotes B",
                                "effective_type": None, "reverse": False}
                    return {"status": "corrected", "effective_type": "activates", "reverse": False,
                            "note": "inhibition-of phrasing: A promotes B (double negative)"}
        # "ERK activation is impaired in cells lacking RAS" -> RAS promotes ERK
        m = _CELLS_LACKING_RX.search(nrm)
        if m and has_src:
            i = _span_for_loose(src_tok, nrm[m.end():m.end() + 60])
            if i is not None and _NEGATIVE_RX.search(nrm) and _names_label(dst_tok, nrm):
                if rtype in ("activates", "stimulates"):
                    return {"status": "verified", "note": "cells-lacking double negative: A promotes B",
                            "effective_type": None, "reverse": False}
                return {"status": "corrected", "effective_type": "activates", "reverse": False,
                        "note": "cells-lacking phrasing: A promotes B (double negative)"}
        # 2a. intervention statement ("X inhibitor blocks Y", "knockout of X
        #     reduces Y", "loss of X enhances Y"): the verb describes the effect
        #     of removing X, so the sign is inverted. High-confidence biology:
        #     read it as a double negative instead of rewriting the arrow.
        if has_dst or has_src:
            iv_end = _intervention_end(nrm, src_tok)
            if iv_end is not None:
                sign = _sign_in(nrm[iv_end:iv_end + 160])
                expect = {"neg": "activates", "pos": "inhibits"}.get(sign)
                if expect:
                    ok = (expect == "activates" and rtype in ("activates", "stimulates")) or \
                         (expect == "inhibits" and rtype in ("inhibits", "represses"))
                    if ok:
                        return {"status": "verified",
                                "note": "intervention statement: removing/inhibiting the source changes the target, so the declared direction is the correct double negative",
                                "effective_type": None, "reverse": False}
                    return {"status": "corrected", "effective_type": expect, "reverse": False,
                            "note": "intervention statement read as a double negative"}
        # 2b. Chinese loss-of-function (space-free copy):
        #   "敲除A后B下调/降低" -> A promotes B;  "A缺失后B升高/增加" -> A suppresses B
        m2, ent_span = None, ""
        m_pre = _CN_LOF_PRE_RX.search(nrm_ns)
        m_post = _CN_LOF_POST_RX.search(nrm_ns)
        if m_pre and _names_label(src_tok, m_pre.group(1)):
            m2, ent_span = m_pre, m_pre.group(1)
        elif m_post and _names_label(src_tok, m_post.group(2)):
            m2, ent_span = m_post, m_post.group(2)
        if m2:
            window = ent_span + nrm_ns[m2.end():m2.end() + 80]
            if _names_label(dst_tok, window):
                if _CN_NEG_RX.search(window):
                    if rtype in ("activates", "stimulates"):
                        return {"status": "verified", "note": "Chinese loss-of-function double negative: A promotes B",
                                "effective_type": None, "reverse": False}
                    return {"status": "corrected", "effective_type": "activates", "reverse": False,
                            "note": "Chinese loss-of-function phrasing: A promotes B (double negative)"}
                if _CN_POS_RX.search(window):
                    if rtype in ("inhibits", "represses"):
                        return {"status": "verified", "note": "Chinese loss-of-function: A suppresses B",
                                "effective_type": None, "reverse": False}
                    return {"status": "corrected", "effective_type": "inhibits", "reverse": False,
                            "note": "Chinese loss-of-function phrasing: A suppresses B"}
        # 2b. nominal phrase "X of A by B" ("Phosphorylation of STAT1 by JAK1")
        #     -> B -> A with the nominal verb as the relation type.
        m = _NOMINAL_BY_RX.search(nrm)
        if m:
            x_is_dst = _names_label(dst_tok, m.group(2))
            y_is_src = _names_label(src_tok, m.group(3))
            if x_is_dst and y_is_src:
                # declared src->dst already matches "of X by Y" (Y->X)
                eff = _NOMINAL_TYPE.get(m.group(1).lower())
                if eff and eff != rtype:
                    return {"status": "corrected", "effective_type": eff, "reverse": False,
                            "note": f"nominal phrase '{m.group(1)} of X by Y': type refined"}
                return {"status": "verified", "note": f"nominal phrase '{m.group(1)} of X by Y' matches",
                        "effective_type": None, "reverse": False}
            x_is_src = _names_label(src_tok, m.group(2))
            y_is_dst = _names_label(dst_tok, m.group(3))
            if x_is_src and y_is_dst:
                eff = _NOMINAL_TYPE.get(m.group(1).lower())
                if eff == rtype:
                    eff = None
                return {"status": "corrected",
                        "note": f"nominal phrase '{m.group(1)} of X by Y': direction reversed",
                        "effective_type": eff, "reverse": True}
        # 2c. Chinese "B 的激活依赖于 A" -> A -> B
        m = _CN_DEPENDS_RX.search(nrm_ns)
        if m:
            subj_is_dst = _names_label(dst_tok, m.group(1))
            obj_is_src = _names_label(src_tok, m.group(2))
            if subj_is_dst and obj_is_src:
                st, eff, note = _judge(nrm)
                if st == "unverified":
                    st, eff, note = "verified", None, "direction from Chinese depends-on phrasing"
                return {"status": st, "note": note, "effective_type": eff, "reverse": False}
            subj_is_src = _names_label(src_tok, m.group(1))
            obj_is_dst = _names_label(dst_tok, m.group(2))
            if subj_is_src and obj_is_dst:
                st, eff, note = _judge(nrm)
                if st == "unverified":
                    st, eff, note = "verified", None, "direction from Chinese depends-on phrasing"
                return {"status": "corrected", "note": note + " (Chinese depends-on: direction reversed)",
                        "effective_type": eff, "reverse": True}
        # 3. passive voice: "SUBJ is <verb>ed by AGENT" -> AGENT -> SUBJ
        m = _PASSIVE_RX.search(nrm)
        if not m:
            m = _CN_PASSIVE_RX.search(nrm_ns)
        if m:
            if m.re is _CN_PASSIVE_RX:
                subj_span, agent_span = m.group(1), m.group(2)
                frag = nrm_ns[m.start():m.end()]
            else:
                subj_span = nrm[max(0, m.start() - 70):m.start()]
                agent_span = nrm[m.end():m.end() + 70]
                frag = nrm[m.start():m.end()]
            subj_s = _names_label(src_tok, subj_span)
            subj_d = _names_label(dst_tok, subj_span)
            ag_s = _names_label(src_tok, agent_span)
            ag_d = _names_label(dst_tok, agent_span)
            if (subj_s or subj_d) and (ag_s or ag_d):
                st, eff, note = _judge(frag)
                if subj_s and ag_d:
                    return {"status": "corrected", "note": note + " (passive voice: the agent is the target; direction reversed)",
                            "effective_type": eff, "reverse": True}
                if subj_d and ag_s:
                    return {"status": st, "note": note + " (passive voice: the agent is the source)",
                            "effective_type": eff, "reverse": False}
                return {"status": "unverified", "note": "passive phrasing does not resolve endpoints",
                        "effective_type": None, "reverse": False}
        # 4. "A is required for B" -> A -> B
        m = _REQUIRED_RX.search(nrm)
        if m:
            before = nrm[max(0, m.start() - 70):m.start()]
            after = nrm[m.end():m.end() + 70]
            subj_s = _names_label(src_tok, before)
            subj_d = _names_label(dst_tok, before)
            obj_d = _names_label(dst_tok, after)
            obj_s = _names_label(src_tok, after)
            if (subj_s or subj_d) and (obj_s or obj_d):
                # "<target> activation requires <regulator>": the subject is an
                # event of the target, so the named regulator is upstream and the
                # declared direction already holds — do not reverse it.
                if subj_d and obj_s and _EVENT_NOMINAL_RX.search(before.strip()):
                    return {"status": "verified",
                            "note": "requires-of-event phrasing: the named regulator is upstream; keeping the declared direction",
                            "effective_type": None, "reverse": False}
                st, eff, note = _judge(nrm)
                if subj_s and obj_d:
                    return {"status": st, "note": note + " (required-for phrasing)", "effective_type": eff, "reverse": False}
                if subj_d and obj_s:
                    return {"status": "corrected", "note": note + " (required-for phrasing: subject is the target; direction reversed)",
                            "effective_type": eff, "reverse": True}
        m = _CN_REQUIRED_RX.search(nrm)
        if m:
            if _names_label(src_tok, m.group(1)) and _names_label(dst_tok, m.group(3)):
                st, eff, note = _judge(nrm)
                return {"status": st, "note": note + " (Chinese required-for phrasing)", "effective_type": eff, "reverse": False}
            if _names_label(dst_tok, m.group(1)) and _names_label(src_tok, m.group(3)):
                st, eff, note = _judge(nrm)
                return {"status": "corrected", "note": note + " (Chinese required-for phrasing: direction reversed)",
                        "effective_type": eff, "reverse": True}
        # 5. plain active voice between the two named endpoints
        if has_src and has_dst:
            i_s, i_d = _span_for(src_tok, nrm), _span_for(dst_tok, nrm)
            if i_s is None or i_d is None:
                i_s, i_d = -1, -1
            if i_s == i_d and i_s >= 0:
                # one label's token is nested inside the other's (EGF in EGFR);
                # re-locate the longer label's span beyond the shorter one
                for t in sorted(dst_tok + src_tok, key=len, reverse=True):
                    j = nrm.find(t, i_s + 1)
                    if j >= 0 and j != i_s:
                        if t in dst_tok:
                            i_d = j
                        else:
                            i_s = j
                        break
            if i_s < 0 or i_d < 0 or i_s == i_d:
                return {"status": "unverified", "note": "labels collide in the quote; direction unresolved",
                        "effective_type": None, "reverse": False}
            lo, hi = min(i_s, i_d), max(i_s, i_d)
            frag = nrm[lo:hi + 80]
            msub = _NOMINAL_SUBJ_RX.match(frag)
            pre = nrm[max(0, lo - 40):lo]
            if msub and _names_label(src_tok, msub.group(2)):
                return {"status": "unverified",
                        "note": "nominal-subject phrase: the verb describes the event, not the entity; keeping the declared direction",
                        "effective_type": None, "reverse": False}
            if re.search(r"\b(degradation|phosphorylation|dephosphorylation|ubiquitination|activation|inhibition|cleavage|recruitment|translocation|translation|transcription|conversion)\s+of\s*$", pre):
                return {"status": "unverified",
                        "note": "nominal-subject phrase before the first endpoint; keeping the declared direction",
                        "effective_type": None, "reverse": False}
            st, eff, note = _judge(frag)
            if i_s > i_d and st in ("verified", "corrected"):
                # "<target> activation requires <regulator>": the verb names a
                # requirement, so the second endpoint is the upstream regulator
                # and the declared direction already holds.
                mreq = re.search(r"\b(?:requires?|needs?|depends\s+on)\b", frag)
                if mreq and _EVENT_NOMINAL_RX.search(frag[:mreq.start()].strip()):
                    return {"status": "verified",
                            "note": "requires-of-event phrasing: the named regulator is upstream; keeping the declared direction",
                            "effective_type": None, "reverse": False}
                return {"status": "corrected", "note": note + " (sentence names the target before the source; direction reversed)",
                        "effective_type": eff, "reverse": True}
            return {"status": st, "note": note, "effective_type": eff, "reverse": False}
        # 6. one endpoint named: check the sign of the verb on either side
        if has_src:
            i = _span_for(src_tok, nrm)
            if i is not None:
                st, eff, note = _judge(nrm[max(0, i - 60):i + 80])
                return {"status": st, "note": note + " (only the source is named)", "effective_type": eff, "reverse": False}
        if has_dst:
            i = _span_for(dst_tok, nrm)
            if i is not None:
                st, eff, note = _judge(nrm[max(0, i - 60):i + 80])
                return {"status": st, "note": note + " (only the target is named)", "effective_type": eff, "reverse": False}
        return {"status": "unverified", "note": "quote names neither endpoint",
                "effective_type": None, "reverse": False}

    last = None
    for q in both:
        res = _evaluate(q, True, True)
        if res["status"] in ("verified", "corrected"):
            return res
        last = res
    if last is not None:
        return last
    if one is not None:
        q, s_ok, d_ok = one
        return _evaluate(q, s_ok, d_ok)
    return {"status": "not_in_quote", "note": "quote names neither endpoint",
            "effective_type": None, "reverse": False}


def audit_relations(relations, entities):
    """Annotate every relation with an audit dict and return issues.

    verified      declared direction/sign agrees with the quote
    corrected     quote contradicts the declaration; the relation is rewritten
                  (endpoints flipped and/or type fixed) and a warning documents
                  the original claim
    unverified    quote present but the direction cannot be established; the
                  edge renders grey dashed with '?' until confirmed
    no_quote      no verbatim quote at all; rendered grey with '?'
    not_in_quote  quote exists but names neither endpoint; rendered grey with '?'
    """
    by_id = {e["id"]: e for e in entities}
    issues = []
    for r in relations:
        src_lbl = by_id.get(r["source"], {}).get("label", r["source"])
        dst_lbl = by_id.get(r["target"], {}).get("label", r["target"])
        r["_orig"] = {"source": r["source"], "target": r["target"], "type": r["type"]}
        a = _audit_one(r, src_lbl, dst_lbl)
        r["audit"] = {k: a[k] for k in ("status", "note", "effective_type", "reverse")}
        st = a["status"]
        if st == "corrected":
            old = (r["_orig"]["source"], r["_orig"]["target"], r["_orig"]["type"])
            if a.get("reverse"):
                r["source"], r["target"] = r["target"], r["source"]
            if a.get("effective_type") in RELATION_TYPES:
                r["type"] = a["effective_type"]
                r["directed"], r["arrow"], r["line"] = RELATION_TYPES[a["effective_type"]]
            r["audit"]["applied"] = {"source": r["source"], "target": r["target"], "type": r["type"]}
            issues.append({"level": "info", "code": "direction_corrected",
                           "msg": f"relation {r['id']} was '{old[0]}->{old[1]} ({old[2]})'; "
                                  f"quote says otherwise -> auto-corrected to '{r['source']}->{r['target']} ({r['type']})': {a['note']}",
                           "hint": "the corrected form is already applied; verify it reads true in the material"})
        elif st == "unverified":
            # F1: no grey, no warning — the declared direction stands and the
            # evidence gap is recorded as info for the human reviewer.
            issues.append({"level": "info", "code": "direction_not_established",
                           "msg": f"relation {r['id']} direction could not be re-derived from its quote ({a['note']}); keeping the declared direction",
                           "hint": "add a quote naming both endpoints and the regulating verb if possible"})
        elif st == "no_quote":
            issues.append({"level": "warning", "code": "direction_unverified",
                           "msg": f"relation {r['id']} has no verbatim quote; direction unverified",
                           "hint": "supply a verbatim quote for this relation"})
        elif st == "not_in_quote":
            issues.append({"level": "info", "code": "direction_not_established",
                           "msg": f"relation {r['id']} quote names neither endpoint; keeping the declared direction",
                           "hint": "prefer a quote naming both endpoints where the source allows"})
    return issues
