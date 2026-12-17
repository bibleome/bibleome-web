"""Core pure-English schemas for Project 173: Bible Artifacts, Realia, Topography, and Visions."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class VisualDomain(str, Enum):
    ARTIFACT_ARCHITECTURE = "artifact_architecture"
    DAILY_REALIA = "daily_realia"
    TOPOGRAPHY_TEMPLATE = "topography_template"
    VISION_APOCALYPTIC = "vision_apocalyptic"
    FAUNA_FLORA = "fauna_flora"
    ERA_COSTUMES = "era_costumes"
    MIRACLES_FX = "miracles_fx"
    CROWDS_FORMATIONS = "crowds_formations"
    GESTURES_RITUALS = "gestures_rituals"
    LIGHTING_ATMOSPHERE = "lighting_atmosphere"
    GENRE_CINEMATOGRAPHY = "genre_cinematography"
    SPATIAL_JOURNEYS = "spatial_journeys"
    SOUNDSCAPE_CADENCE = "soundscape_cadence"


EXTENDED_VISUAL_DOMAINS: tuple[VisualDomain, ...] = (
    VisualDomain.FAUNA_FLORA,
    VisualDomain.ERA_COSTUMES,
    VisualDomain.MIRACLES_FX,
    VisualDomain.CROWDS_FORMATIONS,
    VisualDomain.GESTURES_RITUALS,
    VisualDomain.LIGHTING_ATMOSPHERE,
    VisualDomain.GENRE_CINEMATOGRAPHY,
    VisualDomain.SPATIAL_JOURNEYS,
    VisualDomain.SOUNDSCAPE_CADENCE,
)


class MaterialLineCode(str, Enum):
    GOPHER_WOOD_PARALLEL_GRAIN = "gopher_wood_parallel_grain"
    BEATEN_GOLD_DOUBLE_OUTLINE = "beaten_gold_double_outline"
    CAST_BRONZE_RIVET_HATCH = "cast_bronze_rivet_hatch"
    COARSE_LINEN_VERTICAL_DRAPE = "coarse_linen_vertical_drape"
    ASHLAR_DRESSED_STONE = "ashlar_dressed_stone"
    UNHEWN_FIELD_STONE = "unhewn_field_stone"
    TERRACOTTA_SMOOTH_ARC = "terracotta_smooth_arc"
    WOVEN_GOAT_HAIR_BRISTLE = "woven_goat_hair_bristle"
    PARCHMENT_ROLLED_EDGE = "parchment_rolled_edge"
    CELESTIAL_DASHED_RADIANCE = "celestial_dashed_radiance"
    ORGANIC_BOTANICAL_CONTOUR = "organic_botanical_contour"
    ELEMENTAL_STIPPLE_FLOW = "elemental_stipple_flow"
    CARTOGRAPHIC_CONTOUR_DASH = "cartographic_contour_dash"


class SpatialPerspective(str, Enum):
    FIRST_PERSON_EYE_LEVEL = "first_person_eye_level"
    LOW_MONUMENTAL_UPWARD = "low_monumental_upward"
    COURTYARD_AXIAL_DEPTH = "courtyard_axial_depth"
    CLOSE_TABLETOP_STILL = "close_tabletop_still"
    SPLIT_EARTH_VISION_HORIZON = "split_earth_vision_horizon"
    WIDE_LANDSCAPE_SILHOUETTE = "wide_landscape_silhouette"
    OVERHEAD_FORMATION_PLAN = "overhead_formation_plan"
    SEQUENTIAL_STORYBOARD_FRAME = "sequential_storyboard_frame"


@dataclass
class CanonicalComponent:
    name: str
    visual_instruction: str
    scripture_refs: list[str] = field(default_factory=list)
    count_exact: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "name": self.name,
            "visual_instruction": self.visual_instruction,
            "scripture_refs": self.scripture_refs,
        }
        if self.count_exact is not None:
            d["count_exact"] = self.count_exact
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "CanonicalComponent":
        return cls(
            name=d["name"],
            visual_instruction=d["visual_instruction"],
            scripture_refs=list(d.get("scripture_refs", [])),
            count_exact=d.get("count_exact"),
        )


@dataclass
class ArtifactBlueprintSpec:
    item_key: str
    canonical_zh: str
    canonical_en: str
    era_stratum: str
    scripture_refs: list[str]
    geometry_ratio: str
    human_scale_reference: str
    material_line_code: MaterialLineCode
    spatial_perspective: SpatialPerspective
    min_negative_space_pct: int = 80
    canonical_components: list[CanonicalComponent] = field(default_factory=list)
    anti_anachronism_locks: list[str] = field(default_factory=list)
    historical_realia_id: Optional[str] = None
    domain: VisualDomain = VisualDomain.ARTIFACT_ARCHITECTURE

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_key": self.item_key,
            "domain": self.domain.value,
            "canonical_zh": self.canonical_zh,
            "canonical_en": self.canonical_en,
            "era_stratum": self.era_stratum,
            "scripture_refs": self.scripture_refs,
            "historical_realia_id": self.historical_realia_id,
            "geometry_ratio": self.geometry_ratio,
            "human_scale_reference": self.human_scale_reference,
            "material_line_code": self.material_line_code.value,
            "spatial_perspective": self.spatial_perspective.value,
            "min_negative_space_pct": self.min_negative_space_pct,
            "canonical_components": [c.to_dict() for c in self.canonical_components],
            "anti_anachronism_locks": self.anti_anachronism_locks,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ArtifactBlueprintSpec":
        return cls(
            item_key=d["item_key"],
            canonical_zh=d["canonical_zh"],
            canonical_en=d["canonical_en"],
            era_stratum=d.get("era_stratum", "monarchy_court"),
            scripture_refs=list(d.get("scripture_refs", [])),
            historical_realia_id=d.get("historical_realia_id"),
            geometry_ratio=d["geometry_ratio"],
            human_scale_reference=d["human_scale_reference"],
            material_line_code=MaterialLineCode(d["material_line_code"]),
            spatial_perspective=SpatialPerspective(d["spatial_perspective"]),
            min_negative_space_pct=int(d.get("min_negative_space_pct", 80)),
            canonical_components=[CanonicalComponent.from_dict(x) for x in d.get("canonical_components", [])],
            anti_anachronism_locks=list(d.get("anti_anachronism_locks", [])),
            domain=VisualDomain(d.get("domain", VisualDomain.ARTIFACT_ARCHITECTURE.value)),
        )


@dataclass
class RealiaTopographySpec:
    item_key: str
    domain: VisualDomain  # DAILY_REALIA or TOPOGRAPHY_TEMPLATE
    canonical_zh: str
    canonical_en: str
    era_strata: list[str]
    culture_sphere: str
    scripture_refs: list[str]
    material_line_code: MaterialLineCode
    spatial_perspective: SpatialPerspective
    silhouette_geometry: str
    scale_reference: str
    min_negative_space_pct: int = 80
    anti_anachronism_locks: list[str] = field(default_factory=list)
    historical_realia_id: Optional[str] = None
    mapped_place_count: int = 0
    sample_places_en: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_key": self.item_key,
            "domain": self.domain.value,
            "canonical_zh": self.canonical_zh,
            "canonical_en": self.canonical_en,
            "era_strata": self.era_strata,
            "culture_sphere": self.culture_sphere,
            "historical_realia_id": self.historical_realia_id,
            "scripture_refs": self.scripture_refs,
            "material_line_code": self.material_line_code.value,
            "spatial_perspective": self.spatial_perspective.value,
            "silhouette_geometry": self.silhouette_geometry,
            "scale_reference": self.scale_reference,
            "min_negative_space_pct": self.min_negative_space_pct,
            "anti_anachronism_locks": self.anti_anachronism_locks,
            "mapped_place_count": self.mapped_place_count,
            "sample_places_en": self.sample_places_en,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "RealiaTopographySpec":
        return cls(
            item_key=d["item_key"],
            domain=VisualDomain(d["domain"]),
            canonical_zh=d["canonical_zh"],
            canonical_en=d["canonical_en"],
            era_strata=list(d.get("era_strata", [])),
            culture_sphere=d.get("culture_sphere", "canaanite_israelite"),
            historical_realia_id=d.get("historical_realia_id"),
            scripture_refs=list(d.get("scripture_refs", [])),
            material_line_code=MaterialLineCode(d["material_line_code"]),
            spatial_perspective=SpatialPerspective(d["spatial_perspective"]),
            silhouette_geometry=d["silhouette_geometry"],
            scale_reference=d["scale_reference"],
            min_negative_space_pct=int(d.get("min_negative_space_pct", 80)),
            anti_anachronism_locks=list(d.get("anti_anachronism_locks", [])),
            mapped_place_count=int(d.get("mapped_place_count", 0)),
            sample_places_en=list(d.get("sample_places_en", [])),
        )


@dataclass
class VisionApocalypticSpec:
    item_key: str
    canonical_zh: str
    canonical_en: str
    scripture_refs: list[str]
    theophany_void_lock: bool
    symbolic_seal_geometry: bool
    vision_frame_boundary: str
    earthly_witness_posture: str
    material_line_code: MaterialLineCode
    min_negative_space_pct: int = 85
    symbolic_elements: list[CanonicalComponent] = field(default_factory=list)
    anti_fantasy_locks: list[str] = field(default_factory=list)
    domain: VisualDomain = VisualDomain.VISION_APOCALYPTIC

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_key": self.item_key,
            "domain": self.domain.value,
            "canonical_zh": self.canonical_zh,
            "canonical_en": self.canonical_en,
            "scripture_refs": self.scripture_refs,
            "theophany_void_lock": self.theophany_void_lock,
            "symbolic_seal_geometry": self.symbolic_seal_geometry,
            "vision_frame_boundary": self.vision_frame_boundary,
            "earthly_witness_posture": self.earthly_witness_posture,
            "material_line_code": self.material_line_code.value,
            "min_negative_space_pct": self.min_negative_space_pct,
            "symbolic_elements": [e.to_dict() for e in self.symbolic_elements],
            "anti_fantasy_locks": self.anti_fantasy_locks,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "VisionApocalypticSpec":
        return cls(
            item_key=d["item_key"],
            canonical_zh=d["canonical_zh"],
            canonical_en=d["canonical_en"],
            scripture_refs=list(d.get("scripture_refs", [])),
            theophany_void_lock=bool(d.get("theophany_void_lock", True)),
            symbolic_seal_geometry=bool(d.get("symbolic_seal_geometry", True)),
            vision_frame_boundary=d["vision_frame_boundary"],
            earthly_witness_posture=d["earthly_witness_posture"],
            material_line_code=MaterialLineCode(d["material_line_code"]),
            min_negative_space_pct=int(d.get("min_negative_space_pct", 85)),
            symbolic_elements=[CanonicalComponent.from_dict(x) for x in d.get("symbolic_elements", [])],
            anti_fantasy_locks=list(d.get("anti_fantasy_locks", [])),
            domain=VisualDomain(d.get("domain", VisualDomain.VISION_APOCALYPTIC.value)),
        )


@dataclass
class ExtendedVisualSpec:
    """Unified pure-English schema for the 9 extended biblical visual, directing, spatial, and audio dimensions."""

    item_key: str
    domain: VisualDomain
    sub_category: str
    canonical_zh: str
    canonical_en: str
    era_strata: list[str]
    scripture_refs: list[str]
    material_line_code: MaterialLineCode
    spatial_perspective: SpatialPerspective
    visual_directive: str
    composition_scale_cue: str
    min_negative_space_pct: int = 80
    parameters: dict[str, Any] = field(default_factory=dict)
    anti_anachronism_locks: list[str] = field(default_factory=list)
    linked_domains: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_key": self.item_key,
            "domain": self.domain.value,
            "sub_category": self.sub_category,
            "canonical_zh": self.canonical_zh,
            "canonical_en": self.canonical_en,
            "era_strata": self.era_strata,
            "scripture_refs": self.scripture_refs,
            "material_line_code": self.material_line_code.value,
            "spatial_perspective": self.spatial_perspective.value,
            "visual_directive": self.visual_directive,
            "composition_scale_cue": self.composition_scale_cue,
            "min_negative_space_pct": self.min_negative_space_pct,
            "parameters": self.parameters,
            "anti_anachronism_locks": self.anti_anachronism_locks,
            "linked_domains": self.linked_domains,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ExtendedVisualSpec":
        return cls(
            item_key=d["item_key"],
            domain=VisualDomain(d["domain"]),
            sub_category=d.get("sub_category", "general"),
            canonical_zh=d["canonical_zh"],
            canonical_en=d["canonical_en"],
            era_strata=list(d.get("era_strata", ["all_biblical_eras"])),
            scripture_refs=list(d.get("scripture_refs", [])),
            material_line_code=MaterialLineCode(d["material_line_code"]),
            spatial_perspective=SpatialPerspective(d["spatial_perspective"]),
            visual_directive=d["visual_directive"],
            composition_scale_cue=d["composition_scale_cue"],
            min_negative_space_pct=int(d.get("min_negative_space_pct", 80)),
            parameters=dict(d.get("parameters", {})),
            anti_anachronism_locks=list(d.get("anti_anachronism_locks", [])),
            linked_domains=list(d.get("linked_domains", [])),
        )


def export_visual_json_schema() -> dict[str, Any]:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "BibleomeVisualParamsBundle",
        "type": "object",
        "required": [
            "schema_version",
            "artifacts",
            "daily_realia",
            "topography_templates",
            "visions",
            "fauna_flora",
            "era_costumes",
            "miracles_fx",
            "crowds_formations",
            "gestures_rituals",
            "lighting_atmosphere",
            "genre_cinematography",
            "spatial_journeys",
            "soundscape_cadence",
        ],
        "properties": {
            "schema_version": {"type": "string"},
            "domains": {"type": "array", "items": {"enum": [d.value for d in VisualDomain]}},
            "material_line_codes": {"type": "array", "items": {"enum": [m.value for m in MaterialLineCode]}},
            "spatial_perspectives": {"type": "array", "items": {"enum": [s.value for s in SpatialPerspective]}},
        },
    }
