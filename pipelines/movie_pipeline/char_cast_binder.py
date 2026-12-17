"""Project 172 MV1 (Task 3624): 14-Domain Context Binder + Deterministic Stage Resolver for 99 Multi-Stage Heroes."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from character_params.schema import CharacterSpec
from character_params.seed_registry import load_character_registry_index, resolve_character_seed_ref
from visual_params.resolver import DEFAULT_DATA_DIR, VisualParamsResolver
from .story_genre_filter import RouteDecision, classify_passage_route

BOOK_ABBR_TO_NO: dict[str, int] = {
    "gen": 1, "exo": 2, "exod": 2, "lev": 3, "num": 4, "deu": 5, "deut": 5,
    "jos": 6, "josh": 6, "jdg": 7, "judg": 7, "rut": 8, "ruth": 8,
    "1sa": 9, "1sam": 9, "2sa": 10, "2sam": 10, "1ki": 11, "1kgs": 11, "2ki": 12, "2kgs": 12,
    "1ch": 13, "1chr": 13, "2ch": 14, "2chr": 14, "ezr": 15, "ezra": 15, "neh": 16, "est": 17, "esth": 17,
    "job": 18, "psa": 19, "ps": 19, "pro": 20, "prov": 20, "ecc": 21, "eccl": 21, "son": 22, "song": 22,
    "isa": 23, "jer": 24, "lam": 25, "eze": 26, "ezek": 26, "dan": 27,
    "hos": 28, "joe": 29, "joel": 29, "amo": 30, "amos": 30, "oba": 31, "obad": 31, "jon": 32, "jonah": 32,
    "mic": 33, "nah": 34, "hab": 35, "zep": 36, "zeph": 36, "hag": 37, "zec": 38, "zech": 38, "mal": 39,
    "mat": 40, "matt": 40, "mar": 41, "mark": 41, "mrk": 41, "luk": 42, "luke": 42, "joh": 43, "john": 43,
    "act": 44, "acts": 44, "rom": 45, "1co": 46, "1cor": 46, "2co": 47, "2cor": 47,
    "gal": 48, "eph": 49, "php": 50, "phil": 50, "col": 51,
    "1th": 52, "1thess": 52, "2th": 53, "2thess": 53, "1ti": 54, "1tim": 54, "2ti": 55, "2tim": 55,
    "tit": 56, "phm": 57, "phlm": 57, "heb": 58, "jas": 59, "jam": 59,
    "1pe": 60, "1pet": 60, "2pe": 61, "2pet": 61, "1jo": 62, "1jn": 62, "2jo": 63, "2jn": 63, "3jo": 64, "3jn": 64,
    "jud": 65, "jude": 65, "rev": 66,
}

_REF_RANGE_RE = re.compile(
    r"([1-3]?\s*[A-Za-z]+)\s+(\d+)(?::(\d+))?(?:\s*[–\-]\s*(?:(\d+):)?(\d+))?"
)

_POST_EDEN_TOPO_KEYS = {
    "topo_babylon_persian_palace_canal",
    "topo_mudbrick_city_gate_plaza",
    "topo_levantine_flat_roof_village",
    "topo_jerusalem_temple_hill_steps",
    "topo_egyptian_nile_monument_court",
    "topo_israelite_royal_palace_hall",
    "topo_hilltop_fortified_citadel",
    "topo_mediterranean_harbor_ship",
    "topo_roman_paved_road_colonnade",
    "topo_roman_prison_stone_cell",
    "topo_first_century_upper_room",
    "topo_marketplace_street_sycamore",
    "topo_egyptian_brickyard_kiln",
    "topo_sanctuary_inner_chamber",
    "topo_inland_caravan_oasis_city",
    "topo_patriarchal_tent_encampment",
    "topo_high_place_hilltop_altar",
}

_BEAR_ANIMAL_RE = re.compile(r"\b(she-bear|she-bears|grizzly|brown bear|lion and (?:the |a )?bear|bears? came out|like a bear)\b|母熊|熊出來|獅子和熊|獅子同熊", re.I)


@dataclass
class BoundCastMember:
    char_key: str
    kg_node_id: Optional[str]
    canonical_zh: str
    canonical_en: str
    character_class: str
    stage_id: Optional[str]
    stage_label_en: str
    dna_summary_en: str
    seed_tier: str = "era_archetype"
    seed_plate_key: str = ""
    archetype_key: Optional[str] = None
    seed_plate_url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "char_key": self.char_key,
            "kg_node_id": self.kg_node_id,
            "canonical_zh": self.canonical_zh,
            "canonical_en": self.canonical_en,
            "character_class": self.character_class,
            "stage_id": self.stage_id,
            "stage_label_en": self.stage_label_en,
            "dna_summary_en": self.dna_summary_en,
            "seed_tier": self.seed_tier,
            "seed_plate_key": self.seed_plate_key,
            "archetype_key": self.archetype_key,
            "seed_plate_url": self.seed_plate_url,
        }


@dataclass
class PassageMovieContext:
    passage_id: int
    book_no: int
    chapter: int
    ref_en: str
    ref_zh: str
    route: RouteDecision
    cast: list[BoundCastMember] = field(default_factory=list)
    era_costume_key: str = "costume_era4_monarchy_judean"
    genre_key: str = "genre_historical_3shot"
    cadence_wpm: int = 125
    cadence_register: str = "warm clear grounded narrator"
    topography_key: Optional[str] = None
    vision_key: Optional[str] = None
    theophany_void_lock: bool = False
    visual_context: dict[str, Any] = field(default_factory=dict)
    base_compiled_prompt_en: str = ""

    def to_compact_dict(self) -> dict[str, Any]:
        return {
            "passage_id": self.passage_id,
            "ref_en": self.ref_en,
            "ref_zh": self.ref_zh,
            "route_tier": self.route.route_tier.value,
            "shot_budget": list(self.route.shot_budget),
            "era_costume_key": self.era_costume_key,
            "genre_key": self.genre_key,
            "cadence_wpm": self.cadence_wpm,
            "cadence_register": self.cadence_register,
            "no_music": True,
            "voice_only": True,
            "topography_key": self.topography_key,
            "vision_key": self.vision_key,
            "theophany_void_lock": self.theophany_void_lock,
            "cast_seed_policy": "279_core_regular_plus_26_era_archetypes",
            "cast": [c.to_dict() for c in self.cast],
            "visual_context": self.visual_context,
        }


def _parse_stage_ranges(refs: list[str]) -> list[tuple[int, int, int, int, int]]:
    """Parse stage scripture_refs like ['Gen 3:7–8', 'Gen 3:17–24', '1Sa 16-17', '1Sa 22:1-24:22']
    into [(book_no, ch_start, v_start, ch_end, v_end)]."""
    out: list[tuple[int, int, int, int, int]] = []
    for r in refs:
        for m in _REF_RANGE_RE.finditer(r):
            bk = m.group(1).replace(" ", "").lower()
            bno = BOOK_ABBR_TO_NO.get(bk)
            if not bno:
                continue
            c1 = int(m.group(2))
            v1_raw = m.group(3)
            c2_raw = m.group(4)
            end_raw = m.group(5)
            if v1_raw is not None:
                v1 = int(v1_raw)
                if c2_raw is not None and end_raw is not None:
                    c2, v2 = int(c2_raw), int(end_raw)
                elif end_raw is not None:
                    c2, v2 = c1, int(end_raw)
                else:
                    c2, v2 = c1, v1
            else:
                v1 = 1
                if end_raw is not None and c2_raw is None:
                    c2, v2 = int(end_raw), 999
                else:
                    c2, v2 = c1, 999
            if (c2, v2) < (c1, v1):
                c2, v2 = c1, v1
            out.append((bno, c1, v1, c2, v2))
    return out


def resolve_character_stage(
    spec: CharacterSpec,
    book_no: int,
    chapter: int,
    v_start: int = 1,
    v_end: int = 999,
) -> tuple[Optional[str], str]:
    """Deterministic Stage Resolver: pick the exact life-stage of any of the 99 multi-stage heroes by (book_no, chapter, verse)."""
    if not spec.life_stage_variants:
        return None, "default"

    # Pass 1a: exact (book_no, chapter, verse) overlap — prioritize the latest overlapping stage
    # (e.g. Gen 3:16-21 overlaps both v16 and v17-24 'skin_garments_toil', so latest stage wins)
    best_v_overlap: tuple[int, int, str, str] | None = None
    for idx, st in enumerate(spec.life_stage_variants):
        ranges = _parse_stage_ranges([st.scripture_range])
        for bno, c1, v1, c2, v2 in ranges:
            if bno != book_no:
                continue
            p_start = (chapter, v_start)
            p_end = (chapter, v_end)
            if (c1, v1) <= p_end and p_start <= (c2, v2):
                # Compute overlap width in verses (same chapter) or chapter match
                ov = min(v_end, v2 if c2 == chapter else 999) - max(v_start, v1 if c1 == chapter else 1) + 1
                cand = (ov, idx, st.stage_id, st.label_en)
                if best_v_overlap is None or cand > best_v_overlap:
                    best_v_overlap = cand
    if best_v_overlap is not None:
        return best_v_overlap[2], best_v_overlap[3]

    # Pass 1b: chapter-level hit (ignoring verse)
    for st in spec.life_stage_variants:
        ranges = _parse_stage_ranges([st.scripture_range])
        for bno, c1, _v1, c2, _v2 in ranges:
            if bno == book_no and c1 <= chapter <= c2:
                return st.stage_id, st.label_en

    # Pass 2: closest chapter within chronological book order
    best_stage = None
    best_dist = 10**9
    target_pos = book_no * 200 + chapter
    for st in spec.life_stage_variants:
        ranges = _parse_stage_ranges([st.scripture_range])
        for bno, c1, _v1, c2, _v2 in ranges:
            mid = bno * 200 + (c1 + c2) // 2
            dist = abs(target_pos - mid)
            if dist < best_dist:
                best_dist = dist
                best_stage = st
    if best_stage is not None:
        return best_stage.stage_id, best_stage.label_en
    return spec.life_stage_variants[0].stage_id, spec.life_stage_variants[0].label_en


def _collect_chapter_supplement_chars(
    resolver: VisualParamsResolver,
    book_no: int,
    chapter: int,
    v_start: int,
    v_end: int,
    en_text: str,
    zh_text: str,
    title_en: str,
    title_zh: str,
    already_keys: set[str],
) -> list[CharacterSpec]:
    """Supplement missing named/epithet characters from the same chapter (e.g. Adam/Eve in Gen 2-3, Goliath in 1Sam 17)."""
    hay_en = f"{title_en} {en_text}".lower()
    hay_zh = f"{title_zh} {zh_text}"
    extras: list[CharacterSpec] = []

    def _try_add(ckey: str) -> None:
        if ckey in already_keys:
            return
        sp = resolver.chars.get(ckey)
        if sp is not None:
            extras.append(sp)
            already_keys.add(ckey)

    # Iconic epithet rules where Scripture refers to the hero by role without repeating proper name
    if book_no == 1 and chapter == 2 and v_end >= 7:
        if any(k in hay_en for k in ("the man", "adam", "formed man")) or any(k in hay_zh for k in ("那人", "亞當", "造人")):
            _try_add("adam")
        if v_end >= 21 and (any(k in hay_en for k in ("the woman", "eve", "wife", "rib")) or any(k in hay_zh for k in ("女人", "夏娃", "妻子", "肋骨"))):
            _try_add("eve")
    elif book_no == 1 and chapter == 3:
        if any(k in hay_en for k in ("the man", "adam", "husband", "he ", "him")) or any(k in hay_zh for k in ("那人", "亞當", "丈夫")):
            _try_add("adam")
        if any(k in hay_en for k in ("the woman", "eve", "wife", "she ", "her")) or any(k in hay_zh for k in ("女人", "夏娃", "妻子")):
            _try_add("eve")
    elif book_no == 9 and chapter == 17 and v_start >= 4:
        if any(k in hay_en for k in ("philistine", "goliath", "champion")) or any(k in hay_zh for k in ("非利士人", "歌利亞", "討戰")):
            _try_add("goliath")
        if "david" in hay_en or "大衛" in hay_zh:
            _try_add("david")

    # General same-chapter person scan: if a character appears in another slice of the same chapter
    # AND their canonical English or Chinese name appears explicitly in this passage's text/title, bind them.
    for _pid, pentry in resolver.passage_visual_map.items():
        if int(pentry.get("book_no", 0)) != book_no or int(pentry.get("chapter", 0)) != chapter:
            continue
        for nid in pentry.get("persons", []):
            sp = resolver.chars_by_nid.get(nid)
            if sp is None or sp.char_key in already_keys:
                continue
            en_name = (sp.canonical_en or "").strip().lower()
            zh_name = (sp.canonical_zh or "").strip()
            if (len(en_name) >= 3 and re.search(rf"\b{re.escape(en_name)}\b", hay_en)) or (len(zh_name) >= 2 and zh_name in hay_zh):
                extras.append(sp)
                already_keys.add(sp.char_key)
    return extras


def bind_passage_context(
    resolver: VisualParamsResolver,
    passage_id: int,
    *,
    title_zh: str = "",
    title_en: str = "",
    zh_text: str = "",
    en_text: str = "",
    v_start: int = 1,
    v_end: int = 1,
) -> PassageMovieContext:
    """Bind all 14 domains (Project 171 characters+stage + Project 173 13 visual/directing domains) in O(1)."""
    entry = resolver.passage_visual_map[str(passage_id)]
    bno = int(entry["book_no"])
    ch = int(entry["chapter"])
    tags = entry.get("tags", {})

    route = classify_passage_route(
        passage_id,
        book_no=bno,
        chapter=ch,
        v_start=v_start,
        v_end=v_end,
        title_zh=title_zh,
        title_en=title_en,
        zh_text=zh_text,
        en_text=en_text,
        tags_by_domain=tags,
    )

    resolved = resolver.resolve_by_passage_id(passage_id)
    from character_params.validator import validate_frame_cast

    bound_cast: list[BoundCastMember] = []
    accepted_pairs: list[tuple[CharacterSpec, Optional[str]]] = []
    candidate_chars = list(resolved["characters"])
    already_keys = {c.char_key for c in candidate_chars}
    candidate_chars.extend(
        _collect_chapter_supplement_chars(
            resolver,
            bno,
            ch,
            v_start,
            v_end,
            en_text,
            zh_text,
            title_en,
            title_zh,
            already_keys,
        )
    )
    # Prioritize 279 Core+Regular heroes ahead of minor era-archetype characters (preserving relative order within each tier)
    reg_idx = load_character_registry_index()
    candidate_chars.sort(
        key=lambda c: (0 if (reg_idx.get(c.char_key) or {}).get("is_core_279") else 1)
    )
    for cspec in candidate_chars:
        st_id, st_lbl = resolve_character_stage(cspec, bno, ch, v_start, v_end)
        # Enforce CP_G3 distinctness among co-frame cast (skip colliding minor duplicate silhouettes)
        if accepted_pairs:
            dr = validate_frame_cast(accepted_pairs + [(cspec, st_id)])
            if any(not r.passed for r in dr):
                continue
        accepted_pairs.append((cspec, st_id))
        dna = cspec.resolve_dna(st_id)
        anchors_str = ",".join(a.name for a in dna.canonical_anchors[:2]) or "none"
        # Primeval Genesis 2-3 clothing override on DNA summary so prompt never hallucinates woven patriarchal garments
        era_garment_str = f"{dna.era_garment_cut.era_stratum.value}/{dna.era_garment_cut.hemline_length.value}"
        if bno == 1 and ch <= 3:
            if ch == 2 or (ch == 3 and v_end <= 6):
                era_garment_str = "primeval_eden_unclothed_silhouette/obscured_by_foliage_and_negative_space"
            elif ch == 3 and v_end <= 20:
                era_garment_str = "primeval_fig_leaf_waist_covering/crude_sewn_leaves"
            else:
                era_garment_str = "primeval_animal_skin_tunic/rough_hide_garment"
        dna_summary = (
            f"height={dna.body_proportion.height_tier.value}, build={dna.body_proportion.build.value}, "
            f"age={dna.body_proportion.age_stage.value}, posture={dna.posture_silhouette.spine_angle.value}, "
            f"era_garment={era_garment_str}, "
            f"anchors={anchors_str}"
        )
        seed_ref = resolve_character_seed_ref(
            cspec.char_key,
            stage_id=st_id,
            era_stratum=dna.era_garment_cut.era_stratum.value,
            age_stage=dna.body_proportion.age_stage.value,
        )
        bound_cast.append(
            BoundCastMember(
                char_key=cspec.char_key,
                kg_node_id=cspec.kg_node_id,
                canonical_zh=cspec.canonical_zh,
                canonical_en=cspec.canonical_en,
                character_class=cspec.character_class.value,
                stage_id=st_id,
                stage_label_en=st_lbl,
                dna_summary_en=dna_summary,
                seed_tier=seed_ref["seed_tier"],
                seed_plate_key=seed_ref["seed_plate_key"],
                archetype_key=seed_ref.get("archetype_key"),
                seed_plate_url=seed_ref["seed_plate_url"],
            )
        )
        if len(bound_cast) >= 3:
            break

    ext = dict(resolved["extended"])
    # Filter false-positive 'ff_syrian_brown_bear' triggered by verb 'bear children/fruit/witness'
    if "fauna_flora" in ext:
        combined_text = f"{title_en} {en_text} {title_zh} {zh_text}"
        filtered_ff = [
            h for h in ext["fauna_flora"]
            if not (h.item_key == "ff_syrian_brown_bear" and not _BEAR_ANIMAL_RE.search(combined_text))
        ]
        if filtered_ff:
            ext["fauna_flora"] = filtered_ff
        else:
            ext.pop("fauna_flora", None)

    era_list = ext.get("era_costumes", [])
    era_key = era_list[0].item_key if era_list else "costume_era4_monarchy_judean"
    genre_list = ext.get("genre_cinematography", [])
    genre_key = genre_list[0].item_key if genre_list else route.genre_key

    # Extract voice narration WPM & register ONLY (NO background music / NO Foley per user rule!)
    cadence_wpm = 125
    cadence_reg = "warm clear grounded narrator"
    for sc in ext.get("soundscape_cadence", []):
        if sc.sub_category == "narration_cadence":
            cadence_wpm = int(sc.parameters.get("narration_pace_wpm", 125))
            cadence_reg = str(sc.parameters.get("vocal_register", cadence_reg))
            break

    vis_obj = resolved["vision"]
    topo_obj = resolved["topography"]

    # Primeval Genesis 1-3 Guard: strip post-Eden city/palace/canal topography and woven patriarchal wool mantles
    primeval_override_topo: Optional[dict[str, Any]] = None
    primeval_override_costume: Optional[list[dict[str, Any]]] = None
    if bno == 1 and ch <= 3:
        if topo_obj and topo_obj.item_key in _POST_EDEN_TOPO_KEYS:
            topo_obj = None
        if ch == 1:
            era_key = "primeval_creation_no_garments"
            primeval_override_costume = []
            primeval_override_topo = {
                "item_key": "topo_primeval_creation_horizon",
                "en": "Primeval Uninhabited Creation Horizon (Zero Architecture)",
                "geom": "vast untouched sky, waters, and newly formed earth with zero buildings, zero walls, zero human artifacts",
            }
        elif ch == 2 or (ch == 3 and v_end <= 6):
            era_key = "primeval_eden_unclothed_silhouette"
            primeval_override_costume = [
                {
                    "item_key": "primeval_eden_unclothed_silhouette",
                    "en": "Primeval Eden Unclothed Silhouette (Respectful Contour Only)",
                    "directive": "minimalist faceless human contour silhouettes framed respectfully in shadow, distance, or foliage — NO woven garments, NO wool mantle, NO sandals",
                    "locks": ["no woven wool mantle", "no leather thong sandals", "no architecture or walls"],
                }
            ]
            primeval_override_topo = {
                "item_key": "topo_primeval_eden_garden",
                "en": "Primeval Garden of Eden & Unwalled Natural Streams",
                "geom": "lush natural fruit trees, quiet spring mist, and unwalled winding rivers with zero mudbrick walls, zero palaces, zero canals",
            }
        elif ch == 3 and v_end <= 20:
            era_key = "primeval_fig_leaf_coverings"
            primeval_override_costume = [
                {
                    "item_key": "primeval_fig_leaf_coverings",
                    "en": "Crude Sewn Fig-Leaf Waist Coverings",
                    "directive": "simple crude waist aprons of broad overlapping fig leaves — NO woven striped wool mantle, NO sandals",
                    "locks": ["no woven wool mantle", "no leather thong sandals"],
                }
            ]
            primeval_override_topo = {
                "item_key": "topo_primeval_eden_garden",
                "en": "Primeval Garden of Eden Under Evening Shadows",
                "geom": "natural garden trees and undergrowth shadows with zero walls, zero buildings, zero canals",
            }
        else:
            era_key = "primeval_animal_skin_tunics"
            primeval_override_costume = [
                {
                    "item_key": "primeval_animal_skin_tunics",
                    "en": "Simple Rough Animal-Skin Tunics",
                    "directive": "plain unpatterned rough animal-hide tunics draped simply over the body — NO woven striped wool mantle, NO ornate border bands, NO palaces",
                    "locks": ["no woven striped wool mantle", "no mudbrick city walls or palaces"],
                }
            ]
            primeval_override_topo = {
                "item_key": "topo_primeval_eden_east_boundary",
                "en": "Eastern Tree-Line Boundary of Eden Opening to Uncultivated Earth",
                "geom": "dense natural garden tree line on the left opening to bare cracked uncultivated ground on the right, zero walls or masonry",
            }
        ext.pop("era_costumes", None)

    # Inland Valley Battlefield Override: Valley of Elah (1Sam 17) is an inland twin-ridge valley with dry brook, NOT coastal sea horizon
    combined_loc = f"{title_en} {en_text} {title_zh} {zh_text}".lower()
    if (
        (bno == 9 and ch == 17)
        or (topo_obj and topo_obj.item_key == "topo_philistine_coastal_plain" and any(k in combined_loc for k in ("valley", "brook", "wadi", "山谷", "谷", "溪")))
    ):
        if "topo_battlefield_valley_ridge" in resolver.topography:
            topo_obj = resolver.topography["topo_battlefield_valley_ridge"]

    visual_ctx: dict[str, Any] = {
        "artifacts": [{"item_key": a.item_key, "en": a.canonical_en, "ratio": a.geometry_ratio, "locks": a.anti_anachronism_locks[:2]} for a in resolved["artifacts"]],
        "daily_realia": [{"item_key": r.item_key, "en": r.canonical_en, "geom": r.silhouette_geometry, "locks": r.anti_anachronism_locks[:2]} for r in resolved["daily_realia"]],
        "topography": (
            primeval_override_topo
            if primeval_override_topo is not None
            else ({"item_key": topo_obj.item_key, "en": topo_obj.canonical_en, "geom": topo_obj.silhouette_geometry} if topo_obj else None)
        ),
        "vision": {
            "item_key": vis_obj.item_key,
            "en": vis_obj.canonical_en,
            "theophany_void_lock": vis_obj.theophany_void_lock,
            "boundary": vis_obj.vision_frame_boundary,
        } if vis_obj else None,
    }
    if primeval_override_costume is not None:
        if primeval_override_costume:
            visual_ctx["era_costumes"] = primeval_override_costume
    for dk in ("fauna_flora", "era_costumes", "miracles_fx", "crowds_formations", "gestures_rituals", "lighting_atmosphere", "genre_cinematography", "spatial_journeys"):
        hits = ext.get(dk, [])
        if hits:
            visual_ctx[dk] = [
                {
                    "item_key": h.item_key,
                    "en": h.canonical_en,
                    "directive": h.visual_directive,
                    "locks": h.anti_anachronism_locks[:2],
                }
                for h in hits[:2]
            ]

    from visual_params.compiler import compile_combined_scene
    ext_flat = []
    for dk in ("era_costumes", "lighting_atmosphere", "gestures_rituals", "miracles_fx", "fauna_flora"):
        if ext.get(dk):
            ext_flat.append(ext[dk][0])
    compiled_base = compile_combined_scene(
        cast=[(sp, st_id, "quietly present") for sp, st_id in accepted_pairs] if accepted_pairs else None,
        artifacts=resolved["artifacts"],
        realia=resolved["daily_realia"],
        topography=topo_obj,
        vision=vis_obj,
        extended_specs=ext_flat[:5] if ext_flat else None,
        blind_names=True,
    ).positive_prompt

    return PassageMovieContext(
        passage_id=passage_id,
        book_no=bno,
        chapter=ch,
        ref_en=resolved["ref_en"],
        ref_zh=resolved["ref_zh"],
        route=route,
        cast=bound_cast,
        era_costume_key=era_key,
        genre_key=genre_key,
        cadence_wpm=cadence_wpm,
        cadence_register=cadence_reg,
        topography_key=(
            primeval_override_topo["item_key"]
            if primeval_override_topo is not None
            else (topo_obj.item_key if topo_obj else None)
        ),
        vision_key=vis_obj.item_key if vis_obj else None,
        theophany_void_lock=bool(vis_obj and vis_obj.theophany_void_lock),
        visual_context=visual_ctx,
        base_compiled_prompt_en=compiled_base,
    )
