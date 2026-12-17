#!/usr/bin/env python3
"""BML-15：BibleML API router（FastAPI）。

掛落現有 bibleome-api（S01）：喺 app.py 加兩行
    from bml_router import router as bml_router
    app.include_router(bml_router)
唔開新 service、唔改現有 endpoint——**加法唔係改法**，
出事只影響 /api/bibleml/*，唔會拖冧成個站。

三個 view（點解要分：full 一章可以 50KB+，UI 只需要信號）：
  ?view=signals  訊號燈＋逐節信號＋損耗特徵＋人稱轉變人話  ← UI 用，輕
  ?view=full     完整 Level 1（words+feat+arc+discourse+candidates）
  ?view=masked   雙盲遮蔽版（renderer／研究用，複用 mask_l1）

⚠️ i18n：lang **唔可以**做 endpoint 參數 default——
   house 中過一次「FastAPI 參數 default 蓋 middleware，令英文站生成中文
   兼 cache 早退扮成功」。所以呢度 lang=None，由 Host header 判，
   明確傳參先當覆寫。
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fastapi import APIRouter, Path, Query, Request, HTTPException

import bml_api_signals as A

router = APIRouter(prefix="/api/bibleml", tags=["bibleml"])

L1_DIR = os.environ.get("BIBLEML_L1_DIR", "./bibleome/bl_pilot/L1_nt")
MAX_VERSES = 200          # 一次過攞成卷會爆——擋住


def _lang(request: Request, lang: str = None) -> str:
    """Host 判語言；明確傳 lang 先覆寫（見 module docstring 嘅 i18n 警告）。"""
    if lang:
        return lang
    host = (request.headers.get("host") or "").lower()
    return "zh-HK" if host.startswith("zh.") else "en"


def _l1_path(book: int, chapter: int) -> str:
    return f"{L1_DIR}/{book:02d}_{chapter:03d}.json"


@router.get(
    "/{book}/{chapter}",
    summary="Morphological signals for a chapter (BibleML Level 1)",
    description=(
        "What the original-language morphology shows in a chapter, and what of it cannot "
        "survive translation.\n\n"
        "⚠️ **Only `view=signals` is served in production.** `full` and `masked` read a "
        "Level 1 corpus that is not deployed on the live host and return 404 every time. "
        "Treat them as unavailable.\n\n"
        "All 66 books (Old Testament 1-39 via WLC + `verse_map` alignment, and New Testament "
        "40-66 via OpenGNT) are covered in `bibleml_signals`. Note that OT `variant` "
        "(textual-tradition length-gap) is intentionally omitted because the English OT "
        "reference translations all follow the Masoretic Text.\n\n"
        "`signals` returns:\n\n"
        "- `lights` — the chapter's signal lamps. `k` is the stable key to branch on, "
        "`label` is display text that changes with language, `n` counts occurrences, and "
        "`level` separates algorithmic candidates from confirmed findings. `candidate` "
        "means an algorithm flagged it, not that a scholar confirmed it; say so when "
        "reporting.\n"
        "- `by_verse` — the signals for each verse individually.\n"
        "- `person_shifts` — where the text changes grammatical person (a plural \"you\" "
        "becoming singular, and so on), written out in prose.\n"
        "- `loss_features` — keyed by verse: features of the original that neither the "
        "Chinese nor the English translation can carry, each with `status`, `verdict` and "
        "an explanatory `label`. This is the most quotable part of the endpoint, and the "
        "part a reader cannot reach from a translation alone.\n\n"
        "Verse range: `v1` defaults to 1. Omitting `v2` reads to the end of the chapter, "
        "silently capped at 200 verses. Passing `v2` explicitly with a range over 200 "
        "verses is a 400 — a caller who asked for too much is told, rather than quietly "
        "truncated."
    ),
)
def bibleml(request: Request,
            book: int = Path(..., description="Book number, 1-66 (see `/api/books`). Both Old Testament (1-39) and New Testament (40-66) have Level 1 signals."),
            chapter: int = Path(..., description="Chapter number within the book."),
            v1: int = Query(1, ge=1, description="First verse of the range. Defaults to 1."),
            v2: int = Query(None, ge=1, description="Last verse. Omit to read to the end of the chapter (capped at 200 verses); an explicit range over 200 verses is a 400."),
            view: str = Query("signals", pattern="^(signals|full|masked)$",
                              description="`signals` is the only view served in production. `full` and `masked` require the Level 1 corpus and return 404 on the live host."),
            lang: str = Query(None, description="Overrides the language inferred from the Host header. Use `en` or `zh-HK`. Affects display labels only; stable keys never change.")):
    # v2 冇指定＝成章。⚠️ 唔可以用 999 做 default——999-1+1 > MAX_VERSES，
    # 咁最自然嘅 call（GET /api/bibleml/45/8）就會硬食 400。
    # 冇指定就 clamp，明確指定先報錯（用家要知自己嗌得太多）。
    explicit = v2 is not None
    if not explicit:
        v2 = v1 + MAX_VERSES - 1
    if v2 < v1:
        raise HTTPException(400, "v2 細過 v1")
    if explicit and v2 - v1 + 1 > MAX_VERSES:
        raise HTTPException(400, f"一次過最多 {MAX_VERSES} 節")
    lg = _lang(request, lang)

    if view == "signals":
        conn = A._conn()
        try:
            out = {
                "ref": {"book_no": book, "chapter": chapter, "v_start": v1, "v_end": v2},
                "lang": lg,
                "lights": A.passage_signals(book, chapter, v1, v2, lang=lg, conn=conn),
                "person_shifts": A.person_shift_notes(book, chapter, v1, v2, lang=lg, conn=conn),
                "loss_features": A.loss_features(book, chapter, v1, v2, lang=lg, conn=conn),
                "by_verse": A.verse_signals(book, chapter, v1, v2, conn=conn),
            }
        finally:
            conn.close()
        # 冇資料唔係錯——該範圍未有 Level 1 信號時誠實說明，唔好扮 404
        if not out["by_verse"]:
            out["note"] = ("呢段範圍暫無 Level 1 結構信號"
                           if lg.startswith("zh") else
                           "No Level 1 signals found in this verse range")
        return out

    import json
    p = _l1_path(book, chapter)
    if not os.path.exists(p):
        raise HTTPException(404, "呢章未有 Level 1 資料")
    d = json.load(open(p, encoding="utf-8"))
    d["verses"] = [x for x in d["verses"] if v1 <= x["v"] <= v2]
    if view == "full":
        return d
    import mask
    return mask.mask_l1(d)


@router.get("/health", include_in_schema=False)
def health():
    """畀部署後 smoke test 用——唔使開瀏覽器就知接通咗未。"""
    conn = A._conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) n, COUNT(DISTINCT book_no) b FROM bibleml_signals")
        r = cur.fetchone()
    finally:
        conn.close()
    return {"ok": True, "signals": r["n"], "books": r["b"],
            "l1_dir": L1_DIR, "l1_exists": os.path.isdir(L1_DIR)}
