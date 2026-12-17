"""Stage 5A (Task 3596): Deterministic QA_G1–QA_G5 Zero-Hallucination & Neutrality Guardrails (0% GPU)."""
from __future__ import annotations

import re
from typing import Any

from .config import clean_en, has_cjk, norm_lang, norm_strong, sanitize_zh_hk
from .router import BOOK_ALIASES

_SHORT_CODE_RE = re.compile(r"\[([PLCVMOTXRD]\d{1,2})\]")
_STRONG_MENTION_RE = re.compile(r"\b([HG]0*\d{1,5})\b", re.I)
_DOI_RE = re.compile(r"\b(10\.\d{4,9}/[A-Za-z0-9._;()/:+-]+)")

_PARTISAN_PHRASES = [
    "唯一正確的解釋",
    "唯一正統的解讀",
    "其他宗派皆錯",
    "only true interpretation",
    "the only orthodox view",
    "proves catholics are wrong",
    "proves protestants are wrong",
    "must stop taking medication",
    "停止服藥",
    "只要有信心就不會焦慮",
    "焦慮只是缺乏信心",
]


def _walk_strings(obj: Any) -> list[str]:
    out: list[str] = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, list):
        for x in obj:
            out.extend(_walk_strings(x))
    elif isinstance(obj, dict):
        for v in obj.values():
            out.extend(_walk_strings(v))
    return out


def _sanitize_tree(obj: Any, lang: str) -> Any:
    if isinstance(obj, str):
        return clean_en(obj) if lang == "en" else sanitize_zh_hk(obj)
    if isinstance(obj, list):
        return [_sanitize_tree(x, lang) for x in obj]
    if isinstance(obj, dict):
        return {k: _sanitize_tree(v, lang) for k, v in obj.items()}
    return obj


def _extract_cited_codes(text: str) -> list[str]:
    # Support both [P1] and [P1, C2] / [P1][C2]
    codes: list[str] = []
    for m in re.finditer(r"\[([PLCVMOTXRD]\d{1,2}(?:\s*[,，、/]\s*[PLCVMOTXRD]\d{1,2})*)\]", text or ""):
        for c in re.findall(r"[PLCVMOTXRD]\d{1,2}", m.group(1)):
            if c not in codes:
                codes.append(c)
    return codes


def verify_answer(
    answer_obj: dict[str, Any],
    dossier: dict[str, Any],
    *,
    lang: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run deterministic QA_G1–QA_G5 checks; returns (sanitized_answer_obj, guard_report)."""
    lang = norm_lang(lang or dossier.get("lang"))
    wl = dossier.get("whitelist") or {}
    allowed_codes = set(wl.get("allowed_codes") or [])
    allowed_strongs = set(wl.get("allowed_strongs") or [])
    allowed_dois = {d.lower().rstrip(".,;)]") for d in (wl.get("allowed_dois") or [])}
    allowed_books = set(int(b) for b in (wl.get("allowed_books") or []))

    # QA_G4 sanitization pass first (zh-HK OpenCC+HK variants; en strict check)
    pre_cjk_violation = False
    if lang == "en":
        raw_all = " ".join(_walk_strings(answer_obj))
        pre_cjk_violation = has_cjk(raw_all)
    sanitized = _sanitize_tree(answer_obj, lang)

    all_text = "\n".join(_walk_strings(sanitized))
    errors: list[str] = []
    warnings: list[str] = []

    # --- QA_G1: Whitelist Zero-Hallucination (Strong's, DOIs, and explicit chapter:verse refs) ---
    bad_strongs = []
    for m in _STRONG_MENTION_RE.finditer(all_text):
        ns = norm_strong(m.group(1))
        if ns and ns not in allowed_strongs:
            if ns not in bad_strongs:
                bad_strongs.append(ns)
    if bad_strongs:
        errors.append(f"QA_G1_HALLUCINATED_STRONGS: Strong's numbers not in dossier whitelist: {bad_strongs}")

    bad_dois = []
    for m in _DOI_RE.finditer(all_text):
        doi = m.group(1).lower().rstrip(".,;)]\"'")
        if doi not in allowed_dois:
            if doi not in bad_dois:
                bad_dois.append(doi)
    if bad_dois:
        errors.append(f"QA_G1_HALLUCINATED_DOIS: DOIs not in dossier whitelist: {bad_dois}")

    # Check explicit chapter:verse citations against allowed_books
    bad_book_refs = []
    for name, bno in BOOK_ALIASES.items():
        if len(name) < 2 or (name.isascii() and len(name) < 3):
            continue
        pat = (rf"\b{re.escape(name)}\s+\d{{1,3}}:\d{{1,3}}" if name.isascii() else rf"{re.escape(name)}\s*\d{{1,3}}[:：]\d{{1,3}}")
        for m in re.finditer(pat, all_text.lower() if name.isascii() else all_text):
            if bno not in allowed_books:
                ref_s = m.group(0)
                if ref_s not in bad_book_refs:
                    bad_book_refs.append(ref_s)
    if bad_book_refs:
        errors.append(f"QA_G1_OUT_OF_DOSSIER_VERSES: Verse citations from books outside dossier: {bad_book_refs[:6]}")

    # --- QA_G2: Short-Code Validity & Binding Rate >= 90% ---
    cited_codes = _extract_cited_codes(all_text)
    # Also check explicit `codes` arrays inside answer_obj
    for sec in (sanitized.get("dimensions") or []):
        if isinstance(sec, dict):
            for c in (sec.get("codes") or []):
                cs = str(c).strip("[] ")
                if cs and cs not in cited_codes:
                    cited_codes.append(cs)
    for k in ("tensions_and_spectrum", "historical_and_modern_dialogue"):
        blk = sanitized.get(k)
        if isinstance(blk, dict):
            for c in (blk.get("codes") or []):
                cs = str(c).strip("[] ")
                if cs and cs not in cited_codes:
                    cited_codes.append(cs)

    invalid_codes = [c for c in cited_codes if c not in allowed_codes]
    if invalid_codes:
        errors.append(f"QA_G2_INVALID_CODES: Short codes not in dossier: {invalid_codes}")

    # Check binding coverage across thesis + dimensions
    thesis_txt = str(sanitized.get("thesis") or "").strip()
    if len(thesis_txt) < 30:
        errors.append("QA_G2_EMPTY_THESIS: Thesis statement missing or too short (<30 chars)")

    units_checked = 0
    units_bound = 0
    if thesis_txt:
        units_checked += 1
        if any(c in allowed_codes for c in _extract_cited_codes(thesis_txt)):
            units_bound += 1

    dims = sanitized.get("dimensions") or []
    if not isinstance(dims, list) or len(dims) < 2:
        errors.append("QA_G2_FEW_DIMENSIONS: Must provide at least 2 data-emergent dimensions")
    else:
        for d in dims:
            if not isinstance(d, dict):
                continue
            units_checked += 1
            d_txt = f"{d.get('heading','')} {d.get('summary','')}"
            d_codes = set(_extract_cited_codes(d_txt)) | {str(c).strip("[] ") for c in (d.get("codes") or [])}
            if d_codes & allowed_codes:
                units_bound += 1

    binding_rate = round(units_bound / max(1, units_checked), 3)
    if binding_rate < 0.90:
        errors.append(f"QA_G2_LOW_BINDING_RATE: Only {units_bound}/{units_checked} ({binding_rate*100:.0f}%) core units bound to valid short codes (required >=90%)")

    # --- QA_G3: Four-Tradition Neutrality & Tension Preservation ---
    low_all = all_text.lower()
    partisan_hits = [p for p in _PARTISAN_PHRASES if p.lower() in low_all]
    if partisan_hits:
        errors.append(f"QA_G3_PARTISAN_OR_UNSAFE: Disallowed absolute/unsafe phrases: {partisan_hits}")

    has_opp_or_t = bool((dossier.get("opposites") or []) or (dossier.get("tensions") or []))
    cited_tension = any(c.startswith(("O", "T", "X")) for c in cited_codes if c in allowed_codes)
    if has_opp_or_t and not cited_tension:
        errors.append("QA_G3_MISSING_TENSION_CITATION: Dossier contains opposite/tension evidence ([O#]/[T#]), but answer cited none")

    # --- QA_G4: Language Purity (evaluated on generated answer text BEFORE attaching bilingual metadata) ---
    en_cjk_leak = bool(lang == "en" and has_cjk(" ".join(_walk_strings(sanitized))))
    if en_cjk_leak:
        errors.append("QA_G4_EN_CJK_LEAK: CJK characters detected in English output")
    if pre_cjk_violation:
        warnings.append("QA_G4_CLEANED_EN_CJK: Stripped stray CJK chars from English draft")

    # --- QA_G5: Mandatory Deterministic Coverage & Bias Disclosure Attachment ---
    raw_cov = dict(dossier.get("coverage_disclosure") or {})
    if lang == "en":
        # Strip Chinese keys on EN responses so EN JSON payload stays 100% 0-CJK
        raw_cov.pop("summary_zh", None)
        raw_cov["over_represented_genres"] = [
            {k: v for k, v in g.items() if k != "genre_zh"} for g in (raw_cov.get("over_represented_genres") or [])
        ]
        raw_cov["under_represented_genres"] = [
            {k: v for k, v in g.items() if k != "genre_zh"} for g in (raw_cov.get("under_represented_genres") or [])
        ]
    sanitized["coverage_disclosure"] = raw_cov
    sanitized["cited_codes"] = [c for c in cited_codes if c in allowed_codes]

    report = {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "binding_rate": binding_rate,
        "cited_code_count": len(sanitized["cited_codes"]),
        "cited_tension": cited_tension,
        "checks": {
            "QA_G1_whitelist": not (bad_strongs or bad_dois or bad_book_refs),
            "QA_G2_binding": (not invalid_codes) and (binding_rate >= 0.90) and (len(thesis_txt) >= 30),
            "QA_G3_neutral_tension": (not partisan_hits) and (not has_opp_or_t or cited_tension),
            "QA_G4_lang_purity": not en_cjk_leak,
            "QA_G5_coverage_attached": bool(sanitized.get("coverage_disclosure")),
        },
    }
    return sanitized, report
