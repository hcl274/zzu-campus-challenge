"""Evidence ledger (facts.json) support for the scientific graphical-abstract skill.

Purpose
-------
The Agent records each verbatim quote from the source materials exactly once,
in a ``facts.json`` file keyed by fact id (``F1..Fn``).  Specs then reference
facts only by id (``"sources": ["F3"]``), and ``expand_sources`` resolves the
ids back into the verbatim quotes right before rendering/verification.  Any
id that cannot be resolved raises ``FactError``: unresolved references are
never silently passed through, so a hand-transcribed quote with a typo or a
missing fact fails loudly instead of reaching the output.

Limitations
-----------
* ``facts.json`` must be authored by the Agent itself, by verbatim copy-paste
  from the material (paraphrasing breaks word-for-word verification).
  ``build_fact_list`` is a placeholder that only prints a template; it does
  not extract text from any file.
* Only JSON is supported; ids must be F<number> (other keys are kept but
  warned about); every fact needs a non-empty string ``text``.
* ``expand_sources`` knows the facts.json path only when the dict comes from
  ``load_facts`` (it returns a dict subclass that remembers the origin path);
  for plain dicts the error message says "facts file: unknown".
"""

import json
import os
import re
import sys
from typing import Any, Optional

__all__ = [
    "FactError",
    "load_facts",
    "validate_fact",
    "expand_sources",
    "build_fact_list",
]

_FACT_ID_RE = re.compile(r"^F[1-9][0-9]*$")
# Permissive sanity check for locators: must start with a letter-ish token
# followed by a number (p3, [p3:M], para 3, Fig. 2B, Sec. 3.1, ...) or with
# a bare digit/number. "???" and friends are flagged as unusual.
_LOCATOR_OK_RE = re.compile(r"^\s*(\[?[A-Za-z]{1,12}[.\s:>-]*\d|\d|\[?\d).*$")


class FactError(Exception):
    """facts.json missing / malformed, or a referenced fact id unresolved.

    Every message lists all affected ids (all missing refs / all unusable
    entries) and the facts.json path, so a whole batch can be fixed in one
    pass.  Unresolved ids are never silently dropped.
    """


class FactsDict(dict):
    """dict returned by ``load_facts``; remembers the origin path so later
    ``FactError`` messages from ``expand_sources`` can name the file."""

    __slots__ = ("source_path",)

    def __init__(
        self,
        *args: Any,
        source_path: Optional[str] = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.source_path = source_path


def load_facts(path: str) -> dict:
    """Read facts.json -> {"F1": {...}, ...}.

    Rules:
    * top level must be a JSON object (dict); keys look like F1..Fn (other
      keys are kept but produce a warning);
    * each entry is a dict with "text" (verbatim quote, required, non-empty),
      "locator" (e.g. "p3" or "[p3:M]" or "para 3"), "source" (material file
      name or path), and optional "note";
    * empty / missing / non-string text -> FactError; missing or unreadable
      file, or invalid JSON -> FactError (message contains the path and the
      reason).  All unusable entries are reported in one raise.

    Soft problems (text > 30 words, missing/odd locator, missing source) are
    reported as warnings on stderr via :func:`validate_fact`.
    """
    path = os.fspath(path)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except FileNotFoundError as exc:
        raise FactError(f"facts file not found: {path} ({exc})") from exc
    except IsADirectoryError as exc:
        raise FactError(f"facts path is a directory, not a file: {path} ({exc})") from exc
    except OSError as exc:
        raise FactError(f"cannot read facts file: {path} ({exc})") from exc
    except json.JSONDecodeError as exc:
        raise FactError(f"facts file {path} has invalid JSON: {exc}") from exc

    if not isinstance(raw, dict):
        raise FactError(
            f"facts file {path}: top-level value must be a JSON object (dict), "
            f"got {type(raw).__name__}"
        )

    # nested format: {"paper": {...}, "facts": [{"id": "F1", "text": ...}, ...]}
    # (used by the real-paper test materials) -> flatten to the flat contract
    if "facts" in raw and isinstance(raw["facts"], list):
        flat: dict = {}
        for item in raw["facts"]:
            if not isinstance(item, dict):
                raise FactError(f"facts file {path}: entries under 'facts' must be objects")
            fid = str(item.get("id") or "")
            if not fid:
                raise FactError(f"facts file {path}: entry under 'facts' without 'id'")
            flat[fid] = {k: v for k, v in item.items() if k != "id"}
        raw = flat

    facts: FactsDict = FactsDict(source_path=path)
    problems: list[tuple[str, str]] = []
    warnings: list[str] = []

    for key, entry in raw.items():
        if not _FACT_ID_RE.match(str(key)):
            warnings.append(
                f"facts warning: {path}: key {key!r} is not a fact id like F1..Fn"
            )
        if not isinstance(entry, dict):
            problems.append((str(key), "entry is not a JSON object"))
            continue
        text = entry.get("text")
        if not isinstance(text, str):
            problems.append((str(key), "'text' missing or not a string"))
            continue
        if not text.strip():
            problems.append((str(key), "'text' is empty"))
            continue
        facts[str(key)] = entry
        warnings.extend(validate_fact(str(key), entry))

    if problems:
        ids = ", ".join(repr(k) for k, _ in problems)
        detail = "; ".join(f"{k!r}: {why}" for k, why in problems)
        raise FactError(f"facts file {path}: unusable entries [{ids}] - {detail}")

    for w in warnings:
        print(w, file=sys.stderr)
    return facts


def validate_fact(fact_id: str, fact: dict) -> list[str]:
    """Return warnings (never raises) for one fact entry.

    Warns when: text is > 30 words (suggest trimming or re-numbering into
    several facts); locator is missing or its format looks odd; source is
    missing.
    """
    warnings: list[str] = []

    text = fact.get("text")
    if isinstance(text, str):
        n_words = len(text.split())
        if n_words > 30:
            warnings.append(
                f"facts warning: {fact_id}: text is {n_words} words (>30); "
                "consider trimming it or splitting it into several facts and "
                "re-numbering"
            )

    locator = fact.get("locator")
    if locator is None or (isinstance(locator, str) and not locator.strip()):
        warnings.append(
            f"facts warning: {fact_id}: locator missing "
            "(give e.g. 'p3' or '[p3:M]' or 'para 3')"
        )
    elif not isinstance(locator, str):
        warnings.append(
            f"facts warning: {fact_id}: locator is not a string: {locator!r}"
        )
    elif not _LOCATOR_OK_RE.match(locator) and not re.search(r"[\u4e00-\u9fff]", locator):
        warnings.append(
            f"facts warning: {fact_id}: locator format unusual: {locator!r} "
            "(expected something like 'p3', '[p3:M]', 'para 3')"
        )

    source = fact.get("source")
    if source is None or (isinstance(source, str) and not source.strip()):
        warnings.append(
            f"facts warning: {fact_id}: source (material file name/path) missing"
        )

    return warnings


def expand_sources(sources: list, facts: dict) -> list[dict]:
    """Expand spec source references into verbatim facts.

    Each item of ``sources`` is "F3" (str) or {"ref": "F3", "note": "..."}
    (dict).  Returns ``[{"id": "F3", "text": str, "locator": str,
    "source": str, "note": str|None}, ...]`` preserving input order.  The
    per-item ``note`` (when given) overrides the fact-level ``note``.

    Any ref missing from ``facts`` raises ``FactError`` listing ALL missing
    ids (plus the facts.json path when the dict came from ``load_facts``).
    Entries without usable verbatim text and malformed source items also
    raise; nothing is silently dropped.
    """
    if not isinstance(sources, list):
        raise FactError(f"sources must be a list, got {type(sources).__name__}")
    if not isinstance(facts, dict):
        raise FactError("facts must be a dict (ideally from load_facts)")

    path = getattr(facts, "source_path", None)
    origin = f"; facts file: {path}" if path else "; facts file: unknown"

    expanded: list[dict] = []
    missing: list[str] = []
    broken: list[str] = []
    malformed: list[str] = []

    for item in sources:
        note = None
        if isinstance(item, str):
            ref = item
        elif isinstance(item, dict) and isinstance(item.get("ref"), str):
            ref = item["ref"]
            note = item.get("note")
        else:
            malformed.append(repr(item))
            continue

        if ref not in facts:
            if ref not in missing:
                missing.append(ref)
            continue

        fact = facts[ref]
        if (
            not isinstance(fact, dict)
            or not isinstance(fact.get("text"), str)
            or not fact["text"].strip()
        ):
            if ref not in broken:
                broken.append(ref)
            continue

        expanded.append(
            {
                "id": ref,
                "text": fact["text"],
                "locator": fact.get("locator"),
                "source": fact.get("source"),
                "note": note if note is not None else fact.get("note"),
            }
        )

    errs: list[str] = []
    if missing:
        errs.append(f"unresolved fact ids: {missing}")
    if broken:
        errs.append(f"fact ids without usable verbatim text: {broken}")
    if malformed:
        errs.append(f"malformed source entries (need 'F3' or {{'ref': 'F3'}}): {malformed}")
    if errs:
        raise FactError("; ".join(errs) + origin)
    return expanded


def build_fact_list(material_path: str | None) -> None:
    """Placeholder CLI helper (returns None).

    ``facts.json`` should be authored by the Agent itself as verbatim
    excerpts copy-pasted from the source material -- paraphrased quotes break
    word-for-word verification.  This function only prints that notice and a
    template; it performs no extraction and writes no file.
    """
    print(
        "facts.json should be authored by the Agent as verbatim excerpts "
        "copy-pasted from the source material (not paraphrased)."
    )
    print(
        "This helper is a placeholder: it only prints the template below; "
        "it extracts nothing from the material."
    )
    template = {
        "F1": {
            "text": "<verbatim quote copy-pasted from the material>",
            "locator": "<page/paragraph, e.g. 'p3', '[p3:M]', 'para 3'>",
            "source": "<material file name or path>",
        }
    }
    print(json.dumps(template, ensure_ascii=False, indent=2))
    if material_path:
        print(f"Material to excerpt verbatim: {material_path}")
    return None
