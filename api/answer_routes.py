"""Project 170 (BA6): Bibleome Answer — Dual-Speed Evidence-First Q&A API.

Mounted in /var/www/bibleome.com/api/app.py on 127.0.0.1:8110.
- Public Read-Only endpoints (in openapi.json & verified by tools/check_readonly.py):
  - GET /api/answer/evidence       : Instant (<2s) 0% GPU 6-layer Evidence Dossier + bias disclosure
  - GET /api/answer/library        : List public verified wiki Q&A entries
  - GET /api/answer/library/{slug} : Fetch full cached dossier + verified closed-book answer
- Async Deep Q&A endpoints (include_in_schema=False, same policy as /api/brief & /api/job/{jid}):
  - POST /api/answer/ask           : Check exact/semantic cache -> else build dossier & enqueue Grok job
  - GET /api/answer/job/{jid}      : Poll async Grok synthesis status & verified answer
"""
from __future__ import annotations

import json
import time
from collections import defaultdict
from typing import Any

from fastapi import APIRouter, HTTPException, Path as FPath, Query, Request
from pydantic import BaseModel, Field

from bibleome_answer.config import make_slug, norm_lang, normalize_query
from bibleome_answer.dossier_builder import build_evidence_dossier
from bibleome_answer.router import check_cache

router = APIRouter(tags=["Bibleome Answer (Evidence-First Q&A)"])

# Per-IP daily cap for non-cached LLM ask jobs (protects Grok quota; cached hits are free!)
_DAILY_ASK_LOG: dict[str, list[float]] = defaultdict(list)
_DAILY_ASK_LIMIT = 40


def _db():
    import app as _bapp
    return _bapp.db()


def _rate_limit(request: Request, cost: int = 1):
    import app as _bapp
    if hasattr(_bapp, "rate_limit"):
        _bapp.rate_limit(request, cost=cost)


def _client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for", "")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _check_daily_ask_quota(request: Request):
    ip = _client_ip(request)
    now = time.time()
    day_ago = now - 86400.0
    hist = [t for t in _DAILY_ASK_LOG[ip] if t >= day_ago]
    _DAILY_ASK_LOG[ip] = hist
    if len(hist) >= _DAILY_ASK_LIMIT:
        raise HTTPException(
            status_code=429,
            detail="Daily uncached deep-synthesis quota reached for this IP. Cached answers and /api/answer/evidence remain free.",
        )
    hist.append(now)


def _strip_private(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if not k.startswith("_")}


@router.get(
    "/api/answer/evidence",
    summary="Build a locked 6-layer biblical Evidence Dossier (0% GPU, no LLM)",
    description=(
        "Deterministic, read-only, 0% GPU evidence assembly for any biblical question or topic. "
        "Computes whole-Bible (31,102 verses) unbiased genre statistics and PMI co-occurrence, "
        "LXX cross-testament lexical bridges, Silhouette-optimal unsupervised OIA clustering "
        "(with automatic low-sample degradation), canonical motifs, opposite/tension pairs, "
        "archaeological realia, verified modern peer-reviewed DOIs, and explicit sample-bias disclosure. "
        "Returns a locked short-coded Evidence Dossier v1.0 in ~1-2 seconds, plus any existing cached "
        "verified closed-book synthesis if available."
    ),
)
def api_answer_evidence(
    request: Request,
    q: str = Query(..., min_length=2, max_length=300, description="User question or biblical topic in Chinese or English."),
    lang: str = Query("zh-HK", description="Response language: 'zh-HK' (Hong Kong Traditional Chinese) or 'en' (English)."),
):
    _rate_limit(request, cost=1)
    l = norm_lang(lang)
    con = _db()
    try:
        cached = check_cache(con, q, l)
        if cached:
            return {
                "query": q,
                "lang": l,
                "cache_hit": True,
                "slug": cached["slug"],
                "dossier": cached["dossier"],
                "coverage_disclosure": cached["coverage_disclosure"],
                "cached_answer": {
                    "answer_id": cached["answer_id"],
                    "thesis_summary": cached["thesis_summary"],
                    "answer": cached["answer"],
                    "answer_markdown": cached["answer_markdown"],
                    "guard_report": cached["guard_report"],
                    "critic_score": cached["critic_score"],
                    "model_used": cached["model_used"],
                },
            }
        dossier = build_evidence_dossier(con, q, l, allow_llm_router=False)
        return {
            "query": q,
            "lang": l,
            "cache_hit": False,
            "slug": make_slug(q, l),
            "dossier": _strip_private(dossier),
            "coverage_disclosure": dossier.get("coverage_disclosure") or {},
            "cached_answer": None,
        }
    finally:
        con.close()


@router.get(
    "/api/answer/library",
    summary="List verified Bibleome Answer wiki topics",
    description=(
        "Read-only catalog of verified, zero-hallucination (QA_G1-QA_G5 passed) Bibleome Q&A monographs "
        "cached for instant retrieval. Supports filtering by query_type (concept, tension, situational, "
        "passage_history) and language (zh-HK or en)."
    ),
)
def api_answer_library(
    lang: str | None = Query(None, description="Optional language filter: 'zh-HK' or 'en'. Omit to return all."),
    q_type: str | None = Query(None, description="Optional query type: concept, tension, situational, passage_history."),
    search: str | None = Query(None, max_length=120, description="Optional substring filter on question or thesis."),
    limit: int = Query(40, ge=1, le=100, description="Maximum items to return."),
):
    con = _db()
    try:
        conds = ["a.guard_passed = 1", "a.is_public_wiki = 1"]
        params: list[Any] = []
        if lang:
            conds.append("a.lang = %s")
            params.append(norm_lang(lang))
        if q_type and q_type in ("concept", "tension", "situational", "passage_history"):
            conds.append("q.query_type = %s")
            params.append(q_type)
        if search and search.strip():
            s = f"%{search.strip()}%"
            conds.append("(q.raw_query LIKE %s OR a.thesis_summary LIKE %s)")
            params.extend([s, s])

        with con.cursor() as cur:
            cur.execute(
                f"""SELECT q.query_id, q.slug, q.raw_query, q.query_type, q.hit_count,
                           a.answer_id, a.lang, a.thesis_summary, a.critic_score, a.model_used,
                           d.oia_corpus_count, a.created_at
                    FROM qa_answers a
                    JOIN qa_queries q ON q.query_id = a.query_id
                    JOIN qa_dossiers d ON d.dossier_id = a.dossier_id
                    WHERE {' AND '.join(conds)}
                    AND a.answer_id = (
                        SELECT MAX(a2.answer_id) FROM qa_answers a2
                        WHERE a2.query_id = a.query_id AND a2.lang = a.lang AND a2.guard_passed = 1
                    )
                    ORDER BY COALESCE(a.critic_score, 4) DESC, q.hit_count DESC, a.answer_id DESC
                    LIMIT %s""",
                params + [limit],
            )
            items = []
            for r in cur.fetchall():
                items.append({
                    "query_id": int(r[0]),
                    "slug": r[1],
                    "query": r[2],
                    "query_type": r[3],
                    "hit_count": int(r[4] or 1),
                    "answer_id": int(r[5]),
                    "lang": r[6],
                    "thesis_summary": r[7] or "",
                    "critic_score": int(r[8]) if r[8] is not None else None,
                    "model_used": r[9] or "",
                    "oia_corpus_count": int(r[10] or 0),
                    "created_at": str(r[11]),
                })
        return {"total": len(items), "items": items}
    finally:
        con.close()


@router.get(
    "/api/answer/library/{slug}",
    summary="Retrieve a specific cached Bibleome Answer monograph by slug",
    description="Read-only lookup returning the full Evidence Dossier, closed-book synthesis, guard audit, and bias disclosure for a cached Q&A slug.",
)
def api_answer_by_slug(
    slug: str = FPath(..., min_length=3, max_length=140, description="Question slug from /api/answer/library."),
):
    con = _db()
    try:
        with con.cursor() as cur:
            cur.execute(
                """SELECT q.query_id, q.slug, q.raw_query, q.query_type, q.hit_count,
                          a.answer_id, a.dossier_id, a.lang, a.thesis_summary, a.answer_json,
                          a.answer_markdown, a.guard_report_json, a.critic_score, a.model_used,
                          d.dossier_json, d.coverage_json, d.oia_corpus_count, a.created_at
                   FROM qa_queries q
                   JOIN qa_answers a ON a.query_id = q.query_id AND a.guard_passed = 1
                   JOIN qa_dossiers d ON d.dossier_id = a.dossier_id
                   WHERE q.slug = %s
                   ORDER BY a.answer_id DESC LIMIT 1""",
                (slug,),
            )
            r = cur.fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="Cached answer slug not found")
        return {
            "query_id": int(r[0]),
            "slug": r[1],
            "query": r[2],
            "query_type": r[3],
            "hit_count": int(r[4] or 1),
            "answer_id": int(r[5]),
            "dossier_id": int(r[6]),
            "lang": r[7],
            "thesis_summary": r[8] or "",
            "answer": json.loads(r[9]) if r[9] else {},
            "answer_markdown": r[10] or "",
            "guard_report": json.loads(r[11]) if r[11] else {},
            "critic_score": int(r[12]) if r[12] is not None else None,
            "model_used": r[13] or "",
            "dossier": json.loads(r[14]) if r[14] else {},
            "coverage_disclosure": json.loads(r[15]) if r[15] else {},
            "oia_corpus_count": int(r[16] or 0),
            "created_at": str(r[17]),
        }
    finally:
        con.close()


class AskIn(BaseModel):
    q: str = Field(..., min_length=2, max_length=300)
    lang: str = Field("zh-HK")
    force: bool = Field(False)


@router.post("/api/answer/ask", include_in_schema=False)
def api_answer_ask(inp: AskIn, request: Request):
    """Dual-speed Q&A entry: returns cached answer in <200ms, or returns <2s Evidence Dossier + async Grok job_id."""
    _rate_limit(request, cost=2)
    q_raw = inp.q.strip()
    l = norm_lang(inp.lang)
    con = _db()
    try:
        # 1. Exact cache hit first (0 LLM, <50ms)
        if not inp.force:
            cached = check_cache(con, q_raw, l)
            if cached:
                with con.cursor() as cur:
                    cur.execute("UPDATE qa_queries SET hit_count = hit_count + 1 WHERE query_id = %s", (cached["query_id"],))
                return {
                    "status": "done",
                    "cache_hit": True,
                    "cache_kind": cached["cache_kind"],
                    "slug": cached["slug"],
                    "query": cached["raw_query"],
                    "lang": l,
                    "dossier": cached["dossier"],
                    "coverage_disclosure": cached["coverage_disclosure"],
                    "result": {
                        "answer_id": cached["answer_id"],
                        "thesis_summary": cached["thesis_summary"],
                        "answer": cached["answer"],
                        "answer_markdown": cached["answer_markdown"],
                        "guard_passed": True,
                        "guard_report": cached["guard_report"],
                        "critic_score": cached["critic_score"],
                        "model_used": cached["model_used"],
                    },
                }

        # 2. Build fresh locked Evidence Dossier on PrimaryHost (<1.5s, 0% GPU)
        dossier = build_evidence_dossier(con, q_raw, l, allow_llm_router=False)
        q_vec = dossier.get("_query_vec")

        # 3. Semantic cache check using the freshly embedded query vector (0 LLM if >=0.94 similar!)
        if not inp.force and q_vec:
            import numpy as np
            sem_cached = check_cache(con, q_raw, l, semantic_threshold=0.94, query_vec=np.array(q_vec, dtype=np.float32))
            if sem_cached:
                with con.cursor() as cur:
                    cur.execute("UPDATE qa_queries SET hit_count = hit_count + 1 WHERE query_id = %s", (sem_cached["query_id"],))
                return {
                    "status": "done",
                    "cache_hit": True,
                    "cache_kind": "semantic",
                    "cache_similarity": sem_cached["cache_similarity"],
                    "slug": sem_cached["slug"],
                    "query": sem_cached["raw_query"],
                    "lang": l,
                    "dossier": sem_cached["dossier"],
                    "coverage_disclosure": sem_cached["coverage_disclosure"],
                    "result": {
                        "answer_id": sem_cached["answer_id"],
                        "thesis_summary": sem_cached["thesis_summary"],
                        "answer": sem_cached["answer"],
                        "answer_markdown": sem_cached["answer_markdown"],
                        "guard_passed": True,
                        "guard_report": sem_cached["guard_report"],
                        "critic_score": sem_cached["critic_score"],
                        "model_used": sem_cached["model_used"],
                    },
                }

        # 4. Cache miss -> enforce daily per-IP quota, save dossier & enqueue async Grok job in llm_jobs
        _check_daily_ask_quota(request)

        norm_q = normalize_query(q_raw)
        slug = make_slug(q_raw, l)
        d_clean = _strip_private(dossier)
        with con.cursor() as cur:
            cur.execute(
                """INSERT INTO qa_queries (slug, raw_query, normalized_query, lang, query_type, query_plan_json, embedding_json, hit_count)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, 1)
                   ON DUPLICATE KEY UPDATE
                     query_type = VALUES(query_type),
                     query_plan_json = VALUES(query_plan_json),
                     embedding_json = COALESCE(VALUES(embedding_json), embedding_json),
                     hit_count = hit_count + 1""",
                (
                    slug, q_raw[:500], norm_q[:500], l, dossier["query_type"],
                    json.dumps(dossier.get("plan") or {}, ensure_ascii=False),
                    json.dumps(q_vec) if q_vec else None,
                ),
            )
            cur.execute("SELECT query_id, slug FROM qa_queries WHERE normalized_query=%s AND lang=%s", (norm_q[:500], l))
            row_q = cur.fetchone()
            query_id, actual_slug = int(row_q[0]), row_q[1]

            cur.execute(
                """INSERT INTO qa_dossiers (query_id, dossier_version, dossier_sha256, oia_corpus_count, dossier_json, coverage_json, elapsed_ms)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (
                    query_id,
                    dossier.get("dossier_version", "1.0"),
                    dossier["dossier_sha256"],
                    int((dossier.get("coverage_disclosure") or {}).get("oia_corpus_count") or 0),
                    json.dumps(d_clean, ensure_ascii=False),
                    json.dumps(dossier.get("coverage_disclosure") or {}, ensure_ascii=False),
                    int(dossier.get("elapsed_ms") or 0),
                ),
            )
            dossier_id = int(cur.lastrowid)

            payload = {
                "query_id": query_id,
                "dossier_id": dossier_id,
                "slug": actual_slug,
                "lang": l,
                "raw_query": q_raw,
            }
            cur.execute(
                """INSERT INTO llm_jobs (kind, user_key, payload, status)
                   VALUES ('answer', %s, %s, 'queued')""",
                (_client_ip(request)[:64], json.dumps(payload, ensure_ascii=False)),
            )
            job_id = int(cur.lastrowid)

        return {
            "status": "queued",
            "cache_hit": False,
            "job_id": job_id,
            "slug": actual_slug,
            "query": q_raw,
            "lang": l,
            "dossier": d_clean,
            "coverage_disclosure": dossier.get("coverage_disclosure") or {},
            "result": None,
        }
    finally:
        con.close()


@router.get("/api/answer/job/{jid}", include_in_schema=False)
def api_answer_job(jid: int = FPath(..., ge=1)):
    """Poll status of an async Bibleome Answer Grok synthesis job."""
    con = _db()
    try:
        with con.cursor() as cur:
            cur.execute(
                "SELECT status, result, error, created_at, finished_at FROM llm_jobs WHERE job_id=%s AND kind='answer'",
                (jid,),
            )
            r = cur.fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="Answer job not found")
        return {
            "job_id": jid,
            "status": r[0],
            "result": json.loads(r[1]) if r[1] else None,
            "error": r[2],
            "created_at": str(r[3]),
            "finished_at": str(r[4]) if r[4] else None,
        }
    finally:
        con.close()


# ── OIA Insight Hybrid Search (Keyword + Pure-CPU bge-m3 Semantic) ──
_OIA_INSIGHT_CACHE: dict[str, dict[str, Any]] = {}
_OIA_QUERY_EMB_CACHE: dict[str, Any] = {}
_OIA_CACHE_TTL = 300.0


def _ensure_oia_insight_index(lang: str) -> dict[int, dict[str, Any]]:
    now = time.time()
    slot = _OIA_INSIGHT_CACHE.get(lang)
    if slot and (now - slot["ts"] < _OIA_CACHE_TTL) and slot["by_pid"]:
        return slot["by_pid"]

    con = _db()
    by_pid: dict[int, dict[str, Any]] = {}
    try:
        with con.cursor() as cur:
            cur.execute(
                """SELECT pa.passage_id, pa.content,
                          p.book_no, p.chapter, p.v_start, p.v_end,
                          b.name_zh, b.name_en
                   FROM passage_ai pa
                   JOIN passages p ON p.passage_id = pa.passage_id
                   JOIN books b ON b.book_no = p.book_no
                   WHERE pa.retired = 0 AND pa.kind = 'interpret' AND pa.lang = %s""",
                (lang,),
            )
            for pid, raw_c, bno, ch, vs, ve, bzh, ben in cur.fetchall():
                try:
                    c = json.loads(raw_c) if isinstance(raw_c, str) else (raw_c or {})
                except Exception:
                    continue
                ins = c.get("insight") if isinstance(c.get("insight"), dict) else {}
                ih = (ins.get("headline") or "").strip()
                ib = (ins.get("body") or "").strip()
                pr = (c.get("principle") or "").strip()
                if not ih and not ib:
                    continue
                bname = ben if lang == "en" else (bzh or ben)
                ref = f"{bname} {ch}:{vs}" + (f"-{ve}" if ve and ve != vs else "")
                by_pid[int(pid)] = {
                    "passage_id": int(pid),
                    "book_no": int(bno),
                    "chapter": int(ch),
                    "v_start": int(vs or 1),
                    "v_end": int(ve or vs or 1),
                    "ref": ref,
                    "study_hash": f"#/study/{int(bno)}/{int(ch)}?v={int(vs or 1)}",
                    "insight_headline": ih,
                    "insight_body": ib,
                    "principle": pr,
                    "_blob_h": ih.lower(),
                    "_blob_b": (ib + " " + pr).lower(),
                }
    finally:
        con.close()

    _OIA_INSIGHT_CACHE[lang] = {"ts": now, "by_pid": by_pid}
    return by_pid


@router.get(
    "/api/search/oia-insights",
    summary="Search Scripture Passages by OIA Insight (Keyword + Semantic)",
    description=(
        "Hybrid read-only search across verified OIA passage insights (`insight.headline`, "
        "`insight.body`, and `principle`) combining exact keyword scoring with pure-CPU "
        "`bge-m3` semantic similarity over `oia_embs.npz` (0% GPU)."
    ),
)
def api_search_oia_insights(
    request: Request,
    q: str = Query(..., min_length=1, max_length=200, description="Keyword, theme, or life-situation query"),
    lang: str = Query("zh-HK", description="Language: zh-HK or en"),
    limit: int = Query(12, ge=1, le=30, description="Max number of OIA insight matches to return"),
    semantic: int = Query(1, ge=0, le=1, description="Enable pure-CPU bge-m3 semantic matching (1=yes, 0=keyword only)"),
):
    _rate_limit(request, cost=1)
    q_raw = (q or "").strip()
    if not q_raw:
        return {"q": "", "lang": norm_lang(lang), "total_indexed": 0, "count": 0, "items": []}

    l = norm_lang(lang)
    by_pid = _ensure_oia_insight_index(l)
    ql = q_raw.lower()
    import re
    toks = [t for t in re.split(r"[\s，,、。？?！!：:；;]+", ql) if len(t) >= 2]

    # 1. Keyword score (0ms)
    kw_scores: dict[int, float] = {}
    for pid, it in by_pid.items():
        sc = 0.0
        if ql in it["_blob_h"]:
            sc += 3.0
        if ql in it["_blob_b"]:
            sc += 1.6
        if sc == 0.0 and len(toks) >= 2:
            h_hits = sum(1 for t in toks if t in it["_blob_h"])
            b_hits = sum(1 for t in toks if t in it["_blob_b"])
            if h_hits + b_hits >= 2:
                sc += h_hits * 1.1 + b_hits * 0.6
        if sc > 0:
            kw_scores[pid] = sc

    # 2. Pure-CPU bge-m3 semantic score over OIA meaning embeddings (0% GPU)
    sem_scores: dict[int, float] = {}
    if semantic == 1 and len(q_raw) >= 2:
        try:
            import numpy as np
            from bibleome_answer.config import embed_texts, load_oia_embeddings

            pids, vecs = load_oia_embeddings()
            if pids.size > 0 and vecs.shape[0] == pids.size:
                qvec = _OIA_QUERY_EMB_CACHE.get(q_raw)
                if qvec is None:
                    embs = embed_texts([q_raw], timeout=4.0)
                    if embs:
                        v = np.asarray(embs[0], dtype=np.float32)
                        nrm = float(np.linalg.norm(v))
                        if nrm > 0:
                            qvec = v / nrm
                            _OIA_QUERY_EMB_CACHE[q_raw] = qvec
                            if len(_OIA_QUERY_EMB_CACHE) > 256:
                                _OIA_QUERY_EMB_CACHE.pop(next(iter(_OIA_QUERY_EMB_CACHE)))
                if qvec is not None:
                    sims = vecs @ qvec
                    top_k = min(40, int(sims.shape[0]))
                    top_idx = np.argpartition(-sims, top_k - 1)[:top_k]
                    for idx in top_idx:
                        cos = float(sims[idx])
                        if cos >= 0.45:
                            pid_i = int(pids[idx])
                            if pid_i in by_pid:
                                sem_scores[pid_i] = cos
        except Exception:
            pass

    # 3. Hybrid merge & rank
    cand_pids = set(kw_scores.keys()) | set(sem_scores.keys())
    ranked: list[tuple[float, int]] = []
    for pid in cand_pids:
        ks = kw_scores.get(pid, 0.0)
        ss = sem_scores.get(pid, 0.0)
        total = ks + (ss * 2.4 if ss > 0 else 0.0) + (0.6 if ks > 0 and ss > 0 else 0.0)
        ranked.append((total, pid))
    ranked.sort(key=lambda x: x[0], reverse=True)

    items = []
    for _, pid in ranked[:limit]:
        it = by_pid[pid]
        ks = kw_scores.get(pid, 0.0)
        ss = sem_scores.get(pid, 0.0)
        mtype = "both" if (ks > 0 and ss > 0) else ("keyword" if ks > 0 else "semantic")
        items.append(
            {
                "passage_id": it["passage_id"],
                "book_no": it["book_no"],
                "chapter": it["chapter"],
                "v_start": it["v_start"],
                "v_end": it["v_end"],
                "ref": it["ref"],
                "study_hash": it["study_hash"],
                "insight_headline": it["insight_headline"],
                "insight_body": it["insight_body"][:260],
                "principle": it["principle"][:220],
                "match_type": mtype,
                "cos": round(ss, 3) if ss > 0 else None,
            }
        )

    return {
        "q": q_raw,
        "lang": l,
        "total_indexed": len(by_pid),
        "count": len(items),
        "items": items,
    }

