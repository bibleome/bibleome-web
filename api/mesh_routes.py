"""Project 158 (BM3): Read-Only Bilingual 4-Way Knowledge Mesh API (Time x People x Places x Events).

Mounted in /var/www/bibleome.com/api/app.py on 127.0.0.1:8110.
Zero GPU, pure MySQL + dynamic chrono_solver year inheritance, 100% English OpenAPI spec, zero CJK in EN.
"""

from __future__ import annotations

from typing import Any

import pymysql
from fastapi import APIRouter, Query

from chrono_solver import apply_model_selection, format_span
from timeline_routes import ERA_META, _ensure_cache as _tl_ensure_cache, _CACHE as _TL_CACHE

router = APIRouter(tags=["4-Way Knowledge Mesh"])

EVENT_TYPE_LABELS: dict[str, dict[str, str]] = {
    "narrative":       {"en": "Event",           "zh": "敘事事件"},
    "miracle":         {"en": "Miracle",         "zh": "神蹟"},
    "battle":          {"en": "Battle",          "zh": "戰役"},
    "covenant":        {"en": "Covenant",        "zh": "立約"},
    "journey":         {"en": "Journey",         "zh": "旅程"},
    "speech":          {"en": "Speech",          "zh": "講論"},
    "prophecy":        {"en": "Prophecy",        "zh": "預言"},
    "teaching":        {"en": "Teaching",        "zh": "教導"},
    "writing_context": {"en": "Writing Context", "zh": "寫作背景"},
}


def _db():
    import app as _bapp
    return _bapp.db()


def _norm_lang(lang: str | None) -> str:
    return "en" if (lang or "").lower().startswith("en") else "zh-HK"


def _solve_tl_event(
    tl_id: str | None,
    lg: str,
    exodus: str = "early_1446",
    monarchy: str = "thiele",
    patriarchs: str = "mt",
    crucifixion: str = "ad30",
) -> dict[str, Any] | None:
    if not tl_id:
        return None
    _tl_ensure_cache()
    ev = next((x for x in _TL_CACHE["events"] if x["event_id"] == tl_id), None)
    if not ev:
        return None
    eff = apply_model_selection(ev, exodus=exodus, monarchy=monarchy, patriarchs=patriarchs, crucifixion=crucifixion)
    is_en = lg == "en"
    return {
        "event_id": ev["event_id"],
        "era": ev["era"],
        "title": ev["title_en"] if is_en else ev["title_zh"],
        "year_start": eff["eff_year_start"],
        "year_end": eff["eff_year_end"],
        "year_label": format_span(eff["eff_year_start"], eff["eff_year_end"], lang=lg, approx=bool(ev["is_approx"])),
    }


def _hydrate_events(
    cur,
    rows: list[dict[str, Any]],
    lg: str,
    exodus: str = "early_1446",
    monarchy: str = "thiele",
    patriarchs: str = "mt",
    crucifixion: str = "ad30",
) -> list[dict[str, Any]]:
    if not rows:
        return []
    _tl_ensure_cache()
    is_en = lg == "en"
    ev_ids = [r["oia_event_id"] for r in rows]
    ph = ",".join(["%s"] * len(ev_ids))
    cur.execute(
        f"""
        SELECT ee.oia_event_id, ee.node_id, ee.entity_type, ee.role,
               n.canonical_en, n.canonical_zh, n.lat, n.lng
        FROM oia_event_entities ee
        JOIN kg_nodes n ON n.node_id = ee.node_id
        WHERE ee.oia_event_id IN ({ph})
        """,
        ev_ids,
    )
    ents_by_ev: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for er in cur.fetchall():
        bucket = ents_by_ev.setdefault(er["oia_event_id"], {"actors": [], "places": []})
        name = (er["canonical_en"] if is_en else (er["canonical_zh"] or er["canonical_en"])) or er["node_id"]
        if er["entity_type"] == "person":
            bucket["actors"].append({"node_id": er["node_id"], "name": name})
        else:
            bucket["places"].append({
                "node_id": er["node_id"],
                "name": name,
                "lat": float(er["lat"]) if er["lat"] is not None else None,
                "lng": float(er["lng"]) if er["lng"] is not None else None,
            })

    books = _TL_CACHE["books"]
    out = []
    for r in rows:
        b_no = int(r["book_no"])
        bk = books.get(b_no) or (f"卷{b_no}", f"Book {b_no}", f"B{b_no}")
        b_label = bk[1] if is_en else bk[0]
        osis = bk[2]
        tl_info = _solve_tl_event(r["timeline_event_id"], lg, exodus, monarchy, patriarchs, crucifixion)
        et_meta = EVENT_TYPE_LABELS.get(r["event_type"], EVENT_TYPE_LABELS["narrative"])
        era_meta = ERA_META.get(r["era"], {})
        ents = ents_by_ev.get(r["oia_event_id"], {"actors": [], "places": []})
        out.append({
            "oia_event_id": r["oia_event_id"],
            "passage_id": int(r["passage_id"]),
            "book_no": b_no,
            "osis": osis,
            "chapter": int(r["chapter"]),
            "v_start": int(r["v_start"]),
            "v_end": int(r["v_end"]),
            "ref_label": f"{b_label} {r['verse_span']}",
            "verse_span": r["verse_span"],
            "event_type": r["event_type"],
            "event_type_label": et_meta["en"] if is_en else et_meta["zh"],
            "era": r["era"],
            "era_label": (era_meta.get("en") if is_en else era_meta.get("zh")) or r["era"],
            "timeline_event_id": r["timeline_event_id"],
            "timeline_title": tl_info["title"] if tl_info else "",
            "year_start": tl_info["year_start"] if tl_info else None,
            "year_label": tl_info["year_label"] if tl_info else ((era_meta.get("en") if is_en else era_meta.get("zh")) or ""),
            "title": r["title_en"] if is_en else r["title_zh"],
            "summary": r["summary_en"] if is_en else r["summary_zh"],
            "confidence": r["confidence"],
            "actors": ents["actors"],
            "places": ents["places"],
        })
    return out


@router.get(
    "/api/mesh/passage/{passage_id}",
    summary="Get 4-Way Knowledge Mesh (Time, People, Places, Events) for an OIA study passage",
    description="Returns the historical timeline anchor, disambiguated TIPNR people and geolocated places, and extracted structured events for any passage_id.",
)
def mesh_for_passage(
    passage_id: int,
    lang: str = Query("zh-HK", description="Response language: `en` or `zh-HK`."),
    exodus: str = Query("early_1446", description="Exodus chronology model."),
    monarchy: str = Query("thiele", description="Monarchy chronology model."),
    patriarchs: str = Query("mt", description="Patriarchs genealogy model."),
    crucifixion: str = Query("ad30", description="Crucifixion year model."),
    include_context: bool = Query(False, description="Include contemporaneous timeline figures plus prior canonical events at the same places/for top actors (for OIA prompt enrichment)."),
):
    _tl_ensure_cache()
    lg = _norm_lang(lang)
    is_en = lg == "en"
    conn = _db()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute("SELECT book_no, chapter, v_start, v_end FROM passages WHERE passage_id=%s", (passage_id,))
            p = cur.fetchone()
            if not p:
                return {"passage_id": passage_id, "lang": lg, "timeline": None, "people": [], "places": [], "events": []}
            b_no, ch, v0, v1 = int(p["book_no"]), int(p["chapter"]), int(p["v_start"]), int(p["v_end"])

            # Direct TIPNR people & places in this passage's exact verse span
            cur.execute(
                """
                SELECT DISTINCT n.node_id, n.kind, n.canonical_en, n.canonical_zh, n.lat, n.lng, n.weight_score
                FROM kg_mentions m
                JOIN kg_nodes n ON n.node_id = m.node_id
                WHERE m.b=%s AND m.c=%s AND m.v BETWEEN %s AND %s
                  AND n.kind IN ('person','place') AND n.status='active'
                ORDER BY n.weight_score DESC
                LIMIT 24
                """,
                (b_no, ch, v0, v1),
            )
            people = []
            places = []
            for r in cur.fetchall():
                name = (r["canonical_en"] if is_en else (r["canonical_zh"] or r["canonical_en"])) or r["node_id"]
                if r["kind"] == "person":
                    people.append({"node_id": r["node_id"], "name": name})
                else:
                    places.append({
                        "node_id": r["node_id"],
                        "name": name,
                        "lat": float(r["lat"]) if r["lat"] is not None else None,
                        "lng": float(r["lng"]) if r["lng"] is not None else None,
                    })

            # Extracted structured events for this passage
            cur.execute(
                "SELECT * FROM oia_events WHERE passage_id=%s ORDER BY v_start, oia_event_id",
                (passage_id,),
            )
            ev_rows = cur.fetchall()
            events = _hydrate_events(cur, ev_rows, lg, exodus, monarchy, patriarchs, crucifixion)

            # Primary timeline link (from oia_mesh_runs or first extracted event)
            cur.execute("SELECT timeline_event_id, era FROM oia_mesh_runs WHERE passage_id=%s", (passage_id,))
            run = cur.fetchone()
            tl_id = (run["timeline_event_id"] if run else None) or (events[0]["timeline_event_id"] if events else None)
            era = (run["era"] if run else None) or (events[0]["era"] if events else None)
            tl_info = _solve_tl_event(tl_id, lg, exodus, monarchy, patriarchs, crucifixion)
            era_meta = ERA_META.get(era, {}) if era else {}

            resp: dict[str, Any] = {
                "passage_id": passage_id,
                "lang": lg,
                "era": era,
                "era_label": (era_meta.get("en") if is_en else era_meta.get("zh")) if era_meta else None,
                "timeline": tl_info,
                "people": people[:12],
                "places": places[:10],
                "events": events,
            }

            if include_context:
                # 1. Contemporaneous kings/prophets/empires from deterministic chrono_events
                contemp: list[dict[str, Any]] = []
                if tl_info:
                    y0, y1 = tl_info["year_start"], tl_info["year_end"]
                    for cev in _TL_CACHE["events"]:
                        if cev["event_id"] == tl_id:
                            continue
                        if cev["track"] not in ("kings", "prophets", "empires"):
                            continue
                        eff = apply_model_selection(cev, exodus=exodus, monarchy=monarchy, patriarchs=patriarchs, crucifixion=crucifixion)
                        if eff["eff_year_start"] <= y1 and eff["eff_year_end"] >= y0:
                            contemp.append({
                                "event_id": cev["event_id"],
                                "track": cev["track"],
                                "title": cev["title_en"] if is_en else cev["title_zh"],
                                "year_label": format_span(eff["eff_year_start"], eff["eff_year_end"], lang=lg, approx=bool(cev["is_approx"])),
                                "_imp": cev["importance"],
                            })
                    contemp.sort(key=lambda x: (x["_imp"], x["track"]))
                    contemp = [{k: v for k, v in x.items() if k != "_imp"} for x in contemp[:5]]

                # 2. Place Historical Memory: up to 3 notable earlier/other canonical events at this passage's top places
                place_hist: list[dict[str, Any]] = []
                top_place_ids = [pl["node_id"] for pl in places[:3]]
                if top_place_ids:
                    ph_pl = ",".join(["%s"] * len(top_place_ids))
                    cur.execute(
                        f"""
                        SELECT e.oia_event_id, e.book_no, e.chapter, e.verse_span, e.title_en, e.title_zh,
                               ee.node_id, n.canonical_en, n.canonical_zh
                        FROM oia_event_entities ee
                        JOIN oia_events e ON e.oia_event_id = ee.oia_event_id
                        JOIN kg_nodes n ON n.node_id = ee.node_id
                        WHERE ee.entity_type='place' AND ee.node_id IN ({ph_pl})
                          AND e.passage_id <> %s
                          AND (e.book_no < %s OR (e.book_no = %s AND e.chapter < %s))
                        ORDER BY (e.book_no <> %s) DESC, e.book_no, e.chapter, e.v_start
                        LIMIT 6
                        """,
                        [*top_place_ids, passage_id, b_no, b_no, ch, b_no],
                    )
                    seen_ph: set[str] = set()
                    books_map = _TL_CACHE["books"]
                    for hr in cur.fetchall():
                        if hr["oia_event_id"] in seen_ph:
                            continue
                        seen_ph.add(hr["oia_event_id"])
                        bk = books_map.get(int(hr["book_no"])) or (f"卷{hr['book_no']}", f"Book {hr['book_no']}", "")
                        b_lbl = bk[1] if is_en else bk[0]
                        pl_nm = (hr["canonical_en"] if is_en else (hr["canonical_zh"] or hr["canonical_en"])) or hr["node_id"]
                        place_hist.append({
                            "place": pl_nm,
                            "ref": f"{b_lbl} {hr['verse_span']}",
                            "title": hr["title_en"] if is_en else hr["title_zh"],
                        })
                        if len(place_hist) >= 3:
                            break

                # 3. Person Prior Context: up to 3 recent/key prior events of top protagonists (excluding Deity/generic)
                person_hist: list[dict[str, Any]] = []
                top_person_ids = [
                    pr["node_id"] for pr in people[:5]
                    if not any(g in pr["node_id"].lower() for g in ("god@", "yhwh", "lord@", "israel@"))
                ][:2]
                if top_person_ids:
                    ph_pr = ",".join(["%s"] * len(top_person_ids))
                    cur.execute(
                        f"""
                        SELECT e.oia_event_id, e.book_no, e.chapter, e.verse_span, e.title_en, e.title_zh,
                               ee.node_id, n.canonical_en, n.canonical_zh
                        FROM oia_event_entities ee
                        JOIN oia_events e ON e.oia_event_id = ee.oia_event_id
                        JOIN kg_nodes n ON n.node_id = ee.node_id
                        WHERE ee.entity_type='person' AND ee.node_id IN ({ph_pr})
                          AND e.passage_id <> %s
                          AND (e.book_no < %s OR (e.book_no = %s AND e.chapter < %s))
                        ORDER BY (e.book_no = %s) DESC, e.book_no DESC, e.chapter DESC, e.v_start DESC
                        LIMIT 6
                        """,
                        [*top_person_ids, passage_id, b_no, b_no, ch, b_no],
                    )
                    seen_pr: set[str] = set()
                    books_map = _TL_CACHE["books"]
                    for hr in cur.fetchall():
                        if hr["oia_event_id"] in seen_pr:
                            continue
                        seen_pr.add(hr["oia_event_id"])
                        bk = books_map.get(int(hr["book_no"])) or (f"卷{hr['book_no']}", f"Book {hr['book_no']}", "")
                        b_lbl = bk[1] if is_en else bk[0]
                        pr_nm = (hr["canonical_en"] if is_en else (hr["canonical_zh"] or hr["canonical_en"])) or hr["node_id"]
                        person_hist.append({
                            "person": pr_nm,
                            "ref": f"{b_lbl} {hr['verse_span']}",
                            "title": hr["title_en"] if is_en else hr["title_zh"],
                        })
                        if len(person_hist) >= 3:
                            break

                resp["contemporaries"] = contemp
                resp["place_history"] = place_hist
                resp["person_history"] = person_hist

            return resp
    finally:
        conn.close()


@router.get(
    "/api/mesh/person/{node_id:path}",
    summary="List chronological OIA life events for a biblical person (Tree -> Mesh)",
    description="Returns all extracted biblical events involving a disambiguated STEPBible TIPNR person node_id, ordered chronologically with links to OIA passages, timeline anchors, and map locations.",
)
def mesh_for_person(
    node_id: str,
    lang: str = Query("zh-HK", description="Response language: `en` or `zh-HK`."),
    monarchy: str = Query("thiele", description="Monarchy chronology model."),
    limit: int = Query(40, ge=1, le=100, description="Maximum number of events to return."),
):
    lg = _norm_lang(lang)
    conn = _db()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(
                """
                SELECT e.*
                FROM oia_event_entities ee
                JOIN oia_events e ON e.oia_event_id = ee.oia_event_id
                WHERE ee.node_id=%s AND ee.entity_type='person'
                ORDER BY e.book_no, e.chapter, e.v_start
                LIMIT %s
                """,
                (node_id, limit),
            )
            rows = cur.fetchall()
            events = _hydrate_events(cur, rows, lg, monarchy=monarchy)
            events.sort(key=lambda x: (x["year_start"] if x["year_start"] is not None else 99999, x["book_no"], x["chapter"], x["v_start"]))
            return {"node_id": node_id, "lang": lg, "total": len(events), "events": events}
    finally:
        conn.close()


@router.get(
    "/api/mesh/place/{node_id:path}",
    summary="List chronological OIA historical events at a biblical location (Map -> Mesh)",
    description="Returns all extracted biblical events occurring at a disambiguated STEPBible TIPNR place node_id, ordered chronologically with actors and OIA links.",
)
def mesh_for_place(
    node_id: str,
    lang: str = Query("zh-HK", description="Response language: `en` or `zh-HK`."),
    monarchy: str = Query("thiele", description="Monarchy chronology model."),
    limit: int = Query(40, ge=1, le=100, description="Maximum number of events to return."),
):
    lg = _norm_lang(lang)
    conn = _db()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(
                """
                SELECT e.*
                FROM oia_event_entities ee
                JOIN oia_events e ON e.oia_event_id = ee.oia_event_id
                WHERE ee.node_id=%s AND ee.entity_type='place'
                ORDER BY e.book_no, e.chapter, e.v_start
                LIMIT %s
                """,
                (node_id, limit),
            )
            rows = cur.fetchall()
            events = _hydrate_events(cur, rows, lg, monarchy=monarchy)
            events.sort(key=lambda x: (x["year_start"] if x["year_start"] is not None else 99999, x["book_no"], x["chapter"], x["v_start"]))
            return {"node_id": node_id, "lang": lg, "total": len(events), "events": events}
    finally:
        conn.close()


@router.get(
    "/api/mesh/timeline/{event_id}",
    summary="List granular OIA micro-events linked to a timeline event (Timeline -> Mesh)",
    description="Returns all extracted OIA micro-events anchored to a given chrono_events.event_id, ordered canonically with actors, places, and OIA links.",
)
def mesh_for_timeline(
    event_id: str,
    lang: str = Query("zh-HK", description="Response language: `en` or `zh-HK`."),
    limit: int = Query(50, ge=1, le=150, description="Maximum number of micro-events to return."),
):
    lg = _norm_lang(lang)
    conn = _db()
    try:
        with conn.cursor(pymysql.cursors.DictCursor) as cur:
            cur.execute(
                """
                SELECT *
                FROM oia_events
                WHERE timeline_event_id=%s
                ORDER BY book_no, chapter, v_start
                LIMIT %s
                """,
                (event_id, limit),
            )
            rows = cur.fetchall()
            events = _hydrate_events(cur, rows, lg)
            return {"timeline_event_id": event_id, "lang": lg, "total": len(events), "events": events}
    finally:
        conn.close()
