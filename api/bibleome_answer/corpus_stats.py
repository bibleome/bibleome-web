"""Stage 2A (Task 3589): Whole-Bible (31,102 verses) unbiased genre distribution, PMI co-occurrence & LXX bridge (0% GPU)."""
from __future__ import annotations

import math
from collections import Counter
from typing import Any

from .config import GENRE_ZH, genre_of

TOTAL_OT_VERSES = 23145
TOTAL_NT_VERSES = 7957
TOTAL_VERSES = 31102


def compute_corpus_stats(
    con,
    *,
    strongs: list[str],
    book_refs: list[dict[str, Any]] | None = None,
    top_pmi: int = 10,
) -> dict[str, Any]:
    """Compute unbiased whole-Bible stats + PMI co-occurrence + LXX cross-testament bridge."""
    ot_seed = sorted({s for s in strongs if s.startswith("H")})
    nt_seed = sorted({s for s in strongs if s.startswith("G")})
    all_seed = ot_seed + nt_seed

    out: dict[str, Any] = {
        "seed_strongs": all_seed,
        "seed_lexicon": [],
        "total_verses_matched": 0,
        "ot_verses": 0,
        "nt_verses": 0,
        "genre_distribution": [],
        "top_books": [],
        "pmi_ot": [],
        "pmi_nt": [],
        "lxx_bridges": [],
        "matched_verse_keys": [],  # list of (book_no, chapter, verse) capped for downstream passage mapping
    }

    with con.cursor() as cur:
        # Load book name lookup
        cur.execute("SELECT book_no, name_zh, name_en, osis FROM books")
        books_map = {int(r[0]): {"zh": r[1], "en": r[2], "osis": r[3]} for r in cur.fetchall()}

        # If no Strong's seeds (e.g. pure book/chapter query like Romans 8), extract top distinctive Strong's in those refs!
        if not all_seed and book_refs:
            conds, params = [], []
            for r in book_refs[:4]:
                if r.get("chapter"):
                    conds.append("(w.book_no=%s AND w.chapter=%s)")
                    params.extend([r["book_no"], r["chapter"]])
                else:
                    conds.append("(w.book_no=%s)")
                    params.append(r["book_no"])
            if conds:
                cur.execute(
                    f"""SELECT w.strong_no, COUNT(*) AS local_cnt
                        FROM words w
                        WHERE ({' OR '.join(conds)}) AND w.strong_no IS NOT NULL AND w.strong_no != ''
                        GROUP BY w.strong_no
                        ORDER BY local_cnt DESC
                        LIMIT 60""",
                    params,
                )
                cand_cnts = [(r[0], int(r[1])) for r in cur.fetchall()]
                if cand_cnts:
                    cph = ",".join(["%s"] * len(cand_cnts))
                    cur.execute(
                        f"SELECT strong_no, df FROM strong_word_families WHERE is_stopword=0 AND df>=3 AND strong_no IN ({cph})",
                        [c[0] for c in cand_cnts],
                    )
                    df_map = {r[0]: int(r[1]) for r in cur.fetchall()}
                    ranked = sorted(
                        [(s, cnt / math.log(10 + df_map[s])) for s, cnt in cand_cnts if s in df_map],
                        key=lambda x: -x[1],
                    )
                    inferred = [s for s, _ in ranked[:8]]
                    ot_seed = sorted({s for s in inferred if s.startswith("H")})
                    nt_seed = sorted({s for s in inferred if s.startswith("G")})
                    all_seed = ot_seed + nt_seed
                    out["seed_strongs"] = all_seed
                    out["seeds_inferred_from_book_refs"] = True

        if not all_seed:
            return out

        def _fetch_zh_gloss_map(strong_list: list[str]) -> dict[str, str]:
            if not strong_list:
                return {}
            zph = ",".join(["%s"] * len(strong_list))
            cur.execute(
                f"SELECT strong_no, zh, f FROM zh_gloss WHERE strong_no IN ({zph}) ORDER BY f DESC",
                strong_list,
            )
            zm: dict[str, str] = {}
            for s, zh, _ in cur.fetchall():
                if s not in zm and zh:
                    zm[s] = str(zh)
            return zm

        # 1. Seed lexicon details
        ph = ",".join(["%s"] * len(all_seed))
        zh_seed_map = _fetch_zh_gloss_map(all_seed)
        cur.execute(
            f"""SELECT strong_no, testament, lemma, translit, gloss_en, df
                FROM strong_word_families
                WHERE strong_no IN ({ph})""",
            all_seed,
        )
        for r in cur.fetchall():
            out["seed_lexicon"].append({
                "strong_no": r[0],
                "testament": r[1],
                "lemma": r[2] or "",
                "translit": r[3] or "",
                "gloss_en": r[4] or "",
                "gloss_zh": zh_seed_map.get(r[0], ""),
                "df": int(r[5] or 0),
            })

        # 2. Whole-Bible matching verses across ALL 31,102 verses
        cur.execute(
            f"""SELECT DISTINCT book_no, chapter, verse
                FROM words
                WHERE strong_no IN ({ph})""",
            all_seed,
        )
        matched_verses = [(int(r[0]), int(r[1]), int(r[2])) for r in cur.fetchall()]
        out["total_verses_matched"] = len(matched_verses)
        ot_v = [v for v in matched_verses if v[0] <= 39]
        nt_v = [v for v in matched_verses if v[0] >= 40]
        out["ot_verses"] = len(ot_v)
        out["nt_verses"] = len(nt_v)
        out["matched_verse_keys"] = matched_verses[:1200]

        genre_ctr = Counter(genre_of(b) for b, _, _ in matched_verses)
        total_m = max(1, len(matched_verses))
        out["genre_distribution"] = [
            {
                "genre_en": g,
                "genre_zh": GENRE_ZH.get(g, g),
                "verses": cnt,
                "pct": round(100.0 * cnt / total_m, 1),
            }
            for g, cnt in genre_ctr.most_common()
        ]

        book_ctr = Counter(b for b, _, _ in matched_verses)
        out["top_books"] = [
            {
                "book_no": b,
                "name_zh": books_map.get(b, {}).get("zh", str(b)),
                "name_en": books_map.get(b, {}).get("en", str(b)),
                "verses": cnt,
                "pct": round(100.0 * cnt / total_m, 1),
            }
            for b, cnt in book_ctr.most_common(10)
        ]

        # 3. Pure PMI co-occurrence (OT and NT separately so language bases stay mathematically clean!)
        def _compute_pmi_side(side_seed: list[str], n_side_verses: int, total_corpus: int) -> list[dict[str, Any]]:
            if not side_seed or n_side_verses < 3:
                return []
            ph_s = ",".join(["%s"] * len(side_seed))
            # Fast single-table co-occurrence aggregation on words (uses k_strong + k_ref indexes, zero collation mix!)
            cur.execute(
                f"""SELECT w2.strong_no,
                           COUNT(DISTINCT CONCAT(w2.book_no, ':', w2.chapter, ':', w2.verse)) AS co_cnt
                    FROM (
                        SELECT DISTINCT book_no, chapter, verse
                        FROM words
                        WHERE strong_no IN ({ph_s})
                    ) mv
                    JOIN words w2
                      ON w2.book_no = mv.book_no AND w2.chapter = mv.chapter AND w2.verse = mv.verse
                    WHERE w2.strong_no IS NOT NULL AND w2.strong_no != ''
                      AND w2.strong_no NOT IN ({ph_s})
                    GROUP BY w2.strong_no
                    HAVING co_cnt >= 3
                    ORDER BY co_cnt DESC
                    LIMIT 300""",
                side_seed + side_seed,
            )
            co_rows = [(r[0], int(r[1])) for r in cur.fetchall()]
            if not co_rows:
                return []
            c_strongs = [r[0] for r in co_rows]
            cph = ",".join(["%s"] * len(c_strongs))
            cur.execute(
                f"""SELECT strong_no, lemma, gloss_en, df
                    FROM strong_word_families
                    WHERE is_stopword = 0 AND df >= 5 AND strong_no IN ({cph})""",
                c_strongs,
            )
            swf_map = {r[0]: (r[1] or "", r[2] or "", int(r[3] or 1)) for r in cur.fetchall()}
            zh_map = _fetch_zh_gloss_map(list(swf_map.keys()))

            scored = []
            for strong_no, co_cnt in co_rows:
                if strong_no not in swf_map:
                    continue
                lemma, gloss_en, df = swf_map[strong_no]
                p_xy = co_cnt / total_corpus
                p_x = n_side_verses / total_corpus
                p_y = df / total_corpus
                pmi = math.log2(max(p_xy / max(p_x * p_y, 1e-12), 1e-12))
                if pmi <= 0.5:
                    continue
                scored.append({
                    "strong_no": strong_no,
                    "lemma": lemma,
                    "gloss_en": gloss_en[:60],
                    "gloss_zh": zh_map.get(strong_no, ""),
                    "co_verses": co_cnt,
                    "df": df,
                    "pmi": round(pmi, 2),
                    "_rank": pmi * (1.0 + 0.12 * math.log2(co_cnt)),
                })
            scored.sort(key=lambda x: -x["_rank"])
            res = []
            for item in scored[:top_pmi]:
                item.pop("_rank", None)
                res.append(item)
            return res

        out["pmi_ot"] = _compute_pmi_side(ot_seed, len(ot_v), TOTAL_OT_VERSES)
        out["pmi_nt"] = _compute_pmi_side(nt_seed, len(nt_v), TOTAL_NT_VERSES)

        # 4. LXX Cross-Testament Lexical Bridges
        cur.execute(
            f"""SELECT ot_strong, nt_strong, ot_lemma, nt_lemma, ot_gloss, nt_gloss, bridge_tier, bridge_score
                FROM lxx_strong_bridge
                WHERE is_stopword = 0 AND (ot_strong IN ({ph}) OR nt_strong IN ({ph}))
                ORDER BY bridge_score DESC
                LIMIT 12""",
            all_seed + all_seed,
        )
        for r in cur.fetchall():
            out["lxx_bridges"].append({
                "ot_strong": r[0],
                "nt_strong": r[1],
                "ot_lemma": r[2] or "",
                "nt_lemma": r[3] or "",
                "ot_gloss": (r[4] or "")[:50],
                "nt_gloss": (r[5] or "")[:50],
                "tier": r[6] or "",
                "score": round(float(r[7] or 0), 2),
            })

    return out
