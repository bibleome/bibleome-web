"""Stage 4 (Task 3595): Strict Closed-Book Thesis-First Synthesizer via Grok CLI (0% GPU) + Auto-Repair."""
from __future__ import annotations

import json
import time
from typing import Any

from .answer_guard import verify_answer
from .config import GROK_MODEL, call_grok, extract_json_object, norm_lang


def _format_dossier_for_prompt(dossier: dict[str, Any]) -> str:
    """Serialize locked Evidence Dossier compactly with explicit short codes for closed-book synthesis."""
    lines: list[str] = []
    co = dossier.get("corpus_overview") or {}
    lines.append(f"## LOCKED EVIDENCE DOSSIER (sha256={dossier.get('dossier_sha256','')[:12]})")
    lines.append(f"- User Question: {dossier.get('query')}")
    lines.append(f"- Query Type: {dossier.get('query_type')}")
    lines.append(
        f"- Whole-Bible Unbiased Census (31,102 verses): {co.get('total_verses_matched', 0)} matched verses "
        f"(OT={co.get('ot_verses', 0)}, NT={co.get('nt_verses', 0)})"
    )
    if co.get("seed_lexicon"):
        lex_s = "; ".join(
            f"{x['strong_no']} {x['lemma']} ({x.get('gloss_zh') or x.get('gloss_en')}, df={x['df']})"
            for x in co["seed_lexicon"][:8]
        )
        lines.append(f"- Seed Lexical Family: {lex_s}")
    if co.get("genre_distribution"):
        gs = ", ".join(f"{g['genre_zh']}/{g['genre_en']} {g['pct']}% ({g['verses']}v)" for g in co["genre_distribution"][:6])
        lines.append(f"- Whole-Bible Genre Distribution: {gs}")

    if dossier.get("pmi"):
        lines.append("\n### [P#] Whole-Bible PMI Co-occurrence Signals (Unbiased across 31,102 verses)")
        for p in dossier["pmi"]:
            lines.append(
                f"- [{p['code']}] ({p['testament']}) {p['strong_no']} {p['lemma']} "
                f"({p.get('gloss_zh') or p.get('gloss_en')}) — PMI={p['pmi']}, co_verses={p['co_verses']}, df={p['df']}"
            )

    if dossier.get("lxx_bridges"):
        lines.append("\n### [L#] LXX Cross-Testament Lexical Bridges")
        for l in dossier["lxx_bridges"][:6]:
            lines.append(
                f"- [{l['code']}] {l['ot_strong']} ({l['ot_lemma']}: {l['ot_gloss']}) ↔ "
                f"{l['nt_strong']} ({l['nt_lemma']}: {l['nt_gloss']}) [score={l['score']}]"
            )

    cl = dossier.get("clustering") or {}
    if cl.get("clusters"):
        lines.append(
            f"\n### [C#] Unsupervised OIA Vector Clusters (n={cl.get('n_clustered_passages')}, k={cl.get('k')}, silhouette={cl.get('silhouette')})"
        )
        for c in cl["clusters"]:
            med = c["medoid"]
            terms = ", ".join((c.get("tfidf_terms") or [])[:5])
            genres = ", ".join(f"{g['genre']}({g['count']})" for g in (c.get("top_genres") or []))
            lines.append(
                f"- [{c['code']}] {c['size']} passages ({c['pct']}%) | Genres: {genres} | TF-IDF: {terms} | "
                f"Medoid: {med['ref']} ({med['title']}) — Principle: {med['principle']}"
            )
    else:
        lines.append(f"\n### [C#] Clustering Degraded: {cl.get('degraded_reason')}")

    if dossier.get("passages"):
        lines.append("\n### [V#] Top Grounded Passages (OIA + Bible Text)")
        for v in dossier["passages"][:10]:
            detail = v.get("principle") or v.get("excerpt") or ""
            th = (" | Theses: " + " ; ".join(v.get("theses") or [])) if v.get("theses") else ""
            lines.append(f"- [{v['code']}] {v['ref']} — {v['title']}: {detail[:220]}{th[:180]}")

    if dossier.get("motifs"):
        lines.append("\n### [M#] Canonical Meaning Network Motifs (4-Stage Arcs)")
        for m in dossier["motifs"][:4]:
            lines.append(
                f"- [{m['code']}] {m['title']} (OT {m['ot_books']}b / NT {m['nt_books']}b, {m['covered_passages']} passages): "
                f"{m['arc_summary'][:220]} | Shift: {m['meaning_shift'][:160]}"
            )

    if dossier.get("opposites"):
        lines.append("\n### [O#] Verified Canonical Opposite / Tension Pairs")
        for o in dossier["opposites"][:4]:
            lines.append(
                f"- [{o['code']}] ({o['tension_type']}) {o['ref_a']} ↔ {o['ref_b']} — {o['headline']} | "
                f"Clash: {o['clash'][:200]} | 4-Traditions: {o['four_traditions'][:200]}"
            )

    if dossier.get("tensions"):
        lines.append("\n### [T#] Multi-Tradition OIA Tension Index")
        for t in dossier["tensions"][:4]:
            trads = " / ".join(f"{x['tradition']}: {x['reading'][:90]}" for x in (t.get("traditions") or [])[:3])
            lines.append(f"- [{t['code']}] {t['ref']} — {t['issue'][:120]} | Readings: {trads}")

    if dossier.get("cross_lexical"):
        lines.append("\n### [X#] Verified OIA Cross-Lexical Deep Echoes (0 Shared Roots)")
        for x in dossier["cross_lexical"][:3]:
            lines.append(f"- [{x['code']}] {x['ref_a']} ↔ {x['ref_b']} (cos={x['cosine']}): {x['reason'][:200]}")

    if dossier.get("realia"):
        lines.append("\n### [R#] Historical Realia & Cultural Context")
        for r in dossier["realia"][:3]:
            lines.append(
                f"- [{r['code']}] ({r['culture_sphere']}) {r['title']}: {r['material_fact'][:200]}"
                + (f" | Contrast: {r['shared_vs_contrast'][:140]}" if r.get("shared_vs_contrast") else "")
            )

    if dossier.get("modern_dois"):
        lines.append("\n### [D#] Verified Modern Interdisciplinary Research (Real Peer-Reviewed DOIs & Classics)")
        for d in dossier["modern_dois"][:3]:
            dois_s = "; ".join(
                f"{'DOI ' if str(vr['doi']).startswith('10.') else 'Ref '}{vr['doi']} ({vr.get('year') or 'n.d.'}, {vr.get('venue','')})"
                for vr in (d.get("verified_dois") or [])[:2]
            )
            lines.append(
                f"- [{d['code']}] [{d['discipline']}] {d['title']}: {d['core_finding'][:200]} | Verified: {dois_s}"
            )

    cov = dossier.get("coverage_disclosure") or {}
    lines.append(f"\n### Sample Coverage & Bias Note (Program-Computed)\n- {cov.get('summary','')}")
    return "\n".join(lines)


def _build_closed_book_prompt(
    dossier: dict[str, Any],
    *,
    lang: str,
    repair_errors: list[str] | None = None,
) -> str:
    dossier_txt = _format_dossier_for_prompt(dossier)
    q_type = dossier.get("query_type", "concept")
    wl = dossier.get("whitelist") or {}
    allowed_codes_str = ", ".join(wl.get("allowed_codes") or [])

    if lang == "en":
        lang_rule = "Write 100% in clear, incisive, scholarly English. ZERO Chinese/CJK characters anywhere."
    else:
        lang_rule = "全篇使用流暢、精準、有神學深度的香港繁體中文（zh-HK），嚴禁任何簡體字或大陸慣用異體字（用「裡、為、啟、眾、群、教、真、著」）。"

    type_focus = {
        "concept": "Answer the definitional question directly first, showing what genuinely emerges from whole-Bible PMI co-occurrence ([P#]), LXX bridges ([L#]), and unsupervised clusters ([C#]) rather than generic textbook clichés.",
        "tension": "Directly confront the tension/apparent contradiction in the thesis, explain why both poles appear in Scripture using [O#]/[T#]/[V#], and map the four-tradition spectrum neutrally without partisan verdicts.",
        "situational": "Directly address the real-life struggle in the thesis, connecting grounded biblical passages ([V#]/[C#]/[O#]) with verified modern interdisciplinary studies ([D#]); zero toxic slogans, zero medical/financial directives, zero preachy imperatives.",
        "passage_history": "Directly explain the core argument, structure, and historical world of the requested passage/book using [V#]/[R#]/[M#]/[O#], honestly noting any partial OIA coverage.",
    }.get(q_type, "")

    repair_block = ""
    if repair_errors:
        repair_block = (
            "\n\n## PREVIOUS DRAFT FAILED DETERMINISTIC GUARDRAILS — FIX EVERY SINGLE ERROR BELOW:\n"
            + "\n".join(f"- {e}" for e in repair_errors)
            + "\n"
        )

    return f"""You are the **Bibleome Bottom-Up Closed-Book Synthesis Engine**.

## ABSOLUTE CLOSED-BOOK RULES (NON-NEGOTIABLE)
1. **THESIS-FIRST DIRECT & READABLE ANSWER**: Your `thesis` MUST answer the user's exact question head-on in 2–4 crystal-clear, natural, immediately readable sentences (zero jargon overload in sentence 1!). State the direct substantive answer clearly in plain human language, attach inline short codes like `[P1][C1][V1]` cleanly at clause ends, and place detailed PMI numbers, Strong's codes, and cluster % breakdowns in `dimensions` rather than cluttering the opening thesis.
2. **STRICT CLOSED-BOOK GROUNDING (QA_G1)**: You may ONLY cite Strong's numbers, Bible books/passages, and DOIs that EXPLICITLY appear in the Locked Evidence Dossier below. NEVER introduce any Strong's code, DOI, or verse citation from a Bible book NOT present in the Dossier!
3. **MANDATORY SHORT-CODE BINDING (QA_G2)**: Every core claim in `thesis`, every item in `dimensions`, and the `tensions_and_spectrum` and `historical_and_modern_dialogue` sections MUST include inline valid short codes like `[P1]`, `[C2]`, `[V1]`, `[M1]`, `[O1]`, `[T1]`, `[R1]`, `[D1]`. Valid codes for this dossier ONLY: `{allowed_codes_str}`.
4. **FOUR-TRADITION NEUTRALITY & TENSION PRESERVATION (QA_G3)**: Never make partisan sectarian decrees ("only true interpretation"). If `[O#]` or `[T#]` appear in the dossier, you MUST cite at least one `[O#]` or `[T#]` and preserve the real interpretive tension across Jewish, Eastern Orthodox, Catholic, and Protestant traditions where relevant.
5. **LANGUAGE PURITY (QA_G4)**: {lang_rule}
6. **QUERY-TYPE FOCUS ({q_type})**: {type_focus}
7. **NO SERMON CLICHÉS**: Avoid empty filler phrases. Let concrete quantitative patterns (PMI ratios, cluster shares, historical artifacts, real DOIs) carry the insight.

{dossier_txt}
{repair_block}

## REQUIRED OUTPUT FORMAT
Return ONLY one valid JSON object (no surrounding commentary) with these exact keys:
{{
  "thesis": "2-4 direct sentences answering the user question head-on, with inline short codes like [P1][C1][V1]",
  "dimensions": [
    {{
      "heading": "Concise emergent dimension title",
      "summary": "2-4 dense, evidence-grounded sentences with inline short codes",
      "codes": ["P1", "C1"]
    }}
  ],
  "tensions_and_spectrum": {{
    "summary": "2-4 sentences addressing counter-poles, negative mirrors, or apparent contradictions with [O#]/[T#]/[X#] codes",
    "traditions_note": "1-2 sentences neutrally mapping interpretive spectrum (or noting consensus/limits)",
    "codes": ["O1", "T1"]
  }},
  "historical_and_modern_dialogue": {{
    "summary": "2-4 sentences connecting ancient realia ([R#]) and/or verified modern peer-reviewed research ([D#], citing exact DOI only from dossier). If neither applies strongly, say so honestly.",
    "codes": ["R1", "D1"]
  }},
  "open_questions": [
    "Open-ended reflection/inquiry question 1 ending with ? or ？",
    "Open-ended reflection/inquiry question 2 ending with ? or ？"
  ]
}}
"""


def render_answer_markdown(answer: dict[str, Any], dossier: dict[str, Any], lang: str) -> str:
    """Deterministically render structured answer JSON + QA_G5 coverage disclosure into clean Markdown."""
    is_en = lang == "en"
    lines: list[str] = []
    lines.append(f"## {'Core Thesis' if is_en else '正面核心立論'}")
    lines.append(str(answer.get("thesis") or "").strip())
    lines.append("")

    dims = answer.get("dimensions") or []
    if dims:
        lines.append(f"## {'Data-Emergent Dimensions' if is_en else '由下而上浮現維度'}")
        for idx, d in enumerate(dims, start=1):
            if isinstance(d, dict):
                lines.append(f"### {idx}. {d.get('heading', '')}")
                lines.append(str(d.get("summary") or "").strip())
                lines.append("")

    ts = answer.get("tensions_and_spectrum") or {}
    if isinstance(ts, dict) and (ts.get("summary") or ts.get("traditions_note")):
        lines.append(f"## {'Tensions & Four-Tradition Spectrum' if is_en else '反面張力與四傳統光譜'}")
        if ts.get("summary"):
            lines.append(str(ts["summary"]).strip())
        if ts.get("traditions_note"):
            lines.append("")
            lines.append(f"> **{('Interpretive Spectrum' if is_en else '詮釋光譜')}**：{str(ts['traditions_note']).strip()}")
        lines.append("")

    hm = answer.get("historical_and_modern_dialogue") or {}
    if isinstance(hm, dict) and hm.get("summary"):
        lines.append(f"## {'Historical Realia & Modern Interdisciplinary Dialogue' if is_en else '歷史實境與現代跨學科對話'}")
        lines.append(str(hm["summary"]).strip())
        lines.append("")

    oq = answer.get("open_questions") or []
    if oq:
        lines.append(f"## {'Questions for Deeper Inquiry' if is_en else '延伸思考問題'}")
        for q in oq[:3]:
            lines.append(f"- {str(q).strip()}")
        lines.append("")

    # QA_G5: Program-computed mandatory coverage & sample-bias disclosure
    cov = dossier.get("coverage_disclosure") or {}
    cov_txt = cov.get("summary_en") if is_en else cov.get("summary_zh")
    if cov_txt:
        lines.append(f"---")
        lines.append(f"> **{'Coverage & Epistemic Boundary (Program-Computed)' if is_en else '數據覆蓋與樣本偏差聲明（程式自動計算）'}**：{cov_txt}")

    return "\n".join(lines).strip()


def synthesize_closed_book(
    dossier: dict[str, Any],
    *,
    lang: str | None = None,
    model: str = GROK_MODEL,
    max_repairs: int = 1,
    timeout: int = 180,
) -> dict[str, Any]:
    """Run Stage 4 Grok closed-book synthesis + Stage 5 QA_G1–QA_G5 guard + up to 1 auto-repair."""
    t0 = time.time()
    lang = norm_lang(lang or dossier.get("lang"))

    repair_errors: list[str] | None = None
    best_answer: dict[str, Any] | None = None
    best_report: dict[str, Any] | None = None
    attempts = 0

    for attempt in range(max_repairs + 1):
        attempts = attempt + 1
        prompt = _build_closed_book_prompt(dossier, lang=lang, repair_errors=repair_errors)
        raw = call_grok(prompt, model=model, timeout=timeout, reasoning_effort="low")
        parsed = extract_json_object(raw)
        sanitized, report = verify_answer(parsed, dossier, lang=lang)
        best_answer = sanitized
        best_report = report
        if report["passed"]:
            break
        repair_errors = report["errors"]

    assert best_answer is not None and best_report is not None
    md = render_answer_markdown(best_answer, dossier, lang)
    elapsed_ms = int((time.time() - t0) * 1000)

    return {
        "lang": lang,
        "model_used": model,
        "attempts": attempts,
        "elapsed_ms": elapsed_ms,
        "thesis_summary": str(best_answer.get("thesis") or "")[:600],
        "answer": best_answer,
        "answer_markdown": md,
        "guard_passed": bool(best_report["passed"]),
        "guard_report": best_report,
    }
