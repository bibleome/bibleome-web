"""Isolated read-only Pastoral Discovery API router for Bibleome (Project 163: DEV2/DEV3/DEV4).

IRON RULES:
  - All endpoints have include_in_schema=False (LF-1: never alters the 27 frozen public OpenAPI endpoints).
  - Strictly read-only, querying ONLY isolated pastoral tables/JSON (NEVER touches cross_refs or allusions).
"""

from __future__ import annotations

import datetime as _dt
import json
import os
from typing import Any

from fastapi import APIRouter, Query
import pymysql

router = APIRouter(tags=["pastoral"], include_in_schema=False)

DATA_DIR = os.environ.get("DEVOTION244_DATA_DIR", "./geminigram/devotion244/out")


def _get_db_cfg() -> dict[str, Any]:
    # Reuse bibleome app DB env/config cleanly (zero hardcoded secrets)
    host = os.environ.get("BIBLEOME_DB_HOST", "127.0.0.1")
    user = os.environ.get("BIBLEOME_DB_USER", "bibleome")
    password = os.environ.get("BIBLEOME_DB_PASS", "")
    if not password:
        env_p = "./.config/bibleome/local.env"
        if os.path.exists(env_p):
            for ln in open(env_p, encoding="utf-8"):
                if ln.startswith("BIBLEOME_DB_PASS="):
                    password = ln.split("=", 1)[1].strip()
                    break
    return dict(host=host, user=user, password=password, database="bibleome", charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor)


@router.get("/api/pastoral-links", include_in_schema=False)
def get_pastoral_links(
    book_no: int = Query(..., ge=1, le=66),
    chapter: int = Query(..., ge=1, le=150),
    limit: int = Query(12, ge=1, le=50),
):
    """Isolated Living-TSK pastoral co-occurrence links (separate from scholarly cross_refs)."""
    conn = pymysql.connect(**_get_db_cfg())
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT pc.to_book, pc.to_ch, pc.to_v, pc.co_count, pc.pmi_score, pc.level, pc.cross_testament,
                       b.name_zh, b.name_en
                FROM pastoral_cooccurrence pc
                JOIN books b ON b.book_no = pc.to_book
                WHERE pc.from_book=%s AND pc.from_ch=%s
                ORDER BY pc.co_count DESC, pc.pmi_score DESC
                LIMIT %s
                """,
                (book_no, chapter, limit),
            )
            rows = cur.fetchall()
    finally:
        conn.close()
    return {
        "layer": "pastoral_cooccurrence",
        "disclaimer": "Derived from pastoral devotional co-reading statistics; strictly separate from scholarly TSK cross_refs.",
        "book_no": book_no,
        "chapter": chapter,
        "count": len(rows),
        "links": [
            {
                "book_no": int(r["to_book"]),
                "chapter": int(r["to_ch"]),
                "verse": int(r["to_v"]),
                "ref_zh": f"{r['name_zh']} {r['to_ch']}" + (f":{r['to_v']}" if r["to_v"] else ""),
                "ref_en": f"{r['name_en']} {r['to_ch']}" + (f":{r['to_v']}" if r["to_v"] else ""),
                "co_count": int(r["co_count"]),
                "pmi_score": round(float(r["pmi_score"]), 3),
                "level": r["level"],
                "cross_testament": bool(r["cross_testament"]),
            }
            for r in rows
        ],
    }


@router.get("/api/pastoral-struggles", include_in_schema=False)
def get_pastoral_struggles(
    slug: str | None = Query(None),
    emotion: str | None = Query(None),
    limit: int = Query(12, ge=1, le=40),
):
    """Browse HK modern life-struggle categories or fetch matched scripture + OIA + 4-min video passages."""
    conn = pymysql.connect(**_get_db_cfg())
    try:
        with conn.cursor() as cur:
            if not slug and not emotion:
                cur.execute(
                    """
                    SELECT slug, label_zh, label_en, domain, emotion,
                           COUNT(*) AS chapter_count, SUM(weight) AS total_weight
                    FROM pastoral_struggle_map
                    GROUP BY slug, label_zh, label_en, domain, emotion
                    ORDER BY total_weight DESC
                    """
                )
                cats = cur.fetchall()
                return {"count": len(cats), "categories": cats}

            where = "WHERE m.slug=%s" if slug else "WHERE m.emotion=%s"
            val = slug if slug else emotion
            cur.execute(
                f"""
                SELECT m.slug, m.label_zh, m.label_en, m.domain, m.emotion,
                       m.book_no, m.chapter, m.passage_id, m.weight,
                       b.name_zh, b.name_en,
                       pv.mp4_url, pv.en_mp4_url
                FROM pastoral_struggle_map m
                JOIN books b ON b.book_no = m.book_no
                LEFT JOIN passage_video pv ON pv.passage_id = m.passage_id AND pv.status='published'
                {where}
                ORDER BY m.weight DESC
                LIMIT %s
                """,
                (val, limit),
            )
            rows = cur.fetchall()
    finally:
        conn.close()
    return {
        "query": {"slug": slug, "emotion": emotion},
        "count": len(rows),
        "items": [
            {
                "slug": r["slug"],
                "label_zh": r["label_zh"],
                "label_en": r["label_en"],
                "domain": r["domain"],
                "emotion": r["emotion"],
                "book_no": int(r["book_no"]),
                "chapter": int(r["chapter"]),
                "passage_id": int(r["passage_id"]),
                "ref_zh": f"{r['name_zh']} {r['chapter']}",
                "ref_en": f"{r['name_en']} {r['chapter']}",
                "weight": int(r["weight"]),
                "zh_video_url": r["mp4_url"],
                "en_video_url": r["en_mp4_url"],
            }
            for r in rows
        ],
    }


@router.get("/api/pastoral-plan365", include_in_schema=False)
def get_pastoral_plan365(
    mm_dd: str | None = Query(None, description="Optional MM-DD (defaults to today HKT)"),
    month: int | None = Query(None, ge=1, le=12),
):
    """Return today's or a month's entry from the 365-day seasonal cadence devotional plan."""
    p = os.path.join(DATA_DIR, "plan_365_days.json")
    if not os.path.exists(p):
        return {"error": "plan_365_days.json not deployed yet"}
    data = json.load(open(p, encoding="utf-8"))
    days = data.get("days") or []
    if month is not None:
        items = [d for d in days if int(d.get("month", 0)) == month]
        return {"month": month, "count": len(items), "days": items}
    target = mm_dd or _dt.datetime.now().strftime("%m-%d")
    if target == "02-29":
        target = "02-28"
    hit = next((d for d in days if d.get("mm_dd") == target), days[0] if days else None)
    return {"mm_dd": target, "today": hit, "total_days": len(days)}
