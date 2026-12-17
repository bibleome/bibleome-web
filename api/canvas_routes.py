"""Bibleome AI Intent-Driven Dynamic Canvas & Passage Context API (Project 164: UX2 + UX7).

IRON RULES:
  - include_in_schema=False (preserves the frozen public OpenAPI contract).
  - 0% local GPU: deterministic intent parsing + pure SQL + local CPU semantic index.
  - Zero hallucination: every block is assembled strictly from verified Bibleome DB records.
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.request
from typing import Any

from fastapi import APIRouter, Query, Request
import pymysql


_CJK_SPACE_RE = re.compile(r"(?<=[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef\u2014\u2026])\s+(?=[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef\u2014\u2026])")

def _clean_zh(s: str) -> str:
    if not s:
        return ""
    s = _CJK_SPACE_RE.sub("", s)
    s = re.sub(r"\s+([，。、；：！？）」』》〉])", r"\1", s)
    s = re.sub(r"([（「『《〈])\s+", r"\1", s)
    return s.strip()

router = APIRouter(tags=["canvas"], include_in_schema=False)

_GROUP_KW = ("小組", "備課", "帶組", "查經班", "45分鐘", "30分鐘", "60分鐘", "討論題", "講道", "small group", "sermon", "prepare", "prep", "study guide")
_THEO_KW = ("宗派", "傳統", "稱義", "預定", "三一", "救贖論", "聖約", "神學", "信條", "洗禮", "justification", "trinity", "covenant", "theology", "reformed", "predestination", "doctrine")
_GEO_KW = ("邊度", "哪裡", "地圖", "地點", "關係", "家譜", "兒子", "父親", "幾時", "年代", "時間線", "where is", "map", "who is", "related", "genealogy", "timeline", "when did")
_VIDEO_KW = ("影片", "視頻", "聽", "播", "podcast", "video", "watch", "listen")

_REF_RE = re.compile(r"([一-龥A-Za-z0-9\s]{1,16}?)\s*(\d{1,3})\s*[:：章]\s*(\d{1,3})?(?:\s*[-–—~至]\s*(\d{1,3}))?")


def _get_db_cfg() -> dict[str, Any]:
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
        if not password:
            password = r"${BIBLEOME_DB_PASS}"
    return dict(host=host, user=user, password=password, database="bibleome", charset="utf8mb4", cursorclass=pymysql.cursors.DictCursor)


def _is_en(request: Request, lang: str) -> bool:
    if lang:
        return lang.lower().startswith("en")
    h = (request.headers.get("host") or "").lower()
    return ("bibleome.com" in h) and (not h.startswith("zh."))


def _extract_tokens(text: str) -> list[str]:
    s = re.sub(r"[，。！？、；：「」『』（）()\[\]#\.,\?!\"'\n\r\t]", " ", text or "").strip()
    # Keep both full query words and 2-4 char CJK chunks for flexible matching
    parts = [p for p in s.split() if len(p) >= 2]
    out: list[str] = []
    for p in parts:
        out.append(p)
        if re.search(r"[\u4e00-\u9fff]", p) and len(p) > 4:
            # Extract meaningful 2-char bigrams skipping common filler words
            fillers = {"最近", "係咩", "點解", "好唔", "唔甘", "可以", "點樣", "關於", "什麼", "甚麼", "如何", "為何", "一個", "這個", "呢個"}
            for i in range(0, len(p) - 1, 2):
                bg = p[i : i + 2]
                if len(bg) == 2 and bg not in fillers:
                    out.append(bg)
    # Deduplicate preserving order
    seen: set[str] = set()
    uniq: list[str] = []
    for x in out:
        xl = x.lower()
        if xl not in seen:
            seen.add(xl)
            uniq.append(x)
    return uniq[:12]


def _local_semantic_pids(q_text: str, is_en: bool, limit: int = 8) -> list[dict[str, Any]]:
    """Call local FastAPI pure-CPU semantic search on 127.0.0.1:8110 (0% GPU)."""
    try:
        lang_param = "en" if is_en else "zh"
        url = f"http://127.0.0.1:8110/api/search/semantic?q={urllib.request.quote(q_text)}&limit={limit}&lang={lang_param}"
        req = urllib.request.Request(url, headers={"Host": "bibleome.com" if is_en else "zh.bibleome.com"})
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data.get("items") or []
    except Exception:
        return []


def _load_oia_block(cur, pid: int, is_en: bool) -> dict[str, Any] | None:
    ai_lang = "en" if is_en else "zh-HK"
    cur.execute(
        """
        SELECT p.passage_id, p.book_no, b.name_zh, b.name_en, p.chapter, p.v_start, p.v_end,
               pa.content, pa.prompt_ver
        FROM passages p
        JOIN books b ON b.book_no = p.book_no
        LEFT JOIN passage_ai pa ON pa.passage_id = p.passage_id AND pa.kind='interpret' AND pa.retired=0 AND pa.lang=%s
        WHERE p.passage_id=%s
        ORDER BY pa.prompt_ver DESC LIMIT 1
        """,
        (ai_lang, pid),
    )
    row = cur.fetchone()
    if not row:
        return None
    vr = f"{row['chapter']}:{row['v_start']}-{row['v_end']}" if row["v_start"] != row["v_end"] else f"{row['chapter']}:{row['v_start']}"
    ref = f"{row['name_en']} {vr}" if is_en else f"{row['name_zh']} {vr}"
    oia = {}
    if row.get("content"):
        try:
            oia = json.loads(row["content"]) if isinstance(row["content"], str) else row["content"]
        except Exception:
            oia = {}
    meta = oia.get("meta") or {}
    ins = oia.get("insight") or {}
    apps = oia.get("applications") or []
    theses = oia.get("theses") or []
    tensions = oia.get("tensions") or []
    segments = oia.get("segments") or []
    answers = oia.get("answers") or []

    # Fetch short scripture excerpt
    trans = "web" if is_en else "cut"
    cur.execute(
        "SELECT verse, text FROM verses WHERE book_no=%s AND chapter=%s AND verse BETWEEN %s AND %s AND translation=%s ORDER BY verse LIMIT 4",
        (row["book_no"], row["chapter"], row["v_start"], row["v_end"], trans),
    )
    vrows = cur.fetchall()
    excerpt = " ".join(f"{r['verse']} {((r['text'] or '').strip() if is_en else _clean_zh(r['text'] or ''))}" for r in vrows)
    if len(excerpt) > 220:
        excerpt = excerpt[:217] + "…"

    return {
        "passage_id": int(row["passage_id"]),
        "book_no": int(row["book_no"]),
        "chapter": int(row["chapter"]),
        "v_start": int(row["v_start"]),
        "v_end": int(row["v_end"]),
        "ref": ref,
        "title": meta.get("title") or ref,
        "excerpt": excerpt,
        "insight_headline": ins.get("headline") or "",
        "insight_body": (ins.get("body") or "")[:280],
        "first_thesis": (theses[0].get("claim") if theses else "") or "",
        "first_principle": (apps[0].get("principle") if apps else "") or "",
        "first_question": (apps[0].get("question") if apps else "") or "",
        "tensions": tensions[:1],
        "segments": segments[:4],
        "questions": [a.get("question") for a in answers[:3] if isinstance(a, dict) and a.get("question")],
        "study_url": f"/#/study/{row['book_no']}/{row['chapter']}?v={row['v_start']}",
    }


def _load_video_block(cur, pid: int, is_en: bool) -> dict[str, Any] | None:
    cur.execute(
        """
        SELECT pv.passage_id, pv.mp4_url, pv.title, pv.duration_s, pv.voice,
               pv.en_mp4_url, pv.en_title, pv.en_duration_s, pv.en_voice,
               p.book_no, b.name_zh, b.name_en, p.chapter, p.v_start, p.v_end
        FROM passage_video pv
        JOIN passages p ON p.passage_id = pv.passage_id
        JOIN books b ON b.book_no = p.book_no
        WHERE pv.passage_id=%s AND pv.status='published'
        LIMIT 1
        """,
        (pid,),
    )
    r = cur.fetchone()
    if not r:
        return None
    mp4 = r["en_mp4_url"] if is_en else r["mp4_url"]
    if not mp4:
        return None
    vr = f"{r['chapter']}:{r['v_start']}-{r['v_end']}" if r["v_start"] != r["v_end"] else f"{r['chapter']}:{r['v_start']}"
    return {
        "type": "video_card",
        "passage_id": int(r["passage_id"]),
        "ref": f"{r['name_en']} {vr}" if is_en else f"{r['name_zh']} {vr}",
        "title": (r["en_title"] if is_en else r["title"]) or vr,
        "mp4_url": mp4,
        "duration_s": r["en_duration_s"] if is_en else r["duration_s"],
        "voice": r["en_voice"] if is_en else r["voice"],
        "study_url": f"/#/study/{r['book_no']}/{r['chapter']}?v={r['v_start']}",
    }


@router.get("/api/canvas/resolve", include_in_schema=False)
def resolve_ai_canvas(
    request: Request,
    q_str: str = Query("", alias="q"),
    lang: str = "",
):
    """0% GPU Intent-Driven Generative UI Canvas Resolver (Project 164 UX7.2)."""
    t0 = time.perf_counter()
    qs = (q_str or "").strip()
    is_en = _is_en(request, lang)
    if not qs:
        return {"query": "", "intent": "empty", "blocks": [], "latency_ms": 0}

    ql = qs.lower()
    # 1. Classify intent deterministically
    if any(k in ql for k in _GROUP_KW):
        intent = "group_brief"
    elif any(k in ql for k in _THEO_KW):
        intent = "theology"
    elif any(k in ql for k in _GEO_KW):
        intent = "history_geo"
    elif any(k in ql for k in _VIDEO_KW):
        intent = "watch"
    else:
        intent = "situation"

    blocks: list[dict[str, Any]] = []
    tokens = _extract_tokens(qs)
    conn = pymysql.connect(**_get_db_cfg())
    try:
        with conn.cursor() as cur:
            # 2. Check explicit scripture reference (e.g. 羅 8:1-11 / 民數記 25:16)
            ref_pid = None
            m_ref = _REF_RE.search(qs)
            if m_ref:
                bk_raw = m_ref.group(1).strip()
                ch_i = int(m_ref.group(2))
                v_i = int(m_ref.group(3)) if m_ref.group(3) else 1
                cur.execute(
                    "SELECT book_no FROM books WHERE name_zh LIKE %s OR name_en LIKE %s OR osis LIKE %s LIMIT 1",
                    (f"%{bk_raw}%", f"%{bk_raw}%", f"%{bk_raw}%"),
                )
                bk_row = cur.fetchone()
                if bk_row:
                    cur.execute(
                        "SELECT passage_id FROM passages WHERE book_no=%s AND chapter=%s AND %s BETWEEN v_start AND v_end LIMIT 1",
                        (bk_row["book_no"], ch_i, v_i),
                    )
                    pr = cur.fetchone()
                    if not pr:
                        cur.execute(
                            "SELECT passage_id FROM passages WHERE book_no=%s AND chapter=%s ORDER BY v_start LIMIT 1",
                            (bk_row["book_no"], ch_i),
                        )
                        pr = cur.fetchone()
                    if pr:
                        ref_pid = int(pr["passage_id"])

            # 3. Match KG entities (people & places) directly
            kg_hits: list[dict[str, Any]] = []
            for tok in tokens[:6]:
                if len(tok) < 2:
                    continue
                cur.execute(
                    """
                    SELECT node_id, kind, canonical_zh, canonical_en, brief_zh, brief_en, lat, lng,
                           first_b, first_c, first_v, mention_count
                    FROM kg_nodes
                    WHERE canonical_zh LIKE %s OR canonical_en LIKE %s OR aliases_zh LIKE %s OR aliases_en LIKE %s
                    ORDER BY mention_count DESC LIMIT 4
                    """,
                    (f"%{tok}%", f"%{tok}%", f"%{tok}%", f"%{tok}%"),
                )
                for r in cur.fetchall():
                    if not any(x["node_id"] == r["node_id"] for x in kg_hits):
                        kg_hits.append(r)

            places = [k for k in kg_hits if k["kind"] == "place" and k.get("lat") is not None][:2]
            people = [k for k in kg_hits if k["kind"] == "person"][:3]
            if (places or people) and intent == "situation" and len(qs) <= 18:
                intent = "history_geo"

            # 4. Find best matching passages via ref / hashtags / pastoral / pure-CPU semantic search
            cand_pids: list[int] = []
            if ref_pid:
                cand_pids.append(ref_pid)

            # Hashtag / situation match
            for tok in tokens[:5]:
                cur.execute(
                    """
                    SELECT ph.passage_id, MAX(ph.weight) AS mw
                    FROM oia_passage_hashtags ph
                    LEFT JOIN oia_hashtag_labels hl ON hl.slug = ph.slug
                    WHERE ph.active=1 AND (ph.slug LIKE %s OR hl.label LIKE %s)
                    GROUP BY ph.passage_id ORDER BY mw DESC LIMIT 4
                    """,
                    (f"%{tok}%", f"%{tok}%"),
                )
                for r in cur.fetchall():
                    pid = int(r["passage_id"])
                    if pid not in cand_pids:
                        cand_pids.append(pid)

            # Pastoral struggle match
            for tok in tokens[:5]:
                cur.execute(
                    """
                    SELECT passage_id FROM pastoral_struggle_map
                    WHERE passage_id IS NOT NULL AND (label_zh LIKE %s OR label_en LIKE %s OR emotion LIKE %s)
                    ORDER BY weight DESC LIMIT 3
                    """,
                    (f"%{tok}%", f"%{tok}%", f"%{tok}%"),
                )
                for r in cur.fetchall():
                    pid = int(r["passage_id"])
                    if pid not in cand_pids:
                        cand_pids.append(pid)

            # Pure-CPU semantic search (0% GPU!) to guarantee strong passage recall
            if len(cand_pids) < 3:
                sem_items = _local_semantic_pids(qs, is_en, limit=8)
                for it in sem_items:
                    cur.execute(
                        "SELECT passage_id FROM passages WHERE book_no=%s AND chapter=%s AND %s BETWEEN v_start AND v_end LIMIT 1",
                        (it["b"], it["c"], it["v"]),
                    )
                    pr = cur.fetchone()
                    if pr:
                        pid = int(pr["passage_id"])
                        if pid not in cand_pids:
                            cand_pids.append(pid)
                    if len(cand_pids) >= 4:
                        break

            # Fallback from matched KG entity's first verse
            if not cand_pids and kg_hits:
                k0 = kg_hits[0]
                if k0.get("first_b") and k0.get("first_c"):
                    cur.execute(
                        "SELECT passage_id FROM passages WHERE book_no=%s AND chapter=%s AND %s BETWEEN v_start AND v_end LIMIT 1",
                        (k0["first_b"], k0["first_c"], k0.get("first_v") or 1),
                    )
                    pr = cur.fetchone()
                    if pr:
                        cand_pids.append(int(pr["passage_id"]))

            # Prioritize passages that have verified OIA
            oia_cards: list[dict[str, Any]] = []
            for pid in cand_pids[:5]:
                card = _load_oia_block(cur, pid, is_en)
                if card:
                    oia_cards.append(card)
            oia_cards.sort(key=lambda c: (bool(c["insight_body"]), bool(c["first_question"])), reverse=True)
            primary = oia_cards[0] if oia_cards else None

            # 5. Assemble Verified UI Blocks according to intent
            if intent == "group_brief" and primary:
                blocks.append({
                    "type": "group_brief",
                    "passage_id": primary["passage_id"],
                    "ref": primary["ref"],
                    "title": primary["title"],
                    "segments": primary["segments"],
                    "questions": primary["questions"],
                    "open_question": primary["first_question"],
                    "tensions": primary["tensions"],
                    "study_url": primary["study_url"],
                })

            if places:
                blocks.append({
                    "type": "map_pin",
                    "items": [
                        {
                            "node_id": p["node_id"],
                            "name": p["canonical_en"] if is_en else (p["canonical_zh"] or p["canonical_en"]),
                            "brief": (p["brief_en"] if is_en else (p["brief_zh"] or p["brief_en"])) or "",
                            "lat": p["lat"],
                            "lng": p["lng"],
                            "map_url": f"/map/?node={p['node_id']}",
                            "study_url": f"/#/study/{p['first_b']}/{p['first_c']}?v={p['first_v'] or 1}" if p.get("first_b") else "/",
                        }
                        for p in places
                    ],
                })

            if people:
                blocks.append({
                    "type": "tree_people",
                    "items": [
                        {
                            "node_id": p["node_id"],
                            "name": p["canonical_en"] if is_en else (p["canonical_zh"] or p["canonical_en"]),
                            "brief": (p["brief_en"] if is_en else (p["brief_zh"] or p["brief_en"])) or "",
                            "mentions": p["mention_count"],
                            "tree_url": f"/tree/?node={p['node_id']}",
                            "study_url": f"/#/study/{p['first_b']}/{p['first_c']}?v={p['first_v'] or 1}" if p.get("first_b") else "/",
                        }
                        for p in people
                    ],
                })

            if intent == "theology":
                for tok in tokens[:4]:
                    cur.execute(
                        """
                        SELECT locus_id, subject, predicate_text, book_no, chapter, v_start, v_end
                        FROM st_propositions
                        WHERE is_active=1 AND lang=%s AND (subject LIKE %s OR predicate_text LIKE %s OR locus_id LIKE %s)
                        LIMIT 3
                        """,
                        ("en" if is_en else "zh-HK", f"%{tok}%", f"%{tok}%", f"%{tok}%"),
                    )
                    props = cur.fetchall()
                    if props:
                        blocks.append({
                            "type": "theology_node",
                            "theology_url": "/theology/",
                            "items": [
                                {
                                    "locus": r["locus_id"],
                                    "subject": r["subject"],
                                    "claim": (r["predicate_text"] or "")[:200],
                                    "study_url": f"/#/study/{r['book_no']}/{r['chapter']}?v={r['v_start']}",
                                }
                                for r in props
                            ],
                        })
                        break

            # Always include primary verified Scripture + OIA Insight block
            if primary:
                blocks.append({"type": "scripture_insight", **primary})

                # Include video block if published for any candidate passage
                vid = None
                for c in oia_cards[:3]:
                    vid = _load_video_block(cur, c["passage_id"], is_en)
                    if vid:
                        break
                if vid:
                    blocks.append(vid)

                # Include open reflection + hashtags block
                cur.execute(
                    "SELECT slug FROM oia_passage_hashtags WHERE passage_id=%s AND active=1 ORDER BY weight DESC LIMIT 4",
                    (primary["passage_id"],),
                )
                tags = [r["slug"] for r in cur.fetchall()]
                if primary["first_question"] or primary["first_principle"]:
                    blocks.append({
                        "type": "reflection_value",
                        "principle": primary["first_principle"],
                        "question": primary["first_question"],
                        "hashtags": tags,
                        "value_url": "/value_eng/",
                        "study_url": primary["study_url"],
                    })

            # Include 1-2 secondary related passages if available
            if len(oia_cards) > 1:
                blocks.append({
                    "type": "related_passages",
                    "items": [
                        {
                            "passage_id": c["passage_id"],
                            "ref": c["ref"],
                            "title": c["title"],
                            "snippet": c["insight_headline"] or c["first_thesis"] or c["excerpt"][:120],
                            "study_url": c["study_url"],
                        }
                        for c in oia_cards[1:3]
                    ],
                })
    finally:
        conn.close()

    labels_zh = {
        "situation": "處境共鳴畫布",
        "history_geo": "時空與人物畫布",
        "group_brief": "小組／備課畫布",
        "theology": "神學思辨畫布",
        "watch": "影音查經畫布",
    }
    labels_en = {
        "situation": "Life-Situation Canvas",
        "history_geo": "People & Places Canvas",
        "group_brief": "Small-Group Prep Canvas",
        "theology": "Theological Synthesis Canvas",
        "watch": "Study Video Canvas",
    }
    ms = round((time.perf_counter() - t0) * 1000)
    summary = (
        f"Assembled {len(blocks)} verified study blocks for \"{qs}\" in {ms}ms (0% GPU, zero hallucination):"
        if is_en
        else f"已為你從已驗證資料庫拼裝 {len(blocks)} 塊積木（{ms}ms · 0% GPU · 零經文改寫）："
    )
    return {
        "query": qs,
        "intent": intent,
        "intent_label": (labels_en if is_en else labels_zh).get(intent, "AI Canvas"),
        "summary": summary,
        "latency_ms": ms,
        "blocks": blocks,
    }


@router.get("/api/passage/{pid}/context", include_in_schema=False)
def get_passage_context(
    pid: int,
    request: Request,
    lang: str = "",
):
    """Bidirectional deep-link context for Unified Passage Workspace Tab 3 (時空神學) & Tab 4 (本段影音)."""
    is_en = _is_en(request, lang)
    conn = pymysql.connect(**_get_db_cfg())
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT passage_id, book_no, chapter, v_start, v_end FROM passages WHERE passage_id=%s", (pid,))
            p = cur.fetchone()
            if not p:
                return {"passage_id": pid, "places": [], "people": [], "hashtags": [], "doctrines": [], "groups": [], "video": None}

            # Places & People mentioned in this passage (or chapter fallback)
            cur.execute(
                """
                SELECT n.node_id, n.kind, n.canonical_zh, n.canonical_en, n.brief_zh, n.brief_en, n.lat, n.lng, n.mention_count
                FROM (SELECT DISTINCT node_id FROM kg_mentions WHERE b=%s AND c=%s AND v BETWEEN %s AND %s) m
                JOIN kg_nodes n ON n.node_id = m.node_id
                ORDER BY n.mention_count DESC LIMIT 16
                """,
                (p["book_no"], p["chapter"], p["v_start"], p["v_end"]),
            )
            nodes = cur.fetchall()
            places = [
                {
                    "node_id": n["node_id"],
                    "name": n["canonical_en"] if is_en else (n["canonical_zh"] or n["canonical_en"]),
                    "brief": (n["brief_en"] if is_en else (n["brief_zh"] or n["brief_en"])) or "",
                    "lat": n["lat"],
                    "lng": n["lng"],
                    "url": f"/map/?node={n['node_id']}",
                }
                for n in nodes
                if n["kind"] == "place"
            ][:5]
            people = [
                {
                    "node_id": n["node_id"],
                    "name": n["canonical_en"] if is_en else (n["canonical_zh"] or n["canonical_en"]),
                    "brief": (n["brief_en"] if is_en else (n["brief_zh"] or n["brief_en"])) or "",
                    "url": f"/tree/?node={n['node_id']}",
                }
                for n in nodes
                if n["kind"] == "person"
            ][:6]

            # Hashtags
            cur.execute(
                """
                SELECT ph.slug, COALESCE(hl.label, ph.slug) AS label
                FROM oia_passage_hashtags ph
                LEFT JOIN oia_hashtag_labels hl ON hl.slug = ph.slug AND hl.lang = %s
                WHERE ph.passage_id=%s AND ph.active=1
                ORDER BY ph.weight DESC LIMIT 6
                """,
                ("en" if is_en else "zh-HK", pid),
            )
            hashtags = [{"slug": r["slug"], "label": r["label"], "url": f"/hashtags/?tags={r['slug']}"} for r in cur.fetchall()]

            # Doctrines / Theology
            cur.execute(
                """
                SELECT DISTINCT locus_id, claim_text
                FROM oia_doctrine_map
                WHERE passage_id=%s AND is_active=1 AND lang=%s
                LIMIT 4
                """,
                (pid, "en" if is_en else "zh-HK"),
            )
            doctrines = [
                {"locus": r["locus_id"], "claim": (r["claim_text"] or "")[:160], "url": f"/theology/?locus={r['locus_id']}"}
                for r in cur.fetchall()
            ]

            # Cross-passage Group OIA membership
            cur.execute(
                """
                SELECT g.group_id, g.slug, g.group_type, COALESCE(gl.title, g.slug) AS title
                FROM oia_group_members gm
                JOIN oia_groups g ON g.group_id = gm.group_id AND g.active=1
                LEFT JOIN oia_group_labels gl ON gl.group_id = g.group_id AND gl.lang = %s
                WHERE gm.passage_id=%s
                LIMIT 4
                """,
                ("en" if is_en else "zh-HK", pid),
            )
            groups = [
                {"group_id": r["group_id"], "slug": r["slug"], "title": r["title"], "url": f"/groups/?g={r['slug']}"}
                for r in cur.fetchall()
            ]

            # Video
            video = _load_video_block(cur, pid, is_en)

            return {
                "passage_id": pid,
                "places": places,
                "people": people,
                "hashtags": hashtags,
                "doctrines": doctrines,
                "groups": groups,
                "timeline_url": f"/timeline/?b={p['book_no']}&c={p['chapter']}",
                "value_url": "/value_eng/",
                "video": video,
            }
    finally:
        conn.close()
