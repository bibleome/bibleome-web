"""Study Architecture Extensions for Bibleome API (Items 2, 3a, 3b, 3c — 0% GPU, Read-Only).

Implements:
  - Item 2  : Narrative vs Discourse O-layer split + Mechanical Layout syntactic indentation
  - Item 3a : 4-Ring Concentric Cross-Reference distance grading (Same Book -> Same Author -> Same Testament -> Cross-Testament)
  - Item 3b : 66-Book Horizontal Survey, Proportion Emphasis & Bookends Synthesis API (/api/books/survey, /api/book/{book}/survey)
  - Item 3c : Character Lifecycle Arc (Early/Mid/Late), Alias Unification & Homonym Disambiguation API (/api/characters/search, /api/character/{node_id}/arc)
"""
from __future__ import annotations
import json

import json
import re
import statistics
from typing import Any, Callable

from fastapi import APIRouter, HTTPException, Query

# ── Item 2: Narrative vs Discourse Split & Mechanical Layout ──

DISCOURSE_BOOKS: frozenset[int] = frozenset({
    3, 5, 20, 21, 23, 24, 25, 26, 28, 29, 30, 31, 33, 34, 35, 36, 37, 38, 39,
    45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65,
})

_ZH_CONNECTORS: tuple[tuple[str, str, int, re.Pattern[str]], ...] = (
    ("inferential", "推論", 1, re.compile(r"^(所以|因此|故此|這樣看來|為此|於是)")),
    ("causal",      "因果", 1, re.compile(r"^(因為|因|既然|既|由於)")),
    ("contrast",    "轉折", 1, re.compile(r"^(但是|但|然而|卻|惟獨|唯獨|可是|不過|反而|倒要|免得)")),
    ("conditional", "條件", 1, re.compile(r"^(若|倘若|如果|若是|凡|只要|除非|無論)")),
    ("purpose",     "目的", 2, re.compile(r"^(好叫|以致|使|免得|叫你們|為要|好使)")),
    ("additive",    "並列", 1, re.compile(r"^(並且|而且|又|並|連|也|況且|何況)")),
)

_EN_CONNECTORS: tuple[tuple[str, str, int, re.Pattern[str]], ...] = (
    ("inferential", "Inferential", 1, re.compile(r"^(therefore|thus|consequently|so then|hence)\b", re.I)),
    ("causal",      "Causal",      1, re.compile(r"^(for|because|since)\b", re.I)),
    ("contrast",    "Contrast",    1, re.compile(r"^(but|yet|however|nevertheless|rather|instead|still)\b", re.I)),
    ("conditional", "Conditional", 1, re.compile(r"^(if|unless|whoever|whatever|whenever)\b", re.I)),
    ("purpose",     "Purpose",     2, re.compile(r"^(so that|in order that|lest|that)\b", re.I)),
    ("additive",    "Additive",    1, re.compile(r"^(and|also|moreover|furthermore|nor)\b", re.I)),
)


def classify_study_track(book_no: int, genre: str | None = None) -> str:
    g = (genre or "").lower()
    if g in ("epistle", "law", "wisdom", "prophecy", "discourse"):
        return "discourse"
    if book_no in DISCOURSE_BOOKS:
        return "discourse"
    return "narrative"


def build_mechanical_layout(verses: list[dict[str, Any]], lang: str = "zh-HK") -> list[dict[str, Any]]:
    """Deterministically break verses into indented clause lines with typed logical connectors (0% GPU)."""
    is_en = (lang or "").lower().startswith("en")
    conns = _EN_CONNECTORS if is_en else _ZH_CONNECTORS
    lines: list[dict[str, Any]] = []
    for vobj in verses[:24]:
        vno = int(vobj.get("v") or 0)
        raw = str(vobj.get("text") or "").strip()
        if not raw:
            continue
        if is_en:
            # Split at strong clause punctuation while keeping punctuation attached
            clauses = [c.strip() for c in re.split(r"(?<=[,;:.?!])\s+", raw) if c.strip()]
        else:
            raw_clean = raw.replace(" ", "")
            clauses = [c.strip() for c in re.split(r"(?<=[，；：。？！])", raw_clean) if c.strip()]
        for idx, cl in enumerate(clauses):
            kind = "main"
            label = ""
            indent = 0 if idx == 0 else 1
            conn_tok = ""
            for c_kind, c_lbl, c_ind, pat in conns:
                m = pat.match(cl)
                if m:
                    kind = c_kind
                    label = c_lbl
                    indent = c_ind
                    conn_tok = m.group(0)
                    break
            lines.append({
                "v": vno if idx == 0 else None,
                "indent": indent,
                "kind": kind,
                "label": label,
                "connector": conn_tok,
                "text": cl,
            })
    return lines


# ── Item 3a: 4-Ring Concentric Cross-Reference Classifier ──

_AUTHOR_CORPORA: tuple[frozenset[int], ...] = (
    frozenset({1, 2, 3, 4, 5}),                         # Pentateuch
    frozenset({9, 10, 11, 12}),                         # Samuel-Kings
    frozenset({13, 14, 15, 16}),                        # Chronicles-Ezra-Nehemiah
    frozenset({20, 21, 22}),                            # Solomonic Wisdom
    frozenset({24, 25}),                                # Jeremiah-Lamentations
    frozenset({42, 44}),                                # Luke-Acts
    frozenset({45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57}),  # Pauline Corpus
    frozenset({43, 62, 63, 64, 66}),                    # Johannine Corpus
    frozenset({60, 61}),                                # Petrine Corpus
)

_RING_LABELS = {
    1: {"zh-HK": "同卷",     "en": "Same Book"},
    2: {"zh-HK": "同作者群", "en": "Same Author"},
    3: {"zh-HK": "同約",     "en": "Same Testament"},
    4: {"zh-HK": "跨約",     "en": "Cross-Testament"},
}


def concentric_ring_meta(from_b: int, to_b: int, lang: str = "zh-HK") -> dict[str, Any]:
    lkey = "en" if (lang or "").lower().startswith("en") else "zh-HK"
    if from_b == to_b:
        ring = 1
    elif any(from_b in grp and to_b in grp for grp in _AUTHOR_CORPORA):
        ring = 2
    elif (from_b <= 39) == (to_b <= 39):
        ring = 3
    else:
        ring = 4
    return {"ring": ring, "ring_label": _RING_LABELS[ring][lkey]}


def sort_and_tag_anchors(anchors: list[dict[str, Any]], from_b: int, lang: str = "zh-HK") -> list[dict[str, Any]]:
    out = []
    for a in anchors:
        item = dict(a)
        meta = concentric_ring_meta(from_b, int(item.get("b") or 0), lang=lang)
        item.update(meta)
        out.append(item)
    out.sort(key=lambda x: (
        int(x.get("ring") or 4),
        0 if x.get("level") == "triple" else 1,
        -float(x.get("cos") or 0.0),
    ))
    return out


# ── Item 3b & 3c: FastAPI Router (Book Survey + Character Lifecycle Arc) ──

_STOP_SURVEY = (
    "H853", "H834", "H3588", "H3808", "H5921", "H413", "H4480", "H3605",
    "H1961", "H559", "H1121", "H3068", "H430", "H2088", "H1931", "H1992",
    "G3588", "G2532", "G1161", "G1722", "G1519", "G846", "G1510", "G3754",
    "G3756", "G3361", "G1063", "G3767", "G235", "G3739", "G1473", "G4771",
    "G3004", "G2036", "G1096", "G2192",
)

# High-collision biblical homonym stems for proactive disambiguation
HOMONYM_GROUPS: tuple[dict[str, Any], ...] = (
    {"key": "zechariah", "zh": "撒迦利亞", "en": "Zechariah"},
    {"key": "judas",     "zh": "猶大",     "en": "Judas / Judah"},
    {"key": "mary",      "zh": "馬利亞",   "en": "Mary"},
    {"key": "james",     "zh": "雅各",     "en": "James / Jacob"},
    {"key": "simon",     "zh": "西門",     "en": "Simon"},
    {"key": "john",      "zh": "約翰",     "en": "John"},
    {"key": "herod",     "zh": "希律",     "en": "Herod"},
    {"key": "joseph",    "zh": "約瑟",     "en": "Joseph"},
    {"key": "saul",      "zh": "掃羅",     "en": "Saul"},
)


def create_study_arch_router(
    q_fn: Callable[..., Any],
    cur_lang_fn: Callable[[], str],
    book_name_fn: Callable[[int], str],
    zh_of_strong_fn: Callable[[str], Any],
    en_of_strong_fn: Callable[[str], Any],
) -> APIRouter:
    router = APIRouter()

    @router.get("/api/books/survey", summary="66-Book Horizontal Survey Index (0% GPU)")
    def api_books_survey():
        lang = cur_lang_fn()
        b_rows = q_fn("SELECT book_no, osis, name_en, name_zh, testament, genre FROM books ORDER BY book_no")
        p_stats = {
            int(r[0]): {"chapters": int(r[1]), "passages": int(r[2]), "verses": int(r[3])}
            for r in q_fn(
                "SELECT book_no, COUNT(DISTINCT chapter), COUNT(*), COALESCE(SUM(n_verses),0) FROM passages WHERE method='algo3' GROUP BY book_no"
            )
        }
        ai_stats = {
            (int(r[0]), str(r[1])): int(r[2])
            for r in q_fn(
                """SELECT p.book_no, a.lang, COUNT(DISTINCT a.passage_id)
                   FROM passage_ai a JOIN passages p ON p.passage_id=a.passage_id
                   WHERE p.method='algo3' AND a.citations_ok=1 AND a.retired=0 AND a.prompt_ver>=6
                   GROUP BY p.book_no, a.lang"""
            )
        }
        books_out = []
        for bno, osis, nen, nzh, test, gen in b_rows:
            bno = int(bno)
            st = p_stats.get(bno, {"chapters": 0, "passages": 0, "verses": 0})
            oia_zh = ai_stats.get((bno, "zh-HK"), 0)
            oia_en = ai_stats.get((bno, "en"), 0)
            books_out.append({
                "book_no": bno,
                "osis": osis,
                "name": nen if lang == "en" else nzh,
                "name_en": nen,
                "name_zh": nzh,
                "testament": test,
                "genre": gen,
                "study_track": classify_study_track(bno, gen),
                "chapters": st["chapters"],
                "verses": st["verses"],
                "passages": st["passages"],
                "oia_ready": oia_en if lang == "en" else oia_zh,
                "oia_ready_zh": oia_zh,
                "oia_ready_en": oia_en,
            })
        return {"lang": lang, "total_books": len(books_out), "books": books_out}

    @router.get("/api/book/{book}/survey", summary="Single-Book Horizontal Structure, Proportion Heatmap & Bookends")
    def api_book_survey(book: str):
        lang = cur_lang_fn()
        if book.isdigit():
            brow = q_fn("SELECT book_no, osis, name_en, name_zh, testament, genre FROM books WHERE book_no=%s", (int(book),), True)
        else:
            brow = q_fn("SELECT book_no, osis, name_en, name_zh, testament, genre FROM books WHERE LOWER(osis)=LOWER(%s) OR LOWER(name_en)=LOWER(%s) LIMIT 1", (book, book), True)
        if not brow:
            raise HTTPException(404, f"Book not found: {book}")
        bno, osis, nen, nzh, test, gen = int(brow[0]), brow[1], brow[2], brow[3], brow[4], brow[5]

        # Passages + latest valid AI summary for requested lang
        prows = q_fn(
            """SELECT p.passage_id, p.chapter, p.v_start, p.v_end, p.n_verses, p.title_zh, p.title_en, p.title_auto, p.principle
               FROM passages p WHERE p.method='algo3' AND p.book_no=%s ORDER BY p.chapter, p.v_start""",
            (bno,),
        )
        ai_rows = q_fn(
            """SELECT a.passage_id, a.content, a.prompt_ver
               FROM passage_ai a JOIN passages p ON p.passage_id=a.passage_id
               WHERE p.method='algo3' AND p.book_no=%s AND a.lang=%s AND a.citations_ok=1 AND a.retired=0 AND a.prompt_ver>=6
               ORDER BY a.prompt_ver ASC""",
            (bno, lang),
        )
        ai_map: dict[int, dict[str, Any]] = {}
        for pid, raw_c, pver in ai_rows:
            try:
                cj = json.loads(raw_c) if isinstance(raw_c, str) else raw_c
            except Exception:
                cj = {}
            if isinstance(cj, dict):
                meta = cj.get("meta") or {}
                ins = cj.get("insight")
                ins_hl = ins.get("headline") if isinstance(ins, dict) else (ins[:90] if isinstance(ins, str) else "")
                ai_map[int(pid)] = {
                    "title": meta.get("title") or "",
                    "principle": meta.get("principle") or "",
                    "genre_frame": meta.get("genre_frame") or "",
                    "craft_moves_used": meta.get("craft_moves_used") or [],
                    "insight_headline": ins_hl or "",
                    "prompt_ver": int(pver),
                }

        ch_map: dict[int, list[dict[str, Any]]] = {}
        ch_verses: dict[int, int] = {}
        all_passages: list[dict[str, Any]] = []
        for pid, cno, vs, ve, nv, tzh, ten, tauto, prin in prows:
            pid, cno, vs, ve, nv = int(pid), int(cno), int(vs), int(ve), int(nv)
            ai = ai_map.get(pid)
            title = (
                (ai["title"] if ai and ai["title"] else (ten or ""))
                if lang == "en"
                else (ai["title"] if ai and ai["title"] else (tzh or tauto or ""))
            )
            p_item = {
                "passage_id": pid,
                "chapter": cno,
                "v_start": vs,
                "v_end": ve,
                "n_verses": nv,
                "ref": f"{nen if lang == 'en' else nzh} {cno}:{vs}-{ve}" if vs != ve else f"{nen if lang == 'en' else nzh} {cno}:{vs}",
                "title": title,
                "principle": (ai["principle"] if ai and ai["principle"] else ("" if lang == "en" else (prin or ""))),
                "insight_headline": ai["insight_headline"] if ai else "",
                "craft_moves_used": ai["craft_moves_used"] if ai else [],
                "has_ai": bool(ai),
            }
            ch_map.setdefault(cno, []).append(p_item)
            ch_verses[cno] = ch_verses.get(cno, 0) + nv
            all_passages.append(p_item)

        tot_verses = sum(ch_verses.values()) or 1
        med_v = statistics.median(ch_verses.values()) if ch_verses else 0
        chapters_out = []
        for cno in sorted(ch_map.keys()):
            vc = ch_verses[cno]
            chapters_out.append({
                "chapter": cno,
                "verses": vc,
                "pct": round(100.0 * vc / tot_verses, 1),
                "is_proportion_spike": bool(med_v >= 8 and vc >= med_v * 1.45),
                "passages": ch_map[cno],
                "oia_ready": sum(1 for x in ch_map[cno] if x["has_ai"]),
            })

        # Top repeated book-wide non-stop roots (0% GPU)
        top_roots = []
        for st, cnt in q_fn(
            """SELECT strong_no, COUNT(*) n FROM words
               WHERE book_no=%s AND strong_no IS NOT NULL AND strong_no NOT IN %s
               GROUP BY strong_no ORDER BY n DESC LIMIT 10""",
            (bno, _STOP_SURVEY),
        ):
            g = en_of_strong_fn(st) if lang == "en" else (zh_of_strong_fn(st) or en_of_strong_fn(st))
            top_roots.append({"strong": st, "count": int(cnt), "gloss": g or ""})

        # Bookends opening vs closing synthesis pair
        bookends = {
            "opening": all_passages[0] if all_passages else None,
            "closing": all_passages[-1] if len(all_passages) > 1 else None,
        }

        return {
            "lang": lang,
            "book_no": bno,
            "osis": osis,
            "name": nen if lang == "en" else nzh,
            "name_en": nen,
            "name_zh": nzh,
            "testament": test,
            "genre": gen,
            "study_track": classify_study_track(bno, gen),
            "total_chapters": len(chapters_out),
            "total_verses": tot_verses,
            "total_passages": len(all_passages),
            "oia_ready": len(ai_map),
            "median_chapter_verses": round(float(med_v), 1),
            "bookends": bookends,
            "top_roots": top_roots,
            "chapters": chapters_out,
        }

    @router.get("/api/characters/search", summary="Search Biblical Characters with Homonym & Alias Metadata")
    def api_characters_search(q: str = Query("", max_length=60), limit: int = Query(36, ge=1, le=80)):
        lang = cur_lang_fn()
        term = (q or "").strip()
        if term:
            like = f"%{term}%"
            rows = q_fn(
                """SELECT node_id, canonical_zh, canonical_en, aliases_zh, aliases_en, era_en,
                          brief_zh, brief_en, mention_count, book_count, first_b, first_c, first_v
                   FROM kg_nodes
                   WHERE kind='person' AND (
                     canonical_zh LIKE %s OR canonical_en LIKE %s OR aliases_zh LIKE %s OR aliases_en LIKE %s
                   )
                   ORDER BY mention_count DESC LIMIT %s""",
                (like, like, like, like, limit),
            )
        else:
            rows = q_fn(
                """SELECT node_id, canonical_zh, canonical_en, aliases_zh, aliases_en, era_en,
                          brief_zh, brief_en, mention_count, book_count, first_b, first_c, first_v
                   FROM kg_nodes
                   WHERE kind='person' AND mention_count >= 15
                   ORDER BY mention_count DESC LIMIT %s""",
                (limit,),
            )
        items = []
        for r in rows:
            fb, fc, fv = r[10], r[11], r[12]
            first_ref = f"{book_name_fn(int(fb))} {fc}:{fv}" if fb and fc else ""
            items.append({
                "node_id": r[0],
                "name": (r[2] or r[1]) if lang == "en" else (r[1] or r[2]),
                "name_zh": r[1] or "",
                "name_en": r[2] or "",
                "aliases_zh": r[3] or "",
                "aliases_en": r[4] or "",
                "era": r[5] or "",
                "brief": (r[7] or r[6] or "") if lang == "en" else (r[6] or r[7] or ""),
                "mentions": int(r[8] or 0),
                "books": int(r[9] or 0),
                "first_ref": first_ref,
            })
        return {"lang": lang, "query": term, "homonym_chips": HOMONYM_GROUPS, "characters": items}

    @router.get("/api/character/{node_id}/arc", summary="Character Lifecycle Arc, Homonym Disambiguation & Relations")
    def api_character_arc(node_id: str):
        lang = cur_lang_fn()
        row = q_fn(
            """SELECT node_id, canonical_zh, canonical_en, aliases_zh, aliases_en, era_en,
                      brief_zh, brief_en, mention_count, book_count, ot_mentions, nt_mentions,
                      first_b, first_c, first_v, strong_nos
               FROM kg_nodes WHERE node_id=%s AND kind='person' LIMIT 1""",
            (node_id,), True,
        )
        if not row:
            raise HTTPException(404, f"Character not found: {node_id}")
        nid, czh, cen, azh, aen, era, bzh, ben, mcnt, bcnt, otm, ntm, fb, fc, fv, snos = row

        # Homonym siblings (other distinct person nodes sharing base first token in EN or ZH)
        base_en = re.split(r"[\s(,/]", (cen or "").strip())[0]
        base_zh = re.split(r"[\s(（,/]", (czh or "").strip())[0]
        homonyms = []
        if len(base_en) >= 3 or len(base_zh) >= 2:
            hrows = q_fn(
                """SELECT node_id, canonical_zh, canonical_en, brief_zh, brief_en, mention_count
                   FROM kg_nodes
                   WHERE kind='person' AND node_id != %s
                     AND (canonical_en LIKE %s OR canonical_zh LIKE %s)
                   ORDER BY mention_count DESC LIMIT 10""",
                (nid, f"{base_en}%", f"{base_zh}%"),
            )
            for hr in hrows:
                homonyms.append({
                    "node_id": hr[0],
                    "name": (hr[2] or hr[1]) if lang == "en" else (hr[1] or hr[2]),
                    "brief": (hr[4] or hr[3] or "") if lang == "en" else (hr[3] or hr[4] or ""),
                    "mentions": int(hr[5] or 0),
                })

        # Relationships from kg_edges
        erows = q_fn(
            """SELECT e.rel_type, e.from_id, e.to_id, n.node_id, n.canonical_zh, n.canonical_en, n.kind
               FROM kg_edges e
               JOIN kg_nodes n ON n.node_id = IF(e.from_id=%s, e.to_id, e.from_id)
               WHERE e.from_id=%s OR e.to_id=%s
               ORDER BY e.weight_score DESC LIMIT 20""",
            (nid, nid, nid),
        )
        relations = []
        seen_rel = set()
        for rtype, fid, tid, other_id, ozh, oen, okind in erows:
            key = (rtype, other_id)
            if key in seen_rel:
                continue
            seen_rel.add(key)
            relations.append({
                "rel_type": rtype,
                "direction": "out" if fid == nid else "in",
                "node_id": other_id,
                "kind": okind,
                "name": (oen or ozh) if lang == "en" else (ozh or oen),
            })

        # Chronological chapter-by-chapter appearance arc grouped into Early / Mid / Late stages
        mrows = q_fn(
            """SELECT b, c, COUNT(*) n, MIN(v) v0, MAX(v) v1, MIN(passage_id) pid
               FROM kg_mentions WHERE node_id=%s
               GROUP BY b, c ORDER BY b, c""",
            (nid,),
        )
        total_stops = len(mrows)
        book_dist: dict[int, int] = {}
        timeline = []
        for idx, (mb, mc, mn, mv0, mv1, mpid) in enumerate(mrows):
            mb, mc, mn, mv0, mv1 = int(mb), int(mc), int(mn), int(mv0), int(mv1)
            book_dist[mb] = book_dist.get(mb, 0) + mn
            if total_stops <= 3:
                stage = "core"
            else:
                frac = idx / max(1, total_stops - 1)
                stage = "early" if frac < 0.34 else ("mid" if frac < 0.67 else "late")
            timeline.append({
                "book_no": mb,
                "book_name": book_name_fn(mb),
                "chapter": mc,
                "v_start": mv0,
                "v_end": mv1,
                "mentions": mn,
                "passage_id": int(mpid) if mpid else None,
                "stage": stage,
            })

        by_book = [
            {"book_no": bno, "book_name": book_name_fn(bno), "mentions": cnt}
            for bno, cnt in sorted(book_dist.items())
        ]

        return {
            "lang": lang,
            "node_id": nid,
            "name": (cen or czh) if lang == "en" else (czh or cen),
            "name_zh": czh or "",
            "name_en": cen or "",
            "aliases_zh": azh or "",
            "aliases_en": aen or "",
            "era": era or "",
            "brief": (ben or bzh or "") if lang == "en" else (bzh or ben or ""),
            "mentions": int(mcnt or 0),
            "books": int(bcnt or 0),
            "ot_mentions": int(otm or 0),
            "nt_mentions": int(ntm or 0),
            "first_ref": f"{book_name_fn(int(fb))} {fc}:{fv}" if fb and fc else "",
            "strong_nos": snos or "",
            "homonyms": homonyms,
            "relations": relations,
            "by_book": by_book,
            "timeline": timeline,
        }


    # ── Project 166: Historical Realia & 6-Culture Codes (0% GPU, read-only) ──
    _REALIA_MEM = {"rows": None}

    def _infer_era(b: int, c: int) -> str:
        if b == 1:
            return "primeval" if c <= 11 else "patriarchs"
        if b in (2, 3, 4, 5):
            return "exodus_wilderness"
        if b in (6, 7, 8):
            return "conquest_judges"
        if b in (9, 10, 11, 12, 13, 14, 23, 28, 29, 30, 31, 32, 33, 34, 35, 36):
            return "monarchy"
        if b in (15, 16, 17, 37, 38, 39):
            return "post_exilic"
        if b in (18, 19, 20, 21, 22):
            return "wisdom"
        if b in (24, 25, 26, 27):
            return "exile"
        if 40 <= b <= 43:
            return "gospels"
        if 44 <= b <= 65:
            return "acts_epistles"
        return "revelation"

    @router.get(
        "/api/passage/{pid}/realia",
        summary="Historical realia, inscriptions, anti-myth guards, and 6-culture codes for a passage (0% GPU)",
        description="Read-only deterministic lookup against bibleome.historical_realia matched by exact verse reference, Strong's x era, or book dossier. Strictly separated from Pure-O observation.",
    )
    def passage_realia(pid: int, lang: str = Query("zh-HK"), limit: int = Query(3, ge=1, le=5)):
        prow = q_fn(
            "SELECT book_no, chapter, v_start, v_end FROM passages WHERE passage_id=%s LIMIT 1",
            (pid,), True,
        )
        if not prow:
            return {"passage_id": pid, "lang": lang, "items": []}
        b, c, vs, ve = int(prow[0]), int(prow[1]), int(prow[2]), int(prow[3])
        era = _infer_era(b, c)
        wrows = q_fn(
            "SELECT DISTINCT strong_no FROM words WHERE book_no=%s AND chapter=%s AND verse BETWEEN %s AND %s AND strong_no IS NOT NULL AND strong_no != ''",
            (b, c, vs, ve),
        ) or []
        p_strongs = {str(r[0]).strip() for r in wrows if r and r[0]}

        if _REALIA_MEM["rows"] is None:
            raw = q_fn(
                "SELECT atom_id, category, culture_sphere, title_en, title_zh, triggers_json, priority, "
                "material_fact_en, material_fact_zh, shared_vs_contrast_en, shared_vs_contrast_zh, "
                "modern_misreading_trap_en, modern_misreading_trap_zh, social_mechanism_en, social_mechanism_zh, "
                "consensus_tier, provenance_json, image_url, image_credit "
                "FROM historical_realia WHERE status='active'"
            ) or []
            parsed = []
            for r in raw:
                try:
                    trig = json.loads(r[5]) if isinstance(r[5], str) else (r[5] or {})
                except Exception:
                    trig = {}
                try:
                    prov = json.loads(r[16]) if isinstance(r[16], str) else (r[16] or {})
                except Exception:
                    prov = {}
                parsed.append((r, trig, prov))
            _REALIA_MEM["rows"] = parsed

        is_en = str(lang or "").lower().startswith("en")
        scored = []
        for r, trig, prov in _REALIA_MEM["rows"]:
            refs = trig.get("refs") or []
            strongs = set(trig.get("strongs") or [])
            eras = set(trig.get("eras") or [])
            books = set(int(x) for x in (trig.get("books") or []))

            ref_hit = any(
                int(rf.get("b") or 0) == b and int(rf.get("c") or 0) == c
                and int(rf.get("v_start") or 1) <= ve and int(rf.get("v_end") or rf.get("v_start") or 1) >= vs
                for rf in refs
            )
            strong_hit = bool(
                strongs and (p_strongs & strongs)
                and ((not eras) or (era in eras))
                and ((not books) or (b in books))
            )
            book_only = bool(books and (b in books) and not strongs and not refs)
            if not (ref_hit or strong_hit or book_only):
                continue
            sc = (120 if ref_hit else 0) + (50 if strong_hit else 0) + (15 if book_only else 0) + int(r[6] or 50)
            if r[1] == "anti_myth" and ref_hit:
                sc += 40
            scored.append((sc, r, prov))

        scored.sort(key=lambda x: (-x[0], str(x[1][0])))
        items = []
        for _, r, prov in scored[:limit]:
            items.append({
                "atom_id": r[0],
                "category": r[1],
                "culture_sphere": r[2],
                "title": r[3] if is_en else r[4],
                "material_fact": r[7] if is_en else r[8],
                "shared_vs_contrast": (r[9] if is_en else r[10]) or "",
                "modern_misreading_trap": r[11] if is_en else r[12],
                "social_mechanism": r[13] if is_en else r[14],
                "consensus_tier": r[15],
                "provenance": prov,
                "image_url": r[17] or "",
                "image_credit": r[18] or "",
            })
        return {"passage_id": pid, "lang": lang, "era": era, "total": len(items), "items": items}

    return router
