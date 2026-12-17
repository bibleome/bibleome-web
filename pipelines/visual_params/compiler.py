"""Model-agnostic prompt compiler for Project 173 (Artifacts, Realia, Topography, Visions + Combined Scenes)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from character_params.compiler import (
    GLOBAL_ANTI_TEXTBOOK_NEGATIVE,
    MODEL_ADAPTERS,
    STYLE_PRESETS,
    compile_scene as compile_character_scene,
    sanitize_deidiomatized_text,
)
from character_params.schema import CharacterSpec

from .schema import (
    ArtifactBlueprintSpec,
    ExtendedVisualSpec,
    MaterialLineCode,
    RealiaTopographySpec,
    SpatialPerspective,
    VisionApocalypticSpec,
    VisualDomain,
)
from .validator import validate_artifact, validate_extended_spec, validate_realia_topography, validate_vision

MATERIAL_PHRASES = {
    MaterialLineCode.GOPHER_WOOD_PARALLEL_GRAIN: "clean parallel fine ink timber plank grain lines with crisp joinery seams",
    MaterialLineCode.BEATEN_GOLD_DOUBLE_OUTLINE: "pristine crisp double-contour hammered metal edges with luminous blank paper interiors",
    MaterialLineCode.CAST_BRONZE_RIVET_HATCH: "minimal geometric rivet marks and clean cast metal rim contours",
    MaterialLineCode.COARSE_LINEN_VERTICAL_DRAPE: "flowing vertical woven textile drapery lines with calm rhythmic folds",
    MaterialLineCode.ASHLAR_DRESSED_STONE: "crisp rectangular dressed limestone block courses drawn in sparse contour lines",
    MaterialLineCode.UNHEWN_FIELD_STONE: "irregular stacked uncut rough limestone boulder outlines",
    MaterialLineCode.TERRACOTTA_SMOOTH_ARC: "smooth curved hand-thrown clay vessel contours with zero glaze shine",
    MaterialLineCode.WOVEN_GOAT_HAIR_BRISTLE: "slightly broken raw dark woven hair-cloth border edges",
    MaterialLineCode.PARCHMENT_ROLLED_EDGE: "thin spiral rolled leather-scroll cylinder edges tied with cord",
    MaterialLineCode.CELESTIAL_DASHED_RADIANCE: "delicate broken radiating dotted ink arcs dissolving into vast untouched cream paper",
    MaterialLineCode.ORGANIC_BOTANICAL_CONTOUR: "delicate organic ink botanical and zoological outline strokes with natural posture and minimal interior detail",
    MaterialLineCode.ELEMENTAL_STIPPLE_FLOW: "restrained rhythmic wave, wind, ember, and stipple-dot ink contours preserving generous untouched paper",
    MaterialLineCode.CARTOGRAPHIC_CONTOUR_DASH: "crisp minimalist antique ink cartography contours, elevation ridgelines, and dashed route trajectories",
}

PERSPECTIVE_PHRASES = {
    SpatialPerspective.FIRST_PERSON_EYE_LEVEL: "grounded first-person eye-level horizontal view",
    SpatialPerspective.LOW_MONUMENTAL_UPWARD: "low-angle monumental upward view emphasizing authentic vertical scale",
    SpatialPerspective.COURTYARD_AXIAL_DEPTH: "receding axial depth view through sequential vertical curtains and open thresholds",
    SpatialPerspective.CLOSE_TABLETOP_STILL: "intimate quiet close-range still study with generous surrounding negative space",
    SpatialPerspective.SPLIT_EARTH_VISION_HORIZON: "split horizon composition placing small earthly witness silhouette along the bottom 25% and symbolic line geometry floating across the vast upper 75% blank paper",
    SpatialPerspective.WIDE_LANDSCAPE_SILHOUETTE: "wide minimalist ancient horizon line with sparse geological contours",
    SpatialPerspective.OVERHEAD_FORMATION_PLAN: "elevated oblique architectural-plan perspective revealing clear geometric group formation and directional order",
    SpatialPerspective.SEQUENTIAL_STORYBOARD_FRAME: "clean cinematic storyboard framing balanced for clear narrative staging and negative-space breathing room",
}

_VP_BLIND_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:Yahweh|Jehovah|God Almighty|God's|God|Lord's|LORD)\b", re.I), "the unpictured radiant void"),
    (re.compile(r"\b(?:Noah's Ark|Noah’s Ark|Ark of the Covenant|Ark of the Testimony)\b", re.I), "the specified timber structure"),
    (re.compile(r"\b(?:Solomon's Temple|Solomon’s Temple|Herod's Temple|Ezekiel's Temple|Tabernacle)\b", re.I), "the ancient sanctuary compound"),
    (re.compile(r"\b(?:Cherubim|Cherub|Seraphim|Seraph)\b", re.I), "abstract winged geometric guardian silhouettes"),
    (re.compile(r"\b(?:Menorah)\b", re.I), "seven-branched botanical lampstand"),
    (re.compile(r"\b(?:Apocalypse|Apocalyptic|Revelation|New Jerusalem)\b", re.I), "symbolic geometric vision"),
    (re.compile(r"\b(?:Dragon|Leviathan|Behemoth|Satan|Lucifer)\b", re.I), "ancient seal-engraved serpentine symbolic silhouette"),
    (re.compile(r"\b(?:Nebuchadnezzar|Balaam|Gideon|Elijah|Elisha|Isaiah|Ezekiel|Daniel|Zechariah|Moses|Aaron|Noah|David|Solomon|Jesus|Christ|John|Peter|Paul|Abraham|Jacob|Joseph|Ruth|Jonah|Lazarus|Samson|Samuel|Joshua|Nicodemus)\b", re.I), "the figure"),
    (re.compile(r"\b(?:Babylon|Jerusalem|Sinai|Carmel|Jordan|Galilee|Egypt|Israel|Philistine|Canaan|Nineveh|Patmos|Eden|Babel|Horeb|Zion|Chebar|Jericho|Damascus|Gethsemane|Golgotha|Calvary|Midian|Sodom|Nazareth|Bethlehem|Antioch|Corinth|Ephesus|Rome|Samaria)\b", re.I), "ancient eastern Mediterranean"),
    (re.compile(r"\b(?:holy of holies|mercy seat|shewbread|showbread|ephod|urim|thummim)\b", re.I), "innermost veiled chamber element"),
]

VP_FORBIDDEN_BLIND_TOKENS = [
    "yahweh", "jehovah", "noah's ark", "ark of the covenant", "solomon's temple",
    "cherubim", "seraphim", "menorah", "apocalypse", "dragon", "satan",
    "god", "jesus", "moses", "ezekiel", "isaiah", "daniel", "new jerusalem",
]


@dataclass
class CompiledVisualPrompt:
    style_id: str
    model_target: str
    positive_prompt: str
    negative_prompt: str
    blind_names: bool


def sanitize_visual_blind(text: str) -> str:
    out = sanitize_deidiomatized_text(text)
    for pat, repl in _VP_BLIND_RULES:
        out = pat.sub(repl, out)
    out = re.sub(r"\s{2,}", " ", out).strip(" ,;|")
    return out


def assert_visual_prompt_clean(prompt: str) -> None:
    low = prompt.lower()
    leaks = [tok for tok in VP_FORBIDDEN_BLIND_TOKENS if re.search(r"\b" + re.escape(tok) + r"\b", low)]
    if leaks:
        raise AssertionError(f"VP_G5 blind/mythology leak detected: {leaks}")
    if re.search(r"[\u3400-\u9fff\uf900-\ufaff]", prompt):
        raise AssertionError("VP_G5 CJK leak detected in compiled English prompt.")


def _finalize_prompt(
    subject_clauses: list[str],
    neg_extras: list[str],
    min_neg_pct: int,
    style_id: str,
    model_target: str,
    blind_names: bool,
) -> CompiledVisualPrompt:
    if style_id not in STYLE_PRESETS:
        raise KeyError(f"Unknown style_id '{style_id}'")
    if model_target not in MODEL_ADAPTERS:
        raise KeyError(f"Unknown model_target '{model_target}'")

    st = STYLE_PRESETS[style_id]
    ad = MODEL_ADAPTERS[model_target]

    pos = (
        f"{st['medium']}. {st['rendering_rules']} "
        f"Preserve at least {min_neg_pct}% untouched pale cream paper negative space. "
        + " ".join(subject_clauses)
        + f" Aspect ratio: {ad['aspect_flag']}."
    )
    if blind_names:
        pos = sanitize_visual_blind(pos)
        assert_visual_prompt_clean(pos)

    neg_list = list(dict.fromkeys(GLOBAL_ANTI_TEXTBOOK_NEGATIVE + neg_extras))
    neg = ", ".join(neg_list)
    if not ad["supports_negative_section"]:
        pos = f"{pos} Strictly avoid: {neg}."
        neg = ""

    return CompiledVisualPrompt(
        style_id=style_id,
        model_target=model_target,
        positive_prompt=pos,
        negative_prompt=neg,
        blind_names=blind_names,
    )


def compile_artifact_prompt(
    spec: ArtifactBlueprintSpec,
    *,
    style_id: str = "style1_fine_contour_line",
    model_target: str = "universal",
    blind_names: bool = True,
) -> CompiledVisualPrompt:
    rep = validate_artifact(spec)
    if not rep.passed:
        raise ValueError(f"Artifact validation failed: {rep.issues}")

    comps = "; ".join(c.visual_instruction for c in spec.canonical_components)
    clauses = [
        f"Perspective: {PERSPECTIVE_PHRASES[spec.spatial_perspective]}.",
        f"Architectural/object geometry: {spec.geometry_ratio}. Scale cue: {spec.human_scale_reference}.",
        f"Material line language: {MATERIAL_PHRASES[spec.material_line_code]}.",
    ]
    if comps:
        clauses.append(f"Structural components: {comps}.")
    return _finalize_prompt(
        clauses,
        spec.anti_anachronism_locks,
        spec.min_negative_space_pct,
        style_id,
        model_target,
        blind_names,
    )


def compile_realia_prompt(
    spec: RealiaTopographySpec,
    *,
    style_id: str = "style1_fine_contour_line",
    model_target: str = "universal",
    blind_names: bool = True,
) -> CompiledVisualPrompt:
    rep = validate_realia_topography(spec)
    if not rep.passed:
        raise ValueError(f"Realia/Topography validation failed: {rep.issues}")

    clauses = [
        f"Perspective: {PERSPECTIVE_PHRASES[spec.spatial_perspective]}.",
        f"Silhouette geometry: {spec.silhouette_geometry}. Scale cue: {spec.scale_reference}.",
        f"Material line language: {MATERIAL_PHRASES[spec.material_line_code]}.",
    ]
    return _finalize_prompt(
        clauses,
        spec.anti_anachronism_locks,
        spec.min_negative_space_pct,
        style_id,
        model_target,
        blind_names,
    )


def compile_vision_prompt(
    spec: VisionApocalypticSpec,
    *,
    style_id: str = "style1_fine_contour_line",
    model_target: str = "universal",
    blind_names: bool = True,
) -> CompiledVisualPrompt:
    rep = validate_vision(spec)
    if not rep.passed:
        raise ValueError(f"Vision validation failed: {rep.issues}")

    elems = "; ".join(
        (f"({e.count_exact}) " if e.count_exact else "") + e.visual_instruction
        for e in spec.symbolic_elements
    )
    clauses = [
        f"Composition boundary: {spec.vision_frame_boundary}.",
        f"Earthly witness: {spec.earthly_witness_posture} (small contour silhouette only, no face).",
        f"Symbolic line language: ancient Near Eastern cylinder-seal linear geometry, {MATERIAL_PHRASES[spec.material_line_code]}.",
        f"Symbolic forms: {elems}.",
        "THEOPHANY VOID LOCK: Leave the central focal height completely empty untouched cream paper with zero human body, zero face, and zero bearded figure.",
    ]
    neg_extras = list(spec.anti_fantasy_locks) + [
        "anthropomorphic deity",
        "old bearded man in clouds",
        "3D video-game monster",
        "fantasy dragon or fireballs",
        "cinematic glowing CGI effects",
    ]
    return _finalize_prompt(
        clauses,
        neg_extras,
        max(85, spec.min_negative_space_pct),
        style_id,
        model_target,
        blind_names,
    )


def compile_extended_prompt(
    spec: ExtendedVisualSpec,
    *,
    style_id: str = "style1_fine_contour_line",
    model_target: str = "universal",
    blind_names: bool = True,
) -> CompiledVisualPrompt:
    rep = validate_extended_spec(spec)
    if not rep.passed:
        raise ValueError(f"Extended spec validation failed for {spec.item_key}: {rep.issues}")

    param_bits = []
    for k, v in spec.parameters.items():
        if isinstance(v, list):
            val_str = ", ".join(str(x) for x in v)
        else:
            val_str = str(v)
        param_bits.append(f"{k.replace('_', ' ')}: {val_str}")
    param_clause = "; ".join(param_bits[:4])

    domain_prefix = {
        VisualDomain.FAUNA_FLORA: "Ancient Levant zoological/botanical study",
        VisualDomain.ERA_COSTUMES: "Period costume and social regalia blueprint",
        VisualDomain.MIRACLES_FX: "Restrained monochrome line-art elemental phenomenon",
        VisualDomain.CROWDS_FORMATIONS: "Ordered collective formation and spatial choreography",
        VisualDomain.GESTURES_RITUALS: "Authentic ancient Near Eastern gesture and ritual posture",
        VisualDomain.LIGHTING_ATMOSPHERE: "Time-of-day atmospheric line-tension and luminance mood",
        VisualDomain.GENRE_CINEMATOGRAPHY: "Genre-aligned storyboard framing and camera grammar",
        VisualDomain.SPATIAL_JOURNEYS: "Minimalist historical elevation map and journey trajectory",
        VisualDomain.SOUNDSCAPE_CADENCE: "Visual-audio directing sheet and period acoustic motif",
    }.get(spec.domain, "Biblical visual directive")

    clauses = [
        f"Perspective: {PERSPECTIVE_PHRASES[spec.spatial_perspective]}.",
        f"{domain_prefix}: {spec.visual_directive}.",
        f"Scale/framing cue: {spec.composition_scale_cue}.",
        f"Material line language: {MATERIAL_PHRASES[spec.material_line_code]}.",
    ]
    if param_clause:
        clauses.append(f"Key parameters: {param_clause}.")

    return _finalize_prompt(
        clauses,
        spec.anti_anachronism_locks,
        spec.min_negative_space_pct,
        style_id,
        model_target,
        blind_names,
    )


def compile_combined_scene(
    *,
    cast: Optional[list[tuple[CharacterSpec, Optional[str], str]]] = None,
    artifacts: Optional[list[ArtifactBlueprintSpec]] = None,
    realia: Optional[list[RealiaTopographySpec]] = None,
    topography: Optional[RealiaTopographySpec] = None,
    vision: Optional[VisionApocalypticSpec] = None,
    extended_specs: Optional[list[ExtendedVisualSpec]] = None,
    setting_action: str = "quietly positioned within the ancient setting",
    style_id: str = "style1_fine_contour_line",
    model_target: str = "universal",
    blind_names: bool = True,
) -> CompiledVisualPrompt:
    """Unified 4-domain compiler combining Project 171 characters + Project 173 artifacts/realia/topography/visions."""
    clauses: list[str] = []
    negs: list[str] = []
    min_neg = 80

    if cast:
        from character_params.compiler import _render_character_clause
        from character_params.validator import validate_character, validate_frame_cast
        for spec, _, _ in cast:
            rep = validate_character(spec)
            if not rep.passed:
                raise ValueError(f"Character validation failed for {spec.char_key}: {rep.issues}")
        if len(cast) > 1:
            dr = validate_frame_cast([(s, st) for s, st, _ in cast])
            bad = [r for r in dr if not r.passed]
            if bad:
                raise ValueError(f"CP_G3 distinctness failed: {bad}")
        char_lines = []
        for idx, (spec, st_id, pos_hint) in enumerate(cast):
            label = f"Figure {chr(65 + idx)}"
            char_lines.append(
                _render_character_clause(
                    spec,
                    stage_id=st_id,
                    position_hint=pos_hint,
                    blind_names=blind_names,
                    deidiomatize=True,
                    subject_label=label,
                )
            )
            min_neg = max(min_neg, spec.resolve_dna(st_id).line_temperament.min_negative_space_pct)
        clauses.append("Characters (Visual DNA): " + " ; ".join(char_lines) + ".")

    if topography:
        validate_realia_topography(topography)
        clauses.append(f"Environment setting: {topography.silhouette_geometry}. {MATERIAL_PHRASES[topography.material_line_code]}.")
        negs.extend(topography.anti_anachronism_locks)
        min_neg = max(min_neg, topography.min_negative_space_pct)

    for art in (artifacts or []):
        validate_artifact(art)
        comps = "; ".join(c.visual_instruction for c in art.canonical_components)
        clauses.append(f"Featured structure/object: {art.geometry_ratio} ({art.human_scale_reference}); {comps}.")
        negs.extend(art.anti_anachronism_locks)
        min_neg = max(min_neg, art.min_negative_space_pct)

    for prop in (realia or []):
        validate_realia_topography(prop)
        clauses.append(f"Period prop: {prop.silhouette_geometry} ({prop.scale_reference}).")
        negs.extend(prop.anti_anachronism_locks)

    if vision:
        validate_vision(vision)
        elems = "; ".join(
            (f"({e.count_exact}) " if e.count_exact else "") + e.visual_instruction
            for e in vision.symbolic_elements
        )
        clauses.append(
            f"Vision composition boundary: {vision.vision_frame_boundary}. "
            f"Symbolic line language: ancient Near Eastern cylinder-seal linear geometry, {MATERIAL_PHRASES[vision.material_line_code]}. "
            f"Symbolic forms: {elems}. "
            "THEOPHANY VOID LOCK: Leave the central focal height completely empty untouched cream paper with zero human body, zero face, and zero bearded figure."
        )
        negs.extend(vision.anti_fantasy_locks)
        negs.extend(["anthropomorphic deity", "old bearded man in clouds", "3D video-game monster", "fantasy dragon or fireballs"])
        min_neg = max(min_neg, max(85, vision.min_negative_space_pct))

    for ext in (extended_specs or []):
        rep = validate_extended_spec(ext)
        if not rep.passed:
            raise ValueError(f"Extended spec validation failed for {ext.item_key}: {rep.issues}")
        clauses.append(f"Extended directive ({ext.domain.value}): {ext.visual_directive} ({ext.composition_scale_cue}).")
        negs.extend(ext.anti_anachronism_locks)
        min_neg = max(min_neg, ext.min_negative_space_pct)

    if not clauses:
        clauses.append(setting_action)

    return _finalize_prompt(clauses, negs, min_neg, style_id, model_target, blind_names)
