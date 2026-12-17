"""Core schema, enums, and 5-dimensional Visual DNA definitions for biblical characters."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Optional


class CharacterClass(str, Enum):
    """Three-tier canonical taxonomy based on scriptural description."""

    CLASS_1_EXPLICIT_APPEARANCE = "class_1_explicit_appearance"
    CLASS_2_TRAIT_OR_ROLE = "class_2_trait_or_role"
    CLASS_3_BACKGROUND_ANONYMOUS = "class_3_background_anonymous"


class HeightTier(str, Enum):
    DIMINUTIVE = "diminutive"          # e.g., Zacchaeus
    SHORT = "short"
    AVERAGE = "average"
    TALL = "tall"                      # e.g., Saul (head & shoulders taller)
    TOWERING_GIANT = "towering_giant"  # e.g., Goliath


class BuildType(str, Enum):
    SLIGHT = "slight"
    LEAN_WIRY = "lean_wiry"
    AVERAGE = "average"
    BROAD_STOCKY = "broad_stocky"
    WEATHERED_ELDER = "weathered_elder"


class AgeStage(str, Enum):
    YOUTH = "youth"
    PRIME_ADULT = "prime_adult"
    MATURE_LEADER = "mature_leader"
    AGED_PATRIARCH = "aged_patriarch"


class ContourWeight(str, Enum):
    HAIRLINE_DELICATE = "hairline_delicate"
    MEDIUM_EVEN = "medium_even"
    ROUGH_BRISTLE = "rough_bristle"
    BOLD_GEOMETRIC = "bold_geometric"


class StrokeGeometry(str, Enum):
    CONTINUOUS_ARC = "continuous_arc"        # contemplative, calm (John, Mary)
    ANGULAR_DECISIVE = "angular_decisive"    # kinetic, impulsive (Peter, Elijah)
    TREMULOUS_BROKEN = "tremulous_broken"    # weeping, penitent (Jeremiah, Job)
    BRISTLED_UNRULY = "bristled_unruly"      # hairy/untamed (Esau, John Baptist)
    GEOMETRIC_WEAVE = "geometric_weave"      # woven hem / scale armor (Joseph, Goliath)


class SpineAngle(str, Enum):
    UPRIGHT_STILL = "upright_still"
    FORWARD_KINETIC = "forward_kinetic"
    BOWED_PENITENT = "bowed_penitent"
    HUNCHED_TRAVELER = "hunched_traveler"
    SEATED_TRIANGLE = "seated_triangle"
    KNEELING_LOW = "kneeling_low"
    CROUCHING_WATCHFUL = "crouching_watchful"
    TURNED_AWAY_STUBBORN = "turned_away_stubborn"


class HeadOrientation(str, Enum):
    """Front symmetrical faces are intentionally excluded to prevent textbook look."""

    PROFILE_LEFT = "profile_left"
    PROFILE_RIGHT = "profile_right"
    THREE_QUARTER_AWAY = "three_quarter_away"
    BOWED_DOWN = "bowed_down"
    BACK_TURNED = "back_turned"
    OBSCURED_VEIL_OR_ARM = "obscured_veil_or_arm"
    FRONT_SYMMETRICAL = "front_symmetrical"  # Forbidden by CP_G2 validator


class EraStratum(str, Enum):
    PATRIARCHAL_NOMAD = "patriarchal_nomad"
    EGYPT_WILDERNESS = "egypt_wilderness"
    JUDGES_WARRIOR = "judges_warrior"
    MONARCHY_COURT = "monarchy_court"
    PROPHET_ASCETIC = "prophet_ascetic"
    EXILE_SCRIBE = "exile_scribe"
    NT_GALILEAN_WORKER = "nt_galilean_worker"
    NT_PHARISEE_SCRIBE = "nt_pharisee_scribe"
    NT_ROMAN_OFFICIAL = "nt_roman_official"


class HemlineLength(str, Enum):
    KNEE_TIED = "knee_tied"
    MID_CALF = "mid_calf"
    ANKLE_DRAPED = "ankle_draped"


class GarmentTextureCode(str, Enum):
    PLAIN_UNADORNED = "plain_unadorned"
    WOVEN_GEOMETRIC_HEM = "woven_geometric_hem"
    ROUGH_CAMEL_HAIR = "rough_camel_hair"
    SCALED_BRONZE_ARMOR = "scaled_bronze_armor"
    LAYERED_SCRIBE_FOLDS = "layered_scribe_folds"
    COARSE_SACKCLOTH = "coarse_sackcloth"


@dataclass
class BodyProportion:
    height_tier: HeightTier = HeightTier.AVERAGE
    build: BuildType = BuildType.AVERAGE
    age_stage: AgeStage = AgeStage.PRIME_ADULT
    horizontal_scale_cue: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "height_tier": self.height_tier.value,
            "build": self.build.value,
            "age_stage": self.age_stage.value,
            "horizontal_scale_cue": self.horizontal_scale_cue,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "BodyProportion":
        return cls(
            height_tier=HeightTier(d.get("height_tier", HeightTier.AVERAGE.value)),
            build=BuildType(d.get("build", BuildType.AVERAGE.value)),
            age_stage=AgeStage(d.get("age_stage", AgeStage.PRIME_ADULT.value)),
            horizontal_scale_cue=d.get("horizontal_scale_cue", ""),
        )


@dataclass
class LineTemperament:
    contour_weight: ContourWeight = ContourWeight.MEDIUM_EVEN
    stroke_geometry: StrokeGeometry = StrokeGeometry.CONTINUOUS_ARC
    min_negative_space_pct: int = 80

    def to_dict(self) -> dict[str, Any]:
        return {
            "contour_weight": self.contour_weight.value,
            "stroke_geometry": self.stroke_geometry.value,
            "min_negative_space_pct": self.min_negative_space_pct,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "LineTemperament":
        return cls(
            contour_weight=ContourWeight(d.get("contour_weight", ContourWeight.MEDIUM_EVEN.value)),
            stroke_geometry=StrokeGeometry(d.get("stroke_geometry", StrokeGeometry.CONTINUOUS_ARC.value)),
            min_negative_space_pct=int(d.get("min_negative_space_pct", 80)),
        )


@dataclass
class PostureSilhouette:
    spine_angle: SpineAngle = SpineAngle.UPRIGHT_STILL
    head_orientation: HeadOrientation = HeadOrientation.PROFILE_RIGHT
    hand_signature: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "spine_angle": self.spine_angle.value,
            "head_orientation": self.head_orientation.value,
            "hand_signature": self.hand_signature,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "PostureSilhouette":
        return cls(
            spine_angle=SpineAngle(d.get("spine_angle", SpineAngle.UPRIGHT_STILL.value)),
            head_orientation=HeadOrientation(d.get("head_orientation", HeadOrientation.PROFILE_RIGHT.value)),
            hand_signature=d.get("hand_signature", ""),
        )


@dataclass
class EraGarmentCut:
    era_stratum: EraStratum = EraStratum.MONARCHY_COURT
    hemline_length: HemlineLength = HemlineLength.MID_CALF
    texture_code: GarmentTextureCode = GarmentTextureCode.PLAIN_UNADORNED
    headwear_or_hair: str = "unadorned_minimal"
    belt_or_strap: str = "none"

    def to_dict(self) -> dict[str, Any]:
        return {
            "era_stratum": self.era_stratum.value,
            "hemline_length": self.hemline_length.value,
            "texture_code": self.texture_code.value,
            "headwear_or_hair": self.headwear_or_hair,
            "belt_or_strap": self.belt_or_strap,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "EraGarmentCut":
        return cls(
            era_stratum=EraStratum(d.get("era_stratum", EraStratum.MONARCHY_COURT.value)),
            hemline_length=HemlineLength(d.get("hemline_length", HemlineLength.MID_CALF.value)),
            texture_code=GarmentTextureCode(d.get("texture_code", GarmentTextureCode.PLAIN_UNADORNED.value)),
            headwear_or_hair=d.get("headwear_or_hair", "unadorned_minimal"),
            belt_or_strap=d.get("belt_or_strap", "none"),
        )


@dataclass
class CanonicalAnchor:
    name: str
    visual_instruction: str
    scripture_refs: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "CanonicalAnchor":
        return cls(
            name=d["name"],
            visual_instruction=d["visual_instruction"],
            scripture_refs=list(d.get("scripture_refs", [])),
        )


@dataclass
class AntiTextbookLocks:
    no_symmetrical_front_faces: bool = True
    no_eye_highlights_or_cartoon_features: bool = True
    no_generic_halo_or_white_robe_default: bool = True
    de_featured_face_contour_only: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Optional[dict[str, Any]]) -> "AntiTextbookLocks":
        if not d:
            return cls()
        return cls(
            no_symmetrical_front_faces=bool(d.get("no_symmetrical_front_faces", True)),
            no_eye_highlights_or_cartoon_features=bool(d.get("no_eye_highlights_or_cartoon_features", True)),
            no_generic_halo_or_white_robe_default=bool(d.get("no_generic_halo_or_white_robe_default", True)),
            de_featured_face_contour_only=bool(d.get("de_featured_face_contour_only", True)),
        )


@dataclass
class VisualDNA:
    body_proportion: BodyProportion
    line_temperament: LineTemperament
    posture_silhouette: PostureSilhouette
    era_garment_cut: EraGarmentCut
    canonical_anchors: list[CanonicalAnchor] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "body_proportion": self.body_proportion.to_dict(),
            "line_temperament": self.line_temperament.to_dict(),
            "posture_silhouette": self.posture_silhouette.to_dict(),
            "era_garment_cut": self.era_garment_cut.to_dict(),
            "canonical_anchors": [a.to_dict() for a in self.canonical_anchors],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "VisualDNA":
        return cls(
            body_proportion=BodyProportion.from_dict(d.get("body_proportion", {})),
            line_temperament=LineTemperament.from_dict(d.get("line_temperament", {})),
            posture_silhouette=PostureSilhouette.from_dict(d.get("posture_silhouette", {})),
            era_garment_cut=EraGarmentCut.from_dict(d.get("era_garment_cut", {})),
            canonical_anchors=[CanonicalAnchor.from_dict(x) for x in d.get("canonical_anchors", [])],
        )


@dataclass
class LifeStageVariant:
    stage_id: str
    label_zh: str
    label_en: str
    scripture_range: str
    visual_dna: VisualDNA
    continuity_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "stage_id": self.stage_id,
            "label_zh": self.label_zh,
            "label_en": self.label_en,
            "scripture_range": self.scripture_range,
            "visual_dna": self.visual_dna.to_dict(),
            "continuity_note": self.continuity_note,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "LifeStageVariant":
        return cls(
            stage_id=d["stage_id"],
            label_zh=d["label_zh"],
            label_en=d["label_en"],
            scripture_range=d["scripture_range"],
            visual_dna=VisualDNA.from_dict(d["visual_dna"]),
            continuity_note=d.get("continuity_note", ""),
        )


@dataclass
class CharacterSpec:
    char_key: str
    kg_node_id: Optional[str]
    canonical_zh: str
    canonical_en: str
    character_class: CharacterClass
    explicit_physical_basis: list[str]
    scripture_refs: list[str]
    trait_or_role_summary: str
    default_dna: VisualDNA
    life_stage_variants: list[LifeStageVariant] = field(default_factory=list)
    anti_textbook_locks: AntiTextbookLocks = field(default_factory=AntiTextbookLocks)

    def resolve_dna(self, stage_id: Optional[str] = None) -> VisualDNA:
        if stage_id:
            for v in self.life_stage_variants:
                if v.stage_id == stage_id:
                    return v.visual_dna
            raise KeyError(f"Unknown stage_id '{stage_id}' for character '{self.char_key}'")
        return self.default_dna

    def to_dict(self) -> dict[str, Any]:
        return {
            "char_key": self.char_key,
            "kg_node_id": self.kg_node_id,
            "canonical_zh": self.canonical_zh,
            "canonical_en": self.canonical_en,
            "character_class": self.character_class.value,
            "explicit_physical_basis": self.explicit_physical_basis,
            "scripture_refs": self.scripture_refs,
            "trait_or_role_summary": self.trait_or_role_summary,
            "default_dna": self.default_dna.to_dict(),
            "life_stage_variants": [v.to_dict() for v in self.life_stage_variants],
            "anti_textbook_locks": self.anti_textbook_locks.to_dict(),
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "CharacterSpec":
        return cls(
            char_key=d["char_key"],
            kg_node_id=d.get("kg_node_id"),
            canonical_zh=d["canonical_zh"],
            canonical_en=d["canonical_en"],
            character_class=CharacterClass(d["character_class"]),
            explicit_physical_basis=list(d.get("explicit_physical_basis", [])),
            scripture_refs=list(d.get("scripture_refs", [])),
            trait_or_role_summary=d.get("trait_or_role_summary", ""),
            default_dna=VisualDNA.from_dict(d["default_dna"]),
            life_stage_variants=[LifeStageVariant.from_dict(v) for v in d.get("life_stage_variants", [])],
            anti_textbook_locks=AntiTextbookLocks.from_dict(d.get("anti_textbook_locks")),
        )


def export_json_schema() -> dict[str, Any]:
    """Export machine-readable JSON Schema (Draft 2020-12) for character parameters."""
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "BibleomeCharacterSpec",
        "type": "object",
        "required": [
            "char_key",
            "canonical_zh",
            "canonical_en",
            "character_class",
            "default_dna",
        ],
        "properties": {
            "char_key": {"type": "string", "pattern": "^[a-z0-9_]+$"},
            "kg_node_id": {"type": ["string", "null"]},
            "canonical_zh": {"type": "string"},
            "canonical_en": {"type": "string"},
            "character_class": {"type": "string", "enum": [c.value for c in CharacterClass]},
            "explicit_physical_basis": {"type": "array", "items": {"type": "string"}},
            "scripture_refs": {"type": "array", "items": {"type": "string"}},
            "trait_or_role_summary": {"type": "string"},
            "default_dna": {"$ref": "#/$defs/VisualDNA"},
            "life_stage_variants": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["stage_id", "label_zh", "label_en", "scripture_range", "visual_dna"],
                    "properties": {
                        "stage_id": {"type": "string"},
                        "label_zh": {"type": "string"},
                        "label_en": {"type": "string"},
                        "scripture_range": {"type": "string"},
                        "continuity_note": {"type": "string"},
                        "visual_dna": {"$ref": "#/$defs/VisualDNA"},
                    },
                },
            },
        },
        "$defs": {
            "VisualDNA": {
                "type": "object",
                "required": [
                    "body_proportion",
                    "line_temperament",
                    "posture_silhouette",
                    "era_garment_cut",
                ],
                "properties": {
                    "body_proportion": {
                        "type": "object",
                        "properties": {
                            "height_tier": {"type": "string", "enum": [x.value for x in HeightTier]},
                            "build": {"type": "string", "enum": [x.value for x in BuildType]},
                            "age_stage": {"type": "string", "enum": [x.value for x in AgeStage]},
                            "horizontal_scale_cue": {"type": "string"},
                        },
                    },
                    "line_temperament": {
                        "type": "object",
                        "properties": {
                            "contour_weight": {"type": "string", "enum": [x.value for x in ContourWeight]},
                            "stroke_geometry": {"type": "string", "enum": [x.value for x in StrokeGeometry]},
                            "min_negative_space_pct": {"type": "integer", "minimum": 50, "maximum": 95},
                        },
                    },
                    "posture_silhouette": {
                        "type": "object",
                        "properties": {
                            "spine_angle": {"type": "string", "enum": [x.value for x in SpineAngle]},
                            "head_orientation": {
                                "type": "string",
                                "enum": [x.value for x in HeadOrientation if x != HeadOrientation.FRONT_SYMMETRICAL],
                            },
                            "hand_signature": {"type": "string"},
                        },
                    },
                    "era_garment_cut": {
                        "type": "object",
                        "properties": {
                            "era_stratum": {"type": "string", "enum": [x.value for x in EraStratum]},
                            "hemline_length": {"type": "string", "enum": [x.value for x in HemlineLength]},
                            "texture_code": {"type": "string", "enum": [x.value for x in GarmentTextureCode]},
                            "headwear_or_hair": {"type": "string"},
                            "belt_or_strap": {"type": "string"},
                        },
                    },
                    "canonical_anchors": {
                        "type": "array",
                        "maxItems": 2,
                        "items": {
                            "type": "object",
                            "required": ["name", "visual_instruction", "scripture_refs"],
                            "properties": {
                                "name": {"type": "string"},
                                "visual_instruction": {"type": "string"},
                                "scripture_refs": {"type": "array", "items": {"type": "string"}},
                            },
                        },
                    },
                },
            }
        },
    }
