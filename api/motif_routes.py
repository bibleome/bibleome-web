"""Project 169 (MN5): Bibleome Canonical Meaning Network & LXX Cross-Testament Bridge API.

Mounted in /var/www/bibleome.com/api/app.py on 127.0.0.1:8110.
- 100% read-only, 0% GPU, bilingual (en / zh-HK), strict zero CJK on lang=en.
- Serves Dual-Engine Meaning Network:
  1) canonical_verified: LXX Cross-Testament Lexical Bridge x Cross-Refs x OIA 4-stage arcs
  2) oia_cross_lexical: Proprietary Bibleome OIA cross-lexical echoes gated by Blind Critic
"""
from __future__ import annotations

import json
import re
from typing import Any

from fastapi import APIRouter, HTTPException, Path as FPath, Query

router = APIRouter(tags=["Canonical Meaning Network & LXX Bridge"])

_CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
_STRONG_NORM_RE = re.compile(r"^([HG])0*(\d+)$", re.I)


def _db():
    import app as _bapp
    return _bapp.db()


def _norm_lang(lang: str | None) -> str:
    s = str(lang or "zh-HK").strip()
    return "en" if s.lower().startswith("en") else "zh-HK"


def _norm_strong(code: str) -> str:
    m = _STRONG_NORM_RE.match(str(code or "").strip())
    if not m:
        raise HTTPException(status_code=400, detail="Invalid Strong's number format; expected e.g. H4033 or G3941")
    return f"{m.group(1).upper()}{int(m.group(2))}"


def _clean_en(s: str | None) -> str:
    if not s:
        return ""
    return _CJK_RE.sub("", str(s)).strip()


def _pick_lang(en_val: str | None, zh_val: str | None, lang: str) -> str:
    if lang == "en":
        return _clean_en(en_val or "")
    return str(zh_val or en_val or "").strip()


def _safe_json(raw: Any, default: Any) -> Any:
    if raw is None:
        return default
    if isinstance(raw, (list, dict)):
        return raw
    try:
        return json.loads(raw)
    except Exception:
        return default


@router.get(
    "/api/motifs",
    summary="List Canonical Cross-Testament Motifs",
    description=(
        "List cross-testament canonical theological motifs discovered via STEPBible LXX lexical bridges, "
        "canonical cross-references, and Bibleome OIA meaning layers. Read-only, supports EN and zh-HK."
    ),
)
def list_motifs(
    lang: str = Query("zh-HK", description="Response language: 'zh-HK' (Hong Kong Traditional Chinese) or 'en' (English)."),
    q: str = Query("", description="Optional keyword or Strong's number filter (e.g. 'sojourner', 'H4033', 'covenant')."),
    limit: int = Query(60, ge=1, le=200, description="Maximum number of motifs to return."),
    offset: int = Query(0, ge=0, description="Pagination offset."),
    only_verified: bool = Query(True, description="When true, return only guard-verified bilingual motif cards."),
) -> dict[str, Any]:
    lg = _norm_lang(lang)
    con = _db()
    try:
        cur = con.cursor()
        where = ["1=1"]
        params: list[Any] = []
        if only_verified:
            where.append("m.status='verified'")
        q_clean = str(q or "").strip()
        if q_clean:
            like = f"%{q_clean}%"
            where.append(
                "(m.title_en LIKE %s OR m.title_zh LIKE %s OR m.label_hint_en LIKE %s "
                "OR m.arc_summary_en LIKE %s OR m.arc_summary_zh LIKE %s "
                "OR EXISTS (SELECT 1 FROM motif_word_bridges b WHERE b.motif_id=m.motif_id AND (b.strong_no LIKE %s OR b.gloss LIKE %s)))"
            )
            params.extend([like, like, like, like, like, like, like])

        wsql = " AND ".join(where)
        cur.execute(f"SELECT COUNT(*) FROM canonical_motifs m WHERE {wsql}", params)
        total = int(cur.fetchone()[0])

        cur.execute("SELECT COUNT(*) FROM canonical_motifs WHERE status='verified'")
        verified_count = int(cur.fetchone()[0])

        cur.execute(
            f"""
            SELECT m.motif_id, m.slug, m.motif_type, m.edge_tier, m.label_hint_en,
                   m.title_en, m.title_zh, m.arc_summary_en, m.arc_summary_zh,
                   m.meaning_shift_en, m.meaning_shift_zh, m.strength,
                   m.ot_books, m.nt_books, m.cross_t_xrefs, m.covered_passages, m.status
            FROM canonical_motifs m
            WHERE {wsql}
            ORDER BY m.strength DESC, m.motif_id ASC
            LIMIT %s OFFSET %s
            """,
            params + [limit, offset],
        )
        rows = cur.fetchall()
        mids = [int(r[0]) for r in rows]

        bridges_by_mid: dict[int, dict[str, list[dict[str, Any]]]] = {mid: {"OT": [], "NT": []} for mid in mids}
        anchors_by_mid: dict[int, list[dict[str, Any]]] = {mid: [] for mid in mids}
        if mids:
            ph = ",".join(["%s"] * len(mids))
            cur.execute(
                f"""
                SELECT motif_id, strong_no, testament, lemma, gloss, is_core
                FROM motif_word_bridges
                WHERE motif_id IN ({ph})
                ORDER BY is_core DESC, strong_no ASC
                """,
                mids,
            )
            for mid, sn, test, lem, gl, isc in cur.fetchall():
                bridges_by_mid[int(mid)][test].append({
                    "strong_no": sn, "lemma": lem, "gloss": gl, "is_core": bool(isc),
                })

            cur.execute(
                f"""
                SELECT motif_id, stage, stage_order, passage_id, ref_en, ref_zh
                FROM motif_anchors
                WHERE motif_id IN ({ph})
                ORDER BY motif_id ASC, stage_order ASC, book_no ASC, chapter ASC, verse ASC
                """,
                mids,
            )
            for mid, stg, so, pid, ren, rzh in cur.fetchall():
                anchors_by_mid[int(mid)].append({
                    "stage": stg,
                    "passage_id": int(pid) if pid else None,
                    "ref": ren if lg == "en" else rzh,
                })

        items = []
        for r in rows:
            mid = int(r[0])
            items.append({
                "motif_id": mid,
                "slug": r[1],
                "motif_type": r[2],
                "edge_tier": r[3],
                "title": _pick_lang(r[5] or r[4], r[6] or r[4], lg),
                "arc_summary": _pick_lang(r[7], r[8], lg),
                "meaning_shift": _pick_lang(r[9], r[10], lg),
                "strength": round(float(r[11] or 0), 2),
                "ot_books": int(r[12] or 0),
                "nt_books": int(r[13] or 0),
                "cross_t_xrefs": int(r[14] or 0),
                "covered_passages": int(r[15] or 0),
                "status": r[16],
                "ot_bridges": bridges_by_mid[mid]["OT"][:5],
                "nt_bridges": bridges_by_mid[mid]["NT"][:5],
                "anchors_preview": anchors_by_mid[mid][:6],
            })
        return {
            "lang": lg,
            "total": total,
            "verified_count": verified_count,
            "motifs": items,
        }
    finally:
        con.close()


@router.get(
    "/api/motifs/passage/{passage_id}",
    summary="Get Canonical Motifs & Cross-Lexical Echoes for a Passage",
    description=(
        "Return both tiers of Bibleome's Meaning Network for a given algo3 passage_id: "
        "(1) canonical_motifs (LXX-verified cross-testament 4-stage arcs highlighting the current passage), and "
        "(2) cross_lexical_echoes (proprietary Bibleome OIA deep echoes with zero shared Strong's, verified by Blind Critic)."
    ),
)
def get_passage_motifs(
    passage_id: int = FPath(..., ge=1, description="Bibleome algo3 passage_id (e.g. 12715 for Genesis 47:5-10)."),
    lang: str = Query("zh-HK", description="Response language: 'zh-HK' or 'en'."),
    limit: int = Query(4, ge=1, le=10, description="Max canonical motifs to return for HUD display."),
) -> dict[str, Any]:
    lg = _norm_lang(lang)
    con = _db()
    try:
        cur = con.cursor()
        # 1. Canonical Verified Motifs covering this passage (prioritize anchor passages first, then strength!)
        cur.execute(
            """
            SELECT m.motif_id, m.slug, m.edge_tier, m.label_hint_en,
                   m.title_en, m.title_zh, m.arc_summary_en, m.arc_summary_zh,
                   m.meaning_shift_en, m.meaning_shift_zh, m.open_tension_en, m.open_tension_zh,
                   m.stages_en_json, m.stages_zh_json, m.strength,
                   m.ot_books, m.nt_books, m.cross_t_xrefs, m.covered_passages, mp.is_anchor
            FROM motif_passage_map mp
            JOIN canonical_motifs m ON m.motif_id = mp.motif_id
            WHERE mp.passage_id = %s AND m.status = 'verified'
            ORDER BY mp.is_anchor DESC, m.strength DESC
            LIMIT %s
            """,
            (passage_id, limit),
        )
        mrows = cur.fetchall()
        mids = [int(r[0]) for r in mrows]

        bridges_by_mid: dict[int, dict[str, list[dict[str, Any]]]] = {mid: {"OT": [], "NT": []} for mid in mids}
        anchors_by_mid: dict[int, list[dict[str, Any]]] = {mid: [] for mid in mids}
        if mids:
            ph = ",".join(["%s"] * len(mids))
            cur.execute(
                f"""
                SELECT motif_id, strong_no, testament, lemma, gloss, is_core
                FROM motif_word_bridges
                WHERE motif_id IN ({ph})
                ORDER BY is_core DESC, strong_no ASC
                """,
                mids,
            )
            for mid, sn, test, lem, gl, isc in cur.fetchall():
                bridges_by_mid[int(mid)][test].append({
                    "strong_no": sn, "lemma": lem, "gloss": gl, "is_core": bool(isc),
                })

            cur.execute(
                f"""
                SELECT motif_id, stage, stage_order, book_no, chapter, verse,
                       passage_id, ref_en, ref_zh, strongs_json, hub_score, edge_tier
                FROM motif_anchors
                WHERE motif_id IN ({ph})
                ORDER BY motif_id ASC, stage_order ASC, book_no ASC, chapter ASC, verse ASC
                """,
                mids,
            )
            for mid, stg, so, b, c, v, apid, ren, rzh, sjson, hsc, etier in cur.fetchall():
                anchors_by_mid[int(mid)].append({
                    "stage": stg,
                    "stage_order": int(so),
                    "book_no": int(b),
                    "chapter": int(c),
                    "verse": int(v),
                    "passage_id": int(apid) if apid else None,
                    "ref": ren if lg == "en" else rzh,
                    "ref_en": ren,
                    "ref_zh": rzh,
                    "strongs": _safe_json(sjson, []),
                    "hub_score": round(float(hsc or 0), 1),
                    "edge_tier": etier,
                    "is_current": (apid is not None and int(apid) == passage_id),
                })

        canonical_motifs = []
        for r in mrows:
            mid = int(r[0])
            stages_raw = _safe_json(r[12] if lg == "en" else r[13], [])
            canonical_motifs.append({
                "motif_id": mid,
                "slug": r[1],
                "edge_tier": r[2],
                "is_anchor": bool(r[19]),
                "title": _pick_lang(r[4] or r[3], r[5] or r[3], lg),
                "arc_summary": _pick_lang(r[6], r[7], lg),
                "meaning_shift": _pick_lang(r[8], r[9], lg),
                "open_tension": _pick_lang(r[10], r[11], lg),
                "stages": stages_raw,
                "strength": round(float(r[14] or 0), 2),
                "ot_books": int(r[15] or 0),
                "nt_books": int(r[16] or 0),
                "cross_t_xrefs": int(r[17] or 0),
                "covered_passages": int(r[18] or 0),
                "ot_bridges": bridges_by_mid[mid]["OT"][:5],
                "nt_bridges": bridges_by_mid[mid]["NT"][:5],
                "anchors": anchors_by_mid[mid],
            })

        # 2. Proprietary OIA Cross-Lexical Echoes (Engine B, Blind Critic verified >= 3!)
        cur.execute(
            """
            SELECT e.edge_id, e.pid_a, e.pid_b, e.ref_a_en, e.ref_a_zh, e.ref_b_en, e.ref_b_zh,
                   e.title_a, e.title_b, e.cosine, e.cross_testament, e.critic_score, e.reason_en, e.reason_zh,
                   pa.book_no, pa.chapter, pa.v_start, pb.book_no, pb.chapter, pb.v_start
            FROM oia_cross_lexical_edges e
            LEFT JOIN passages pa ON pa.passage_id = e.pid_a AND pa.method='algo3'
            LEFT JOIN passages pb ON pb.passage_id = e.pid_b AND pb.method='algo3'
            WHERE (e.pid_a = %s OR e.pid_b = %s) AND e.status = 'verified' AND e.critic_score >= 3
            ORDER BY e.critic_score DESC, e.cross_testament DESC, e.cosine DESC
            LIMIT 6
            """,
            (passage_id, passage_id),
        )
        erows = cur.fetchall()
        other_pids = [int(r[2] if int(r[1]) == passage_id else r[1]) for r in erows]
        zh_titles: dict[int, str] = {}
        if lg != "en" and other_pids:
            ph = ",".join(["%s"] * len(other_pids))
            cur.execute(
                f"""
                SELECT passage_id, content FROM passage_ai
                WHERE passage_id IN ({ph}) AND kind='interpret' AND lang='zh-HK' AND prompt_ver=10
                """,
                other_pids,
            )
            for opid, cj in cur.fetchall():
                obj = _safe_json(cj, {})
                meta = obj.get("meta") if isinstance(obj, dict) else {}
                t = str((meta or {}).get("title") or obj.get("title") or obj.get("headline") or "").strip()
                if t:
                    zh_titles[int(opid)] = t

        cross_lexical_echoes = []
        for eid, pa, pb, rae, raz, rbe, rbz, ta, tb, cos, ct, csc, re_en, re_zh, ba, ca, vsa, bb, cb, vsb in erows:
            is_a = int(pa) == passage_id
            other_pid = int(pb if is_a else pa)
            other_b = int((bb if is_a else ba) or 1)
            other_c = int((cb if is_a else ca) or 1)
            other_vs = int((vsb if is_a else vsa) or 1)
            other_ref = (rbe if is_a else rae) if lg == "en" else (rbz if is_a else raz)
            raw_t = tb if is_a else ta
            other_title = _clean_en(raw_t) if lg == "en" else (zh_titles.get(other_pid) or raw_t)
            cross_lexical_echoes.append({
                "edge_id": int(eid),
                "edge_tier": "oia_cross_lexical",
                "other_passage_id": other_pid,
                "other_book_no": other_b,
                "other_chapter": other_c,
                "other_v_start": other_vs,
                "other_ref": other_ref,
                "other_title": other_title,
                "cosine": round(float(cos or 0), 3),
                "cross_testament": bool(ct),
                "critic_score": int(csc or 3),
                "reason": _pick_lang(re_en, re_zh, lg),
            })

        return {
            "passage_id": passage_id,
            "lang": lg,
            "canonical_motifs": canonical_motifs,
            "cross_lexical_echoes": cross_lexical_echoes,
        }
    finally:
        con.close()


@router.get(
    "/api/motifs/cross-lexical",
    summary="List Proprietary OIA Cross-Lexical Echoes",
    description=(
        "List verified proprietary Bibleome OIA cross-lexical echoes — passage pairs with ZERO shared Strong's numbers "
        "and ZERO direct canonical cross-references, discovered by deep OIA meaning embeddings and strictly gated "
        "by an anti-echo-chamber Blind Critic (score >= 3). Read-only, bilingual (zh-HK / en)."
    ),
)
def list_cross_lexical_echoes(
    lang: str = Query("zh-HK", description="Response language: 'zh-HK' or 'en'."),
    min_score: int = Query(3, ge=3, le=5, description="Minimum Blind Critic score (3, 4, or 5)."),
    q: str = Query("", description="Optional search keyword across passage refs, titles, or explanation."),
    limit: int = Query(100, ge=1, le=200, description="Maximum number of verified echoes to return."),
) -> dict[str, Any]:
    lg = _norm_lang(lang)
    con = _db()
    try:
        cur = con.cursor()
        cur.execute("SELECT status, COUNT(*) FROM oia_cross_lexical_edges GROUP BY status")
        st_map = {r[0]: int(r[1]) for r in cur.fetchall()}

        cur.execute("SELECT critic_score, COUNT(*) FROM oia_cross_lexical_edges WHERE status='verified' GROUP BY critic_score")
        sc_map = {int(r[0]): int(r[1]) for r in cur.fetchall() if r[0] is not None}

        cur.execute("SELECT COUNT(DISTINCT passage_id) FROM passage_ai WHERE prompt_ver=10 AND kind='interpret' AND lang='en'")
        oia_count = int(cur.fetchone()[0] or 0)

        where = ["e.status = 'verified'", "e.critic_score >= %s"]
        params: list[Any] = [int(min_score)]
        q_clean = str(q or "").strip()
        if q_clean:
            like = f"%{q_clean}%"
            where.append(
                "(e.ref_a_zh LIKE %s OR e.ref_b_zh LIKE %s OR e.ref_a_en LIKE %s OR e.ref_b_en LIKE %s "
                "OR e.title_a LIKE %s OR e.title_b LIKE %s OR e.reason_zh LIKE %s OR e.reason_en LIKE %s)"
            )
            params.extend([like] * 8)

        wsql = " AND ".join(where)
        cur.execute(
            f"""
            SELECT e.edge_id, e.pid_a, e.pid_b, e.ref_a_en, e.ref_a_zh, e.ref_b_en, e.ref_b_zh,
                   e.title_a, e.title_b, e.cosine, e.cross_testament, e.critic_score, e.reason_en, e.reason_zh,
                   pa.book_no, pa.chapter, pa.v_start, pb.book_no, pb.chapter, pb.v_start
            FROM oia_cross_lexical_edges e
            LEFT JOIN passages pa ON pa.passage_id = e.pid_a AND pa.method='algo3'
            LEFT JOIN passages pb ON pb.passage_id = e.pid_b AND pb.method='algo3'
            WHERE {wsql}
            ORDER BY e.critic_score DESC, e.cross_testament DESC, e.cosine DESC
            LIMIT %s
            """,
            params + [int(limit)],
        )
        rows = cur.fetchall()

        zh_titles: dict[int, str] = {}
        if lg != "en" and rows:
            all_pids = sorted({int(r[1]) for r in rows} | {int(r[2]) for r in rows})
            ph = ",".join(["%s"] * len(all_pids))
            cur.execute(
                f"""
                SELECT passage_id, content FROM passage_ai
                WHERE passage_id IN ({ph}) AND kind='interpret' AND lang='zh-HK' AND prompt_ver=10
                """,
                all_pids,
            )
            for pid_i, cj in cur.fetchall():
                obj = _safe_json(cj, {})
                meta = obj.get("meta") if isinstance(obj, dict) else {}
                t = str((meta or {}).get("title") or obj.get("title") or "").strip()
                if t:
                    zh_titles[int(pid_i)] = t

        items = []
        for eid, pa, pb, rae, raz, rbe, rbz, ta, tb, cos, ct, csc, ren, rzh, ba, ca, vsa, bb, cb, vsb in rows:
            pa_i, pb_i = int(pa), int(pb)
            items.append({
                "edge_id": int(eid),
                "edge_tier": "oia_cross_lexical",
                "pid_a": pa_i,
                "pid_b": pb_i,
                "book_a": int(ba or 1),
                "ch_a": int(ca or 1),
                "vs_a": int(vsa or 1),
                "book_b": int(bb or 1),
                "ch_b": int(cb or 1),
                "vs_b": int(vsb or 1),
                "ref_a": rae if lg == "en" else raz,
                "ref_b": rbe if lg == "en" else rbz,
                "title_a": _clean_en(ta) if lg == "en" else (zh_titles.get(pa_i) or ta),
                "title_b": _clean_en(tb) if lg == "en" else (zh_titles.get(pb_i) or tb),
                "cosine": round(float(cos or 0), 3),
                "cross_testament": bool(ct),
                "critic_score": int(csc or 3),
                "reason": _pick_lang(ren, rzh, lg),
            })

        return {
            "lang": lg,
            "stats": {
                "verified_count": st_map.get("verified", 0),
                "rejected_count": st_map.get("rejected", 0),
                "total_audited": st_map.get("verified", 0) + st_map.get("rejected", 0),
                "score_5": sc_map.get(5, 0),
                "score_4": sc_map.get(4, 0),
                "score_3": sc_map.get(3, 0),
                "oia_passages_indexed": oia_count,
            },
            "items": items,
        }
    finally:
        con.close()


@router.get(
    "/api/motifs/{motif_key}",
    summary="Get Full Canonical Motif Arc Detail",
    description=(
        "Fetch full details of a canonical motif by numeric motif_id or URL slug, including OT/NT LXX lexical bridges, "
        "4-stage canonical anchor timeline, meaning shift, four-tradition open tension, and covered passage count."
    ),
)
def get_motif_detail(
    motif_key: str = FPath(..., description="Numeric motif_id (e.g. '145') or motif slug."),
    lang: str = Query("zh-HK", description="Response language: 'zh-HK' or 'en'."),
) -> dict[str, Any]:
    lg = _norm_lang(lang)
    con = _db()
    try:
        cur = con.cursor()
        if str(motif_key).isdigit():
            cur.execute(
                """
                SELECT motif_id, slug, motif_type, edge_tier, label_hint_en,
                       title_en, title_zh, arc_summary_en, arc_summary_zh,
                       meaning_shift_en, meaning_shift_zh, open_tension_en, open_tension_zh,
                       stages_en_json, stages_zh_json, strength,
                       ot_books, nt_books, cross_t_xrefs, covered_passages, model, status
                FROM canonical_motifs WHERE motif_id=%s
                """,
                (int(motif_key),),
            )
        else:
            cur.execute(
                """
                SELECT motif_id, slug, motif_type, edge_tier, label_hint_en,
                       title_en, title_zh, arc_summary_en, arc_summary_zh,
                       meaning_shift_en, meaning_shift_zh, open_tension_en, open_tension_zh,
                       stages_en_json, stages_zh_json, strength,
                       ot_books, nt_books, cross_t_xrefs, covered_passages, model, status
                FROM canonical_motifs WHERE slug=%s
                """,
                (motif_key,),
            )
        r = cur.fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="Motif not found")
        mid = int(r[0])

        cur.execute(
            """
            SELECT strong_no, testament, lemma, gloss, is_core
            FROM motif_word_bridges
            WHERE motif_id=%s
            ORDER BY testament ASC, is_core DESC, strong_no ASC
            """,
            (mid,),
        )
        bridges = [
            {"strong_no": sn, "testament": t, "lemma": lem, "gloss": gl, "is_core": bool(ic)}
            for sn, t, lem, gl, ic in cur.fetchall()
        ]

        cur.execute(
            """
            SELECT stage, stage_order, book_no, chapter, verse,
                   passage_id, ref_en, ref_zh, strongs_json, hub_score, edge_tier
            FROM motif_anchors
            WHERE motif_id=%s
            ORDER BY stage_order ASC, book_no ASC, chapter ASC, verse ASC
            """,
            (mid,),
        )
        anchors = [
            {
                "stage": stg,
                "stage_order": int(so),
                "book_no": int(b),
                "chapter": int(c),
                "verse": int(v),
                "passage_id": int(pid) if pid else None,
                "ref": ren if lg == "en" else rzh,
                "ref_en": ren,
                "ref_zh": rzh,
                "strongs": _safe_json(sjson, []),
                "hub_score": round(float(hsc or 0), 1),
                "edge_tier": et,
            }
            for stg, so, b, c, v, pid, ren, rzh, sjson, hsc, et in cur.fetchall()
        ]

        return {
            "motif_id": mid,
            "slug": r[1],
            "motif_type": r[2],
            "edge_tier": r[3],
            "lang": lg,
            "title": _pick_lang(r[5] or r[4], r[6] or r[4], lg),
            "arc_summary": _pick_lang(r[7], r[8], lg),
            "meaning_shift": _pick_lang(r[9], r[10], lg),
            "open_tension": _pick_lang(r[11], r[12], lg),
            "stages": _safe_json(r[13] if lg == "en" else r[14], []),
            "strength": round(float(r[15] or 0), 2),
            "stats": {
                "ot_books": int(r[16] or 0),
                "nt_books": int(r[17] or 0),
                "cross_t_xrefs": int(r[18] or 0),
                "covered_passages": int(r[19] or 0),
            },
            "model": r[20],
            "status": r[21],
            "bridges": bridges,
            "anchors": anchors,
        }
    finally:
        con.close()


@router.get(
    "/api/lexicon/{strong}/lxx-bridge",
    summary="Get LXX Cross-Testament Lexical Bridge & Word Family for a Strong's Number",
    description=(
        "Look up a Hebrew (H####) or Greek (G####) Strong's number to retrieve its morphological word family, "
        "its verified Septuagint (LXX) OT<->NT cross-testament equivalents (STEPBible CC BY 4.0 + OpenScriptures CC0), "
        "and all canonical biblical motifs that feature this word."
    ),
)
def get_lexicon_lxx_bridge(
    strong: str = FPath(..., description="Hebrew or Greek Strong's number (e.g. 'H4033', 'H1616', 'G3941')."),
    lang: str = Query("zh-HK", description="Response language: 'zh-HK' or 'en'."),
) -> dict[str, Any]:
    lg = _norm_lang(lang)
    sn = _norm_strong(strong)
    is_ot = sn.startswith("H")
    con = _db()
    try:
        cur = con.cursor()
        cur.execute(
            """
            SELECT strong_no, root_strong, testament, lemma, gloss_en, df
            FROM strong_word_families WHERE strong_no=%s
            """,
            (sn,),
        )
        frow = cur.fetchone()
        word_family: dict[str, Any] | None = None
        siblings: list[dict[str, Any]] = []
        if frow:
            root_sn = frow[1]
            word_family = {
                "strong_no": frow[0],
                "root_strong": root_sn,
                "testament": frow[2],
                "lemma": frow[3],
                "gloss_en": frow[4],
                "df_verses": int(frow[5] or 0),
            }
            if root_sn:
                cur.execute(
                    """
                    SELECT strong_no, lemma, gloss_en, df
                    FROM strong_word_families
                    WHERE root_strong=%s AND strong_no != %s
                    ORDER BY df DESC
                    LIMIT 12
                    """,
                    (root_sn, sn),
                )
                siblings = [
                    {"strong_no": r[0], "lemma": r[1], "gloss_en": r[2], "df_verses": int(r[3] or 0)}
                    for r in cur.fetchall()
                ]

        if is_ot:
            cur.execute(
                """
                SELECT b.nt_strong, f.lemma, f.gloss_en, f.df, b.bridge_tier, b.bridge_score, b.lxx_refs
                FROM lxx_strong_bridge b
                LEFT JOIN strong_word_families f ON f.strong_no = b.nt_strong
                WHERE b.ot_strong=%s AND b.is_stopword=0
                ORDER BY FIELD(b.bridge_tier,'primary','cognate','secondary'), b.bridge_score DESC
                LIMIT 15
                """,
                (sn,),
            )
        else:
            cur.execute(
                """
                SELECT b.ot_strong, f.lemma, f.gloss_en, f.df, b.bridge_tier, b.bridge_score, b.lxx_refs
                FROM lxx_strong_bridge b
                LEFT JOIN strong_word_families f ON f.strong_no = b.ot_strong
                WHERE b.nt_strong=%s AND b.is_stopword=0
                ORDER BY FIELD(b.bridge_tier,'primary','cognate','secondary'), b.bridge_score DESC
                LIMIT 15
                """,
                (sn,),
            )
        lxx_bridges = [
            {
                "target_strong": r[0],
                "target_testament": "NT" if is_ot else "OT",
                "lemma": r[1] or "",
                "gloss_en": r[2] or "",
                "df_verses": int(r[3] or 0),
                "match_tier": r[4],
                "bridge_score": round(float(r[5] or 0), 2),
                "lxx_refs": r[6] or "",
            }
            for r in cur.fetchall()
        ]

        cur.execute(
            """
            SELECT m.motif_id, m.slug, m.label_hint_en, m.title_en, m.title_zh,
                   m.arc_summary_en, m.arc_summary_zh, m.strength, m.covered_passages
            FROM motif_word_bridges wb
            JOIN canonical_motifs m ON m.motif_id = wb.motif_id
            WHERE wb.strong_no=%s AND m.status='verified'
            ORDER BY m.strength DESC
            LIMIT 8
            """,
            (sn,),
        )
        motifs = [
            {
                "motif_id": int(r[0]),
                "slug": r[1],
                "title": _pick_lang(r[3] or r[2], r[4] or r[2], lg),
                "arc_summary": _pick_lang(r[5], r[6], lg),
                "strength": round(float(r[7] or 0), 2),
                "covered_passages": int(r[8] or 0),
            }
            for r in cur.fetchall()
        ]

        return {
            "strong_no": sn,
            "testament": "OT" if is_ot else "NT",
            "lang": lg,
            "word_family": word_family,
            "siblings": siblings,
            "lxx_bridges": lxx_bridges,
            "motifs": motifs,
            "attribution": "STEPBible TBESH/TBESG (CC BY 4.0) & OpenScriptures Strongs (CC0)",
        }
    finally:
        con.close()


_TENSION_LABELS = {
    "apparent_contradiction": {"en": "Apparent Contradiction", "zh-HK": "表面神學矛盾"},
    "dialectical_polarity": {"en": "Dialectical Polarity", "zh-HK": "正典兩極張力"},
    "covenantal_reframing": {"en": "Covenantal Reframing", "zh-HK": "盟約與制度翻轉"},
    "perspective_divergence": {"en": "Perspective Divergence", "zh-HK": "敘事／處境視角張力"},
}


@router.get(
    "/api/opposites",
    summary="List Canonical Opposite, Tension & Apparent-Contradiction Passage Pairs",
    description=(
        "List verified biblical opposite, dialectical-tension, covenantal-reframing, and apparent-contradiction "
        "passage pairs discovered via same-topic x opposite-polarity OIA meaning analysis and audited with strict "
        "four-tradition neutrality (Jewish, Catholic, Eastern Orthodox, Protestant). Read-only, bilingual (zh-HK / en)."
    ),
)
def list_opposites(
    lang: str = Query("zh-HK", description="Response language: 'zh-HK' or 'en'."),
    tension_type: str = Query("", description="Optional filter: apparent_contradiction, dialectical_polarity, covenantal_reframing, perspective_divergence."),
    min_score: int = Query(3, ge=3, le=5, description="Minimum Blind Auditor score (3, 4, or 5)."),
    q: str = Query("", description="Optional search keyword across passage refs, headline, clash, or four-tradition notes."),
    limit: int = Query(100, ge=1, le=200, description="Maximum number of verified opposite pairs to return."),
) -> dict[str, Any]:
    lg = _norm_lang(lang)
    con = _db()
    try:
        cur = con.cursor()
        cur.execute("SELECT status, COUNT(*) FROM oia_opposite_pairs GROUP BY status")
        st_map = {r[0]: int(r[1]) for r in cur.fetchall()}

        cur.execute("SELECT tension_type, COUNT(*) FROM oia_opposite_pairs WHERE status='verified' GROUP BY tension_type")
        tt_map = {r[0]: int(r[1]) for r in cur.fetchall()}

        cur.execute("SELECT critic_score, COUNT(*) FROM oia_opposite_pairs WHERE status='verified' GROUP BY critic_score")
        sc_map = {int(r[0]): int(r[1]) for r in cur.fetchall() if r[0] is not None}

        where = ["status='verified'", "critic_score >= %s"]
        params: list[Any] = [int(min_score)]
        tt_clean = str(tension_type or "").strip()
        if tt_clean in _TENSION_LABELS:
            where.append("tension_type = %s")
            params.append(tt_clean)
        q_clean = str(q or "").strip()
        if q_clean:
            like = f"%{q_clean}%"
            where.append(
                "(ref_a_zh LIKE %s OR ref_b_zh LIKE %s OR ref_a_en LIKE %s OR ref_b_en LIKE %s "
                "OR headline_zh LIKE %s OR headline_en LIKE %s OR clash_zh LIKE %s OR clash_en LIKE %s "
                "OR four_traditions_zh LIKE %s OR four_traditions_en LIKE %s)"
            )
            params.extend([like] * 10)

        wsql = " AND ".join(where)
        cur.execute(
            f"""
            SELECT opp_id, pid_a, pid_b, book_a, ch_a, vs_a, book_b, ch_b, vs_b,
                   ref_a_en, ref_a_zh, ref_b_en, ref_b_zh, title_a, title_b,
                   cosine, cross_testament, channel, tension_type, critic_score,
                   headline_en, headline_zh, clash_en, clash_zh,
                   context_diff_en, context_diff_zh, four_traditions_en, four_traditions_zh
            FROM oia_opposite_pairs
            WHERE {wsql}
            ORDER BY critic_score DESC, FIELD(tension_type,'apparent_contradiction','dialectical_polarity','covenantal_reframing','perspective_divergence'), cross_testament DESC, cosine DESC
            LIMIT %s
            """,
            params + [int(limit)],
        )
        rows = cur.fetchall()

        zh_titles: dict[int, str] = {}
        if lg != "en" and rows:
            all_pids = sorted({int(r[1]) for r in rows} | {int(r[2]) for r in rows})
            ph = ",".join(["%s"] * len(all_pids))
            cur.execute(
                f"""
                SELECT passage_id, content FROM passage_ai
                WHERE passage_id IN ({ph}) AND kind='interpret' AND lang='zh-HK' AND prompt_ver=10
                """,
                all_pids,
            )
            for pid_i, cj in cur.fetchall():
                obj = _safe_json(cj, {})
                meta = obj.get("meta") if isinstance(obj, dict) else {}
                t = str((meta or {}).get("title") or obj.get("title") or "").strip()
                if t:
                    zh_titles[int(pid_i)] = t

        items = []
        for r in rows:
            pa_i, pb_i = int(r[1]), int(r[2])
            tt = r[18]
            items.append({
                "opp_id": int(r[0]),
                "pid_a": pa_i, "pid_b": pb_i,
                "book_a": int(r[3]), "ch_a": int(r[4]), "vs_a": int(r[5]),
                "book_b": int(r[6]), "ch_b": int(r[7]), "vs_b": int(r[8]),
                "ref_a": r[9] if lg == "en" else r[10],
                "ref_b": r[11] if lg == "en" else r[12],
                "title_a": _clean_en(r[13]) if lg == "en" else (zh_titles.get(pa_i) or r[13]),
                "title_b": _clean_en(r[14]) if lg == "en" else (zh_titles.get(pb_i) or r[14]),
                "cosine": round(float(r[15] or 0), 3),
                "cross_testament": bool(r[16]),
                "channel": r[17],
                "tension_type": tt,
                "tension_label": (_TENSION_LABELS.get(tt) or {}).get(lg, tt),
                "critic_score": int(r[19] or 3),
                "headline": _pick_lang(r[20], r[21], lg),
                "clash": _pick_lang(r[22], r[23], lg),
                "context_diff": _pick_lang(r[24], r[25], lg),
                "four_traditions": _pick_lang(r[26], r[27], lg),
            })

        return {
            "lang": lg,
            "stats": {
                "verified_count": st_map.get("verified", 0),
                "rejected_count": st_map.get("rejected", 0),
                "total_audited": st_map.get("verified", 0) + st_map.get("rejected", 0),
                "by_type": tt_map,
                "score_5": sc_map.get(5, 0),
                "score_4": sc_map.get(4, 0),
                "score_3": sc_map.get(3, 0),
            },
            "items": items,
        }
    finally:
        con.close()


@router.get(
    "/api/opposites/passage/{passage_id}",
    summary="Get Verified Opposite / Tension Counterparts for a Passage",
    description="Return verified opposite, dialectical-tension, or apparent-contradiction counterpart passages for a given algo3 passage_id.",
)
def get_passage_opposites(
    passage_id: int = FPath(..., ge=1, description="Bibleome algo3 passage_id."),
    lang: str = Query("zh-HK", description="Response language: 'zh-HK' or 'en'."),
) -> dict[str, Any]:
    lg = _norm_lang(lang)
    con = _db()
    try:
        cur = con.cursor()
        cur.execute(
            """
            SELECT opp_id, pid_a, pid_b, book_a, ch_a, vs_a, book_b, ch_b, vs_b,
                   ref_a_en, ref_a_zh, ref_b_en, ref_b_zh, tension_type, critic_score,
                   headline_en, headline_zh, clash_en, clash_zh,
                   context_diff_en, context_diff_zh, four_traditions_en, four_traditions_zh
            FROM oia_opposite_pairs
            WHERE (pid_a=%s OR pid_b=%s) AND status='verified' AND critic_score >= 3
            ORDER BY critic_score DESC, opp_id ASC
            LIMIT 6
            """,
            (passage_id, passage_id),
        )
        items = []
        for r in cur.fetchall():
            is_a = int(r[1]) == passage_id
            tt = r[13]
            items.append({
                "opp_id": int(r[0]),
                "other_passage_id": int(r[2] if is_a else r[1]),
                "other_book_no": int(r[6] if is_a else r[3]),
                "other_chapter": int(r[7] if is_a else r[4]),
                "other_v_start": int(r[8] if is_a else r[5]),
                "other_ref": (r[11] if is_a else r[9]) if lg == "en" else (r[12] if is_a else r[10]),
                "tension_type": tt,
                "tension_label": (_TENSION_LABELS.get(tt) or {}).get(lg, tt),
                "critic_score": int(r[14] or 3),
                "headline": _pick_lang(r[15], r[16], lg),
                "clash": _pick_lang(r[17], r[18], lg),
                "context_diff": _pick_lang(r[19], r[20], lg),
                "four_traditions": _pick_lang(r[21], r[22], lg),
            })
        return {"passage_id": passage_id, "lang": lg, "items": items}
    finally:
        con.close()

