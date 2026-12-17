"""Stage 2B (Task 3590): 6-Layer Bibleome Dataome deterministic evidence assembler (0% GPU)."""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from typing import Any

import numpy as np

from .config import clean_en, load_modern_oia_embeddings, norm_lang
from .corpus_stats import compute_corpus_stats
from .semantic_retriever import semantic_search_passages


def _safe_json(raw: Any, default: Any) -> Any:
    if raw is None:
        return default
    if isinstance(raw, (list, dict)):
        return raw
    try:
        return json.loads(raw)
    except Exception:
        return default


def _format_ref(books_map: dict[int, dict[str, str]], b: int, c: int, vs: int, ve: int, lang: str) -> str:
    binfo = books_map.get(int(b), {"zh": f"書{b}", "en": f"Book {b}"})
    bname = binfo["en"] if lang == "en" else binfo["zh"]
    if vs == ve:
        return f"{bname} {c}:{vs}"
    return f"{bname} {c}:{vs}-{ve}"


def _extract_oia_summary(raw_content: Any, lang: str) -> dict[str, Any]:
    obj = _safe_json(raw_content, {})
    if not isinstance(obj, dict):
        return {}
    meta = obj.get("meta") if isinstance(obj.get("meta"), dict) else {}
    theses = []
    for t in (obj.get("theses") or [])[:3]:
        if isinstance(t, dict):
            s = t.get("claim") or t.get("statement") or t.get("thesis") or t.get("point") or ""
            if s:
                theses.append(str(s)[:220])
        elif isinstance(t, str) and t.strip():
            theses.append(t.strip()[:220])
    insight = ""
    ins = obj.get("insight")
    if isinstance(ins, dict):
        h = str(ins.get("headline") or "").strip()
        b = str(ins.get("body") or "").strip()
        insight = f"{h} — {b}"[:280] if h and b else (h or b)[:280]
    elif isinstance(ins, str):
        insight = ins[:280]
    tensions = []
    for tn in (obj.get("tensions") or [])[:2]:
        if isinstance(tn, dict):
            iss = tn.get("issue") or tn.get("question") or tn.get("tension") or ""
            if iss:
                tensions.append(str(iss)[:180])
    out = {
        "title": str(meta.get("title") or "")[:120],
        "principle": str(meta.get("principle") or "")[:240],
        "theses": theses,
        "insight": insight,
        "tensions": tensions,
    }
    if lang == "en":
        out["title"] = clean_en(out["title"])
        out["principle"] = clean_en(out["principle"])
        out["theses"] = [clean_en(x) for x in out["theses"] if clean_en(x)]
        out["insight"] = clean_en(out["insight"])
        out["tensions"] = [clean_en(x) for x in out["tensions"] if clean_en(x)]
    return out


def retrieve_six_layer_evidence(
    con,
    plan: dict[str, Any],
    *,
    skip_semantic: bool = False,
) -> dict[str, Any]:
    """Run Stage 2 across all 6 layers of Bibleome Dataome (0% GPU)."""
    lang = norm_lang(plan.get("lang"))
    q_type = plan.get("query_type", "concept")
    raw_query = plan.get("raw_query", "")
    strongs = list(plan.get("strongs") or [])
    book_refs = list(plan.get("book_refs") or [])
    motif_ids = list(plan.get("motif_ids") or [])
    hashtags = list(plan.get("hashtags") or [])
    keywords_en = list(plan.get("keywords_en") or [])
    keywords_zh = list(plan.get("keywords_zh") or [])

    # 1. Whole-Bible unbiased stats + PMI + LXX bridges
    corpus_stats = compute_corpus_stats(con, strongs=strongs, book_refs=book_refs, top_pmi=10)
    effective_strongs = corpus_stats.get("seed_strongs") or strongs

    # 2. Pure-CPU bge-m3 semantic dual-track retrieval (OIA + ALL 5,883 Bible passages!)
    sem_res: dict[str, Any] = {"query_vec": None, "oia_hits": [], "passage_hits": []}
    if not skip_semantic:
        extra_p = list(plan.get("search_phrases") or []) or list(keywords_en[:4])
        sem_res = semantic_search_passages(
            raw_query,
            con=con,
            top_oia=35 if q_type in ("situational", "tension") else 25,
            top_all_passages=25,
            extra_phrases=extra_p,
        )

    with con.cursor() as cur:
        cur.execute("SELECT book_no, name_zh, name_en, osis FROM books")
        books_map = {int(r[0]): {"zh": r[1], "en": r[2], "osis": r[3]} for r in cur.fetchall()}

        cur.execute("SELECT COUNT(DISTINCT passage_id) FROM passage_ai WHERE retired=0 AND kind='interpret' AND lang=%s", (lang,))
        oia_corpus_count = int((cur.fetchone() or [0])[0])

        # --- Collect candidate passage_ids with provenance & score ---
        pid_scores: dict[int, float] = {}
        pid_sources: dict[int, set[str]] = {}

        def _add_pid(pid: int, score: float, src: str):
            pid = int(pid)
            pid_scores[pid] = pid_scores.get(pid, 0.0) + score
            pid_sources.setdefault(pid, set()).add(src)

        # (a) Explicit book_refs passages (highest priority for passage_history)
        if book_refs:
            for ref in book_refs[:4]:
                bno = ref["book_no"]
                ch = ref.get("chapter")
                vs = ref.get("v_start")
                if ch and vs:
                    cur.execute(
                        "SELECT passage_id FROM passages WHERE method='algo3' AND book_no=%s AND chapter=%s AND v_start<=%s AND v_end>=%s LIMIT 5",
                        (bno, ch, vs, vs),
                    )
                elif ch:
                    cur.execute(
                        "SELECT passage_id FROM passages WHERE method='algo3' AND book_no=%s AND chapter=%s ORDER BY v_start LIMIT 15",
                        (bno, ch),
                    )
                else:
                    cur.execute(
                        "SELECT passage_id FROM passages WHERE method='algo3' AND book_no=%s ORDER BY chapter, v_start LIMIT 25",
                        (bno,),
                    )
                for (pid,) in cur.fetchall():
                    _add_pid(pid, 4.0, "book_ref")

        # (b) Passages containing seed Strong's — IDF-weighted so rare precise terms (e.g. G2086/G571/H2859) beat generic high-df noise!
        if effective_strongs:
            ph = ",".join(["%s"] * len(effective_strongs))
            cur.execute(
                f"SELECT strong_no, df FROM strong_word_families WHERE strong_no IN ({ph})",
                effective_strongs,
            )
            df_lookup = {r[0]: int(r[1] or 50) for r in cur.fetchall()}
            cur.execute(
                f"""SELECT p.passage_id, w.strong_no,
                           COUNT(DISTINCT CONCAT(w.book_no,':',w.chapter,':',w.verse)) AS v_hits
                    FROM words w
                    JOIN passages p
                      ON p.method='algo3' AND p.book_no=w.book_no AND p.chapter=w.chapter
                     AND w.verse BETWEEN p.v_start AND p.v_end
                    WHERE w.strong_no IN ({ph})
                    GROUP BY p.passage_id, w.strong_no""",
                effective_strongs,
            )
            p_idf_acc: dict[int, float] = {}
            p_distinct_s: dict[int, set[str]] = {}
            for pid, sno, vh in cur.fetchall():
                pid = int(pid)
                df = df_lookup.get(sno, 80)
                idf = math.log(31102.0 / (5.0 + df)) / 8.0  # ~0.35 for df=1000, ~1.05 for df=1
                p_idf_acc[pid] = p_idf_acc.get(pid, 0.0) + idf * (1.0 + 0.35 * math.log2(1 + int(vh)))
                p_distinct_s.setdefault(pid, set()).add(sno)
            # Multi-seed intersection bonus (e.g. G2086 + G571 in the same passage!)
            ranked_s_pids = sorted(
                ((pid, sc + 0.9 * max(0, len(p_distinct_s[pid]) - 1)) for pid, sc in p_idf_acc.items()),
                key=lambda x: -x[1],
            )[:90]
            for pid, sc in ranked_s_pids:
                _add_pid(pid, min(4.2, sc), "strongs")

        # (c) Semantic OIA meaning vector hits
        for h in sem_res.get("oia_hits") or []:
            weight = 3.4 if q_type in ("situational", "tension") else 1.8
            _add_pid(h["passage_id"], weight * float(h["sim"]), "semantic_oia")

        # (d) Semantic whole-Bible 5,883 algo3 passage hits (100% 66-book coverage!)
        sem_all_weight = 4.6 if q_type in ("situational", "tension") else 3.0
        for h in sem_res.get("passage_hits") or []:
            if h.get("passage_id"):
                _add_pid(int(h["passage_id"]), sem_all_weight * float(h["sim"]), "semantic_all")

        # (e) Hashtag-linked passages
        if hashtags:
            ph = ",".join(["%s"] * len(hashtags))
            cur.execute(
                f"""SELECT passage_id, SUM(weight) AS wsum
                    FROM oia_passage_hashtags
                    WHERE active=1 AND slug IN ({ph})
                    GROUP BY passage_id
                    ORDER BY wsum DESC
                    LIMIT 30""",
                hashtags,
            )
            for pid, wsum in cur.fetchall():
                _add_pid(pid, min(2.5, float(wsum or 1.0)), "hashtag")

        # (f) Motif anchor passages
        if motif_ids:
            ph = ",".join(["%s"] * len(motif_ids))
            cur.execute(
                f"""SELECT passage_id, is_anchor
                    FROM motif_passage_map
                    WHERE motif_id IN ({ph}) AND is_anchor = 1
                    LIMIT 30""",
                motif_ids,
            )
            for (pid, _) in cur.fetchall():
                _add_pid(pid, 1.4, "motif_anchor")

        # --- Fetch metadata + OIA + actual Bible text for top candidate passages ---
        ranked_pids = [pid for pid, _ in sorted(pid_scores.items(), key=lambda kv: -kv[1])][:120]
        passages_all: list[dict[str, Any]] = []
        oia_passages: list[dict[str, Any]] = []

        if ranked_pids:
            ph = ",".join(["%s"] * len(ranked_pids))
            cur.execute(
                f"""SELECT p.passage_id, p.book_no, p.chapter, p.v_start, p.v_end,
                           p.title_zh, p.title_en, p.principle
                    FROM passages p
                    WHERE p.passage_id IN ({ph})""",
                ranked_pids,
            )
            p_meta = {}
            for r in cur.fetchall():
                p_meta[int(r[0])] = {
                    "passage_id": int(r[0]),
                    "book_no": int(r[1]),
                    "chapter": int(r[2]),
                    "v_start": int(r[3]),
                    "v_end": int(r[4]),
                    "title_zh": r[5] or "",
                    "title_en": r[6] or "",
                    "principle_col": r[7] or "",
                }

            # Pull best active passage_ai (prefer requested lang, fallback en/zh-HK)
            cur.execute(
                f"""SELECT passage_id, lang, prompt_ver, content
                    FROM passage_ai
                    WHERE retired=0 AND kind='interpret' AND passage_id IN ({ph})
                    ORDER BY (lang = %s) DESC, prompt_ver DESC, ai_id DESC""",
                ranked_pids + [lang],
            )
            ai_map: dict[int, dict[str, Any]] = {}
            for pid, plang, pver, content in cur.fetchall():
                pid = int(pid)
                if pid not in ai_map:
                    ai_map[pid] = {
                        "lang": plang,
                        "prompt_ver": int(pver or 0),
                        "oia": _extract_oia_summary(content, lang),
                    }

            # Assemble ranked passage list
            for pid in ranked_pids:
                m = p_meta.get(pid)
                if not m:
                    continue
                ref_zh = _format_ref(books_map, m["book_no"], m["chapter"], m["v_start"], m["v_end"], "zh-HK")
                ref_en = _format_ref(books_map, m["book_no"], m["chapter"], m["v_start"], m["v_end"], "en")
                ai = ai_map.get(pid)
                rec = {
                    "passage_id": pid,
                    "book_no": m["book_no"],
                    "chapter": m["chapter"],
                    "v_start": m["v_start"],
                    "v_end": m["v_end"],
                    "ref_zh": ref_zh,
                    "ref_en": ref_en,
                    "ref": ref_en if lang == "en" else ref_zh,
                    "title": (ai["oia"].get("title") if ai else "") or (m["title_en"] if lang == "en" else m["title_zh"]) or ref_zh,
                    "score": round(pid_scores.get(pid, 0.0), 3),
                    "sources": sorted(pid_sources.get(pid, set())),
                    "has_oia": bool(ai and (ai["oia"].get("principle") or ai["oia"].get("theses"))),
                    "oia_ver": ai["prompt_ver"] if ai else 0,
                    "oia": ai["oia"] if ai else {},
                    "excerpt": "",
                }
                passages_all.append(rec)
                if rec["has_oia"]:
                    oia_passages.append(rec)

            # Attach actual Bible verse excerpt for top 14 passages (crucial for non-OIA books like Habakkuk!)
            trans = "web" if lang == "en" else "cut"
            for rec in passages_all[:14]:
                cur.execute(
                    """SELECT verse, text FROM verses
                       WHERE translation=%s AND book_no=%s AND chapter=%s AND verse BETWEEN %s AND %s
                       ORDER BY verse LIMIT 6""",
                    (trans, rec["book_no"], rec["chapter"], rec["v_start"], rec["v_end"]),
                )
                vtxt = " ".join(f"[{v}] {str(t).replace(' ', '' if trans=='cut' else ' ').strip()}" for v, t in cur.fetchall())
                rec["excerpt"] = vtxt[:360]

        # --- Layer B: Canonical Motifs (182 verified) ---
        top_pids = [p["passage_id"] for p in passages_all[:60]]
        motifs: list[dict[str, Any]] = []
        motif_score: Counter = Counter()
        for mid in motif_ids:
            motif_score[mid] += 5
        if top_pids:
            ph = ",".join(["%s"] * len(top_pids))
            cur.execute(
                f"""SELECT mpm.motif_id, COUNT(*) AS cnt, SUM(mpm.is_anchor) AS anc
                    FROM motif_passage_map mpm
                    JOIN canonical_motifs cm ON cm.motif_id = mpm.motif_id AND cm.status='verified'
                    WHERE mpm.passage_id IN ({ph})
                    GROUP BY mpm.motif_id
                    ORDER BY (SUM(mpm.is_anchor)*2 + COUNT(*)) DESC
                    LIMIT 10""",
                top_pids,
            )
            for mid, cnt, anc in cur.fetchall():
                motif_score[int(mid)] += int(cnt) + 2 * int(anc or 0)
        # Also match motif titles directly against query keywords
        cur.execute("SELECT motif_id, title_zh, title_en, slug FROM canonical_motifs WHERE status='verified'")
        q_low = raw_query.lower()
        for mid, tzh, ten, slug in cur.fetchall():
            if any(k in (tzh or "") for k in keywords_zh[:5] if len(k) >= 2) or any(k in (ten or "").lower() for k in keywords_en[:5] if len(k) >= 4):
                motif_score[int(mid)] += 4

        best_mids = [mid for mid, _ in motif_score.most_common(5)]
        if best_mids:
            ph = ",".join(["%s"] * len(best_mids))
            cur.execute(
                f"""SELECT motif_id, slug, title_zh, title_en, arc_summary_zh, arc_summary_en,
                           meaning_shift_zh, meaning_shift_en, open_tension_zh, open_tension_en,
                           ot_books, nt_books, covered_passages
                    FROM canonical_motifs
                    WHERE motif_id IN ({ph})""",
                best_mids,
            )
            m_by_id = {}
            for r in cur.fetchall():
                m_by_id[int(r[0])] = {
                    "motif_id": int(r[0]),
                    "slug": r[1],
                    "title": clean_en(r[3]) if lang == "en" else (r[2] or r[3]),
                    "arc_summary": (clean_en(r[5]) if lang == "en" else (r[4] or r[5]))[:300],
                    "meaning_shift": (clean_en(r[7]) if lang == "en" else (r[6] or r[7]))[:240],
                    "open_tension": (clean_en(r[9]) if lang == "en" else (r[8] or r[9]))[:220],
                    "ot_books": int(r[10] or 0),
                    "nt_books": int(r[11] or 0),
                    "covered_passages": int(r[12] or 0),
                }
            motifs = [m_by_id[mid] for mid in best_mids if mid in m_by_id]

        # --- Layer C1: Verified Canonical Opposite / Tension Pairs (41 pairs) ---
        opposites: list[dict[str, Any]] = []
        cur.execute(
            """SELECT opp_id, pid_a, pid_b, book_a, ch_a, vs_a, book_b, ch_b, vs_b,
                      ref_a_zh, ref_a_en, ref_b_zh, ref_b_en, tension_type, critic_score,
                      headline_zh, headline_en, clash_zh, clash_en,
                      context_diff_zh, context_diff_en, four_traditions_zh, four_traditions_en
               FROM oia_opposite_pairs
               WHERE status='verified'"""
        )
        top_pid_set = set(top_pids)
        top_book_set = {r["book_no"] for r in book_refs} | {p["book_no"] for p in passages_all[:15]}
        opp_scored = []
        for r in cur.fetchall():
            sc = 0.0
            if int(r[1]) in top_pid_set:
                sc += 5.0
            if int(r[2]) in top_pid_set:
                sc += 5.0
            blob_zh = f"{r[15] or ''} {r[17] or ''} {r[19] or ''}"
            blob_en = f"{r[16] or ''} {r[18] or ''} {r[20] or ''}".lower()
            for kw in keywords_zh[:6]:
                if len(kw) >= 2 and kw in blob_zh:
                    sc += 2.5
            for kw in keywords_en[:6]:
                if len(kw) >= 4 and kw in blob_en:
                    sc += 2.5
            if int(r[3]) in top_book_set or int(r[6]) in top_book_set:
                sc += 0.5
            if sc >= 2.5:
                opp_scored.append((sc + 0.2 * float(r[14] or 0), {
                    "opp_id": int(r[0]),
                    "pid_a": int(r[1]),
                    "pid_b": int(r[2]),
                    "book_a": int(r[3]), "ch_a": int(r[4]), "vs_a": int(r[5]),
                    "book_b": int(r[6]), "ch_b": int(r[7]), "vs_b": int(r[8]),
                    "ref_a": clean_en(r[10]) if lang == "en" else (r[9] or r[10]),
                    "ref_b": clean_en(r[12]) if lang == "en" else (r[11] or r[12]),
                    "tension_type": r[13] or "",
                    "headline": clean_en(r[16]) if lang == "en" else (r[15] or r[16]),
                    "clash": (clean_en(r[18]) if lang == "en" else (r[17] or r[18]))[:280],
                    "context_diff": (clean_en(r[20]) if lang == "en" else (r[19] or r[20]))[:240],
                    "four_traditions": (clean_en(r[22]) if lang == "en" else (r[21] or r[22]))[:280],
                }))
        opp_scored.sort(key=lambda x: -x[0])
        opposites = [x[1] for x in opp_scored[:5]]

        # --- Layer C2: OIA Tension Index (14,916 multi-tradition readings!) ---
        tensions_idx: list[dict[str, Any]] = []
        if top_pids:
            ph = ",".join(["%s"] * len(top_pids[:35]))
            cur.execute(
                f"""SELECT passage_id, book_no, chapter, v_start, v_end, issue_text, tradition, reading_text
                    FROM oia_tension_index
                    WHERE is_active=1 AND lang=%s AND passage_id IN ({ph})
                    ORDER BY tid DESC
                    LIMIT 40""",
                [lang] + top_pids[:35],
            )
            grouped_issues: dict[tuple[int, str], dict[str, Any]] = {}
            for pid, b, c, vs, ve, issue, trad, reading in cur.fetchall():
                key = (int(pid), str(issue or "")[:80])
                if key not in grouped_issues:
                    grouped_issues[key] = {
                        "passage_id": int(pid),
                        "book_no": int(b), "chapter": int(c), "v_start": int(vs), "v_end": int(ve),
                        "ref": _format_ref(books_map, b, c, vs, ve, lang),
                        "issue": clean_en(issue) if lang == "en" else str(issue or ""),
                        "traditions": [],
                    }
                if len(grouped_issues[key]["traditions"]) < 4:
                    grouped_issues[key]["traditions"].append({
                        "tradition": str(trad or ""),
                        "reading": (clean_en(reading) if lang == "en" else str(reading or ""))[:180],
                    })
            tensions_idx = [v for v in grouped_issues.values() if len(v["traditions"]) >= 2][:6]

        # --- Layer D: OIA Cross-Lexical Deep Echoes (49 verified) ---
        cross_lexical: list[dict[str, Any]] = []
        if top_pids:
            ph = ",".join(["%s"] * len(top_pids[:40]))
            cur.execute(
                f"""SELECT edge_id, pid_a, pid_b, ref_a_zh, ref_a_en, ref_b_zh, ref_b_en,
                           cosine, critic_score, reason_zh, reason_en
                    FROM oia_cross_lexical_edges
                    WHERE status='verified' AND (pid_a IN ({ph}) OR pid_b IN ({ph}))
                    ORDER BY critic_score DESC, cosine DESC
                    LIMIT 4""",
                top_pids[:40] + top_pids[:40],
            )
            for r in cur.fetchall():
                cross_lexical.append({
                    "edge_id": int(r[0]),
                    "pid_a": int(r[1]), "pid_b": int(r[2]),
                    "ref_a": clean_en(r[4]) if lang == "en" else (r[3] or r[4]),
                    "ref_b": clean_en(r[6]) if lang == "en" else (r[5] or r[6]),
                    "cosine": round(float(r[7] or 0), 3),
                    "reason": (clean_en(r[10]) if lang == "en" else (r[9] or r[10]))[:260],
                })

        # --- Layer E: Historical Realia & Archaeology (124 atoms) ---
        realia: list[dict[str, Any]] = []
        cur.execute(
            """SELECT atom_id, category, culture_sphere, title_zh, title_en, triggers_json,
                      material_fact_zh, material_fact_en, shared_vs_contrast_zh, shared_vs_contrast_en,
                      modern_misreading_trap_zh, modern_misreading_trap_en, consensus_tier
               FROM historical_realia
               WHERE status='active' OR status='verified' OR status IS NULL"""
        )
        seed_strong_set = set(effective_strongs)
        top_p_coords = {(p["book_no"], p["chapter"]) for p in passages_all[:25]}
        realia_scored = []
        for r in cur.fetchall():
            trig = _safe_json(r[5], {})
            sc = 0.0
            for s in (trig.get("strongs") or []):
                if s in seed_strong_set:
                    sc += 4.0
            for rf in (trig.get("refs") or []):
                b = int(rf.get("b") or 0)
                c = int(rf.get("c") or 0)
                if (b, c) in top_p_coords:
                    sc += 3.0
                elif any(br["book_no"] == b and (not br.get("chapter") or br["chapter"] == c) for br in book_refs):
                    sc += 4.5
            t_zh = str(r[3] or "") + " " + str(r[6] or "")
            t_en = (str(r[4] or "") + " " + str(r[7] or "")).lower()
            for kw in keywords_zh[:6]:
                if len(kw) >= 2 and kw in t_zh:
                    sc += 2.0
            for kw in keywords_en[:6]:
                if len(kw) >= 4 and kw in t_en:
                    sc += 2.0
            if sc >= 3.0:
                realia_scored.append((sc, {
                    "atom_id": r[0],
                    "category": r[1] or "",
                    "culture_sphere": r[2] or "",
                    "title": (clean_en(r[4]) if lang == "en" else (r[3] or r[4] or ""))[:140],
                    "material_fact": (clean_en(r[7]) if lang == "en" else (r[6] or r[7] or ""))[:280],
                    "shared_vs_contrast": (clean_en(r[9]) if lang == "en" else (r[8] or r[9] or ""))[:220],
                    "misreading_trap": (clean_en(r[11]) if lang == "en" else (r[10] or r[11] or ""))[:200],
                    "tier": r[12] or "tier_1",
                }))
        realia_scored.sort(key=lambda x: -x[0])
        realia = [x[1] for x in realia_scored[:4]]

        # --- Layer F1: Pastoral Struggles & Hashtags ---
        pastoral: list[dict[str, Any]] = []
        if top_pids or hashtags:
            conds, params = [], []
            if top_pids:
                conds.append("passage_id IN (" + ",".join(["%s"] * len(top_pids[:30])) + ")")
                params.extend(top_pids[:30])
            if hashtags:
                conds.append("slug IN (" + ",".join(["%s"] * len(hashtags)) + ")")
                params.extend(hashtags)
            if conds:
                cur.execute(
                    f"""SELECT slug, label_zh, label_en, domain, emotion, COUNT(*) AS cnt
                        FROM pastoral_struggle_map
                        WHERE {' OR '.join(conds)}
                        GROUP BY slug, label_zh, label_en, domain, emotion
                        ORDER BY cnt DESC LIMIT 6""",
                    params,
                )
                for r in cur.fetchall():
                    pastoral.append({
                        "slug": r[0],
                        "label": clean_en(r[2]) if lang == "en" else (r[1] or r[2]),
                        "domain": r[3] or "",
                        "emotion": r[4] or "",
                        "passages": int(r[5]),
                    })

        # --- Layer F2: Modern Interdisciplinary Verified DOI Units (140 units + modern_sources_cache) ---
        modern_dois: list[dict[str, Any]] = []
        # Collect candidate hashtags from plan + retrieved passages
        rel_hashtags = set(hashtags)
        if top_pids:
            ph = ",".join(["%s"] * len(top_pids[:20]))
            cur.execute(
                f"""SELECT slug, COUNT(*) AS c
                    FROM oia_passage_hashtags
                    WHERE active=1 AND layer=2 AND passage_id IN ({ph})
                    GROUP BY slug ORDER BY c DESC LIMIT 6""",
                top_pids[:20],
            )
            for (sl, _) in cur.fetchall():
                rel_hashtags.add(sl)

        # Score modern_oia_units in requested lang (fallback en)
        cur.execute(
            """SELECT m.unit_id, m.discipline, m.title, m.subtitle, m.content,
                      GROUP_CONCAT(mh.slug SEPARATOR ',') AS slugs
               FROM modern_oia_units m
               LEFT JOIN modern_oia_hashtags mh ON mh.unit_id = m.unit_id AND mh.active=1
               WHERE m.lang = %s AND m.mc_status = 'verified'
               GROUP BY m.unit_id, m.discipline, m.title, m.subtitle, m.content""",
            (lang,),
        )
        m_rows = cur.fetchall()
        if not m_rows and lang != "en":
            cur.execute(
                """SELECT m.unit_id, m.discipline, m.title, m.subtitle, m.content,
                          GROUP_CONCAT(mh.slug SEPARATOR ',') AS slugs
                   FROM modern_oia_units m
                   LEFT JOIN modern_oia_hashtags mh ON mh.unit_id = m.unit_id AND mh.active=1
                   WHERE m.lang = 'en' AND m.mc_status = 'verified'
                   GROUP BY m.unit_id, m.discipline, m.title, m.subtitle, m.content"""
            )
            m_rows = cur.fetchall()

        # Also boost by 2-char zh bigrams from query for robust zh matching on modern titles/subtitles
        zh_terms = list(keywords_zh[:8])
        for zq in re.findall(r"[\u4e00-\u9fff]{2,}", raw_query):
            for i in range(0, len(zq) - 1):
                bg = zq[i : i + 2]
                if bg not in {"什麼", "甚麼", "聖經", "如何", "怎麼", "面對", "是否", "矛盾", "衝突", "現代", "研究", "對話", "基督", "督徒", "一個", "我們", "還是", "或者"} and bg not in zh_terms:
                    zh_terms.append(bg)

        # Compute pure-CPU bge-m3 cosine similarity against all verified modern_oia_units (0% GPU!)
        mod_vec_sims: dict[str, float] = {}
        q_vec = sem_res.get("query_vec")
        if q_vec is not None:
            m_uids, m_langs, m_vecs = load_modern_oia_embeddings()
            if m_uids.size > 0 and m_vecs.shape[1] == q_vec.shape[0]:
                mask = (m_langs == lang)
                if not np.any(mask):
                    mask = (m_langs == "en")
                sub_uids = m_uids[mask]
                sub_sims = m_vecs[mask] @ q_vec
                for uid_k, sim_v in zip(sub_uids, sub_sims):
                    mod_vec_sims[str(uid_k)] = float(sim_v)

        mod_scored = []
        for uid, disc, title, subtitle, content, slugs_str in m_rows:
            u_slugs = set((slugs_str or "").split(",")) if slugs_str else set()
            sc = 0.0
            vsim = mod_vec_sims.get(str(uid), 0.0)
            if vsim >= 0.42:
                sc += 12.0 * (vsim - 0.35)  # Strong semantic anchor: 0.55 -> +2.4, 0.65 -> +3.6, 0.72 -> +4.4
            overlap = rel_hashtags & u_slugs
            sc += 2.2 * len(overlap)
            blob = f"{title or ''} {subtitle or ''} {uid or ''}"
            blob_low = blob.lower()
            for kw in zh_terms[:14]:
                if len(kw) >= 2 and kw in blob:
                    sc += 1.4
            for kw in keywords_en[:8]:
                if len(kw) >= 4 and kw in blob_low:
                    sc += 1.8
            for sl in u_slugs:
                sl_words = [w for w in sl.split("-") if len(w) >= 4]
                if any(w in q_low for w in sl_words):
                    sc += 1.8
            if sc >= 2.2:
                mod_scored.append((sc, uid, disc, title, subtitle, content, sorted(overlap)))

        mod_scored.sort(key=lambda x: -x[0])
        chosen_mod = mod_scored[:4]
        all_source_ids: list[str] = []
        parsed_mods = []
        for sc, uid, disc, title, subtitle, content, overlap in chosen_mod:
            obj = _safe_json(content, {})
            meta = obj.get("meta") if isinstance(obj.get("meta"), dict) else {}
            obs = obj.get("observations") or []
            unit_sids: list[str] = []
            top_obs_points: list[str] = []
            for o in obs[:3]:
                if isinstance(o, dict):
                    pt = str(o.get("point") or "")[:200]
                    if pt:
                        top_obs_points.append(pt)
                    for sid in (o.get("source_ids") or []):
                        s_str = str(sid).strip()
                        if s_str and s_str not in unit_sids:
                            unit_sids.append(s_str)
                            if s_str not in all_source_ids:
                                all_source_ids.append(s_str)
            # Prioritize doi: sources first
            unit_sids.sort(key=lambda s: (0 if s.startswith("doi:") else 1, s))
            parsed_mods.append({
                "unit_id": uid,
                "discipline": disc,
                "title": clean_en(title) if lang == "en" else (title or ""),
                "core_finding": (clean_en(meta.get("core_finding")) if lang == "en" else str(meta.get("core_finding") or ""))[:260],
                "observations": [clean_en(p) if lang == "en" else p for p in top_obs_points[:2]],
                "shared_hashtags": overlap,
                "source_ids": unit_sids[:3],
            })

        # Look up verified bibliographic metadata in modern_sources_cache (is_retracted=0)
        src_meta_map: dict[str, dict[str, Any]] = {}
        if all_source_ids:
            ph = ",".join(["%s"] * len(all_source_ids))
            cur.execute(
                f"""SELECT source_id, title, year, venue, citation_count, url
                    FROM modern_sources_cache
                    WHERE source_id IN ({ph}) AND (is_retracted = 0 OR is_retracted IS NULL)""",
                all_source_ids,
            )
            for sid, stitle, yr, venue, cites, url in cur.fetchall():
                doi_clean = sid[4:] if sid.startswith("doi:") else sid
                src_meta_map[sid] = {
                    "source_id": sid,
                    "doi": doi_clean,
                    "title": (stitle or "")[:140],
                    "year": int(yr) if yr else None,
                    "venue": (venue or "")[:80],
                    "citations": int(cites or 0),
                    "url": url or f"https://doi.org/{doi_clean}",
                }

        for pm in parsed_mods:
            verified_refs = [src_meta_map[sid] for sid in pm["source_ids"] if sid in src_meta_map]
            if verified_refs:
                pm["verified_dois"] = verified_refs
                modern_dois.append(pm)

    return {
        "plan": plan,
        "oia_corpus_count": oia_corpus_count,
        "corpus_stats": corpus_stats,
        "query_vec": sem_res.get("query_vec"),
        "passages_all": passages_all,
        "oia_passages": oia_passages,
        "motifs": motifs,
        "opposites": opposites,
        "tensions_index": tensions_idx,
        "cross_lexical": cross_lexical,
        "realia": realia,
        "pastoral": pastoral,
        "modern_dois": modern_dois,
    }
