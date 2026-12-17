"""Project 160 (GO4.1): Native N-Language Group OIA API Routes.

Mounted in /var/www/bibleome.com/api/app.py on 127.0.0.1:8110.
- Supports synoptic parallels, OT-in-NT intertextual groups, and C-class structural clusters.
- 100% English OpenAPI specification; strict zero CJK when `lang=en`.
- Zero local GPU; deterministic cross-member whitelist verification on import.
"""

from __future__ import annotations

import json
import os
import re
import sys
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

_PACK_DIR = "./server01claw-bibleome/packs/bibleome"
if _PACK_DIR not in sys.path:
    sys.path.insert(0, _PACK_DIR)

from bibleomecore.group_brief import collect_group_whitelists
from bibleomecore.group_checker import validate_group_oia
from bibleomecore.hashtags import (
    get_category_label,
    get_hashtag_label,
    normalize_hashtags_list,
    resolve_slug,
)

router = APIRouter(tags=["Group OIA"])

IMPORT_CODE = os.environ.get("BIBLEOME_GEN_CODE", "").strip()
_CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")


def _db():
    import app as _bapp
    return _bapp.db()


def _clean_lang(lang: str | None) -> str:
    s = (lang or "en").strip()
    return s if s else "en"


def _is_zh(lang: str) -> bool:
    return lang.lower().startswith("zh")


def _resolve_group_label(cur, group_id: int, lang: str) -> tuple[str, str]:
    cur.execute("SELECT lang, title, subtitle FROM oia_group_labels WHERE group_id=%s", (group_id,))
    lmap = {lg: (t or "", s or "") for lg, t, s in cur.fetchall()}
    if lang in lmap:
        return lmap[lang]
    pref = lang.split("-")[0].lower()
    for k, v in lmap.items():
        if k.lower().startswith(pref):
            return v
    if "en" in lmap:
        return lmap["en"]
    return next(iter(lmap.values()), ("", ""))


def _fetch_members_with_verses(cur, group_id: int, lang: str, include_verses: bool = False) -> list[dict[str, Any]]:
    cur.execute(
        """
        SELECT m.passage_id, m.member_role, m.sort_order,
               p.book_no, b.name_en, b.name_zh, p.chapter, p.v_start, p.v_end
        FROM oia_group_members m
        JOIN passages p ON p.passage_id = m.passage_id
        JOIN books b ON b.book_no = p.book_no
        WHERE m.group_id = %s
        ORDER BY m.sort_order, p.book_no, p.chapter, p.v_start
        """,
        (group_id,),
    )
    trans = "cut" if _is_zh(lang) else "web"
    members = []
    for pid, role, sorder, bno, ben, bzh, ch, vs, ve in cur.fetchall():
        ref = f"{bzh} {ch}:{vs}-{ve}" if _is_zh(lang) else f"{ben} {ch}:{vs}-{ve}"
        item: dict[str, Any] = {
            "passage_id": int(pid),
            "role": role,
            "sort_order": int(sorder),
            "book_no": int(bno),
            "book_en": ben,
            "book_zh": bzh,
            "chapter": int(ch),
            "v_start": int(vs),
            "v_end": int(ve),
            "ref": ref,
            "study_hash": f"#/study/{int(bno)}/{int(ch)}?v={int(vs)}",
        }
        if include_verses:
            cur.execute(
                """
                SELECT verse, text FROM verses
                WHERE book_no=%s AND chapter=%s AND verse BETWEEN %s AND %s AND translation=%s
                ORDER BY verse
                """,
                (bno, ch, vs, ve, trans),
            )
            verses = []
            for vno, txt in cur.fetchall():
                clean = re.sub(r"\s+", "", txt or "") if trans == "cut" else re.sub(r"\s+", " ", (txt or "").strip())
                verses.append({"v": int(vno), "text": clean})
            item["verses"] = verses
        members.append(item)
    return members


def _fetch_group_ai_row(cur, group_id: int, lang: str) -> tuple[dict[str, Any] | None, list[str]]:
    cur.execute(
        """
        SELECT lang, prompt_ver, model, content, member_oia_versions, reverse_qa_json, created_at
        FROM oia_group_ai
        WHERE group_id=%s AND retired=0
        ORDER BY prompt_ver DESC
        """,
        (group_id,),
    )
    rows = cur.fetchall()
    if not rows:
        return None, []
    by_lang: dict[str, dict[str, Any]] = {}
    for lg, pver, model, c_raw, mv_raw, rqa_raw, created_at in rows:
        if lg not in by_lang:
            by_lang[lg] = {
                "lang": lg,
                "prompt_ver": int(pver),
                "model": model,
                "content": json.loads(c_raw) if isinstance(c_raw, str) else c_raw,
                "member_oia_versions": json.loads(mv_raw) if isinstance(mv_raw, str) else (mv_raw or {}),
                "reverse_qa": json.loads(rqa_raw) if isinstance(rqa_raw, str) else rqa_raw,
                "created_at": str(created_at),
            }
    avail = sorted(by_lang.keys())
    if lang in by_lang:
        return by_lang[lang], avail
    pref = lang.split("-")[0].lower()
    for k, v in by_lang.items():
        if k.lower().startswith(pref):
            return v, avail
    if "en" in by_lang:
        return by_lang["en"], avail
    return next(iter(by_lang.values())), avail


def upsert_group_hashtags_db(
    conn,
    group_id: int,
    prompt_ver: int,
    lang: str,
    raw_hashtags: Any,
) -> int:
    """Upsert Group OIA hashtags into shared oia_hashtags + normalized oia_group_hashtags/i18n tables."""
    norm = normalize_hashtags_list(raw_hashtags, lang=lang, drop_blacklisted=True, max_items=4)
    if not norm:
        return 0
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE oia_group_hashtags SET active=0 WHERE group_id=%s AND prompt_ver=%s",
            (int(group_id), int(prompt_ver)),
        )
        for item in norm:
            slug = item["slug"]
            cat = item["category"]
            is_canon = 1 if item["is_canonical"] else 0
            src = item["source"]
            lbl = str(item.get("label") or "")[:120]
            why = str(item.get("why") or "")[:500]
            cur.execute(
                """
                INSERT INTO oia_hashtags (slug, category, is_canonical)
                VALUES (%s, %s, %s)
                ON DUPLICATE KEY UPDATE
                  category = IF(is_canonical=1, category, VALUES(category))
                """,
                (slug, cat, is_canon),
            )
            if lbl:
                cur.execute(
                    """
                    INSERT INTO oia_hashtag_labels (slug, lang, label)
                    VALUES (%s, %s, %s)
                    ON DUPLICATE KEY UPDATE
                      label = IF(VALUES(label) <> '', VALUES(label), label)
                    """,
                    (slug, lang, lbl),
                )
            cur.execute(
                """
                INSERT INTO oia_group_hashtags (group_id, prompt_ver, slug, source, weight, active)
                VALUES (%s, %s, %s, %s, 1.0, 1)
                ON DUPLICATE KEY UPDATE
                  source = VALUES(source),
                  active = 1
                """,
                (int(group_id), int(prompt_ver), slug, src),
            )
            cur.execute(
                """
                INSERT INTO oia_group_hashtag_i18n (group_id, prompt_ver, slug, lang, label, why)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                  label = IF(VALUES(label) <> '', VALUES(label), label),
                  why = IF(VALUES(why) <> '', VALUES(why), why)
                """,
                (int(group_id), int(prompt_ver), slug, lang, lbl, why),
            )
    return len(norm)


def fetch_group_hashtags_db(conn, group_id: int, lang: str = "en") -> list[dict[str, Any]]:
    lg = _clean_lang(lang)
    is_en = lg.lower().startswith("en")
    pref = lg.split("-")[0].lower()
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT gh.slug, h.category, h.is_canonical, gh.source, gh.prompt_ver
            FROM oia_group_hashtags gh
            JOIN oia_hashtags h ON gh.slug = h.slug
            WHERE gh.group_id=%s AND gh.active=1
              AND gh.prompt_ver = (
                SELECT MAX(prompt_ver) FROM oia_group_hashtags WHERE group_id=%s AND active=1
              )
            ORDER BY h.is_canonical DESC, gh.slug ASC
            """,
            (int(group_id), int(group_id)),
        )
        rows = cur.fetchall()
        if not rows:
            return []
        slugs = [r[0] for r in rows]
        eff_ver = int(rows[0][4])
        ph = ",".join(["%s"] * len(slugs))
        cur.execute(
            f"SELECT slug, lang, label, why FROM oia_group_hashtag_i18n WHERE group_id=%s AND prompt_ver=%s AND slug IN ({ph})",
            (int(group_id), eff_ver, *slugs),
        )
        i18n_map: dict[str, dict[str, tuple[str, str]]] = {}
        for sl, il, lb, wy in cur.fetchall():
            i18n_map.setdefault(sl, {})[il] = (lb or "", wy or "")

        out: list[dict[str, Any]] = []
        for slug, cat, is_canon, src, _ in rows:
            im = i18n_map.get(slug) or {}
            rec = im.get(lg) or next((v for k, v in im.items() if k.split("-")[0].lower() == pref), None) or im.get("en") or ("", "")
            label = get_hashtag_label(slug, lang=lg) if is_canon else (rec[0] or get_hashtag_label(slug, lang=lg))
            why = rec[1]
            if is_en:
                if _CJK_RE.search(why):
                    why = (im.get("en") or ("", ""))[1]
                    if _CJK_RE.search(why):
                        why = ""
                if _CJK_RE.search(label):
                    label = get_hashtag_label(slug, lang="en")
            out.append({
                "slug": slug,
                "label": label,
                "category": cat,
                "category_label": get_category_label(cat, lang=lg),
                "is_canonical": bool(is_canon),
                "source": src,
                "why": why,
            })
        return out


@router.get("/api/group-oia", summary="List cross-passage OIA groups (synoptic, OT-in-NT, structural clusters)")
def list_group_oia(
    lang: str = Query("en", description="Target display language code (e.g. en, zh-HK)."),
    group_type: str | None = Query(None, description="Filter by synoptic, ot_in_nt, or structural_cluster."),
    tag: str | None = Query(None, description="Optional situation hashtag slug filter."),
    only_ready: bool = Query(False, description="If true, return only groups that already have generated Group OIA."),
    limit: int = Query(60, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    lg = _clean_lang(lang)
    conn = _db()
    try:
        cur = conn.cursor()
        where = ["g.active = 1"]
        params: list[Any] = []
        if group_type in ("synoptic", "ot_in_nt", "structural_cluster"):
            where.append("g.group_type = %s")
            params.append(group_type)
        if tag and tag.strip():
            r_slug, _ = resolve_slug(tag.strip())
            where.append("EXISTS (SELECT 1 FROM oia_group_hashtags gh WHERE gh.group_id=g.group_id AND gh.active=1 AND gh.slug=%s)")
            params.append(r_slug or tag.strip().lower())
        if only_ready:
            where.append("EXISTS (SELECT 1 FROM oia_group_ai ga WHERE ga.group_id=g.group_id AND ga.retired=0)")

        where_sql = " AND ".join(where)
        cur.execute(f"SELECT COUNT(*) FROM oia_groups g WHERE {where_sql}", tuple(params))
        total = int(cur.fetchone()[0])

        cur.execute(
            f"""
            SELECT g.group_id, g.slug, g.group_type, g.is_pilot, g.canonical_order,
                   EXISTS(SELECT 1 FROM oia_group_ai ga WHERE ga.group_id=g.group_id AND ga.retired=0) AS has_ai
            FROM oia_groups g
            WHERE {where_sql}
            ORDER BY has_ai DESC, g.is_pilot DESC, g.canonical_order ASC, g.group_id ASC
            LIMIT %s OFFSET %s
            """,
            tuple(params + [limit, offset]),
        )
        rows = cur.fetchall()
        items = []
        for gid, slug, gtype, is_pilot, corder, has_ai in rows:
            gid = int(gid)
            title, subtitle = _resolve_group_label(cur, gid, lg)
            members = _fetch_members_with_verses(cur, gid, lg, include_verses=False)
            ai_row, avail_langs = _fetch_group_ai_row(cur, gid, lg) if has_ai else (None, [])
            headline = ""
            summary = ""
            if ai_row and isinstance(ai_row.get("content"), dict):
                c = ai_row["content"]
                headline = str((c.get("group_insight") or {}).get("headline") or "")
                summary = str((c.get("meta") or {}).get("synthesis_summary") or "")
            hts = fetch_group_hashtags_db(conn, gid, lang=lg)
            if not hts and ai_row and isinstance(ai_row.get("content"), dict):
                hts = ai_row["content"].get("hashtags") or []
            items.append({
                "group_id": gid,
                "slug": slug,
                "group_type": gtype,
                "is_pilot": bool(is_pilot),
                "has_ai": bool(has_ai),
                "available_langs": avail_langs,
                "title": title,
                "subtitle": subtitle,
                "insight_headline": headline,
                "synthesis_summary": summary,
                "hashtags": hts,
                "members": members,
            })
        return {"ok": True, "lang": lg, "total": total, "items": items}
    finally:
        conn.close()


@router.get("/api/group-oia/{group_id}", summary="Get full Group OIA analysis with side-by-side member passages")
def get_group_oia_detail(
    group_id: int,
    lang: str = Query("en", description="Target display language code (e.g. en, zh-HK)."),
):
    lg = _clean_lang(lang)
    conn = _db()
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT group_id, slug, group_type, is_pilot, meta_json FROM oia_groups WHERE group_id=%s AND active=1",
            (group_id,),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Group OIA not found")
        gid, slug, gtype, is_pilot, meta_raw = row
        title, subtitle = _resolve_group_label(cur, int(gid), lg)
        members = _fetch_members_with_verses(cur, int(gid), lg, include_verses=True)
        ai_row, avail_langs = _fetch_group_ai_row(cur, int(gid), lg)
        hts = fetch_group_hashtags_db(conn, int(gid), lang=lg)
        if not hts and ai_row and isinstance(ai_row.get("content"), dict):
            hts = ai_row["content"].get("hashtags") or []
        return {
            "ok": True,
            "lang": lg,
            "group": {
                "group_id": int(gid),
                "slug": slug,
                "group_type": gtype,
                "is_pilot": bool(is_pilot),
                "title": title,
                "subtitle": subtitle,
                "meta": json.loads(meta_raw) if isinstance(meta_raw, str) else (meta_raw or {}),
            },
            "members": members,
            "available_langs": avail_langs,
            "hashtags": hts,
            "ai": ai_row,
        }
    finally:
        conn.close()


@router.get("/api/passage/{passage_id}/groups", summary="List cross-passage OIA groups containing a given passage")
def get_passage_groups(
    passage_id: int,
    lang: str = Query("en", description="Target display language code (e.g. en, zh-HK)."),
):
    lg = _clean_lang(lang)
    conn = _db()
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT g.group_id, g.slug, g.group_type, g.is_pilot,
                   EXISTS(SELECT 1 FROM oia_group_ai ga WHERE ga.group_id=g.group_id AND ga.retired=0) AS has_ai,
                   (SELECT COUNT(*) FROM oia_group_members m2 WHERE m2.group_id=g.group_id) AS member_count
            FROM oia_group_members m
            JOIN oia_groups g ON g.group_id = m.group_id
            WHERE m.passage_id = %s AND g.active = 1
            ORDER BY has_ai DESC, g.is_pilot DESC, g.canonical_order ASC
            """,
            (passage_id,),
        )
        rows = cur.fetchall()
        out = []
        for gid, slug, gtype, is_pilot, has_ai, mcnt in rows:
            title, subtitle = _resolve_group_label(cur, int(gid), lg)
            out.append({
                "group_id": int(gid),
                "slug": slug,
                "group_type": gtype,
                "is_pilot": bool(is_pilot),
                "has_ai": bool(has_ai),
                "member_count": int(mcnt),
                "title": title,
                "subtitle": subtitle,
            })
        return {"ok": True, "passage_id": passage_id, "lang": lg, "groups": out}
    finally:
        conn.close()


class GroupOiaImportBody(BaseModel):
    code: str = Field(..., description="Import authorization code.")
    lang: str = Field("en", description="Language code of the Group OIA payload.")
    prompt_ver: int = Field(1, ge=1)
    model: str = Field("grok-0gpu (grok-4.7-build-fast)")
    content: dict[str, Any]
    member_oia_versions: dict[str, Any] | None = None
    reverse_qa: dict[str, Any] | None = None


@router.post("/api/group-oia/{group_id}/import", summary="Validate and import a Group OIA payload")
def import_group_oia(group_id: int, body: GroupOiaImportBody):
    if not IMPORT_CODE or body.code != IMPORT_CODE:
        raise HTTPException(status_code=403, detail="Invalid import code")
    lg = _clean_lang(body.lang)
    conn = _db()
    try:
        cur = conn.cursor()
        cur.execute("SELECT group_type FROM oia_groups WHERE group_id=%s AND active=1", (group_id,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Group not found")
        gtype = row[0]

        members = _fetch_members_with_verses(cur, group_id, "en", include_verses=False)
        wl = collect_group_whitelists(conn, members)
        allowed_refs = {tuple(x) for x in wl["allowed_refs"]}
        allowed_strongs = set(wl["allowed_strongs"])

        errs = validate_group_oia(
            body.content,
            group_type=gtype,
            allowed_refs=allowed_refs,
            allowed_strongs=allowed_strongs,
            lang=lg,
        )
        if errs:
            raise HTTPException(status_code=422, detail={"ok": False, "errors": errs})

        cur.execute(
            """
            INSERT INTO oia_group_ai (group_id, lang, prompt_ver, model, content, member_oia_versions, reverse_qa_json, retired)
            VALUES (%s, %s, %s, %s, %s, %s, %s, 0)
            ON DUPLICATE KEY UPDATE
              model = VALUES(model),
              content = VALUES(content),
              member_oia_versions = VALUES(member_oia_versions),
              reverse_qa_json = VALUES(reverse_qa_json),
              retired = 0
            """,
            (
                group_id,
                lg,
                int(body.prompt_ver),
                body.model[:80],
                json.dumps(body.content, ensure_ascii=False),
                json.dumps(body.member_oia_versions or {}, ensure_ascii=False),
                json.dumps(body.reverse_qa, ensure_ascii=False) if body.reverse_qa else None,
            ),
        )
        if isinstance(body.content.get("hashtags"), list) and body.content.get("hashtags"):
            upsert_group_hashtags_db(conn, group_id, int(body.prompt_ver), lg, body.content.get("hashtags"))
        conn.commit()
        return {"ok": True, "group_id": group_id, "lang": lg, "prompt_ver": int(body.prompt_ver)}
    finally:
        conn.close()
