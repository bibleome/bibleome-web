"""Stage 3A (Task 3592): Deterministic Silhouette-optimal unsupervised OIA clustering + low-sample graceful degradation (0% GPU)."""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

import numpy as np
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import silhouette_score

from .config import GENRE_ZH, genre_of, load_oia_embeddings

MIN_PASSAGES_FOR_CLUSTERING = 12


def _tokenize_bilingual(text: str) -> list[str]:
    toks = []
    for w in re.findall(r"[A-Za-z]{4,}", (text or "").lower()):
        if w not in {"that", "this", "with", "from", "they", "their", "into", "when", "what", "which", "have", "been", "were", "will", "does", "also", "more", "than", "only", "both", "even", "such", "about", "through", "between"}:
            toks.append(w)
    _ZH_STOPS = {
        "我們", "他們", "你們", "一個", "一種", "不是", "也是", "而是", "並非", "是一",
        "因為", "所以", "如果", "自己", "可以", "這些", "那些", "成為", "沒有", "這個",
        "那個", "以及", "但是", "雖然", "然而", "因此", "同時", "就是", "其中", "並且",
        "必須", "和華", "耶和", "神的", "上帝", "之中", "之上", "之下", "不僅", "不能",
        "不可", "不再", "卻不", "才是", "乃是", "所有", "一切", "如何", "透過", "作為",
        "面對", "進入", "指向", "揭示", "展現", "說明", "表明", "強調", "呈現", "反映",
        "意味", "代表", "屬於", "需要", "應該", "應當", "人的", "與神", "對神", "在神",
    }
    for seg in re.findall(r"[\u4e00-\u9fff]{2,}", text or ""):
        for i in range(len(seg) - 1):
            bg = seg[i : i + 2]
            if bg not in _ZH_STOPS:
                toks.append(bg)
    return toks


def run_unsupervised_clustering(
    oia_passages: list[dict[str, Any]],
    *,
    lang: str = "zh-HK",
    min_passages: int = MIN_PASSAGES_FOR_CLUSTERING,
) -> dict[str, Any]:
    """Run Silhouette-optimal K-Means on cached OIA meaning vectors; degrade gracefully if < min_passages."""
    pids_all, vecs_all = load_oia_embeddings()
    pid_to_idx = {int(p): i for i, p in enumerate(pids_all)}

    usable = [p for p in oia_passages if int(p["passage_id"]) in pid_to_idx]
    n = len(usable)

    if n < min_passages:
        return {
            "mode": "degraded_list",
            "clustering_degraded": True,
            "degraded_reason": (
                f"Only {n} matched OIA passages have cached meaning vectors (< {min_passages} threshold); "
                "gracefully degraded to direct passage ranking + whole-Bible stats to avoid artificial clusters."
            ),
            "n_clustered_passages": n,
            "k": 0,
            "silhouette": None,
            "clusters": [],
        }

    mat = np.vstack([vecs_all[pid_to_idx[int(p["passage_id"])]] for p in usable])
    k_max = min(6, max(3, n // 4))
    k_candidates = list(range(3, k_max + 1))

    best_k = 3
    best_sil = -1.0
    best_labels = None
    best_centers = None

    for k in k_candidates:
        if k >= n:
            continue
        km = KMeans(n_clusters=k, random_state=42, n_init=10)
        labels = km.fit_predict(mat)
        if len(set(labels)) < 2:
            continue
        sil = float(silhouette_score(mat, labels, metric="cosine"))
        if sil > best_sil:
            best_sil = sil
            best_k = k
            best_labels = labels
            best_centers = km.cluster_centers_

    if best_labels is None or best_centers is None:
        return {
            "mode": "degraded_list",
            "clustering_degraded": True,
            "degraded_reason": "Vector variance insufficient for multi-cluster split; degraded cleanly.",
            "n_clustered_passages": n,
            "k": 0,
            "silhouette": None,
            "clusters": [],
        }

    # Build per-cluster documents for TF-IDF distinctive term extraction
    cluster_docs = []
    cluster_members: dict[int, list[int]] = {}
    for idx, lbl in enumerate(best_labels):
        cluster_members.setdefault(int(lbl), []).append(idx)

    ordered_cids = sorted(cluster_members.keys(), key=lambda c: -len(cluster_members[c]))
    for cid in ordered_cids:
        texts = []
        for idx in cluster_members[cid]:
            p = usable[idx]
            oia = p.get("oia") or {}
            texts.append(
                " ".join([
                    str(p.get("title") or ""),
                    str(oia.get("principle") or ""),
                    " ".join(oia.get("theses") or []),
                    str(oia.get("insight") or ""),
                ])
            )
        cluster_docs.append(" ".join(texts))

    top_terms_per_cluster: list[list[str]] = [[] for _ in ordered_cids]
    try:
        vec = TfidfVectorizer(tokenizer=_tokenize_bilingual, token_pattern=None, max_features=300, min_df=1)
        tf = vec.fit_transform(cluster_docs).toarray()
        feats = np.array(vec.get_feature_names_out())
        for i in range(len(ordered_cids)):
            row = tf[i]
            top_idx = np.argsort(-row)[:6]
            top_terms_per_cluster[i] = [str(feats[j]) for j in top_idx if row[j] > 0]
    except Exception:
        pass

    clusters_out: list[dict[str, Any]] = []
    for rank_i, cid in enumerate(ordered_cids):
        idxs = cluster_members[cid]
        cnt = len(idxs)
        pct = round(100.0 * cnt / n, 1)

        # Mathematical medoid: member vector with max cosine similarity to normalized centroid
        cent = best_centers[cid]
        cent_n = cent / (np.linalg.norm(cent) or 1.0)
        sims = [(float(np.dot(mat[idx], cent_n)), idx) for idx in idxs]
        sims.sort(key=lambda x: -x[0])
        medoid_p = usable[sims[0][1]]
        sample_ps = [usable[idx] for _, idx in sims[:3]]

        g_ctr = Counter(genre_of(usable[idx]["book_no"]) for idx in idxs)
        top_genres = [
            {"genre": GENRE_ZH.get(g, g) if lang != "en" else g, "count": c}
            for g, c in g_ctr.most_common(3)
        ]

        clusters_out.append({
            "cluster_rank": rank_i + 1,
            "size": cnt,
            "pct": pct,
            "tfidf_terms": top_terms_per_cluster[rank_i],
            "top_genres": top_genres,
            "medoid": {
                "passage_id": medoid_p["passage_id"],
                "book_no": medoid_p["book_no"],
                "chapter": medoid_p["chapter"],
                "v_start": medoid_p["v_start"],
                "v_end": medoid_p["v_end"],
                "ref": medoid_p["ref"],
                "title": medoid_p["title"],
                "principle": (medoid_p.get("oia") or {}).get("principle", "")[:220],
                "insight": (medoid_p.get("oia") or {}).get("insight", "")[:220],
            },
            "sample_refs": [
                {
                    "passage_id": sp["passage_id"],
                    "book_no": sp["book_no"],
                    "chapter": sp["chapter"],
                    "v_start": sp["v_start"],
                    "ref": sp["ref"],
                    "title": sp["title"],
                }
                for sp in sample_ps
            ],
        })

    return {
        "mode": "unsupervised_kmeans",
        "clustering_degraded": False,
        "degraded_reason": "",
        "n_clustered_passages": n,
        "k": best_k,
        "silhouette": round(best_sil, 4),
        "clusters": clusters_out,
    }
