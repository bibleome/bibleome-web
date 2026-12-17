"""Project 157 (BTL4): Read-Only Bilingual Bible Timeline & Lunisolar Calendar API.

Mounted in /var/www/bibleome.com/api/app.py on 127.0.0.1:8110.
Zero GPU, pure MySQL + in-memory cache (<15ms latency), 100% English OpenAPI spec.
"""

from __future__ import annotations

import json
import time
from typing import Any

from fastapi import APIRouter, HTTPException, Query

from biblical_calendar import (
    BIBLICAL_FEASTS,
    HEBREW_MONTHS,
    JESUS_MINISTRY_CALENDAR,
    simulate_passover_year,
    verify_crucifixion_passover_fridays,
)
from chrono_solver import apply_model_selection, format_span, format_year
from timeline_extras import get_66_books, get_monarchy_ribbon

router = APIRouter(tags=["Timeline & Biblical Calendar"])

ERA_META: dict[str, dict[str, Any]] = {
    "patriarchs":        {"order": 1, "en": "Patriarchs & Primeval",   "zh": "列祖與太古時期"},
    "exodus_wilderness": {"order": 2, "en": "Exodus & Wilderness",     "zh": "出埃及與曠野"},
    "judges":            {"order": 3, "en": "Conquest & Judges",       "zh": "進迦南與士師時期"},
    "united_monarchy":   {"order": 4, "en": "United Monarchy",         "zh": "聯合王國"},
    "divided_monarchy":  {"order": 5, "en": "Divided Monarchy",        "zh": "南北國分裂時期"},
    "exile_return":      {"order": 6, "en": "Exile & Return",          "zh": "被擄與歸回"},
    "intertestamental":  {"order": 7, "en": "Intertestamental Era",    "zh": "兩約之間"},
    "new_testament":     {"order": 8, "en": "New Testament Era",       "zh": "新約時期"},
}

TRACK_META: dict[str, dict[str, str]] = {
    "kings":    {"en": "Kings & Leaders",       "zh": "君王與領袖"},
    "prophets": {"en": "Prophets & Writings",   "zh": "先知與書卷"},
    "empires":  {"en": "World Empires",         "zh": "外邦帝國"},
    "events":   {"en": "Key Biblical Events",   "zh": "關鍵聖經事件"},
}

_CACHE: dict[str, Any] = {"ts": 0.0, "models": [], "anchors": [], "events": [], "books": {}}


def _norm_lang(lang: str | None) -> str:
    return "en" if (lang or "").lower().startswith("en") else "zh-HK"


def _db():
    import app as _bapp
    return _bapp.db()


def _jload(v: Any) -> Any:
    if isinstance(v, (dict, list)):
        return v
    if not v:
        return []
    try:
        return json.loads(v)
    except Exception:
        return []


def _ensure_cache(force: bool = False) -> None:
    now = time.time()
    if not force and _CACHE["events"] and (now - _CACHE["ts"] < 120):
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

            cur.execute("SELECT model_key, axis, is_default, label_en, label_zh, desc_en, desc_zh FROM chrono_models ORDER BY axis, is_default DESC")
            models = [dict(r) if isinstance(r, dict) else {
                "model_key": r[0], "axis": r[1], "is_default": int(r[2]),
                "label_en": r[3], "label_zh": r[4], "desc_en": r[5], "desc_zh": r[6],
            } for r in cur.fetchall()]

            cur.execute("""
                SELECT anchor_id, year_num, precision_years, era, title_en, title_zh,
                       source_en, source_zh, summary_en, summary_zh, scripture_refs
                FROM chrono_anchors ORDER BY year_num ASC
            """)
            anchors = []
            for r in cur.fetchall():
                d = dict(r) if isinstance(r, dict) else {
                    "anchor_id": r[0], "year_num": int(r[1]), "precision_years": int(r[2]), "era": r[3],
                    "title_en": r[4], "title_zh": r[5], "source_en": r[6], "source_zh": r[7],
                    "summary_en": r[8], "summary_zh": r[9], "scripture_refs": r[10],
                }
                d["scripture_refs"] = _jload(d.get("scripture_refs"))
                anchors.append(d)

            cur.execute("""
                SELECT event_id, track, sub_track, era, title_en, title_zh, summary_en, summary_zh,
                       year_start, year_end, is_approx, uncertainty_years, is_anchor, anchor_id,
                       b, c, v_start, v_end, passage_id, kg_node_id, lat, lng, place_en, place_zh,
                       importance, proof_chain_json, model_overrides_json
                FROM chrono_events ORDER BY year_start ASC, importance ASC
            """)
            events = []
            for r in cur.fetchall():
                d = dict(r) if isinstance(r, dict) else {
                    "event_id": r[0], "track": r[1], "sub_track": r[2], "era": r[3],
                    "title_en": r[4], "title_zh": r[5], "summary_en": r[6], "summary_zh": r[7],
                    "year_start": int(r[8]), "year_end": int(r[9]), "is_approx": int(r[10]),
                    "uncertainty_years": int(r[11]), "is_anchor": int(r[12]), "anchor_id": r[13],
                    "b": r[14], "c": r[15], "v_start": r[16], "v_end": r[17],
                    "passage_id": r[18], "kg_node_id": r[19],
                    "lat": float(r[20]) if r[20] is not None else None,
                    "lng": float(r[21]) if r[21] is not None else None,
                    "place_en": r[22], "place_zh": r[23], "importance": int(r[24]),
                    "proof_chain_json": r[25], "model_overrides_json": r[26],
                }
                d["proof_chain"] = _jload(d.pop("proof_chain_json", None))
                d["model_overrides"] = _jload(d.pop("model_overrides_json", None)) or {}
                if d.get("lat") is not None:
                    d["lat"] = float(d["lat"])
                if d.get("lng") is not None:
                    d["lng"] = float(d["lng"])
                events.append(d)

        _CACHE.update({"ts": now, "books": books, "models": models, "anchors": anchors, "events": events})
    finally:
        conn.close()


def _ref_label(b: int | None, c: int | None, v0: int | None, v1: int | None, lang: str) -> str:
    if not (b and c):
        return ""
    bk = _CACHE["books"].get(int(b))
    name = (bk[1] if lang == "en" else bk[0]) if bk else f"Book {b}"
    if v0 and v1 and v1 != v0:
        return f"{name} {c}:{v0}–{v1}"
    if v0:
        return f"{name} {c}:{v0}"
    return f"{name} {c}"


def _fmt_event(ev: dict[str, Any], lang: str, *, exodus: str, monarchy: str, patriarchs: str, crucifixion: str) -> dict[str, Any]:
    solved = apply_model_selection(ev, exodus=exodus, monarchy=monarchy, patriarchs=patriarchs, crucifixion=crucifixion)
    y0, y1 = solved["eff_year_start"], solved["eff_year_end"]
    is_en = lang == "en"
    bk = _CACHE["books"].get(int(ev["b"])) if ev.get("b") else None
    return {
        "event_id": ev["event_id"],
        "track": ev["track"],
        "track_label": TRACK_META.get(ev["track"], {}).get("en" if is_en else "zh", ev["track"]),
        "sub_track": ev["sub_track"],
        "era": ev["era"],
        "era_label": ERA_META.get(ev["era"], {}).get("en" if is_en else "zh", ev["era"]),
        "title": ev["title_en"] if is_en else ev["title_zh"],
        "summary": ev["summary_en"] if is_en else ev["summary_zh"],
        "year_start": y0,
        "year_end": y1,
        "year_label": format_span(y0, y1, lang=lang, approx=bool(ev["is_approx"])),
        "is_approx": bool(ev["is_approx"]),
        "uncertainty_years": ev["uncertainty_years"],
        "delta_years": solved["delta_years"],
        "override_note": solved["override_note_en"] if is_en else solved["override_note_zh"],
        "is_anchor": bool(ev["is_anchor"]),
        "anchor_id": ev["anchor_id"],
        "importance": ev["importance"],
        "b": ev["b"], "c": ev["c"], "v_start": ev["v_start"], "v_end": ev["v_end"],
        "osis": bk[2] if bk else None,
        "ref_label": _ref_label(ev.get("b"), ev.get("c"), ev.get("v_start"), ev.get("v_end"), lang),
        "passage_id": ev["passage_id"],
        "kg_node_id": ev["kg_node_id"],
        "lat": ev["lat"], "lng": ev["lng"],
        "place": (ev["place_en"] if is_en else ev["place_zh"]) or "",
    }


@router.get(
    "/api/timeline/models",
    summary="List chronology model switches and archaeological/astronomical anchors",
    description="Returns the 4 independent scholarly chronology axes (exodus, monarchy, patriarchs, crucifixion), eras, tracks, and all ~26 absolute historical/astronomical anchors.",
)
def timeline_models(lang: str = Query("zh-HK", description="Response language: `en` or `zh-HK`.")):
    _ensure_cache()
    lg = _norm_lang(lang)
    is_en = lg == "en"
    axes: dict[str, list[dict[str, Any]]] = {}
    for m in _CACHE["models"]:
        axes.setdefault(m["axis"], []).append({
            "key": m["model_key"].split(":", 1)[-1],
            "model_key": m["model_key"],
            "is_default": bool(m["is_default"]),
            "label": m["label_en"] if is_en else m["label_zh"],
            "description": m["desc_en"] if is_en else m["desc_zh"],
        })
    anchors = [{
        "anchor_id": a["anchor_id"],
        "year_num": a["year_num"],
        "year_label": format_year(a["year_num"], lang=lg),
        "precision_years": a["precision_years"],
        "era": a["era"],
        "title": a["title_en"] if is_en else a["title_zh"],
        "source": a["source_en"] if is_en else a["source_zh"],
        "summary": a["summary_en"] if is_en else a["summary_zh"],
        "scripture_refs": [
            {**r, "label": _ref_label(r.get("b"), r.get("c"), r.get("v"), r.get("v"), lg)}
            for r in (a["scripture_refs"] or []) if isinstance(r, dict)
        ],
    } for a in _CACHE["anchors"]]
    eras = [{"era": k, "order": v["order"], "label": v["en"] if is_en else v["zh"]} for k, v in sorted(ERA_META.items(), key=lambda kv: kv[1]["order"])]
    tracks = [{"track": k, "label": v["en"] if is_en else v["zh"]} for k, v in TRACK_META.items()]
    return {
        "lang": lg,
        "axes": axes,
        "eras": eras,
        "tracks": tracks,
        "anchor_count": len(anchors),
        "event_count": len(_CACHE["events"]),
        "anchors": anchors,
    }


@router.get(
    "/api/timeline/events",
    summary="List solved 4-track biblical timeline events under chosen chronology models",
    description="Returns chronologically ordered events across 4 tracks (`kings`, `prophets`, `empires`, `events`), dynamically adjusted by the 4 scholarly switches (`exodus`, `monarchy`, `patriarchs`, `crucifixion`).",
)
def timeline_events(
    lang: str = Query("zh-HK", description="Response language: `en` or `zh-HK`."),
    exodus: str = Query("early_1446", description="Exodus model: `early_1446` or `late_1260`."),
    monarchy: str = Query("thiele", description="Monarchy model: `thiele` or `ussher`."),
    patriarchs: str = Query("mt", description="Genesis genealogy text: `mt` or `lxx`."),
    crucifixion: str = Query("ad30", description="Crucifixion date: `ad30` or `ad33`."),
    era: str | None = Query(None, description="Filter by era slug (e.g. `divided_monarchy`, `new_testament`)."),
    track: str | None = Query(None, description="Filter by track (`kings`, `prophets`, `empires`, `events`)."),
    q: str | None = Query(None, description="Keyword search across title, summary, and place."),
):
    _ensure_cache()
    lg = _norm_lang(lang)
    ql = (q or "").strip().lower()
    out = []
    shifted_count = 0
    for ev in _CACHE["events"]:
        if era and ev["era"] != era:
            continue
        if track and ev["track"] != track:
            continue
        item = _fmt_event(ev, lg, exodus=exodus, monarchy=monarchy, patriarchs=patriarchs, crucifixion=crucifixion)
        if ql:
            hay = f"{item['title']} {item['summary']} {item['place']} {item['ref_label']} {ev['title_en']} {ev['title_zh']}".lower()
            if ql not in hay:
                continue
        if item["delta_years"] != 0:
            shifted_count += 1
        out.append(item)
    out.sort(key=lambda x: (x["year_start"], x["importance"], x["track"]))
    return {
        "lang": lg,
        "models": {"exodus": exodus, "monarchy": monarchy, "patriarchs": patriarchs, "crucifixion": crucifixion},
        "total": len(out),
        "shifted_count": shifted_count,
        "events": out,
    }


@router.get(
    "/api/timeline/event/{event_id}/proof",
    summary="Inspect mathematical proof chain ('Why this year?') for a timeline event",
    description="Returns the step-by-step chronological proof chain (archaeological/astronomical anchors + Scripture relative equations + multi-model comparison) for a specific timeline event.",
)
def timeline_event_proof(
    event_id: str,
    lang: str = Query("zh-HK", description="Response language: `en` or `zh-HK`."),
    exodus: str = Query("early_1446"),
    monarchy: str = Query("thiele"),
    patriarchs: str = Query("mt"),
    crucifixion: str = Query("ad30"),
):
    _ensure_cache()
    lg = _norm_lang(lang)
    is_en = lg == "en"
    ev = next((x for x in _CACHE["events"] if x["event_id"] == event_id), None)
    if not ev:
        raise HTTPException(404, "Timeline event not found")
    item = _fmt_event(ev, lg, exodus=exodus, monarchy=monarchy, patriarchs=patriarchs, crucifixion=crucifixion)
    steps = []
    for s in (ev.get("proof_chain") or []):
        ref = s.get("ref")
        ref_out = None
        if isinstance(ref, dict) and ref.get("b") and ref.get("c"):
            bk = _CACHE["books"].get(int(ref["b"]))
            ref_out = {
                **ref,
                "osis": bk[2] if bk else None,
                "label": _ref_label(ref.get("b"), ref.get("c"), ref.get("v"), ref.get("v"), lg),
            }
        steps.append({
            "step": s.get("step"),
            "kind": s.get("kind"),
            "text": s.get("en") if is_en else s.get("zh"),
            "ref": ref_out,
        })
    anchor = next((a for a in _CACHE["anchors"] if a["anchor_id"] == ev.get("anchor_id")), None)
    anchor_out = None
    if anchor:
        anchor_out = {
            "anchor_id": anchor["anchor_id"],
            "year_label": format_year(anchor["year_num"], lang=lg),
            "title": anchor["title_en"] if is_en else anchor["title_zh"],
            "source": anchor["source_en"] if is_en else anchor["source_zh"],
        }
    alt_models = []
    for mk, ov in (ev.get("model_overrides") or {}).items():
        if isinstance(ov, dict):
            alt_models.append({
                "model_key": mk,
                "year_label": format_span(int(ov["year_start"]), int(ov["year_end"]), lang=lg, approx=bool(ev["is_approx"])),
                "delta_years": int(ov.get("delta") or 0),
                "note": ov.get("note_en") if is_en else ov.get("note_zh"),
            })
    # Also return contemporary events overlapping this event's timespan!
    y0, y1 = item["year_start"], item["year_end"]
    pad = 8 if y0 >= -1050 else 30
    contemps = []
    for o in _CACHE["events"]:
        if o["event_id"] == ev["event_id"]:
            continue
        oi = _fmt_event(o, lg, exodus=exodus, monarchy=monarchy, patriarchs=patriarchs, crucifixion=crucifixion)
        if oi["year_start"] <= y1 + pad and oi["year_end"] >= y0 - pad:
            contemps.append({
                "event_id": oi["event_id"], "track": oi["track"], "track_label": oi["track_label"],
                "title": oi["title"], "year_label": oi["year_label"], "importance": oi["importance"],
            })
    contemps.sort(key=lambda x: (x["importance"], x["track"]))
    return {
        "lang": lg,
        "event": item,
        "anchor": anchor_out,
        "proof_chain": steps,
        "alternative_models": alt_models,
        "contemporaries": contemps[:10],
    }


@router.get(
    "/api/timeline/passage/{passage_id}",
    summary="Get chronological era and nearby timeline events for a study passage",
    description="Maps any Bibleome `passage_id` to its historical era and closest chronological events (for OIA page timeline badges).",
)
def timeline_for_passage(
    passage_id: int,
    lang: str = Query("zh-HK", description="Response language: `en` or `zh-HK`."),
):
    _ensure_cache()
    lg = _norm_lang(lang)
    conn = _db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT book_no, chapter, v_start, v_end FROM passages WHERE passage_id=%s", (passage_id,))
            row = cur.fetchone()
    finally:
        conn.close()
    if not row:
        return {"passage_id": passage_id, "lang": lg, "events": []}
    b = int(row["book_no"] if isinstance(row, dict) else row[0])
    c = int(row["chapter"] if isinstance(row, dict) else row[1])
    v0 = int(row["v_start"] if isinstance(row, dict) else row[2])
    v1 = int(row["v_end"] if isinstance(row, dict) else row[3])

    hits = []
    for ev in _CACHE["events"]:
        if ev.get("passage_id") == passage_id:
            hits.append((0, ev))
        elif ev.get("b") == b and ev.get("c") == c and ev.get("v_start") and v0 <= int(ev["v_start"]) <= v1:
            hits.append((1, ev))
        elif ev.get("b") == b:
            hits.append((2, ev))
    hits.sort(key=lambda x: (x[0], x[1]["importance"], x[1]["year_start"]))
    seen = set()
    out = []
    for _, ev in hits:
        if ev["event_id"] in seen:
            continue
        seen.add(ev["event_id"])
        out.append(_fmt_event(ev, lg, exodus="early_1446", monarchy="thiele", patriarchs="mt", crucifixion="ad30"))
        if len(out) >= 4:
            break
    era = out[0]["era"] if out else None
    era_meta = ERA_META.get(era) if era else None
    era_label = (era_meta["en"] if lg == "en" else era_meta["zh"]) if era_meta else None
    return {"passage_id": passage_id, "lang": lg, "era": era, "era_label": era_label, "events": out}


@router.get(
    "/api/calendar/months",
    summary="List the 12 Hebrew lunisolar months with agricultural cycle and Scripture events",
    description="Returns all 12 Hebrew biblical months (Nisan/Abib through Adar + intercalary Adar II) aligned to Gregorian seasons, agricultural harvests, feasts, and key Bible passages.",
)
def calendar_months(lang: str = Query("zh-HK", description="Response language: `en` or `zh-HK`.")):
    _ensure_cache()
    lg = _norm_lang(lang)
    is_en = lg == "en"
    months = []
    for m in HEBREW_MONTHS:
        months.append({
            "month_no": m["month_no"],
            "civil_no": m["civil_no"],
            "name": m["name_en"] if is_en else m["name_zh"],
            "hebrew": m["hebrew"],
            "gregorian": m["gregorian_en"] if is_en else m["gregorian_zh"],
            "days": m["days"],
            "season": m["season_en"] if is_en else m["season_zh"],
            "feasts": m["feasts_en"] if is_en else m["feasts_zh"],
            "events": m["events_en"] if is_en else m["events_zh"],
            "refs": [
                {**r, "osis": (_CACHE["books"].get(r["b"]) or (None, None, None))[2],
                 "label": _ref_label(r["b"], r["c"], r["v"], r["v"], lg)}
                for r in m["refs"]
            ],
        })
    return {"lang": lg, "total": len(months), "months": months}


@router.get(
    "/api/calendar/feasts",
    summary="List Leviticus 23 feasts, Purim/Hanukkah, Jesus ministry calendar, and Passover Friday astronomy",
    description="Returns the 7 Leviticus 23 feasts + Purim/Hanukkah, the feast-anchored Jesus Public Ministry Calendar, and pure-Python astronomical verification of Friday Nisan 14 in AD 30 and AD 33.",
)
def calendar_feasts(lang: str = Query("zh-HK", description="Response language: `en` or `zh-HK`.")):
    _ensure_cache()
    lg = _norm_lang(lang)
    is_en = lg == "en"
    feasts = [{
        "feast_id": f["feast_id"],
        "group": f["group"],
        "month_no": f["month_no"],
        "day_spec": f["day_spec_en"] if is_en else f["day_spec_zh"],
        "name": f["name_en"] if is_en else f["name_zh"],
        "hebrew": f["hebrew"],
        "ot_meaning": f["ot_meaning_en"] if is_en else f["ot_meaning_zh"],
        "nt_fulfillment": f["nt_fulfillment_en"] if is_en else f["nt_fulfillment_zh"],
        "refs": [
            {**r, "osis": (_CACHE["books"].get(r["b"]) or (None, None, None))[2],
             "label": _ref_label(r["b"], r["c"], r["v"], r["v"], lg)}
            for r in f["refs"]
        ],
    } for f in BIBLICAL_FEASTS]
    ministry = [{
        "seq": m["seq"],
        "ad30_date": m["ad30_date"],
        "ad33_date": m["ad33_date"],
        "hebrew_month": m["hebrew_m"],
        "title": m["title_en"] if is_en else m["title_zh"],
        "note": m["note_en"] if is_en else m["note_zh"],
        "refs": [
            {**r, "osis": (_CACHE["books"].get(r["b"]) or (None, None, None))[2],
             "label": _ref_label(r["b"], r["c"], r["v"], r["v"], lg)}
            for r in m["refs"]
        ],
    } for m in JESUS_MINISTRY_CALENDAR]
    astronomy = [{
        "year": c["year"],
        "model": c["model"],
        "date_label": c["label_en"] if is_en else c["label_zh"],
        "weekday": c["weekday"],
        "is_friday": c["is_friday"],
        "lunar_age_days": c["lunar_age_days"],
        "is_full_moon_nisan14": c["is_full_moon_nisan14"],
    } for c in verify_crucifixion_passover_fridays()]
    return {
        "lang": lg,
        "feasts": feasts,
        "jesus_ministry": ministry,
        "passover_astronomy": astronomy,
    }


@router.get(
    "/api/timeline/books",
    summary="List all 66 canonical Bible books mapped to historical chronology spans",
    description="Returns all 66 canonical books (Pentateuch, History, Wisdom, Major/Minor Prophets, Gospels, Pauline & General Epistles) with historical spans and king/empire contexts for timeline overlay.",
)
def timeline_books(lang: str = Query("zh-HK", description="Response language: `en` or `zh-HK`.")):
    return get_66_books(_norm_lang(lang))


@router.get(
    "/api/timeline/monarchy-ribbon",
    summary="Divided Monarchy synchronism & co-regency ribbon (Thiele vs Ussher)",
    description="Returns aligned Northern Israel (19 kings) and Southern Judah (20 kings) reigns, Scripture synchronism links, and co-regency overlap spans under Thiele or Ussher chronology.",
)
def timeline_monarchy_ribbon(
    lang: str = Query("zh-HK", description="Response language: `en` or `zh-HK`."),
    monarchy: str = Query("thiele", description="Monarchy model: `thiele` or `ussher`."),
):
    m = "ussher" if monarchy == "ussher" else "thiele"
    return get_monarchy_ribbon(_norm_lang(lang), monarchy=m)


@router.get(
    "/api/calendar/simulate",
    summary="Simulate Passover (Nisan 14) date, weekday, lunar phase & Adar II leap month for any year",
    description="Pure-Python astronomical simulator computing Nisan 1 & Nisan 14 dates, weekday, lunar age, illumination %, and 19-year Metonic leap-month status for any historical or modern year (-4000 to 2500, excluding year 0).",
)
def calendar_simulate(
    year: int = Query(30, description="Historical year (-4000 to 2500, excluding year 0; negative = BC)."),
    lang: str = Query("zh-HK", description="Response language: `en` or `zh-HK`."),
):
    lg = _norm_lang(lang)
    try:
        sim = simulate_passover_year(year, lang=lg)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    pilate_grid = [simulate_passover_year(y, lang=lg) for y in range(26, 37)]
    return {"lang": lg, "simulation": sim, "pilate_years": pilate_grid}
