"""Project 172 (bibleome movie): Read-only FastAPI router for bilingual (EN + zh-HK Cantonese colloquial)
voice-only (no music) story scripts, 14-domain storyboards, locked refs, and rendered MP4 playback.
Strictly read-only per LLM_API_AUDIT.md.
"""

from __future__ import annotations

import json
import os
from typing import Any

import pymysql
from fastapi import APIRouter, HTTPException

router = APIRouter(tags=["movie"])


def _conn():
    return pymysql.connect(
        host=os.environ.get("BIBLEOME_DB_HOST", "127.0.0.1"),
        user=os.environ.get("BIBLEOME_DB_USER", "bibleome"),
        password=os.environ.get("BIBLEOME_DB_PASS", ""),
        database="bibleome",
        charset="utf8mb4",
        autocommit=True,
        cursorclass=pymysql.cursors.DictCursor,
    )


def _jloads(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, (dict, list)):
        return val
    try:
        return json.loads(val)
    except Exception:
        return None


@router.get("/api/movie/passage/{passage_id}", include_in_schema=False)
def get_passage_movie(passage_id: int) -> dict[str, Any]:
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT p.passage_id, p.book_no, p.chapter, p.v_start, p.v_end, p.title_zh, p.title_en,
                       b.name_zh AS book_zh, b.name_en AS book_en, b.osis
                FROM passages p
                JOIN books b ON b.book_no = p.book_no
                WHERE p.passage_id = %s
                """,
                (passage_id,),
            )
            prow = cur.fetchone()
            if not prow:
                raise HTTPException(status_code=404, detail="Passage not found")

            cur.execute("SELECT * FROM passage_story_scripts WHERE passage_id = %s", (passage_id,))
            srow = cur.fetchone()
            ref_zh = f"{prow['book_zh']} {prow['chapter']}:{prow['v_start']}-{prow['v_end']}"
            ref_en = f"{prow['book_en']} {prow['chapter']}:{prow['v_start']}-{prow['v_end']}"

            if not srow:
                return {
                    "passage_id": passage_id,
                    "ref_zh": ref_zh,
                    "ref_en": ref_en,
                    "has_movie": False,
                    "status": "not_generated",
                    "voice_only": True,
                    "no_music": True,
                }

            cast = _jloads(srow.get("cast_json")) or []
            vctx = _jloads(srow.get("visual_context_json")) or {}
            script_en = _jloads(srow.get("script_en_json"))
            script_zh = _jloads(srow.get("script_zh_hk_json"))
            guard_rep = _jloads(srow.get("guard_report_json"))

            # Fetch matching locked Style 1 reference plates (characters + artifacts/visions)
            asset_keys = [c.get("char_key") for c in cast if isinstance(c, dict) and c.get("char_key")]
            vc_inner = vctx.get("visual_context") or {}
            for a in (vc_inner.get("artifacts") or []):
                if isinstance(a, dict) and a.get("item_key"):
                    asset_keys.append(a["item_key"])
            if isinstance(vc_inner.get("vision"), dict) and vc_inner["vision"].get("item_key"):
                asset_keys.append(vc_inner["vision"]["item_key"])

            locked_refs = []
            if asset_keys:
                ph = ",".join(["%s"] * len(asset_keys))
                cur.execute(
                    f"SELECT asset_kind, asset_key, stage_id, angle_tag, image_path, qc_status "
                    f"FROM movie_char_refs WHERE qc_status='locked' AND asset_key IN ({ph})",
                    tuple(asset_keys),
                )
                locked_refs = cur.fetchall()

            return {
                "passage_id": passage_id,
                "ref_zh": ref_zh,
                "ref_en": ref_en,
                "has_movie": srow["status"] in ("pending_render", "images_ready", "rendered"),
                "status": srow["status"],
                "route_tier": srow["route_tier"],
                "narrator_char_key": srow["narrator_char_key"],
                "narrator_stage_id": srow["narrator_stage_id"],
                "llm_model": srow["llm_model"],
                "render_engine": srow["render_engine"],
                "voice_only": True,
                "no_music": True,
                "video_url_zh": srow["video_url_zh"],
                "video_url_en": srow["video_url_en"],
                "cast": cast,
                "visual_context": vctx,
                "script_en": script_en,
                "script_zh_hk": script_zh,
                "guard_report": guard_rep,
                "locked_refs": locked_refs,
            }
    finally:
        conn.close()


@router.get("/api/movie/list", include_in_schema=False)
def list_movies(limit: int = 50) -> dict[str, Any]:
    limit = max(1, min(200, int(limit)))
    conn = _conn()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT status, COUNT(*) AS cnt FROM passage_story_scripts GROUP BY status")
            by_status = {r["status"]: r["cnt"] for r in cur.fetchall()}
            cur.execute("SELECT COUNT(*) AS cnt FROM movie_char_refs WHERE qc_status='locked'")
            locked_refs_count = cur.fetchone()["cnt"]
            cur.execute(
                """
                SELECT s.passage_id, s.route_tier, s.status, s.llm_model, s.video_url_zh, s.video_url_en,
                       JSON_UNQUOTE(JSON_EXTRACT(s.script_zh_hk_json, '$.title_zh_hk')) AS title_zh_hk,
                       JSON_UNQUOTE(JSON_EXTRACT(s.script_en_json, '$.title_en')) AS title_en,
                       p.book_no, p.chapter, p.v_start, p.v_end, b.name_zh AS book_zh, b.name_en AS book_en
                FROM passage_story_scripts s
                JOIN passages p ON p.passage_id = s.passage_id
                JOIN books b ON b.book_no = p.book_no
                WHERE s.status IN ('pending_render','images_ready','rendered')
                ORDER BY p.book_no, p.chapter, p.v_start
                LIMIT %s
                """,
                (limit,),
            )
            items = cur.fetchall()
            return {
                "counts_by_status": by_status,
                "locked_refs_count": locked_refs_count,
                "voice_only": True,
                "no_music": True,
                "items": items,
            }
    finally:
        conn.close()
