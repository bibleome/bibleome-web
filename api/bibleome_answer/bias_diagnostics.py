"""Stage 3B (Task 3593): Deterministic corpus coverage & sample-bias diagnostics (coverage_disclosure)."""
from __future__ import annotations

from collections import Counter
from typing import Any

from .config import GENRE_ZH, genre_of

TOTAL_PASSAGES = 5883


def compute_bias_diagnostics(
    *,
    oia_corpus_count: int,
    corpus_stats: dict[str, Any],
    passages_all: list[dict[str, Any]],
    oia_passages: list[dict[str, Any]],
    clustering: dict[str, Any],
    lang: str = "zh-HK",
) -> dict[str, Any]:
    """Compare unbiased whole-Bible distribution vs matched OIA sample distribution."""
    corpus_pct = round(100.0 * oia_corpus_count / TOTAL_PASSAGES, 1)
    n_cand = len(passages_all)
    n_oia = len(oia_passages)
    topic_oia_pct = round(100.0 * n_oia / max(1, n_cand), 1)

    whole_genres = {g["genre_en"]: g["pct"] for g in (corpus_stats.get("genre_distribution") or [])}
    oia_g_ctr = Counter(genre_of(p["book_no"]) for p in oia_passages)
    oia_genres = {g: round(100.0 * c / max(1, n_oia), 1) for g, c in oia_g_ctr.items()}

    over_represented = []
    under_represented = []
    all_g = sorted(set(whole_genres.keys()) | set(oia_genres.keys()))
    for g in all_g:
        w_pct = whole_genres.get(g, 0.0)
        o_pct = oia_genres.get(g, 0.0)
        diff = round(o_pct - w_pct, 1)
        if diff >= 15.0:
            over_represented.append({"genre_en": g, "genre_zh": GENRE_ZH.get(g, g), "whole_pct": w_pct, "oia_pct": o_pct, "diff": diff})
        elif diff <= -15.0:
            under_represented.append({"genre_en": g, "genre_zh": GENRE_ZH.get(g, g), "whole_pct": w_pct, "oia_pct": o_pct, "diff": diff})

    over_represented.sort(key=lambda x: -x["diff"])
    under_represented.sort(key=lambda x: x["diff"])

    warnings_zh: list[str] = []
    warnings_en: list[str] = []

    if over_represented or under_represented:
        over_zh = "、".join(f"{x['genre_zh']}（全經 {x['whole_pct']}% → OIA 樣本 {x['oia_pct']}%）" for x in over_represented[:2])
        under_zh = "、".join(f"{x['genre_zh']}（全經 {x['whole_pct']}% → OIA 樣本 {x['oia_pct']}%）" for x in under_represented[:2])
        over_en = ", ".join(f"{x['genre_en']} (whole-Bible {x['whole_pct']}% vs OIA sample {x['oia_pct']}%)" for x in over_represented[:2])
        under_en = ", ".join(f"{x['genre_en']} (whole-Bible {x['whole_pct']}% vs OIA sample {x['oia_pct']}%)" for x in under_represented[:2])
        if over_zh:
            warnings_zh.append(f"OIA 深度樣本高採樣體裁：{over_zh}。")
            warnings_en.append(f"Over-sampled genres in current OIA subset: {over_en}.")
        if under_zh:
            warnings_zh.append(f"OIA 深度樣本尚在補齊之低採樣體裁：{under_zh}。")
            warnings_en.append(f"Under-sampled genres still being completed in OIA batch: {under_en}.")

    if clustering.get("clustering_degraded"):
        warnings_zh.append(f"本題命中已完成 OIA 段落數（{clustering.get('n_clustered_passages', 0)} 段）低於聚類門檻，已自動降級為全經原文＋母題＋直接段落檢索，避免硬湊假分群。")
        warnings_en.append(f"Matched OIA passages ({clustering.get('n_clustered_passages', 0)}) fell below clustering threshold; gracefully degraded to whole-Bible lexical stats, motifs, and direct passage texts.")

    summary_zh = (
        f"全經原文統計與 PMI 共現覆蓋 66 卷 31,102 節（100% 無偏）；"
        f"正典母題網覆蓋 92.6% 段落；深度 OIA 語意庫目前累積 {oia_corpus_count}/{TOTAL_PASSAGES} 段（{corpus_pct}%），"
        f"本題候選段落中 {n_oia}/{n_cand} 段（{topic_oia_pct}%）具完整 OIA 結構。"
    )
    if warnings_zh:
        summary_zh += " " + " ".join(warnings_zh)

    summary_en = (
        f"Whole-Bible lexical stats and PMI cover all 66 books / 31,102 verses (100% unbiased); "
        f"the Canonical Motif Network covers 92.6% of passages; deep OIA currently covers {oia_corpus_count}/{TOTAL_PASSAGES} passages ({corpus_pct}%), "
        f"with {n_oia}/{n_cand} ({topic_oia_pct}%) of this query's candidate passages having full OIA data."
    )
    if warnings_en:
        summary_en += " " + " ".join(warnings_en)

    return {
        "oia_corpus_count": oia_corpus_count,
        "total_passages": TOTAL_PASSAGES,
        "corpus_oia_pct": corpus_pct,
        "candidate_passages": n_cand,
        "matched_oia_passages": n_oia,
        "topic_oia_pct": topic_oia_pct,
        "clustering_degraded": bool(clustering.get("clustering_degraded")),
        "over_represented_genres": over_represented,
        "under_represented_genres": under_represented,
        "warnings": warnings_en if lang == "en" else warnings_zh,
        "summary_zh": summary_zh,
        "summary_en": summary_en,
        "summary": summary_en if lang == "en" else summary_zh,
    }
