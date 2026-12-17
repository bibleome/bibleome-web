"""Project 150 (BST2 T3191, BST3 T3193, BST4 T3196): Read-only Level 2/3 Theology APIs.

Strictly read-only, zero LLM latency (<10ms via mtime-cached JSON), bilingual (zh-HK / en),
bottom-up multi-tradition evidence only (zero verdicts), every node links back to passage_id.
"""

from __future__ import annotations

import json
import os
from typing import Any
from fastapi import APIRouter, HTTPException, Query

DATA_DIR = "/var/www/bibleome.com/data"
BT_MOTIFS_PATH = os.path.join(DATA_DIR, "bt_motifs.json")
BT_BOOKS_PATH = os.path.join(DATA_DIR, "bt_books.json")
ST_ATLAS_PATH = os.path.join(DATA_DIR, "st_atlas.json")
DOMINO_PATH = os.path.join(DATA_DIR, "doctrine_domino_graph.json")

_CACHE: dict[str, tuple[float, Any]] = {}


def _load_json(path: str) -> Any:
    if not os.path.exists(path):
        raise HTTPException(503, f"Theology index not generated yet: {os.path.basename(path)}")
    mtime = os.path.getmtime(path)
    hit = _CACHE.get(path)
    if hit and hit[0] == mtime:
        return hit[1]
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    _CACHE[path] = (mtime, data)
    return data


def _norm_lang(lang: str | None) -> str:
    return "en" if str(lang or "").lower().startswith("en") else "zh-HK"


def _pick_lang(obj: Any, lang: str) -> Any:
    if isinstance(obj, dict) and ("zh-HK" in obj or "en" in obj):
        return obj.get(lang) or obj.get("en") or obj.get("zh-HK") or ""
    return obj


router = APIRouter(tags=["Theology (Level 2 BT & Level 3 ST)"])


# ── BST2 (T3191): Level 2 Biblical Theology ─────────────────────────────────

@router.get("/api/bt/motifs")
def bt_list_motifs(lang: str = Query("zh-HK")):
    lg = _norm_lang(lang)
    doc = _load_json(BT_MOTIFS_PATH)
    items = []
    for slug, m in (doc.get("motifs") or {}).items():
        items.append({
            "slug": slug,
            "name": m["name_en"] if lg == "en" else m["name_zh"],
            "name_zh": m["name_zh"],
            "name_en": m["name_en"],
            "total_tagged_passages": m["total_tagged_passages"],
            "milestone_count": m["milestone_count"],
            "verified_oia_milestones": m["verified_oia_milestones"],
            "epochs_covered": m["epochs_covered"],
            "edge_count": m["edge_count"],
        })
    return {
        "lang": lg,
        "generated_at": doc.get("generated_at"),
        "epochs": [
            {"id": e["id"], "order": e["order"], "name": e[lg]}
            for e in (doc.get("epochs") or [])
        ],
        "motifs": items,
    }


@router.get("/api/bt/motif/{theme}")
def bt_get_motif(theme: str, lang: str = Query("zh-HK")):
    lg = _norm_lang(lang)
    doc = _load_json(BT_MOTIFS_PATH)
    motifs = doc.get("motifs") or {}
    key = theme.strip()
    found = motifs.get(key) or motifs.get(key.lower())
    if not found:
        for m in motifs.values():
            if m.get("name_zh") == key or m.get("name_en", "").lower() == key.lower():
                found = m
                break
    if not found:
        raise HTTPException(404, f"Unknown motif: {theme}")

    epochs_map = {e["id"]: e[lg] for e in (doc.get("epochs") or [])}
    milestones = []
    for nd in found.get("milestones") or []:
        oia_sum = (nd.get("oia_summary") or {}).get(lg) or (nd.get("oia_summary") or {}).get("en") or (nd.get("oia_summary") or {}).get("zh-HK")
        milestones.append({
            "passage_id": nd["passage_id"],
            "epoch": nd["epoch"],
            "epoch_order": nd["epoch_order"],
            "epoch_name": epochs_map.get(nd["epoch"], nd["epoch"]),
            "b": nd["b"], "c": nd["c"], "v_start": nd["v_start"], "v_end": nd["v_end"],
            "ref": nd["ref_en"] if lg == "en" else nd["ref_zh"],
            "title": nd["title_en"] if lg == "en" else nd["title_zh"],
            "hub_score": nd["hub_score"],
            "xref_in_count": nd["xref_in_count"],
            "ot_allusion_source_cnt": nd["ot_allusion_source_cnt"],
            "oia_status": nd["oia_status"],
            "oia_summary": oia_sum,
            "study_hash": f"#/study/{nd['b']}/{nd['c']}?v={nd['v_start']}",
        })
    return {
        "lang": lg,
        "slug": found["slug"],
        "name": found["name_en"] if lg == "en" else found["name_zh"],
        "name_zh": found["name_zh"],
        "name_en": found["name_en"],
        "total_tagged_passages": found["total_tagged_passages"],
        "milestone_count": found["milestone_count"],
        "verified_oia_milestones": found["verified_oia_milestones"],
        "epochs": [{"id": e["id"], "order": e["order"], "name": e[lg]} for e in (doc.get("epochs") or [])],
        "top_strongs_roots": found.get("top_strongs_roots") or [],
        "milestones": milestones,
        "edges": found.get("edges") or [],
    }


@router.get("/api/bt/books")
def bt_list_books(lang: str = Query("zh-HK")):
    lg = _norm_lang(lang)
    doc = _load_json(BT_BOOKS_PATH)
    out = []
    for slug, b in sorted((doc.get("books") or {}).items(), key=lambda kv: kv[1]["book_no"]):
        out.append({
            "book_no": b["book_no"],
            "slug": slug,
            "osis": b["osis"],
            "name": b["name_en"] if lg == "en" else b["name_zh"],
            "testament": b["testament"],
            "total_passages": b["total_passages"],
            "verified_oia_passages": b["verified_oia_passages"],
            "coverage_pct": b["coverage_pct"],
            "chiasm_count": len(b.get("chiasms") or []),
        })
    return {"lang": lg, "book_count": len(out), "books": out}


@router.get("/api/bt/book/{book}")
def bt_get_book(book: str, lang: str = Query("zh-HK")):
    lg = _norm_lang(lang)
    doc = _load_json(BT_BOOKS_PATH)
    books = doc.get("books") or {}
    q = book.strip()
    found = books.get(q.lower())
    if not found:
        for b in books.values():
            if str(b["book_no"]) == q or b["name_zh"] == q or b["name_en"].lower() == q.lower() or b["osis"].lower() == q.lower():
                found = b
                break
    if not found:
        raise HTTPException(404, f"Unknown book: {book}")

    chapters_out = []
    for ch in found.get("chapters") or []:
        ps_out = []
        for p in ch.get("passages") or []:
            oia_entry = (p.get("oia") or {}).get(lg) or (p.get("oia") or {}).get("en") or (p.get("oia") or {}).get("zh-HK")
            ps_out.append({
                "passage_id": p["passage_id"],
                "chapter": p["chapter"],
                "v_start": p["v_start"],
                "v_end": p["v_end"],
                "ref": p["ref_en"] if lg == "en" else p["ref_zh"],
                "title": (p["title_en"] if lg == "en" else p["title_zh"]) or (p["ref_en"] if lg == "en" else p["ref_zh"]),
                "turning_verse": p["turning_verse"],
                "chiasm_id": p["chiasm_id"],
                "xref_in_count": p["xref_in_count"],
                "motifs": p["motifs"],
                "discourse_signals": p["discourse_signals"],
                "oia_status": p["oia_status"],
                "oia": oia_entry,
                "study_hash": f"#/study/{found['book_no']}/{p['chapter']}?v={p['v_start']}",
            })
        chapters_out.append({
            "chapter": ch["chapter"],
            "passage_count": ch["passage_count"],
            "verified_oia_count": ch["verified_oia_count"],
            "passages": ps_out,
        })
    return {
        "lang": lg,
        "book_no": found["book_no"],
        "slug": found["slug"],
        "osis": found["osis"],
        "name": found["name_en"] if lg == "en" else found["name_zh"],
        "testament": found["testament"],
        "total_passages": found["total_passages"],
        "verified_oia_passages": found["verified_oia_passages"],
        "coverage_pct": found["coverage_pct"],
        "top_motifs": found.get("top_motifs") or [],
        "chiasms": found.get("chiasms") or [],
        "chapters": chapters_out,
    }


# ── BST3 (T3193): Level 3 Reverse Systematic Theology Atlas ─────────────────

@router.get("/api/st/loci")
def st_list_loci(lang: str = Query("zh-HK")):
    lg = _norm_lang(lang)
    atlas = _load_json(ST_ATLAS_PATH)
    trads = {k: v.get(lg) or v.get("en") for k, v in (atlas.get("traditions") or {}).items()}
    loci = []
    for loc in atlas.get("loci") or []:
        loci.append({
            "id": loc["id"],
            "order": loc["order"],
            "name": _pick_lang(loc["name"], lg),
            "scope": _pick_lang(loc["scope"], lg),
            "related_motifs": loc.get("related_motifs") or [],
            "issue_ids": loc.get("issue_ids") or [],
            "issue_count": loc.get("issue_count", 0),
            "oia_tension_positions": loc.get("oia_tension_positions", 0),
            "oia_passage_count": loc.get("oia_passage_count", 0),
            "tradition_distribution": loc.get("tradition_distribution") or {},
        })
    hubs = [
        {
            "rank": h["rank"],
            "passage_id": h["passage_id"],
            "b": h["b"], "c": h["c"], "v_start": h["v_start"], "v_end": h["v_end"],
            "ref": h["ref_en"] if lg == "en" else h["ref_zh"],
            "tension_score": h["tension_score"],
            "issue_ids": h["issue_ids"],
            "oia_traditions": h["oia_traditions"],
            "has_verified_oia": h["has_verified_oia"],
            "study_hash": f"#/study/{h['b']}/{h['c']}?v={h['v_start']}",
        }
        for h in (atlas.get("high_tension_hubs_top50") or [])
    ]
    return {
        "lang": lg,
        "policy": (
            "Bottom-up multi-tradition Scripture evidence atlas only. Zero verdicts."
            if lg == "en"
            else "由下而上全經多傳統證據星圖：只攤經文與歷代傳統依據，絕不落判詞。"
        ),
        "coverage_disclosure": atlas.get("coverage_disclosure"),
        "traditions": trads,
        "loci": loci,
        "high_tension_hubs_top50": hubs,
    }


@router.get("/api/st/locus/{locus_id}")
def st_get_locus(locus_id: str, lang: str = Query("zh-HK"), tradition: str | None = Query(None)):
    lg = _norm_lang(lang)
    atlas = _load_json(ST_ATLAS_PATH)
    loc = next((x for x in (atlas.get("loci") or []) if x["id"] == locus_id), None)
    if not loc:
        raise HTTPException(404, f"Unknown locus_id: {locus_id}")
    all_issues = atlas.get("issues") or {}
    tr_filter = tradition.strip().lower() if tradition else None
    trads_map = {k: v.get(lg) or v.get("en") for k, v in (atlas.get("traditions") or {}).items()}

    issues_out = []
    for iid in loc.get("issue_ids") or []:
        iss = all_issues.get(iid)
        if not iss:
            continue
        if tr_filter and tr_filter not in (iss.get("involved_traditions") or []):
            continue
        issues_out.append({
            "issue_id": iid,
            "locus": iss["locus"],
            "title": _pick_lang(iss["title"], lg),
            "neutral_framing": _pick_lang(iss["neutral_framing"], lg),
            "anchor_refs": iss["anchor_refs"],
            "counter_refs": iss["counter_refs"],
            "anchor_passage_ids": iss["anchor_passage_ids"],
            "counter_passage_ids": iss["counter_passage_ids"],
            "involved_traditions": [
                {"id": t, "name": trads_map.get(t, t)} for t in iss["involved_traditions"]
            ],
            "oia_evidence_total": iss["oia_evidence_total"],
            "pd_creed_total": iss["pd_creed_total"],
        })

    return {
        "lang": lg,
        "id": loc["id"],
        "name": _pick_lang(loc["name"], lg),
        "scope": _pick_lang(loc["scope"], lg),
        "tradition_filter": tr_filter,
        "coverage_disclosure": atlas.get("coverage_disclosure"),
        "tradition_distribution": loc.get("tradition_distribution") or {},
        "issues": issues_out,
    }


@router.get("/api/st/tension/{issue_id}")
def st_get_tension(issue_id: str, lang: str = Query("zh-HK")):
    lg = _norm_lang(lang)
    atlas = _load_json(ST_ATLAS_PATH)
    iss = (atlas.get("issues") or {}).get(issue_id)
    if not iss:
        raise HTTPException(404, f"Unknown issue_id: {issue_id}")
    panel = []
    for tp in iss.get("traditions_panel") or []:
        ev_items = []
        for ev in tp.get("oia_evidence") or []:
            ev_items.append({
                "passage_id": ev["passage_id"],
                "lang": ev["lang"],
                "ref": ev["ref_en"] if lg == "en" else ev["ref_zh"],
                "issue_text": ev["issue_text"],
                "reading": ev["reading"],
                "support": ev["support"],
            })
        panel.append({
            "tradition": tp["tradition"],
            "name": tp["name_en"] if lg == "en" else tp["name_zh"],
            "oia_evidence_count": tp["oia_evidence_count"],
            "pd_creed_count": tp["pd_creed_count"],
            "oia_evidence": ev_items,
            "pd_creed_citations": tp.get("pd_creed_citations") or [],
        })
    cov = iss.get("coverage_disclosure") or {}
    return {
        "lang": lg,
        "issue_id": iss["issue_id"],
        "locus": iss["locus"],
        "secondary_loci": iss.get("secondary_loci") or [],
        "title": _pick_lang(iss["title"], lg),
        "neutral_framing": _pick_lang(iss["neutral_framing"], lg),
        "anchor_refs": iss["anchor_refs"],
        "counter_refs": iss["counter_refs"],
        "anchor_passage_ids": iss["anchor_passage_ids"],
        "counter_passage_ids": iss["counter_passage_ids"],
        "traditions_panel": panel,
        "coverage_note": cov.get("note_en") if lg == "en" else cov.get("note_zh"),
    }


# ── BST4 (T3196): Cross-Doctrine Domino & Coherence Explorer ────────────────

@router.get("/api/st/domino")
def st_domino(
    lang: str = Query("zh-HK"),
    chain_id: str | None = Query(None),
    position_key: str | None = Query(None),
    issue_id: str | None = Query(None),
    passage_id: int | None = Query(None),
):
    lg = _norm_lang(lang)
    doc = _load_json(DOMINO_PATH)
    atlas = _load_json(ST_ATLAS_PATH)
    trads_map = {k: v.get(lg) or v.get("en") for k, v in (atlas.get("traditions") or {}).items()}
    chains = doc.get("chains") or []

    def _fmt_node(nd: dict) -> dict:
        return {
            "passage_id": nd["passage_id"],
            "b": nd["b"], "c": nd["c"], "v_start": nd["v_start"], "v_end": nd["v_end"],
            "ref": nd["ref_en"] if lg == "en" else nd["ref_zh"],
            "note": _pick_lang(nd["note"], lg),
            "study_hash": f"#/study/{nd['b']}/{nd['c']}?v={nd['v_start']}",
        }

    def _fmt_pos(pos: dict) -> dict:
        return {
            "position_key": pos["position_key"],
            "tradition": pos["tradition"],
            "tradition_name": trads_map.get(pos["tradition"], pos["tradition"]),
            "label": _pick_lang(pos["label"], lg),
            "summary": _pick_lang(pos["summary"], lg),
            "coherent_passages": [_fmt_node(x) for x in pos["coherent_passages"]],
            "tension_passages": [_fmt_node(x) for x in pos["tension_passages"]],
            "tradition_resolutions": [
                {
                    "tradition": tr["tradition"],
                    "tradition_name": trads_map.get(tr["tradition"], tr["tradition"]),
                    "strategy": _pick_lang(tr["strategy"], lg),
                }
                for tr in pos["tradition_resolutions"]
            ],
        }

    matched_chains = []
    for ch in chains:
        if chain_id and ch["chain_id"] != chain_id:
            continue
        if issue_id and issue_id not in (ch.get("issue_ids") or []):
            continue
        if passage_id is not None:
            pids_in_chain = set()
            for pos in ch["positions"]:
                for nd in pos["coherent_passages"] + pos["tension_passages"]:
                    pids_in_chain.add(int(nd["passage_id"]))
            if int(passage_id) not in pids_in_chain:
                continue
        positions = ch["positions"]
        if position_key:
            positions = [p for p in positions if p["position_key"] == position_key]
            if not positions:
                continue
        matched_chains.append({
            "chain_id": ch["chain_id"],
            "title": _pick_lang(ch["title"], lg),
            "loci_path": ch["loci_path"],
            "issue_ids": ch["issue_ids"],
            "positions": [_fmt_pos(p) for p in positions],
        })

    if (chain_id or position_key or issue_id) and not matched_chains:
        raise HTTPException(404, "No matching domino chain/position found")

    return {
        "lang": lg,
        "policy": (
            "Interactive coherence & tension explorer. No scoring, no verdict — shows what naturally coheres and what tensions must be addressed."
            if lg == "en"
            else "神學骨牌一致性推演：不評分、不落判詞，並列呈現選擇某讀法後的自然連貫經文、必解張力與各大傳統調和方案。"
        ),
        "chains": matched_chains,
    }


# ── BST5 Helper: OIA Passage Jump-Up Links ──────────────────────────────────

@router.get("/api/passage/{pid}/theology")
def passage_theology_links(pid: int, lang: str = Query("zh-HK")):
    lg = _norm_lang(lang)
    bt = _load_json(BT_MOTIFS_PATH)
    st = _load_json(ST_ATLAS_PATH)
    dom = _load_json(DOMINO_PATH)

    motifs = []
    for slug, m in (bt.get("motifs") or {}).items():
        if any(int(nd["passage_id"]) == pid for nd in (m.get("milestones") or [])):
            motifs.append({"slug": slug, "name": m["name_en"] if lg == "en" else m["name_zh"]})

    tensions = []
    for iid, iss in (st.get("issues") or {}).items():
        if pid in (iss.get("anchor_passage_ids") or []) or pid in (iss.get("counter_passage_ids") or []):
            tensions.append({
                "issue_id": iid,
                "locus": iss["locus"],
                "title": _pick_lang(iss["title"], lg),
                "role": "anchor" if pid in (iss.get("anchor_passage_ids") or []) else "counter",
            })

    domino_chains = []
    for ch in dom.get("chains") or []:
        pids = {
            int(nd["passage_id"])
            for pos in ch["positions"]
            for nd in (pos["coherent_passages"] + pos["tension_passages"])
        }
        if pid in pids:
            domino_chains.append({
                "chain_id": ch["chain_id"],
                "title": _pick_lang(ch["title"], lg),
            })

    doctrines = []
    if os.path.exists(ST_SYSTEM_PATH):
        try:
            sysdoc = _load_json(ST_SYSTEM_PATH)
            for did, d in (sysdoc.get("doctrines") or {}).items():
                is_anchor = any(int(ap.get("passage_id") or 0) == pid for ap in (d.get("anchor_passages") or []))
                is_oia = any(int(pr.get("passage_id") or 0) == pid for pr in (d.get("inductive_oia_propositions") or []))
                if is_anchor or is_oia:
                    doctrines.append({
                        "doctrine_id": did,
                        "locus": d.get("locus") or "",
                        "title": _pick_lang(d.get("title"), lg),
                        "role": "anchor" if is_anchor else "oia_evidence",
                    })
        except Exception:
            doctrines = []

    return {
        "lang": lg,
        "passage_id": pid,
        "doctrines": doctrines,
        "motifs": motifs,
        "tensions": tensions,
        "domino_chains": domino_chains,
    }


# ── BST7 (T3249): Bottom-Up Interlocking Systematic Theology Derivation APIs ──

ST_SYSTEM_PATH = os.path.join(DATA_DIR, "st_system.json")
ST_GROWTH_PATH = os.path.join(DATA_DIR, "st_growth_log.json")


@router.get("/api/st/system")
def st_get_system(lang: str = Query("zh-HK")):
    lg = _norm_lang(lang)
    doc = _load_json(ST_SYSTEM_PATH)
    doctrines_map = doc.get("doctrines") or {}

    loci_out = []
    for loc in doc.get("loci") or []:
        d_cards = []
        for did in loc.get("doctrine_ids") or []:
            d = doctrines_map.get(did)
            if not d:
                continue
            d_cards.append({
                "doctrine_id": did,
                "tier": d["tier"],
                "subject": d["subject"],
                "title": _pick_lang(d["title"], lg),
                "statement": _pick_lang(d["statement"], lg),
                "requires": d.get("requires") or [],
                "implies": d.get("implies") or [],
                "evidence_stats": d.get("evidence_stats") or {},
                "boundary_count": len(d.get("boundary_constraints") or []),
            })
        loci_out.append({
            "id": loc["id"],
            "order": loc["order"],
            "name": _pick_lang(loc["name"], lg),
            "scope": _pick_lang(loc["scope"], lg),
            "doctrine_count": loc["doctrine_count"],
            "pillar_count": loc["pillar_count"],
            "derived_count": loc["derived_count"],
            "atomic_propositions_count": loc["atomic_propositions_count"],
            "upstream_loci": loc["upstream_loci"],
            "downstream_loci": loc["downstream_loci"],
            "doctrines": d_cards,
        })

    coupling = [
        {
            "from": e["from"],
            "to": e["to"],
            "rel": e["rel"],
            "label": e[lg],
        }
        for e in (doc.get("locus_coupling_edges") or [])
    ]

    growth = None
    if os.path.exists(ST_GROWTH_PATH):
        try:
            gdoc = _load_json(ST_GROWTH_PATH)
            gl = gdoc.get("latest") or {}
            growth = {
                "updated_at": gdoc.get("updated_at"),
                "policy": "one_way_upward_only",
                "analyzed_passages": gl.get("analyzed_passages", 0),
                "total_passages": gl.get("total_passages", 0),
                "atomic_propositions": gl.get("atomic_propositions", 0),
                "delta_passages": gl.get("delta_passages", 0),
                "delta_propositions": gl.get("delta_propositions", 0),
                "recent_deposits": [
                    {
                        "passage_id": x["passage_id"],
                        "ref": x["ref_en"] if lg == "en" else x["ref_zh"],
                        "created_at": x["created_at"],
                        "study_hash": x["study_hash"],
                    }
                    for x in (gdoc.get("recent_oia_deposits") or [])[:5]
                ],
            }
        except Exception:
            growth = None

    return {
        "lang": lg,
        "generated_at": doc.get("generated_at"),
        "growth": growth,
        "policy": (
            "Bottom-up interlocking Systematic Theology derived from original words, cross-book allusions/xrefs, and verified OIA propositions."
            if lg == "en"
            else "由 Bibleome 底層（原文詞根＋跨卷圖譜＋歸納式 OIA 原子命題）向上推演之環環相扣系統神學架構。"
        ),
        "stats": doc.get("stats"),
        "locus_coupling_edges": coupling,
        "loci": loci_out,
    }


@router.get("/api/st/doctrine/{doctrine_id}")
def st_get_doctrine(doctrine_id: str, lang: str = Query("zh-HK")):
    lg = _norm_lang(lang)
    doc = _load_json(ST_SYSTEM_PATH)
    doctrines = doc.get("doctrines") or {}
    d = doctrines.get(doctrine_id)
    if not d:
        raise HTTPException(404, f"Unknown doctrine_id: {doctrine_id}")

    def _ref_card(did: str) -> dict | None:
        x = doctrines.get(did)
        if not x:
            return None
        return {
            "doctrine_id": did,
            "locus": x["locus"],
            "tier": x["tier"],
            "title": _pick_lang(x["title"], lg),
        }

    anchors = []
    for n in d.get("anchor_passages") or []:
        # Prefer propositions matching requested lang, fallback to available
        props_all = n.get("oia_propositions") or []
        props_lg = [p for p in props_all if p.get("lang") == lg] or props_all
        anchors.append({
            "passage_id": n["passage_id"],
            "b": n["b"], "c": n["c"], "v_start": n["v_start"], "v_end": n["v_end"],
            "ref": n["ref_en"] if lg == "en" else n["ref_zh"],
            "xref_in_count": n["xref_in_count"],
            "has_verified_oia": n["has_verified_oia"],
            "oia_propositions": props_lg[:3],
            "study_hash": n["study_hash"],
        })

    edges = [
        {
            "from_pid": e["from_pid"],
            "to_pid": e["to_pid"],
            "from_ref": e["from_ref_en"] if lg == "en" else e["from_ref_zh"],
            "to_ref": e["to_ref_en"] if lg == "en" else e["to_ref_zh"],
            "allusion_weight": e["allusion_weight"],
            "xref_votes": e["xref_votes"],
            "edge_type": e["edge_type"],
        }
        for e in (d.get("canonical_edges") or [])
    ]

    ind_all = d.get("inductive_oia_propositions") or []
    ind_lg = [p for p in ind_all if p.get("lang") == lg] or ind_all
    inductive = [
        {
            "prop_id": p["prop_id"],
            "passage_id": p["passage_id"],
            "lang": p["lang"],
            "epoch": p["epoch"],
            "role": p["role"],
            "ref": p["ref_en"] if lg == "en" else p["ref_zh"],
            "text": p["text"],
            "xref_weight": p["xref_weight"],
            "study_hash": p["study_hash"],
        }
        for p in ind_lg[:10]
    ]

    boundaries = [
        {
            "issue_id": b["issue_id"],
            "title": _pick_lang(b["title"], lg),
            "involved_traditions": b["involved_traditions"],
        }
        for b in (d.get("boundary_constraints") or [])
    ]

    return {
        "lang": lg,
        "doctrine_id": d["doctrine_id"],
        "locus": d["locus"],
        "tier": d["tier"],
        "subject": d["subject"],
        "title": _pick_lang(d["title"], lg),
        "statement": _pick_lang(d["statement"], lg),
        "derivation_logic": _pick_lang(d["derivation_logic"], lg),
        "requires": [c for c in (_ref_card(x) for x in d.get("requires") or []) if c],
        "implies": [c for c in (_ref_card(x) for x in d.get("implies") or []) if c],
        "strongs_roots": d.get("strongs_roots") or [],
        "anchor_passages": anchors,
        "canonical_edges": edges,
        "inductive_oia_propositions": inductive,
        "boundary_constraints": boundaries,
        "evidence_stats": d.get("evidence_stats") or {},
    }


@router.get("/api/st/propositions")
def st_query_propositions(
    lang: str = Query("zh-HK"),
    locus: str | None = Query(None),
    subject: str | None = Query(None),
    epoch: str | None = Query(None),
    role: str | None = Query(None),
    limit: int = Query(30, ge=1, le=100),
):
    import pymysql
    lg = _norm_lang(lang)
    import app as _bapp
    conn = _bapp.db()
    try:
        where = ["p.is_active = 1", "p.lang = %s"]
        params: list[Any] = [lg]
        if locus:
            where.append("p.locus_id = %s")
            params.append(locus)
        if subject:
            where.append("p.subject = %s")
            params.append(subject)
        if epoch:
            where.append("p.epoch = %s")
            params.append(epoch)
        if role:
            where.append("p.consistency_role = %s")
            params.append(role.upper())
        params.append(limit)
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(
                f"""
                SELECT p.prop_id, p.passage_id, p.book_no, p.chapter, p.v_start, p.v_end,
                       p.epoch, p.source_kind, p.subject, p.locus_id, p.predicate_text,
                       p.strongs_json, p.xref_weight, p.consistency_role,
                       b.name_zh, b.name_en
                FROM st_propositions p
                JOIN books b ON b.book_no = p.book_no
                WHERE {' AND '.join(where)}
                ORDER BY p.xref_weight DESC, p.prop_id DESC
                LIMIT %s
                """,
                tuple(params),
            )
            rows = cur.fetchall()
    finally:
        conn.close()

    items = []
    for r in rows:
        bk = r["name_en"] if lg == "en" else r["name_zh"]
        items.append({
            "prop_id": int(r["prop_id"]),
            "passage_id": int(r["passage_id"]),
            "ref": f"{bk} {r['chapter']}:{r['v_start']}-{r['v_end']}",
            "epoch": r["epoch"],
            "source_kind": r["source_kind"],
            "subject": r["subject"],
            "locus_id": r["locus_id"],
            "role": r["consistency_role"],
            "text": r["predicate_text"],
            "strongs": json.loads(r["strongs_json"]) if isinstance(r["strongs_json"], str) else r["strongs_json"],
            "xref_weight": int(r["xref_weight"]),
            "study_hash": f"#/study/{r['book_no']}/{r['chapter']}?v={r['v_start']}",
        })
    return {"lang": lg, "count": len(items), "propositions": items}
