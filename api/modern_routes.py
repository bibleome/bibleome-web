"""Project 168 (CM6 + CM6B): Double-Blind Modern OIA & Generalized 1-to-1 Pairwise Cross-Over API.

Mounted in /var/www/bibleome.com/api/app.py on 127.0.0.1:8110.
- Stage 1: Serves strictly verified (`mc_status='verified'`) independent Modern OIA units
  (Psychology, Counseling, Economics) grounded in verified OpenAlex/PubMed/Open Reference DOIs.
- Stage 2 (CM6B): Serves generalized 1-to-1 Pairwise `scholar_crossovers` (`xc_status='verified'`,
  `spark_score >= 3`) covering BOTH `bible_x_discipline` AND `discipline_x_discipline`
  (`Convergences x Divergences x Mutual Illumination`) with resolved clickable DOI & Scripture citations.
- 100% read-only, 0% GPU, bilingual (`en` & `zh-HK`), strict zero CJK on `lang=en`.
"""

from __future__ import annotations

import json
import re
from typing import Any

from fastapi import APIRouter, HTTPException, Query

router = APIRouter(tags=["Double-Blind Modern OIA & Cross-Over"])

_CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")

DISC_LABELS = {
    "bibleome": {"en": "Bibleome OIA", "zh-HK": "聖經 OIA"},
    "psychology": {"en": "Psychology", "zh-HK": "心理學"},
    "counseling": {"en": "Counseling", "zh-HK": "輔導學"},
    "economics": {"en": "Economics", "zh-HK": "經濟學"},
    "leadership": {"en": "Organizational Leadership", "zh-HK": "組織領導學"},
    "sociology": {"en": "Sociology", "zh-HK": "社會學"},
    "law_justice": {"en": "Law & Restorative Justice", "zh-HK": "法理與修復式正義"},
    "philosophy": {"en": "Practical Philosophy", "zh-HK": "實踐哲學"},
}

MODERN_DISCS = frozenset({
    "psychology", "counseling", "economics",
    "leadership", "sociology", "law_justice", "philosophy",
})

DOMAIN_LABELS = {
    "l2-work-money": {"en": "Work & Money", "zh-HK": "職場／金錢"},
    "l2-family-love": {"en": "Family & Love", "zh-HK": "家庭／親密關係"},
    "l2-social-conflict": {"en": "Relationships & Conflict", "zh-HK": "人際／衝突"},
    "l2-inner-health": {"en": "Inner Life & Health", "zh-HK": "內心／身心低谷"},
    "l2-life-society": {"en": "Life & Society", "zh-HK": "人生關口／時代社會"},
}


def _db():
    import app as _bapp
    return _bapp.db()


def _norm_lang(lang: str | None) -> str:
    s = str(lang or "zh-HK").strip()
    return "en" if s.lower().startswith("en") else "zh-HK"


def _disc_label(disc: str, lang: str) -> str:
    return (DISC_LABELS.get(disc) or {}).get(lang) or disc.title()


def _dom_label(cat: str, lang: str) -> str:
    return (DOMAIN_LABELS.get(cat) or {}).get(lang) or cat


def _collect_source_ids(content: dict[str, Any]) -> list[str]:
    seen: list[str] = []

    def _add(lst: Any) -> None:
        if isinstance(lst, list):
            for x in lst:
                s = str(x or "").strip()
                if s and s not in seen:
                    seen.append(s)

    for key in ("observations", "interpretations", "applications"):
        for item in (content.get(key) or []):
            if isinstance(item, dict):
                _add(item.get("source_ids"))
    for key in ("pop_myth_debunked", "insight"):
        if isinstance(content.get(key), dict):
            _add(content[key].get("source_ids"))
    return seen


def _collect_crossover_source_ids(analysis: dict[str, Any]) -> list[str]:
    seen: list[str] = []
    for sec in ("convergences", "divergences"):
        for item in (analysis.get(sec) or []):
            if not isinstance(item, dict):
                continue
            for ck in ("side_a_citations", "side_b_citations"):
                for c in (item.get(ck) or []):
                    s = str(c or "").strip()
                    if s and (":" in s and not s[0].isupper()) and s not in seen:
                        seen.append(s)
    return seen


def _fetch_sources_map(cur, source_ids: list[str]) -> dict[str, dict[str, Any]]:
    if not source_ids:
        return {}
    ph = ",".join(["%s"] * len(source_ids))
    cur.execute(
        f"""
        SELECT source_id, source_type, discipline, title, authors_json, year, venue,
               citation_count, evidence_tier, url, is_retracted
        FROM modern_sources_cache
        WHERE source_id IN ({ph})
        """,
        tuple(source_ids),
    )
    out: dict[str, dict[str, Any]] = {}
    for row in cur.fetchall():
        sid, stype, disc, title, au_json, yr, venue, cites, tier, url, ret = row
        try:
            authors = json.loads(au_json) if isinstance(au_json, str) else (au_json or [])
        except Exception:
            authors = []
        out[sid] = {
            "source_id": sid,
            "source_type": stype,
            "discipline": disc,
            "title": title,
            "authors": authors,
            "year": yr,
            "venue": venue or "",
            "citation_count": int(cites or 0),
            "evidence_tier": tier,
            "url": url or "",
            "is_retracted": bool(ret),
        }
    return out


def _fetch_unit_hashtags(cur, unit_ids: list[str], lang: str) -> dict[str, list[dict[str, Any]]]:
    if not unit_ids:
        return {}
    ph = ",".join(["%s"] * len(unit_ids))
    cur.execute(
        f"""
        SELECT mh.unit_id, mh.slug, mh.source,
               COALESCE(mhi.label, hl.label, mh.slug) AS lbl,
               COALESCE(mhi.why, '') AS why
        FROM modern_oia_hashtags mh
        LEFT JOIN modern_oia_hashtag_i18n mhi
          ON mhi.unit_id = mh.unit_id AND mhi.prompt_ver = mh.prompt_ver
         AND mhi.slug = mh.slug AND mhi.lang = %s
        LEFT JOIN oia_hashtag_labels hl
          ON hl.slug = mh.slug AND hl.lang = %s
        WHERE mh.active = 1 AND mh.unit_id IN ({ph})
        ORDER BY mh.unit_id, mh.slug
        """,
        (lang, lang, *unit_ids),
    )
    res: dict[str, list[dict[str, Any]]] = {}
    for uid, slug, src, lbl, why in cur.fetchall():
        res.setdefault(uid, []).append({
            "slug": slug,
            "layer": 2,
            "source": src,
            "label": lbl or slug,
            "why": why or "",
        })
    return res


def _hydrate_crossovers(cur, rows: list[tuple], lang: str) -> list[dict[str, Any]]:
    """Hydrate scholar_crossovers rows with clickable DOIs, slug labels, and Bible study URLs."""
    if not rows:
        return []
    all_sids: list[str] = []
    bible_pids: list[int] = []
    slugs: list[str] = []
    parsed: list[tuple] = []

    for r in rows:
        pair_id, slug, ptype, da, ia, ta, db, ib, tb, pre_sc, sp_sc, model, raw_c, upd = r
        try:
            obj = json.loads(raw_c) if isinstance(raw_c, str) else raw_c
        except Exception:
            obj = {}
        sids = _collect_crossover_source_ids(obj)
        for s in sids:
            if s not in all_sids:
                all_sids.append(s)
        if da == "bibleome" and str(ia).isdigit():
            pid = int(ia)
            if pid not in bible_pids:
                bible_pids.append(pid)
        if slug not in slugs:
            slugs.append(slug)
        parsed.append((pair_id, slug, ptype, da, ia, ta, db, ib, tb, float(pre_sc or 0), int(sp_sc or 0), model, obj, sids, str(upd)))

    sources_map = _fetch_sources_map(cur, all_sids)

    bible_url_map: dict[str, str] = {}
    if bible_pids:
        ph = ",".join(["%s"] * len(bible_pids))
        cur.execute(f"SELECT passage_id, book_no, chapter, v_start FROM passages WHERE passage_id IN ({ph})", tuple(bible_pids))
        for pid, bno, ch, vs in cur.fetchall():
            bible_url_map[str(pid)] = f"/#/study/{bno}/{ch}?v={vs}"

    slug_lbl_map: dict[str, str] = {}
    if slugs:
        ph = ",".join(["%s"] * len(slugs))
        cur.execute(
            f"SELECT slug, label FROM oia_hashtag_labels WHERE lang=%s AND slug IN ({ph})",
            (lang, *slugs),
        )
        for sl, lbl in cur.fetchall():
            slug_lbl_map[sl] = lbl

    out: list[dict[str, Any]] = []
    for pair_id, slug, ptype, da, ia, ta, db, ib, tb, pre_sc, sp_sc, model, obj, sids, upd in parsed:
        out.append({
            "pair_id": pair_id,
            "shared_slug": slug,
            "slug_label": slug_lbl_map.get(slug) or slug,
            "pair_type": ptype,
            "domain_a": da,
            "domain_a_label": _disc_label(da, lang),
            "id_a": ia,
            "title_a": ta,
            "study_url_a": bible_url_map.get(ia, "") if da == "bibleome" else "",
            "domain_b": db,
            "domain_b_label": _disc_label(db, lang),
            "id_b": ib,
            "title_b": tb,
            "spark_pre_score": round(pre_sc, 3),
            "spark_score": sp_sc,
            "model": model,
            "updated_at": upd,
            "analysis": obj,
            "sources": {s: sources_map[s] for s in sids if s in sources_map},
        })
    return out


@router.get(
    "/api/modern/overview",
    summary="Double-blind Modern OIA overview, 1-to-1 Cross-Over counts, and 60-situation collision matrix",
)
def modern_overview(
    lang: str = Query("zh-HK", description="Target language: zh-HK or en."),
):
    lg = _norm_lang(lang)
    conn = _db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT discipline, COUNT(DISTINCT unit_id)
                FROM modern_oia_units
                WHERE mc_status='verified' AND lang=%s
                GROUP BY discipline
                """,
                (lg,),
            )
            by_disc = {r[0]: int(r[1]) for r in cur.fetchall()}

            cur.execute("SELECT COUNT(*) FROM modern_sources_cache WHERE is_retracted=0")
            total_sources = int(cur.fetchone()[0])

            # Stage 2 verified 1-to-1 crossovers count by type
            cur.execute(
                """
                SELECT pair_type, COUNT(*)
                FROM scholar_crossovers
                WHERE lang=%s AND xc_status='verified' AND spark_score >= 3
                GROUP BY pair_type
                """,
                (lg,),
            )
            xc_by_type = {r[0]: int(r[1]) for r in cur.fetchall()}

            cur.execute(
                """
                SELECT h.slug, h.category,
                       COALESCE(hl.label, h.slug) AS label,
                       COALESCE(m.m_cnt, 0) AS modern_count,
                       COALESCE(b.b_cnt, 0) AS bible_count,
                       COALESCE(xc.x_cnt, 0) AS crossover_count
                FROM oia_hashtags h
                LEFT JOIN oia_hashtag_labels hl ON hl.slug = h.slug AND hl.lang = %s
                LEFT JOIN (
                    SELECT slug, COUNT(DISTINCT unit_id) AS m_cnt
                    FROM modern_oia_hashtags
                    WHERE active = 1
                    GROUP BY slug
                ) m ON m.slug = h.slug
                LEFT JOIN (
                    SELECT slug, COUNT(DISTINCT passage_id) AS b_cnt
                    FROM oia_passage_hashtags
                    WHERE active = 1 AND layer = 2
                    GROUP BY slug
                ) b ON b.slug = h.slug
                LEFT JOIN (
                    SELECT shared_slug, COUNT(*) AS x_cnt
                    FROM scholar_crossovers
                    WHERE lang = %s AND xc_status = 'verified' AND spark_score >= 3
                    GROUP BY shared_slug
                ) xc ON xc.shared_slug = h.slug
                WHERE h.layer = 2
                ORDER BY (COALESCE(xc.x_cnt,0) > 0) DESC,
                         COALESCE(xc.x_cnt,0) DESC,
                         (COALESCE(m.m_cnt,0) > 0 AND COALESCE(b.b_cnt,0) > 0) DESC,
                         (COALESCE(m.m_cnt,0) + COALESCE(b.b_cnt,0)) DESC,
                         h.slug ASC
                """,
                (lg, lg),
            )
            matrix = []
            for slug, cat, lbl, mc, bc, xc_i in cur.fetchall():
                mc_i, bc_i, x_i = int(mc), int(bc), int(xc_i)
                matrix.append({
                    "slug": slug,
                    "label": lbl,
                    "domain": cat,
                    "domain_label": _dom_label(cat, lg),
                    "modern_count": mc_i,
                    "bible_count": bc_i,
                    "crossover_count": x_i,
                    "is_collision": (mc_i > 0 and bc_i > 0),
                })

            cur.execute("SELECT COUNT(DISTINCT passage_id) FROM oia_passage_hashtags WHERE active=1 AND layer=2")
            bible_l2_passages = int(cur.fetchone()[0])

        bxd_cnt = xc_by_type.get("bible_x_discipline", 0)
        dxd_cnt = xc_by_type.get("discipline_x_discipline", 0)
        return {
            "lang": lg,
            "counts": {
                "total_units": sum(by_disc.values()),
                "by_discipline": {
                    d: by_disc.get(d, 0)
                    for d in ("psychology", "counseling", "economics", "leadership", "sociology", "law_justice", "philosophy")
                    if d in ("psychology", "counseling", "economics") or by_disc.get(d, 0) > 0
                },
                "verified_sources": total_sources,
                "bible_l2_passages": bible_l2_passages,
                "modern_tags_covered": sum(1 for x in matrix if x["modern_count"] > 0),
                "bible_tags_covered": sum(1 for x in matrix if x["bible_count"] > 0),
                "active_collisions": sum(1 for x in matrix if x["is_collision"]),
                "total_crossovers": bxd_cnt + dxd_cnt,
                "bible_x_disc_crossovers": bxd_cnt,
                "disc_x_disc_crossovers": dxd_cnt,
            },
            "matrix": matrix,
        }
    finally:
        conn.close()


@router.get(
    "/api/modern/crossovers",
    summary="List verified Stage-2 1-to-1 Pairwise Cross-Over analyses (Bible x Discipline & Discipline x Discipline)",
)
def list_crossovers(
    lang: str = Query("zh-HK", description="Target language: zh-HK or en."),
    pair_type: str | None = Query(None, description="Filter: bible_x_discipline or discipline_x_discipline."),
    slug: str | None = Query(None, description="Filter by shared Layer 2 situation slug."),
    discipline: str | None = Query(None, description="Filter pairs involving a discipline (psychology, counseling, economics)."),
):
    lg = _norm_lang(lang)
    conn = _db()
    try:
        with conn.cursor() as cur:
            where = ["lang=%s", "xc_status='verified'", "spark_score >= 3"]
            params: list[Any] = [lg]
            if pair_type and pair_type.strip() in ("bible_x_discipline", "discipline_x_discipline"):
                where.append("pair_type=%s")
                params.append(pair_type.strip())
            if slug and slug.strip():
                where.append("shared_slug=%s")
                params.append(slug.strip().lower())
            if discipline and discipline.strip().lower() in MODERN_DISCS:
                d = discipline.strip().lower()
                where.append("(domain_a=%s OR domain_b=%s)")
                params.extend([d, d])

            cur.execute(
                f"""
                SELECT pair_id, shared_slug, pair_type, domain_a, id_a, title_a,
                       domain_b, id_b, title_b, spark_pre_score, spark_score, model, content, updated_at
                FROM scholar_crossovers
                WHERE {' AND '.join(where)}
                ORDER BY spark_score DESC, spark_pre_score DESC, pair_type ASC, shared_slug ASC
                LIMIT 100
                """,
                tuple(params),
            )
            items = _hydrate_crossovers(cur, cur.fetchall(), lg)
        return {"lang": lg, "total": len(items), "items": items}
    finally:
        conn.close()


@router.get(
    "/api/modern/passage/{passage_id}/crossovers",
    summary="Lazy-loaded 10-second HUD 1-to-1 Cross-Over cards for a specific Bibleome passage",
)
def get_passage_crossovers(
    passage_id: int,
    lang: str = Query("zh-HK", description="Target language: zh-HK or en."),
    min_spark: int = Query(3, ge=1, le=5, description="Minimum Blind-Critic spark score."),
):
    lg = _norm_lang(lang)
    conn = _db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT pair_id, shared_slug, pair_type, domain_a, id_a, title_a,
                       domain_b, id_b, title_b, spark_pre_score, spark_score, model, content, updated_at
                FROM scholar_crossovers
                WHERE domain_a = 'bibleome' AND id_a = %s
                  AND lang = %s AND xc_status = 'verified' AND spark_score >= %s
                ORDER BY spark_score DESC, spark_pre_score DESC
                LIMIT 6
                """,
                (str(passage_id), lg, int(min_spark)),
            )
            items = _hydrate_crossovers(cur, cur.fetchall(), lg)
        return {
            "lang": lg,
            "passage_id": int(passage_id),
            "count": len(items),
            "items": items,
        }
    finally:
        conn.close()


@router.get(
    "/api/modern/units",
    summary="List verified Double-Blind Modern OIA units across Psychology, Counseling, and Economics",
)
def list_modern_units(
    lang: str = Query("zh-HK", description="Target language: zh-HK or en."),
    discipline: str | None = Query(None, description="Filter by discipline: psychology, counseling, economics."),
    tag: str | None = Query(None, description="Filter by Layer 2 situation slug."),
):
    lg = _norm_lang(lang)
    conn = _db()
    try:
        with conn.cursor() as cur:
            where = ["u.mc_status='verified'", "u.lang=%s"]
            params: list[Any] = [lg]
            if discipline and discipline.strip().lower() in MODERN_DISCS:
                where.append("u.discipline=%s")
                params.append(discipline.strip().lower())
            if tag and tag.strip():
                where.append(
                    "EXISTS (SELECT 1 FROM modern_oia_hashtags mh WHERE mh.unit_id=u.unit_id AND mh.prompt_ver=u.prompt_ver AND mh.active=1 AND mh.slug=%s)"
                )
                params.append(tag.strip().lower())

            cur.execute(
                f"""
                SELECT u.unit_id, u.discipline, u.evidence_tier, u.title, u.subtitle,
                       u.model, u.tacit_pack, u.content
                FROM modern_oia_units u
                WHERE {' AND '.join(where)}
                ORDER BY FIELD(u.discipline, 'psychology', 'counseling', 'economics'), u.unit_id
                """,
                tuple(params),
            )
            rows = cur.fetchall()
            uids = [r[0] for r in rows]
            ht_map = _fetch_unit_hashtags(cur, uids, lg)

        items = []
        for uid, disc, tier, title, sub, model, tpack, raw_c in rows:
            try:
                obj = json.loads(raw_c) if isinstance(raw_c, str) else raw_c
            except Exception:
                obj = {}
            meta = obj.get("meta") or {}
            ins = obj.get("insight") or {}
            myth = obj.get("pop_myth_debunked") or {}
            sids = _collect_source_ids(obj)
            items.append({
                "unit_id": uid,
                "discipline": disc,
                "discipline_label": _disc_label(disc, lg),
                "evidence_tier": tier,
                "title": title,
                "subtitle": sub or "",
                "core_finding": str(meta.get("core_finding") or ""),
                "insight_headline": str(ins.get("headline") or ""),
                "myth_preview": str(myth.get("myth") or ""),
                "model": model,
                "tacit_pack": tpack or "",
                "source_count": len(sids),
                "hashtags": ht_map.get(uid) or [],
            })
        return {"lang": lg, "total": len(items), "items": items}
    finally:
        conn.close()


@router.get(
    "/api/modern/units/{unit_id}",
    summary="Get full verified Double-Blind Modern OIA unit with clickable DOI provenance and 1-to-1 Cross-Overs",
)
def get_modern_unit(
    unit_id: str,
    lang: str = Query("zh-HK", description="Target language: zh-HK or en."),
):
    lg = _norm_lang(lang)
    conn = _db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT unit_id, discipline, evidence_tier, title, subtitle, model, tacit_pack, content, updated_at
                FROM modern_oia_units
                WHERE unit_id=%s AND lang=%s AND mc_status='verified'
                ORDER BY prompt_ver DESC LIMIT 1
                """,
                (unit_id.strip(), lg),
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(status_code=404, detail=f"Modern OIA unit '{unit_id}' not found")
            uid, disc, tier, title, sub, model, tpack, raw_c, upd = row
            obj = json.loads(raw_c) if isinstance(raw_c, str) else raw_c
            sids = _collect_source_ids(obj)
            sources_map = _fetch_sources_map(cur, sids)
            hts = _fetch_unit_hashtags(cur, [uid], lg).get(uid) or []
            slugs = [h["slug"] for h in hts]

            # Stage 2 1-to-1 Cross-Overs involving this unit
            cur.execute(
                """
                SELECT pair_id, shared_slug, pair_type, domain_a, id_a, title_a,
                       domain_b, id_b, title_b, spark_pre_score, spark_score, model, content, updated_at
                FROM scholar_crossovers
                WHERE lang=%s AND xc_status='verified' AND spark_score >= 3
                  AND ((domain_a=%s AND id_a=%s) OR (domain_b=%s AND id_b=%s))
                ORDER BY spark_score DESC, spark_pre_score DESC
                LIMIT 12
                """,
                (lg, disc, uid, disc, uid),
            )
            unit_crossovers = _hydrate_crossovers(cur, cur.fetchall(), lg)

            # Find Bible OIA passages naturally colliding via any of this unit's Layer 2 hashtags
            bible_pids: list[int] = []
            matched_by_pid: dict[int, list[str]] = {}
            if slugs:
                ph = ",".join(["%s"] * len(slugs))
                cur.execute(
                    f"""
                    SELECT passage_id, slug
                    FROM oia_passage_hashtags
                    WHERE active = 1 AND layer = 2 AND slug IN ({ph})
                    ORDER BY passage_id ASC
                    LIMIT 36
                    """,
                    tuple(slugs),
                )
                for pid, sl in cur.fetchall():
                    pid = int(pid)
                    if pid not in matched_by_pid:
                        bible_pids.append(pid)
                    matched_by_pid.setdefault(pid, []).append(sl)

        bible_cards = []
        if bible_pids:
            from hashtag_routes import _hydrate_passage_cards
            bible_cards = _hydrate_passage_cards(conn, bible_pids[:12], lang=lg, matched_slugs_by_pid=matched_by_pid)

        return {
            "lang": lg,
            "unit_id": uid,
            "discipline": disc,
            "discipline_label": _disc_label(disc, lg),
            "evidence_tier": tier,
            "title": title,
            "subtitle": sub or "",
            "model": model,
            "tacit_pack": tpack or "",
            "updated_at": str(upd),
            "oia": obj,
            "hashtags": hts,
            "sources": sources_map,
            "crossovers": unit_crossovers,
            "crossover_bible_passages": bible_cards,
        }
    finally:
        conn.close()


@router.get(
    "/api/modern/crossover/{slug}",
    summary="Stage-2 1-to-1 Cross-Over cards + Stage-1 Double-Blind raw OIA drafts for a shared Layer 2 situation",
)
def get_crossover_by_slug(
    slug: str,
    lang: str = Query("zh-HK", description="Target language: zh-HK or en."),
):
    lg = _norm_lang(lang)
    sl = slug.strip().lower()
    conn = _db()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT h.slug, h.category,
                       COALESCE(hl.label, h.slug) AS label,
                       COALESCE(hl_en.description, '') AS desc_en
                FROM oia_hashtags h
                LEFT JOIN oia_hashtag_labels hl ON hl.slug = h.slug AND hl.lang = %s
                LEFT JOIN oia_hashtag_labels hl_en ON hl_en.slug = h.slug AND hl_en.lang = 'en'
                WHERE h.slug = %s AND h.layer = 2
                LIMIT 1
                """,
                (lg, sl),
            )
            srow = cur.fetchone()
            if not srow:
                raise HTTPException(status_code=404, detail=f"Layer 2 situation '{sl}' not found")
            _, cat, sl_label, desc_en = srow

            # Stage 2: Verified 1-to-1 Pairwise Cross-Over analyses for this situation
            cur.execute(
                """
                SELECT pair_id, shared_slug, pair_type, domain_a, id_a, title_a,
                       domain_b, id_b, title_b, spark_pre_score, spark_score, model, content, updated_at
                FROM scholar_crossovers
                WHERE shared_slug = %s AND lang = %s AND xc_status = 'verified' AND spark_score >= 3
                ORDER BY FIELD(pair_type, 'bible_x_discipline', 'discipline_x_discipline'),
                         spark_score DESC, spark_pre_score DESC
                """,
                (sl, lg),
            )
            crossovers = _hydrate_crossovers(cur, cur.fetchall(), lg)

            # Stage 1 Top Sphere: independent Modern OIA units naturally tagged with `sl`
            cur.execute(
                """
                SELECT u.unit_id, u.discipline, u.evidence_tier, u.title, u.subtitle,
                       u.model, u.tacit_pack, u.content,
                       COALESCE(mhi.why, '') AS match_why
                FROM modern_oia_hashtags mh
                JOIN modern_oia_units u
                  ON u.unit_id = mh.unit_id AND u.prompt_ver = mh.prompt_ver
                 AND u.lang = %s AND u.mc_status = 'verified'
                LEFT JOIN modern_oia_hashtag_i18n mhi
                  ON mhi.unit_id = mh.unit_id AND mhi.prompt_ver = mh.prompt_ver
                 AND mhi.slug = mh.slug AND mhi.lang = %s
                WHERE mh.active = 1 AND mh.slug = %s
                ORDER BY FIELD(u.discipline, 'psychology', 'counseling', 'economics'), u.unit_id
                """,
                (lg, lg, sl),
            )
            mrows = cur.fetchall()
            all_sids: list[str] = []
            parsed_m = []
            for r in mrows:
                uid, disc, tier, title, sub, model, tpack, raw_c, mwhy = r
                obj = json.loads(raw_c) if isinstance(raw_c, str) else raw_c
                sids = _collect_source_ids(obj)
                for s in sids:
                    if s not in all_sids:
                        all_sids.append(s)
                parsed_m.append((uid, disc, tier, title, sub, model, tpack, obj, mwhy, sids))
            sources_map = _fetch_sources_map(cur, all_sids)
            ht_map = _fetch_unit_hashtags(cur, [x[0] for x in parsed_m], lg)

            modern_items = []
            for uid, disc, tier, title, sub, model, tpack, obj, mwhy, sids in parsed_m:
                modern_items.append({
                    "unit_id": uid,
                    "discipline": disc,
                    "discipline_label": _disc_label(disc, lg),
                    "evidence_tier": tier,
                    "title": title,
                    "subtitle": sub or "",
                    "model": model,
                    "tacit_pack": tpack or "",
                    "match_why": mwhy or "",
                    "oia": obj,
                    "hashtags": ht_map.get(uid) or [],
                    "sources": {s: sources_map[s] for s in sids if s in sources_map},
                })

            # Stage 1 Bottom Sphere: independent Bibleome OIA passages naturally tagged with `sl`
            cur.execute(
                """
                SELECT ph.passage_id, COALESCE(phi.why, '') AS match_why
                FROM oia_passage_hashtags ph
                LEFT JOIN oia_passage_hashtag_i18n phi
                  ON phi.passage_id = ph.passage_id AND phi.prompt_ver = ph.prompt_ver
                 AND phi.slug = ph.slug AND phi.lang = %s
                WHERE ph.active = 1 AND ph.layer = 2 AND ph.slug = %s
                ORDER BY ph.passage_id ASC
                LIMIT 30
                """,
                (lg, sl),
            )
            b_hits = cur.fetchall()
            b_pids = [int(r[0]) for r in b_hits]
            b_why_map = {int(r[0]): (r[1] or "") for r in b_hits}

        bible_cards = []
        if b_pids:
            from hashtag_routes import _hydrate_passage_cards
            bible_cards = _hydrate_passage_cards(conn, b_pids, lang=lg, matched_slugs_by_pid={pid: [sl] for pid in b_pids})
            for card in bible_cards:
                card["match_why"] = b_why_map.get(card["passage_id"], "")

        return {
            "lang": lg,
            "situation": {
                "slug": sl,
                "label": sl_label,
                "domain": cat,
                "domain_label": _dom_label(cat, lg),
                "scope_en": desc_en,
            },
            "crossover_count": len(crossovers),
            "crossovers": crossovers,
            "modern_count": len(modern_items),
            "bible_count": len(bible_cards),
            "modern_units": modern_items,
            "bible_passages": bible_cards,
        }
    finally:
        conn.close()
