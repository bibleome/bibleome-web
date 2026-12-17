"""Stage 3C (Task 3594): Immutable Short-Coded Evidence Dossier v1.0 & Deterministic Whitelist Builder (0% GPU)."""
from __future__ import annotations

import hashlib
import json
import time
from typing import Any

from .bias_diagnostics import compute_bias_diagnostics
from .cluster_emergence import run_unsupervised_clustering
from .config import norm_lang
from .evidence_retriever import retrieve_six_layer_evidence
from .router import classify_and_plan

DOSSIER_VERSION = "1.0"


def build_evidence_dossier(
    con,
    query: str,
    lang: str = "zh-HK",
    *,
    allow_llm_router: bool = False,
    skip_semantic: bool = False,
) -> dict[str, Any]:
    """Run Stage 1 -> Stage 2 -> Stage 3 (0% GPU) and return locked short-coded Evidence Dossier v1.0."""
    t0 = time.time()
    lang = norm_lang(lang)

    plan = classify_and_plan(con, query, lang, allow_llm=allow_llm_router)
    ev = retrieve_six_layer_evidence(con, plan, skip_semantic=skip_semantic)
    clustering = run_unsupervised_clustering(ev["oia_passages"], lang=lang)
    coverage = compute_bias_diagnostics(
        oia_corpus_count=ev["oia_corpus_count"],
        corpus_stats=ev["corpus_stats"],
        passages_all=ev["passages_all"],
        oia_passages=ev["oia_passages"],
        clustering=clustering,
        lang=lang,
    )

    # --- Assign deterministic short codes & populate strict Stage 5 whitelist ---
    code_index: dict[str, dict[str, Any]] = {}
    allowed_strongs: set[str] = set()
    allowed_dois: set[str] = set()
    allowed_passage_ids: set[int] = set()
    allowed_books: set[int] = set()
    allowed_book_chapters: set[str] = set()
    allowed_refs: set[str] = set()

    cs = ev["corpus_stats"]
    for s in cs.get("seed_strongs") or []:
        allowed_strongs.add(s)

    # [P#] PMI co-occurrences (OT + NT interleaved top 12)
    pmi_items: list[dict[str, Any]] = []
    raw_pmi = []
    for item in (cs.get("pmi_ot") or [])[:6]:
        raw_pmi.append({"testament": "OT", **item})
    for item in (cs.get("pmi_nt") or [])[:6]:
        raw_pmi.append({"testament": "NT", **item})
    for idx, item in enumerate(raw_pmi, start=1):
        code = f"P{idx}"
        rec = {"code": code, **item}
        pmi_items.append(rec)
        code_index[code] = {"type": "pmi", "label": f"{item['strong_no']} {item.get('gloss_zh') or item.get('gloss_en')}", "item": rec}
        allowed_strongs.add(item["strong_no"])

    # [L#] LXX Cross-Testament Bridges
    lxx_items: list[dict[str, Any]] = []
    for idx, item in enumerate((cs.get("lxx_bridges") or [])[:8], start=1):
        code = f"L{idx}"
        rec = {"code": code, **item}
        lxx_items.append(rec)
        code_index[code] = {"type": "lxx", "label": f"{item['ot_strong']} ↔ {item['nt_strong']}", "item": rec}
        allowed_strongs.add(item["ot_strong"])
        allowed_strongs.add(item["nt_strong"])

    # [C#] Unsupervised OIA Clusters
    cluster_items: list[dict[str, Any]] = []
    for idx, cl in enumerate(clustering.get("clusters") or [], start=1):
        code = f"C{idx}"
        rec = {"code": code, **cl}
        cluster_items.append(rec)
        med = cl["medoid"]
        code_index[code] = {"type": "cluster", "label": f"Cluster {idx} ({cl['pct']}%): {med['ref']}", "item": rec}
        allowed_passage_ids.add(int(med["passage_id"]))
        allowed_books.add(int(med["book_no"]))
        allowed_book_chapters.add(f"{med['book_no']}:{med['chapter']}")
        allowed_refs.add(med["ref"])
        for sr in cl.get("sample_refs") or []:
            allowed_passage_ids.add(int(sr["passage_id"]))
            allowed_books.add(int(sr["book_no"]))
            allowed_book_chapters.add(f"{sr['book_no']}:{sr['chapter']}")
            allowed_refs.add(sr["ref"])

    # [V#] Key Ranked Passages (mix of top OIA & top direct passages with real Bible excerpts)
    passage_items: list[dict[str, Any]] = []
    for idx, p in enumerate((ev["passages_all"] or [])[:12], start=1):
        code = f"V{idx}"
        rec = {
            "code": code,
            "passage_id": p["passage_id"],
            "book_no": p["book_no"],
            "chapter": p["chapter"],
            "v_start": p["v_start"],
            "v_end": p["v_end"],
            "ref": p["ref"],
            "ref_zh": p["ref_zh"],
            "ref_en": p["ref_en"],
            "title": p["title"],
            "has_oia": p["has_oia"],
            "principle": (p.get("oia") or {}).get("principle", ""),
            "theses": (p.get("oia") or {}).get("theses", [])[:2],
            "insight": (p.get("oia") or {}).get("insight", ""),
            "excerpt": p.get("excerpt", ""),
            "sources": p.get("sources", []),
        }
        passage_items.append(rec)
        code_index[code] = {"type": "passage", "label": f"{p['ref']} {p['title']}", "item": rec}
        allowed_passage_ids.add(int(p["passage_id"]))
        allowed_books.add(int(p["book_no"]))
        allowed_book_chapters.add(f"{p['book_no']}:{p['chapter']}")
        allowed_refs.add(p["ref_zh"])
        allowed_refs.add(p["ref_en"])

    # Also allow books appearing in top_books & explicit book_refs
    for tb in cs.get("top_books") or []:
        allowed_books.add(int(tb["book_no"]))
    for br in plan.get("book_refs") or []:
        allowed_books.add(int(br["book_no"]))
        if br.get("chapter"):
            allowed_book_chapters.add(f"{br['book_no']}:{br['chapter']}")

    # [M#] Canonical Motifs
    motif_items: list[dict[str, Any]] = []
    for idx, m in enumerate((ev["motifs"] or [])[:5], start=1):
        code = f"M{idx}"
        rec = {"code": code, **m}
        motif_items.append(rec)
        code_index[code] = {"type": "motif", "label": m["title"], "item": rec}

    # [O#] Canonical Opposite / Tension Pairs
    opp_items: list[dict[str, Any]] = []
    for idx, o in enumerate((ev["opposites"] or [])[:5], start=1):
        code = f"O{idx}"
        rec = {"code": code, **o}
        opp_items.append(rec)
        code_index[code] = {"type": "opposite", "label": f"{o['ref_a']} ↔ {o['ref_b']}: {o['headline']}", "item": rec}
        allowed_passage_ids.update([int(o["pid_a"]), int(o["pid_b"])])
        allowed_books.update([int(o["book_a"]), int(o["book_b"])])
        allowed_book_chapters.update([f"{o['book_a']}:{o['ch_a']}", f"{o['book_b']}:{o['ch_b']}"])
        allowed_refs.update([o["ref_a"], o["ref_b"]])

    # [T#] Multi-Tradition Tension Index
    tension_items: list[dict[str, Any]] = []
    for idx, t in enumerate((ev["tensions_index"] or [])[:5], start=1):
        code = f"T{idx}"
        rec = {"code": code, **t}
        tension_items.append(rec)
        code_index[code] = {"type": "tension", "label": f"{t['ref']}: {t['issue'][:60]}", "item": rec}
        allowed_passage_ids.add(int(t["passage_id"]))
        allowed_books.add(int(t["book_no"]))
        allowed_book_chapters.add(f"{t['book_no']}:{t['chapter']}")
        allowed_refs.add(t["ref"])

    # [X#] Cross-Lexical Deep Echoes
    xl_items: list[dict[str, Any]] = []
    for idx, x in enumerate((ev["cross_lexical"] or [])[:4], start=1):
        code = f"X{idx}"
        rec = {"code": code, **x}
        xl_items.append(rec)
        code_index[code] = {"type": "cross_lexical", "label": f"{x['ref_a']} ↔ {x['ref_b']}", "item": rec}
        allowed_passage_ids.update([int(x["pid_a"]), int(x["pid_b"])])
        allowed_refs.update([x["ref_a"], x["ref_b"]])

    # [R#] Historical Realia & Archaeology
    realia_items: list[dict[str, Any]] = []
    for idx, r in enumerate((ev["realia"] or [])[:4], start=1):
        code = f"R{idx}"
        rec = {"code": code, **r}
        realia_items.append(rec)
        code_index[code] = {"type": "realia", "label": r["title"], "item": rec}

    # Also whitelist any Bible books explicitly cited inside verified dossier texts (motifs, opposites, realia, cross_lexical)
    from .router import _parse_book_refs
    extra_texts = []
    for m in motif_items:
        extra_texts.extend([m.get("arc_summary", ""), m.get("meaning_shift", ""), m.get("open_tension", "")])
    for o in opp_items:
        extra_texts.extend([o.get("clash", ""), o.get("context_diff", ""), o.get("four_traditions", "")])
    for x in xl_items:
        extra_texts.extend([x.get("ref_a", ""), x.get("ref_b", ""), x.get("reason", "")])
    for r in realia_items:
        extra_texts.extend([r.get("material_fact", ""), r.get("shared_vs_contrast", "")])
    for txt in extra_texts:
        if txt:
            for br in _parse_book_refs(txt):
                allowed_books.add(int(br["book_no"]))

    # [D#] Modern Verified DOI Research
    doi_items: list[dict[str, Any]] = []
    for idx, d in enumerate((ev["modern_dois"] or [])[:4], start=1):
        code = f"D{idx}"
        rec = {"code": code, **d}
        doi_items.append(rec)
        code_index[code] = {"type": "modern_doi", "label": f"[{d['discipline']}] {d['title']}", "item": rec}
        for vr in d.get("verified_dois") or []:
            if vr.get("doi"):
                allowed_dois.add(vr["doi"].lower())

    dossier_core = {
        "dossier_version": DOSSIER_VERSION,
        "query": query,
        "lang": lang,
        "query_type": plan["query_type"],
        "plan": {
            "query_type": plan["query_type"],
            "matched_concepts": plan["matched_concepts"],
            "strongs": plan["strongs"],
            "book_refs": plan["book_refs"],
            "hashtags": plan["hashtags"],
            "used_llm_router": plan["used_llm_router"],
        },
        "corpus_overview": {
            "total_verses_matched": cs["total_verses_matched"],
            "ot_verses": cs["ot_verses"],
            "nt_verses": cs["nt_verses"],
            "seed_lexicon": cs["seed_lexicon"],
            "genre_distribution": cs["genre_distribution"],
            "top_books": cs["top_books"],
        },
        "pmi": pmi_items,
        "lxx_bridges": lxx_items,
        "clustering": {
            "mode": clustering["mode"],
            "clustering_degraded": clustering["clustering_degraded"],
            "degraded_reason": clustering["degraded_reason"],
            "n_clustered_passages": clustering["n_clustered_passages"],
            "k": clustering["k"],
            "silhouette": clustering["silhouette"],
            "clusters": cluster_items,
        },
        "passages": passage_items,
        "motifs": motif_items,
        "opposites": opp_items,
        "tensions": tension_items,
        "cross_lexical": xl_items,
        "realia": realia_items,
        "pastoral": ev["pastoral"],
        "modern_dois": doi_items,
        "coverage_disclosure": coverage,
        "whitelist": {
            "allowed_codes": sorted(code_index.keys()),
            "allowed_strongs": sorted(allowed_strongs),
            "allowed_dois": sorted(allowed_dois),
            "allowed_books": sorted(allowed_books),
            "allowed_book_chapters": sorted(allowed_book_chapters),
            "allowed_passage_ids": sorted(allowed_passage_ids),
            "allowed_refs": sorted(r for r in allowed_refs if r),
        },
    }

    canonical_bytes = json.dumps(dossier_core, ensure_ascii=False, sort_keys=True).encode("utf-8")
    dossier_sha256 = hashlib.sha256(canonical_bytes).hexdigest()
    elapsed_ms = int((time.time() - t0) * 1000)

    dossier_core["dossier_sha256"] = dossier_sha256
    dossier_core["elapsed_ms"] = elapsed_ms
    dossier_core["code_index"] = code_index
    if ev.get("query_vec") is not None:
        dossier_core["_query_vec"] = ev["query_vec"].tolist()
    return dossier_core
