"""Project 159 (BH2/BH3): Native N-Language OIA Situation Hashtags & Hybrid RRF Situation Search API.

Mounted in /var/www/bibleome.com/api/app.py on 127.0.0.1:8110.
- 100% language-agnostic slug primary keys + dynamic `lang` resolution (graceful fallback to `en`).
- 100% English OpenAPI specification; strict zero CJK when `lang=en`.
- Zero GPU: Channel A (canonical/active hashtag vectors) + Channel B (passage application+insight vectors)
  run strictly on pure-CPU `ollama-embed-cpu` (http://127.0.0.1:11436, `bge-m3:latest`, size_vram=0).
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
import urllib.request
from typing import Any

import numpy as np
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

_PACK_DIR = "./server01claw-bibleome/packs/bibleome"
if _PACK_DIR not in sys.path:
    sys.path.insert(0, _PACK_DIR)

from bibleomecore.hashtags import (
    get_category_label,
    get_hashtag_label,
    load_hashtag_vocab,
    normalize_hashtags_list,
    resolve_slug,
)

router = APIRouter(tags=["OIA Situation Hashtags"])

EMBED_URL = os.environ.get("BIBLEOME_CPU_EMBED_URL", "http://127.0.0.1:11436/api/embed")
EMBED_MODEL = os.environ.get("BIBLEOME_CPU_EMBED_MODEL", "bge-m3:latest")
EMBED_CACHE_NPZ = "/var/www/bibleome.com/api/tools/situation_embed_cache.npz"
_CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")

_VEC_LOCK = threading.Lock()
_VEC_STATE: dict[str, Any] = {
    "tag_slugs": [],
    "tag_mat": None,
    "tag_built_at": 0.0,
    "pid_list": [],
    "pid_mat": None,
    "pid_sig": "",
    "pid_built_at": 0.0,
}


def _db():
    import app as _bapp
    return _bapp.db()


def _clean_lang(lang: str | None) -> str:
    s = (lang or "en").strip()
    return s if s else "en"


def _is_en(lang: str) -> bool:
    return lang.lower().startswith("en")


def _resolve_label_map(cur, slugs: list[str], lang: str) -> dict[str, str]:
    """Fetch localized labels for a list of slugs with N-language fallback (exact -> prefix -> en -> Title Case)."""
    if not slugs:
        return {}
    uniq = list(dict.fromkeys(slugs))
    ph = ",".join(["%s"] * len(uniq))
    cur.execute(
        f"SELECT slug, lang, label FROM oia_hashtag_labels WHERE slug IN ({ph})",
        tuple(uniq),
    )
    by_slug: dict[str, dict[str, str]] = {}
    for slug, lg, lbl in cur.fetchall():
        if lbl:
            by_slug.setdefault(slug, {})[lg] = lbl

    pref = lang.split("-")[0].lower()
    out: dict[str, str] = {}
    for s in uniq:
        lmap = by_slug.get(s) or {}
        if lang in lmap:
            out[s] = lmap[lang]
            continue
        pref_hit = next((v for k, v in lmap.items() if k.split("-")[0].lower() == pref), None)
        if pref_hit:
            out[s] = pref_hit
            continue
        if "en" in lmap:
            out[s] = lmap["en"]
            continue
        out[s] = get_hashtag_label(s, lang=lang, fallback="en")
    if _is_en(lang):
        for s, v in list(out.items()):
            if _CJK_RE.search(v):
                out[s] = get_hashtag_label(s, lang="en", fallback="en")
    return out


def upsert_passage_hashtags_db(
    conn,
    passage_id: int,
    prompt_ver: int,
    lang: str,
    raw_hashtags: Any,
) -> int:
    """Upsert hashtags for a passage into the 4 normalized N-language MySQL tables (called by /ai/import)."""
    norm = normalize_hashtags_list(raw_hashtags, lang=lang, drop_blacklisted=True)
    if not norm:
        return 0
    with conn.cursor() as cur:
        cur.execute(
            "UPDATE oia_passage_hashtags SET active=0 WHERE passage_id=%s AND prompt_ver=%s",
            (int(passage_id), int(prompt_ver)),
        )
        touched_slugs: set[str] = set()
        for item in norm:
            slug = item["slug"]
            touched_slugs.add(slug)
            lyr = 2 if int(item.get("layer") or 1) == 2 else 1
            cat = item["category"]
            is_canon = 1 if item["is_canonical"] else 0
            src = item["source"]
            lbl = str(item.get("label") or "")[:120]
            why = str(item.get("why") or "")[:500]
            cur.execute(
                """
                INSERT INTO oia_hashtags (slug, layer, category, is_canonical)
                VALUES (%s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                  layer = IF(is_canonical=1, layer, VALUES(layer)),
                  category = IF(is_canonical=1, category, VALUES(category))
                """,
                (slug, lyr, cat, is_canon),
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
                INSERT INTO oia_passage_hashtags (passage_id, prompt_ver, slug, layer, source, weight, active)
                VALUES (%s, %s, %s, %s, %s, 1.0, 1)
                ON DUPLICATE KEY UPDATE
                  layer = VALUES(layer),
                  source = VALUES(source),
                  active = 1
                """,
                (int(passage_id), int(prompt_ver), slug, lyr, src),
            )
            cur.execute(
                """
                INSERT INTO oia_passage_hashtag_i18n (passage_id, prompt_ver, slug, lang, label, why)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON DUPLICATE KEY UPDATE
                  label = IF(VALUES(label) <> '', VALUES(label), label),
                  why = IF(VALUES(why) <> '', VALUES(why), why)
                """,
                (int(passage_id), int(prompt_ver), slug, lang, lbl, why),
            )
        if touched_slugs:
            ph = ",".join(["%s"] * len(touched_slugs))
            cur.execute(
                f"""
                UPDATE oia_hashtags h
                LEFT JOIN (
                    SELECT slug, COUNT(DISTINCT passage_id) AS cnt
                    FROM oia_passage_hashtags
                    WHERE active = 1 AND slug IN ({ph})
                    GROUP BY slug
                ) c ON h.slug = c.slug
                SET h.passage_count = COALESCE(c.cnt, 0)
                WHERE h.slug IN ({ph})
                """,
                tuple(touched_slugs) + tuple(touched_slugs),
            )
    return len(norm)


def fetch_passage_hashtags_db(
    conn,
    passage_id: int,
    lang: str = "zh-HK",
    prompt_ver: int | None = None,
) -> list[dict[str, Any]]:
    """Hydrate localized N-language hashtags for a passage (latest active prompt_ver if unspecified)."""
    lg = _clean_lang(lang)
    try:
        with conn.cursor() as cur:
            if prompt_ver is not None:
                cur.execute(
                    """
                    SELECT ph.slug, h.layer, h.category, h.is_canonical, ph.source, ph.prompt_ver
                    FROM oia_passage_hashtags ph
                    JOIN oia_hashtags h ON ph.slug = h.slug
                    WHERE ph.passage_id=%s AND ph.prompt_ver=%s AND ph.active=1
                    ORDER BY h.layer ASC, h.is_canonical DESC, ph.slug ASC
                    """,
                    (int(passage_id), int(prompt_ver)),
                )
                rows = cur.fetchall()
            else:
                rows = []
            if not rows:
                cur.execute(
                    """
                    SELECT ph.slug, h.layer, h.category, h.is_canonical, ph.source, ph.prompt_ver
                    FROM oia_passage_hashtags ph
                    JOIN oia_hashtags h ON ph.slug = h.slug
                    WHERE ph.passage_id=%s AND ph.active=1
                      AND ph.prompt_ver = (
                          SELECT MAX(prompt_ver) FROM oia_passage_hashtags
                          WHERE passage_id=%s AND active=1
                      )
                    ORDER BY h.layer ASC, h.is_canonical DESC, ph.slug ASC
                    """,
                    (int(passage_id), int(passage_id)),
                )
                rows = cur.fetchall()
            if not rows:
                return []
            slugs = [r[0] for r in rows]
            eff_ver = int(rows[0][5])
            lbl_map = _resolve_label_map(cur, slugs, lg)
            ph_s = ",".join(["%s"] * len(slugs))
            cur.execute(
                f"""
                SELECT slug, lang, label, why
                FROM oia_passage_hashtag_i18n
                WHERE passage_id=%s AND prompt_ver=%s AND slug IN ({ph_s})
                """,
                (int(passage_id), eff_ver, *slugs),
            )
            i18n_map: dict[str, dict[str, tuple[str, str]]] = {}
            for sl, il, lb, wy in cur.fetchall():
                i18n_map.setdefault(sl, {})[il] = (lb or "", wy or "")

            pref = lg.split("-")[0].lower()
            out: list[dict[str, Any]] = []
            for slug, lyr, cat, is_canon, src, _ in rows:
                im = i18n_map.get(slug) or {}
                rec = im.get(lg)
                if not rec:
                    rec = next((v for k, v in im.items() if k.split("-")[0].lower() == pref), None)
                if not rec:
                    rec = im.get("en") or ("", "")
                why = rec[1]
                label = lbl_map.get(slug) or rec[0] or get_hashtag_label(slug, lang=lg)
                if _is_en(lg):
                    if _CJK_RE.search(why):
                        why = (im.get("en") or ("", ""))[1]
                        if _CJK_RE.search(why):
                            why = ""
                    if _CJK_RE.search(label):
                        label = get_hashtag_label(slug, lang="en")
                out.append({
                    "slug": slug,
                    "layer": int(lyr or 1),
                    "label": label,
                    "category": cat,
                    "category_label": get_category_label(cat, lang=lg),
                    "is_canonical": bool(is_canon),
                    "source": src,
                    "why": why,
                })
            return out
    except Exception:
        return []


def _embed_texts_cpu(texts: list[str], timeout: int = 30) -> np.ndarray | None:
    """Call pure-CPU ollama-embed-cpu (127.0.0.1:11436) to get L2-normalized embeddings."""
    if not texts:
        return None
    try:
        payload = json.dumps({"model": EMBED_MODEL, "input": texts}).encode("utf-8")
        req = urllib.request.Request(
            EMBED_URL,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        embs = data.get("embeddings")
        if not embs:
            return None
        mat = np.asarray(embs, dtype=np.float32)
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms = np.where(norms > 1e-8, norms, 1.0)
        return mat / norms
    except Exception:
        return None


def _ensure_tag_vectors(conn) -> tuple[list[str], np.ndarray | None]:
    now = time.time()
    with _VEC_LOCK:
        if _VEC_STATE["tag_mat"] is not None and (now - _VEC_STATE["tag_built_at"]) < 1800:
            return _VEC_STATE["tag_slugs"], _VEC_STATE["tag_mat"]

    vb = load_hashtag_vocab()
    with conn.cursor() as cur:
        cur.execute(
            "SELECT slug, category, aliases_json FROM oia_hashtags WHERE is_canonical=1 OR passage_count > 0 ORDER BY slug"
        )
        rows = cur.fetchall()
        cur.execute("SELECT slug, lang, label FROM oia_hashtag_labels")
        lbls_by_slug: dict[str, list[str]] = {}
        for sl, _lg, lb in cur.fetchall():
            if lb:
                lbls_by_slug.setdefault(sl, []).append(lb)

    slugs: list[str] = []
    texts: list[str] = []
    for sl, cat, al_json in rows:
        slugs.append(sl)
        parts = [sl.replace("-", " ")]
        parts.extend(lbls_by_slug.get(sl) or [])
        vrec = (vb.get("tags_by_slug") or {}).get(sl)
        if vrec and vrec.get("when_to_use"):
            parts.append(str(vrec["when_to_use"]))
        try:
            als = json.loads(al_json) if isinstance(al_json, str) else (al_json or [])
        except Exception:
            als = []
        parts.extend(str(a).replace("-", " ") for a in als[:8])
        cat_en = get_category_label(cat, "en", vocab=vb)
        cat_zh = get_category_label(cat, "zh-HK", vocab=vb)
        parts.extend([cat_en, cat_zh])
        texts.append(" | ".join(dict.fromkeys(p for p in parts if p)))

    # Embed in small CPU chunks of 32
    chunks = []
    for i in range(0, len(texts), 32):
        m = _embed_texts_cpu(texts[i : i + 32], timeout=45)
        if m is None:
            return [], None
        chunks.append(m)
    mat = np.vstack(chunks) if chunks else None
    with _VEC_LOCK:
        _VEC_STATE["tag_slugs"] = slugs
        _VEC_STATE["tag_mat"] = mat
        _VEC_STATE["tag_built_at"] = time.time()
    return slugs, mat


def _ensure_passage_vectors(conn) -> tuple[list[int], np.ndarray | None]:
    now = time.time()
    with _VEC_LOCK:
        if _VEC_STATE["pid_mat"] is not None and (now - _VEC_STATE["pid_built_at"]) < 900:
            return _VEC_STATE["pid_list"], _VEC_STATE["pid_mat"]

    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT p.passage_id, p.prompt_ver, p.lang, p.content
            FROM passage_ai p
            JOIN (
                SELECT passage_id, MAX(prompt_ver) AS max_ver
                FROM passage_ai
                WHERE kind='interpret' AND retired=0
                GROUP BY passage_id
            ) m ON p.passage_id = m.passage_id AND p.prompt_ver = m.max_ver
            WHERE p.kind='interpret' AND p.retired=0
            ORDER BY p.passage_id, FIELD(p.lang, 'en', 'zh-HK')
            """
        )
        rows = cur.fetchall()

    # Keep one rich multilingual snippet per passage_id (combining en + zh-HK insight & applications when available)
    by_pid: dict[int, list[str]] = {}
    for pid, _ver, _lg, content in rows:
        if not content:
            continue
        try:
            obj = json.loads(content) if isinstance(content, str) else content
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        bits = []
        meta = obj.get("meta") or {}
        if meta.get("title"):
            bits.append(str(meta["title"]))
        ins = obj.get("insight") or {}
        if isinstance(ins, dict):
            if ins.get("headline"):
                bits.append(str(ins["headline"]))
            if ins.get("body"):
                bits.append(str(ins["body"])[:260])
        for app_it in (obj.get("applications") or [])[:4]:
            if isinstance(app_it, dict):
                if app_it.get("for_whom"):
                    bits.append(str(app_it["for_whom"]))
                if app_it.get("question"):
                    bits.append(str(app_it["question"]))
        if bits:
            by_pid.setdefault(int(pid), []).append(" ".join(bits))

    pids = sorted(by_pid.keys())
    sig = f"{len(pids)}:{pids[0] if pids else 0}:{pids[-1] if pids else 0}"
    if not pids:
        return [], None

    # Load persisted disk cache if signature matches
    if os.path.isfile(EMBED_CACHE_NPZ):
        try:
            npz = np.load(EMBED_CACHE_NPZ, allow_pickle=False)
            if str(npz["sig"]) == sig:
                c_pids = [int(x) for x in npz["pids"].tolist()]
                c_mat = np.asarray(npz["mat"], dtype=np.float32)
                with _VEC_LOCK:
                    _VEC_STATE["pid_list"] = c_pids
                    _VEC_STATE["pid_mat"] = c_mat
                    _VEC_STATE["pid_sig"] = sig
                    _VEC_STATE["pid_built_at"] = time.time()
                return c_pids, c_mat
        except Exception:
            pass

    # Incremental reuse from disk cache if partially present
    cached_map: dict[int, np.ndarray] = {}
    if os.path.isfile(EMBED_CACHE_NPZ):
        try:
            npz = np.load(EMBED_CACHE_NPZ, allow_pickle=False)
            for p_i, vec in zip(npz["pids"].tolist(), npz["mat"]):
                cached_map[int(p_i)] = np.asarray(vec, dtype=np.float32)
        except Exception:
            cached_map = {}

    missing_pids = [p for p in pids if p not in cached_map]
    if missing_pids:
        texts = [" | ".join(by_pid[p])[:900] for p in missing_pids]
        for i in range(0, len(texts), 24):
            m = _embed_texts_cpu(texts[i : i + 24], timeout=60)
            if m is None:
                break
            for j, vec in enumerate(m):
                cached_map[missing_pids[i + j]] = vec

    final_pids = [p for p in pids if p in cached_map]
    if not final_pids:
        return [], None
    mat = np.vstack([cached_map[p] for p in final_pids]).astype(np.float32)
    try:
        np.savez_compressed(EMBED_CACHE_NPZ, pids=np.asarray(final_pids, dtype=np.int32), mat=mat, sig=np.asarray(sig))
    except Exception:
        pass
    with _VEC_LOCK:
        _VEC_STATE["pid_list"] = final_pids
        _VEC_STATE["pid_mat"] = mat
        _VEC_STATE["pid_sig"] = sig
        _VEC_STATE["pid_built_at"] = time.time()
    return final_pids, mat


def _hydrate_passage_cards(
    conn,
    pids: list[int],
    lang: str,
    matched_slugs_by_pid: dict[int, list[str]] | None = None,
) -> list[dict[str, Any]]:
    if not pids:
        return []
    lg = _clean_lang(lang)
    is_en = _is_en(lg)
    ph = ",".join(["%s"] * len(pids))
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT p.passage_id, p.book_no, b.osis, b.name_en, b.name_zh,
                   p.chapter, p.v_start, p.v_end, p.title_en, p.title_zh
            FROM passages p
            JOIN books b ON p.book_no = b.book_no
            WHERE p.passage_id IN ({ph})
            """,
            tuple(pids),
        )
        pmeta = {}
        for row in cur.fetchall():
            pid, bno, osis, ben, bzh, ch, vs, ve, ten, tzh = row
            bname = ben if is_en else (bzh or ben)
            ref = f"{bname} {ch}:{vs}-{ve}" if vs != ve else f"{bname} {ch}:{vs}"
            title = (ten or "") if is_en else (tzh or ten or "")
            pmeta[int(pid)] = {
                "passage_id": int(pid),
                "book_no": int(bno),
                "osis": osis,
                "chapter": int(ch),
                "v_start": int(vs),
                "v_end": int(ve),
                "ref": ref,
                "title": title,
            }

        # Fetch best matching language OIA payload (fallback to en if target lang unavailable)
        cur.execute(
            f"""
            SELECT passage_id, lang, prompt_ver, content
            FROM passage_ai
            WHERE passage_id IN ({ph}) AND kind='interpret' AND retired=0
            ORDER BY prompt_ver DESC
            """,
            tuple(pids),
        )
        oia_by_pid: dict[int, tuple[str, int, dict[str, Any]]] = {}
        pref = lg.split("-")[0].lower()
        for pid, olg, over, content in cur.fetchall():
            pid = int(pid)
            try:
                obj = json.loads(content) if isinstance(content, str) else content
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue
            prev = oia_by_pid.get(pid)
            def _rank(l_code: str, v_no: int) -> tuple[int, int]:
                if l_code == lg:
                    return (3, v_no)
                if l_code.split("-")[0].lower() == pref:
                    return (2, v_no)
                if l_code.startswith("en"):
                    return (1, v_no)
                return (0, v_no)
            if prev is None or _rank(olg, int(over)) > _rank(prev[0], prev[1]):
                oia_by_pid[pid] = (olg, int(over), obj)

    cards: list[dict[str, Any]] = []
    for pid in pids:
        pm = pmeta.get(pid)
        if not pm:
            continue
        card = dict(pm)
        rec = oia_by_pid.get(pid)
        if rec:
            olg, over, obj = rec
            card["oia_lang"] = olg
            card["prompt_ver"] = over
            meta = obj.get("meta") or {}
            if meta.get("title") and not (is_en and _CJK_RE.search(str(meta["title"]))):
                card["title"] = str(meta["title"])
            ins = obj.get("insight")
            if isinstance(ins, dict) and (ins.get("headline") or ins.get("body")):
                hl = str(ins.get("headline") or "")
                bd = str(ins.get("body") or "")
                if not (is_en and (_CJK_RE.search(hl) or _CJK_RE.search(bd))):
                    card["insight"] = {"headline": hl, "body": bd}
                else:
                    card["insight"] = None
            else:
                card["insight"] = None
            apps = []
            for a in (obj.get("applications") or [])[:3]:
                if isinstance(a, dict) and a.get("question"):
                    fw = str(a.get("for_whom") or "")
                    q_txt = str(a.get("question") or "")
                    if is_en and (_CJK_RE.search(fw) or _CJK_RE.search(q_txt)):
                        continue
                    apps.append({"for_whom": fw, "question": q_txt})
            card["applications"] = apps
        else:
            card["insight"] = None
            card["applications"] = []

        hts = fetch_passage_hashtags_db(conn, pid, lang=lg)
        if matched_slugs_by_pid and pid in matched_slugs_by_pid:
            mset = set(matched_slugs_by_pid[pid])
            hts.sort(key=lambda x: (0 if x["slug"] in mset else 1, x["slug"]))
        card["hashtags"] = hts
        cards.append(card)
    return cards


@router.get(
    "/api/hashtags",
    summary="List N-language situation hashtags and passage counts",
    description=(
        "Returns all canonical and active open OIA situation hashtags grouped with localized labels "
        "for any requested `lang` (graceful fallback to English `en`), category metadata, and active passage counts."
    ),
)
def list_hashtags(
    lang: str = Query("en", description="Target language code (e.g. en, zh-HK, ja, ko). Falls back to en."),
    layer: int | None = Query(None, ge=1, le=2, description="Optional layer filter: 1 (Faith & Inner Tension) or 2 (Modern Life Situations)."),
    category: str | None = Query(None, description="Optional category slug filter."),
    include_open: bool = Query(True, description="Include non-canonical open tags with active passages."),
    min_count: int = Query(0, ge=0, description="Minimum distinct passage count filter."),
):
    lg = _clean_lang(lang)
    vb = load_hashtag_vocab()
    conn = _db()
    try:
        with conn.cursor() as cur:
            where = ["passage_count >= %s"]
            params: list[Any] = [int(min_count)]
            if layer is not None:
                where.append("layer = %s")
                params.append(int(layer))
            if category:
                where.append("category = %s")
                params.append(category.strip())
            if not include_open:
                where.append("is_canonical = 1")
            cur.execute(
                f"""
                SELECT slug, layer, category, is_canonical, passage_count
                FROM oia_hashtags
                WHERE {' AND '.join(where)}
                ORDER BY passage_count DESC, layer DESC, is_canonical DESC, slug ASC
                """,
                tuple(params),
            )
            rows = cur.fetchall()
            slugs = [r[0] for r in rows]
            lbl_map = _resolve_label_map(cur, slugs, lg)
            cur.execute("SELECT COUNT(DISTINCT passage_id) FROM oia_passage_hashtags WHERE active=1")
            total_passages = int(cur.fetchone()[0])
            cur.execute("SELECT COUNT(DISTINCT passage_id) FROM oia_passage_hashtags WHERE active=1 AND layer=2")
            l2_passages = int(cur.fetchone()[0])

        items = [
            {
                "slug": sl,
                "layer": int(lyr or 1),
                "label": lbl_map.get(sl) or get_hashtag_label(sl, lang=lg),
                "category": cat,
                "category_label": get_category_label(cat, lang=lg, vocab=vb),
                "is_canonical": bool(is_c),
                "passage_count": int(cnt),
            }
            for sl, lyr, cat, is_c, cnt in rows
        ]
        cats = []
        for cslug, cobj in (vb.get("categories") or {}).items():
            c_lyr = int((cobj or {}).get("layer") or 1)
            if layer is not None and c_lyr != int(layer):
                continue
            cats.append({
                "slug": cslug,
                "layer": c_lyr,
                "label": get_category_label(cslug, lang=lg, vocab=vb),
                "tag_count": sum(1 for it in items if it["category"] == cslug),
                "passage_hits": sum(it["passage_count"] for it in items if it["category"] == cslug),
            })
        return {
            "lang": lg,
            "total_tags": len(items),
            "layer1_tags": sum(1 for it in items if it["layer"] == 1),
            "layer2_tags": sum(1 for it in items if it["layer"] == 2),
            "tagged_passages": total_passages,
            "layer2_tagged_passages": l2_passages,
            "categories": cats,
            "items": items,
        }
    finally:
        conn.close()


@router.get(
    "/api/hashtags/search",
    summary="Search Bibleome OIA passages by one or more situation hashtags",
    description=(
        "Query passages using comma-separated language-agnostic `tags` (slugs or aliases), supporting "
        "`mode=and` (intersection) or `mode=or` (union), optional `source` filter (`all`, `application`, `insight`), "
        "and localized output for any `lang`."
    ),
)
def search_by_hashtags(
    tags: str = Query(..., description="Comma-separated hashtag slugs or aliases (e.g. work-calling,anxiety-worry)."),
    mode: str = Query("and", description="Multi-tag match mode: 'and' (intersection) or 'or' (union)."),
    source: str = Query("all", description="Filter by tag origin: 'all', 'application', or 'insight'."),
    lang: str = Query("en", description="Target language code (e.g. en, zh-HK)."),
    limit: int = Query(30, ge=1, le=100, description="Max passages to return."),
    offset: int = Query(0, ge=0, description="Pagination offset."),
):
    lg = _clean_lang(lang)
    raw_parts = [p.strip() for p in re.split(r"[,;\s]+", tags or "") if p.strip()]
    slugs = []
    for p in raw_parts:
        s, _ = resolve_slug(p)
        if s and s not in slugs:
            slugs.append(s)
    if not slugs:
        raise HTTPException(400, "At least one valid hashtag slug is required.")

    eff_mode = "or" if (mode or "").lower() == "or" else "and"
    eff_src = (source or "all").lower()
    if eff_src not in ("all", "application", "insight"):
        eff_src = "all"

    conn = _db()
    try:
        with conn.cursor() as cur:
            ph = ",".join(["%s"] * len(slugs))
            src_sql = ""
            params: list[Any] = list(slugs)
            if eff_src == "application":
                src_sql = " AND ph.source IN ('application', 'both')"
            elif eff_src == "insight":
                src_sql = " AND ph.source IN ('insight', 'both')"
            having_sql = "HAVING COUNT(DISTINCT ph.slug) >= %s" if eff_mode == "and" else ""
            if eff_mode == "and":
                params.append(len(slugs))

            cur.execute(
                f"""
                SELECT ph.passage_id, COUNT(DISTINCT ph.slug) AS match_cnt, MAX(ph.prompt_ver) AS max_ver
                FROM oia_passage_hashtags ph
                WHERE ph.active = 1 AND ph.slug IN ({ph}) {src_sql}
                GROUP BY ph.passage_id
                {having_sql}
                ORDER BY match_cnt DESC, max_ver DESC, ph.passage_id ASC
                """,
                tuple(params),
            )
            all_hits = cur.fetchall()
            total = len(all_hits)
            page_pids = [int(r[0]) for r in all_hits[offset : offset + limit]]
            lbl_map = _resolve_label_map(cur, slugs, lg)

        cards = _hydrate_passage_cards(
            conn,
            page_pids,
            lang=lg,
            matched_slugs_by_pid={pid: slugs for pid in page_pids},
        )
        # Also return matching Cross-Passage Group OIAs tagged with the same situation slug(s)
        group_items: list[dict[str, Any]] = []
        try:
            with conn.cursor() as cur:
                g_params: list[Any] = list(slugs)
                g_having = "HAVING COUNT(DISTINCT gh.slug) >= %s" if eff_mode == "and" else ""
                if eff_mode == "and":
                    g_params.append(len(slugs))
                cur.execute(
                    f"""
                    SELECT gh.group_id, g.group_type, g.slug, COUNT(DISTINCT gh.slug) AS mcnt
                    FROM oia_group_hashtags gh
                    JOIN oia_groups g ON g.group_id = gh.group_id
                    WHERE gh.active = 1 AND g.active = 1 AND gh.slug IN ({ph})
                    GROUP BY gh.group_id, g.group_type, g.slug
                    {g_having}
                    ORDER BY mcnt DESC, gh.group_id ASC
                    LIMIT 12
                    """,
                    tuple(g_params),
                )
                g_hits = cur.fetchall()
            if g_hits:
                from group_oia_routes import _resolve_group_label, _fetch_group_ai_row, fetch_group_hashtags_db
                with conn.cursor() as cur:
                    for gid, gtype, gslug, _ in g_hits:
                        gid = int(gid)
                        gt, gsub = _resolve_group_label(cur, gid, lg)
                        gai, _ = _fetch_group_ai_row(cur, gid, lg)
                        ghl = ""
                        gbd = ""
                        if gai and isinstance(gai.get("content"), dict):
                            gi = gai["content"].get("group_insight") or {}
                            ghl = str(gi.get("headline") or "")
                            gbd = str(gi.get("body") or "")[:200]
                        if _is_en(lg) and (_CJK_RE.search(gt) or _CJK_RE.search(ghl)):
                            continue
                        group_items.append({
                            "group_id": gid,
                            "slug": gslug,
                            "group_type": gtype,
                            "title": gt,
                            "subtitle": gsub,
                            "insight_headline": ghl,
                            "insight_preview": gbd,
                            "hashtags": fetch_group_hashtags_db(conn, gid, lang=lg),
                        })
        except Exception:
            group_items = []
        return {
            "lang": lg,
            "mode": eff_mode,
            "source": eff_src,
            "query_tags": [{"slug": s, "label": lbl_map.get(s) or get_hashtag_label(s, lang=lg)} for s in slugs],
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": cards,
            "group_items": group_items,
        }
    finally:
        conn.close()


class SituationSearchIn(BaseModel):
    situation: str = Field(..., min_length=2, max_length=1000, description="Natural-language life situation, struggle, or pastoral question in any language.")
    lang: str = Field("en", description="Response language code (e.g. en, zh-HK, ja, ko).")
    limit: int = Field(10, ge=1, le=30, description="Maximum number of passages to return.")
    source: str = Field("all", description="Optional filter: 'all', 'application', or 'insight'.")


@router.post(
    "/api/situations/search",
    summary="Hybrid RRF search for relevant Bible passages from a real-life situation",
    description=(
        "Accepts a natural-language situation in ANY language and fuses two pure-CPU retrieval channels "
        "via Reciprocal Rank Fusion (RRF): Channel A (multilingual bge-m3 match against canonical situation hashtags -> MySQL) "
        "and Channel B (multilingual bge-m3 semantic match against OIA applications + insight)."
    ),
)
def search_by_situation(inp: SituationSearchIn):
    t0 = time.time()
    lg = _clean_lang(inp.lang)
    query_text = inp.situation.strip()
    eff_src = (inp.source or "all").lower()
    if eff_src not in ("all", "application", "insight"):
        eff_src = "all"

    conn = _db()
    try:
        q_mat = _embed_texts_cpu([query_text], timeout=25)
        matched_tags: list[dict[str, Any]] = []
        rrf_scores: dict[int, float] = {}
        matched_slugs_by_pid: dict[int, list[str]] = {}
        mode_used = "hybrid_rrf_cpu"

        if q_mat is not None:
            q_vec = q_mat[0]
            # Channel A: Tag-vector recall -> MySQL passage lookup
            tag_slugs, tag_mat = _ensure_tag_vectors(conn)
            if tag_mat is not None and len(tag_slugs) > 0:
                t_sims = tag_mat @ q_vec
                top_idx = np.argsort(-t_sims)[:6]
                cand_slugs = [tag_slugs[int(i)] for i in top_idx if float(t_sims[int(i)]) >= 0.36]
                if not cand_slugs and len(top_idx) > 0:
                    cand_slugs = [tag_slugs[int(i)] for i in top_idx[:3]]
                with conn.cursor() as cur:
                    lbl_map = _resolve_label_map(cur, cand_slugs, lg)
                    for i in top_idx[:6]:
                        sl = tag_slugs[int(i)]
                        if sl in cand_slugs:
                            matched_tags.append({
                                "slug": sl,
                                "label": lbl_map.get(sl) or get_hashtag_label(sl, lang=lg),
                                "score": round(float(t_sims[int(i)]), 4),
                            })
                    if cand_slugs:
                        ph = ",".join(["%s"] * len(cand_slugs))
                        src_sql = ""
                        if eff_src == "application":
                            src_sql = " AND source IN ('application', 'both')"
                        elif eff_src == "insight":
                            src_sql = " AND source IN ('insight', 'both')"
                        cur.execute(
                            f"""
                            SELECT passage_id, slug
                            FROM oia_passage_hashtags
                            WHERE active = 1 AND slug IN ({ph}) {src_sql}
                            """,
                            tuple(cand_slugs),
                        )
                        tag_weight_map = {t["slug"]: t["score"] for t in matched_tags}
                        pid_tag_score: dict[int, float] = {}
                        for pid, sl in cur.fetchall():
                            pid = int(pid)
                            pid_tag_score[pid] = pid_tag_score.get(pid, 0.0) + tag_weight_map.get(sl, 0.5)
                            matched_slugs_by_pid.setdefault(pid, []).append(sl)
                        for rank, (pid, _sc) in enumerate(
                            sorted(pid_tag_score.items(), key=lambda kv: -kv[1])[:50], start=1
                        ):
                            rrf_scores[pid] = rrf_scores.get(pid, 0.0) + 1.0 / (60.0 + rank)

            # Channel B: Passage Application + Insight semantic recall (CPU bge-m3)
            pids_vec, pid_mat = _ensure_passage_vectors(conn)
            if pid_mat is not None and len(pids_vec) > 0:
                p_sims = pid_mat @ q_vec
                top_p = np.argsort(-p_sims)[:40]
                for rank, idx in enumerate(top_p, start=1):
                    pid = int(pids_vec[int(idx)])
                    rrf_scores[pid] = rrf_scores.get(pid, 0.0) + 1.0 / (60.0 + rank)
        else:
            mode_used = "sql_fallback"
            # Graceful lexical fallback if CPU embed server is unavailable
            tokens = [t for t in re.findall(r"[A-Za-z0-9\-]{3,}|[\u4e00-\u9fff]{2,}", query_text.lower())][:6]
            if tokens:
                with conn.cursor() as cur:
                    conds = " OR ".join(["LOWER(label) LIKE %s OR LOWER(slug) LIKE %s"] * len(tokens))
                    params = []
                    for tk in tokens:
                        like = f"%{tk}%"
                        params.extend([like, like])
                    cur.execute(
                        f"SELECT DISTINCT slug FROM oia_hashtag_labels WHERE {conds} LIMIT 8",
                        tuple(params),
                    )
                    cand_slugs = [r[0] for r in cur.fetchall()]
                    lbl_map = _resolve_label_map(cur, cand_slugs, lg)
                    for sl in cand_slugs:
                        matched_tags.append({"slug": sl, "label": lbl_map.get(sl, sl), "score": 0.5})
                    if cand_slugs:
                        ph = ",".join(["%s"] * len(cand_slugs))
                        cur.execute(
                            f"SELECT passage_id, slug FROM oia_passage_hashtags WHERE active=1 AND slug IN ({ph}) LIMIT 60",
                            tuple(cand_slugs),
                        )
                        for rank, (pid, sl) in enumerate(cur.fetchall(), start=1):
                            pid = int(pid)
                            rrf_scores[pid] = rrf_scores.get(pid, 0.0) + 1.0 / (60.0 + rank)
                            matched_slugs_by_pid.setdefault(pid, []).append(sl)

        ranked_pids = [pid for pid, _ in sorted(rrf_scores.items(), key=lambda kv: -kv[1])[: inp.limit]]
        cards = _hydrate_passage_cards(conn, ranked_pids, lang=lg, matched_slugs_by_pid=matched_slugs_by_pid)
        for card in cards:
            card["rrf_score"] = round(rrf_scores.get(card["passage_id"], 0.0), 5)

        return {
            "lang": lg,
            "mode": mode_used,
            "situation": query_text,
            "matched_hashtags": matched_tags,
            "total": len(cards),
            "elapsed_ms": int((time.time() - t0) * 1000),
            "items": cards,
        }
    finally:
        conn.close()
