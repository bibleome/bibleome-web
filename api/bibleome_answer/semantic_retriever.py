"""Stage 2C (Task 3591): Pure-CPU bge-m3 semantic dual-track retrieval over OIA meaning vectors & ALL 5,883 Bible passages."""
from __future__ import annotations

from typing import Any

import numpy as np

from .config import embed_texts, load_oia_embeddings, load_passage_embeddings


def semantic_search_passages(
    query: str,
    *,
    con=None,
    top_oia: int = 30,
    top_all_passages: int = 25,
    extra_phrases: list[str] | None = None,
) -> dict[str, Any]:
    """Embed query (+ optional expanded phrases) on CPU (num_gpu=0) and search BOTH OIA vectors and ALL 5,883 passages."""
    q_text = query.strip()
    if extra_phrases:
        clean_p = [str(p).strip() for p in extra_phrases if str(p).strip()][:5]
        if clean_p:
            q_text = q_text + " | " + " | ".join(clean_p)

    try:
        embs = embed_texts([q_text], timeout=25)
        if not embs:
            return {"query_vec": None, "oia_hits": [], "passage_hits": []}
        qv = np.array(embs[0], dtype=np.float32)
        qn = qv / (np.linalg.norm(qv) or 1.0)
    except Exception as exc:
        return {"query_vec": None, "oia_hits": [], "passage_hits": [], "error": str(exc)[:120]}

    # 1. Search OIA meaning vectors (1,593+ passages)
    oia_hits: list[dict[str, Any]] = []
    pids, vecs = load_oia_embeddings()
    if pids.size > 0 and vecs.shape[1] == qn.shape[0]:
        sims = vecs @ qn
        k = min(top_oia, pids.size)
        idx = np.argpartition(-sims, k - 1)[:k]
        idx = idx[np.argsort(-sims[idx])]
        for i in idx:
            sim = float(sims[i])
            if sim >= 0.40:
                oia_hits.append({"passage_id": int(pids[i]), "sim": round(sim, 4)})

    # 2. Search ALL 5,883 whole-Bible algo3 passage vectors (100% 66-book coverage!)
    passage_hits: list[dict[str, Any]] = []
    all_pids, pvecs = load_passage_embeddings(con=con)
    if all_pids.size > 0 and pvecs.shape[0] == all_pids.size and pvecs.shape[1] == qn.shape[0]:
        psims = pvecs @ qn
        k2 = min(top_all_passages, all_pids.size)
        idx2 = np.argpartition(-psims, k2 - 1)[:k2]
        idx2 = idx2[np.argsort(-psims[idx2])]
        for i in idx2:
            sim = float(psims[i])
            if sim >= 0.38:
                passage_hits.append({"passage_id": int(all_pids[int(i)]), "sim": round(sim, 4)})

    return {
        "query_vec": qn,
        "oia_hits": oia_hits,
        "passage_hits": passage_hits,
    }
