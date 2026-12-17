"""Deterministic guardrails (CP_G1-CP_G5) for anti-textbook & distinctness validation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .schema import (
    CharacterClass,
    CharacterSpec,
    GarmentTextureCode,
    HeadOrientation,
    VisualDNA,
)


@dataclass
class ValidationIssue:
    guard: str
    severity: str  # "ERROR" | "WARN"
    char_key: str
    message: str


@dataclass
class DistinctnessReport:
    char_a: str
    char_b: str
    diff_dimensions: list[str]
    same_dimensions: list[str]
    passed: bool


@dataclass
class ValidationReport:
    passed: bool
    issues: list[ValidationIssue] = field(default_factory=list)


def _validate_dna_locks(
    char_key: str,
    char_class: CharacterClass,
    dna: VisualDNA,
    label: str,
    issues: list[ValidationIssue],
) -> None:
    # CP_G2: Anti-Textbook Guard
    if dna.posture_silhouette.head_orientation == HeadOrientation.FRONT_SYMMETRICAL:
        issues.append(
            ValidationIssue(
                guard="CP_G2",
                severity="ERROR",
                char_key=char_key,
                message=f"[{label}] head_orientation cannot be 'front_symmetrical' (anti-textbook rule).",
            )
        )
    if len(dna.canonical_anchors) > 2:
        issues.append(
            ValidationIssue(
                guard="CP_G2",
                severity="ERROR",
                char_key=char_key,
                message=f"[{label}] canonical_anchors length {len(dna.canonical_anchors)} > 2 (minimalist clutter guard).",
            )
        )
    if dna.line_temperament.min_negative_space_pct < 65:
        issues.append(
            ValidationIssue(
                guard="CP_G2",
                severity="ERROR",
                char_key=char_key,
                message=f"[{label}] min_negative_space_pct={dna.line_temperament.min_negative_space_pct} < 65.",
            )
        )

    # CP_G1: Class 3 background characters must have zero personalized anchors
    if char_class == CharacterClass.CLASS_3_BACKGROUND_ANONYMOUS:
        if dna.canonical_anchors:
            issues.append(
                ValidationIssue(
                    guard="CP_G1",
                    severity="ERROR",
                    char_key=char_key,
                    message=f"[{label}] Class 3 anonymous characters must have 0 canonical_anchors.",
                )
            )
        if dna.era_garment_cut.texture_code != GarmentTextureCode.PLAIN_UNADORNED:
            issues.append(
                ValidationIssue(
                    guard="CP_G1",
                    severity="ERROR",
                    char_key=char_key,
                    message=f"[{label}] Class 3 characters must use 'plain_unadorned' garment texture.",
                )
            )

    for anc in dna.canonical_anchors:
        if not anc.scripture_refs:
            issues.append(
                ValidationIssue(
                    guard="CP_G1",
                    severity="ERROR",
                    char_key=char_key,
                    message=f"[{label}] Anchor '{anc.name}' is missing scripture_refs.",
                )
            )


def validate_character(spec: CharacterSpec) -> ValidationReport:
    """Run CP_G1, CP_G2, and CP_G4 checks on a single CharacterSpec."""
    issues: list[ValidationIssue] = []

    # CP_G1: Class 1 must cite explicit scriptural physical basis
    if spec.character_class == CharacterClass.CLASS_1_EXPLICIT_APPEARANCE:
        if not spec.explicit_physical_basis:
            issues.append(
                ValidationIssue(
                    guard="CP_G1",
                    severity="ERROR",
                    char_key=spec.char_key,
                    message="Class 1 character requires non-empty explicit_physical_basis.",
                )
            )
        if not spec.scripture_refs:
            issues.append(
                ValidationIssue(
                    guard="CP_G1",
                    severity="ERROR",
                    char_key=spec.char_key,
                    message="Class 1 character requires scripture_refs justifying physical traits.",
                )
            )

    if spec.character_class == CharacterClass.CLASS_2_TRAIT_OR_ROLE:
        if not spec.trait_or_role_summary.strip():
            issues.append(
                ValidationIssue(
                    guard="CP_G1",
                    severity="ERROR",
                    char_key=spec.char_key,
                    message="Class 2 character requires trait_or_role_summary.",
                )
            )

    # CP_G2: Anti-textbook boolean locks must stay enabled
    locks = spec.anti_textbook_locks
    if not (
        locks.no_symmetrical_front_faces
        and locks.no_eye_highlights_or_cartoon_features
        and locks.no_generic_halo_or_white_robe_default
        and locks.de_featured_face_contour_only
    ):
        issues.append(
            ValidationIssue(
                guard="CP_G2",
                severity="ERROR",
                char_key=spec.char_key,
                message="All anti_textbook_locks must remain True.",
            )
        )

    _validate_dna_locks(spec.char_key, spec.character_class, spec.default_dna, "default", issues)

    # CP_G4: Life-stage variants validation & continuity check
    seen_stages: set[str] = set()
    for var in spec.life_stage_variants:
        if var.stage_id in seen_stages:
            issues.append(
                ValidationIssue(
                    guard="CP_G4",
                    severity="ERROR",
                    char_key=spec.char_key,
                    message=f"Duplicate stage_id '{var.stage_id}'.",
                )
            )
        seen_stages.add(var.stage_id)
        if not var.continuity_note.strip():
            issues.append(
                ValidationIssue(
                    guard="CP_G4",
                    severity="ERROR",
                    char_key=spec.char_key,
                    message=f"Life-stage '{var.stage_id}' requires continuity_note.",
                )
            )
        _validate_dna_locks(spec.char_key, spec.character_class, var.visual_dna, var.stage_id, issues)

    passed = not any(i.severity == "ERROR" for i in issues)
    return ValidationReport(passed=passed, issues=issues)


def compare_visual_distinctness(
    spec_a: CharacterSpec,
    spec_b: CharacterSpec,
    stage_a: Optional[str] = None,
    stage_b: Optional[str] = None,
    min_diff_dims: int = 2,
) -> DistinctnessReport:
    """CP_G3: Measure 5-dimensional visual separation between two characters in a frame."""
    dna_a = spec_a.resolve_dna(stage_a)
    dna_b = spec_b.resolve_dna(stage_b)

    checks = {
        "body_proportion": (
            dna_a.body_proportion.height_tier,
            dna_a.body_proportion.build,
            dna_a.body_proportion.age_stage,
        )
        != (
            dna_b.body_proportion.height_tier,
            dna_b.body_proportion.build,
            dna_b.body_proportion.age_stage,
        ),
        "line_temperament": (
            dna_a.line_temperament.contour_weight,
            dna_a.line_temperament.stroke_geometry,
        )
        != (
            dna_b.line_temperament.contour_weight,
            dna_b.line_temperament.stroke_geometry,
        ),
        "posture_silhouette": (
            dna_a.posture_silhouette.spine_angle,
            dna_a.posture_silhouette.head_orientation,
        )
        != (
            dna_b.posture_silhouette.spine_angle,
            dna_b.posture_silhouette.head_orientation,
        ),
        "era_garment_cut": (
            dna_a.era_garment_cut.era_stratum,
            dna_a.era_garment_cut.hemline_length,
            dna_a.era_garment_cut.texture_code,
            dna_a.era_garment_cut.headwear_or_hair,
        )
        != (
            dna_b.era_garment_cut.era_stratum,
            dna_b.era_garment_cut.hemline_length,
            dna_b.era_garment_cut.texture_code,
            dna_b.era_garment_cut.headwear_or_hair,
        ),
        "canonical_anchors": {a.name for a in dna_a.canonical_anchors}
        != {b.name for b in dna_b.canonical_anchors},
    }

    diff_dims = [k for k, v in checks.items() if v]
    same_dims = [k for k, v in checks.items() if not v]

    # Class 3 vs Class 3 (e.g., two anonymous guards) are allowed to share uniform silhouette
    if (
        spec_a.character_class == CharacterClass.CLASS_3_BACKGROUND_ANONYMOUS
        and spec_b.character_class == CharacterClass.CLASS_3_BACKGROUND_ANONYMOUS
    ):
        passed = True
    else:
        passed = len(diff_dims) >= min_diff_dims

    name_a = f"{spec_a.char_key}:{stage_a}" if stage_a else spec_a.char_key
    name_b = f"{spec_b.char_key}:{stage_b}" if stage_b else spec_b.char_key
    return DistinctnessReport(
        char_a=name_a,
        char_b=name_b,
        diff_dimensions=diff_dims,
        same_dimensions=same_dims,
        passed=passed,
    )


def validate_frame_cast(
    cast: list[tuple[CharacterSpec, Optional[str]]],
    min_diff_dims: int = 2,
) -> list[DistinctnessReport]:
    """CP_G3: Validate every pair in a same-frame cast has >= min_diff_dims differences."""
    reports: list[DistinctnessReport] = []
    for i in range(len(cast)):
        for j in range(i + 1, len(cast)):
            spec_a, st_a = cast[i]
            spec_b, st_b = cast[j]
            reports.append(
                compare_visual_distinctness(
                    spec_a, spec_b, stage_a=st_a, stage_b=st_b, min_diff_dims=min_diff_dims
                )
            )
    return reports
