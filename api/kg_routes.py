"""Project 154 (BKG4): Read-Only Bilingual Bible Entity Knowledge Graph API (CC BY 4.0).
Mounted in /var/www/bibleome.com/api/app.py on 127.0.0.1:8110.
Pure MySQL + lightweight in-memory BFS graph index (<10ms 4-hop queries, 0 GPU).
"""

from __future__ import annotations

import collections
import json
import time
from typing import Any

from fastapi import APIRouter, HTTPException, Query

router = APIRouter(tags=["Knowledge Graph (CC BY 4.0 Factual Entities)"])

REL_LABELS = {
    "FATHER_OF":       {"zh-HK": "父親 → 子女", "en": "father of", "rev_zh": "子女 ← 父親", "rev_en": "child of (father)"},
    "MOTHER_OF":       {"zh-HK": "母親 → 子女", "en": "mother of", "rev_zh": "子女 ← 母親", "rev_en": "child of (mother)"},
    "PARENT_OF":       {"zh-HK": "雙親 → 子女", "en": "parent of", "rev_zh": "子女 ← 雙親", "rev_en": "child of"},
    "SPOUSE_OF":       {"zh-HK": "配偶",       "en": "spouse of", "rev_zh": "配偶",       "rev_en": "spouse of"},
    "SIBLING_OF":      {"zh-HK": "兄弟姊妹",   "en": "sibling of","rev_zh": "兄弟姊妹",   "rev_en": "sibling of"},
    "ANCESTOR_OF":     {"zh-HK": "先祖 → 後裔", "en": "ancestor of","rev_zh": "後裔 ← 先祖", "rev_en": "descendant of"},
    "MEMBER_OF":       {"zh-HK": "所屬族群",   "en": "member of", "rev_zh": "包含成員",   "rev_en": "has member"},
    "FOUNDED":         {"zh-HK": "建立／始祖", "en": "founded",   "rev_zh": "由其建立",   "rev_en": "founded by"},
    "LIVED_IN":        {"zh-HK": "居於",       "en": "lived in",  "rev_zh": "居民",       "rev_en": "home of"},
    "PART_OF_PLACE":   {"zh-HK": "位於地區",   "en": "part of",   "rev_zh": "下轄地點",   "rev_en": "contains"},
    "NEAR_PLACE":      {"zh-HK": "鄰近",       "en": "near",      "rev_zh": "鄰近",       "rev_en": "near"},
    "AUTHORED":        {"zh-HK": "撰寫",       "en": "authored",  "rev_zh": "作者",       "rev_en": "authored by"},
    "INTERACTED_WITH": {"zh-HK": "經文互動",   "en": "interacted with (OIA)", "rev_zh": "經文互動", "rev_en": "interacted with (OIA)"},
    "LOCATED_IN":      {"zh-HK": "出現於地點", "en": "located in (OIA)",      "rev_zh": "出現人物", "rev_en": "location of (OIA)"},
    "SAME_AS":         {"zh-HK": "同一實體",   "en": "same as",   "rev_zh": "同一實體",   "rev_en": "same as"},
}

KIND_LABELS = {
    "person": {"zh-HK": "人物", "en": "Person"},
    "place":  {"zh-HK": "地點", "en": "Place"},
    "group":  {"zh-HK": "族群", "en": "Group"},
    "other":  {"zh-HK": "專有名詞", "en": "Other"},
    "book":   {"zh-HK": "書卷", "en": "Book"},
}

ATTRIBUTION = {
    "license": "CC-BY-4.0",
    "license_url": "https://creativecommons.org/licenses/by/4.0/",
    "sources": [
        "STEPBible.org TIPNR (Tyndale House, Cambridge) — CC BY 4.0",
        "OpenBible.info Bible Geocoding Data — CC BY 4.0",
    ],
}

# Lightweight cached graph & book-name lookup (refreshes every 120s)
_CACHE: dict[str, Any] = {"ts": 0.0, "books": {}, "nodes": {}, "adj": {}}


def _norm_lang(lang: str | None) -> str:
    return "en" if (lang or "").lower().startswith("en") else "zh-HK"


def _db():
    import app as _bapp
    return _bapp.db()


def _jload(val: Any) -> Any:
    if isinstance(val, (list, dict)):
        return val
    if not val:
        return []
    try:
        return json.loads(val)
    except Exception:
        return []


def _ensure_cache(force: bool = False):
    now = time.time()
    if not force and _CACHE["nodes"] and (now - _CACHE["ts"] < 120):
        return
    conn = _db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT book_no, name_zh, name_en, osis FROM books")
            books = {}
            for r in cur.fetchall():
                if isinstance(r, dict):
                    books[int(r["book_no"])] = (r["name_zh"], r["name_en"], r["osis"])
                else:
                    books[int(r[0])] = (r[1], r[2], r[3])

            cur.execute("""
                SELECT node_id, kind, sub_kind, canonical_en, canonical_zh, aliases_en, aliases_zh,
                       u_strong, brief_en, brief_zh, mention_count, ot_mentions, nt_mentions,
                       first_b, first_c, first_v, weight_score, lat, lng
                FROM kg_nodes WHERE status='active'
            """)
            nodes = {}
            for r in cur.fetchall():
                d = r if isinstance(r, dict) else {
                    "node_id": r[0], "kind": r[1], "sub_kind": r[2],
                    "canonical_en": r[3], "canonical_zh": r[4],
                    "aliases_en": r[5], "aliases_zh": r[6], "u_strong": r[7],
                    "brief_en": r[8], "brief_zh": r[9], "mention_count": r[10],
                    "ot_mentions": r[11], "nt_mentions": r[12],
                    "first_b": r[13], "first_c": r[14], "first_v": r[15],
                    "weight_score": r[16], "lat": r[17], "lng": r[18],
                }
                nodes[d["node_id"]] = {
                    "node_id": d["node_id"],
                    "kind": d["kind"],
                    "sub_kind": d["sub_kind"] or "",
                    "en": d["canonical_en"],
                    "zh": d["canonical_zh"] or d["canonical_en"],
                    "aliases_en": _jload(d["aliases_en"]),
                    "aliases_zh": _jload(d["aliases_zh"]),
                    "u_strong": d["u_strong"],
                    "brief_en": d["brief_en"],
                    "brief_zh": d["brief_zh"],
                    "mentions": int(d["mention_count"] or 0),
                    "ot": int(d["ot_mentions"] or 0),
                    "nt": int(d["nt_mentions"] or 0),
                    "first_b": d["first_b"],
                    "first_c": d["first_c"],
                    "first_v": d["first_v"],
                    "weight": float(d["weight_score"] or 0),
                    "lat": float(d["lat"]) if d["lat"] is not None else None,
                    "lng": float(d["lng"]) if d["lng"] is not None else None,
                }

            cur.execute("""
                SELECT from_id, to_id, rel_type, evidence_verses, source, confidence, weight_score
                FROM kg_edges WHERE status='active'
            """)
            adj = collections.defaultdict(list)
            for r in cur.fetchall():
                if isinstance(r, dict):
                    fid, tid, rt, ev_raw, src, conf, w = (
                        r["from_id"], r["to_id"], r["rel_type"], r["evidence_verses"],
                        r["source"], r["confidence"], r["weight_score"],
                    )
                else:
                    fid, tid, rt, ev_raw, src, conf, w = r
                ev = _jload(ev_raw)[:3]
                adj[fid].append((tid, rt, False, ev, src, float(conf or 1.0), float(w or 0)))
                adj[tid].append((fid, rt, True, ev, src, float(conf or 1.0), float(w or 0)))
            # Sort neighbors by higher weight first so BFS prefers major canonical paths
            for k in adj:
                adj[k].sort(key=lambda x: -x[6])

        _CACHE["books"] = books
        _CACHE["nodes"] = nodes
        _CACHE["adj"] = adj
        _CACHE["ts"] = now
    finally:
        conn.close()


def _fmt_ref(b: int | None, c: int | None, v: int | None, lg: str) -> dict[str, Any] | None:
    if not b or not c or not v:
        return None
    bk = _CACHE["books"].get(int(b))
    bname = (bk[1] if lg == "en" else bk[0]) if bk else f"Book {b}"
    return {
        "b": int(b), "c": int(c), "v": int(v),
        "ref": f"{bname} {int(c)}:{int(v)}",
        "study_hash": f"#/study/{int(b)}/{int(c)}?v={int(v)}",
    }


def _fmt_evidence(ev_list: list[dict], lg: str) -> list[dict]:
    out = []
    for it in (ev_list or [])[:4]:
        r = _fmt_ref(it.get("b"), it.get("c"), it.get("v"), lg)
        if r:
            out.append(r)
    return out


def _rel_label(rt: str, is_rev: bool, lg: str) -> str:
    meta = REL_LABELS.get(rt)
    if not meta:
        return rt
    if is_rev:
        return meta["rev_en"] if lg == "en" else meta["rev_zh"]
    return meta["en"] if lg == "en" else meta["zh-HK"]


def _resolve_node_arg(q: str) -> str | None:
    q = (q or "").strip()
    if not q:
        return None
    if q in _CACHE["nodes"]:
        return q
    ql = q.lower()
    # Tier 1: Exact match on canonical_zh/en first (prevents alias bleed like 大衛->猶大)
    best = None
    for nid, nd in _CACHE["nodes"].items():
        if nd["zh"].lower() == ql or nd["en"].lower() == ql:
            if not best or nd["weight"] > best[0]:
                best = (nd["weight"], nid)
    if best:
        return best[1]
    # Tier 2: Exact match on aliases_zh/en (e.g. 雅各/Jacob -> 以色列)
    for nid, nd in _CACHE["nodes"].items():
        al = [str(x).lower() for x in (nd.get("aliases_zh") or []) + (nd.get("aliases_en") or [])]
        if ql in al:
            if not best or nd["weight"] > best[0]:
                best = (nd["weight"], nid)
    if best:
        return best[1]
    # Prefix / substring match fallback
    for nid, nd in _CACHE["nodes"].items():
        if ql in nd["zh"].lower() or ql in nd["en"].lower():
            if not best or nd["weight"] > best[0]:
                best = (nd["weight"], nid)
    return best[1] if best else None


@router.get("/api/kg/stats")
def kg_stats(lang: str = Query("zh-HK")):
    lg = _norm_lang(lang)
    _ensure_cache()
    nodes = _CACHE["nodes"]
    by_kind = collections.Counter(nd["kind"] for nd in nodes.values())
    with_gps = sum(1 for nd in nodes.values() if nd["lat"] is not None and nd["lng"] is not None)
    cross_t = sum(1 for nd in nodes.values() if nd["ot"] > 0 and nd["nt"] > 0)
    conn = _db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT rel_type, COUNT(*) AS cnt FROM kg_edges WHERE status='active' GROUP BY rel_type ORDER BY cnt DESC")
            rel_rows = cur.fetchall()
            cur.execute("SELECT source, COUNT(*) AS cnt FROM kg_edges WHERE status='active' GROUP BY source")
            src_rows = cur.fetchall()
            cur.execute("SELECT COUNT(*) AS cnt FROM kg_mentions")
            m_row = cur.fetchone()
    finally:
        conn.close()
    by_rel = {(r["rel_type"] if isinstance(r, dict) else r[0]): int(r["cnt"] if isinstance(r, dict) else r[1]) for r in rel_rows}
    by_src = {(r["source"] if isinstance(r, dict) else r[0]): int(r["cnt"] if isinstance(r, dict) else r[1]) for r in src_rows}
    m_cnt = int(m_row["cnt"] if isinstance(m_row, dict) else m_row[0])
    return {
        "lang": lg,
        "total_nodes": len(nodes),
        "nodes_by_kind": dict(by_kind),
        "total_edges": sum(by_rel.values()),
        "edges_by_rel_type": by_rel,
        "edges_by_source": by_src,
        "total_mentions": m_cnt,
        "places_with_gps": with_gps,
        "cross_testament_entities": cross_t,
        "attribution": ATTRIBUTION,
    }


@router.get("/api/kg/search")
def kg_search(
    q: str = Query(..., min_length=1, max_length=80),
    kind: str | None = Query(None),
    lang: str = Query("zh-HK"),
    limit: int = Query(20, ge=1, le=50),
):
    lg = _norm_lang(lang)
    _ensure_cache()
    qs = q.strip()
    like_pat = f"%{qs}%"
    conn = _db()
    try:
        with conn.cursor() as cur:
            sql = """
                SELECT node_id, kind, sub_kind, canonical_en, canonical_zh,
                       aliases_en, aliases_zh, u_strong, brief_en, brief_zh,
                       mention_count, ot_mentions, nt_mentions, lat, lng,
                       first_b, first_c, first_v, weight_score
                FROM kg_nodes
                WHERE status='active'
                  AND (
                      canonical_zh LIKE %s OR canonical_en LIKE %s
                      OR u_strong = %s
                      OR CAST(aliases_zh AS CHAR) LIKE %s
                      OR CAST(aliases_en AS CHAR) LIKE %s
                  )
            """
            params: list[Any] = [like_pat, like_pat, qs.upper(), like_pat, like_pat]
            if kind in ("person", "place", "group", "other", "book"):
                sql += " AND kind=%s"
                params.append(kind)
            sql += """
                ORDER BY
                    CASE WHEN canonical_zh=%s OR LOWER(canonical_en)=LOWER(%s) THEN 0
                         WHEN canonical_zh LIKE %s OR LOWER(canonical_en) LIKE LOWER(%s) THEN 1
                         ELSE 2 END,
                    weight_score DESC
                LIMIT %s
            """
            params.extend([qs, qs, f"{qs}%", f"{qs}%", limit])
            cur.execute(sql, params)
            rows = cur.fetchall()
    finally:
        conn.close()

    items = []
    for r in rows:
        d = r if isinstance(r, dict) else {
            "node_id": r[0], "kind": r[1], "sub_kind": r[2], "canonical_en": r[3], "canonical_zh": r[4],
            "aliases_en": r[5], "aliases_zh": r[6], "u_strong": r[7], "brief_en": r[8], "brief_zh": r[9],
            "mention_count": r[10], "ot_mentions": r[11], "nt_mentions": r[12],
            "lat": r[13], "lng": r[14], "first_b": r[15], "first_c": r[16], "first_v": r[17], "weight_score": r[18],
        }
        items.append({
            "node_id": d["node_id"],
            "kind": d["kind"],
            "kind_label": KIND_LABELS.get(d["kind"], {}).get(lg, d["kind"]),
            "name": d["canonical_en"] if lg == "en" else (d["canonical_zh"] or d["canonical_en"]),
            "name_en": d["canonical_en"],
            "name_zh": d["canonical_zh"],
            "u_strong": d["u_strong"],
            "brief": d["brief_en"] if lg == "en" else (d["brief_zh"] or d["brief_en"]),
            "mention_count": int(d["mention_count"] or 0),
            "ot_mentions": int(d["ot_mentions"] or 0),
            "nt_mentions": int(d["nt_mentions"] or 0),
            "has_gps": d["lat"] is not None and d["lng"] is not None,
            "first_ref": _fmt_ref(d["first_b"], d["first_c"], d["first_v"], lg),
        })
    return {"lang": lg, "q": qs, "count": len(items), "items": items, "attribution": ATTRIBUTION}


@router.get("/api/kg/entity/{node_id:path}")
def kg_get_entity(node_id: str, lang: str = Query("zh-HK")):
    lg = _norm_lang(lang)
    _ensure_cache()
    conn = _db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM kg_nodes WHERE node_id=%s AND status='active'", (node_id,))
            row = cur.fetchone()
            if not row:
                raise HTTPException(404, f"Entity not found: {node_id}")
            if not isinstance(row, dict):
                cols = [d[0] for d in cur.description]
                row = dict(zip(cols, row))

            # Book mention distribution (top 10 books)
            cur.execute("""
                SELECT b, COUNT(*) AS cnt, MIN(c) AS first_c, MIN(v) AS first_v
                FROM kg_mentions WHERE node_id=%s
                GROUP BY b ORDER BY cnt DESC, b ASC LIMIT 12
            """, (node_id,))
            bk_rows = cur.fetchall()

            # Sample verses (up to 12 across OT & NT)
            cur.execute("""
                SELECT b, c, v, passage_id FROM kg_mentions
                WHERE node_id=%s ORDER BY b ASC, c ASC, v ASC LIMIT 12
            """, (node_id,))
            v_rows = cur.fetchall()
    finally:
        conn.close()

    # Relations from cached adjacency list
    rels = []
    for nbr_id, rt, is_rev, ev, src, conf, w in (_CACHE["adj"].get(node_id) or [])[:40]:
        nbr = _CACHE["nodes"].get(nbr_id)
        if not nbr:
            continue
        rels.append({
            "rel_type": rt,
            "direction": "in" if is_rev else "out",
            "rel_label": _rel_label(rt, is_rev, lg),
            "target": {
                "node_id": nbr_id,
                "kind": nbr["kind"],
                "name": nbr["en"] if lg == "en" else nbr["zh"],
                "mention_count": nbr["mentions"],
            },
            "evidence": _fmt_evidence(ev, lg),
            "source": src,
            "confidence": conf,
        })

    top_books = []
    for r in bk_rows:
        b = int(r["b"] if isinstance(r, dict) else r[0])
        cnt = int(r["cnt"] if isinstance(r, dict) else r[1])
        fc = int(r["first_c"] if isinstance(r, dict) else r[2])
        fv = int(r["first_v"] if isinstance(r, dict) else r[3])
        bk = _CACHE["books"].get(b)
        top_books.append({
            "b": b,
            "book": (bk[1] if lg == "en" else bk[0]) if bk else f"Book {b}",
            "testament": "OT" if b <= 39 else "NT",
            "mentions": cnt,
            "study_hash": f"#/study/{b}/{fc}?v={fv}",
        })

    sample_verses = []
    for r in v_rows:
        b, c, v = (
            (int(r["b"]), int(r["c"]), int(r["v"])) if isinstance(r, dict)
            else (int(r[0]), int(r[1]), int(r[2]))
        )
        fr = _fmt_ref(b, c, v, lg)
        if fr:
            sample_verses.append(fr)

    return {
        "lang": lg,
        "node_id": row["node_id"],
        "kind": row["kind"],
        "kind_label": KIND_LABELS.get(row["kind"], {}).get(lg, row["kind"]),
        "sub_kind": row["sub_kind"],
        "name": row["canonical_en"] if lg == "en" else (row["canonical_zh"] or row["canonical_en"]),
        "name_en": row["canonical_en"],
        "name_zh": row["canonical_zh"],
        "aliases": _jload(row["aliases_en"] if lg == "en" else row["aliases_zh"]),
        "u_strong": row["u_strong"],
        "strong_nos": _jload(row["strong_nos"]),
        "orig_forms": _jload(row["orig_forms"]),
        "brief": row["brief_en"] if lg == "en" else (row["brief_zh"] or row["brief_en"]),
        "short_en": row["short_en"] if lg == "en" else None,
        "geo": {
            "lat": float(row["lat"]) if row["lat"] is not None else None,
            "lng": float(row["lng"]) if row["lng"] is not None else None,
            "confidence": row["geo_confidence"],
            "area": row["geo_area"],
            "openbible_name": row["openbible_name"],
        } if (row["lat"] is not None or row["geo_area"] or row["kind"] == "place") else None,
        "stats": {
            "mention_count": int(row["mention_count"] or 0),
            "book_count": int(row["book_count"] or 0),
            "ot_mentions": int(row["ot_mentions"] or 0),
            "nt_mentions": int(row["nt_mentions"] or 0),
            "cross_testament": bool((row["ot_mentions"] or 0) > 0 and (row["nt_mentions"] or 0) > 0),
        },
        "first_ref": _fmt_ref(row["first_b"], row["first_c"], row["first_v"], lg),
        "relations": rels,
        "top_books": top_books,
        "sample_verses": sample_verses,
        "attribution": ATTRIBUTION,
    }


@router.get("/api/kg/passage/{pid}")
def kg_passage_entities(pid: int, lang: str = Query("zh-HK")):
    lg = _norm_lang(lang)
    _ensure_cache()
    conn = _db()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT m.node_id, COUNT(*) AS hits_in_passage, MIN(m.v) AS first_v
                FROM passages p
                JOIN kg_mentions m
                  ON m.b = p.book_no AND m.c = p.chapter AND m.v BETWEEN p.v_start AND p.v_end
                WHERE p.passage_id=%s
                GROUP BY m.node_id
            """, (pid,))
            rows = cur.fetchall()
    finally:
        conn.close()

    entities = []
    nid_set = set()
    for r in rows:
        nid = r["node_id"] if isinstance(r, dict) else r[0]
        hits = int(r["hits_in_passage"] if isinstance(r, dict) else r[1])
        fv = int(r["first_v"] if isinstance(r, dict) else r[2])
        nd = _CACHE["nodes"].get(nid)
        if not nd:
            continue
        nid_set.add(nid)
        entities.append({
            "node_id": nid,
            "kind": nd["kind"],
            "kind_label": KIND_LABELS.get(nd["kind"], {}).get(lg, nd["kind"]),
            "name": nd["en"] if lg == "en" else nd["zh"],
            "brief": nd["brief_en"] if lg == "en" else (nd["brief_zh"] or nd["brief_en"]),
            "hits_in_passage": hits,
            "first_v": fv,
            "mention_count": nd["mentions"],
            "cross_testament": nd["ot"] > 0 and nd["nt"] > 0,
            "has_gps": nd["lat"] is not None and nd["lng"] is not None,
            "weight": nd["weight"],
        })
    entities.sort(key=lambda x: (-x["hits_in_passage"], -x["weight"]))

    # Internal factual edges among entities appearing in this passage
    internal_edges = []
    seen_e = set()
    for nid in nid_set:
        for nbr_id, rt, is_rev, ev, src, conf, _ in (_CACHE["adj"].get(nid) or []):
            if is_rev or nbr_id not in nid_set:
                continue
            ek = (nid, rt, nbr_id)
            if ek in seen_e:
                continue
            seen_e.add(ek)
            fn = _CACHE["nodes"][nid]
            tn = _CACHE["nodes"][nbr_id]
            internal_edges.append({
                "from_id": nid,
                "from_name": fn["en"] if lg == "en" else fn["zh"],
                "rel_type": rt,
                "rel_label": _rel_label(rt, False, lg),
                "to_id": nbr_id,
                "to_name": tn["en"] if lg == "en" else tn["zh"],
                "evidence": _fmt_evidence(ev, lg),
                "source": src,
            })

    return {
        "lang": lg,
        "passage_id": pid,
        "entities": entities[:30],
        "internal_edges": internal_edges[:20],
        "attribution": ATTRIBUTION,
    }


@router.get("/api/kg/path")
def kg_find_path(
    from_q: str = Query(..., alias="from", min_length=1, max_length=140),
    to_q: str = Query(..., alias="to", min_length=1, max_length=140),
    max_hops: int = Query(4, ge=1, le=6),
    lang: str = Query("zh-HK"),
):
    t0 = time.time()
    lg = _norm_lang(lang)
    _ensure_cache()

    start_id = _resolve_node_arg(from_q)
    goal_id = _resolve_node_arg(to_q)
    if not start_id:
        raise HTTPException(404, f"Start entity not found: {from_q}")
    if not goal_id:
        raise HTTPException(404, f"Target entity not found: {to_q}")

    if start_id == goal_id:
        nd = _CACHE["nodes"][start_id]
        return {
            "lang": lg, "found": True, "hops": 0, "elapsed_ms": round((time.time() - t0) * 1000, 2),
            "from": {"node_id": start_id, "name": nd["en"] if lg == "en" else nd["zh"]},
            "to": {"node_id": goal_id, "name": nd["en"] if lg == "en" else nd["zh"]},
            "steps": [], "attribution": ATTRIBUTION,
        }

    # BFS shortest path (<= max_hops): prefer authoritative (tipnr/openbible) first, fallback to oia_inferred
    def _run_bfs(allow_oia: bool):
        q = collections.deque([(start_id, [])])
        visited = {start_id}
        while q:
            cur_n, steps = q.popleft()
            if len(steps) >= max_hops:
                continue
            for nbr_id, rt, is_rev, ev, src, conf, _ in (_CACHE["adj"].get(cur_n) or []):
                if not allow_oia and src == "oia_inferred":
                    continue
                if nbr_id in visited:
                    continue
                nxt_steps = steps + [(cur_n, nbr_id, rt, is_rev, ev, src)]
                if nbr_id == goal_id:
                    return nxt_steps
                visited.add(nbr_id)
                q.append((nbr_id, nxt_steps))
        return None

    found_path = _run_bfs(allow_oia=False) or _run_bfs(allow_oia=True)

    s_nd = _CACHE["nodes"][start_id]
    g_nd = _CACHE["nodes"][goal_id]
    steps_out = []
    if found_path:
        for fn_id, tn_id, rt, is_rev, ev, src in found_path:
            fn = _CACHE["nodes"][fn_id]
            tn = _CACHE["nodes"][tn_id]
            steps_out.append({
                "from": {"node_id": fn_id, "kind": fn["kind"], "name": fn["en"] if lg == "en" else fn["zh"]},
                "to": {"node_id": tn_id, "kind": tn["kind"], "name": tn["en"] if lg == "en" else tn["zh"]},
                "rel_type": rt,
                "direction": "in" if is_rev else "out",
                "rel_label": _rel_label(rt, is_rev, lg),
                "evidence": _fmt_evidence(ev, lg),
                "source": src,
            })

    return {
        "lang": lg,
        "found": found_path is not None,
        "hops": len(steps_out),
        "max_hops": max_hops,
        "elapsed_ms": round((time.time() - t0) * 1000, 2),
        "from": {"node_id": start_id, "kind": s_nd["kind"], "name": s_nd["en"] if lg == "en" else s_nd["zh"]},
        "to": {"node_id": goal_id, "kind": g_nd["kind"], "name": g_nd["en"] if lg == "en" else g_nd["zh"]},
        "steps": steps_out,
        "attribution": ATTRIBUTION,
    }


LIFETIME_BOOKS: dict[str, tuple[int, ...]] = {
    "tipnr:Abraham@Gen.11.26-1Pe": (1,),
    "tipnr:Isaac@Gen.17.19-Jas": (1,),
    "tipnr:Israel@Gen.25.26-Rev": (1,),
    "tipnr:Joseph@Gen.30.24-Rev": (1,),
    "tipnr:Moses@Exo.2.10-Rev": (2, 3, 4, 5),
    "tipnr:Aaron@Exo.4.14-Heb": (2, 3, 4, 5),
    "tipnr:Joshua@Exo.17.9-Heb": (2, 4, 5, 6),
    "tipnr:Ruth@Rut.1.4-Mat": (8,),
    "tipnr:Samuel@1Sa.1.20-Heb": (9,),
    "tipnr:Saul@1Sa.9.2-Act": (9, 10),
    "tipnr:David@Rut.4.17-Rev": (9, 10, 11, 13),
    "tipnr:Solomon@2Sa.5.14-Act": (10, 11, 13, 14),
    "tipnr:Elijah@1Ki.17.1-Jas": (11, 12),
    "tipnr:Elisha@1Ki.19.16-Luk": (11, 12),
    "tipnr:Daniel@Dan.1.6-Mat": (27,),
    "tipnr:Jesus@Isa.7.14-Rev": (40, 41, 42, 43),
    "tipnr:Peter@Mat.4.18-2Pe": (40, 41, 42, 43, 44),
    "tipnr:Paul@Act.7.58-2Pe": (44,),
}


@router.get("/api/kg/map")
def kg_map_places(
    lang: str = Query("zh-HK"),
    book: int | None = Query(None, ge=1, le=66),
    testament: str | None = Query(None),
    person: str | None = Query(None, max_length=140),
    person_scope: str = Query("lifetime"),
    q: str | None = Query(None, max_length=80),
):
    """Return GPS-verified biblical places for Leaflet interactive map,
    optionally filtered by book (1..66), testament (OT/NT), person trail, or search query.
    """
    t0 = time.time()
    lg = _norm_lang(lang)
    _ensure_cache()

    conn = _db()
    try:
        with conn.cursor() as cur:
            # 1. Resolve optional person trail (co-occurring verses with GPS places)
            person_info = None
            trail_map: dict[str, dict[str, Any]] = {}
            if person and person.strip():
                pid_node = _resolve_node_arg(person.strip())
                if not pid_node:
                    raise HTTPException(404, f"Person not found: {person}")
                pnd = _CACHE["nodes"][pid_node]
                person_info = {
                    "node_id": pid_node,
                    "name": pnd["en"] if lg == "en" else pnd["zh"],
                    "kind": pnd["kind"],
                    "brief": pnd["brief_en"] if lg == "en" else (pnd["brief_zh"] or pnd["brief_en"]),
                }
                p_scope = "all" if (person_scope or "").lower() == "all" else "lifetime"
                book_filter_sql = ""
                book_filter_params: list[Any] = []
                if p_scope == "lifetime":
                    lb = LIFETIME_BOOKS.get(pid_node)
                    if lb:
                        ph = ",".join(["%s"] * len(lb))
                        book_filter_sql = f" AND m1.b IN ({ph})"
                        book_filter_params = list(lb)
                    elif pnd["ot"] > 0:
                        # Any OT figure: exclude NT retrospective citations by default
                        book_filter_sql = " AND m1.b <= 39"
                person_info["scope"] = p_scope
                person_info["lifetime_books"] = list(LIFETIME_BOOKS.get(pid_node) or [])

                # Same-verse co-occurrence first (highest precision), then same-passage fallback
                cur.execute(f"""
                    SELECT m2.node_id, COUNT(DISTINCT CONCAT(m2.b,':',m2.c,':',m2.v)) AS co_cnt,
                           MIN(m2.b * 1000000 + m2.c * 1000 + m2.v) AS first_ord
                    FROM kg_mentions m1
                    JOIN kg_mentions m2
                      ON m1.b = m2.b AND m1.c = m2.c AND m1.v = m2.v
                    JOIN kg_nodes n2
                      ON n2.node_id = m2.node_id AND n2.kind='place' AND n2.status='active'
                     AND n2.lat IS NOT NULL AND n2.lng IS NOT NULL
                    WHERE m1.node_id = %s AND m2.node_id != %s {book_filter_sql}
                    GROUP BY m2.node_id
                    ORDER BY first_ord ASC
                """, [pid_node, pid_node] + book_filter_params)
                co_rows = cur.fetchall()
                if len(co_rows) < 3:
                    cur.execute(f"""
                        SELECT m2.node_id, COUNT(DISTINCT m2.passage_id) AS co_cnt,
                               MIN(m2.b * 1000000 + m2.c * 1000 + m2.v) AS first_ord
                        FROM kg_mentions m1
                        JOIN kg_mentions m2
                          ON m1.passage_id IS NOT NULL AND m1.passage_id = m2.passage_id
                        JOIN kg_nodes n2
                          ON n2.node_id = m2.node_id AND n2.kind='place' AND n2.status='active'
                         AND n2.lat IS NOT NULL AND n2.lng IS NOT NULL
                        WHERE m1.node_id = %s AND m2.node_id != %s {book_filter_sql}
                        GROUP BY m2.node_id
                        ORDER BY first_ord ASC
                    """, [pid_node, pid_node] + book_filter_params)
                    co_rows = cur.fetchall()
                for r in co_rows:
                    nid = r["node_id"] if isinstance(r, dict) else r[0]
                    cc = int(r["co_cnt"] if isinstance(r, dict) else r[1])
                    fo = int(r["first_ord"] if isinstance(r, dict) else r[2])
                    fb, rem = divmod(fo, 1000000)
                    fc, fv = divmod(rem, 1000)
                    trail_map[nid] = {"co_cnt": cc, "first_ord": fo, "b": fb, "c": fc, "v": fv}

            # 2. Fetch GPS places (either book-filtered or all active places)
            if book is not None:
                cur.execute("""
                    SELECT n.node_id, n.canonical_en, n.canonical_zh, n.sub_kind,
                           n.brief_en, n.brief_zh, n.geo_area, n.lat, n.lng, n.geo_confidence,
                           n.mention_count, n.ot_mentions, n.nt_mentions, n.u_strong, n.weight_score,
                           COUNT(*) AS scope_mentions,
                           MIN(m.c * 1000 + m.v) AS first_cv
                    FROM kg_mentions m
                    JOIN kg_nodes n ON n.node_id = m.node_id
                    WHERE m.b = %s AND n.kind='place' AND n.status='active'
                      AND n.lat IS NOT NULL AND n.lng IS NOT NULL
                    GROUP BY n.node_id
                    ORDER BY first_cv ASC
                """, (book,))
                rows = cur.fetchall()
            else:
                cur.execute("""
                    SELECT node_id, canonical_en, canonical_zh, sub_kind,
                           brief_en, brief_zh, geo_area, lat, lng, geo_confidence,
                           mention_count, ot_mentions, nt_mentions, u_strong, weight_score,
                           first_b, first_c, first_v
                    FROM kg_nodes
                    WHERE kind='place' AND status='active'
                      AND lat IS NOT NULL AND lng IS NOT NULL
                    ORDER BY weight_score DESC
                """)
                rows = cur.fetchall()

            # 3. Book place counts for dropdown
            cur.execute("""
                SELECT m.b, COUNT(DISTINCT m.node_id) AS pcnt
                FROM kg_mentions m
                JOIN kg_nodes n ON n.node_id = m.node_id
                WHERE n.kind='place' AND n.status='active' AND n.lat IS NOT NULL AND n.lng IS NOT NULL
                GROUP BY m.b ORDER BY m.b ASC
            """)
            bk_cnts = {
                int(r["b"] if isinstance(r, dict) else r[0]): int(r["pcnt"] if isinstance(r, dict) else r[1])
                for r in cur.fetchall()
            }
    finally:
        conn.close()

    ql = (q or "").strip().lower()
    t_norm = (testament or "").strip().upper()
    places = []
    for r in rows:
        if isinstance(r, dict):
            d = r
        elif book is not None:
            cols = [
                "node_id", "canonical_en", "canonical_zh", "sub_kind", "brief_en", "brief_zh",
                "geo_area", "lat", "lng", "geo_confidence", "mention_count", "ot_mentions",
                "nt_mentions", "u_strong", "weight_score", "scope_mentions", "first_cv",
            ]
            d = dict(zip(cols, r))
        else:
            cols = [
                "node_id", "canonical_en", "canonical_zh", "sub_kind", "brief_en", "brief_zh",
                "geo_area", "lat", "lng", "geo_confidence", "mention_count", "ot_mentions",
                "nt_mentions", "u_strong", "weight_score", "first_b", "first_c", "first_v",
            ]
            d = dict(zip(cols, r))

        nid = d["node_id"]
        if person_info and nid not in trail_map:
            continue
        if t_norm == "OT" and int(d["ot_mentions"] or 0) <= 0:
            continue
        if t_norm == "NT" and int(d["nt_mentions"] or 0) <= 0:
            continue
        name = d["canonical_en"] if lg == "en" else (d["canonical_zh"] or d["canonical_en"])
        if ql:
            hay = f"{d['canonical_en']} {d['canonical_zh'] or ''} {d['geo_area'] or ''}".lower()
            if ql not in hay:
                continue

        if person_info:
            tm = trail_map[nid]
            fref = _fmt_ref(tm["b"], tm["c"], tm["v"], lg)
            scope_m = tm["co_cnt"]
            order_key = tm["first_ord"]
        elif book is not None:
            fc, fv = divmod(int(d["first_cv"]), 1000)
            fref = _fmt_ref(book, fc, fv, lg)
            scope_m = int(d["scope_mentions"])
            order_key = int(d["first_cv"])
        else:
            fref = _fmt_ref(d["first_b"], d["first_c"], d["first_v"], lg)
            scope_m = int(d["mention_count"] or 0)
            order_key = 0

        places.append({
            "node_id": nid,
            "name": name,
            "name_en": d["canonical_en"],
            "sub_kind": d["sub_kind"] or "place",
            "brief": d["brief_en"] if lg == "en" else (d["brief_zh"] or d["brief_en"]),
            "geo_area": d["geo_area"],
            "lat": float(d["lat"]),
            "lng": float(d["lng"]),
            "geo_confidence": d["geo_confidence"],
            "mention_count": int(d["mention_count"] or 0),
            "scope_mentions": scope_m,
            "ot_mentions": int(d["ot_mentions"] or 0),
            "nt_mentions": int(d["nt_mentions"] or 0),
            "u_strong": d["u_strong"],
            "first_ref": fref,
            "order_key": order_key,
        })

    if person_info or book is not None:
        places.sort(key=lambda x: (x["order_key"], -x["mention_count"]))

    books_out = []
    for bno in range(1, 67):
        bk = _CACHE["books"].get(bno)
        if not bk:
            continue
        books_out.append({
            "b": bno,
            "name": bk[1] if lg == "en" else bk[0],
            "testament": "OT" if bno <= 39 else "NT",
            "places_count": bk_cnts.get(bno, 0),
        })

    return {
        "lang": lg,
        "count": len(places),
        "book": book,
        "testament": t_norm or None,
        "person": person_info,
        "elapsed_ms": round((time.time() - t0) * 1000, 2),
        "places": places,
        "books": books_out,
        "attribution": ATTRIBUTION,
    }


PARENT_RELS = ("FATHER_OF", "MOTHER_OF", "PARENT_OF", "ANCESTOR_OF")


def _gender_of(nd: dict[str, Any]) -> str:
    sk = (nd.get("sub_kind") or "").lower()
    if "female" in sk or "woman" in sk:
        return "female"
    if "male" in sk or "man" in sk:
        return "male"
    return "other"


def _find_directed_lineage(start_id: str, goal_id: str) -> list[str] | None:
    """BFS following only outgoing parent->child edges to trace direct lineage."""
    q = collections.deque([(start_id, [start_id])])
    seen = {start_id}
    while q:
        u, path = q.popleft()
        if u == goal_id:
            return path
        if len(path) > 90:
            continue
        for nbr, rt, is_rev, _, _, _, _ in (_CACHE["adj"].get(u) or []):
            if not is_rev and rt in PARENT_RELS and nbr not in seen:
                seen.add(nbr)
                q.append((nbr, path + [nbr]))
    return None


@router.get("/api/kg/tree")
def kg_family_tree(
    lang: str = Query("zh-HK"),
    mode: str = Query("ego"),
    root: str = Query("David", max_length=140),
    preset: str | None = Query(None),
    up: int = Query(2, ge=0, le=4),
    down: int = Query(2, ge=0, le=4),
    include_spouses: bool = Query(True),
    include_siblings: bool = Query(False),
):
    """Return a clean DAG subgraph (nodes + kinship/marriage edges) for D3 + Dagre
    interactive Biblical Family Tree. Supports:
      - mode=ego: focus on any person (up N ancestor gens + down M descendant gens + spouses)
      - mode=lineage: curated classic biblical lineages (messiah, patriarchs, davidic, levites)
    """
    t0 = time.time()
    lg = _norm_lang(lang)
    _ensure_cache()
    nodes_cache = _CACHE["nodes"]
    adj = _CACHE["adj"]

    selected: set[str] = set()
    spine_set: set[str] = set()
    focus_id: str | None = None
    title_zh = ""
    title_en = ""

    m_norm = (mode or "ego").strip().lower()
    if preset and m_norm == "ego":
        m_norm = "lineage"

    if m_norm == "lineage":
        pr = (preset or "messiah").strip().lower()
        if pr == "messiah":
            title_zh = "彌賽亞救贖世系：亞當 → 亞伯拉罕 → 大衛 → 耶穌（72 代完整貫通）"
            title_en = "Messianic Lineage: Adam → Abraham → David → Jesus (72 Generations)"
            adam = "tipnr:Adam@Gen.2.19-Jud"
            abr = "tipnr:Abraham@Gen.11.26-1Pe"
            dav = "tipnr:David@Rut.4.17-Rev"
            jes = "tipnr:Jesus@Isa.7.14-Rev"
            p1 = _find_directed_lineage(adam, abr) or []
            p2 = _find_directed_lineage(abr, dav) or []
            p3 = _find_directed_lineage(dav, jes) or []
            chain = p1 + p2[1:] + p3[1:]
            spine_set.update(chain)
            selected.update(chain)
            # Include key matriarchs/mothers along the lineage (mothers of spine nodes)
            for nid in list(chain):
                for nbr, rt, is_rev, _, _, _, _ in (adj.get(nid) or []):
                    if is_rev and rt == "MOTHER_OF" and nbr in nodes_cache:
                        selected.add(nbr)
            focus_id = jes
        elif pr == "patriarchs":
            title_zh = "列祖與以色列十二支派（他拉 → 亞伯拉罕 → 以撒／以實瑪利 → 雅各與十二子）"
            title_en = "Patriarchs & Twelve Tribes (Terah → Abraham → Isaac & Jacob → 12 Sons)"
            terah = "tipnr:Terah@Gen.11.24-Luk"
            focus_id = "tipnr:Israel@Gen.25.26-Rev"
            # Walk down 3 generations from Terah + all spouses
            q = collections.deque([(terah, 0)])
            selected.add(terah)
            spine_set.update([terah, "tipnr:Abraham@Gen.11.26-1Pe", "tipnr:Isaac@Gen.17.19-Jas", focus_id])
            while q:
                u, d = q.popleft()
                if d >= 3:
                    continue
                for nbr, rt, is_rev, _, _, _, _ in (adj.get(u) or []):
                    if not is_rev and rt in ("FATHER_OF", "MOTHER_OF", "PARENT_OF"):
                        if nbr not in selected and len(selected) < 95:
                            selected.add(nbr)
                            q.append((nbr, d + 1))
                    elif rt == "SPOUSE_OF" and d <= 2 and nbr not in selected and len(selected) < 105:
                        selected.add(nbr)
        elif pr == "davidic":
            title_zh = "大衛王室家譜（波阿斯・路得 → 耶西 → 大衛 → 所羅門與猶大列王）"
            title_en = "Davidic Royal House (Boaz & Ruth → Jesse → David → Solomon & Kings)"
            boaz = "tipnr:Boaz@Rut.2.1-Luk"
            dav = "tipnr:David@Rut.4.17-Rev"
            sol = "tipnr:Solomon@2Sa.5.14-Act"
            reh = "tipnr:Rehoboam@1Ki.11.43-Mat"
            focus_id = dav
            spine_set.update([boaz, "tipnr:Ruth@Rut.1.4-Mat", "tipnr:Obed@Rut.4.17-Luk", "tipnr:Jesse@Rut.4.17-Rom", dav, sol, reh])
            selected.update(spine_set)
            # Expand 1 gen around David + 4 gens down Solomon
            for nid in (dav, boaz):
                for nbr, rt, is_rev, _, _, _, _ in (adj.get(nid) or []):
                    if rt in ("FATHER_OF", "MOTHER_OF", "SPOUSE_OF") and not (is_rev and rt != "SPOUSE_OF"):
                        if len(selected) < 85:
                            selected.add(nbr)
            q = collections.deque([(sol, 0)])
            while q:
                u, d = q.popleft()
                if d >= 4:
                    continue
                for nbr, rt, is_rev, _, _, _, _ in (adj.get(u) or []):
                    if not is_rev and rt in ("FATHER_OF", "MOTHER_OF") and nbr not in selected and len(selected) < 95:
                        selected.add(nbr)
                        if d < 2:
                            spine_set.add(nbr)
                        q.append((nbr, d + 1))
        elif pr == "levites":
            title_zh = "利未祭司支派（利未 → 暗蘭・約基別 → 摩西・亞倫・米利暗 → 非尼哈）"
            title_en = "Levitical & Priestly Line (Levi → Amram → Moses, Aaron & Miriam → Phinehas)"
            levi = "tipnr:Levi@Gen.29.34-Rev"
            mos = "tipnr:Moses@Exo.2.10-Rev"
            aar = "tipnr:Aaron@Exo.4.14-Heb"
            phi = "tipnr:Phinehas@Exo.6.25-Psa"
            focus_id = aar
            spine_set.update([levi, mos, aar, phi])
            p_la = _find_directed_lineage(levi, phi) or [levi, aar, phi]
            spine_set.update(p_la)
            selected.update(p_la)
            # Walk down 4 gens from Levi (capped cleanly)
            q = collections.deque([(levi, 0)])
            while q:
                u, d = q.popleft()
                if d >= 4:
                    continue
                for nbr, rt, is_rev, _, _, _, _ in (adj.get(u) or []):
                    if not is_rev and rt in ("FATHER_OF", "MOTHER_OF") and nbr not in selected and len(selected) < 85:
                        selected.add(nbr)
                        q.append((nbr, d + 1))
                    elif rt == "SPOUSE_OF" and d <= 3 and nbr not in selected and len(selected) < 95:
                        selected.add(nbr)
        else:
            raise HTTPException(400, f"Unknown lineage preset: {preset}")
    else:
        # Ego mode around any person
        focus_id = _resolve_node_arg(root)
        if not focus_id or nodes_cache[focus_id]["kind"] != "person":
            # Try finding person specifically if name collided with a place/group
            ql = root.strip().lower()
            cand = None
            for nid, nd in nodes_cache.items():
                if nd["kind"] != "person":
                    continue
                names = [nd["zh"].lower(), nd["en"].lower()] + [str(x).lower() for x in (nd.get("aliases_zh") or []) + (nd.get("aliases_en") or [])]
                if ql in names or ql in nd["zh"].lower() or ql in nd["en"].lower():
                    if not cand or nd["weight"] > cand[0]:
                        cand = (nd["weight"], nid)
            if cand:
                focus_id = cand[1]
            else:
                raise HTTPException(404, f"Person not found: {root}")

        fnd = nodes_cache[focus_id]
        title_zh = f"{fnd['zh']} 的聖經家族樹（向上 {up} 代 · 向下 {down} 代）"
        title_en = f"Biblical Family Tree of {fnd['en']} ({up} gens up · {down} gens down)"
        selected.add(focus_id)
        spine_set.add(focus_id)

        # Walk UP (ancestors)
        q_up = collections.deque([(focus_id, 0)])
        seen_up = {focus_id}
        while q_up:
            u, d = q_up.popleft()
            if d >= up:
                continue
            for nbr, rt, is_rev, _, _, _, _ in (adj.get(u) or []):
                if is_rev and rt in PARENT_RELS and nbr not in seen_up and nodes_cache[nbr]["kind"] == "person":
                    seen_up.add(nbr)
                    selected.add(nbr)
                    spine_set.add(nbr)
                    if len(selected) < 110:
                        q_up.append((nbr, d + 1))

        # Walk DOWN (descendants)
        q_dn = collections.deque([(focus_id, 0)])
        seen_dn = {focus_id}
        while q_dn:
            u, d = q_dn.popleft()
            if d >= down:
                continue
            for nbr, rt, is_rev, _, _, _, _ in (adj.get(u) or []):
                if not is_rev and rt in PARENT_RELS and nbr not in seen_dn and nodes_cache[nbr]["kind"] == "person":
                    seen_dn.add(nbr)
                    selected.add(nbr)
                    if len(selected) < 110:
                        q_dn.append((nbr, d + 1))

        # Optional spouses of focus & immediate ancestors/descendants
        if include_spouses:
            for u in list(selected):
                if len(selected) >= 125:
                    break
                for nbr, rt, _, _, _, _, _ in (adj.get(u) or []):
                    if rt == "SPOUSE_OF" and nbr not in selected and nodes_cache[nbr]["kind"] == "person":
                        selected.add(nbr)
                        if len(selected) >= 125:
                            break

        # Optional siblings of focus person
        if include_siblings:
            for nbr, rt, _, _, _, _, _ in (adj.get(focus_id) or []):
                if rt == "SIBLING_OF" and nbr not in selected and nodes_cache[nbr]["kind"] == "person":
                    selected.add(nbr)
                    if len(selected) >= 135:
                        break

    # Collect induced kinship/marriage edges among selected nodes
    edges_out = []
    seen_e = set()
    for u in selected:
        for v, rt, is_rev, ev, src, conf, _ in (adj.get(u) or []):
            if is_rev or v not in selected:
                continue
            if rt not in ("FATHER_OF", "MOTHER_OF", "PARENT_OF", "ANCESTOR_OF", "SPOUSE_OF"):
                continue
            ek = (u, rt, v)
            if ek in seen_e:
                continue
            seen_e.add(ek)
            edges_out.append({
                "from": u,
                "to": v,
                "rel_type": rt,
                "rel_label": _rel_label(rt, False, lg),
                "evidence": _fmt_evidence(ev, lg),
                "confidence": conf,
            })

    nodes_out = []
    for nid in selected:
        nd = nodes_cache.get(nid)
        if not nd:
            continue
        nodes_out.append({
            "node_id": nid,
            "name": nd["en"] if lg == "en" else nd["zh"],
            "name_en": nd["en"],
            "gender": _gender_of(nd),
            "brief": nd["brief_en"] if lg == "en" else (nd["brief_zh"] or nd["brief_en"]),
            "u_strong": nd.get("u_strong"),
            "mention_count": nd["mentions"],
            "ot_mentions": nd["ot"],
            "nt_mentions": nd["nt"],
            "first_ref": _fmt_ref(nd.get("first_b"), nd.get("first_c"), nd.get("first_v"), lg),
            "is_focus": nid == focus_id,
            "is_spine": nid in spine_set,
        })

    return {
        "lang": lg,
        "mode": m_norm,
        "preset": preset,
        "title": title_en if lg == "en" else title_zh,
        "focus_id": focus_id,
        "node_count": len(nodes_out),
        "edge_count": len(edges_out),
        "elapsed_ms": round((time.time() - t0) * 1000, 2),
        "nodes": nodes_out,
        "edges": edges_out,
        "attribution": ATTRIBUTION,
    }
