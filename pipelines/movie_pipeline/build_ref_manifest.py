#!/usr/bin/env python3
"""Project 172 MV4 (Task 3631): Build unified ~280-410 Golden Reference Manifest (Characters + Top 20 Sacred Artifacts)
and seed the 23 already-locked Style 1 plates into PrimaryHost bibleome.movie_char_refs.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
sys.path.insert(0, str(ROOT))

EXISTING_LOCKED_CHARS = {
    "anon_guard_class3": "/movie/img/chars_v3/anon_guard_class3.jpg",
    "david": "/movie/img/chars_v3/david.jpg",
    "elijah": "/movie/img/chars_v3/elijah.jpg",
    "esau": "/movie/img/chars_v3/esau.jpg",
    "goliath": "/movie/img/chars_v3/goliath.jpg",
    "jacob": "/movie/img/chars_v3/jacob.jpg",
    "jeremiah": "/movie/img/chars_v3/jeremiah.jpg",
    "john_baptist": "/movie/img/chars_v3/john_baptist.jpg",
    "joseph_patriarch": "/movie/img/chars_v3/joseph_patriarch.jpg",
    "martha": "/movie/img/chars_v3/martha.jpg",
    "mary_bethany": "/movie/img/chars_v3/mary_bethany.jpg",
    "moses": "/movie/img/chars_v3/moses.jpg",
    "nicodemus": "/movie/img/chars_v3/nicodemus.jpg",
    "paul": "/movie/img/chars_v3/paul.jpg",
    "peter": "/movie/img/chars_v3/peter.jpg",
    "ruth": "/movie/img/chars_v3/ruth.jpg",
    "samson": "/movie/img/chars_v3/samson.jpg",
    "saul": "/movie/img/chars_v3/saul.jpg",
    "zacchaeus": "/movie/img/chars_v3/zacchaeus.jpg",
}

EXISTING_LOCKED_PLATES = [
    ("artifact_architecture", "noahs_ark_barge", "default", "plate", "/visual/samples/sample_01_ark.jpg"),
    ("artifact_architecture", "tabernacle_courtyard_compound", "default", "plate", "/visual/samples/sample_02_tabernacle.jpg"),
    ("artifact_architecture", "isa6_throne_hem_seraphim", "default", "plate", "/visual/samples/sample_03_isaiah6.jpg"),
    ("artifact_architecture", "dan7_thrones_fiery_stream", "default", "plate", "/visual/samples/sample_04_daniel7.jpg"),
]

TOP_20_SACRED_ARTIFACTS = [
    "noahs_ark_barge", "tower_of_babel_ziggurat", "tabernacle_courtyard_compound", "tabernacle_tent_layers",
    "ark_of_covenant_chest", "seven_branch_lampstand", "table_of_presence", "golden_incense_altar",
    "bronze_burnt_offering_altar", "bronze_washing_laver", "inner_sanctuary_veil", "high_priest_breastpiece_ephod",
    "stone_tablets_covenant", "bronze_serpent_pole", "silver_trumpets_pair", "jericho_mudbrick_revetment_wall",
    "solomons_temple_exterior", "jachin_boaz_bronze_pillars", "molten_bronze_sea_twelve_oxen", "solomons_ivory_stepped_throne",
]


def main() -> int:
    chars_bundle = json.loads((DATA_DIR / "all_characters_3054.json").read_text(encoding="utf-8"))
    vis_bundle = json.loads((DATA_DIR / "bible_visual_params_all.json").read_text(encoding="utf-8"))
    passages_exp = json.loads((DATA_DIR / "passages_5883_export.json").read_text(encoding="utf-8"))

    # Count mention frequency across 5,883 algo3 passages
    freq = Counter()
    for p in passages_exp["passages"]:
        for nid in p["persons"]:
            freq[nid] += 1

    chars_list = chars_bundle["characters"]
    chars_list_sorted = sorted(chars_list, key=lambda c: freq.get(c.get("kg_node_id") or "", 0), reverse=True)

    manifest_items: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str, str]] = set()

    def add_item(kind: str, key: str, stage: str, meta: dict[str, Any]) -> None:
        if (kind, key, stage) in seen_keys:
            return
        seen_keys.add((kind, key, stage))
        manifest_items.append({"asset_kind": kind, "asset_key": key, "stage_id": stage, **meta})

    # 1. All 99 multi-stage heroes (every stage entry -> ~235 stage plates)
    multi_stage_chars = [c for c in chars_list if c.get("life_stage_variants")]
    for c in multi_stage_chars:
        ck = c["char_key"]
        for idx, st in enumerate(c["life_stage_variants"]):
            locked_img = EXISTING_LOCKED_CHARS.get(ck) if idx == 0 else None
            add_item("character", ck, st["stage_id"], {
                "canonical_zh": c["canonical_zh"],
                "canonical_en": c["canonical_en"],
                "kg_node_id": c.get("kg_node_id"),
                "character_class": c["character_class"],
                "era_stratum": c.get("default_dna", {}).get("era_garment_cut", {}).get("era_stratum", ""),
                "mentions": freq.get(c.get("kg_node_id") or "", 0),
                "reused_locked_image": locked_img,
                "status": "locked" if locked_img else "planned",
            })

    # 2. Top 150 highest-frequency characters (fill any not already covered by multi-stage)
    for c in chars_list_sorted[:150]:
        ck = c["char_key"]
        if any(it["asset_key"] == ck for it in manifest_items if it["asset_kind"] == "character"):
            continue
        locked_img = EXISTING_LOCKED_CHARS.get(ck)
        add_item("character", ck, "default", {
            "canonical_zh": c["canonical_zh"],
            "canonical_en": c["canonical_en"],
            "kg_node_id": c.get("kg_node_id"),
            "character_class": c["character_class"],
            "era_stratum": c.get("default_dna", {}).get("garment", {}).get("era_stratum", ""),
            "mentions": freq.get(c.get("kg_node_id") or "", 0),
            "reused_locked_image": locked_img,
            "status": "locked" if locked_img else "planned",
        })

    # 3. 8 Era Class-3 anonymous templates
    for ec in vis_bundle.get("era_costumes", []):
        if ec.get("sub_category") == "era_base":
            add_item("character", f"anon_{ec['item_key']}", "default", {
                "canonical_zh": f"匿名群眾模板：{ec['canonical_zh']}",
                "canonical_en": f"Anonymous Class-3 Template: {ec['canonical_en']}",
                "character_class": "class_3_anonymous_archetype",
                "era_costume_key": ec["item_key"],
                "reused_locked_image": "/movie/img/chars_v3/anon_guard_class3.jpg" if "first_century" in ec["item_key"] else None,
                "status": "locked" if "first_century" in ec["item_key"] else "planned",
            })

    # 4. Top 20 Sacred Artifacts & Architecture plates
    art_by_key = {a["item_key"]: a for a in vis_bundle.get("artifacts", [])}
    plate_map = {k: p for _, k, _, _, p in EXISTING_LOCKED_PLATES}
    for ak in TOP_20_SACRED_ARTIFACTS:
        art = art_by_key.get(ak)
        if not art:
            continue
        locked_img = plate_map.get(ak)
        add_item("artifact_architecture", ak, "default", {
            "canonical_zh": art["canonical_zh"],
            "canonical_en": art["canonical_en"],
            "era_stratum": art.get("era_stratum", ""),
            "reused_locked_image": locked_img,
            "status": "locked" if locked_img else "planned",
        })

    out = {
        "schema_version": "2.1.0",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "summary": {
            "total_ref_assets": len(manifest_items),
            "character_assets": sum(1 for x in manifest_items if x["asset_kind"] == "character"),
            "artifact_assets": sum(1 for x in manifest_items if x["asset_kind"] == "artifact_architecture"),
            "already_locked_reused": len(EXISTING_LOCKED_CHARS) + len(EXISTING_LOCKED_PLATES),
            "multi_stage_heroes_covered": len(multi_stage_chars),
        },
        "items": manifest_items,
    }
    out_path = DATA_DIR / "ref_manifest.json"
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Seed the 23 already-locked Style 1 assets into PrimaryHost bibleome.movie_char_refs
    char_by_key = {c["char_key"]: c for c in chars_list}
    sql_lines = []
    for ck, img in EXISTING_LOCKED_CHARS.items():
        c = char_by_key.get(ck, {})
        nid = f"'{c['kg_node_id']}'" if c.get("kg_node_id") else "NULL"
        ccls = f"'{c.get('character_class', 'class_3_anonymous_archetype')}'"
        sql_lines.append(
            f"INSERT INTO movie_char_refs (asset_kind, asset_key, stage_id, angle_tag, kg_node_id, character_class, style_id, render_engine, image_path, qc_status) "
            f"VALUES ('character','{ck}','default','front_3q',{nid},{ccls},'style1_fine_contour_line','banana','{img}','locked') "
            f"ON DUPLICATE KEY UPDATE image_path=VALUES(image_path), qc_status='locked';"
        )
    for kind, ak, st, ang, img in EXISTING_LOCKED_PLATES:
        sql_lines.append(
            f"INSERT INTO movie_char_refs (asset_kind, asset_key, stage_id, angle_tag, style_id, render_engine, image_path, qc_status) "
            f"VALUES ('{kind}','{ak}','{st}','{ang}','style1_fine_contour_line','banana','{img}','locked') "
            f"ON DUPLICATE KEY UPDATE image_path=VALUES(image_path), qc_status='locked';"
        )
    r = subprocess.run(
        ["ssh", "-p", "22", "root@127.0.0.1", "mysql bibleome"],
        input="\n".join(sql_lines).encode("utf-8"),
        capture_output=True,
        timeout=30,
    )
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode("utf-8", "ignore"))

    print(json.dumps(out["summary"], ensure_ascii=False, indent=2))
    print(f"Saved {out_path} and seeded {len(sql_lines)} locked Style 1 refs into bibleome.movie_char_refs.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
