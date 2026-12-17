"""Seed PrimaryHost `bibleome` MySQL chrono_* tables and enrich with passage_id, kg_node_id, and GPS."""

from __future__ import annotations

import json
import subprocess
import sys

from chrono_solver import build_all_data


def _mysql_query(sql: str) -> list[list[str]]:
    out = subprocess.check_output(["mysql", "-B", "--raw", "-N", "bibleome", "-e", sql], text=True)
    return [line.split("\t") for line in out.splitlines() if line.strip()]


def _esc(val) -> str:
    if val is None:
        return "NULL"
    if isinstance(val, bool):
        return "1" if val else "0"
    if isinstance(val, (int, float)):
        return str(val)
    if isinstance(val, (dict, list)):
        val = json.dumps(val, ensure_ascii=False)
    return "'" + str(val).replace("\\", "\\\\").replace("'", "''") + "'"


def main() -> int:
    data = build_all_data()

    # Load lookup maps from live bibleome MySQL
    passages_rows = _mysql_query("SELECT passage_id, book_no, chapter, v_start, v_end FROM passages")
    passages_by_bc: dict[tuple[int, int], list[tuple[int, int, int]]] = {}
    for pid_s, b_s, c_s, v0_s, v1_s in passages_rows:
        passages_by_bc.setdefault((int(b_s), int(c_s)), []).append((int(pid_s), int(v0_s), int(v1_s)))

    kg_person_rows = _mysql_query(
        "SELECT canonical_en, node_id, mention_count FROM kg_nodes WHERE status='active' AND kind='person' ORDER BY mention_count DESC"
    )
    kg_person: dict[str, str] = {}
    for cen, nid, _ in kg_person_rows:
        kg_person.setdefault(cen.lower(), nid)

    kg_place_rows = _mysql_query(
        "SELECT canonical_en, lat, lng, mention_count FROM kg_nodes WHERE status='active' AND kind='place' AND lat IS NOT NULL ORDER BY mention_count DESC"
    )
    kg_place: dict[str, tuple[float, float]] = {}
    for cen, lat_s, lng_s, _ in kg_place_rows:
        kg_place.setdefault(cen.lower(), (float(lat_s), float(lng_s)))

    def find_pid(b: int | None, c: int | None, v: int | None) -> int | None:
        if not (b and c and v):
            return None
        for pid, v0, v1 in passages_by_bc.get((b, c), []):
            if v0 <= v <= v1:
                return pid
        cands = passages_by_bc.get((b, c), [])
        return cands[0][0] if cands else None

    sql_lines: list[str] = ["SET NAMES utf8mb4;"]

    # 1. Models
    for m in data["models"]:
        sql_lines.append(
            f"INSERT INTO chrono_models (model_key, axis, is_default, label_en, label_zh, desc_en, desc_zh) "
            f"VALUES ({_esc(m['model_key'])}, {_esc(m['axis'])}, {int(m['is_default'])}, "
            f"{_esc(m['label_en'])}, {_esc(m['label_zh'])}, {_esc(m['desc_en'])}, {_esc(m['desc_zh'])}) "
            f"ON DUPLICATE KEY UPDATE label_en=VALUES(label_en), label_zh=VALUES(label_zh), "
            f"desc_en=VALUES(desc_en), desc_zh=VALUES(desc_zh), is_default=VALUES(is_default);"
        )

    # 2. Anchors
    for a in data["anchors"]:
        sql_lines.append(
            f"INSERT INTO chrono_anchors (anchor_id, year_num, precision_years, era, title_en, title_zh, "
            f"source_en, source_zh, summary_en, summary_zh, scripture_refs) VALUES ("
            f"{_esc(a['anchor_id'])}, {int(a['year_num'])}, {int(a['precision_years'])}, {_esc(a['era'])}, "
            f"{_esc(a['title_en'])}, {_esc(a['title_zh'])}, {_esc(a['source_en'])}, {_esc(a['source_zh'])}, "
            f"{_esc(a['summary_en'])}, {_esc(a['summary_zh'])}, {_esc(a['scripture_refs'])}) "
            f"ON DUPLICATE KEY UPDATE year_num=VALUES(year_num), title_en=VALUES(title_en), title_zh=VALUES(title_zh), "
            f"source_en=VALUES(source_en), source_zh=VALUES(source_zh), summary_en=VALUES(summary_en), "
            f"summary_zh=VALUES(summary_zh), scripture_refs=VALUES(scripture_refs);"
        )

    # 3. Constraints
    for c_row in data["constraints"]:
        sql_lines.append(
            f"INSERT INTO chrono_constraints (constraint_id, era, kind, subject_id, ref_id, offset_years, "
            f"duration_years, text_variant, b, c, v_start, v_end, note_en, note_zh) VALUES ("
            f"{_esc(c_row['constraint_id'])}, {_esc(c_row['era'])}, {_esc(c_row['kind'])}, {_esc(c_row['subject_id'])}, "
            f"{_esc(c_row['ref_id'])}, {_esc(c_row['offset_years'])}, {_esc(c_row['duration_years'])}, "
            f"{_esc(c_row['text_variant'])}, {int(c_row['b'])}, {int(c_row['c'])}, {int(c_row['v_start'])}, "
            f"{int(c_row['v_end'])}, {_esc(c_row['note_en'])}, {_esc(c_row['note_zh'])}) "
            f"ON DUPLICATE KEY UPDATE note_en=VALUES(note_en), note_zh=VALUES(note_zh), duration_years=VALUES(duration_years);"
        )

    # 4. Events (enriched with passage_id, kg_node_id, GPS)
    matched_pid = 0
    matched_kg = 0
    matched_gps = 0
    for e in data["events"]:
        pid = find_pid(e.get("b"), e.get("c"), e.get("v_start"))
        if pid:
            matched_pid += 1
        kgh = (e.get("kg_name_hint") or "").strip().lower()
        kg_nid = kg_person.get(kgh) if kgh else None
        if kg_nid:
            matched_kg += 1
        pl = (e.get("place_en") or "").strip().lower()
        lat, lng = kg_place.get(pl, (None, None))
        if lat is not None:
            matched_gps += 1
        sql_lines.append(
            f"INSERT INTO chrono_events (event_id, track, sub_track, era, title_en, title_zh, summary_en, summary_zh, "
            f"year_start, year_end, is_approx, uncertainty_years, is_anchor, anchor_id, b, c, v_start, v_end, "
            f"passage_id, kg_node_id, lat, lng, place_en, place_zh, importance, proof_chain_json, model_overrides_json) VALUES ("
            f"{_esc(e['event_id'])}, {_esc(e['track'])}, {_esc(e['sub_track'])}, {_esc(e['era'])}, "
            f"{_esc(e['title_en'])}, {_esc(e['title_zh'])}, {_esc(e['summary_en'])}, {_esc(e['summary_zh'])}, "
            f"{int(e['year_start'])}, {int(e['year_end'])}, {int(e['is_approx'])}, {int(e['uncertainty_years'])}, "
            f"{int(e['is_anchor'])}, {_esc(e['anchor_id'])}, {_esc(e['b'])}, {_esc(e['c'])}, {_esc(e['v_start'])}, {_esc(e['v_end'])}, "
            f"{_esc(pid)}, {_esc(kg_nid)}, {_esc(lat)}, {_esc(lng)}, {_esc(e['place_en'])}, {_esc(e['place_zh'])}, "
            f"{int(e['importance'])}, {_esc(e['proof_chain'])}, {_esc(e['model_overrides'])}) "
            f"ON DUPLICATE KEY UPDATE title_en=VALUES(title_en), title_zh=VALUES(title_zh), summary_en=VALUES(summary_en), "
            f"summary_zh=VALUES(summary_zh), year_start=VALUES(year_start), year_end=VALUES(year_end), "
            f"passage_id=VALUES(passage_id), kg_node_id=VALUES(kg_node_id), lat=VALUES(lat), lng=VALUES(lng), "
            f"proof_chain_json=VALUES(proof_chain_json), model_overrides_json=VALUES(model_overrides_json);"
        )

    full_sql = "\n".join(sql_lines)
    p = subprocess.run(["mysql", "bibleome"], input=full_sql, text=True, capture_output=True)
    if p.returncode != 0:
        sys.stderr.write(p.stderr)
        return p.returncode

    print(
        f"SEEDED OK: models={len(data['models'])}, anchors={len(data['anchors'])}, "
        f"constraints={len(data['constraints'])}, events={len(data['events'])} "
        f"(passage_id={matched_pid}, kg_node={matched_kg}, gps={matched_gps})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
