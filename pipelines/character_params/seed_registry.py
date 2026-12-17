"""Single source of truth for Bibleome Character Seed Plate Registry:
- 279 Core + Regular Hero Cast (dedicated personal white seed plates; 99 multi-stage = 320 stage plates + 180 single-stage)
- 26 Era Archetype Templates (00_era_archetypes: deterministic Era x Sex x Age-Bucket templates covering 100% of the other 2,775 characters)

Shared by:
  1. scripts/seed_plate_utils.py (Nano Banana 2x2 white seed plate generator)
  2. movie_pipeline/char_cast_binder.py & story_script_gen.py (OIA -> Project 172 bilingual story scripts)
  3. web/character_list.html (mirrors the exact same deterministic mapping rules)
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
SEED_MANIFEST_PATH = ROOT / "seed_plates" / "seed_manifest.json"

ERA_META: dict[str, tuple[str, str, str]] = {
    "patriarchal_nomad": (
        "族長游牧期",
        "Patriarchal Nomad",
        "ankle-length unpatterned nomadic woven wool tunic and coarse pastoral mantle, cloth waist sash, leather thong sandals",
    ),
    "egypt_wilderness": (
        "埃及與曠野期",
        "Egypt & Wilderness",
        "simple sun-weathered ankle linen/wool desert traveler tunic, plain waist cord, leather sandals",
    ),
    "judges_warrior": (
        "士師與戰士期",
        "Judges & Tribal Era",
        "sturdy mid-calf or knee-belted Iron Age highland tunic with leather waist belt and utilitarian cloak",
    ),
    "monarchy_court": (
        "王國宮廷期",
        "Israelite Monarchy Era",
        "ankle-draped Judean Iron Age II woven tunic with understated geometric border hem and structured outer mantle",
    ),
    "prophet_ascetic": (
        "先知苦行期",
        "Prophetic Ascetic Era",
        "austere coarse-woven dark wool mantle over plain ankle tunic with simple leather belt, zero ornament",
    ),
    "exile_scribe": (
        "被擄與歸回文士期",
        "Exile & Persian Return Era",
        "neat ankle-draped Neo-Babylonian/Persian-period Judean tunic with layered shoulder mantle and cloth sash",
    ),
    "nt_galilean_worker": (
        "新約加利利平民期",
        "1st-Century Galilean",
        "simple 1st-century Levantine linen tunic with plain draped himation over-cloak and leather thong sandals",
    ),
    "nt_pharisee_scribe": (
        "新約祭司文士期",
        "1st-Century Priest & Scribe",
        "dignified long 1st-century Judean scribe/priest ankle tunic with bordered tallit/mantle and simple cloth sash",
    ),
    "nt_roman_official": (
        "新約羅馬官員期",
        "1st-Century Roman Provincial",
        "1st-century eastern Roman provincial belted knee/mid-calf tunic with draped military/civic paludamentum cloak and strapped sandals",
    ),
}

# Exact 26 Era Archetype Templates (covering 100.0% of all 2,775 non-core biblical characters)
# Order: 9 eras x (male/female bases + populated elder/youth tiers) = 26 exact templates (7 sheets of 2x2)
ERA_ARCHETYPES_26: list[dict[str, Any]] = [
    # 1. patriarchal_nomad (4)
    {"order": 1,  "era_stratum": "patriarchal_nomad",  "sex": "Male",   "age_bucket": "adult", "zh_suffix": "成年男", "en_suffix": "Adult Man"},
    {"order": 2,  "era_stratum": "patriarchal_nomad",  "sex": "Male",   "age_bucket": "elder", "zh_suffix": "長老男", "en_suffix": "Elder Patriarch"},
    {"order": 3,  "era_stratum": "patriarchal_nomad",  "sex": "Female", "age_bucket": "adult", "zh_suffix": "成年女", "en_suffix": "Adult Woman"},
    {"order": 4,  "era_stratum": "patriarchal_nomad",  "sex": "Female", "age_bucket": "elder", "zh_suffix": "長老女", "en_suffix": "Elder Matriarch"},
    # 2. egypt_wilderness (3)
    {"order": 5,  "era_stratum": "egypt_wilderness",   "sex": "Male",   "age_bucket": "adult", "zh_suffix": "成年男", "en_suffix": "Adult Man"},
    {"order": 6,  "era_stratum": "egypt_wilderness",   "sex": "Male",   "age_bucket": "elder", "zh_suffix": "長老男", "en_suffix": "Elder Man"},
    {"order": 7,  "era_stratum": "egypt_wilderness",   "sex": "Female", "age_bucket": "adult", "zh_suffix": "成年女", "en_suffix": "Adult Woman"},
    # 3. judges_warrior (2)
    {"order": 8,  "era_stratum": "judges_warrior",     "sex": "Male",   "age_bucket": "adult", "zh_suffix": "成年男", "en_suffix": "Adult Man"},
    {"order": 9,  "era_stratum": "judges_warrior",     "sex": "Female", "age_bucket": "adult", "zh_suffix": "成年女", "en_suffix": "Adult Woman"},
    # 4. monarchy_court (4)
    {"order": 10, "era_stratum": "monarchy_court",     "sex": "Male",   "age_bucket": "adult", "zh_suffix": "成年男", "en_suffix": "Adult Man"},
    {"order": 11, "era_stratum": "monarchy_court",     "sex": "Male",   "age_bucket": "elder", "zh_suffix": "長老男", "en_suffix": "Elder Man"},
    {"order": 12, "era_stratum": "monarchy_court",     "sex": "Male",   "age_bucket": "youth", "zh_suffix": "少年男", "en_suffix": "Youth"},
    {"order": 13, "era_stratum": "monarchy_court",     "sex": "Female", "age_bucket": "adult", "zh_suffix": "成年女", "en_suffix": "Adult Woman"},
    # 5. prophet_ascetic (3)
    {"order": 14, "era_stratum": "prophet_ascetic",    "sex": "Male",   "age_bucket": "adult", "zh_suffix": "成年男", "en_suffix": "Adult Man"},
    {"order": 15, "era_stratum": "prophet_ascetic",    "sex": "Male",   "age_bucket": "elder", "zh_suffix": "長老男", "en_suffix": "Elder Man"},
    {"order": 16, "era_stratum": "prophet_ascetic",    "sex": "Female", "age_bucket": "adult", "zh_suffix": "成年女", "en_suffix": "Adult Woman"},
    # 6. exile_scribe (3)
    {"order": 17, "era_stratum": "exile_scribe",       "sex": "Male",   "age_bucket": "adult", "zh_suffix": "成年男", "en_suffix": "Adult Man"},
    {"order": 18, "era_stratum": "exile_scribe",       "sex": "Male",   "age_bucket": "elder", "zh_suffix": "長老男", "en_suffix": "Elder Man"},
    {"order": 19, "era_stratum": "exile_scribe",       "sex": "Female", "age_bucket": "adult", "zh_suffix": "成年女", "en_suffix": "Adult Woman"},
    # 7. nt_galilean_worker (3)
    {"order": 20, "era_stratum": "nt_galilean_worker", "sex": "Male",   "age_bucket": "adult", "zh_suffix": "成年男", "en_suffix": "Adult Man"},
    {"order": 21, "era_stratum": "nt_galilean_worker", "sex": "Male",   "age_bucket": "elder", "zh_suffix": "長老男", "en_suffix": "Elder Man"},
    {"order": 22, "era_stratum": "nt_galilean_worker", "sex": "Female", "age_bucket": "adult", "zh_suffix": "成年女", "en_suffix": "Adult Woman"},
    # 8. nt_pharisee_scribe (2)
    {"order": 23, "era_stratum": "nt_pharisee_scribe", "sex": "Male",   "age_bucket": "adult", "zh_suffix": "成年男", "en_suffix": "Adult Man"},
    {"order": 24, "era_stratum": "nt_pharisee_scribe", "sex": "Female", "age_bucket": "adult", "zh_suffix": "成年女", "en_suffix": "Adult Woman"},
    # 9. nt_roman_official (2)
    {"order": 25, "era_stratum": "nt_roman_official",  "sex": "Male",   "age_bucket": "adult", "zh_suffix": "成年男", "en_suffix": "Adult Man"},
    {"order": 26, "era_stratum": "nt_roman_official",  "sex": "Female", "age_bucket": "adult", "zh_suffix": "成年女", "en_suffix": "Adult Woman"},
]

for _a in ERA_ARCHETYPES_26:
    _era = _a["era_stratum"]
    _sex_l = _a["sex"].lower()
    _age = _a["age_bucket"]
    _ezh, _een, _garm = ERA_META[_era]
    _akey = f"arch__{_era}__{_sex_l}__{_age}"
    _a["archetype_key"] = _akey
    _a["canonical_zh"] = f"{_ezh}・{_a['zh_suffix']}"
    _a["canonical_en"] = f"{_een} — {_a['en_suffix']}"
    _a["garment_cue_en"] = _garm
    _a["default_web_url"] = f"/seed_plates/00_era_archetypes/{_a['order']:02d}_{_akey}.png"

ARCHETYPES_BY_KEY: dict[str, dict[str, Any]] = {a["archetype_key"]: a for a in ERA_ARCHETYPES_26}


def normalize_age_bucket(age_stage: str | None) -> str:
    a = str(age_stage or "").strip().lower()
    if a in ("youth", "child", "infant"):
        return "youth"
    if a in ("aged_patriarch", "elder"):
        return "elder"
    return "adult"


def resolve_archetype_key(
    era_stratum: str | None,
    sex: str | None,
    age_stage: str | None = "prime_adult",
) -> str:
    """Deterministically map ANY (era_stratum, sex, age_stage) to one of the exact 26 Era Archetype Templates."""
    era = str(era_stratum or "monarchy_court").strip()
    if era not in ERA_META:
        era = "monarchy_court"
    sex_l = "female" if str(sex or "").strip().lower() == "female" else "male"
    age_b = normalize_age_bucket(age_stage)

    cand = f"arch__{era}__{sex_l}__{age_b}"
    if cand in ARCHETYPES_BY_KEY:
        return cand
    # Deterministic fallback within the same (era, sex) -> adult base (all 18 era x sex adult bases exist)
    return f"arch__{era}__{sex_l}__adult"


# Household-name biblical figures whose canonical name appears <10 times (e.g., Eve called "the woman", Prophet Ezekiel)
ICONIC_CORE_OVERRIDES: frozenset[str] = frozenset({
    "eve", "abel", "rahab", "delilah", "ezekiel", "priscilla", "aquila", "lydia", "philemon",
})


def is_core_regular_item(item: dict[str, Any]) -> bool:
    """Return True if a character_list_web.json item belongs to the Core + Regular Hero Cast (288 total = 279 rule + 9 iconic overrides):
    Class 1 (explicit biblical appearance) OR Multi-stage (>=2 life stages) OR mention_count >= 10 OR iconic override.
    """
    if item.get("char_key") in ICONIC_CORE_OVERRIDES:
        return True
    sp = item.get("spec") or {}
    if sp.get("character_class") == "class_1_explicit_appearance":
        return True
    if len(sp.get("life_stage_variants") or []) >= 2:
        return True
    if int(item.get("mention_count") or 0) >= 10:
        return True
    return False


@lru_cache(maxsize=2)
def load_character_registry_index(data_dir: str | Path = DATA_DIR) -> dict[str, dict[str, Any]]:
    """Load char_key -> {rank, sex, mention_count, is_core_279, has_multistage, era_stratum, age_stage, archetype_key}."""
    p = Path(data_dir) / "character_list_web.json"
    items = json.loads(p.read_text(encoding="utf-8")).get("items", [])
    idx: dict[str, dict[str, Any]] = {}
    for it in items:
        ck = it["char_key"]
        sp = it.get("spec") or {}
        dna = sp.get("default_dna") or {}
        era = (dna.get("era_garment_cut") or {}).get("era_stratum", "monarchy_court")
        age = (dna.get("body_proportion") or {}).get("age_stage", "prime_adult")
        sex = it.get("sex") or "Male"
        stages = sp.get("life_stage_variants") or []
        idx[ck] = {
            "rank": int(it.get("rank") or 0),
            "sex": sex,
            "mention_count": int(it.get("mention_count") or 0),
            "is_core_279": is_core_regular_item(it),
            "has_multistage": len(stages) >= 2,
            "stage_ids": [s.get("stage_id") for s in stages if s.get("stage_id")],
            "era_stratum": era,
            "age_stage": age,
            "archetype_key": resolve_archetype_key(era, sex, age),
        }
    return idx


def load_seed_manifest_cached(manifest_path: Path = SEED_MANIFEST_PATH) -> dict[str, Any]:
    if manifest_path.exists():
        return json.loads(manifest_path.read_text(encoding="utf-8"))
    return {"characters": {}, "character_stages": {}, "character_archetypes": {}, "visual": {}}


def resolve_character_seed_ref(
    char_key: str,
    *,
    stage_id: Optional[str] = None,
    era_stratum: Optional[str] = None,
    sex: Optional[str] = None,
    age_stage: Optional[str] = None,
    manifest: Optional[dict[str, Any]] = None,
    data_dir: Path = DATA_DIR,
) -> dict[str, Any]:
    """Resolve the authoritative white seed plate binding for ANY of the 3,054 characters:
    - Core 279 Hero Cast -> seed_tier='hero_279' (exact stage plate if multi-stage, else character plate)
    - Other 2,775 chars  -> seed_tier='era_archetype' (one of the exact 26 Era Archetype Templates)
    """
    reg = load_character_registry_index(data_dir)
    meta = reg.get(char_key)
    m = manifest if manifest is not None else load_seed_manifest_cached()

    eff_era = era_stratum or (meta["era_stratum"] if meta else "monarchy_court")
    eff_sex = sex or (meta["sex"] if meta else "Male")
    eff_age = age_stage or (meta["age_stage"] if meta else "prime_adult")
    arch_key = resolve_archetype_key(eff_era, eff_sex, eff_age)
    arch_meta = ARCHETYPES_BY_KEY[arch_key]

    if meta and meta["is_core_279"]:
        rank = meta["rank"]
        # Prefer exact stage plate when stage_id is present for a multi-stage hero
        if stage_id and stage_id in meta["stage_ids"]:
            sk = f"{char_key}__{stage_id}"
            st_entry = (m.get("character_stages") or {}).get(sk)
            if st_entry and st_entry.get("web_url"):
                ver = f"?v={st_entry['v']}" if st_entry.get("v") else ""
                url = f"{st_entry['web_url']}{ver}"
                ready = True
            else:
                url = f"/seed_plates/00_characters/stages/{rank:03d}_{char_key}__{stage_id}.png"
                ready = False
            return {
                "seed_tier": "hero_279",
                "seed_plate_key": sk,
                "archetype_key": None,
                "fallback_archetype_key": arch_key,
                "seed_plate_url": url,
                "seed_plate_ready": ready,
            }
        c_entry = (m.get("characters") or {}).get(char_key)
        if c_entry and c_entry.get("web_url"):
            ver = f"?v={c_entry['v']}" if c_entry.get("v") else ""
            url = f"{c_entry['web_url']}{ver}"
            ready = True
        else:
            url = f"/seed_plates/00_characters/{rank:03d}_{char_key}.png"
            ready = False
        return {
            "seed_tier": "hero_279",
            "seed_plate_key": char_key,
            "archetype_key": None,
            "fallback_archetype_key": arch_key,
            "seed_plate_url": url,
            "seed_plate_ready": ready,
        }

    # Non-core character -> bind deterministically to one of the 26 Era Archetype Templates
    a_entry = (m.get("character_archetypes") or {}).get(arch_key)
    if a_entry and a_entry.get("web_url"):
        ver = f"?v={a_entry['v']}" if a_entry.get("v") else ""
        url = f"{a_entry['web_url']}{ver}"
        ready = True
    else:
        url = arch_meta["default_web_url"]
        ready = False
    return {
        "seed_tier": "era_archetype",
        "seed_plate_key": arch_key,
        "archetype_key": arch_key,
        "archetype_label_zh": arch_meta["canonical_zh"],
        "archetype_label_en": arch_meta["canonical_en"],
        "seed_plate_url": url,
        "seed_plate_ready": ready,
    }
