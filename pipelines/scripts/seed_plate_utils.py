#!/usr/bin/env python3
"""Reusable utilities for generating, splitting, indexing, and syncing Nano Banana 2x2 white-background seed plates.

Plan A (2026-12-16):
- Every multi-stage character (life_stage_variants >= 2; 99 major biblical figures, 320 life stages total)
  gets its OWN dedicated same-person 2x2 continuity sheet so all stages share coherent Visual DNA:
    * 4-stage chars (26): 4 quadrants = 4 life stages
    * 3-stage chars (70): Q1 = canonical default portrait + Q2..Q4 = 3 life stages
    * 2-stage chars (3):  Q1 = canonical default portrait + Q2..Q3 = 2 life stages + Q4 = pure blank #FFFFFF
- Single-stage characters (2,955) are packed 4 per 2x2 sheet in exact web rank order.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(".")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from character_params.seed_registry import ERA_ARCHETYPES_26, is_core_regular_item

DATA_DIR = ROOT / "data"
OUT_DIR = ROOT / "seed_plates"
WEB_DIR = OUT_DIR / "_web_deploy"
SHEETS_DIR = OUT_DIR / "_sheets_2x2"

VISUAL_DOMAINS: list[tuple[str, str, str]] = [
    ("01_artifact_architecture", "artifact_architecture", "artifacts"),
    ("02_daily_realia", "daily_realia", "daily_realia"),
    ("03_topography_template", "topography_template", "topography_templates"),
    ("04_vision_apocalyptic", "vision_apocalyptic", "visions"),
    ("05_fauna_flora", "fauna_flora", "fauna_flora"),
    ("06_era_costumes", "era_costumes", "era_costumes"),
    ("07_miracles_fx", "miracles_fx", "miracles_fx"),
    ("08_crowds_formations", "crowds_formations", "crowds_formations"),
    ("09_gestures_rituals", "gestures_rituals", "gestures_rituals"),
    ("10_lighting_atmosphere", "lighting_atmosphere", "lighting_atmosphere"),
    ("11_genre_cinematography", "genre_cinematography", "genre_cinematography"),
    ("12_spatial_journeys", "spatial_journeys", "spatial_journeys"),
    ("13_soundscape_cadence", "soundscape_cadence", "soundscape_cadence"),
]

_QUAD_NAMES = ["TOP-LEFT", "TOP-RIGHT", "BOTTOM-LEFT", "BOTTOM-RIGHT"]


def short_zh_slug(zh: str) -> str:
    s = re.split(r"[（(—–\-：:vs]", zh or "")[0].strip()
    s = re.sub(r"[\\/:*?\"<>|\s]+", "", s)
    return s[:16] or "plate"


def load_manifest() -> dict[str, Any]:
    mp = OUT_DIR / "seed_manifest.json"
    if mp.exists():
        m = json.loads(mp.read_text(encoding="utf-8"))
        m.setdefault("characters", {})
        m.setdefault("character_stages", {})
        m.setdefault("character_archetypes", {})
        m.setdefault("visual", {})
        return m
    return {
        "schema_version": "1.2.0",
        "generator": "nano_banana_2x2_white_seed",
        "total_categories": 15,
        "total_plates": 0,
        "characters": {},
        "character_stages": {},
        "character_archetypes": {},
        "visual": {},
        "categories": [],
    }


def save_manifest(manifest: dict[str, Any]) -> None:
    manifest["schema_version"] = "1.2.0"
    manifest.setdefault("characters", {})
    manifest.setdefault("character_stages", {})
    manifest.setdefault("character_archetypes", {})
    manifest.setdefault("visual", {})
    # Count unique web URLs so 4-stage representative aliases don't double-count plates
    uniq_urls = set()
    for bucket_name in ("visual", "characters", "character_stages", "character_archetypes"):
        for entry in manifest[bucket_name].values():
            if isinstance(entry, dict) and entry.get("web_url"):
                uniq_urls.add(entry["web_url"])
    manifest["total_plates"] = len(uniq_urls)
    txt = json.dumps(manifest, ensure_ascii=False, indent=2)
    (OUT_DIR / "seed_manifest.json").write_text(txt, encoding="utf-8")
    WEB_DIR.mkdir(parents=True, exist_ok=True)
    (WEB_DIR / "seed_manifest.json").write_text(txt, encoding="utf-8")


def _describe_visual_item(dom_key: str, item: dict[str, Any]) -> str:
    en = item.get("canonical_en", "")
    desc = (
        item.get("silhouette_geometry")
        or item.get("visual_directive")
        or item.get("vision_frame_boundary")
        or item.get("composition_scale_cue")
        or en
    )
    desc = re.sub(r"\([^)]{0,40}\)", "", str(desc))
    desc = re.sub(r"minimalist fine ink contour outline depicting\s*", "", desc, flags=re.I)
    desc = " ".join(desc.split())[:260]
    locks = [
        l
        for l in (item.get("anti_anachronism_locks") or item.get("anti_fantasy_locks") or [])[:2]
        if "avoid modern anachronism:" not in l.lower()
    ]
    lock_str = ("; AVOID: " + ", ".join(locks)) if locks else ""
    extra = ""
    if dom_key == "vision_apocalyptic" and item.get("theophany_void_lock"):
        extra = " (THEOPHANY VOID LOCK: ZERO anthropomorphic deity or bearded figure; leave upper center blank pure white)"
    elif dom_key in ("era_costumes", "gestures_rituals"):
        extra = " (faceless smooth blank head contour, zero facial features)"
    return f"{en}: {desc}{extra}{lock_str}"


def _clean_visual_phrase(text: str, max_len: int = 120) -> str:
    s = re.sub(r"\([^)]{0,40}\)", "", str(text or ""))
    s = " ".join(s.split())
    return s[:max_len]


def _describe_character_dna(
    item: dict[str, Any],
    dna: dict[str, Any],
    stage_label_en: str | None = None,
) -> str:
    bp = dna.get("body_proportion") or {}
    ps = dna.get("posture_silhouette") or {}
    eg = dna.get("era_garment_cut") or {}

    anchor_parts = []
    for a in (dna.get("canonical_anchors") or [])[:2]:
        if isinstance(a, dict):
            vi = _clean_visual_phrase(a.get("visual_instruction") or a.get("name") or "", 90)
            if vi:
                anchor_parts.append(vi)
    anc_str = f", props/anchors: {'; '.join(anchor_parts)}" if anchor_parts else ""

    # Use authoritative KG sex field ('Male' / 'Female') directly — NEVER substring-match brief_zh ('母：' appears on almost every male bio!)
    sex_raw = str(item.get("sex") or (item.get("spec") or {}).get("sex") or "").strip().lower()
    is_female = sex_raw == "female"

    age_stage = bp.get("age_stage", "prime_adult")
    height_tier = bp.get("height_tier", "average")
    build = bp.get("build", "average")
    posture = ps.get("spine_angle", "upright_still")
    head_ori = ps.get("head_orientation", "profile_right")
    hand_sig = _clean_visual_phrase(ps.get("hand_signature", ""), 90)
    era_stratum = eg.get("era_stratum", "monarchy_court")
    hemline = eg.get("hemline_length", "ankle_draped")
    texture = eg.get("texture_code", "plain_unadorned")
    headwear = _clean_visual_phrase(eg.get("headwear_or_hair", ""), 90)
    belt = _clean_visual_phrase(eg.get("belt_or_strap", ""), 60)

    stage_prefix = f"[{_clean_visual_phrase(stage_label_en, 50)}] " if stage_label_en else ""
    hand_clause = f", hands: {hand_sig}" if hand_sig else ""
    belt_clause = f", belt: {belt}" if belt and belt.lower() != "none" else ""
    headwear_clause = f", headwear/hair: {headwear}" if headwear else ""

    if is_female:
        return (
            f"{stage_prefix}Full-body {age_stage} FEMALE biblical-era woman "
            f"(height={height_tier}, build={build}, feminine proportions), "
            f"posture={posture}, orientation={head_ori}{hand_clause}, "
            f"wearing {era_stratum} {hemline} modest ancient Levantine woman's draped tunic ({texture}){belt_clause}{headwear_clause}{anc_str}, "
            f"respectful FACELESS silhouette (smooth blank face contour, zero facial features, NO halo)."
        )

    # Male figure — explicitly enforce masculine silhouette while respecting Exodus 34 veiled Moses ONLY when headwear specifies wearing a veil (not "no veil")
    hw_low = headwear.lower()
    has_explicit_face_veil = ("veil" in hw_low) and ("no veil" not in hw_low) and ("without veil" not in hw_low)
    if age_stage in ("child", "infant"):
        age_beard_cue = "young boy's clean-shaven contour and short cropped ancient Near Eastern hair, youthful masculine stature"
    elif age_stage == "youth":
        age_beard_cue = "clean-shaven youthful masculine jaw contour and short cropped ancient Near Eastern hair"
    elif age_stage in ("aged_patriarch", "elder"):
        age_beard_cue = "distinctly masculine elder bearded jaw contour (full clean ink beard outline) and weathered elder posture"
    else:
        age_beard_cue = "distinctly masculine bearded jaw contour (clean ink beard outline) and short cropped ancient Near Eastern hair"

    anti_fem_lock = (
        "broad squared masculine shoulders and male frame (NOT feminine), wearing the specified ceremonial cloth veil over his face"
        if has_explicit_face_veil
        else "broad squared masculine shoulders and male frame, NO feminine head-veil, NO woman's dress"
    )

    return (
        f"{stage_prefix}Full-body {age_stage} MALE biblical-era man "
        f"(height={height_tier}, build={build}, {anti_fem_lock}), "
        f"posture={posture}, orientation={head_ori}{hand_clause}, "
        f"{age_beard_cue}, wearing {era_stratum} {hemline} masculine belted tunic/mantle ({texture}){belt_clause}{headwear_clause}{anc_str}, "
        f"respectful FACELESS silhouette (smooth blank face area above beard contour, zero eyes/nose/mouth, NO halo)."
    )


def _describe_character_item(item: dict[str, Any], full_spec: dict[str, Any]) -> str:
    spec = item.get("spec") or full_spec or {}
    dna = spec.get("default_dna") or {}
    return _describe_character_dna(item, dna, stage_label_en=None)


def _pick_representative_stage_index(stages: list[dict[str, Any]]) -> int:
    """For 4-stage characters (no separate default quadrant), pick the most iconic adult stage as card default."""
    preferred = ("prime_adult", "mature_leader")
    for idx, st in enumerate(stages):
        age = ((st.get("visual_dna") or {}).get("body_proportion") or {}).get("age_stage", "")
        if age in preferred:
            return idx
    return 1 if len(stages) > 1 else 0


def _describe_archetype_item(arch: dict[str, Any]) -> str:
    is_female = arch["sex"].lower() == "female"
    age_b = arch["age_bucket"]
    garm = arch["garment_cue_en"]
    en_title = arch["canonical_en"]
    if is_female:
        age_desc = "weathered elder matriarch" if age_b == "elder" else "prime adult"
        return (
            f"[{en_title}] Full-body {age_desc} FEMALE biblical-era woman "
            f"(average stature, modest feminine proportions, calm upright three-quarter standing silhouette), "
            f"wearing {garm}, modest draped ancient Levantine head-veil, "
            f"respectful FACELESS silhouette (smooth blank face contour, zero facial features, NO halo, NO royal crown)."
        )
    if age_b == "youth":
        age_desc = "youthful adolescent"
        beard_cue = "clean-shaven youthful masculine jaw contour and short cropped ancient Near Eastern hair"
    elif age_b == "elder":
        age_desc = "weathered elder patriarch"
        beard_cue = "distinctly masculine full elder bearded jaw contour (clean ink beard outline), slightly dignified elder posture, holding plain wooden walking staff"
    else:
        age_desc = "prime adult"
        beard_cue = "distinctly masculine bearded jaw contour (clean ink beard outline) and short cropped ancient Near Eastern hair"
    return (
        f"[{en_title}] Full-body {age_desc} MALE biblical-era man "
        f"(average stature, broad squared masculine shoulders and male frame, NO feminine head-veil, NO woman's dress), "
        f"calm upright three-quarter standing silhouette, {beard_cue}, wearing {garm}, "
        f"respectful FACELESS silhouette (smooth blank face area above beard contour, zero eyes/nose/mouth, NO halo)."
    )


def build_pending_batches(scope: str = "core_279", max_characters: int = 3054) -> list[dict[str, Any]]:
    """Build ordered list of pending 2x2 batches in exact web display order.

    Order when scope='core_279' or 'all':
      1. Any remaining /visual/ domains (01..13)
      2. Plan A: Multi-stage characters (99 major biblical figures, 1 dedicated same-person 2x2 sheet each)
      3. 26 Era Archetype Templates (00_era_archetypes, 7 sheets of 2x2 -> covers all 2,775 non-core characters)
      4. Single-stage Core+Regular Hero Cast (the remaining 180 of 279 core+regular characters, packed 4 per 2x2 sheet)
    Pass scope='all_3054' only if explicitly requesting individual plates beyond the 279 core cap.
    """
    manifest = load_manifest()
    done_vis = set(manifest.get("visual", {}).keys())
    done_chr = set(manifest.get("characters", {}).keys())
    done_stg = set(manifest.get("character_stages", {}).keys())
    done_arch = set(manifest.get("character_archetypes", {}).keys())

    vp = json.loads((DATA_DIR / "bible_visual_params_all.json").read_text(encoding="utf-8"))
    cl = json.loads((DATA_DIR / "character_list_web.json").read_text(encoding="utf-8"))
    all_c = {
        c["char_key"]: c
        for c in json.loads((DATA_DIR / "all_characters_3054.json").read_text(encoding="utf-8"))["characters"]
    }

    batches: list[dict[str, Any]] = []

    # 1) Visual domains (01..13)
    if scope in ("visual_all", "core_279", "all", "all_3054"):
        for folder, dom_key, src_key in VISUAL_DOMAINS:
            items = vp.get(src_key, [])
            pending_items = [
                (idx, it)
                for idx, it in enumerate(items, 1)
                if it["item_key"] not in done_vis
            ]
            for b_i in range(0, len(pending_items), 4):
                chunk = pending_items[b_i : b_i + 4]
                start_no = chunk[0][0]
                end_no = chunk[-1][0]
                quad_lines = []
                meta_items = []
                for q_idx, (order_no, it) in enumerate(chunk):
                    quad_lines.append(f"{q_idx + 1}. {_QUAD_NAMES[q_idx]}: {_describe_visual_item(dom_key, it)}")
                    meta_items.append({
                        "order": order_no,
                        "item_key": it["item_key"],
                        "canonical_zh": it.get("canonical_zh", ""),
                        "canonical_en": it.get("canonical_en", ""),
                        "target_bucket": "visual",
                    })
                for q_idx in range(len(chunk), 4):
                    quad_lines.append(f"{q_idx + 1}. {_QUAD_NAMES[q_idx]}: Leave this quadrant 100% pure blank empty white (#FFFFFF).")
                batches.append({
                    "batch_id": f"{folder}_{start_no:03d}-{end_no:03d}",
                    "kind": "visual",
                    "folder": folder,
                    "domain": dom_key,
                    "sheet_tag": f"{folder}_{start_no:03d}_{end_no:03d}_2x2",
                    "items": meta_items,
                    "prompt": _make_2x2_prompt(folder, quad_lines),
                })

    # 2) Plan A: Multi-stage characters (dedicated 1-character same-person 2x2 turnaround sheet)
    if scope in ("characters_multistage", "characters_top100", "core_279", "all", "all_3054"):
        char_items = cl.get("items", [])[:max_characters]
        for order_no, it in enumerate(char_items, 1):
            ck = it["char_key"]
            sp = it.get("spec") or all_c.get(ck, {})
            stages = sp.get("life_stage_variants") or []
            if len(stages) < 2:
                continue

            stage_keys = [f"{ck}__{st['stage_id']}" for st in stages]
            all_stages_done = all(sk in done_stg for sk in stage_keys)
            if all_stages_done and ck in done_chr:
                continue

            quad_lines: list[str] = []
            meta_items: list[dict[str, Any]] = []

            if len(stages) >= 4:
                rep_idx = _pick_representative_stage_index(stages[:4])
                for q_idx, st in enumerate(stages[:4]):
                    st_id = st["stage_id"]
                    st_zh = st.get("label_zh", st_id)
                    st_en = st.get("label_en", st_id)
                    quad_lines.append(
                        f"{q_idx + 1}. {_QUAD_NAMES[q_idx]}: "
                        + _describe_character_dna(it, st.get("visual_dna") or sp.get("default_dna") or {}, stage_label_en=f"Stage {q_idx + 1}: {st_en}")
                    )
                    meta_items.append({
                        "order": order_no,
                        "item_key": f"{ck}__{st_id}",
                        "char_key": ck,
                        "stage_id": st_id,
                        "stage_idx": q_idx,
                        "stage_label_zh": st_zh,
                        "stage_label_en": st_en,
                        "scripture_range": st.get("scripture_range", ""),
                        "canonical_zh": it.get("canonical_zh", ""),
                        "canonical_en": it.get("canonical_en", ""),
                        "target_bucket": "character_stages",
                        "also_set_char_default": (q_idx == rep_idx),
                    })
                sheet_tag = f"00_characters_{order_no:03d}_{ck}_4stages_2x2"
            else:
                quad_lines.append(
                    f"1. {_QUAD_NAMES[0]}: "
                    + _describe_character_dna(it, sp.get("default_dna") or {}, stage_label_en="Canonical Core Portrait")
                )
                meta_items.append({
                    "order": order_no,
                    "item_key": ck,
                    "char_key": ck,
                    "canonical_zh": it.get("canonical_zh", ""),
                    "canonical_en": it.get("canonical_en", ""),
                    "target_bucket": "characters",
                })
                for s_idx, st in enumerate(stages[:3]):
                    q_idx = s_idx + 1
                    st_id = st["stage_id"]
                    st_zh = st.get("label_zh", st_id)
                    st_en = st.get("label_en", st_id)
                    quad_lines.append(
                        f"{q_idx + 1}. {_QUAD_NAMES[q_idx]}: "
                        + _describe_character_dna(it, st.get("visual_dna") or sp.get("default_dna") or {}, stage_label_en=f"Stage {s_idx + 1}: {st_en}")
                    )
                    meta_items.append({
                        "order": order_no,
                        "item_key": f"{ck}__{st_id}",
                        "char_key": ck,
                        "stage_id": st_id,
                        "stage_idx": s_idx,
                        "stage_label_zh": st_zh,
                        "stage_label_en": st_en,
                        "scripture_range": st.get("scripture_range", ""),
                        "canonical_zh": it.get("canonical_zh", ""),
                        "canonical_en": it.get("canonical_en", ""),
                        "target_bucket": "character_stages",
                    })
                for q_idx in range(len(meta_items), 4):
                    quad_lines.append(f"{q_idx + 1}. {_QUAD_NAMES[q_idx]}: Leave this quadrant 100% pure blank empty white (#FFFFFF).")
                sheet_tag = f"00_characters_{order_no:03d}_{ck}_{len(stages)}stages_2x2"

            batches.append({
                "batch_id": f"00_char_stages_{order_no:03d}_{ck}",
                "kind": "character_multistage",
                "folder": "00_characters",
                "domain": "characters",
                "char_key": ck,
                "stage_count": len(stages),
                "sheet_tag": sheet_tag,
                "items": meta_items,
                "prompt": _make_multistage_2x2_prompt(it, len(stages), quad_lines),
            })

    # 3) 26 Era Archetype Templates (00_era_archetypes — covers all 2,775 non-core characters)
    if scope in ("era_archetypes", "core_279", "all", "all_3054"):
        pending_arch = [a for a in ERA_ARCHETYPES_26 if a["archetype_key"] not in done_arch]
        for b_i in range(0, len(pending_arch), 4):
            chunk = pending_arch[b_i : b_i + 4]
            start_no = chunk[0]["order"]
            end_no = chunk[-1]["order"]
            quad_lines = []
            meta_items = []
            for q_idx, arch in enumerate(chunk):
                quad_lines.append(f"{q_idx + 1}. {_QUAD_NAMES[q_idx]}: {_describe_archetype_item(arch)}")
                meta_items.append({
                    "order": arch["order"],
                    "item_key": arch["archetype_key"],
                    "era_stratum": arch["era_stratum"],
                    "sex": arch["sex"],
                    "age_bucket": arch["age_bucket"],
                    "canonical_zh": arch["canonical_zh"],
                    "canonical_en": arch["canonical_en"],
                    "target_bucket": "character_archetypes",
                })
            for q_idx in range(len(chunk), 4):
                quad_lines.append(f"{q_idx + 1}. {_QUAD_NAMES[q_idx]}: Leave this quadrant 100% pure blank empty white (#FFFFFF).")
            batches.append({
                "batch_id": f"00_era_archetypes_{start_no:02d}-{end_no:02d}",
                "kind": "character_archetypes",
                "folder": "00_era_archetypes",
                "domain": "character_archetypes",
                "sheet_tag": f"00_era_archetypes_{start_no:02d}_{end_no:02d}_2x2",
                "items": meta_items,
                "prompt": _make_2x2_prompt("00_era_archetypes", quad_lines),
            })

    # 4) Single-stage characters (Core 279 cap by default; full 3054 only when scope='all_3054')
    if scope in ("characters_core_single", "characters_top100", "core_279", "all", "all_3054"):
        core_only = scope in ("characters_core_single", "core_279", "all")
        char_items = cl.get("items", [])[:max_characters]
        pending_single = []
        for order_no, it in enumerate(char_items, 1):
            ck = it["char_key"]
            sp = it.get("spec") or all_c.get(ck, {})
            stages = sp.get("life_stage_variants") or []
            if len(stages) >= 2:
                continue  # Handled in Priority 2 multi-stage pass
            if core_only and not is_core_regular_item(it):
                continue  # Non-core characters use the 26 Era Archetype Templates!
            if ck not in done_chr:
                pending_single.append((order_no, it))

        for b_i in range(0, len(pending_single), 4):
            chunk = pending_single[b_i : b_i + 4]
            start_no = chunk[0][0]
            end_no = chunk[-1][0]
            quad_lines = []
            meta_items = []
            for q_idx, (order_no, it) in enumerate(chunk):
                ck = it["char_key"]
                quad_lines.append(f"{q_idx + 1}. {_QUAD_NAMES[q_idx]}: {_describe_character_item(it, all_c.get(ck, {}))}")
                meta_items.append({
                    "order": order_no,
                    "item_key": ck,
                    "char_key": ck,
                    "canonical_zh": it.get("canonical_zh", ""),
                    "canonical_en": it.get("canonical_en", ""),
                    "target_bucket": "characters",
                })
            for q_idx in range(len(chunk), 4):
                quad_lines.append(f"{q_idx + 1}. {_QUAD_NAMES[q_idx]}: Leave this quadrant 100% pure blank empty white (#FFFFFF).")
            batches.append({
                "batch_id": f"00_characters_{start_no:03d}-{end_no:03d}",
                "kind": "characters",
                "folder": "00_characters",
                "domain": "characters",
                "sheet_tag": f"00_characters_{start_no:03d}_{end_no:03d}_2x2",
                "items": meta_items,
                "prompt": _make_2x2_prompt("00_characters", quad_lines),
            })

    return batches


def _make_2x2_prompt(folder: str, quad_lines: list[str]) -> str:
    return (
        f"Generate ONE 1:1 square high-resolution 2x2 contact sheet ({folder}) of minimalist architectural "
        "fine black ink contour line drawings on a PURE SOLID WHITE (#FFFFFF) background.\n\n"
        "CRITICAL LAYOUT RULES:\n"
        "- Pure solid #FFFFFF white background everywhere.\n"
        "- STRICT 2x2 invisible quadrant layout (Top-Left, Top-Right, Bottom-Left, Bottom-Right).\n"
        "- NO borders, NO dividing lines, NO grid boxes, NO frames, NO text, NO numbers, NO labels, NO shadows.\n"
        "- Leave generous empty pure white margin around EVERY subject so ZERO ink touches the 50% vertical or horizontal centerlines.\n"
        "- Style: Ultra-clean minimalist architectural fine black ink contour line art, crisp uniform lines, zero color fills, zero gray smudges, ALL human figures MUST be respectful FACELESS silhouettes (blank smooth head contours, zero facial features, NO halos).\n\n"
        "THE 4 QUADRANTS:\n"
        + "\n".join(quad_lines)
        + "\n\nSave the image and return ONLY the absolute saved file path."
    )


def _make_multistage_2x2_prompt(item: dict[str, Any], stage_count: int, quad_lines: list[str]) -> str:
    sex_raw = str(item.get("sex") or "").strip().lower()
    gender_word = "FEMALE woman" if sex_raw == "female" else "MALE man"
    return (
        f"Generate ONE 1:1 square high-resolution 2x2 SAME-PERSON LIFE-STAGE CONTINUITY SHEET "
        f"(one single {gender_word} shown across progressive biblical life stages) of minimalist architectural "
        "fine black ink contour line drawings on a PURE SOLID WHITE (#FFFFFF) background.\n\n"
        "CRITICAL CONTINUITY & LAYOUT RULES:\n"
        f"- ALL populated quadrants depict the EXACT SAME SINGLE {gender_word} evolving naturally across life stages "
        "(preserve consistent ink line weight, recognizable body/silhouette lineage, and clear visual progression in age, posture, attire, and props between quadrants).\n"
        "- Pure solid #FFFFFF white background everywhere.\n"
        "- STRICT 2x2 invisible quadrant layout (Top-Left, Top-Right, Bottom-Left, Bottom-Right).\n"
        "- NO borders, NO dividing lines, NO grid boxes, NO frames, NO text, NO numbers, NO labels, NO shadows, NO arrows.\n"
        "- Leave generous empty pure white margin around EVERY figure so ZERO ink touches the 50% vertical or horizontal centerlines.\n"
        "- Style: Ultra-clean minimalist architectural fine black ink contour line art, crisp uniform lines, zero color fills, zero gray smudges, ALL figures MUST be respectful FACELESS silhouettes (blank smooth face area, zero eyes/nose/mouth, NO halos).\n\n"
        "THE 4 QUADRANTS:\n"
        + "\n".join(quad_lines)
        + "\n\nSave the image and return ONLY the absolute saved file path."
    )


def split_and_save_batch(batch: dict[str, Any], src_image_path: str | Path) -> dict[str, Any]:
    """Run image splitting in /usr/bin/python3 (which has PIL+numpy) so workflow runtime stays 100% stdlib."""
    payload = json.dumps({"batch": batch, "src_image_path": str(src_image_path)}, ensure_ascii=False)
    r = subprocess.run(
        ["/usr/bin/python3", str(Path(__file__).resolve()), "--split-stdin"],
        input=payload,
        capture_output=True,
        text=True,
        timeout=120,
    )
    if r.returncode != 0:
        raise RuntimeError(f"split helper failed ({r.returncode}): {r.stderr[:400]}")
    return json.loads(r.stdout.strip().splitlines()[-1])


def _split_and_save_batch_impl(batch: dict[str, Any], src_image_path: str | Path) -> dict[str, Any]:
    """Split a generated 2x2 sheet image into clean 1024x1024 #FFFFFF PNGs and update seed_manifest.json."""
    import numpy as np
    from PIL import Image

    src_path = Path(src_image_path)
    if not src_path.exists():
        raise FileNotFoundError(f"Generated image not found: {src_path}")

    folder = batch["folder"]
    dom_key = batch["domain"]
    kind = batch["kind"]
    sheet_tag = batch["sheet_tag"]

    SHEETS_DIR.mkdir(parents=True, exist_ok=True)
    (WEB_DIR / "_sheets_2x2").mkdir(parents=True, exist_ok=True)
    cat_dir = OUT_DIR / folder
    web_cat_dir = WEB_DIR / folder
    cat_dir.mkdir(parents=True, exist_ok=True)
    web_cat_dir.mkdir(parents=True, exist_ok=True)
    if kind == "character_multistage":
        (cat_dir / "stages").mkdir(parents=True, exist_ok=True)
        (web_cat_dir / "stages").mkdir(parents=True, exist_ok=True)

    ext = src_path.suffix.lower() if src_path.suffix else ".jpg"
    sheet_fname = f"{sheet_tag}{ext}"
    shutil.copy2(src_path, SHEETS_DIR / sheet_fname)
    shutil.copy2(src_path, WEB_DIR / "_sheets_2x2" / sheet_fname)
    sheet_v = hashlib.sha1((WEB_DIR / "_sheets_2x2" / sheet_fname).read_bytes()).hexdigest()[:8]

    img = Image.open(src_path)
    w, h = img.size
    mx, my = w // 2, h // 2
    boxes = [(0, 0, mx, my), (mx, 0, w, my), (0, my, mx, h), (mx, my, w, h)]

    manifest = load_manifest()

    max_seam = 0
    saved_keys: list[str] = []
    for q_idx, item in enumerate(batch["items"]):
        crop = img.crop(boxes[q_idx]).convert("RGB")
        arr = np.array(crop)
        gray = arr.mean(axis=2)
        seam_mask = np.zeros_like(gray, dtype=bool)
        if q_idx in (0, 2):
            seam_mask[:, -2:] = True
        else:
            seam_mask[:, :2] = True
        if q_idx in (0, 1):
            seam_mask[-2:, :] = True
        else:
            seam_mask[:2, :] = True
        seam_ink = int((gray[seam_mask] < 210).sum())
        max_seam = max(max_seam, seam_ink)

        white_bg = (arr[:, :, 0] >= 244) & (arr[:, :, 1] >= 244) & (arr[:, :, 2] >= 244)
        arr[white_bg] = 255
        ink = (arr[:, :, 0] < 240) | (arr[:, :, 1] < 240) | (arr[:, :, 2] < 240)
        ys, xs = np.where(ink)
        canvas_size = 1024
        if len(xs) > 0 and len(ys) > 0:
            x0, x1 = max(0, int(xs.min()) - 6), min(arr.shape[1], int(xs.max()) + 7)
            y0, y1 = max(0, int(ys.min()) - 6), min(arr.shape[0], int(ys.max()) + 7)
            tight = Image.fromarray(arr[y0:y1, x0:x1])
            pad = int(canvas_size * 0.08)
            avail = canvas_size - 2 * pad
            scale = min(avail / tight.width, avail / tight.height)
            nw, nh = max(1, int(round(tight.width * scale))), max(1, int(round(tight.height * scale)))
            resized = tight.resize((nw, nh), Image.Resampling.LANCZOS)
            canvas = Image.new("RGB", (canvas_size, canvas_size), (255, 255, 255))
            canvas.paste(resized, ((canvas_size - nw) // 2, (canvas_size - nh) // 2))
        else:
            canvas = Image.fromarray(arr).resize((canvas_size, canvas_size), Image.Resampling.LANCZOS)

        order_no = int(item["order"])
        ikey = item["item_key"]
        zh = item["canonical_zh"]
        en = item["canonical_en"]
        slug_zh = short_zh_slug(zh)
        target_bucket = item.get("target_bucket") or ("characters" if kind == "characters" else "visual")

        if target_bucket == "character_stages":
            ck = item["char_key"]
            st_id = item["stage_id"]
            st_idx = int(item["stage_idx"])
            st_zh = item.get("stage_label_zh", st_id)
            st_en = item.get("stage_label_en", st_id)
            slug_st = short_zh_slug(st_zh)

            local_fname = f"{order_no:03d}_{ck}__s{st_idx + 1}_{st_id}_{slug_zh}_{slug_st}.png"
            local_path = cat_dir / "stages" / local_fname
            canvas.save(local_path, format="PNG", optimize=True)

            web_fname = f"{order_no:03d}_{ck}__{st_id}.png"
            web_path = web_cat_dir / "stages" / web_fname
            canvas.save(web_path, format="PNG", optimize=True)
            img_v = hashlib.sha1(web_path.read_bytes()).hexdigest()[:8]

            entry = {
                "order": order_no,
                "category": folder,
                "domain": dom_key,
                "item_key": ikey,
                "char_key": ck,
                "stage_id": st_id,
                "stage_idx": st_idx,
                "stage_label_zh": st_zh,
                "stage_label_en": st_en,
                "scripture_range": item.get("scripture_range", ""),
                "canonical_zh": zh,
                "canonical_en": en,
                "local_file": str(local_path),
                "web_url": f"/seed_plates/{folder}/stages/{web_fname}",
                "v": img_v,
                "sheet_url": f"/seed_plates/_sheets_2x2/{sheet_fname}",
                "sheet_v": sheet_v,
                "width": canvas_size,
                "height": canvas_size,
                "seam_ink_px": seam_ink,
            }
            manifest["character_stages"][ikey] = entry

            # For 4-stage characters (no standalone default panel), also point characters[ck] to the representative adult stage
            if item.get("also_set_char_default"):
                manifest["characters"][ck] = {
                    "order": order_no,
                    "category": folder,
                    "domain": dom_key,
                    "item_key": ck,
                    "canonical_zh": zh,
                    "canonical_en": en,
                    "from_stage_id": st_id,
                    "local_file": str(local_path),
                    "web_url": f"/seed_plates/{folder}/stages/{web_fname}",
                    "v": img_v,
                    "sheet_url": f"/seed_plates/_sheets_2x2/{sheet_fname}",
                    "sheet_v": sheet_v,
                    "width": canvas_size,
                    "height": canvas_size,
                    "seam_ink_px": seam_ink,
                }
        elif target_bucket == "character_archetypes":
            local_fname = f"{order_no:02d}_{ikey}_{slug_zh}.png"
            local_path = cat_dir / local_fname
            canvas.save(local_path, format="PNG", optimize=True)

            web_fname = f"{order_no:02d}_{ikey}.png"
            web_path = web_cat_dir / web_fname
            canvas.save(web_path, format="PNG", optimize=True)
            img_v = hashlib.sha1(web_path.read_bytes()).hexdigest()[:8]

            manifest["character_archetypes"][ikey] = {
                "order": order_no,
                "category": folder,
                "domain": dom_key,
                "item_key": ikey,
                "archetype_key": ikey,
                "era_stratum": item.get("era_stratum", ""),
                "sex": item.get("sex", ""),
                "age_bucket": item.get("age_bucket", ""),
                "canonical_zh": zh,
                "canonical_en": en,
                "local_file": str(local_path),
                "web_url": f"/seed_plates/{folder}/{web_fname}",
                "v": img_v,
                "sheet_url": f"/seed_plates/_sheets_2x2/{sheet_fname}",
                "sheet_v": sheet_v,
                "width": canvas_size,
                "height": canvas_size,
                "seam_ink_px": seam_ink,
            }
        else:
            local_fname = f"{order_no:03d}_{ikey}_{slug_zh}.png"
            local_path = cat_dir / local_fname
            canvas.save(local_path, format="PNG", optimize=True)

            web_fname = f"{order_no:03d}_{ikey}.png"
            web_path = web_cat_dir / web_fname
            canvas.save(web_path, format="PNG", optimize=True)
            img_v = hashlib.sha1(web_path.read_bytes()).hexdigest()[:8]

            bucket = manifest["characters"] if target_bucket == "characters" else manifest["visual"]
            bucket[ikey] = {
                "order": order_no,
                "category": folder,
                "domain": dom_key,
                "item_key": ikey,
                "canonical_zh": zh,
                "canonical_en": en,
                "local_file": str(local_path),
                "web_url": f"/seed_plates/{folder}/{web_fname}",
                "v": img_v,
                "sheet_url": f"/seed_plates/_sheets_2x2/{sheet_fname}",
                "sheet_v": sheet_v,
                "width": canvas_size,
                "height": canvas_size,
                "seam_ink_px": seam_ink,
            }

        saved_keys.append(ikey)

    save_manifest(manifest)
    return {
        "batch_id": batch["batch_id"],
        "saved": len(saved_keys),
        "keys": saved_keys,
        "max_seam_ink_px": max_seam,
        "total_plates": manifest["total_plates"],
    }


def sync_to_server01() -> bool:
    r = subprocess.run(
        [
            "rsync", "-az", "-e", "ssh -p 22",
            f"{WEB_DIR}/",
            "root@127.0.0.1:/var/www/bibleome.com/zh/seed_plates/",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if r.returncode != 0:
        return False
    subprocess.run(
        [
            "ssh", "-p", "22", "root@127.0.0.1",
            "chown -R www-data:www-data /var/www/bibleome.com/zh/seed_plates && ln -sfn /var/www/bibleome.com/zh/seed_plates /var/www/bibleome.com/en/seed_plates",
        ],
        capture_output=True,
        timeout=30,
    )
    return True


def extract_image_path_from_reply(text: str, brain_root: Path | None = None) -> str | None:
    m = re.search(r"(/[^\s`\"'<>]+\.(?:jpg|jpeg|png|webp))", text or "", re.I)
    if not m:
        return None
    p = Path(m.group(1))
    if p.exists():
        return str(p)
    if brain_root is not None:
        cand = brain_root / p.name
        if cand.exists():
            return str(cand)
    return None


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--split-stdin":
        data = json.loads(sys.stdin.read())
        out = _split_and_save_batch_impl(data["batch"], data["src_image_path"])
        print(json.dumps(out, ensure_ascii=False))
        raise SystemExit(0)
    batches = build_pending_batches(scope="core_279", max_characters=3054)
    vis_b = [b for b in batches if b["kind"] == "visual"]
    ms_b = [b for b in batches if b["kind"] == "character_multistage"]
    ar_b = [b for b in batches if b["kind"] == "character_archetypes"]
    sc_b = [b for b in batches if b["kind"] == "characters"]
    print(f"Pending visual batches: {len(vis_b)} ({sum(len(b['items']) for b in vis_b)} items)")
    print(f"Pending Plan-A multi-stage char sheets: {len(ms_b)} ({sum(len(b['items']) for b in ms_b)} panels)")
    print(f"Pending 26 Era Archetype sheets: {len(ar_b)} ({sum(len(b['items']) for b in ar_b)} templates)")
    print(f"Pending Core-279 single-stage char sheets: {len(sc_b)} ({sum(len(b['items']) for b in sc_b)} items)")
    print(f"GRAND TOTAL remaining sheets (Core 279 + 26 Era Templates): {len(batches)}")
    print("First 5 batches:", [(b["batch_id"], b["kind"], len(b["items"])) for b in batches[:5]])
